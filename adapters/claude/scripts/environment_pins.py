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
import os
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
# Hosts where anyone can put files: never a publisher's domain by themselves (their subdomains neither).
SHARED_HOSTS = CODE_HOSTS | {"githubusercontent.com", "github.io", "gitlab.io", "storage.googleapis.com",
                             "s3.amazonaws.com", "amazonaws.com", "cloudfront.net", "blob.core.windows.net",
                             "sourceforge.net", "npmjs.org", "pypi.org", "pythonhosted.org"}
GITHUB_RELEASE = re.compile(r"^/([^/]+)/([^/]+)/releases/download/([^/]+)/([^/]+)$")

# The results, in plain words. Each is shown in Japanese and English.
# ADR 0150's results: passed, failed, could not check, none published, not checked ("exception" is not read yet: a newer
# release is shown as a problem).
WORDS = {
    "ok": ("問題なし", "no problem"),
    "problem": ("問題あり", "problem"),
    "could_not_check": ("確かめられなかった", "could not check"),
    "none_published": ("一部だけ確かめた", "partly checked"),
    "not_checked": ("確かめる方法がない", "no way to check"),
}
BLOCKING = {"problem"}  # in every check; in a required one (the source, the hash), also could_not_check (ADR 0150)
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u061c\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]")


def plain(text: str) -> str:
    """Profile text as it is shown: a control character (a new line, an escape sequence) or a character that changes the
    direction or hides text is shown as `?`, so that what an agent wrote cannot draw a line or a result of its own."""
    return CONTROL.sub("?", text)


@dataclass
class Check:
    what_ja: str
    what_en: str
    status: str
    detail: str = ""
    required: bool = False
    detail_ja: str = ""  # "could not check" blocks it too (ADR 0150: the source and the hash)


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
    segments = parts.path.split("/")
    if any(urllib.parse.unquote(segment) in (".", "..") or "/" in urllib.parse.unquote(segment) for segment in segments):
        return False  # curl would resolve a dot segment to another owner's path
    publisher = publisher.strip().lower().rstrip("/")
    if "/" in publisher:
        domain, _, path = publisher.partition("/")
        if domain in CODE_HOSTS and len(path.split("/")) != 2:
            return False  # on a code host, the owner and the repository
        return host == domain and parts.path.lower().startswith(f"/{path}/")
    if "." not in publisher or publisher in SHARED_HOSTS or any(publisher.endswith("." + shared) for shared in SHARED_HOSTS):
        return False  # a top-level domain, or a host where anyone can put files, is nobody's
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
    what = ("公開から 7 日たったか", "Waiting period (7 days)")
    if date is None:
        return Check(*what, "could_not_check", "the source gives no release date", detail_ja="公開日が分かりません")
    days = (now - date).days
    if days < WAITING_DAYS:
        return Check(*what, "problem", f"published {date.date()} ({days} days ago, {where})",
                     detail_ja=f"{date.date()} の公開で、まだ {days} 日です")
    return Check(*what, "ok", f"published {date.date()} ({where})", detail_ja=f"{date.date()} の公開")


def check_waiting_all(item: dict, fetch: Fetcher, now: datetime.datetime) -> Check:
    """The waiting period for every platform's archive: the worst result is shown (a problem, then could not check)."""
    results = [check_waiting(item, pin["url"], fetch, now) for _, pin in sorted(item["platforms"].items())]
    for status in ("problem", "could_not_check"):
        worst = [result for result in results if result.status == status]
        if worst:
            return worst[0]
    return results[0]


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
    what = ("中身が発行元の出したものと同じか（SHA-256）", "Same bytes as the publisher's (SHA-256)")

    def result(status: str, detail: str) -> Check:
        japanese = {"problem": "公式の値と合いません", "could_not_check": "ダウンロードできませんでした",
                    "none_published": "発行元が値を出していないので、ダウンロードしたものと比べただけです",
                    "ok": "発行元の出している値と合います"}[status]
        return Check(*what, status, detail, required=True, detail_ja=japanese)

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


