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

# ADR 0150's results: passed (ok), failed (problem), could not check, none published, not checked. "Exception" is not
# read yet: a newer release shows as a problem. What the list says for each is in the start script's messages, in the
# person's language.
BLOCKING = {"problem"}  # in every check; in a required one (the source, the hash), also could_not_check (ADR 0150)
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u061c\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]")


def plain(text: str) -> str:
    """Profile text as it is shown: a control character (a new line, an escape sequence) or a character that changes the
    direction or hides text is shown as `?`, so that what an agent wrote cannot draw a line or a result of its own."""
    return CONTROL.sub("?", text)


@dataclass
class Check:
    name: str  # "source", "waiting", "hash", "platform", or "host"
    status: str  # "ok", "problem", "could_not_check", "none_published", or "not_checked"
    reason: str = ""  # the message that says why, when the status is not ok; for a passed waiting check, the date
    values: dict = field(default_factory=dict)
    required: bool = False  # "could not check" blocks it too (ADR 0150: the source and the hash)


@dataclass
class Item:
    kind: str  # "archive" or "host"
    key: str
    value: dict  # the archive item as pinned, or {"host", "for"}
    profile: str
    checks: list[Check] = field(default_factory=list)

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
            if line.startswith("HTTP/"):
                found = None  # a new response: after redirects, only the final response's date counts
            name, _, value = line.partition(":")
            if name.strip().lower() == "last-modified":
                found = value.strip()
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
    date, _ = release_date(item, url, fetch)
    if date is None:
        return Check("waiting", "could_not_check", "pins_waiting_unknown")
    days = (now - date).days
    if days < WAITING_DAYS:
        return Check("waiting", "problem", "pins_waiting_new", {"days": days, "date": date.date()})
    return Check("waiting", "ok", "pins_waiting_ok", {"date": date.date()})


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
        return Check("hash", "problem", "pins_hash_wrong", {"platforms": ", ".join(wrong)}, True)
    if unreachable:
        return Check("hash", "could_not_check", "pins_hash_unreachable", {"platforms": ", ".join(unreachable)}, True)
    if downloaded:
        return Check("hash", "none_published", "pins_hash_none_published", {"platforms": ", ".join(downloaded)}, True)
    return Check("hash", "ok", required=True)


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


def reserved_problems(root: Path) -> list[str]:
    """Each command a part's project profile pins from an archive whose name keyturn's scripts run (ADR 0155)."""
    return [problem for name, data in project_data(root)
            for problem in pinned_environment.reserved_problems(f"profile {name}", data.get("environment"))]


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


def candidates(root: Path, project: str) -> list[Item]:
    """The archives and the hosts the project's profiles name, not checked yet."""
    items = [Item("archive", item_key(project, item), item, profile) for profile, item in pinned_items(root)]
    items += [Item("host", host, {"host": host, "for": purpose}, profile) for host, profile, purpose in project_hosts(root)]
    return items


def check_archive(item: Item, platform_id: str, fetch: Fetcher, now: datetime.datetime, work: Path) -> None:
    value = item.value
    source_ok = all(under_publisher(pin["url"], value["publisher"]) for pin in value["platforms"].values())
    item.checks = [Check("source", "ok" if source_ok else "problem", "" if source_ok else "pins_source_outside",
                         {"publisher": value["publisher"]}, True)]
    if source_ok:  # nothing is fetched from a source that is not the publisher's
        item.checks += [check_waiting_all(value, fetch, now), check_hash(value, fetch, work)]
    if platform_id not in value["platforms"]:
        item.checks.append(Check("platform", "problem", "pins_platform_missing", {"platform": platform_id}))


def archive_hosts(item: Item) -> set[str]:
    return {(urllib.parse.urlsplit(pin["url"]).hostname or "").lower() for pin in item.value["platforms"].values()}


def check_host(item: Item, vouched: set[str]) -> None:
    """A host passes when an archive that can be approved, or is approved, comes from it; else only its name is known."""
    known = item.key in vouched
    item.checks = [Check("host", "ok" if known else "not_checked")]


