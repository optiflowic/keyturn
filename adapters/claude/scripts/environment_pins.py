"""A project's pinned environment in the session (ADR 0150): what the script that starts the session checks, shows, asks,
and installs, and the line check_settings.py prints for deliver.

The start script runs outside the sandbox. For each runtime or tool a project's profile pins as a release archive, and
each host its tools reach, it checks what it can before it asks (the source, the waiting period, the publisher's
checksum, the host), shows the results in plain words, in Japanese and English, and asks yes or no for each. What the
maintainer approves is kept in the project's sandbox file, keyed by the item's hash; the approved archives are installed
with the gate's pinned_environment.unpack into ~/.keyturn/environments/<sha256>/, and their folders go first on the
session's PATH.

Standard library only.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

GATES = Path(__file__).resolve().parent.parent.parent.parent / "gates"
sys.path.insert(0, str(GATES))

import pinned_environment  # noqa: E402

WAITING_DAYS = 7  # ADR 0054; a project's own accepted ADR may set another, which this script does not read yet
DOWNLOAD_TIMEOUT = 600
CHECKSUM_NAMES = re.compile(r"sha256|shasum|checksum", re.IGNORECASE)
CODE_HOSTS = {"github.com", "gitlab.com", "bitbucket.org", "codeberg.org"}
GITHUB_RELEASE = re.compile(r"^/([^/]+)/([^/]+)/releases/download/([^/]+)/([^/]+)$")

# The results, in plain words. Each is shown in Japanese and English.
# ADR 0150's results: passed, failed, could not check, none published, not checked ("exception" is not read yet: a newer
# release is shown as a problem).
WORDS = {
    "ok": ("問題なし", "no problem"),
    "problem": ("問題あり", "problem"),
    "could_not_check": ("確かめられなかった", "could not check"),
    "none_published": ("発行元が値を出していない", "the publisher publishes none"),
    "not_checked": ("確かめる方法がない", "no way to check"),
}
BLOCKING = {"problem"}  # in every check; in a required one (the source, the hash), also could_not_check (ADR 0150)
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def plain(text: str) -> str:
    """Profile text as it is shown: a control character (a new line, an escape sequence) is shown as `?`, so that what an
    agent wrote cannot draw a line or a result of its own in the list."""
    return CONTROL.sub("?", text)


@dataclass
class Check:
    what_ja: str
    what_en: str
    status: str
    detail: str = ""
    required: bool = False  # "could not check" blocks it too (ADR 0150: the source and the hash)


@dataclass
class Item:
    kind: str  # "archive" or "host"
    key: str
    title: str
    what_ja: str
    what_en: str
    source: str
    for_ja: str
    for_en: str
    checks: list[Check] = field(default_factory=list)
    value: dict = field(default_factory=dict)

    def blocked(self) -> list[Check]:
        return [check for check in self.checks if check.status in BLOCKING
                or (check.status == "could_not_check" and check.required)]


# --- Fetching (curl, as the gate downloads: HTTPS only, no configuration file of the person's) ------------------------


class Fetcher:
    """What the checks read from the network. Tests replace it. A text is fetched once per run (GitHub's API allows few
    requests without a token)."""

    def __init__(self) -> None:
        self.cache: dict[str, str | None] = {}

    def _curl(self, args: list[str]) -> subprocess.CompletedProcess:
        curl = shutil.which("curl")
        if curl is None:
            raise OSError("curl is not on PATH")
        return subprocess.run([curl, "--disable", "--silent", "--show-error", "--fail", "--location", "--max-redirs", "5",
                               "--proto", "=https", "--proto-redir", "=https", *args],
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=DOWNLOAD_TIMEOUT + 30)

    def text(self, url: str) -> str | None:
        if url not in self.cache:
            try:
                result = self._curl(["--max-time", "60", "--max-filesize", str(1 << 20), "--", url])
            except (OSError, subprocess.TimeoutExpired):
                result = None
            self.cache[url] = (result.stdout.decode("utf-8", errors="replace")
                               if result is not None and result.returncode == 0 else None)
        return self.cache[url]

    def last_modified(self, url: str) -> datetime.datetime | None:
        try:
            result = self._curl(["--head", "--max-time", "60", "--", url])
        except (OSError, subprocess.TimeoutExpired):
            return None
        if result.returncode != 0:
            return None
        found = None
        for line in result.stdout.decode("latin-1").splitlines():
            name, _, value = line.partition(":")
            if name.strip().lower() == "last-modified":
                found = value.strip()  # the last one: after redirects, the final response's
        return parse_http_date(found) if found else None

    def download(self, url: str, destination: Path) -> bool:
        try:
            result = self._curl(["--max-time", str(DOWNLOAD_TIMEOUT), "--max-filesize", str(pinned_environment.MAX_BYTES),
                                 "--output", str(destination), "--", url])
        except (OSError, subprocess.TimeoutExpired):
            return False
        return result.returncode == 0


def parse_http_date(value: str) -> datetime.datetime | None:
    try:
        from email.utils import parsedate_to_datetime
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=datetime.timezone.utc)


def parse_iso(value: object) -> datetime.datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=datetime.timezone.utc)


# --- The checks ----------------------------------------------------------------------------------------------------


def under_publisher(url: str, publisher: str) -> bool:
    """The URL is HTTPS under the publisher: its official domain (or a subdomain), or, on a code host, that owner and
    repository (`github.com/<owner>/<repo>`), not the host alone."""
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not host:
        return False
    publisher = publisher.strip().lower().rstrip("/")
    if publisher in CODE_HOSTS:
        return False  # a code host alone is anyone's: its owner is the publisher
    if "/" in publisher:
        domain, _, path = publisher.partition("/")
        return host == domain and parts.path.lower().startswith(f"/{path}/")
    return host == publisher or host.endswith("." + publisher)


def github_release(url: str) -> tuple[str, str, str, str] | None:
    parts = urllib.parse.urlsplit(url)
    if (parts.hostname or "").lower() != "github.com":
        return None
    found = GITHUB_RELEASE.match(parts.path)
    return tuple(urllib.parse.unquote(group) for group in found.groups()) if found else None  # type: ignore[return-value]


def release_date(item: dict, url: str, fetch: Fetcher) -> tuple[datetime.datetime | None, str]:
    release = github_release(url)
    if release:
        owner, repo, tag, _ = release
        text = fetch.text(f"https://api.github.com/repos/{owner}/{repo}/releases/tags/{urllib.parse.quote(tag)}")
        try:
            date = parse_iso(json.loads(text).get("published_at")) if text else None
        except (ValueError, AttributeError):
            date = None
        if date:
            return date, "GitHub release"
    where = item.get("release_data") or url
    if not under_publisher(where, item["publisher"]):
        return None, ""  # ADR 0150: release data only from under the publisher
    date = fetch.last_modified(where)
    return date, ("Last-Modified of " + where) if date else ""


def check_waiting(item: dict, url: str, fetch: Fetcher, now: datetime.datetime) -> Check:
    date, where = release_date(item, url, fetch)
    if date is None:
        return Check("公開から 7 日たったか", "Waiting period (7 days)", "could_not_check",
                     "the source gives no release date")
    days = (now - date).days
    if days < WAITING_DAYS:
        return Check("公開から 7 日たったか", "Waiting period (7 days)", "problem",
                     f"published {date.date()} ({days} days ago, {where})")
    return Check("公開から 7 日たったか", "Waiting period (7 days)", "ok", f"published {date.date()} ({where})")


def checksum_lines(text: str) -> dict[str, str]:
    """`<sha256>  <name>` (or `*<name>`) lines, by name; a file with one bare hash is kept under ""."""
    found: dict[str, str] = {}
    for line in text.splitlines():
        words = line.strip().split()
        if not words or not pinned_environment.SHA256_RE.fullmatch(words[0].lower()):
            continue
        name = words[1].lstrip("*").rsplit("/", 1)[-1] if len(words) > 1 else ""
        found[name] = words[0].lower()
    return found


def published_checksum(url: str, fetch: Fetcher) -> str | None:
    """The SHA-256 the publisher publishes for the archive at `url`, or None when none is found where publishers put it:
    a checksum file among a GitHub release's assets, `<url>.sha256`, or `SHASUMS256.txt` or `SHA256SUMS` beside it."""
    name = urllib.parse.unquote(url.rsplit("/", 1)[-1])
    candidates: list[str] = []
    release = github_release(url)
    if release:
        owner, repo, tag, _ = release
        text = fetch.text(f"https://api.github.com/repos/{owner}/{repo}/releases/tags/{urllib.parse.quote(tag)}")
        try:
            assets = json.loads(text).get("assets", []) if text else []
        except (ValueError, AttributeError):
            assets = []
        candidates += [asset["browser_download_url"] for asset in assets if isinstance(asset, dict)
                       and CHECKSUM_NAMES.search(str(asset.get("name", ""))) and isinstance(asset.get("browser_download_url"), str)]
    folder = url.rsplit("/", 1)[0]
    candidates += [f"{url}.sha256", f"{url}.sha256sum", f"{folder}/SHASUMS256.txt", f"{folder}/SHA256SUMS"]
    for candidate in candidates:
        text = fetch.text(candidate)
        if not text:
            continue
        lines = checksum_lines(text)
        if name in lines:
            return lines[name]
        if candidate.startswith(url) and "" in lines:
            return lines[""]
    return None


