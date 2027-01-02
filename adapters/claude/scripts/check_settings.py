#!/usr/bin/env python3
"""Check that the credential settings of ADR 0088, and the sandbox of ADR 0132, are in place for the session that runs
keyturn (ADR 0125).

  check_settings.py

Run it as a command of the session, from the root of the project's repository: it reads the environment the session
gives its commands, and the settings files Claude Code reads.

- The environment: every variable that `environment-settings.json` sets has the value it sets, so the session was
  started with `claude --settings <that file>`. Skipped, and said so, when `CLAUDE_CODE_USE_BEDROCK` is set: the file
  is not used then (adapters/claude/README.md, "Credentials").
- The deny rules: every `Read` and `Edit` rule of a location under the home folder in `permission-settings.json` is in
  `permissions.deny` of a settings file Claude Code reads (managed, user, project, or local), or a rule there covers it.
- The sandbox (ADR 0132 to 0134, 0136 to 0138): the session was started with `start_session.py`, whose settings file has
  the sandbox on in strict mode, keyturn's hosts, every credential location of the deny rules in `denyRead`, and the
  gate's cache folder as the only folder it adds to `allowWrite`; no settings file weakens it (an excluded command, a
  weaker isolation, the credential preset `none`, every Unix socket, a folder or host added outside that file); a socket
  is open only when the task's "History" records the maintainer's decision; the usage records' folder is outside every
  folder sandboxed commands may write, and an `Edit` deny rule covers it; and a write there from this command is refused,
  so the sandbox is on. With Docker's socket open, it prints `docker socket: open`.
- Managed settings (#376, ADR 0149): it reads every managed source Claude Code's documentation names, as if each
  applied: the server-managed settings' cache (`remote-settings.json` in Claude Code's folder), the configuration
  profiles of `com.anthropic.claudecode` (macOS), the managed file, and the `*.json` files of `managed-settings.d/`
  next to it. One it cannot read is not a stop: it prints `managed settings not checked: <why>` for each, and the
  delivery report says so.
- When it passes, it also prints the profiles' hosts the maintainer declined, with how to allow one
  (`sandbox hosts declined: ...`), and the browser server the session has, or why it has none, against the version the
  parts' lock files name (`browser server: ...`, ADR 0135), and whether what the project profiles pin and the hosts
  they name are answered and installed, and each pinned command is the one this session finds first (`environment: ready`, `none (...)`, or `pending (...)`, ADR 0150), for `deliver`.

It never opens a credential file, and never asks for one to be read: a missing rule would let the read succeed and
show the value (the maintainer's decision on #258).

Exit codes:
  0  both are in place (or only the environment is skipped, with its reason on stdout)
  1  something is missing: one line on stdout for each, starting with `missing:`
  2  the check could not run: a settings file of the user or the project it cannot read as Claude Code does (a
     managed source it cannot read is named instead, ADR 0149), keyturn's own files missing, or
     a folder other than the repository's root (or no repository, or no Git)
"""

from __future__ import annotations

import errno
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import platform
import plistlib
import pwd
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import browser_server  # noqa: E402
import environment_pins  # noqa: E402

ADAPTER = Path(__file__).resolve().parent.parent
ENVIRONMENT = ADAPTER / "environment-settings.json"
PERMISSIONS = ADAPTER / "permission-settings.json"
# The variable the session's settings file sets to its own path (start_session.py).
SESSION_VARIABLE = "KEYTURN_SANDBOX_SETTINGS"
# The decision that opens Docker's socket, on a resume line of the task's "History" (ADR 0134).
SOCKET_DECISION = "Docker's socket opened, by the maintainer's decision"
# What weakens the sandbox in any settings file: (keys, the value that weakens it, or None for any value that is set).
WEAKENING = [
    (("excludedCommands",), None), (("enableWeakerNetworkIsolation",), True), (("enableWeakerNestedSandbox",), True),
    (("allowNestedUserNamespaces",), True), (("allowAppleEvents",), True), (("credentials", "preset"), "none"),
    (("filesystem", "disabled"), True), (("filesystem", "allowRead"), None), (("network", "allowAllUnixSockets"), True),
    (("network", "httpProxyPort"), None), (("network", "socksProxyPort"), None),
]
# What only the session's file may set: added folders, hosts, and sockets.
SESSION_ONLY = [("filesystem", "allowWrite"), ("network", "allowedDomains"), ("network", "allowUnixSockets")]
# What the session's file sets, and what a managed file would override.
STRICT = [(("enabled",), True), (("failIfUnavailable",), True), (("allowUnsandboxedCommands",), False),
          (("network", "strictAllowlist"), True)]