def build_items(root: Path, project: str, platform_id: str, fetch: Fetcher, now: datetime.datetime, work: Path,
                write_progress: Callable[[str], None] = lambda _: None, wanted: Callable[[Item], bool] = lambda _: True,
                approved: set[str] | None = None) -> list[Item]:
    """The items `wanted` keeps, each with its checks done; the others are neither checked nor fetched. A host is vouched
    for by an archive that is approved (`approved`, its keys) or that is checked here and can be approved."""
    every = candidates(root, project)
    items = [item for item in every if wanted(item)]
    vouched: set[str] = set()
    for item in every:
        if item.kind == "archive" and item.key in (approved or set()):
            vouched |= archive_hosts(item)
    for item in items:
        if item.kind == "archive":
            write_progress(f"{item.value['name']} {item.value['version']}")
            check_archive(item, platform_id, fetch, now, work)
            if not item.blocked():
                vouched |= archive_hosts(item)
    for item in items:
        if item.kind == "host":
            check_host(item, vouched)
    return items


def show_item(item: Item, number: int, count: int, say: Callable[..., str], write: Callable[[str], None]) -> None:
    """One item, short: what it is, where it comes from, what it is for, and the result; a reason per line when there
    is one; every URL (ADR 0150). In the person's language (the start script's messages)."""
    value = item.value
    if item.kind == "archive":
        write(plain(say("pins_archive", number=number, count=count, name=value["name"], version=value["version"],
                        commands=", ".join(value["commands"]))))
        hosts = ", ".join(sorted(archive_hosts(item)))
        write(plain(say("pins_from", hosts=hosts, publisher=value["publisher"])))
        write(plain(say("pins_for_archive", profile=item.profile)))
    else:
        write(plain(say("pins_host", number=number, count=count, host=value["host"])))
        write(plain(say("pins_for_host", purpose=value["for"], profile=item.profile)))
    reasons = [check for check in item.checks if check.status != "ok" and check.reason]
    if item.kind == "host":
        write(say("pins_host_vouched") if item.checks[0].status == "ok" else say("pins_host_name_only"))
    elif item.blocked():
        write(say("pins_result_problem"))
    elif reasons:
        write(say("pins_result_partly"))
    else:
        write(say("pins_result_ok"))
    for check in reasons:
        write(plain("    - " + say(check.reason, **check.values)))
    for check in item.checks:  # the release date, which the list shows when its check passed too (ADR 0150)
        if check.name == "waiting" and check.status == "ok" and check.reason:
            write(plain("    - " + say(check.reason, **check.values)))
    if item.kind == "archive":
        write(say("pins_urls"))
        for platform, pin in sorted(value["platforms"].items()):
            write(plain(f"    {platform}: {pin['url']}"))
        if not item.blocked():
            write(say("pins_publisher_note"))


# --- Asking ----------------------------------------------------------------------------------------------------------