def check_hash(item: dict, fetch: Fetcher, work: Path) -> Check:
    """Every platform's pin against the publisher's checksum; with none published, against the archive downloaded."""
    what = ("ハッシュが公式の値と合うか", "Hash")

    def result(status: str, detail: str) -> Check:
        return Check(*what, status, detail, required=True)

    published, downloaded, wrong, unreachable = [], [], [], []
    for platform_id, pin in sorted(item["platforms"].items()):
        official = published_checksum(pin["url"], fetch)
        if official is not None:
            (published if official == pin["sha256"] else wrong).append(platform_id)
            continue
        target = work / f"{item['name']}-{platform_id}"
        if not fetch.download(pin["url"], target):
            unreachable.append(platform_id)
            continue
        actual = pinned_environment.file_sha256(target)
        target.unlink(missing_ok=True)
        (downloaded if actual == pin["sha256"] else wrong).append(platform_id)
    if wrong:
        return result("problem", f"does not match for {', '.join(wrong)}")
    if unreachable:
        return result("could_not_check", f"could not download {', '.join(unreachable)}")
    if downloaded:
        return result("none_published", "the publisher publishes no checksum for "
                     f"{', '.join(downloaded)}: the pin only matches what was downloaded")
    return result("ok", f"matches the publisher's checksum for {', '.join(published)}")