def project_host_names(root: Path) -> set[str]:
    """Every host a project profile's `hosts` field names, even when the field is wrong (the gate stops on it then):
    such a host is never asked on its own, without the checks (ADR 0150)."""
    names: set[str] = set()
    for _, data in project_data(root):
        value = data.get("hosts")
        for entry in value if isinstance(value, list) else []:
            if isinstance(entry, dict) and isinstance(entry.get("host"), str):
                names.add(entry["host"])
    return names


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
                work: Path, write_progress: Callable[[str], None] = lambda _: None) -> list[Item]:
    """The archives and the hosts to show, each with its checks done. Downloads can take minutes: each item is said."""
    items: list[Item] = []
    pinned = pinned_items(root)
    archive_hosts: set[str] = set()
    for profile, item in pinned:
        pin = item["platforms"].get(platform_id)
        urls = "\n".join(f"{platform}: {value['url']}" for platform, value in sorted(item["platforms"].items()))
        commands = ", ".join(item["commands"])
        source_ok = all(under_publisher(p["url"], item["publisher"]) for p in item["platforms"].values())
        checks = [Check("発行元の場所から入れるか", "From the publisher's own place", "ok" if source_ok else "problem",
                        f"publisher {item['publisher']}", required=True, detail_ja=f"発行元: {item['publisher']}")]
        if source_ok:  # nothing is fetched from a source that is not the publisher's
            write_progress(f"{item['name']} {item['version']} を確かめています / checking {item['name']} {item['version']}")
            checks += [check_waiting_all(item, fetch, now), check_hash(item, fetch, work)]
        if pin is None:
            checks.append(Check("このマシン用があるか", "A pin for this machine", "problem", f"none for {platform_id}",
                                detail_ja=f"{platform_id} 用がありません"))
        items.append(Item("archive", item_key(project, item), f"{item['name']} {item['version']}",
                          f"{item['name']} {item['version']} を入れる（コマンド: {commands}）",
                          f"install {item['name']} {item['version']} (commands: {commands})", urls,
                          f"パート {profile} の検査と、エージェントのコマンド。エージェントが書き換えられない場所に入れます",
                          f"part {profile}'s checks, and the agents' commands; installed where the agents cannot "
                          "change it", checks, item))
        if not items[-1].blocked():  # only an item that can be approved vouches for its hosts
            archive_hosts |= {(urllib.parse.urlsplit(value["url"]).hostname or "").lower()
                              for value in item["platforms"].values()}
    for host, profile, purpose in project_hosts(root):
        known = host in archive_hosts
        checks = [Check("上のファイルの入手元か", "Where an archive above comes from", "ok" if known else "not_checked",
                        "" if known else "what is sent there or fetched from it is not checked",
                        detail_ja="" if known else "そこへ送るもの、そこから来るものは確かめていません")]
        items.append(Item("host", host, host, f"{host} への接続を許す", f"allow connections to {host}",
                          f"パート {profile} のプロファイル / part {profile}'s profile", f"{purpose}（パート {profile} の道具）",
                          f"{purpose} (part {profile}'s tools)", checks, {"host": host}))
    return items