def review(root: Path, project: str, sandbox: dict, ask_again: bool, ask: Callable[[str], bool],
           record: Callable[[Callable[[dict], None]], None], write: Callable[[str], None], say: Callable[..., str],
           fetch: Fetcher | None = None, now: datetime.datetime | None = None, platform_id: str | None = None) -> None:
    """Check and show what the project's profiles pin and the hosts they name that the sandbox file has not answered (all
    of them with ask_again), and ask yes or no for each that can be approved (ADR 0150). An answered item is neither
    checked nor fetched; with nothing to answer, nothing is checked."""
    platform_id = platform_id or platform_name()
    now = now or now_utc()
    clash = conflicts(pinned_items(root))
    if clash:
        raise ValueError("two pinned items provide " + ", ".join(clash) + ": conventions chooses one")
    answers = sandbox.setdefault("environment", {})
    if not isinstance(answers, dict) or not all(isinstance(answers.get(key, []), list) for key in ("approved", "declined")):
        raise DamagedAnswers("environment")
    for key in ("approved", "declined"):
        answers.setdefault(key, [])
    hosts = sandbox["hosts"]

    def group(item: Item) -> dict:
        return answers if item.kind == "archive" else hosts

    def answered(item: Item) -> bool:
        return item.key in group(item)["approved"] or item.key in group(item)["declined"]

    with tempfile.TemporaryDirectory(prefix="keyturn-check-") as work:
        pending = build_items(root, project, platform_id, fetch or Fetcher(), now, Path(work),
                              lambda what: write(say("pins_checking", what=what)),
                              lambda item: ask_again or not answered(item), set(answers["approved"]))
    if not pending:
        return
    write(say("pins_header", count=len(pending)))
    for number, item in enumerate(pending, start=1):
        write("")
        show_item(item, number, len(pending), say, write)
        if item.blocked():
            if item.key in group(item)["approved"]:
                if any(check.status in BLOCKING for check in item.checks):
                    # Checked again (--ask-again) and a check found a problem: a release that fails a check is not
                    # taken, so the earlier approval goes, and the item is neither installed nor on the session's PATH
                    # until it is approved again.
                    write(say("pins_withdrawn"))
                    record(_withdraw(item, now))
                else:
                    # Only "could not check" (the network, for example): nothing was found against it, so the earlier
                    # approval stays, and the person is told (the maintainer's decision on #392).
                    write(say("pins_kept_unchecked"))
                    record(_recheck(item, now))
            continue
        now_note = (say("now_allowed") if item.key in group(item)["approved"] else
                    say("now_declined") if item.key in group(item)["declined"] else "")
        yes = ask(say("pins_question_archive" if item.kind == "archive" else "pins_question_host") + now_note)
        record(_answer(item, yes, now))


class DamagedAnswers(Exception):
    """The sandbox file's answers for the pins are not in the form the script writes."""


def _answer(item: Item, yes: bool, now: datetime.datetime) -> Callable[[dict], None]:
    """The answer, and what the checks found when it was given, with the time, for the delivery report to name what was
    approved without every check passing (ADR 0150; the report reads it in PR 3 of #133)."""
    def change(data: dict) -> None:
        group = data.setdefault("environment", {}) if item.kind == "archive" else data["hosts"]
        for key in ("approved", "declined"):
            group[key] = [value for value in group.get(key, []) if value != item.key]
        group["approved" if yes else "declined"].append(item.key)
        checked = data.setdefault("environment", {}).setdefault("checked", {})
        checked[item.key] = {"kind": item.kind, "answer": "approved" if yes else "declined",
                             "at": now.strftime("%Y-%m-%dT%H:%MZ"),
                             "results": {check.name: check.status for check in item.checks}}
    return change


def _withdraw(item: Item, now: datetime.datetime) -> Callable[[dict], None]:
    """An earlier approval taken back, because the item fails a check now, with what the checks found and when."""
    def change(data: dict) -> None:
        group = data.setdefault("environment", {}) if item.kind == "archive" else data["hosts"]
        group["approved"] = [value for value in group.get("approved", []) if value != item.key]
        checked = data.setdefault("environment", {}).setdefault("checked", {})
        checked[item.key] = {"kind": item.kind, "answer": "withdrawn", "at": now.strftime("%Y-%m-%dT%H:%MZ"),
                             "results": {check.name: check.status for check in item.checks}}
    return change


def _recheck(item: Item, now: datetime.datetime) -> Callable[[dict], None]:
    """An approval kept though a check could not be done again: still approved, with the latest results and when, so
    that the delivery report names what the latest check could not do (ADR 0155)."""
    def change(data: dict) -> None:
        checked = data.setdefault("environment", {}).setdefault("checked", {})
        checked[item.key] = {"kind": item.kind, "answer": "approved", "at": now.strftime("%Y-%m-%dT%H:%MZ"),
                             "results": {check.name: check.status for check in item.checks}}
    return change


# --- Installing, and the session's PATH -----------------------------------------------------------------------------