def item_key(project: str, item: dict) -> str:
    """What an approval binds (ADR 0150): the project, and the item as pinned, in a form formatting does not change."""
    text = json.dumps({"project": project, "item": item}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --- The items ------------------------------------------------------------------------------------------------------


def project_data(root: Path) -> list[tuple[str, dict]]:
    """(profile name, profile) for each part's project profile, read at the reference commit (ADR 0150)."""
    import check_settings
    commit = check_settings.reference_commit(root)
    found = []
    for name in check_settings.project_profiles(root):
        data, project = check_settings.profile_at(root, name, commit)
        if project and isinstance(data, dict):
            found.append((name, data))
    return found


def pinned_items(root: Path) -> list[tuple[str, dict]]:
    """(profile name, archive item) for each archive the parts' project profiles pin, at the reference commit. A field
    that is wrong pins nothing here: the gate names what is wrong with it."""
    found: list[tuple[str, dict]] = []
    for name, data in project_data(root):
        value = data.get("environment")
        if value is None or pinned_environment.environment_problems(f"profile {name}", value):
            continue
        found += [(name, item) for item in value["archives"] if item not in [known for _, known in found]]
    return found


def project_hosts(root: Path) -> list[tuple[str, str, str]]:
    """(host, profile name, what it is for) from each part's project profile's `hosts` field."""
    found: list[tuple[str, str, str]] = []
    for name, data in project_data(root):
        value = data.get("hosts")
        if value is None or pinned_environment.hosts_problems(f"profile {name}", value):
            continue
        found += [(item["host"], name, item["for"]) for item in value if item["host"] not in [f[0] for f in found]]
    return found


def conflicts(items: list[tuple[str, dict]]) -> list[str]:
    """Commands that two different pinned items provide (ADR 0150: the script stops, and conventions chooses one)."""
    by_command: dict[str, dict] = {}
    found = []
    for _, item in items:
        for command in item["commands"]:
            if command in by_command and by_command[command] != item:
                found.append(command)
            by_command.setdefault(command, item)
    return sorted(set(found))


def build_items(root: Path, project: str, platform_id: str, fetch: Fetcher, now: datetime.datetime,
                work: Path) -> list[Item]:
    """The archives and the hosts to show, each with its checks done."""
    items: list[Item] = []
    pinned = pinned_items(root)
    archive_hosts = {(urllib.parse.urlsplit(pin["url"]).hostname or "").lower()
                     for _, item in pinned for pin in item["platforms"].values()}
    for profile, item in pinned:
        pin = item["platforms"].get(platform_id)
        url = pin["url"] if pin else next(iter(item["platforms"].values()))["url"]
        commands = ", ".join(item["commands"])
        source_ok = all(under_publisher(p["url"], item["publisher"]) for p in item["platforms"].values())
        checks = [Check("入手元が発行元の場所か", "Source is the publisher's", "ok" if source_ok else "problem",
                        f"publisher {item['publisher']}", required=True)]
        if source_ok:  # nothing is fetched from a source that is not the publisher's
            checks += [check_waiting(item, url, fetch, now), check_hash(item, fetch, work)]
        if pin is None:
            checks.append(Check("このマシンの版があるか", "A pin for this machine", "problem", f"none for {platform_id}"))
        items.append(Item("archive", item_key(project, item), f"{item['name']} {item['version']}",
                          f"{item['name']} {item['version']} を入れる（コマンド: {commands}）",
                          f"install {item['name']} {item['version']} (commands: {commands})", url,
                          f"パート {profile} の検査と、エージェントのコマンド。エージェントが書き換えられない場所に入れます",
                          f"part {profile}'s checks, and the agents' commands; installed where the agents cannot "
                          "change it", checks, item))
    for host, profile, purpose in project_hosts(root):
        known = host in archive_hosts
        checks = [Check("固定したファイルの入手元か", "Host of a pinned archive", "ok" if known else "not_checked",
                        "" if known else "what is sent there is not checked")]
        items.append(Item("host", host, host, f"{host} への接続を許す", f"allow connections to {host}",
                          f"パート {profile} のプロファイル", f"{purpose}（パート {profile} の道具）",
                          f"{purpose} (part {profile}'s tools)", checks, {"host": host}))
    return items


def show(items: list[Item], write: Callable[[str], None]) -> None:
    """The list, for someone who sees it for the first time: each item, what it is, where it comes from, what it is
    for, and each check in plain words, in Japanese and English."""
    write(f"確かめが要るものが {len(items)} 件あります。1 件ずつ、入れてよいか（つないでよいか）を聞きます。")
    write(f"{len(items)} item(s) need your approval. You are asked about each one.")
    for number, item in enumerate(items, start=1):
        write("")
        write(plain(f"[{number}/{len(items)}] {item.title}"))
        write(plain(f"  何を / What:       {item.what_ja}"))
        write(plain(f"                     {item.what_en}"))
        write(plain(f"  どこから / From:   {item.source}"))
        write(plain(f"  何に使う / For:    {item.for_ja}"))
        write(plain(f"                     {item.for_en}"))
        write("  確かめた結果 / Checks:")
        for check in item.checks:
            ja, en = WORDS[check.status]
            detail = f" ({check.detail})" if check.detail else ""
            write(plain(f"    - {check.what_ja}: {ja}"))
            write(plain(f"      {check.what_en}: {en}{detail}"))
        if item.blocked():
            write("  → 問題があるか、確かめられなかったので、今は認められません。時間をおいて始め直すか、タスクを "
                  "conventions に戻してください。")
            write("  → This cannot be approved now: a check found a problem or could not be done. Start again later, "
                  "or send the task back to conventions.")


# --- Asking ----------------------------------------------------------------------------------------------------------


def review(root: Path, project: str, sandbox: dict, ask_again: bool, ask: Callable[[str], bool],
           record: Callable[[Callable[[dict], None]], None], write: Callable[[str], None],
           fetch: Fetcher | None = None, now: datetime.datetime | None = None, platform_id: str | None = None) -> None:
    """Show what the project's profiles pin and the hosts they name that the sandbox file has not answered (all of them
    with ask_again), with the checks done, and ask yes or no for each item that can be approved (ADR 0150)."""
    platform_id = platform_id or platform_name()
    clash = conflicts(pinned_items(root))
    if clash:
        raise ValueError("two pinned items provide " + ", ".join(clash) + ": conventions chooses one")
    answers = sandbox.setdefault("environment", {})
    for key in ("approved", "declined"):
        if not isinstance(answers.get(key), list):
            answers[key] = []
    hosts = sandbox["hosts"]

    def answered(item: Item) -> bool:
        if item.kind == "archive":
            return item.key in answers["approved"] or item.key in answers["declined"]
        return item.key in hosts["approved"] or item.key in hosts["declined"]

    with tempfile.TemporaryDirectory(prefix="keyturn-check-") as work:
        pending = [item for item in build_items(root, project, platform_id, fetch or Fetcher(), now or now_utc(),
                                                Path(work)) if ask_again or not answered(item)]
    if not pending:
        return
    show(pending, write)
    write("")
    for number, item in enumerate(pending, start=1):
        if item.blocked():
            continue
        question = (f"[{number}/{len(pending)}] {item.title}: 入れてよいですか / install it?" if item.kind == "archive"
                    else f"[{number}/{len(pending)}] {item.title}: 接続を許しますか / allow it?")
        yes = ask(plain(question))
        record(_answer(item, yes))


def _answer(item: Item, yes: bool) -> Callable[[dict], None]:
    def change(data: dict) -> None:
        group = data.setdefault("environment", {}) if item.kind == "archive" else data["hosts"]
        for key in ("approved", "declined"):
            group[key] = [value for value in group.get(key, []) if value != item.key]
        group["approved" if yes else "declined"].append(item.key)
    return change


# --- Installing, and the session's PATH -----------------------------------------------------------------------------


def install(item: dict, platform_id: str, fetch: Fetcher, root: Path | None = None) -> Path:
    """Download the machine's archive into a new private folder and unpack it into its installed folder. Raises
    pinned_environment.UnpackError or OSError."""
    pin = item["platforms"][platform_id]
    destination = pinned_environment.installed_folder(pin["sha256"], root)
    if destination.is_dir() and not destination.is_symlink():
        return destination
    with tempfile.TemporaryDirectory(prefix="keyturn-download-") as folder:
        archive = Path(folder) / "archive"
        if not fetch.download(pin["url"], archive):
            raise OSError(f"{pin['url']} could not be downloaded")
        return pinned_environment.unpack(archive, pin["sha256"], destination)


def session_path(root: Path, platform_id: str, approved: set[str], project: str,
                 environments: Path | None = None) -> list[str]:
    """The commands folders of the approved, installed archives, for the front of the session's PATH."""
    folders: list[str] = []
    for _, item in pinned_items(root):
        pin = item["platforms"].get(platform_id)
        if pin is None or item_key(project, item) not in approved:
            continue
        folder = pinned_environment.installed_folder(pin["sha256"], environments) / pin["folder"]
        if folder.is_dir() and str(folder) not in folders:
            folders.append(str(folder))
    return folders


# --- The line for deliver -------------------------------------------------------------------------------------------


def report(root: Path, home: Path, platform_id: str | None = None) -> str:
    """One line for check_settings.py: `environment: ready`, `environment: none`, or `environment: pending (<items>)`,
    what a `conventions` commit pinned that this machine has not installed (ADR 0150). Read inside the sandbox, where
    ~/.keyturn/ can be read."""
    import check_settings
    platform_id = platform_id or platform_name()
    try:
        items = pinned_items(root)
    except check_settings.CannotCheck as error:
        return f"environment: pending (cannot read the profiles: {error})"
    hosts = project_hosts(root)
    if not items and not hosts:
        return "environment: none (no project profile pins an archive or names a host)"
    import check_settings as settings
    answers = settings.read_json(home / ".keyturn" / "sandbox" / f"{settings.project_key(root)}.json") or {}
    approved_hosts = settings.list_at(answers, ("hosts", "approved")) + settings.list_at(answers, ("hosts", "declined"))
    environments = home / ".keyturn" / "environments"
    missing = [f"host {host} is not answered" for host, _, _ in hosts if host not in approved_hosts]
    approved = settings.list_at(answers, ("environment", "approved"))
    project = settings.project_key(root)
    for _, item in items:
        pin = item["platforms"].get(platform_id)
        if pin is None:
            missing.append(f"{item['name']} {item['version']} has no pin for {platform_id}")
        elif item_key(project, item) not in approved:
            missing.append(f"{item['name']} {item['version']} is not approved")
        elif not (environments / pin["sha256"]).is_dir():
            missing.append(f"{item['name']} {item['version']} is not installed")
    if missing:
        return (f"environment: pending ({'; '.join(missing)}): start the session again with start_session.py, and "
                "answer for each")
    return "environment: ready"


def platform_name() -> str:
    import platform
    system = platform.system().lower()
    machine = {"x86_64": "x64", "amd64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(platform.machine().lower(), "")
    return f"{system}_{machine}" if system in ("darwin", "linux") and machine else ""


def now_utc() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