def show(items: list[Item], write: Callable[[str], None]) -> None:
    """The list, for someone who sees it for the first time: each item, what it is, where it comes from, what it is
    for, and each check in plain words, in Japanese and English."""
    write(f"確かめが要るものが {len(items)} 件あります。確かめた結果を見て、1 件ずつ答えてください"
          "（問題のあるものは聞きません）。")
    write(f"{len(items)} item(s) need your answer. Read the results, and answer for each (one with a problem is not "
          "asked).")
    for number, item in enumerate(items, start=1):
        write("")
        write(plain(f"[{number}/{len(items)}] {item.title}"))
        write(plain(f"  何を / What:       {item.what_ja}"))
        write(plain(f"                     {item.what_en}"))
        for number_of_line, line in enumerate(item.source.split("\n")):
            write(plain(("  どこから / From:   " if number_of_line == 0 else "                     ") + line))
        write(plain(f"  何に使う / For:    {item.for_ja}"))
        write(plain(f"                     {item.for_en}"))
        write("  確かめた結果 / Checks:")
        for check in item.checks:
            ja, en = WORDS[check.status]
            detail = f" ({check.detail})" if check.detail else ""
            detail_ja = f"（{check.detail_ja}）" if check.detail_ja else ""
            write(plain(f"    - {check.what_ja}: {ja}{detail_ja}"))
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
    if not isinstance(answers, dict) or not all(isinstance(answers.get(key, []), list) for key in ("approved", "declined")):
        raise DamagedAnswers("environment")
    for key in ("approved", "declined"):
        answers.setdefault(key, [])
    hosts = sandbox["hosts"]

    def answered(item: Item) -> bool:
        if item.kind == "archive":
            return item.key in answers["approved"] or item.key in answers["declined"]
        return item.key in hosts["approved"] or item.key in hosts["declined"]

    with tempfile.TemporaryDirectory(prefix="keyturn-check-") as work:
        pending = [item for item in build_items(root, project, platform_id, fetch or Fetcher(), now or now_utc(),
                                                Path(work), write) if ask_again or not answered(item)]
    if not pending:
        return
    show(pending, write)
    write("")
    for number, item in enumerate(pending, start=1):
        if item.blocked():
            continue
        group = answers if item.kind == "archive" else hosts
        now_note = (" （今は許可 / now: approved）" if item.key in group["approved"] else
                    " （今は不許可 / now: declined）" if item.key in group["declined"] else "")
        question = (f"[{number}/{len(pending)}] {item.title}: 入れてよいですか / install it?" if item.kind == "archive"
                    else f"[{number}/{len(pending)}] {item.title}: 接続を許しますか / allow it?") + now_note
        yes = ask(plain(question))
        record(_answer(item, yes))


class DamagedAnswers(Exception):
    """The sandbox file's answers for the pins are not in the form the script writes."""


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


def report(root: Path, home: Path, platform_id: str | None = None, environments: Path | None = None,
           path: str | None = None) -> str:
    """One line for check_settings.py: `environment: ready`, `environment: none (...)`, or `environment: pending (...)`:
    what a `conventions` commit pinned or named that this session does not have (ADR 0150). Run inside the session, so
    an archive is ready only when its folder is on this session's PATH, not only installed."""
    import check_settings as settings
    platform_id = platform_id or platform_name()
    try:
        items, hosts = pinned_items(root), project_hosts(root)
        answers = settings.read_json(home / ".keyturn" / "sandbox" / f"{settings.project_key(root)}.json") or {}
    except settings.CannotCheck as error:
        return f"environment: pending (cannot read: {error}): fix it, and start the session again with start_session.py"
    if not items and not hosts:
        return "environment: none (no project profile pins an archive or names a host)"
    environments = environments or pinned_environment.environments_root()
    on_path = (os.environ.get("PATH", "") if path is None else path).split(os.pathsep)
    answered_hosts = settings.list_at(answers, ("hosts", "approved")) + settings.list_at(answers, ("hosts", "declined"))
    approved = settings.list_at(answers, ("environment", "approved"))
    declined = settings.list_at(answers, ("environment", "declined"))
    project = settings.project_key(root)
    missing = [f"host {host} is not answered" for host, _, _ in hosts if host not in answered_hosts]
    blocked = []
    for _, item in items:
        pin = item["platforms"].get(platform_id)
        key = item_key(project, item)
        name = f"{item['name']} {item['version']}"
        if pin is None:
            blocked.append(f"{name} has no pin for {platform_id}")
        elif key in declined:
            missing.append(f"{name} was declined (start_session.py --ask-again asks again)")
        elif key not in approved:
            missing.append(f"{name} is not approved (its checks may have found a problem)")
        elif not (environments / pin["sha256"] / pin["folder"]).is_dir():
            missing.append(f"{name} is not installed")
        elif str(environments / pin["sha256"] / pin["folder"]) not in on_path:
            missing.append(f"{name} is installed, but not on this session's PATH")
    if blocked:
        return (f"environment: pending ({'; '.join(blocked + missing)}): conventions changes the pins")
    if missing:
        return (f"environment: pending ({'; '.join(missing)}): start the session again with start_session.py, and "
                "answer for each; an item whose checks found a problem is not asked, and conventions changes it")
    return "environment: ready"


def platform_name() -> str:
    import platform
    system = platform.system().lower()
    machine = {"x86_64": "x64", "amd64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(platform.machine().lower(), "")
    return f"{system}_{machine}" if system in ("darwin", "linux") and machine else ""


def now_utc() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