def install(item: dict, platform_id: str, fetch: Fetcher, root: Path | None = None) -> tuple[Path, bool]:
    """Download the machine's archive into a new private folder and unpack it into its installed folder, unless it is
    installed already. Returns the folder, and whether it was installed now. Raises pinned_environment.UnpackError or
    OSError."""
    pin = item["platforms"][platform_id]
    destination = pinned_environment.installed_folder(pin["sha256"], root)
    if destination.is_dir() and not destination.is_symlink():
        return destination, False
    with tempfile.TemporaryDirectory(prefix="keyturn-download-") as folder:
        archive = Path(folder) / "archive"
        if not fetch.download(pin["url"], archive):
            raise OSError(f"{pin['url']} could not be downloaded")
        return pinned_environment.unpack(archive, pin["sha256"], destination), True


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
    on_path = os.environ.get("PATH", "") if path is None else path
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
        else:
            folder = environments / pin["sha256"] / pin["folder"]
            other = [command for command in item["commands"]
                     if shutil.which(command, path=on_path) != str(folder / command)]
            if other:
                missing.append(f"{name} is installed, but this session finds {', '.join(other)} elsewhere first")
    if blocked:
        return (f"environment: pending ({'; '.join(blocked + missing)}): conventions changes the pins")
    if missing:
        return (f"environment: pending ({'; '.join(missing)}): start the session again with start_session.py, and "
                "answer for each; an item whose checks found a problem is not asked, and conventions changes it")
    return "environment: ready"


def report_notes(root: Path, home: Path) -> list[str]:
    """Lines for the delivery report's "What was not verified" (ADR 0153): each pin or host the maintainer approved
    without every check passing, with what the checks found, and each tool a project profile leaves to a person."""
    import check_settings as settings
    try:
        answers = settings.read_json(home / ".keyturn" / "sandbox" / f"{settings.project_key(root)}.json") or {}
        data = project_data(root)
    except settings.CannotCheck as error:
        return [plain(f"environment note: cannot read the approvals or the profiles ({error}), so what was approved "
                      "without every check passing is not known")]
    checked = answers.get("environment", {}).get("checked", {}) if isinstance(answers.get("environment"), dict) else {}
    checked = checked if isinstance(checked, dict) else {}
    approved = set(settings.list_at(answers, ("environment", "approved")))
    hosts_approved = set(settings.list_at(answers, ("hosts", "approved")))
    project = settings.project_key(root)

    def not_passed(key: str) -> str:
        record = checked.get(key)
        results = record.get("results") if isinstance(record, dict) else None
        if not isinstance(results, dict):
            return "what the checks found was not recorded"
        return ", ".join(f"{name}: {status}" for name, status in sorted(results.items()) if status != "ok")

    notes: list[str] = []
    for _, item in pinned_items(root):
        key = item_key(project, item)
        if key in approved and (found := not_passed(key)):
            notes.append(f"environment note: {item['name']} {item['version']} was approved without every check passing "
                         f"({found})")
    for host, profile, purpose in project_hosts(root):
        if host in hosts_approved and (found := not_passed(host)):
            notes.append(f"environment note: host {host} ({purpose}, profile {profile}) was approved without every "
                         f"check passing ({found})")
    for name, profile in data:
        value = profile.get("environment")
        if value is None or pinned_environment.environment_problems(f"profile {name}", value):
            continue
        for item in value["installed"]:
            if any(f" {item['name']} {item['version']} (" in note for note in notes):
                continue  # one note for a tool that two parts leave to a person
            notes.append(f"environment note: {item['name']} {item['version']} (profile {name}) is installed by a person: "
                         "only the version it says is checked, not where it came from or its contents")
    return [plain(note) for note in notes]


def platform_name() -> str:
    import platform
    system = platform.system().lower()
    machine = {"x86_64": "x64", "amd64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(platform.machine().lower(), "")
    return f"{system}_{machine}" if system in ("darwin", "linux") and machine else ""


def now_utc() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