# Where sandboxed commands may write besides the working directory, $TMPDIR, and allowWrite (Claude Code's documentation,
# 2026-12-30, ADR 0137).
TOOL_WRITABLE = ("/tmp/claude", "~/.npm/_logs")
HOSTS_HEADING = "## Network hosts"
HOST_RE = re.compile(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+")
# The managed settings sources Claude Code reads (its documentation, "Managed settings" and "Server-managed settings",
# checked on Claude Code 2.1.352, 2027-01-02, #376). A managed key wins over every other settings file, and, by default,
# only the highest source that sets one applies; every source is checked here, as if it applied.
MANAGED = {
    "Darwin": Path("/Library/Application Support/ClaudeCode/managed-settings.json"),
    "Linux": Path("/etc/claude-code/managed-settings.json"),
}
# The drop-in folder next to the managed file: its *.json files, merged after it in alphabetical order; hidden files
# and other names are ignored.
DROP_INS = "managed-settings.d"
# macOS configuration profiles (MDM) of the preference domain com.anthropic.claudecode: the computer's, and the user's.
# The documentation names the domain, not the files: these are where macOS keeps a managed domain's settings, keyturn's
# reading of it. A domain's settings given another way (the user's own ~/Library/Preferences) are not seen.
MANAGED_PLISTS = {
    "Darwin": [Path("/Library/Managed Preferences/com.anthropic.claudecode.plist"),
               Path("/Library/Managed Preferences/{user}/com.anthropic.claudecode.plist")],
}
# The cache of the server-managed settings, in Claude Code's folder, applied at startup for 24 hours after a fetch.
REMOTE_CACHE = "remote-settings.json"


class CannotCheck(Exception):
    pass


def read_json(path: Path) -> dict | None:
    """A settings file, or None when there is none. One that is not a JSON object cannot be checked."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as error:
        raise CannotCheck(f"{path} cannot be read: {error.strerror or error}") from None
    except UnicodeDecodeError:
        raise CannotCheck(f"{path} is not UTF-8") from None
    try:
        data = json.loads(text)
    except ValueError as error:
        raise CannotCheck(f"{path} is not JSON: {error}") from None
    if not isinstance(data, dict):
        raise CannotCheck(f"{path} is not a JSON object")
    return data


def uses_bedrock() -> bool:
    return os.environ.get("CLAUDE_CODE_USE_BEDROCK", "").strip().lower() in ("1", "true", "yes", "on")


def gate_cache_folder() -> Path:
    """The gate's cache folder, as the gate itself resolves it (ADR 0138)."""
    source = ADAPTER.parent.parent / "gates" / "gate.py"
    if not source.is_file():
        raise CannotCheck("keyturn's gates/gate.py is missing")
    loader = importlib.machinery.SourceFileLoader("keyturn_gate", str(source))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    if spec is None:
        raise CannotCheck("keyturn's gates/gate.py cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # its dataclasses look their module up there
    try:
        loader.exec_module(module)
    finally:
        del sys.modules[spec.name]
    return module.cache_folder()


def current_task(root: Path) -> str | None:
    branch = subprocess.run(["git", "-C", str(root), "branch", "--show-current"], capture_output=True, text=True)
    name = branch.stdout.strip()
    return name[len("task/"):] if branch.returncode == 0 and name.startswith("task/") else None


def socket_approved(root: Path, task: str) -> bool:
    """Whether the task's state file at HEAD has the maintainer's decision to open Docker's socket in its "History"."""
    shown = subprocess.run(["git", "-C", str(root), "show", f"HEAD:keyturn/internal/state/{task}.md"],
                           capture_output=True, text=True)
    if shown.returncode != 0:
        return False
    history = shown.stdout.split("\n## History", 1)
    return len(history) == 2 and any(line.startswith("- ") and SOCKET_DECISION in line
                                     for line in history[1].split("\n## ", 1)[0].splitlines())


def records_folder(home: Path) -> Path:
    """The usage records' folder (ADR 0137): ~/.keyturn, or that of KEYTURN_USAGE_FILE."""
    named = os.environ.get("KEYTURN_USAGE_FILE")
    return Path(named).parent if named else home / ".keyturn"


def value_at(data: object, keys: tuple) -> object:
    for key in keys:
        if not isinstance(data, dict):
            return None
        data = data.get(key)
    return data


def list_at(data: object, keys: tuple) -> list:
    value = value_at(data, keys)
    return value if isinstance(value, list) else []


def expand(path: str, home: Path, root: Path) -> Path:
    if path.startswith("~/"):
        return (home / path[2:]).resolve()
    if path.startswith("//"):
        return Path(path[1:]).resolve()
    return Path(path).resolve() if path.startswith("/") else (root / path).resolve()


def inside(path: Path, folder: Path) -> bool:
    return path == folder or folder in path.parents


def project_key(root: Path) -> str:
    """The name of the project's sandbox file under ~/.keyturn/sandbox/, from its root (ADR 0133)."""
    return hashlib.sha256(str(root.resolve()).encode("utf-8")).hexdigest()[:16]


def session_cache(cache: Path, key: str, folder: str) -> Path:
    """Where a profile's cache goes in a project's sessions: <gate's cache>/session/<project's key>/<folder> (ADR 0141)."""
    return cache / "session" / key / folder


def git_show(root: Path, path: str, commit: str = "HEAD") -> str | None:
    result = subprocess.run(["git", "-C", str(root), "show", f"{commit}:{path}"], capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else None


STATE_COMMIT_RE = re.compile(r"- `([0-9a-f]{7,40})`: ([a-z-]+), round [1-9][0-9]*")
PROJECT_PROFILES = "keyturn/internal/profiles"


def git_ok(root: Path, *args: str) -> str | None:
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None


def reference_commit(root: Path) -> str:
    """Where the project's configuration and profiles are read (ADR 0150): the newest commit that the task's state file at
    HEAD lists as `conventions`', or else the commit the branch left the default branch from, or HEAD off any task. So a
    change another role committed to a profile is never offered for approval before the gate fails it."""
    head = git_ok(root, "rev-parse", "HEAD") or "HEAD"
    task = current_task(root)
    if task is None:
        return head
    state = git_show(root, f"keyturn/internal/state/{task}.md") or ""
    section = state.split("\n## Commits", 1)[1].split("\n## ", 1)[0] if "\n## Commits" in state else ""
    listed = [found.group(1) for line in section.splitlines() if (found := STATE_COMMIT_RE.match(line.strip()))
              and found.group(2) == "conventions"]
    def ancestor(older: str, newer: str) -> bool:
        return subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", older, newer],
                              capture_output=True).returncode == 0

    found = [full for sha in listed if (full := git_ok(root, "rev-parse", "--verify", "--quiet", f"{sha}^{{commit}}"))
             and ancestor(full, head)]
    newest = None
    for full in found:  # by ancestry, not by the list's order
        if newest is None or ancestor(newest, full):
            newest = full
    if newest:
        return newest
    default = git_ok(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    point = git_ok(root, "merge-base", head, default) if default else None
    if point is None:  # never HEAD on a task branch (ADR 0150)
        raise CannotCheck("the default branch is not known, so the task's profiles cannot be read where the task branch "
                          "left it: run git remote set-head origin --auto, and start again")
    return point


def profile_at(root: Path, name: str, commit: str) -> tuple[dict | None, bool]:
    """A part's profile, found as the gate finds it (ADR 0131): the project's at `commit` when it is there, or else
    keyturn's. (None, project) when it cannot be read as a JSON object."""
    text = git_show(root, f"{PROJECT_PROFILES}/{name}/profile.json", commit)
    if text is not None:
        if (ADAPTER.parent.parent / "profiles" / name / "profile.json").exists():  # as the gate: both is an error
            raise CannotCheck(f"profile {name}: both {PROJECT_PROFILES}/{name}/profile.json and keyturn's "
                              f"profiles/{name}/profile.json are there; rename the project's, and start again")
        try:
            data = json.loads(text)
        except ValueError:
            return None, True
        return (data if isinstance(data, dict) else None), True
    try:
        data = read_json(ADAPTER.parent.parent / "profiles" / name / "profile.json")
    except CannotCheck:
        return None, False
    return data, False


def project_profiles(root: Path) -> list[str]:
    """The profile names of the parts in keyturn/config.json at the reference commit (ADR 0150)."""
    text = git_show(root, "keyturn/config.json", reference_commit(root))
    try:
        data = json.loads(text) if text else {}
    except ValueError:
        raise CannotCheck("keyturn/config.json at the reference commit is not JSON: fix it, and start again") from None
    parts = data.get("parts", []) if isinstance(data, dict) else []
    parts = parts if isinstance(parts, list) else []
    return sorted({part["profile"] for part in parts if isinstance(part, dict) and isinstance(part.get("profile"), str)
                   and re.fullmatch(r"[a-z0-9][a-z0-9-]*", part["profile"])})


def profile_hosts(root: Path) -> list[tuple[str, str]]:
    """(host, profile) for each host the project's parts' profiles name under "Network hosts", read at HEAD (ADR 0133).
    Until a project has its own profiles (#133, #134), these are keyturn's own profiles' READMEs."""
    plugin = ADAPTER.parent.parent
    found: list[tuple[str, str]] = []
    commit = reference_commit(root)
    for name in project_profiles(root):
        data, project = profile_at(root, name, commit)
        if project:  # a project's own profile: its `hosts` field (ADR 0150)
            hosts = data.get("hosts") if isinstance(data, dict) else None
            found += [(item["host"], name) for item in (hosts if isinstance(hosts, list) else [])
                      if isinstance(item, dict) and isinstance(item.get("host"), str) and HOST_RE.fullmatch(item["host"])
                      and (item["host"], name) not in found]
            continue
        readme = plugin / "profiles" / name / "README.md"
        if readme.is_file():
            found += [(host, name) for host in readme_hosts(readme.read_text(encoding="utf-8")) if (host, name) not in found]
    return found


def open_hosts(root: Path) -> set[str]:
    """The hosts of the project's parts' profiles marked `(open to anyone)` (readme_open_hosts)."""
    plugin = ADAPTER.parent.parent
    found: set[str] = set()
    for name in project_profiles(root):
        readme = plugin / "profiles" / name / "README.md"
        if readme.is_file():
            found |= set(readme_open_hosts(readme.read_text(encoding="utf-8")))
    return found


def profile_caches(root: Path) -> dict[str, str]:
    """The cache variables (name: folder) of the project's parts' profiles, read at HEAD, so that the tools the agents run
    in the sandbox keep their caches where sandboxed commands may write (ADR 0141)."""
    caches: dict[str, str] = {}
    commit = reference_commit(root)
    for name in project_profiles(root):
        data, _ = profile_at(root, name, commit)
        found = data.get("caches") if isinstance(data, dict) else None
        for variable, folder in (found.items() if isinstance(found, dict) else []):
            if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", variable) and re.fullmatch(r"[a-z0-9][a-z0-9-]*", str(folder)):
                caches[variable] = str(folder)
    return caches


def declined_hosts(root: Path, home: Path) -> list[str]:
    """The profiles' hosts the maintainer declined for this project, from its sandbox file."""
    answers = read_json(home / ".keyturn" / "sandbox" / f"{project_key(root)}.json") or {}
    declined = list_at(answers, ("hosts", "declined"))
    return [host for host, _ in profile_hosts(root) if host in declined]


def readme_open_hosts(text: str) -> list[str]:
    """The hosts of the "Network hosts" section marked `(open to anyone)`: anyone can make a place there to store files,
    so allowing one also opens a way for the agents to send files out (the maintainer's decision on #374)."""
    return [host for host in readme_hosts(text)
            if re.search(r"^- `" + re.escape(host) + r"` \(open to anyone\)", text, re.MULTILINE)]


def readme_hosts(text: str) -> list[str]:
    """The hosts listed (`- \\`host\\`: ...`) in a profile README's "Network hosts" section."""
    hosts, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.strip() == HOSTS_HEADING
            continue
        found = re.match(r"- `([^`]+)`", line) if inside else None
        if found and HOST_RE.fullmatch(found.group(1)):
            hosts.append(found.group(1))
    return hosts


def static_problems(root: Path, home: Path, session: dict, session_path: Path) -> list:
    """What in the session's settings file, or in another settings file, keeps the sandbox from being as ADR 0132 says."""
    problems = []
    box = session.get("sandbox") if isinstance(session.get("sandbox"), dict) else {}
    for keys, wanted in STRICT:
        if value_at(box, keys) is not wanted:
            problems.append(f"the session's settings do not set sandbox.{'.'.join(keys)} to {json.dumps(wanted)}")
    shipped = read_json(ENVIRONMENT) or {}
    domains = list_at(box, ("network", "allowedDomains"))
    for host in list_at(shipped, ("sandbox", "network", "allowedDomains")):
        if host not in domains:
            problems.append(f"the session's settings do not allow keyturn's host {host}")
    answers = read_json(home / ".keyturn" / "sandbox" / f"{project_key(root)}.json") or {}
    declined = list_at(answers, ("hosts", "declined"))
    for host, profile in profile_hosts(root):
        if host not in domains and host not in declined:
            problems.append(f"the profile {profile}, which keyturn/config.json names, needs {host}, which you have not "
                            "answered for (ADR 0133)")
    env = session.get("env")
    for variable, folder in profile_caches(root).items():
        wanted = str(session_cache(gate_cache_folder().resolve(), project_key(root), folder))
        if not isinstance(env, dict) or env.get(variable) != wanted:
            problems.append(f"the session does not set {variable} to {wanted}, the project's own cache (ADR 0141)")
    hidden = [expand(str(path), home, root) for path in list_at(box, ("filesystem", "denyRead"))]
    for rule in required_rules():
        if rule.startswith("Read(~/"):
            path = expand(rule[5:-1].removesuffix("/**"), home, root)
            if not any(inside(path, folder) for folder in hidden):
                problems.append(f"sandbox.filesystem.denyRead does not hide {rule[5:-1].removesuffix('/**')}")
    writable = [expand(str(path), home, root) for path in list_at(box, ("filesystem", "allowWrite"))]
    if writable != [gate_cache_folder().resolve()]:
        problems.append(f"sandbox.filesystem.allowWrite must be the gate's cache folder alone, {gate_cache_folder()}")
    sockets = value_at(box, ("network", "allowUnixSockets")) or []
    if sockets:
        task = current_task(root)
        if task is None or not socket_approved(root, task):
            problems.append("a Unix socket is open, and the task's History has no decision of the maintainer's to open it")
    sources, unread_groups = all_settings(root, home)
    files = [(path, data) for path, data, _, _ in sources]
    for path, data in [(session_path, session), *files]:
        other = value_at(data, ("sandbox",)) if data else None
        if not isinstance(other, dict):
            continue
        for keys, weak in WEAKENING:
            value = value_at(other, keys)
            if value is not None and value != [] and (weak is None or value == weak):
                problems.append(f"{path} sets sandbox.{'.'.join(keys)}, which weakens the sandbox: remove it")
        if path != session_path:
            for keys in SESSION_ONLY:
                if value_at(other, keys):
                    problems.append(f"{path} sets sandbox.{'.'.join(keys)}: only the session's settings file may add them")
    for path, data, managed, _ in sources:
        if managed and isinstance(value_at(data, ("sandbox",)), dict):
            for keys, wanted in STRICT:
                value = value_at(data, ("sandbox", *keys))
                if value is not None and value is not wanted:
                    problems.append(f"{path} sets sandbox.{'.'.join(keys)} to {json.dumps(value, default=str)}, over the session's settings")
    records = records_folder(home).resolve()
    tmp = os.environ.get("TMPDIR") or tempfile.gettempdir()
    may_write = [root.resolve(), *writable, *(expand(path, home, root) for path in TOOL_WRITABLE), Path(tmp).resolve()]
    if hasattr(os, "getuid"):
        may_write.append(Path(f"/tmp/claude-{os.getuid()}").resolve())  # the folder the sandbox uses, as tried
    for kept in sorted({records, (home / ".keyturn").resolve()}):
        for folder in may_write:
            if inside(kept, folder) or inside(folder, kept):
                problems.append(f"{kept}, which holds the usage records or the sandbox's answers, and {folder}, where "
                                "sandboxed commands may write, overlap: keep them apart (ADR 0137)")
    rules = counted_rules(sources, unread_groups)
    for folder in {records, (home / ".keyturn").resolve()}:
        relative = f"~/{folder.relative_to(home.resolve())}" if inside(folder, home.resolve()) else "/" + str(folder)
        wanted = f"Edit({relative}/**)"
        if not any(covers(rule, wanted, home) for rule in rules):
            problems.append(f"no Edit deny rule covers {folder}: add {wanted} to permissions.deny (ADR 0137)")
    if not inside(session_path.resolve(), (home / ".keyturn").resolve()):
        problems.append(f"the session's settings file {session_path} is not under ~/.keyturn/, out of the agents' reach")
    return problems


def write_refused(folder: Path) -> bool:
    """Whether this command may not create a file in the folder: in the sandbox, it may not (ADR 0137)."""
    probe = folder / f".keyturn-sandbox-probe-{os.getpid()}"
    try:
        os.close(os.open(probe, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except OSError as error:
        return error.errno in (errno.EPERM, errno.EACCES, errno.EROFS)
    probe.unlink()
    return False


def sandbox_problems(root: Path, home: Path) -> tuple[list, bool, list]:
    """What keeps the session's sandbox from being as ADR 0132 says, whether Docker's socket is open, and the hosts its
    commands may reach, which the delivery report lists (ADR 0133)."""
    named = os.environ.get(SESSION_VARIABLE)
    if not named:
        return ["the session was not started with start_session.py, so it has no sandbox settings of keyturn's"], False, []
    path = Path(named)
    session = read_json(path)
    if session is None:
        raise CannotCheck(f"{path}, the session's settings file, is missing: start the session again with start_session.py")
    problems = static_problems(root, home, session, path)
    folder = records_folder(home)
    if not folder.is_dir():
        raise CannotCheck(f"{folder} is missing: start the session with start_session.py")
    if not write_refused(folder):
        problems.append(f"a command of this session could write in {folder}: the sandbox is not on")
    hosts = value_at(session, ("sandbox", "network", "allowedDomains"))
    return (problems, bool(value_at(session, ("sandbox", "network", "allowUnixSockets"))),
            [str(host) for host in hosts] if isinstance(hosts, list) else [])


def config_folder(home: Path) -> Path:
    return Path(os.environ["CLAUDE_CONFIG_DIR"]) if os.environ.get("CLAUDE_CONFIG_DIR") else home / ".claude"


def settings_files(root: Path, home: Path) -> list:
    """The settings files of the user and the project that Claude Code reads for a session in `root`."""
    config = config_folder(home)
    return [config / "settings.json", root / ".claude" / "settings.json", root / ".claude" / "settings.local.json"]


# The groups of managed sources, highest first. By default only the highest group that sets a policy key applies
# (managedSourcesBehavior "first-wins"); the managed file and its drop-ins are one group, merged.
GROUPS = ("remote", "profiles", "files")
# Keys that choose how the managed sources combine, not a policy of their own.
CONTROL_KEYS = {"managedSourcesBehavior", "wslInheritsWindowsSettings"}


def managed_paths(home: Path) -> tuple[list, list]:
    """Every managed settings source on this machine, highest first, as (path, group): the server-managed settings'
    cache, the configuration profiles (macOS), the managed file, and its drop-ins. And one line for each that is known
    to be there but cannot be read as a path (a drop-in folder it cannot list, a user with no login name)."""
    system = platform.system()
    paths, unread = [(config_folder(home) / REMOTE_CACHE, "remote")], []
    for path in MANAGED_PLISTS.get(system, []):
        if "{user}" in str(path):
            try:
                user = pwd.getpwuid(os.getuid()).pw_name  # the login, not $USER, which sudo or su may leave another's
            except KeyError:
                unread.append(("profiles", f"{path}: this user has no login name, so the user's profile is not found"))
                continue
            path = Path(str(path).replace("{user}", user))
        paths.append((path, "profiles"))
    managed = MANAGED.get(system)
    if managed is not None:
        paths.append((managed, "files"))
        folder = managed.parent / DROP_INS
        try:
            names = sorted(entry.name for entry in folder.iterdir())
        except (FileNotFoundError, NotADirectoryError):
            names = []  # Claude Code reads no drop-ins then
        except OSError as error:
            names = []
            unread.append(("files", f"{folder} cannot be listed: {error.strerror or error}"))
        paths += [(folder / name, "files") for name in names if name.endswith(".json") and not name.startswith(".")]
    return paths, unread


def read_managed(path: Path) -> dict | None:
    """A managed source's settings, or None when it is not there. One it cannot read raises CannotCheck."""
    try:
        folder = path.is_dir()
    except OSError as error:
        raise CannotCheck(f"{path} cannot be read: {error.strerror or error}") from None
    if folder:
        raise CannotCheck(f"{path} is a folder, not a file")
    if path.suffix == ".plist":
        try:
            with path.open("rb") as file:
                data = plistlib.load(file)
        except FileNotFoundError:
            return None
        except Exception as error:  # plistlib raises several kinds (ExpatError among them) on a file it cannot parse
            raise CannotCheck(f"{path} cannot be read: {getattr(error, 'strerror', None) or error}") from None
        if not isinstance(data, dict):
            raise CannotCheck(f"{path} is not a dictionary of settings")
        return data
    return read_json(path)


def managed_settings(home: Path) -> tuple[list, list, set]:
    """The managed sources read, as (path, settings, group, for_rules), one line for each that could not be read, and
    the groups with a source not read. The remote cache's layout is not documented: its whole file is checked for a
    value that weakens the sandbox, and its deny rules and policy are read from its "settings" object when it has one."""
    found, unread, groups = [], [], set()
    paths, problems = managed_paths(home)
    for group, line in problems:
        unread.append(line)
        groups.add(group)
    for path, group in paths:
        try:
            data = read_managed(path)
            if data is None:
                continue
            inner = data.get("settings") if group == "remote" else None
            entries = [(path, data, group, False), (path, inner, group, True)] if isinstance(inner, dict) else [
                (path, data, group, True)]
            for _, settings, _, for_rules in entries:
                if for_rules:
                    deny_rules(path, settings)  # a form Claude Code would not read is a source not read
        except CannotCheck as error:
            unread.append(str(error))
            groups.add(group)
            continue
        found += entries
    return found, unread, groups


def managed_rules(found: list, unread_groups: set) -> tuple[list, bool]:
    """The deny rules of the managed sources Claude Code applies, and whether they set allowManagedPermissionRulesOnly.

    By default ("first-wins") only the highest group that sets a policy key applies; a group above it that could not be
    read may be the one that applies, so then no managed rule counts. In the managed file's group, the files' lists are
    merged; of the two configuration profiles, one may stand for the other, so when both set deny rules only the rules
    of both count. With managedSourcesBehavior "merge" (set by a source, and "first-wins" by none), every group's rules
    count and the strictest lock applies. When the sources disagree, the stricter of each: the first group's rules, and
    a lock set anywhere."""
    # A value that is not text is read as neither mode, so the default, first-wins, applies.
    behaviors = {str(data.get("managedSourcesBehavior")) for _, data, _, for_rules in found if for_rules}
    merge = "merge" in behaviors
    lock_anywhere = any(data.get("allowManagedPermissionRulesOnly") is True for _, data, _, for_rules in found if for_rules)
    if merge and "first-wins" not in behaviors:
        rules = []
        for group in GROUPS:
            rules += group_rules(group, [(path, data) for path, data, where, for_rules in found
                                         if where == group and for_rules])
        return rules, lock_anywhere
    for group in GROUPS:
        if group in unread_groups:
            return [], merge and lock_anywhere
        entries = [(path, data) for path, data, where, for_rules in found if where == group and for_rules]
        if not any(set(data) - CONTROL_KEYS for _, data in entries):
            continue
        managed_only = any(data.get("allowManagedPermissionRulesOnly") is True for _, data in entries)
        return group_rules(group, entries), managed_only or (merge and lock_anywhere)
    return [], merge and lock_anywhere


def group_rules(group: str, entries: list) -> list:
    """The deny rules of one group of managed sources."""
    lists = [deny_rules(path, data) for path, data in entries]
    if group == "profiles":
        setting = [rules for (_, data), rules in zip(entries, lists)
                   if isinstance(data.get("permissions"), dict) and "deny" in data["permissions"]]
        return [rule for rule in setting[0] if all(rule in other for other in setting[1:])] if setting else []
    return [rule for rules in lists for rule in rules]


def counted_rules(sources: list, unread_groups: set) -> list:
    """The deny rules that count: the applied managed group's, and the user's and the project's unless that group sets
    allowManagedPermissionRulesOnly (Claude Code then ignores them)."""
    found = [source for source in sources if source[2] is not None]
    rules, managed_only = managed_rules(found, unread_groups)
    if not managed_only:
        rules += [rule for path, data, group, _ in sources if group is None for rule in deny_rules(path, data)]
    return rules


def all_settings(root: Path, home: Path) -> tuple[list, set]:
    """(path, settings, group, for_rules) for every settings source Claude Code reads for a session in `root` that this
    check could read: the managed sources first, then the user's and the project's (group None); and the managed
    groups with a source it could not read."""
    found, _, groups = managed_settings(home)
    return found + [(path, data, None, True) for path in settings_files(root, home)
                    if (data := read_json(path)) is not None], groups


def project_root() -> Path:
    """The folder the command runs in, which must be the root of the repository: Claude Code reads the project's
    settings from the folder the session started in, and keyturn's sessions start at the root."""
    cwd = Path.cwd()
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=False)
    except OSError as error:
        raise CannotCheck(f"git cannot start, so the repository's root is not known: {error.strerror or error}") from None
    if top.returncode != 0 or not top.stdout.strip():
        raise CannotCheck(f"{cwd} is not in a Git repository: run it from the repository's root")
    if Path(top.stdout.strip()).resolve() != cwd.resolve():
        raise CannotCheck(f"run it from the repository's root, {top.stdout.strip()}, not from {cwd}")
    return cwd


def required_rules() -> list:
    data = read_json(PERMISSIONS)
    if data is None:
        raise CannotCheck(f"{PERMISSIONS} is missing")
    return [rule for rule in deny_rules(PERMISSIONS, data) if rule.startswith(("Read(~/", "Edit(~/"))]


def deny_rules(path: Path, data: dict) -> list:
    """`permissions.deny` of a settings file. A form Claude Code would not read cannot be checked."""
    permissions = data.get("permissions", {})
    if not isinstance(permissions, dict):
        raise CannotCheck(f"{path}: permissions is not an object")
    deny = permissions.get("deny", [])
    if not isinstance(deny, list) or not all(isinstance(rule, str) for rule in deny):
        raise CannotCheck(f"{path}: permissions.deny is not a list of rules")
    return deny


def split(rule: str) -> tuple[str, str] | None:
    """`Read(~/.aws/**)` as ("Read", "~/.aws/**"); None for a rule of another form."""
    if not rule.endswith(")") or "(" not in rule:
        return None
    tool, _, pattern = rule[:-1].partition("(")
    return tool, pattern


def home_form(pattern: str, home: Path) -> str:
    """A path pattern with the home folder written as `~/`, as Claude Code reads `~/` and `//<home>/` the same."""
    absolute = "//" + str(home).strip("/") + "/"
    if pattern.startswith(absolute):
        return "~/" + pattern[len(absolute):]
    return pattern


def covers(rule: str, wanted: str, home: Path) -> bool:
    """Whether a deny rule denies at least what `wanted` denies: the same rule, or a `**` folder that holds it."""
    have, need = split(rule), split(wanted)
    if have is None or need is None or have[0] != need[0]:
        return False
    pattern, target = home_form(have[1], home), need[1]
    if pattern == target:
        return True
    if pattern.endswith("/**"):
        return target.startswith(pattern[:-2])
    return False


def missing_rules(root: Path, home: Path) -> list:
    deny = counted_rules(*all_settings(root, home))
    return [wanted for wanted in required_rules() if not any(covers(rule, wanted, home) for rule in deny)]


def environment() -> tuple[list, str | None]:
    """The variables that do not have the value the file sets, or why the environment is not checked."""
    if uses_bedrock():
        return [], "Claude Code runs through Amazon Bedrock, so the session runs without environment-settings.json's AWS variables, and the environment is not checked (README, Credentials)"
    data = read_json(ENVIRONMENT)
    if data is None:
        raise CannotCheck(f"{ENVIRONMENT} is missing")
    wrong = []
    for name, value in sorted((data.get("env") or {}).items()):
        if os.environ.get(name) != value:
            state = "not set" if name not in os.environ else "set to another value"  # never print the value itself
            wrong.append(f"{name} is {state} (environment-settings.json sets {value!r})")
    return wrong, None


def main(argv: list | None = None) -> int:
    if argv:
        print("check_settings: it takes no arguments", file=sys.stderr)
        return 2
    try:
        wrong, skipped = environment()
        root = project_root()
        rules = missing_rules(root, Path.home())
        sandbox, socket, hosts = sandbox_problems(root, Path.home())
    except CannotCheck as error:
        print(f"check_settings: {error}", file=sys.stderr)
        return 2
    _, unread, _ = managed_settings(Path.home())
    for line in unread:
        # Not a stop: the organization's settings may be kept from this user. deliver names it in the delivery report.
        print(f"managed settings not checked: {line}")
    for line in wrong:
        print(f"missing: environment: {line}: start the session again with start_session.py")
    for rule in rules:
        print(f"missing: deny rule {rule}, in permissions.deny of your user or project settings")
    for problem in sandbox:
        print(f"missing: sandbox: {problem}; then start the session again with start_session.py")
    if skipped:
        print(f"environment not checked: {skipped}")
    if wrong or rules or sandbox:
        return 1
    print("ok: the credential deny rules and the sandbox are in place" + ("" if skipped else ", and the environment settings too"))
    print("sandbox hosts: " + ", ".join(hosts))
    if socket:
        print("docker socket: open")
    declined = declined_hosts(root, Path.home())
    if declined:
        print(f"sandbox hosts declined: {', '.join(declined)} (a download from one of them fails: to allow it, start the "
              "session again with start_session.py --ask-again, and answer y for it)")
    print(browser_server.report(root))
    print(environment_pins.report(root, Path.home()))
    for note in environment_pins.report_notes(root, Path.home()):
        print(note)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
