#!/usr/bin/env python3
"""keyturn's gate: run a project's stack-profile checks and the guardrail checks on a Git range. See ADR 0028.

Usage (from inside the project's repository; the base and the head are checked out in shared clones in a temporary folder,
so only committed files count, and nothing is written in the repository, ADR 0138):
  gate.sh --base REV [--head REV] [--others ROLE:COMMIT ...] [--evidence-task TASK] [--log FILE] [--profiles DIR] [--timeout-minutes N]
  gate.sh --task TASK --default-branch REV [--head REV] [--log FILE] [--profiles DIR] [--timeout-minutes N]
    (a task run by deliver, as in CI: the base and the other roles' commits are found from the branch and its state
    file, ADR 0043)

The profile of each part in keyturn/config.json's "parts" is the project's keyturn/internal/profiles/<name>/profile.json,
or else keyturn's own profiles/<name>/profile.json (--profiles, until #356); both, or neither, is a setup error. The
configuration and the project's profiles are read at the reference commit (the newest commit named as conventions' with
--others, or else the base), never at the head, and each command of a project's profile must start with one of its tools
(ADR 0131).

Checks, in this order, each reported as one PASS or FAIL line:
  protected-paths  no change in the range to a protected path ("Guardrails" 1)
  secrets          no secret in any commit of the range, anywhere in the repository, by the gate's own scanner (ADR 0130),
                   which it installs from the release it pins in gates/scanners.json, checked on every run (ADR 0120);
                   each finding is named by its rule, file, line, and commit, never by its value
  suppressions     no new suppression comment, unless the same line names an accepted ADR that existed at the base
                   (or at the newest spec, design, or conventions commit named with --others)
  pinned-tools     the profile's tools in a part's lock file are at the versions of the newest conventions commit named with
                   --others, or of the base (profiles with "pinned" only)
  install-scripts  no package with an install script in a part's lock file at the head that is not at the base, unless
                   an ADR accepted at the newest spec or design commit named with --others, or at the base, allows it
                   ("- Allows install scripts: <package>@<version>", ADR 0056); and, after the setup at the head, no
                   installed package whose own package.json has an install script that the lock file does not mark
                   (profiles with "install_scripts" only)
  test-count       no part has fewer tests at the head than at the base
  <profile check>  each check its profile names (build, test, lint, ...), run in the part's folder at the head,
                   after the profile's setup commands (for example, installing dependencies)

The profile's commands never get the caller's environment or home folder: they run as in CI, in a small fixed environment
with an empty home folder, and with caches in a folder of keyturn's own (~/.cache/keyturn-gate, or under XDG_CACHE_HOME). A
tool that is another one there than for the caller is a setup error (ADR 0089).

Then one VERSIONS line per part: the versions of the tools its checks ran, as its profile reads them (recorded, never judged).
When a profile command ends, what it left running in its process group is stopped, except the processes the profile
declares in "daemons", which are stopped at the end of the run (ADR 0126).

In the log, each check that is a security scan has its kind in "scan" (secrets, sast, dependencies), for the security role.

Then a VERSIONS line for the gate's own secret scanner, a NOT SCANNED line naming the binary files a commit of the range
adds or changes, which the secret scan cannot read (the images of QA's evidence folders only counted), also in the log
under "secrets_not_scanned", and one NOT SCANNED line per part whose profile has no check for a
kind of security scan (sast, dependencies), also in the log under "not_scanned", and on the last line: a known gap, never
a pass, which does not change the exit code (ADR 0104).

A failing check that fails only because of QA's folders (from the design's "QA's tests") is marked on its line, as
`FAIL <check> [<part>] (QA's folders only): ...`, and with "qa_only" in the log (ADR 0065): a profile check that passes when
the head is checked again, in a new checkout with QA's files removed, in the same order as the first time (only in a part
that has some of them, when the part's setup worked and the check did not time out), and a `suppressions` check whose
every finding is in QA's folders. protected-paths, pinned-tools,
install-scripts, test-count, and the checks a profile names as security scans are never marked. The exit code stays 1.

Exit codes: 0 every check passed; 1 at least one check failed; 2 the gate could not run (setup error).
Needs Python 3.9 or later and Git, and, when it downloads the secret scanner (the first run on a machine, or a new pin),
curl and network access (ADR 0139).
Uses only the standard library.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))  # loaded by path too (github/scripts), not only run
import pinned_environment  # noqa: E402

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
PROJECT_CONFIG = PLUGIN_ROOT / "skills" / "project-config" / "scripts" / "project_config.py"
CONFIG_PATH = "keyturn/config.json"
DESIGN_PATH = "keyturn/internal/design.md"
ADR_DIR = "keyturn/internal/adr"
# A project's own profiles, written by conventions (ADR 0127, ADR 0128), read at the reference commit (ADR 0131).
PROJECT_PROFILES = "keyturn/internal/profiles"

# Paths no developer change may touch, whatever the profiles say ("Guardrails" 1): the configuration, every other role's
# documents, the CI jobs, and the Git files that change what the checks see. QA's folders come from the design,
# and each profile adds its linter configs, wherever in the repository they are.
FIXED_PROTECTED = (
    CONFIG_PATH,
    "keyturn/client/**",
    "keyturn/internal/**",
    ".github/workflows/**",
    "**/.gitattributes",
    "**/.gitignore",
)
# The developer's own document, under a protected folder.
NOT_PROTECTED = ("keyturn/internal/handoff.md",)

# What a commit named as another role's may change (ADR 0029, ADR 0032, ADR 0033 for "deliver": the state file, and,
# in its last step, the gate's log, the acceptance guide, and the delivery report, and ADR 0039 for the `.gitignore` files
# "conventions" writes, and ADR 0046 for "merge": the client's acceptance), by the step names of the task state file. QA's
# folders from the design are added for "qa", each profile's linter configs for "conventions", and a "security-review"
# commit may change only the "Status" lines of the threat model.
THREAT_MODEL = "keyturn/internal/threat-model.md"
ROLE_PATHS = {
    # ADR 0066: the card that asks the client about the look, sent with the requirements.
    "spec": ["keyturn/client/requirements.md", "keyturn/client/approvals.md", "keyturn/client/decision-card-*.md",
             ".gitattributes", CONFIG_PATH],
    "design": [DESIGN_PATH, THREAT_MODEL, f"{ADR_DIR}/**", "keyturn/client/design-summary.md",
               "keyturn/client/decision-card-*.md"],
    "conventions": ["keyturn/internal/conventions.md", f"{ADR_DIR}/**", CONFIG_PATH, "**/.gitignore",
                    f"{PROJECT_PROFILES}/**"],  # ADR 0131: the project's own profiles
    # ADR 0069 adds the images in the task's own evidence folder (EVIDENCE), when the gate knows the task.
    "qa": ["keyturn/internal/test-report.md"],
    "security-review": ["keyturn/internal/security-review.md", THREAT_MODEL],
    "review": ["keyturn/internal/review.md"],
    # ADR 0033, and ADR 0070 for the client's test report.
    "deliver": ["keyturn/internal/state/**", "keyturn/internal/gate/**", "keyturn/client/acceptance-guide.md",
                "keyturn/client/test-report.md", "keyturn/client/delivery-report.md"],
    # The client's acceptance, recorded by the PM in the merge step (ADR 0042, ADR 0046), and the card that asks the
    # client what to do after they did not accept (ADR 0047).
    "merge": ["keyturn/client/approvals.md", "keyturn/client/decision-card-*.md"],
    # The architect's answers to the developer's questions, during implement, which change no document the developer is
    # judged against (ADR 0058).
    "answer": ["keyturn/internal/design-answers.md"],
}

# The images QA's checks of the screens leave as evidence, in the task's own folder (ADR 0069).
EVIDENCE = "keyturn/client/evidence/{task}/*.png"

PROFILE_FIELDS = {"name", "tools", "setup", "checks", "count_tests", "versions", "caches", "pinned", "install_scripts",
                  "source_files", "suppressions", "protected", "scans", "scan_ignores", "daemons"}
# Fields the gate does not use, which a profile may leave out: how its browser tool serves browsers to QA's tests, read by
# the adapter's start script (ADR 0135), which checks the rest of it.
OPTIONAL_PROFILE_FIELDS = {"browser_server"}
# A project's pinned environment, the hosts its tools reach, and how its packages' sources are read (ADR 0150): fields a
# profile may leave out, which a project's own profile must have once it pins anything or has a lock file.
ENVIRONMENT_FIELDS = {"environment", "hosts", "sources"}
# The kinds of security scan every profile answers for (ADR 0104): each names the check that runs it, or null when the
# profile has none, which the gate reports as a gap, never as a pass. The secret scan is not one of them: it is the
# gate's own, one for every stack (ADR 0130).
SCAN_KINDS = ("sast", "dependencies")
NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]*")
ENV_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
ADR_REF_RE = re.compile(r"\bADR-(\d{4})\b")
EXIT_PASS, EXIT_FAIL, EXIT_SETUP = 0, 1, 2
# The mark on a FAIL line whose check fails only because of QA's folders (ADR 0065).
QA_ONLY_MARK = "(QA's folders only)"
# The roles that write the documents the developer is judged against. Their commits all come before the developer's
# (ADR 0031), and the gate reads the design and the ADRs at the newest of them (ADR 0032).
DOCUMENT_ROLES = ("spec", "design", "conventions")

# The gate's own Git commands get the caller's environment without Git's variables: GIT_DIR, GIT_WORK_TREE, and the like
# would point git at another repository than the one it is asked about.
ENV = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
# Replace refs would make the project's repository show another commit than the clones check out, which copy no such
# refs (ADR 0138): the gate reads every commit as it is, as CI does.
ENV["GIT_NO_REPLACE_OBJECTS"] = "1"

# What a profile's command gets instead (ADR 0089): the same small environment on every machine and in CI, so that a check
# does not pass because of the person's settings, credentials, or home folder. A list of what is passed on, never of what is
# taken out, since a variable nobody thought of must not get through. These say only where the tools are, how to reach
# the network, and where Docker is.
PASSED_ON = ("PATH", "TMPDIR", "USER", "LOGNAME",
             "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "no_proxy", "all_proxy",
             "SSL_CERT_FILE", "SSL_CERT_DIR",
             "DOCKER_HOST", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH")
# The same values everywhere. The AWS ones keep an SDK that finds the home folder without HOME, or asks the machine it runs
# on, from finding credentials.
FIXED_ENV = {
    "CI": "true", "LANG": "C.UTF-8", "TZ": "UTC",
    "AWS_CONFIG_FILE": os.devnull, "AWS_SHARED_CREDENTIALS_FILE": os.devnull, "AWS_EC2_METADATA_DISABLED": "true",
}


# The names of variables that hold a secret, kept from a project's profile's commands that run with the caller's environment.
SECRET_NAME = re.compile(r"TOKEN|SECRET|PASSWORD|PASSWD|PASSPHRASE|API_?KEY|ACCESS_KEY|PRIVATE_KEY|CREDENTIAL|SESSION|COOKIE"
                         r"|(?:^|_)AUTH(?:_|$)|(?:^|_)KEY$", re.I)


class SetupError(Exception):
    """The gate cannot run. Holds every problem found."""

    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = problems


@dataclass
class Result:
    check: str
    part: str | None
    passed: bool
    details: list[str] = field(default_factory=list)
    # A failure only in QA's folders (ADR 0065): the developer may not change them, so deliver gives it to QA.
    qa_only: bool = False
    # The kind of security scan the check runs, for the security role (ADR 0104, ADR 0130), or None.
    scan: str | None = None

    def line(self) -> str:
        where = f" [{self.part}]" if self.part is not None else ""
        mark = f" {QA_ONLY_MARK}" if self.qa_only else ""
        summary = "; ".join(self.details) if self.details else "ok"
        return f"{'PASS' if self.passed else 'FAIL'} {self.check}{where}{mark}: {summary}"


@dataclass
class Part:
    path: str  # relative to the repository root, POSIX, "." for the whole repository
    profile: dict
    # Where the profile was found: the project's keyturn/internal/profiles/, or keyturn's own profiles/ (ADR 0131).
    project: bool = False
    # The folders of the pinned archives' commands, first on the checks' PATH, and the folder of each (ADR 0150).
    bins: list[str] = field(default_factory=list)
    bin_of: dict[str, str] = field(default_factory=dict)

    def contains(self, path: str) -> bool:
        return self.path == "." or path == self.path or path.startswith(self.path + "/")


# --- Git -----------------------------------------------------------------------------------------

def git(root: Path, *args: str, input_text: str | None = None) -> str:
    """Run git in the repository and return stdout. A failure is a setup error, never an empty result."""
    # Bytes, decoded without newline translation: text mode would turn a lone "\r" in a source line into a line break,
    # and a line after it could then read as a patch header.
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, env=ENV,
                            input=input_text.encode("utf-8") if input_text is not None else None)
    if result.returncode != 0:
        error = result.stderr.decode("utf-8", errors="replace").strip()
        raise SetupError([f"git {' '.join(args)}: {error or f'exit {result.returncode}'}"])
    return result.stdout.decode("utf-8", errors="surrogateescape")


def repo_root() -> Path:
    result = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, env=ENV)
    if result.returncode != 0:
        raise SetupError(["not inside a Git repository: run the gate from the project's repository"])
    return Path(result.stdout.strip())


def commit_of(root: Path, rev: str) -> str:
    result = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"],
                            capture_output=True, text=True, env=ENV)
    if result.returncode != 0:
        raise SetupError([f"{rev}: not a commit in this repository"])
    return result.stdout.strip()


def file_at(root: Path, commit: str, path: str) -> str | None:
    """A file's text at a commit, or None if it is not there."""
    data = bytes_at(root, commit, path)
    return None if data is None else data.decode("utf-8", errors="replace")


def bytes_at(root: Path, commit: str, path: str) -> bytes | None:
    """A file's bytes at a commit, or None if it is not there."""
    result = subprocess.run(["git", "-C", str(root), "show", f"{commit}:{path}"], capture_output=True, env=ENV)
    return None if result.returncode != 0 else result.stdout


def symlink_on(root: Path, commit: str, path: str) -> str:
    """The first folder or file on a path that is a symbolic link at a commit, or "". `git show` cannot read a file
    through a link, and reads a link itself as its target's name, so a lock file is read only on a path without one."""
    names = [name for name in path.split("/") if name not in ("", ".")]
    for end in range(1, len(names) + 1):
        prefix = "/".join(names[:end])
        if git(root, "ls-tree", "-z", commit, "--", prefix).startswith("120000 "):
            return prefix
    return ""


def name_status(root: Path, old: str, new: str) -> list[str]:
    """Every path one diff adds, changes, deletes, or renames (a rename gives both its old and new path)."""
    fields = git(root, "diff", "--name-status", "-z", "-M", "--no-ext-diff", old, new).split("\0")
    paths: list[str] = []
    index = 0
    while index < len(fields) and fields[index]:
        status = fields[index]
        count = 2 if status[:1] in ("R", "C") else 1
        paths.extend(fields[index + 1:index + 1 + count])
        index += 1 + count
    return paths


def range_commits(root: Path, base: str, head: str) -> list[tuple[str, list[str]]]:
    """Each commit in the range, oldest first, with its parents."""
    commits = []
    for line in git(root, "rev-list", "--reverse", "--parents", f"{base}..{head}").splitlines():
        commit, *parents = line.split()
        commits.append((commit, parents))
    return commits


def changed_paths(root: Path, base: str, head: str, skip: set[str]) -> list[str]:
    """Every path a commit in the range changes, so that a change a later commit undoes is still found.

    A merge is compared with each of its parents. Without commits to skip, the range's total diff counts too;
    with them, it does not, since it holds the skipped commits' changes as well.
    """
    paths = set() if skip else set(name_status(root, base, head))
    for commit, parents in range_commits(root, base, head):
        if commit not in skip:
            for parent in parents:
                paths.update(name_status(root, parent, commit))
    return sorted(paths)


def unquote_git_path(text: str) -> str:
    """Undo Git's C-style quoting of a path in a patch header (octal bytes and backslash escapes)."""
    if not (len(text) >= 2 and text.startswith('"') and text.endswith('"')):
        return text
    escapes = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13, '"': 34, "\\": 92}
    raw = bytearray()
    body = text[1:-1]
    index = 0
    while index < len(body):
        char = body[index]
        if char == "\\" and re.match(r"[0-7]{3}", body[index + 1:index + 4]):
            raw.append(int(body[index + 1:index + 4], 8))
            index += 4
        elif char == "\\" and body[index + 1:index + 2] in escapes:
            raw.append(escapes[body[index + 1]])
            index += 2
        else:
            raw.extend(char.encode("utf-8"))
            index += 1
    return raw.decode("utf-8", errors="replace")


def added_lines(root: Path, base: str, head: str) -> list[tuple[str, int, str]]:
    """Every line the range adds, as (path at the head, line number, text)."""
    # --text and --no-textconv: a .gitattributes entry (`-diff`, `binary`, a textconv driver) or a NUL byte must not hide lines.
    patch = git(root, "-c", "core.quotePath=false", "diff", "--no-color", "--no-ext-diff", "--text", "--no-textconv", "-M", "--unified=0",
                "--src-prefix=a/", "--dst-prefix=b/", base, head)
    lines: list[tuple[str, int, str]] = []
    path: str | None = None
    number = 0
    in_header = False  # between "diff --git" and the file's first "@@": only there is "+++ " a header, not an added "++ " line
    for row in patch.split("\n"):
        if row.startswith("diff --git "):
            in_header, path = True, None
        elif in_header and row.startswith("+++ "):
            # Git ends the name with a tab when it contains a space.
            target = unquote_git_path(row[4:].removesuffix("\t"))
            path = target[2:] if target.startswith("b/") else None  # "/dev/null" for a deleted file
        elif row.startswith("@@"):
            in_header = False
            match = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", row)
            number = int(match.group(1)) if match else 0
        elif not in_header and row.startswith("+") and path is not None:
            lines.append((path, number, row[1:]))
            number += 1
    return lines


# --- Inputs --------------------------------------------------------------------------------------

def pattern_regex(pattern: str) -> re.Pattern:
    """A path pattern as a regular expression: `**` matches across folders, `*` and `?` within one name."""
    out = ""
    index = 0
    while index < len(pattern):
        if pattern.startswith("**/", index):
            out += r"(?:.*/)?"
            index += 3
        elif pattern.startswith("**", index):
            out += r".*"
            index += 2
        elif pattern[index] == "*":
            out += r"[^/]*"
            index += 1
        elif pattern[index] == "?":
            out += r"[^/]"
            index += 1
        else:
            out += re.escape(pattern[index])
            index += 1
    return re.compile(out, re.DOTALL)  # a path may hold a newline, and `.*` must match it too


def matches(path: str, pattern: str) -> bool:
    return pattern_regex(pattern).fullmatch(path) is not None


def load_config(root: Path, reference: str, where: str, temp: Path) -> list[dict]:
    """Check the project configuration at the reference commit with project-config (ADR 0014), then return its parts.
    It is read from the commit, never from a checkout or the working tree (ADR 0131)."""
    link = symlink_on(root, reference, CONFIG_PATH)
    if link:
        raise SetupError([f"{CONFIG_PATH} at {where}: {link} is a symbolic link; the gate reads only the committed file"])
    data = bytes_at(root, reference, CONFIG_PATH)
    if data is None:
        raise SetupError([f"{CONFIG_PATH}: missing at {where} (create it with: project_config.py init)"])
    folder = temp / "reference-config"
    (folder / CONFIG_PATH).parent.mkdir(parents=True)
    (folder / CONFIG_PATH).write_bytes(data)
    # project-config checks the file of the repository it runs in: a new one that holds only this file.
    subprocess.run(["git", "init", "-q", str(folder)], check=True, capture_output=True, env=ENV)
    result = subprocess.run([sys.executable, str(PROJECT_CONFIG), "check"], cwd=folder, capture_output=True, text=True, env=ENV)
    if result.returncode != 0:
        problems = [f"{line.removeprefix('error: ')} (at {where})" for line in result.stderr.splitlines() if line.strip()]
        raise SetupError(problems or [f"{CONFIG_PATH}: the check failed at {where}"])
    parts = json.loads(data.decode("utf-8")).get("parts")
    if not parts:
        raise SetupError([f"{CONFIG_PATH}: no \"parts\": name each part's folder and stack profile (see the project-config skill)"])
    return parts


def profile_problems(name: str, profile: object) -> list[str]:
    where = f"profile {name}"
    if not isinstance(profile, dict):
        return [f"{where}: must be a JSON object"]
    problems = [f"{where}: {key}: unknown field" for key in sorted(set(profile) - PROFILE_FIELDS - OPTIONAL_PROFILE_FIELDS
                                                                   - ENVIRONMENT_FIELDS)]
    if "browser_server" in profile and not isinstance(profile["browser_server"], dict):
        problems.append(f"{where}: browser_server: must be an object (see the adapter's browser_server.py)")
    if "environment" in profile:
        problems += pinned_environment.environment_problems(where, profile["environment"])
        problems += pinned_environment.reserved_problems(where, profile["environment"])
    if "hosts" in profile:
        problems += pinned_environment.hosts_problems(where, profile["hosts"])
    sources = profile.get("sources")
    if "sources" in profile and not (
            isinstance(sources, dict) and set(sources) == {"lock", "read"} and is_command(sources["read"])
            and isinstance(sources["lock"], str) and is_plain_name(sources["lock"])):
        problems.append(f"{where}: sources: must be {{\"lock\", \"read\"}}: a file name in the part's folder, and a command "
                        "that reads that file's text on standard input and prints one package source (an https URL) a line")
    problems += [f"{where}: {key}: missing" for key in sorted(PROFILE_FIELDS - set(profile))]
    if problems:
        return problems
    if profile["name"] != name:
        problems.append(f"{where}: name: {json.dumps(profile['name'])} does not match its folder")
    tools = profile["tools"]
    if not isinstance(tools, list) or not all(
            isinstance(tool, dict) and set(tool) == {"command", "install", "version"} and is_command(tool["version"])
            and all(isinstance(tool[key], str) and tool[key] for key in ("command", "install")) for tool in tools):
        problems.append(f"{where}: tools: must be a list of {{\"command\", \"install\", \"version\"}}: two texts, and a command "
                        "that prints the tool's version")
    checks = profile["checks"]
    if not isinstance(checks, list) or not checks or not all(
            isinstance(check, dict) and set(check) == {"name", "run"} and isinstance(check["name"], str)
            and NAME_RE.fullmatch(check["name"]) and is_command(check["run"]) for check in checks):
        problems.append(f"{where}: checks: must be a non-empty list of {{\"name\", \"run\"}}, run as a list of words")
    elif len({check["name"] for check in checks}) != len(checks):
        problems.append(f"{where}: checks: names must be unique")
    if not isinstance(profile["setup"], list) or not all(is_command(command) for command in profile["setup"]):
        problems.append(f"{where}: setup: must be a list of commands, each a non-empty list of words (it may be empty)")
    for key in ("count_tests", "versions"):
        if not is_command(profile[key]):
            problems.append(f"{where}: {key}: must be a command, as a non-empty list of words")
    caches = profile["caches"]
    if not isinstance(caches, dict) or not all(
            ENV_NAME_RE.fullmatch(name) and name not in (*PASSED_ON, *FIXED_ENV, "HOME")
            and isinstance(folder, str) and NAME_RE.fullmatch(folder) for name, folder in caches.items()):
        problems.append(f"{where}: caches: must be an object of environment variables, none of them one the gate sets, with a "
                        "folder name each; {} when the profile has none")
    pinned = profile["pinned"]
    if pinned is not None and not (
            isinstance(pinned, dict) and set(pinned) == {"files", "lock", "read"} and is_command(pinned["read"])
            and isinstance(pinned["lock"], str) and is_plain_name(pinned["lock"]) and isinstance(pinned["files"], list)
            and pinned["lock"] in pinned["files"] and all(isinstance(name, str) and is_plain_name(name) for name in pinned["files"])):
        problems.append(f"{where}: pinned: must be null, or {{\"files\", \"lock\", \"read\"}}: file names in the part's folder, "
                        "the lock file among them, and a command")
    scripts = profile["install_scripts"]
    if scripts is not None and not (
            isinstance(scripts, dict) and set(scripts) == {"lock", "read", "installed"} and is_command(scripts["read"])
            and is_command(scripts["installed"]) and isinstance(scripts["lock"], str) and is_plain_name(scripts["lock"])):
        problems.append(f"{where}: install_scripts: must be null, or {{\"lock\", \"read\", \"installed\"}}: a file name in the "
                        "part's folder, and two commands")
    scans = profile["scans"]
    names = [check["name"] for check in checks] if isinstance(checks, list) and all(
        isinstance(check, dict) and "name" in check for check in checks) else []
    if any(problem.startswith(f"{where}: checks:") for problem in problems):
        pass  # the names cannot be checked against broken checks, which are already reported
    elif not isinstance(scans, dict) or set(scans) != set(SCAN_KINDS) or not all(
            value is None or (isinstance(value, str) and value in names) for value in scans.values()):
        problems.append(f"{where}: scans: must be an object with {', '.join(SCAN_KINDS)}, each null or the name of one of "
                        "the profile's checks")
    elif twice := sorted({value for value in scans.values() if value is not None
                          and list(scans.values()).count(value) > 1}):
        problems.append(f"{where}: scans: one check runs one kind of scan: {', '.join(twice)} is named for more than one")
    for key in ("source_files", "suppressions", "protected", "scan_ignores"):
        value = profile[key]
        if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
            problems.append(f"{where}: {key}: must be a list of text values")
    daemons = profile["daemons"]
    if not isinstance(daemons, list) or not all(
            isinstance(daemon, dict) and set(daemon) == {"name", "matches"} and all(
                isinstance(daemon[key], str) and daemon[key] for key in ("name", "matches")) for daemon in daemons):
        problems.append(f"{where}: daemons: must be a list of {{\"name\", \"matches\"}}: what the process is, and a pattern "
                        "of its command line; [] when the profile's tools leave nothing running")
    if not problems:
        for daemon in profile["daemons"]:
            try:
                re.compile(daemon["matches"])
            except re.error as error:
                problems.append(f"{where}: daemons: {json.dumps(daemon['matches'])}: {error}")
        for pattern in profile["suppressions"]:
            try:
                re.compile(pattern)
            except re.error as error:
                problems.append(f"{where}: suppressions: {json.dumps(pattern)}: {error}")
    return problems


def is_plain_name(value: str) -> bool:
    """A file name in the part's folder itself, with no folder in it."""
    return bool(value) and "/" not in value and value not in (".", "..")


def is_command(value: object) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(word, str) and word for word in value)


def command_problems(name: str, profile: dict) -> list[str]:
    """For a project's profile: every command it runs starts with the command of one of its tools, which is not a path,
    so that no command is a file of the repository (ADR 0131). The forms that depend on the language, such as a package
    manager running a script the project defines, are the probe's (#135), not the gate's."""
    where = f"profile {name}"
    tools = {tool["command"] for tool in profile["tools"]}
    problems = [f"{where}: tools: {json.dumps(command)}: a tool's command is a name found on PATH, never a path"
                for command in sorted(tools) if "/" in command]
    commands: list[tuple[str, list[str]]] = [("setup", command) for command in profile["setup"]]
    commands += [(f"checks: {check['name']}", check["run"]) for check in profile["checks"]]
    commands += [("count_tests", profile["count_tests"]), ("versions", profile["versions"])]
    commands += [(f"tools: {tool['command']}: version", tool["version"]) for tool in profile["tools"]]
    if profile["pinned"] is not None:
        commands.append(("pinned: read", profile["pinned"]["read"]))
    if profile["install_scripts"] is not None:
        commands += [("install_scripts: read", profile["install_scripts"]["read"]),
                     ("install_scripts: installed", profile["install_scripts"]["installed"])]
    if "sources" in profile:
        commands.append(("sources: read", profile["sources"]["read"]))
    problems += environment_rules(where, profile, tools)
    for field_name, command in commands:
        first = command[0]
        if "/" in first or first not in tools:
            problems.append(f"{where}: {field_name}: {json.dumps(first)} is not the command of one of its tools; a project's "
                            "profile runs only the tools it names, never a file of the repository")
    return problems


def environment_rules(where: str, profile: dict, tools: set[str]) -> list[str]:
    """For a project's profile (ADR 0150): once it has `environment`, every tool is a command the environment accounts for,
    so that taking an item out never sends a tool back to whatever PATH finds; and a part with a lock file records its
    package sources, so that taking `hosts` or `sources` out never turns the source check off."""
    problems = []
    if "environment" in profile:
        accounted = pinned_environment.provided(profile["environment"])
        problems += [f"{where}: tools: {command}: not a command its environment pins, records as installed by a person, or "
                     "leaves to the lock file" for command in sorted(tools) if command not in accounted]
    has_lock = profile["pinned"] is not None or profile["install_scripts"] is not None or "sources" in profile
    if "environment" in profile and profile["environment"]["locked"] and profile["pinned"] is None:
        problems.append(f"{where}: environment: locked: the lock file pins these commands, so the profile has `pinned`")
    if has_lock:
        problems += [f"{where}: {key}: missing: a project's profile with a lock file records its package sources (hosts) "
                     "and how to read them from the lock file (sources)" for key in ("hosts", "sources") if key not in profile]
    return problems


def relative_path_entries() -> list[str]:
    """The entries of PATH that are not absolute folders: with one, a tool's bare name could find a file of the checkout
    a command runs in, which a project's profile may never run (ADR 0131)."""
    return [entry or "(empty)" for entry in os.environ.get("PATH", "").split(os.pathsep) if not os.path.isabs(entry)]


def load_parts(root: Path, reference: str, where: str, profiles_dir: Path, temp: Path) -> list[Part]:
    """Each part's profile, found by its name (ADR 0131): the project's keyturn/internal/profiles/<name>/profile.json at the
    reference commit when it is there, or else keyturn's own profiles/<name>/profile.json (until #356)."""
    parts: list[Part] = []
    problems: list[str] = []
    for entry in load_config(root, reference, where, temp):
        name = entry["profile"]
        project_path = f"{PROJECT_PROFILES}/{name}/profile.json"
        path = profiles_dir / name / "profile.json"
        link = symlink_on(root, reference, project_path)
        entry_line = "" if link else git(root, "ls-tree", reference, "--", project_path).strip()
        if entry_line and entry_line.split()[0] not in ("100644", "100755"):
            problems.append(f"profile {name}: {project_path} at {where} is there but cannot be read as a file")
            continue
        data = bytes_at(root, reference, project_path) if entry_line else None
        if entry_line and data is None:
            problems.append(f"profile {name}: {project_path} at {where} is there but cannot be read as a file")
            continue
        if link:
            problems.append(f"profile {name}: {project_path} at {where}: {link} is a symbolic link; the gate reads only the "
                            "committed file")
            continue
        if data is not None and path.exists():
            problems.append(f"profile {name}: both {project_path} (at {where}) and keyturn's {path} are there; a profile "
                            "moved into the project takes a name keyturn's profiles do not use")
            continue
        source = f"{project_path} at {where}" if data is not None else str(path)
        try:
            if data is not None:
                profile = json.loads(data.decode("utf-8"))
            else:
                profile = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            problems.append(f"profile {name}: neither {project_path} at {where} nor keyturn's {path}")
            continue
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            problems.append(f"profile {name}: cannot read {source}: {error}")
            continue
        found = profile_problems(name, profile)
        if not found and data is None and (fields := sorted(ENVIRONMENT_FIELDS & set(profile))):
            found = [f"profile {name}: {', '.join(fields)}: only a project's own profile pins its environment (ADR 0150)"]
        if not found and data is not None:
            found = command_problems(name, profile)
        problems += found
        if not found:
            parts.append(Part(entry["path"], profile, project=data is not None))
    if not problems and any(part.project for part in parts) and (relative := relative_path_entries()):
        problems.append(f"PATH has entries that are not absolute folders ({', '.join(relative)}): with a project's own "
                        "profile, a tool's name could find a file of the repository; take them out of PATH")
    if problems:
        raise SetupError(problems)
    return parts


def base_scan_ignores(root: Path, base: str, reference: str, profiles_dir: Path) -> list[str]:
    """The scan ignore files the profiles at the base name, when the reference is a later commit: a conventions commit may
    change a profile, but never take a file out of scan_ignores to change it (ADR 0104, ADR 0148). Read without the rest
    of the profiles' checks, so that a base profile that fails another check still keeps its files. None when the base
    has no configuration, or a part has no profile there (the first delivery); base data that is there but cannot be
    read stops the gate, so that it never goes on without the base's files."""
    if reference == base:
        return []

    def json_at(path: str) -> dict | None:
        if symlink_on(root, base, path):
            raise SetupError([f"{path} at the base is a link, so the base's scan ignore files cannot be read"])
        entry_line = git(root, "ls-tree", base, "--", path).strip()
        if not entry_line:
            return None
        data = bytes_at(root, base, path) if entry_line.split()[0] in ("100644", "100755") else None
        if data is None:
            raise SetupError([f"{path} at the base is there but cannot be read as a file, so the base's scan ignore "
                              "files cannot be read"])
        try:
            value = json.loads(data.decode("utf-8"))
        except UnicodeDecodeError:
            raise SetupError([f"{path} at the base is not UTF-8, so the base's scan ignore files cannot be read"]) from None
        except json.JSONDecodeError:
            raise SetupError([f"{path} at the base is not JSON, so the base's scan ignore files cannot be read"]) from None
        if not isinstance(value, dict):  # null too: None means only that the file is not there
            raise SetupError([f"{path} at the base is not a JSON object, so the base's scan ignore files cannot be read"])
        return value

    config = json_at(CONFIG_PATH)
    if config is None:
        return []
    entries = config.get("parts")
    if not isinstance(entries, list):
        raise SetupError([f"{CONFIG_PATH} at the base has no list of parts, so the base's scan ignore files cannot be read"])
    patterns: list[str] = []
    for entry in entries:
        name = entry.get("profile") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not NAME_RE.fullmatch(name):
            raise SetupError([f"{CONFIG_PATH} at the base names a part's profile the gate cannot read"])
        where = f"{PROJECT_PROFILES}/{name}/profile.json"
        profile = json_at(where)
        keyturn = profiles_dir / name / "profile.json"
        if profile is None and keyturn.exists():
            where = str(keyturn)
            try:
                loaded = json.loads(keyturn.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                raise SetupError([f"{keyturn} cannot be read, so the base's scan ignore files are not known"]) from None
            if not isinstance(loaded, dict):
                raise SetupError([f"{keyturn} is not a JSON object, so the base's scan ignore files are not known"])
            profile = loaded
        if profile is None:
            continue  # no profile for this part at the base
        ignores = profile.get("scan_ignores")
        if not isinstance(ignores, list) or not all(isinstance(item, str) and item for item in ignores):
            raise SetupError([f"{where} at the base has no list of scan ignore files, so they are not known"])
        patterns += [f"**/{item}" for item in ignores]
    return patterns


def check_parts_unchanged(root: Path, reference: str, where: str, documents: str, parts: list[dict]) -> None:
    """`parts` is read at the reference (ADR 0131). A named commit after it that changes them (a spec commit, which may
    write keyturn/config.json) would leave a part unchecked, so the gate stops instead."""
    if documents == reference:
        return
    text = file_at(root, documents, CONFIG_PATH)
    try:
        later = json.loads(text).get("parts") if text is not None else None
    except (json.JSONDecodeError, AttributeError):
        later = None
    if later != parts:
        raise SetupError([f"{CONFIG_PATH}: \"parts\" at {documents[:12]}, the newest document commit, differ from {where}, "
                          "where the gate reads them; a change to the parts is committed before conventions, which then "
                          "runs again"])


def qa_folders(root: Path, base: str) -> list[str]:
    """The path patterns under "QA's tests" in the design at the base (ADR 0017), so that a change in the range cannot narrow them."""
    text = file_at(root, base, DESIGN_PATH)
    if text is None:
        raise SetupError([f"{DESIGN_PATH}: missing at the base (or at the newest design commit named with --others); "
                          "the gate needs its \"QA's tests\" section"])
    section = re.search(r"^## QA's tests\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if section is None:
        raise SetupError([f"{DESIGN_PATH}: no \"QA's tests\" section"])
    folders = [match.group(1) for match in re.finditer(r"^\|\s*`([^`]+)`", section.group(1), re.M)]
    if not folders:
        raise SetupError([f"{DESIGN_PATH}: \"QA's tests\" names no folder (a table row starting with a `path`)"])
    placeholders = [folder for folder in folders if "<" in folder or ">" in folder]
    if placeholders:
        raise SetupError([f"{DESIGN_PATH}: \"QA's tests\" still has a template placeholder: {folder}" for folder in placeholders])
    patterns = []
    for folder in folders:
        folder = folder.rstrip("/")
        # A folder written without a wildcard (`app/qa` or `app/qa/`) protects everything under it.
        patterns += [folder] if any(char in folder for char in "*?") else [folder, f"{folder}/**"]
    return patterns


def check_tools(parts: list[Part]) -> None:
    missing = []
    for part in parts:
        pinned = pinned_commands(part)
        for command, item in pinned.items():  # every command a pin provides, whether or not `tools` lists it
            own = shutil.which(command, path=part.bin_of.get(command, ""))
            if own is None:
                missing.append(f"{command} (profile {part.profile['name']}) is not in the pinned archive of "
                               f"{item['name']}: the pin's folder does not hold it")
            elif shutil.which(command, path=os.pathsep.join(part.bins)) != own:
                missing.append(f"{command} (profile {part.profile['name']}) is found first in another pinned "
                               f"archive's folder, not in {item['name']}'s")
        for tool in part.profile["tools"]:
            if tool["command"] in pinned:
                continue
            elif shutil.which(tool["command"], path=command_env(part, Path.home()).get("PATH")) is None:
                missing.append(f"{tool['command']} (profile {part.profile['name']}) is not installed: {tool['install']}")
    if missing:
        raise SetupError(sorted(set(missing)))


# --- A project's pinned environment (ADR 0150) ----------------------------------------------------

def pinned_commands(part: Part) -> dict[str, dict]:
    """The commands the part's pinned archives provide, with the item that provides each."""
    value = part.profile.get("environment")
    return {command: item for item in (value["archives"] if value else []) for command in item["commands"]}


def resolve_environment(parts: list[Part], root: Path | None = None, platform_id: str | None = None) -> None:
    """Find each pinned archive's installed folder, by its SHA-256, and set each part's folders of commands. An archive
    not installed, a platform with no pin, and two parts whose pins give one command from different archives stop the
    gate: the checks never fall back to whatever PATH finds for a pinned command."""
    platform_id = platform_name() if platform_id is None else platform_id
    problems: list[str] = []
    given: dict[str, tuple[str, str]] = {}  # command: (what provides it, the profile that says so)
    for part in parts:
        value = part.profile.get("environment")
        if not value:
            continue
        for item in value["installed"]:
            for command in item["commands"]:
                earlier = given.setdefault(command, (f"installed {item['version']}", part.profile["name"]))
                if earlier[0] != f"installed {item['version']}":
                    problems.append(f"{command} is pinned differently in the profiles {earlier[1]} and "
                                    f"{part.profile['name']}: a project pins one for each command (ADR 0150)")
        for command in value["locked"]:
            earlier = given.setdefault(command, (f"locked {part.profile['name']}", part.profile["name"]))
            if not earlier[0].startswith("locked"):
                problems.append(f"{command} is pinned differently in the profiles {earlier[1]} and "
                                f"{part.profile['name']}: a project pins one for each command (ADR 0150)")
        for item in value["archives"]:
            label = f"{item['name']} {item['version']} (profile {part.profile['name']})"
            pin = item["platforms"].get(platform_id)
            if pin is None:
                problems.append(f"{label} has no pin for this platform ({platform_id or platform.platform()}): it is pinned "
                                f"for {', '.join(sorted(item['platforms']))}")
                continue
            for command in item["commands"]:
                earlier = given.setdefault(command, (f"archive {pin['sha256']}", part.profile["name"]))
                if earlier[0] != f"archive {pin['sha256']}":
                    problems.append(f"{command} is pinned differently in the profiles {earlier[1]} and "
                                    f"{part.profile['name']}: a project pins one for each command (ADR 0150)")
            folder = pinned_environment.installed_folder(pin["sha256"], root)
            commands = folder / pin["folder"]
            if folder.is_symlink() or not folder.is_dir():
                problems.append(f"{label} is not installed ({folder}): start the session again with the start script, "
                                "or, in CI, run the environment step first")
            elif not commands.is_dir() or folder.resolve() not in (commands.resolve(), *commands.resolve().parents):
                problems.append(f"{label}: {pin['folder']} is not a folder of the installed archive")
            elif reserved := pinned_environment.reserved_files_problems(label, commands):
                problems += reserved  # what is in the folder counts, not only the profile's `commands` (ADR 0155)
            else:
                if str(commands) not in part.bins:
                    part.bins.append(str(commands))
                for command in item["commands"]:
                    part.bin_of[command] = str(commands)
    if problems:
        raise SetupError(sorted(set(problems)))


def base_json(root: Path, base: str, path: str, why: str) -> dict | None:
    """A JSON object at the base, or None when the file is not there. Data that is there but cannot be read stops the
    gate, as ADR 0148 has it for the base's scan ignore files: a link, a file that is not a regular one, or bad JSON."""
    if symlink_on(root, base, path):
        raise SetupError([f"{path} at the base is a link, {why}"])
    entry_line = git(root, "ls-tree", base, "--", path).strip()
    if not entry_line:
        return None
    data = bytes_at(root, base, path) if entry_line.split()[0] in ("100644", "100755") else None
    try:
        value = json.loads(data.decode("utf-8")) if data is not None else None
    except (UnicodeDecodeError, json.JSONDecodeError):
        value = None
    if not isinstance(value, dict):
        raise SetupError([f"{path} at the base is there but cannot be read as a JSON object, {why}"])
    return value


def check_environment_kept(root: Path, base: str, reference: str, parts: list[Part]) -> None:
    """What a part's project profile pinned and recorded at the base, it still does at the reference commit, whatever
    profile the part's folder names now (ADR 0150): `environment`, `hosts`, and `sources` do not disappear, and a tool
    the base pinned from an archive stays pinned from one, and one it recorded is not left to the lock file or dropped,
    so that no tool is sent back to whatever PATH finds and the source check is not turned off."""
    if reference == base:
        return
    why = "so what the base pinned cannot be read"
    config = base_json(root, base, CONFIG_PATH, why)
    if config is None:
        return
    entries = config.get("parts")
    if not isinstance(entries, list) or not all(
            isinstance(entry, dict) and isinstance(entry.get("path"), str) and isinstance(entry.get("profile"), str)
            and NAME_RE.fullmatch(entry["profile"]) for entry in entries):
        raise SetupError([f"{CONFIG_PATH} at the base has no readable list of parts, {why}"])
    by_path = {part.path: part for part in parts}
    problems = []
    for entry in entries:
        earlier = base_json(root, base, f"{PROJECT_PROFILES}/{entry['profile']}/profile.json", why)
        part = by_path.get(entry["path"])
        if earlier is None or part is None:
            continue  # keyturn's own profile at the base pins nothing; a part taken out has no checks to run
        label = f"part {entry['path']} (profile {entry['profile']} at the base, {part.profile['name']} now)"
        for key in ("environment", "hosts", "sources"):
            if key in earlier and key not in part.profile:
                problems.append(f"{label}: {key}: there at the base, and taken out since; it may change, but not "
                                "disappear (ADR 0150)")
        if "environment" not in earlier or "environment" not in part.profile:
            continue
        if pinned_environment.environment_problems(f"profile {entry['profile']} at the base", earlier["environment"]):
            raise SetupError([f"{label}: environment at the base cannot be read, {why}"])
        before = pinned_environment.provided(earlier["environment"])
        now = pinned_environment.provided(part.profile["environment"])
        tools = {tool["command"] for tool in part.profile["tools"]}
        for command, (kind, _) in sorted(before.items()):
            if kind == "locked" or command not in tools:
                continue
            after = now.get(command, ("", {}))[0]
            allowed = ("archive",) if kind == "archive" else ("archive", "installed")
            if kind == "archive" and pinned_environment.reserved_command(command):
                allowed = ("archive", "installed")  # the way out ADR 0155 gives: no archive may provide it now
            if after not in allowed:
                was = "pinned from an archive" if kind == "archive" else "recorded"
                became = {"": "no longer accounted for", "locked": "left to the lock file",
                          "installed": "left to a person to install"}[after]
                problems.append(f"{label}: environment: {command} was {was} at the base, and is {became} now; a tool is "
                                "never sent back to whatever PATH finds (ADR 0150)")
    if problems:
        raise SetupError(problems)


VERSION_TOKEN = re.compile(r"(?<![0-9.])[0-9]+(?:\.[0-9]+)+")


def says_version(output: str, version: str) -> bool:
    """The first version-like number in a tool's output is the version, whole: not part of a longer number (1.2 is not
    1.21 or 1.2.3, and 26 is not 126 or 26.0.1), and not a pre-release of it (1.2.3-rc1). A tool that prints another
    version first does not say it. A bare number is compared with the first bare number of the output."""
    number = re.match(r"[0-9]+(\.[0-9]+)*", version)
    token = VERSION_TOKEN if number and "." in number.group() else re.compile(r"(?<![0-9.])[0-9]+")
    first = token.search(output)
    if first is None or not output.startswith(version, first.start()):
        return False
    return re.match(r"(?![0-9A-Za-z-])(?!\.[0-9])", output[first.start() + len(version):]) is not None


def check_pinned_environment(trees: Trees, parts: list[Part]) -> None:
    """Each pinned or recorded item's version command says its version in each part's folder of the base and the head,
    as the checks run: a runtime that switches itself to another version named in a project file is caught here
    (ADR 0150)."""
    problems = []
    for part in parts:
        value = part.profile.get("environment")
        if not value:
            continue
        for kind, items in (("pinned", value["archives"]), ("recorded (installed by a person)", value["installed"])):
            for item in items:
                for name in ("base", "head"):
                    folder = trees.paths[name] / part.path
                    if not folder.is_dir():
                        continue
                    if not folder.resolve().is_relative_to(trees.paths[name].resolve()):
                        problems.append(f"{part.path} at the {name} leads outside the checkout, so {item['name']}'s "
                                        "version was not asked there")
                        continue
                    code, output = run(item["version_command"], folder, trees.timeout, trees.env(name, part))
                    if code != 0 or not says_version(output, item["version"]):
                        problems.append(f"{item['name']} says {output or 'nothing'} (exit {code}) in {part.path} at the "
                                        f"{name}, not the {kind} version {item['version']}")
    if problems:
        raise SetupError(sorted(set(problems)))


def check_locked(root: Path, reference: str, where: str, head: str, parts: list[Part], timeout: float) -> None:
    """Each command a profile leaves to the lock file (`environment.locked`) is one the lock file pins, at the reference
    and at the head (ADR 0150): any other would run from whatever PATH finds, so the gate stops before any check."""
    problems = []
    for part in parts:
        locked = (part.profile.get("environment") or {}).get("locked") or []
        if not locked or part.profile["pinned"] is None:
            continue
        lock = in_part(part, part.profile["pinned"]["lock"])
        for named, commit in ((where, reference), ("the head", head)):
            versions, why = pinned_versions(part, file_at(root, commit, lock) or "", timeout)
            if versions is None:
                problems.append(f"{lock} at {named} cannot be read for the commands left to it: {why}")
                continue
            problems += [f"{command} (profile {part.profile['name']}): left to the lock file (environment: locked), and "
                         f"{lock} at {named} does not pin it" for command in locked if command not in versions]
    if problems:
        raise SetupError(sorted(problems))


def shown_source(line: str) -> str:
    """A source as a result shows it: without a user or a password before the host, and without a query or a fragment,
    any of which may hold a token."""
    return re.sub(r"[?#].*", "?***", re.sub(r"//[^/@]*@", "//***@", line), count=1)


def check_sources(root: Path, head: str, parts: list[Part], timeout: float) -> list[Result]:
    """Every package source the lock file at the head names is on a host the profile records (ADR 0150). CI has no
    sandbox, so this is where a source nobody recorded is refused there."""
    results = []
    for part in parts:
        if "sources" not in part.profile:
            continue
        lock = in_part(part, part.profile["sources"]["lock"])
        if link := symlink_on(root, head, lock):
            results.append(Result("package-sources", part.path, False, [f"{lock}: {link} is a symbolic link, not read"]))
            continue
        text = file_at(root, head, lock)
        if text is None:
            results.append(Result("package-sources", part.path, False, [f"{lock} is not there at the head, so no source "
                                                                         "was read"]))
            continue
        output, why = read_lock(part, part.profile["sources"]["read"], text, timeout)
        if output is None:
            results.append(Result("package-sources", part.path, False, [f"{lock}: {why}"]))
            continue
        if text.strip() and not output.strip():
            results.append(Result("package-sources", part.path, False, [f"{lock} has text, and its reader printed no "
                                                                         "source"]))
            continue
        hosts = {item["host"] for item in part.profile["hosts"]}
        bad = []
        for line in sorted({line.strip() for line in output.splitlines() if line.strip()}):
            host = pinned_environment.source_host(line)
            if host is None:
                bad.append(f"{shown_source(line)}: not an https URL on the default port, with no user")
            elif host not in hosts:
                bad.append(f"{shown_source(line)}: {host} is not a host the profile records")
        results.append(Result("package-sources", part.path, not bad, bad))
    return results


# --- The environment of the profiles' commands (ADR 0089) ------------------------------------------

def docker_host() -> str | None:
    """Where Docker listens on this machine when only a Docker context in the home folder says so, or None. The checks do
    not see that folder, so it is looked up before. Only a local socket: a context for another machine needs the person's
    keys."""
    if ENV.get("DOCKER_HOST") or shutil.which("docker") is None:
        return None
    try:
        result = subprocess.run(["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"],
                                capture_output=True, text=True, timeout=30, env=ENV)
    except (OSError, subprocess.TimeoutExpired):
        return None  # no part may need Docker; a test that does says so itself
    host = result.stdout.strip()
    return host if result.returncode == 0 and host.startswith("unix://") else None


@functools.lru_cache(maxsize=None)
def shared_env() -> dict[str, str]:
    """What every profile command gets, but its home folder and its profile's caches."""
    env = {name: ENV[name] for name in PASSED_ON if name in ENV} | FIXED_ENV
    host = docker_host()
    return env | {"DOCKER_HOST": host} if host else env


def cache_folder() -> Path:
    """keyturn's own folder for what the profiles' tools download and build, kept between runs. Never the caches the person's
    own tools use: what is here was fetched by the gate, without any credentials."""
    base = Path(ENV.get("XDG_CACHE_HOME") or "")
    return (base if base.is_absolute() else Path.home() / ".cache") / "keyturn-gate"


def command_env(part: Part, home: Path) -> dict[str, str]:
    """The environment of a profile's command, with `home` as its home folder, and its pinned commands first on PATH."""
    caches = {name: str(cache_folder() / folder) for name, folder in part.profile["caches"].items()}
    env = {**shared_env(), **caches, "HOME": str(home)}
    if part.bins:
        env["PATH"] = os.pathsep.join([*part.bins, *([env["PATH"]] if env.get("PATH") else [])])
    return env


def make_caches(parts: list[Part]) -> None:
    for part in parts:
        for folder in part.profile["caches"].values():
            try:
                (cache_folder() / folder).mkdir(parents=True, exist_ok=True)
            except OSError as error:
                raise SetupError([f"cannot make the cache folder {cache_folder() / folder}: {error.strerror or error}"])


def check_versions(parts: list[Part], temp: Path, timeout: float) -> None:
    """Each tool is the same one in the checks' environment as for the caller. A version manager's command on PATH finds its
    tool through the home folder, and without it may fail, or run another version than the one the person chose. Run in an
    empty folder, so that nothing of the project runs with the caller's environment."""
    folder, home = temp / "versions", temp / "versions-home"
    folder.mkdir()
    home.mkdir()
    problems = []
    # A project's profile is not reviewed in keyturn's pull requests (ADR 0131): its version commands get the caller's
    # environment without the variables whose names say they hold a secret.
    plain = {name: value for name, value in ENV.items() if not SECRET_NAME.search(name)}
    for part in parts:
        pinned = pinned_commands(part)
        for tool in part.profile["tools"]:
            if tool["command"] in pinned:
                continue  # run from its pinned folder, whatever the caller's PATH finds; checked by check_pinned_environment
            code, expected = version_of(tool, folder, timeout, plain if part.project else ENV)
            if code != 0:
                problems.append(f"{tool['command']} does not say its version (exit {code}): {expected or 'no output'}")
                continue
            code, found = version_of(tool, folder, timeout, command_env(part, home))
            if code != 0 or found != expected:
                problems.append(f"{tool['command']} is another tool without your home folder, as the checks run (ADR 0089): "
                                f"{expected or 'no output'} with it, {found or 'no output'} (exit {code}) without it. Put the "
                                "folder that holds the tool itself first on PATH, not a version manager's command, and unset a "
                                "variable that selects its version")
    if problems:
        raise SetupError(sorted(set(problems)))


def version_of(tool: dict, folder: Path, timeout: float, env: dict[str, str]) -> tuple[int, str]:
    return run(tool["version"], folder, timeout, env)


# --- Checks --------------------------------------------------------------------------------------

def protected_patterns(parts: list[Part], qa: list[str]) -> list[str]:
    patterns = list(FIXED_PROTECTED) + qa
    for part in parts:
        # Anywhere in the repository: `conventions` puts a config above the part when the part's folder is one the developer may change.
        patterns += [f"**/{pattern}" for pattern in part.profile["protected"]]
        # A scan's ignore and allow files: protected for every role, `conventions` too, so only the maintainer changes
        # them, outside a task, with the accepted ADR that allows each entry (ADR 0104).
        patterns += [f"**/{pattern}" for pattern in part.profile["scan_ignores"]]
    patterns.append(SECRET_IGNORE)  # the gate's own secret scan's, the same (ADR 0130)
    return sorted(set(patterns), key=patterns.index)


def check_protected(paths: list[str], patterns: list[str]) -> Result:
    hits = sorted({f"{path} (matches {pattern})" for path in paths if path not in NOT_PROTECTED
                   for pattern in patterns if matches(path, pattern)})
    return Result("protected-paths", None, not hits, hits)


@dataclass
class Allowed:
    """What the project's accepted ADRs allow: by number, the text a line that names the ADR may contain ("- Allows: <text>"),
    and, for every line in a file matching a path pattern, the text it may contain without naming the ADR
    ("- Allows in <pattern>: <text>", ADR 0038), as (pattern, text, ADR number)."""
    named: dict[str, list[str]] = field(default_factory=dict)
    placed: list[tuple[str, str, str]] = field(default_factory=list)
    # "- Allows install scripts: <package>@<version>" (ADR 0055, ADR 0056): by "<package>@<version>", the ADR number.
    scripts: dict[str, str] = field(default_factory=dict)


def accepted_adrs(root: Path, base: str) -> Allowed:
    """What the project's ADRs accepted at a commit allow: the base, or the newest commit named as a document role's
    (ADR 0032), so that no ADR the developer's commits add can approve anything.

    Only the lines before the first "## " heading count: "- Status: accepted", one "- Allows: <text>" or
    "- Allows in <path pattern>: <text>" line per suppression it allows, and one "- Allows install scripts:
    <package>@<version>" line per package whose install script it allows.
    """
    listing = git(root, "ls-tree", "-z", "--name-only", f"{base}:{ADR_DIR}") if file_at(root, base, ADR_DIR) is not None else ""
    allowed = Allowed()
    for name in filter(None, listing.split("\0")):
        match = re.fullmatch(r"(\d{4})-.*\.md", name)
        text = file_at(root, base, f"{ADR_DIR}/{name}") if match else None
        if not match or not text:
            continue
        header = re.split(r"^## ", text, maxsplit=1, flags=re.M)[0]
        if re.search(r"^- Status: accepted\s*$", header, re.M):
            number = match.group(1)
            allowed.named[number] = [value for value in map(allowed_text, re.findall(r"^- Allows: (.+)$", header, re.M)) if value]
            for pattern, value in re.findall(r"^- Allows in `?([^`:\s]+)`?: (.+)$", header, re.M):
                if allowed_text(value):
                    allowed.placed.append((pattern, allowed_text(value), number))
            for value in re.findall(r"^- Allows install scripts: (.+)$", header, re.M):
                if allowed_text(value):
                    allowed.scripts.setdefault(allowed_text(value), number)
    return allowed


def allowed_text(value: str) -> str:
    """An allowed suppression as the ADR writes it, without the backticks around it (`//nolint:gosec`)."""
    value = value.strip()
    return value[1:-1].strip() if len(value) > 2 and value.startswith("`") and value.endswith("`") else value


def check_suppressions(root: Path, base: str, head: str, parts: list[Part], others: dict[str, str],
                       documents: str, qa: list[str]) -> list[Result]:
    # QA's commits are checked too: a suppression in QA's tests needs an ADR as the developer's does (ADR 0029).
    skip = {commit for commit, role in others.items() if role != "qa"}
    if others:  # commit by commit, leaving out the other roles' commits
        added = [line for commit, parents in range_commits(root, base, head) if commit not in skip
                 for line in added_lines(root, parents[0], commit)]
    else:
        added = added_lines(root, base, head)
    approved = accepted_adrs(root, documents)
    results = []
    for part in parts:
        patterns = [re.compile(pattern) for pattern in part.profile["suppressions"]]
        hits, paths = [], set()
        for path, number, text in added:
            name = PurePosixPath(path).name
            # A file outside every part is checked by every profile: nothing else builds or lints it.
            inside = part.contains(path) or not any(other.contains(path) for other in parts)
            if not inside or not any(matches(name, glob) for glob in part.profile["source_files"]):
                continue
            if any(pattern.search(text) for pattern in patterns):
                named = ADR_REF_RE.findall(text)
                # Approved only by an ADR that was accepted at the base and allows what this line writes: one the line
                # names, or one that allows it in this file's folder.
                if not any(allowed in text for adr in named for allowed in approved.named.get(adr, [])) and not any(
                        allowed in text and matches(path, where) for where, allowed, _ in approved.placed):
                    if not named:
                        reason = "names no accepted ADR"
                    elif not any(adr in approved.named for adr in named):
                        reason = f"names ADR-{', ADR-'.join(named)}, not accepted at the base"
                    else:
                        reason = f"ADR-{', ADR-'.join(named)} has no \"- Allows:\" line that this line contains"
                    hits.append(f"{path}:{number}: {text.strip()} ({reason})")
                    paths.add(path)
        # Marked when every finding is in QA's folders: QA writes them, and the developer may not change them (ADR 0065).
        qa_only = bool(hits) and all(in_qa(path, qa) for path in paths)
        results.append(Result("suppressions", part.path, not hits, hits, qa_only))
    return results


def in_qa(path: str, qa: list[str]) -> bool:
    return any(matches(path, pattern) for pattern in qa)


def run(command: list[str], cwd: Path, timeout: float, env: dict[str, str], daemons: list[dict] | None = None,
        kept: dict[int, list[re.Pattern]] | None = None) -> tuple[int, str]:
    """Run a profile's command; return its exit code and the end of its output. What it left running is stopped when it
    ends (ADR 0126), except the processes `daemons` (the profile's declaration) names, whose groups go into `kept`, the
    run's own record, to be stopped when its checkouts are removed. Without `kept`, nothing is kept."""
    if not cwd.is_dir():
        return 127, "the part's folder is not there at this commit"
    try:
        # A session of its own, so that a timeout stops what the command started too, not only the command.
        process = subprocess.Popen(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
                                   start_new_session=True)
    except FileNotFoundError:
        return 127, f"{command[0]}: command not found"
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        stop_group(process)
        try:
            check_kept(process.pid, kept)  # as after a command that ends: a daemon may have died meanwhile
        except BaseException:
            kill_group(process.pid)
            raise
        hint = " (a declared daemon that keeps the command's output open makes it wait: it must close or redirect it)" \
            if daemons else ""
        return 124, f"timed out after {timeout / 60:g} minutes{hint}"
    except BaseException:
        # Interrupted (Ctrl-C, or CI cancelling the job): the group is not ours to leave running.
        stop_group(process)
        raise
    try:
        stop_leftovers(process.pid, [re.compile(daemon["matches"]) for daemon in daemons or []] if kept is not None else [],
                       kept)
    except BaseException:
        kill_group(process.pid)  # interrupted while cleaning up: nothing of this command is kept
        raise
    output = (stdout + stderr).strip().splitlines()
    return process.returncode, "\n".join(output[-20:])


def stop_group(process: subprocess.Popen) -> None:
    """Kill a command's process group, and collect what is left of its output without waiting for long."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        process.kill()
    try:
        process.communicate(timeout=10)
    except subprocess.TimeoutExpired:
        pass  # a process that left the group still holds the pipes; the gate does not wait for it


def kill_group(group: int) -> None:
    try:
        os.killpg(group, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass  # nothing is left in it


def group_members(group: int) -> list[tuple[int, str]] | None:
    """The live processes still in a process group (zombies left out), with their command lines; None when they cannot
    be listed."""
    try:
        listing = subprocess.run(["ps", "-A", "-ww", "-o", "pid=,pgid=,stat=,args="], capture_output=True, text=True,
                                 env=ENV)
    except OSError:
        return None
    if listing.returncode != 0:
        return None
    members = []
    for line in listing.stdout.splitlines():
        fields = line.split(None, 3)
        if len(fields) >= 3 and fields[0].isdigit() and fields[1] == str(group) and not fields[2].startswith("Z"):
            members.append((int(fields[0]), fields[3] if len(fields) == 4 else ""))
    return members


def clean_group(group: int, patterns: list[re.Pattern]) -> bool:
    """Stop every process of a group that matches none of a profile's daemons; True when the group still holds a daemon
    and nothing else. When the processes cannot be listed, when no daemon is left, or when other processes keep
    appearing, the whole group is stopped and the answer is False: a daemon is lost, never a leftover kept."""
    for _ in range(3):  # again, for a process started while the first ones were stopped
        members = group_members(group)
        if members is None or not any(pattern.search(args) for _, args in members for pattern in patterns):
            kill_group(group)
            return False
        strays = [pid for pid, args in members if not any(pattern.search(args) for pattern in patterns)]
        if not strays:
            return True
        for pid in strays:
            try:
                os.kill(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
    kill_group(group)
    return False


def stop_leftovers(group: int, patterns: list[re.Pattern], kept: dict[int, list[re.Pattern]] | None) -> None:
    """Stop what a command that ended left in its process group (ADR 0126): all of it, or, when the profile declares
    daemons, every process that is none of them, keeping a group that holds one in `kept`. Then look again at every
    group already kept, so that what a daemon started since does not outlive the command either."""
    if patterns and kept is not None and clean_group(group, patterns):
        kept[group] = patterns
    elif not patterns:
        kill_group(group)
    check_kept(group, kept)


def check_kept(group: int, kept: dict[int, list[re.Pattern]] | None) -> None:
    """Look again at every group kept for a declared daemon but `group`, after any command (one that ended or one that
    timed out): what a daemon left or started since is stopped, and a group with no daemon left is stopped and dropped."""
    for other, other_patterns in list((kept or {}).items()):
        if other != group and not clean_group(other, other_patterns):
            del kept[other]  # pyright: ignore[reportOptionalSubscript]


def stop_kept(kept: dict[int, list[re.Pattern]]) -> None:
    """Stop the kept daemons' groups, with the signals that would interrupt it held until it is done. Only a group that
    still holds a declared daemon is stopped, so that a group id taken again by another process since is never hit;
    what a dead daemon left in it was stopped after the last command already."""
    held = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
    signal.pthread_sigmask(signal.SIG_BLOCK, held)
    try:
        for group, patterns in list(kept.items()):
            members = group_members(group)
            if members is None or any(pattern.search(args) for _, args in members for pattern in patterns):
                kill_group(group)
            del kept[group]
    finally:
        signal.pthread_sigmask(signal.SIG_UNBLOCK, held)


def count_tests(part: Part, tree: Path, timeout: float, env: dict[str, str],
                kept: dict[int, list[re.Pattern]] | None = None) -> tuple[int | None, str]:
    """The number of tests in the part's folder of a checkout, or None and why it could not be counted."""
    folder = tree / part.path
    if not folder.is_dir():
        return 0, "the folder is not there"
    code, output = run(part.profile["count_tests"], folder, timeout, env, part.profile["daemons"], kept)
    last = output.splitlines()[-1].strip() if output else ""
    if code != 0 or not re.fullmatch(r"[0-9]+", last):
        return None, f"count_tests failed (exit {code}): {output or 'no output'}"
    return int(last), ""


# What the gate turns off for the Git commands it runs in a clone: its hooks, and a monitor that would start a program.
GIT_OFF = ("-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false")


def check_out(root: Path, commit: str, folder: Path) -> None:
    """Check the commit out, detached, in a new shared clone of the repository in `folder` (ADR 0138). Nothing is written in
    the repository itself. These, and the rerun's `git rm` (ADR 0140), are the only Git commands the gate runs in a clone,
    all before any check runs there, and with hooks off: a check can then write to the clone's own Git folder (its hooks, or a setting that runs a program),
    and nothing the gate runs afterwards reads it."""
    # A checkout that cannot read a file still exits 0, and the clone cannot fetch what the repository lacks (a partial
    # clone's missing files): the checks would then run on a tree with files missing.
    missing = [line[1:] for line in git(root, "rev-list", "--objects", "--no-object-names", "--no-walk", "--missing=print", commit).splitlines()
               if line.startswith("?")]
    if missing:
        raise SetupError([f"the repository lacks {len(missing)} of the objects of {commit[:12]} (a partial clone?): fetch "
                          "them, or clone it without --filter, and run the gate again"])
    git(root, *GIT_OFF, "clone", "--shared", "--no-checkout", "--quiet", "--", str(root), str(folder))
    git(folder, *GIT_OFF, "checkout", "--detach", "--quiet", commit)


class Trees:
    """Fresh checkouts of the base and the head, each in a shared clone, so that only committed files are checked, and
    each part set up once in each."""

    def __init__(self, root: Path, base: str | None, head: str, temp: Path, timeout: float,
                 names: tuple[str, ...] = ("base", "head")):
        """With `names`, the folders' names under `temp`: one name (and no base) for a head alone, called "head"."""
        self.root, self.timeout = root, timeout
        self.paths, self.homes = {}, {}
        if len(names) == 1:
            trees = [("head", names[0], head)]
        elif base is None:
            raise ValueError("Trees: two trees need a base")
        else:
            trees = [("base", names[0], base), ("head", names[1], head)]
        for key, name, commit in trees:
            self.paths[key] = temp / name
            check_out(root, commit, self.paths[key])
            # A home folder of its own for each checkout, empty at the start, so that what one leaves there cannot help another.
            self.homes[key] = temp / f"{name}-home"
            self.homes[key].mkdir()
        self.prepared: dict[tuple[str, str], str] = {}
        # The groups of the declared daemons its commands started: this run's own, stopped when it is removed (ADR 0126).
        self.kept: dict[int, list[re.Pattern]] = {}

    def remove(self) -> None:
        stop_kept(self.kept)  # the declared daemons run in these checkouts; none outlives them
        for folder in [*self.paths.values(), *self.homes.values()]:
            # What is left (a file a check made read-only) goes with the run's temporary folder.
            shutil.rmtree(folder, ignore_errors=True)

    def env(self, name: str, part: Part) -> dict[str, str]:
        return command_env(part, self.homes[name])

    def prepare(self, name: str, part: Part) -> str:
        """Run the profile's setup in the part's folder once; return "" when it worked, or why it did not."""
        key = (name, part.path)
        if key not in self.prepared:
            folder = self.paths[name] / part.path
            problem = ""
            tree = self.paths[name].resolve()
            if folder.exists() and tree != folder.resolve() and tree not in folder.resolve().parents:
                problem = f"{part.path} leads outside the repository (a symbolic link?); only the committed folder is checked"
            elif folder.is_dir():
                for command in part.profile["setup"]:
                    code, output = run(command, folder, self.timeout, self.env(name, part), part.profile["daemons"], self.kept)
                    if code != 0:
                        problem = f"setup failed (exit {code}): {output or 'no output'}"
                        break
            self.prepared[key] = problem
        return self.prepared[key]


def count_in(trees: Trees, name: str, part: Part) -> tuple[int | None, str]:
    problem = trees.prepare(name, part)
    if problem:
        return None, problem
    return count_tests(part, trees.paths[name], trees.timeout, trees.env(name, part), trees.kept)


def check_test_count(trees: Trees, parts: list[Part]) -> list[Result]:
    results = []
    for part in parts:
        before, why_before = count_in(trees, "base", part)
        after, why_after = count_in(trees, "head", part)
        if before is None or after is None:
            details = [f"at the base: {why_before}" if before is None else "", f"at the head: {why_after}" if after is None else ""]
            results.append(Result("test-count", part.path, False, [d for d in details if d]))
        else:
            results.append(Result("test-count", part.path, after >= before, [f"{before} tests at the base, {after} at the head"]))
    return results


def check_profile(trees: Trees, parts: list[Part]) -> list[Result]:
    results = []
    for part in parts:
        problem = trees.prepare("head", part)
        for check in part.profile["checks"]:
            if problem:
                results.append(Result(check["name"], part.path, False, [f"not run: {problem}"]))
                continue
            code, output = run(check["run"], trees.paths["head"] / part.path, trees.timeout, trees.env("head", part),
                               part.profile["daemons"], trees.kept)
            details = [] if code == 0 else [f"exit {code}: {output or 'no output'}"]
            results.append(Result(check["name"], part.path, code == 0, details))
    return results


def scan_gaps(parts: list[Part]) -> list[dict]:
    """The kinds of scan each part's profile does not run (ADR 0104): a known gap, never a pass."""
    return [{"part": part.path, "profile": part.profile["name"], "kinds": missing}
            for part in parts if (missing := [kind for kind in SCAN_KINDS if part.profile["scans"][kind] is None])]


# --- The gate's own scanners (ADR 0120) and its secret scan (ADR 0130) ---------------------------

# The pins of the gate's own scanners, moved only in a pull request to keyturn (ADR 0120).
SCANNERS_FILE = Path(__file__).with_name("scanners.json")
SECRET_SCANNER = "betterleaks"
# The fingerprints of findings the maintainer lets through (ADR 0130): read at the base, and protected for every role,
# `conventions` too, as a profile's `scan_ignores` (ADR 0104).
EVIDENCE_IMAGES = (".png", ".jpg", ".jpeg", ".gif", ".webp")
SECRET_IGNORE = "keyturn/secret-scan-ignore.txt"
SHA256_RE = re.compile(r"[0-9a-f]{64}")
# The one line of the scanner's log that is not a problem: how many findings it wrote to its report.
LEAKS_FOUND_RE = re.compile(r"\S+ WRN leaks found: \d+")
DOWNLOAD_TIMEOUT = 300
DOWNLOAD_TRIES = 3


def platform_name() -> str:
    """The machine's platform as the scanners' release archives name it, or "" for one the gate is not run on."""
    system = platform.system().lower()
    machine = {"x86_64": "x64", "amd64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(platform.machine().lower(), "")
    return f"{system}_{machine}" if system in ("darwin", "linux") and machine else ""


def load_pin(name: str, file: Path = SCANNERS_FILE) -> dict:
    """The pin of one of the gate's scanners: its version, archive URL, binary, and a SHA-256 for each platform."""
    try:
        pin = json.loads(file.read_text(encoding="utf-8"))[name]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SetupError([f"cannot read the pin of {name} in {file}: {error}"])
    if not (isinstance(pin, dict) and all(isinstance(pin.get(key), str) and pin[key] for key in ("version", "url", "binary"))
            and is_plain_name(pin["binary"]) and isinstance(pin.get("sha256"), dict)
            and all(isinstance(value, str) and SHA256_RE.fullmatch(value) for value in pin["sha256"].values())):
        raise SetupError([f"{file}: {name}: needs a version, a url, a binary, and a sha256 for each platform"])
    return pin


def file_sha256(file: Path) -> str:
    digest = hashlib.sha256()
    with file.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(name: str, version: str, url: str, archive: Path, expected: str) -> Path:
    """Download the archive with curl into a new partial file next to `archive`, and return that file once its SHA-256 is
    the pinned one (ADR 0139): HTTPS only, redirects included, with no configuration file of the person's. Up to
    DOWNLOAD_TRIES tries in all, on a failed or cut transfer or a checksum that does not match (a server can end a response
    early without curl seeing it), each with its own time limit, DOWNLOAD_TIMEOUT. A failed try leaves nothing in the
    cache."""
    curl = shutil.which("curl", path=ENV.get("PATH"))
    if curl is None:
        raise SetupError([f"curl is not on PATH: the gate downloads {name} {version} with it, from {url}"])
    problem = ""
    for _ in range(DOWNLOAD_TRIES):
        partial = None
        try:
            with tempfile.NamedTemporaryFile(dir=archive.parent, prefix=archive.name + ".", suffix=".part",
                                             delete=False) as stream:
                partial = Path(stream.name)
            # --disable must come first, or curl reads the person's .curlrc before it.
            result = subprocess.run([curl, "--disable", "--silent", "--show-error", "--fail", "--location",
                                     "--max-redirs", "5", "--proto", "=https", "--proto-redir", "=https",
                                     "--max-time", str(DOWNLOAD_TIMEOUT), "--output", str(partial), "--", url],
                                    stdin=subprocess.DEVNULL, capture_output=True, env=ENV)
            if result.returncode != 0:
                error = result.stderr.decode("utf-8", errors="replace").strip()
                problem = f"curl failed (exit {result.returncode}): {error or 'no output'}"
            elif (actual := file_sha256(partial)) != expected:
                problem = f"the archive from {url} has SHA-256 {actual}, not the pinned {expected}"
            else:
                return partial
        except BaseException:
            if partial is not None:
                partial.unlink(missing_ok=True)
            raise
        partial.unlink(missing_ok=True)
    raise SetupError([f"{name} {version}: {problem}, after {DOWNLOAD_TRIES} tries: not run"])


def install_scanner(name: str, pin: dict, cache: Path, temp: Path, platform_id: str | None = None) -> Path:
    """Check the pinned archive, downloading it into the cache when it is not there or does not match, and unpack its
    binary into a new folder of this run; return the binary's path (ADR 0120). Only the archive is kept: a binary a
    check could have changed is never run, and an archive that was changed fails its checksum and is downloaded again."""
    platform_id = platform_name() if platform_id is None else platform_id
    expected = pin["sha256"].get(platform_id)
    if expected is None:
        raise SetupError([f"{name} {pin['version']} has no pin for this platform ({platform_id or platform.platform()}): "
                          f"the gate runs on {', '.join(sorted(pin['sha256']))}"])
    url = pin["url"].format(version=pin["version"], platform=platform_id)
    archive = cache / "scanners" / f"{name}-{pin['version']}-{platform_id}.tar.gz"
    try:
        archive.parent.mkdir(parents=True, exist_ok=True)
        folder = temp / "scanners" / name
        folder.mkdir(parents=True)
        # The copy this run checks is the one it unpacks: the cached archive could change between the two.
        copy = folder / archive.name
        if archive.is_file():
            shutil.copyfile(archive, copy)
        if not copy.is_file() or file_sha256(copy) != expected:
            partial = download(name, pin["version"], url, archive, expected)
            shutil.copyfile(partial, copy)
            partial.replace(archive)
            if file_sha256(copy) != expected:
                raise SetupError([f"{name} {pin['version']}: its archive changed while the gate copied it: not run"])
        binary = folder / pin["binary"]
        with tarfile.open(copy, "r:gz") as bundle:
            members = [member for member in bundle.getmembers() if member.isfile()
                       and member.name.removeprefix("./") == pin["binary"]]
            if len(members) != 1:
                raise SetupError([f"{name} {pin['version']}: the archive has no single file named {pin['binary']}"])
            source = bundle.extractfile(members[0])
            if source is None:
                raise SetupError([f"{name} {pin['version']}: cannot read {pin['binary']} in the archive"])
            with source, binary.open("wb") as stream:
                shutil.copyfileobj(source, stream)
        copy.unlink()
        binary.chmod(0o755)
        return binary
    except SetupError:
        raise
    except (OSError, ValueError, tarfile.TarError) as error:
        raise SetupError([f"cannot install {name} {pin['version']} from {url}: {error}"])


def scanner_problem(line: str) -> str:
    """What a line of the scanner's log says, without what it quotes: its message, before its first key=value."""
    words = line.split(" ", 2)
    message = words[2] if len(words) == 3 else line
    return re.split(r"\s+[a-z_]+=", message, maxsplit=1)[0].strip()[:200]


def scanner_config(binary: Path, folder: Path, env: dict[str, str], timeout: float) -> Path | str:
    """The pinned scanner's own rules, without the filter that skips whole paths before any rule runs (for example,
    `node_modules/`, `vendor/`, images, and lock files), so that no path is a place where a secret passes (ADR 0130).
    Return the config's path, or what went wrong."""
    try:
        shown = subprocess.run([str(binary), "config", "show", "toml"], cwd=folder, env=env, capture_output=True,
                               text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        return f"cannot read its rules: {error}"
    lines = shown.stdout.splitlines()
    rules = next((index for index, line in enumerate(lines) if line.strip() == "[[rules]]"), None)
    if shown.returncode != 0 or rules is None:
        return f"cannot read its rules (exit {shown.returncode})"
    head = lines[:rules]
    start = next((index for index, line in enumerate(head) if line.startswith("prefilter")), None)
    if start is not None:
        if head[start].strip() != "prefilter = '''":
            return "its rules have a path filter the gate cannot take out"
        end = next((index for index in range(start + 1, len(head)) if head[index].strip() == "'''"), None)
        if end is None:
            return "its rules have a path filter the gate cannot take out"
        head = head[:start] + head[end + 1:]
    if any(line.startswith("prefilter") or line.strip() == "[extend]" for line in head):
        return "its rules have a path filter the gate cannot take out"
    config = folder / "rules.toml"
    config.write_text("\n".join(head + lines[rules:]) + "\n", encoding="utf-8")
    return config


def scan_secrets(root: Path, ignore_at: str | None, target: list[str], binary: Path, version: str, temp: Path,
                 timeout: float) -> list[str]:
    """Run the pinned scanner on `target` (its `--revision` or `--commit-list-file` argument, or none for every commit),
    with its patches, merges, and messages, over the whole repository (ADR 0130), and the maintainer's fingerprints as
    they are at `ignore_at`. Return each finding, named by its rule, file, line, and commit, never shown. A scan that
    is not complete raises SetupError: an unexpected exit code, a line of the scanner's log other than its count of
    findings (for example, content it skipped), or a report that does not say the scan was complete, by this version,
    with as many findings as it lists. The gate and `task_branch.py push` share it."""
    folder = Path(tempfile.mkdtemp(prefix="secrets-", dir=temp))
    (folder / "home").mkdir()
    report = folder / "report.json"
    # The scanner runs Git itself: it reads the commits as they are, as the gate does (ENV).
    env = {**shared_env(), "HOME": str(folder / "home"), "GIT_NO_REPLACE_OBJECTS": "1"}
    config = scanner_config(binary, folder, env, timeout)
    if isinstance(config, str):
        raise SetupError([f"{SECRET_SCANNER} {version}: {config}"])
    command = [str(binary), "git", f"--config={config}", "--redact", "--silent", "--no-color", "--log-level=warn",
               "--no-allow-signatures", "--git-max-blob-mib=0", "--include=merges,commit-messages", *target,
               "-o", str(report)]
    ignore = file_at(root, ignore_at, SECRET_IGNORE) if ignore_at is not None else None
    if ignore is not None:
        (folder / "ignore.txt").write_text(ignore, encoding="utf-8")
        command.append(f"--ignore-file={folder / 'ignore.txt'}")
    command.append(str(root))
    try:
        process = subprocess.Popen(command, cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
                                   start_new_session=True)
    except OSError as error:
        raise SetupError([f"cannot run {SECRET_SCANNER}: {error.strerror or error}"])
    try:
        _stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        stop_group(process)
        raise SetupError([f"{SECRET_SCANNER} timed out after {timeout / 60:g} minutes"])
    except BaseException:
        stop_group(process)
        raise
    problems = [scanner_problem(line) for line in stderr.splitlines() if line.strip() and not LEAKS_FOUND_RE.fullmatch(line)]
    if problems:
        raise SetupError([f"{SECRET_SCANNER} did not scan everything: {problem}" for problem in problems])
    try:
        record = json.loads(report.read_text(encoding="utf-8"))
        scan, findings = record["scan"], record["findings"]
        complete = (str(record["schema_version"]) == "1" and scan["state"] == "complete" and scan["betterleaks_version"] == version
                    and isinstance(findings, list) and scan["num_findings"] == len(findings))
    except (OSError, ValueError, KeyError, TypeError):
        complete, findings = False, []
    finally:
        shutil.rmtree(folder, ignore_errors=True)  # the report holds no value, but nothing of the scan is kept
    if process.returncode not in (0, 1) or not complete or (process.returncode == 1) != bool(findings):
        raise SetupError([f"{SECRET_SCANNER} exited {process.returncode} without a complete report"])
    details = []
    for finding in findings:
        try:
            path = finding["location"].get("path")
            line = finding["location"].get("start_line")
            commit = str(finding["attributes"].get("git.sha", ""))[:12]
            where = f"{path}{f':{line}' if line else ''}" if path else "a commit message"
            details.append(f"{finding['rule_id']} in {where}{f' at {commit}' if commit else ''}")
        except (AttributeError, KeyError, TypeError):
            details.append("a finding the gate cannot read")
    details = sorted(set(details))
    if len(details) > 1:  # a long line can be cut where it is shown: the count says how many there are
        details.insert(0, f"{len(details)} findings")
    return details


def check_secrets(root: Path, base: str, head: str, binary: Path, version: str, temp: Path, timeout: float) -> Result:
    """The `secrets` check: every commit of the range, with the fingerprints at the base. A scan that is not complete
    stops the gate (exit 2), so that a `FAIL secrets` line always means a secret was found."""
    details = scan_secrets(root, base, [f"--revision={base}..{head}"], binary, version, temp, timeout)
    return Result("secrets", None, not details, details or [f"{SECRET_SCANNER} {version}: no secret found"], scan="secrets")


def binary_files(root: Path, revisions: list[str]) -> tuple[list[str], int]:
    """The files that a commit of `revisions` adds or changes and that Git takes for binary, so that the scanner gets no
    patch to read: named as not scanned, never passed (ADR 0130). The images of QA's evidence folders (by their file
    extension) are only counted; any other file there is named."""
    # Both ways a file can get no patch: Git's own judgment (with whatever attributes the clone has), and the bytes
    # themselves (a NUL in the first 8000, as Git judges a file with no attribute), so that no local attribute file can
    # hide one. Merges are compared with their first parent, as the scanner does.
    common = ["--format=", "--no-renames", "--diff-filter=ACMRT", "--diff-merges=first-parent", "-z"]
    output = git(root, "log", *common, "--numstat", *revisions, "--")
    files = {entry.split("\t", 2)[2].lstrip("\n") for entry in output.split("\0")
             if entry.strip("\n").startswith("-\t-\t")} - {""}
    fields = git(root, "log", *common, "--raw", "--no-abbrev", *revisions, "--").split("\0")
    blobs: dict[str, list[str]] = {}
    for index in range(0, len(fields) - 1, 2):
        meta, name = fields[index].strip("\n").split(), fields[index + 1]
        if len(meta) == 5 and meta[0].startswith(":") and not meta[1].startswith("160"):  # not a submodule
            blobs.setdefault(meta[3], []).append(name)  # one blob can be at several paths: each is named
    if blobs:
        batch = subprocess.run(["git", "-C", str(root), "cat-file", "--batch"], capture_output=True, env=ENV,
                               input="".join(f"{sha}\n" for sha in blobs).encode())
        if batch.returncode != 0:
            raise SetupError([f"git cat-file --batch: {batch.stderr.decode('utf-8', errors='replace').strip()}"])
        data, at = batch.stdout, 0
        for sha, names in blobs.items():
            end = data.index(b"\n", at)
            size = int(data[at:end].split()[2])
            if b"\0" in data[end + 1:end + 1 + min(size, 8000)]:
                files.update(names)
            at = end + 1 + size + 1
    files = sorted(files)
    evidence = [name for name in files if name.startswith("keyturn/client/evidence/")
                and name.lower().endswith(EVIDENCE_IMAGES)]
    return [name for name in files if name not in evidence], len(evidence)


def gap_where(gap: dict) -> str:
    """The part a gap is in, for the gate's last line."""
    return f" [{gap['part']}]"


def mark_qa_only(root: Path, head: str, temp: Path, trees: Trees, parts: list[Part], qa: list[str],
                 results: list[Result]) -> None:
    """Mark each failing profile check that passes when the head is checked again without QA's files (ADR 0065).

    The second run is in a new checkout of the head with QA's files (as Git tracks them) removed, and repeats what the
    first run did there, in the same order: each part's setup, its install-scripts comparison, its test count, then every
    check of every part. So a check runs again in the state it first ran in, and never sees what a later check or part
    made the first time (another part's build output, a warm cache). Only a failing check of a part that holds some of
    QA's files, whose setup worked, and whose first run did not time out can be marked: removing nothing tells nothing,
    a check that never ran has no result to compare, and a timeout may pass on a second run for other reasons."""
    by_path = {part.path: part for part in parts}
    scans = {(part.path, name) for part in parts for name in part.profile["scans"].values() if name is not None}
    failing = [result for result in results if result.part is not None and not result.passed
               and (result.part, result.check) not in scans
               and not trees.prepare("head", by_path[result.part])
               and not result.details[0].startswith("exit 124:")]
    if not failing:
        return
    # Listed in the project's repository, never in a checkout a check has run in (ADR 0138).
    tracked = git(root, "ls-tree", "-r", "-z", "--name-only", "--full-tree", head).split("\0")
    removed = [path for path in filter(None, tracked) if in_qa(path, qa)]
    failing = [result for result in failing
               if result.part is not None and any(by_path[result.part].contains(path) for path in removed)]
    if not failing:
        return
    again = Trees(root, None, head, temp, trees.timeout, names=("without-qa",))
    try:
        # The clone's last Git command, before any check runs there, with hooks off (ADR 0140).
        git(again.paths["head"], *GIT_OFF, "--literal-pathspecs", "rm", "-q", "-f", "--pathspec-from-file=-",
            "--pathspec-file-nul", input_text="\0".join(removed) + "\0")
        for part in parts:  # as check_install_scripts and check_test_count did at the head
            if part.profile["install_scripts"] is not None:
                unmarked_scripts(again, part)
        for part in parts:
            count_in(again, "head", part)
        passed = {(result.check, result.part) for result in check_profile(again, parts) if result.passed}
    finally:
        again.remove()
    for result in failing:
        result.qa_only = (result.check, result.part) in passed


def in_part(part: Part, name: str) -> str:
    return name if part.path == "." else f"{part.path}/{name}"


def read_lock(part: Part, command: list[str], text: str, timeout: float) -> tuple[str | None, str]:
    """What a profile's command prints for a lock file's text ("" when there is none), run in an empty folder (its
    home folder too), or None and why it failed."""
    with tempfile.TemporaryDirectory(prefix="keyturn-lock-") as folder:
        try:
            # In a session of its own, stopped whole when it ends, like every profile command (ADR 0126).
            process = subprocess.Popen(command, cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, text=True, env=command_env(part, Path(folder)),
                                       start_new_session=True)
        except OSError as error:
            return None, str(error)
        try:
            stdout, stderr = process.communicate(input=text, timeout=timeout)
        except subprocess.TimeoutExpired:
            stop_group(process)
            return None, f"timed out after {timeout / 60:g} minutes"
        except BaseException:
            stop_group(process)
            raise
        kill_group(process.pid)
    if process.returncode != 0:
        return None, (stdout + stderr).strip() or f"exit {process.returncode}"
    return stdout, ""


def pinned_versions(part: Part, text: str, timeout: float) -> tuple[dict[str, str] | None, str]:
    """The versions the profile's `pinned.read` reads from a lock file's text ("" when there is none), by tool name."""
    output, why = read_lock(part, part.profile["pinned"]["read"], text, timeout)
    if output is None:
        return None, why
    versions = {}
    for line in output.splitlines():
        name, _, version = line.strip().partition(" ")
        if name:
            versions[name] = version.strip()
    return versions, ""


def check_pinned(root: Path, reference: str, where: str, head: str, parts: list[Part], timeout: float) -> list[Result]:
    """The profile's tools at the head are at the versions in the lock file at the reference: the newest commit named as
    conventions', or else the base (ADR 0040). A tool missing at one and present at the other is a change too."""
    results = []
    for part in parts:
        if part.profile["pinned"] is None:
            continue
        lock = in_part(part, part.profile["pinned"]["lock"])
        links = [f"{lock} at {name}: {link} is a symbolic link, so the lock file is not read through it"
                 for name, commit in ((where, reference), ("the head", head)) if (link := symlink_on(root, commit, lock))]
        if links:
            results.append(Result("pinned-tools", part.path, False, links))
            continue
        before, why_before = pinned_versions(part, file_at(root, reference, lock) or "", timeout)
        after, why_after = pinned_versions(part, file_at(root, head, lock) or "", timeout)
        if before is None or after is None:
            details = [f"{lock} at {where}: {why_before}" if before is None else "", f"{lock} at the head: {why_after}" if after is None else ""]
            results.append(Result("pinned-tools", part.path, False, [d for d in details if d]))
            continue
        changed = [f"{name}: {before.get(name) or 'not installed'} at {where}, {after.get(name) or 'not installed'} at the head"
                   for name in sorted(set(before) | set(after)) if (before.get(name) or "") != (after.get(name) or "")]
        results.append(Result("pinned-tools", part.path, not changed, changed))
    return results


def architect_commit(root: Path, base: str, head: str, others: dict[str, str]) -> tuple[str, str]:
    """The newest commit in the range named as spec's or design's, or else the base, and how to name it in a result. Only
    the architect writes "- Allows install scripts:" (ADR 0055), so a conventions commit, which may write ADRs too, is
    not where those lines are read (ADR 0056)."""
    reference, where = base, "the base"
    for commit, _ in range_commits(root, base, head):
        if others.get(commit) in ("spec", "design"):
            reference, where = commit, f"the {others[commit]} commit {commit[:12]}"
    return reference, where


def unmarked_scripts(trees: Trees, part: Part) -> list[str]:
    """What the profile's `installed` command prints, run in the part's folder at the head after the setup: one line per
    installed package whose own manifest has an install script that the lock file does not mark (ADR 0056). The setup
    checked each package against the lock file's integrity hash, so the manifest it reads is the published one."""
    problem = trees.prepare("head", part)
    if problem:
        return [f"installed packages not compared with the lock file: {problem}"]
    code, output = run(part.profile["install_scripts"]["installed"], trees.paths["head"] / part.path, trees.timeout,
                       trees.env("head", part), part.profile["daemons"], trees.kept)
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    if code != 0:
        return [f"installed packages not compared with the lock file (exit {code}): {output or 'no output'}"]
    return lines


def architect_allowances(root: Path, base: str, reference: str, others: dict[str, str]) -> dict[str, str]:
    """The "- Allows install scripts:" lines accepted at the reference, without any that a commit of another role than
    spec or design added last: a design commit after a conventions commit must not make the conventions commit's own
    allowance count (ADR 0056). Each commit up to the reference is compared with the one before it."""
    allowed = accepted_adrs(root, reference).scripts
    if reference == base:
        return allowed
    previous, added_by = set(accepted_adrs(root, base).scripts), {}
    for commit, _ in range_commits(root, base, reference):
        now = set(accepted_adrs(root, commit).scripts)
        for value in now - previous:
            added_by[value] = others.get(commit, "")
        previous = now
    # A line at the base and never removed since has no entry: it counts.
    return {value: number for value, number in allowed.items() if added_by.get(value, "design") in ("spec", "design")}


def check_install_scripts(root: Path, base: str, head: str, parts: list[Part], others: dict[str, str],
                          trees: Trees) -> list[Result]:
    """Every package with an install script in the lock file at the head that was not there, at that version, at the base
    is allowed by an ADR accepted at the newest spec or design commit, or else at the base; and no package installed at
    the head has an install script that the lock file does not mark (ADR 0056)."""
    timeout = trees.timeout
    reference, where = architect_commit(root, base, head, others)
    allowed = architect_allowances(root, base, reference, others)
    results = []
    for part in parts:
        if part.profile["install_scripts"] is None:
            continue
        lock = in_part(part, part.profile["install_scripts"]["lock"])
        links = [f"{lock} at {name}: {link} is a symbolic link, so the lock file is not read through it"
                 for name, commit in (("the base", base), ("the head", head)) if (link := symlink_on(root, commit, lock))]
        if links:
            results.append(Result("install-scripts", part.path, False, links))
            continue
        found = {}
        for name, commit in (("the base", base), ("the head", head)):
            output, why = read_lock(part, part.profile["install_scripts"]["read"], file_at(root, commit, lock) or "", timeout)
            if output is None:
                results.append(Result("install-scripts", part.path, False, [f"{lock} at {name}: {why}"]))
                break
            found[name] = {line.strip() for line in output.splitlines() if line.strip()}
        else:
            new = sorted(found["the head"] - found["the base"])
            hits = [f"{lock}: {package} runs scripts on install, and no ADR accepted at {where} has "
                    f"\"- Allows install scripts: {package}\"" for package in new if package not in allowed]
            hits += unmarked_scripts(trees, part)
            details = hits or [f"{package}: allowed by ADR-{allowed[package]}" for package in new]
            results.append(Result("install-scripts", part.path, not hits, details))
    return results


def conventions_commit(root: Path, base: str, head: str, others: dict[str, str]) -> tuple[str, str]:
    """The newest commit in the range named as conventions', or else the base, and how to name it in a result."""
    reference, where = base, "the base"
    for commit, _ in range_commits(root, base, head):
        if others.get(commit) == "conventions":
            reference, where = commit, f"the conventions commit {commit[:12]}"
    return reference, where


def read_versions(trees: Trees, parts: list[Part]) -> list[dict]:
    """The versions of the tools each part's checks ran, from its profile's `versions` command at the head (ADR 0037).
    Only recorded: a command that fails says so, and never fails the gate."""
    records = []
    for part in parts:
        problem = trees.prepare("head", part)
        if problem:
            lines = [f"not read: {problem}"]
        else:
            code, output = run(part.profile["versions"], trees.paths["head"] / part.path, trees.timeout,
                               trees.env("head", part), part.profile["daemons"], trees.kept)
            lines = [line.strip() for line in output.splitlines() if line.strip()]
            if code != 0 or not lines:
                lines = [f"not read (exit {code}): {'; '.join(lines) or 'no output'}"]
        records.append({"part": part.path, "profile": part.profile["name"], "versions": lines})
    return records


def statuses_moved(root: Path, parent: str, commit: str) -> bool:
    """Whether a commit adds, removes, or moves a "Status" line of the threat model, rather than only changing one."""
    def shape(text: str | None) -> str | None:
        return None if text is None else re.sub(r"^- Status: .*$", "- Status:", text, flags=re.M)
    return shape(file_at(root, parent, THREAT_MODEL)) != shape(file_at(root, commit, THREAT_MODEL))


def parse_others(root: Path, values: list[str]) -> dict[str, str]:
    """`--others` values, each one or more ROLE:COMMIT separated by spaces, as {commit: role}."""
    others: dict[str, str] = {}
    problems = []
    for value in (word for text in values for word in text.split()):
        role, _, rev = value.partition(":")
        if role not in ROLE_PATHS or not re.fullmatch(r"[0-9a-f]{7,64}", rev):
            problems.append(f"--others {value}: use ROLE:COMMIT, with ROLE one of {', '.join(ROLE_PATHS)} and COMMIT a hexadecimal hash")
            continue
        try:
            commit = commit_of(root, rev)
        except SetupError as error:
            problems += error.problems
            continue
        if not commit.startswith(rev):  # a ref whose name looks like a hash
            problems.append(f"--others {value}: {rev} is not the start of a commit's hash")
            continue
        if others.get(commit, role) != role:
            problems.append(f"--others {value}: the commit is also named as {others[commit]}'s")
        others[commit] = role
    if problems:
        raise SetupError(problems)
    return others


def documents_commit(root: Path, base: str, head: str, others: dict[str, str]) -> str:
    """Where the design and the ADRs are read: the newest commit named as spec's, design's, or conventions', or else the base.

    Stops when such a commit comes after a commit that is not named, since the developer is then judged against
    documents that changed after their work started (ADR 0031, ADR 0032).
    """
    documents, developer = base, None
    for commit, _ in range_commits(root, base, head):
        role = others.get(commit)
        if role in DOCUMENT_ROLES:
            if developer is not None:
                raise SetupError([f"the commits named as other roles' do not match the range: {commit[:12]} ({role}): "
                                  f"comes after {developer[:12]}, which is not named; the documents are fixed before "
                                  "the developer's work"])
            documents = commit
        elif role is None:
            developer = developer or commit
    return documents


def check_others(root: Path, base: str, head: str, others: dict[str, str], qa: list[str], configs: list[str],
                 evidence: list[str], scan_ignores: Sequence[str] = ()) -> None:
    """Stop unless each commit named as another role's is in the range and changes only what that role may write (ADR 0029).

    A scan's ignore and allow files are no role's, whatever a role's paths cover (QA's folders, or a config that is
    also in `protected` or `pinned`): only the maintainer changes them, outside a task (ADR 0104)."""
    commits = dict(range_commits(root, base, head))
    problems = [f"{commit[:12]} ({role}): not in the range" for commit, role in others.items() if commit not in commits]
    if others:  # without a list, a merge is checked like any commit (ADR 0028)
        problems += [f"{commit[:12]}: a merge in the range; a task run by deliver has none" for commit, parents in commits.items()
                     if len(parents) > 1]
    for commit, role in others.items():
        if commit not in commits or len(commits[commit]) != 1:
            continue
        parent = commits[commit][0]
        allowed = ROLE_PATHS[role] + {"qa": qa + evidence, "conventions": configs}.get(role, [])
        outside = [path for path in name_status(root, parent, commit)
                   if any(matches(path, p) for p in scan_ignores) or not any(matches(path, p) for p in allowed)]
        problems += [f"{commit[:12]} ({role}): changes {path}, which {'an' if role[0] in 'aeiou' else 'a'} {role} commit may not" for path in outside]
        if role == "security-review":
            diff = git(root, "diff", "--no-color", "--no-ext-diff", "--text", "--no-textconv", "--unified=0", parent, commit,
                       "--", THREAT_MODEL)
            # Only the lines after the first hunk header are content: an added line "++ x" shows as "+++ x" (#118).
            changed, in_hunk = [], False
            for row in diff.split("\n"):
                if row.startswith("@@"):
                    in_hunk = True
                elif in_hunk and row[:1] in ("+", "-"):
                    changed.append(row)
            # A lone carriage return inside a row is a line break where the threat model is read (Markdown).
            if (any(not re.match(r"[+-]- Status: ", row) or "\r" in row.removesuffix("\r") for row in changed)
                    or statuses_moved(root, parent, commit)):
                problems.append(f"{commit[:12]} (security-review): changes a line of {THREAT_MODEL} other than a \"Status\" line")
    if problems:
        raise SetupError(["the commits named as other roles' do not match the range: " + problem for problem in problems])


# --- A task's range, found by the gate itself (CI) -------------------------------------------------

STATE_DIR = "keyturn/internal/state"
TASK_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
STATE_COMMIT_RE = re.compile(r"- `([0-9a-f]{7,40})`: ([a-z-]+), round [1-9][0-9]*")
# The steps of the task state file whose commits are another role's, and "answer" (ADR 0058), which "Commits" names
# though it is no step; "implement" is the developer's.
LATER_ROLES = ("qa", "answer", "security-review", "review", "deliver", "merge")


def state_section(text: str, name: str) -> list[str]:
    """The lines of one "## " section of a task state file."""
    lines, inside = [], False
    for line in re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).splitlines():
        if line.startswith("## "):
            inside = line[3:].strip() == name
        elif inside:
            lines.append(line.strip())
    return lines


def state_commits(text: str, where: str) -> list[tuple[str, str]]:
    """The "Commits" lines of a task state file, as (short hash, step), oldest first."""
    listed = []
    for line in state_section(text, "Commits"):
        if not line.startswith("- "):
            continue
        match = STATE_COMMIT_RE.fullmatch(line)
        if match is None:
            raise SetupError([f"{where}: a \"Commits\" line is not `- `<commit>`: <step>, round <n>`: {line}"])
        listed.append((match.group(1), match.group(2)))
    return listed


def step_status(text: str, step: str) -> str:
    """A step's status in the steps table of a task state file, or "" when it has no row."""
    for line in state_section(text, "Steps"):
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) >= 2 and cells[0] == step:
            return cells[1]
    return ""


def conventions_recorded(text: str) -> bool:
    return step_status(text, "conventions") == "done"


def vouched_documents(value: str, task: str) -> str:
    """The full SHA the maintainer vouched for as the task's documents, from the repository variable KEYTURN_DOCUMENTS
    (entries "<task>:<full SHA>", separated by spaces, commas, or new lines), or "" when it has none for the task
    (ADR 0057). The agents' token cannot write the variable, so the developer cannot vouch for a redo."""
    found, problems = [], []
    for entry in filter(None, re.split(r"[\s,]+", value or "")):
        name, _, sha = entry.partition(":")
        if not (TASK_RE.fullmatch(name) and re.fullmatch(r"[0-9a-f]{40}", sha)):
            problems.append(f"KEYTURN_DOCUMENTS: `{entry}` is not `<task>:<full SHA>`")
        elif name == task:
            found.append(sha)
    if len(found) > 1:
        problems.append(f"KEYTURN_DOCUMENTS: {task} has {len(found)} entries; keep only the newest vouched commit")
    if problems:
        raise SetupError(problems)
    return found[0] if found else ""


def task_range(root: Path, task: str, default_rev: str, head_rev: str, vouched: str = "") -> tuple[str, list[str]]:
    """The base and the other roles' commits of a task's range, found as deliver finds them, without its session (ADR 0043).

    The base is where the task branch left the default branch (ADR 0032). The commits of spec, design, and conventions
    are read only from the state file as committed when the conventions step was recorded, never from a later version;
    or, when the maintainer vouched for a version after a redo of the documents before implement (`vouched`, the value of
    KEYTURN_DOCUMENTS, ADR 0057), only from that version. The later roles' commits are read from the state file at the
    head, as after a resume, and each is still checked against what its role may write (ADR 0029).
    """
    if not TASK_RE.fullmatch(task):
        raise SetupError([f"--task {task}: not a task name (lowercase letters and digits with single hyphens)"])
    state = f"{STATE_DIR}/{task}.md"
    head = commit_of(root, head_rev)
    default = commit_of(root, default_rev)
    merge_base = subprocess.run(["git", "-C", str(root), "merge-base", default, head], capture_output=True, text=True, env=ENV)
    if merge_base.returncode != 0:
        raise SetupError([f"{default_rev} and {head_rev} have no commit in common"])
    base = merge_base.stdout.strip()
    added = git(root, "log", "--diff-filter=A", "--reverse", "--format=%H", f"{base}..{head}", "--", state).split()
    if not added:
        raise SetupError([f"{state}: not added on the task branch after it left {default_rev}"])
    first_parent = git(root, "rev-parse", f"{added[0]}^").strip()
    if first_parent != base:
        raise SetupError([f"{state} was added by {added[0][:12]}, whose parent is not where the task branch left "
                          f"{default_rev} ({base[:12]}); a ref was moved"])
    commits = [commit for commit, _ in range_commits(root, base, head)]

    def resolve(short: str, where: str, among: list[str]) -> str:
        """The commit a listed hash names, looked up only among the commits that version could list."""
        found = [commit for commit in among if commit.startswith(short)]
        if len(found) != 1:
            raise SetupError([f"{where}: `{short}` is {'not a' if not found else 'more than one'} commit it could list"])
        return found[0]

    recorded = None
    sha = vouched_documents(vouched, task)
    if sha:
        recorded = vouched_version(root, sha, state, commits, resolve)
    for commit in [] if sha else git(root, "log", "--reverse", "--format=%H", f"{base}..{head}", "--", state).split():
        text = file_at(root, commit, state)
        if text is not None and conventions_recorded(text):
            recorded = (commit, text)
            break
    if recorded is None:
        raise SetupError([f"{state}: the conventions step is not recorded yet, so the developer's work has not started; "
                          "the gate runs once implement has"])
    others: dict[str, str] = {}
    where = f"{state} at {recorded[0][:12]}"
    # The version at the record can list only the commits before it: a commit made later, whose hash a developer chose to
    # start the same way, is never one of them.
    before_record = commits[:commits.index(recorded[0])]
    for short, step in state_commits(recorded[1], where):
        if step in DOCUMENT_ROLES or step == "deliver":
            others[resolve(short, where, before_record)] = step

    text = file_at(root, head, state)
    if text is None:
        raise SetupError([f"{state}: missing at the head"])
    where = f"{state} at the head"
    listed: dict[str, str] = {}  # every listed commit's step, "implement" included
    for short, step in state_commits(text, where):
        commit = resolve(short, where, commits)
        if listed.get(commit, step) != step:
            raise SetupError([f"{where}: `{short}` is named as {step}'s, and as {listed[commit]}'s too"])
        listed[commit] = step
        if step in DOCUMENT_ROLES:
            if others.get(commit) != step:
                raise SetupError([f"{where}: `{short}` is named as {step}'s, which the state file did not say when "
                                  "conventions was recorded (or at the version the maintainer vouched for in "
                                  "KEYTURN_DOCUMENTS); a later line naming a document role is never trusted"])
        elif step in LATER_ROLES or step == "implement":
            role = None if step == "implement" else step
            if others.get(commit, role) != role:
                raise SetupError([f"{where}: `{short}` is named as {step}'s, and as {others[commit]}'s before"])
            if role is not None:
                others[commit] = role
        else:
            raise SetupError([f"{where}: `{short}`: {step} is not a step of the task state file"])
    # The newest state commit cannot list itself: the head, when no line lists it and it changes only the state file.
    if head not in listed and head not in others and name_status(root, f"{head}^", head) == [state]:
        others[head] = "deliver"
    return base, [f"{role}:{commit}" for commit, role in others.items()]


def vouched_version(root: Path, sha: str, state: str, commits: list[str], resolve) -> tuple[str, str]:
    """The version of the state file the maintainer vouched for (ADR 0057), checked to be one that deliver committed
    before implement started: a state-only commit in the range, with conventions done and implement not started, whose
    "Commits" list every commit before it, each as spec's, design's, conventions', or deliver's."""
    where = f"KEYTURN_DOCUMENTS: {sha[:12]}"
    if sha not in commits:
        raise SetupError([f"{where}: not a commit of the task's range"])
    text = file_at(root, sha, state)
    if text is None or name_status(root, f"{sha}^", sha) != [state]:
        raise SetupError([f"{where}: not a commit that changes only {state}"])
    if not conventions_recorded(text) or step_status(text, "implement") != "not started":
        raise SetupError([f"{where}: {state} there does not have conventions done and implement not started"])
    before = commits[:commits.index(sha)]
    listed = {}
    for short, step in state_commits(text, f"{state} at {sha[:12]}"):
        if step not in DOCUMENT_ROLES and step != "deliver":
            raise SetupError([f"{where}: `{short}` is listed there as {step}'s; only the documents come before implement"])
        listed[resolve(short, f"{state} at {sha[:12]}", before)] = step
    missing = [commit[:12] for commit in before if commit not in listed]
    if missing:
        raise SetupError([f"{where}: {state} there does not list {', '.join(missing)}, so it is not the documents' record"])
    return sha, text


def gate(base_rev: str, head_rev: str, profiles_dir: Path, timeout: float,
         others_values: list[str], task: str | None = None) -> tuple[str, str, list[Result], list[dict], list[dict], dict]:
    root = repo_root()
    base, head = commit_of(root, base_rev), commit_of(root, head_rev)
    if subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", base, head], env=ENV).returncode != 0:
        raise SetupError([f"{base_rev} is not an ancestor of {head_rev}: name the commit the change started from"])
    others = parse_others(root, others_values)
    with tempfile.TemporaryDirectory(prefix="keyturn-gate-") as temp:
        trees = Trees(root, base, head, Path(temp), timeout)
        try:
            # The profiles and `parts` are read at the reference commit, never at the head (ADR 0131): the same commit
            # the tools' versions are compared with (ADR 0040).
            reference, where = conventions_commit(root, base, head, others)
            parts = load_parts(root, reference, where, profiles_dir, Path(temp))
            documents = documents_commit(root, base, head, others)
            check_parts_unchanged(root, reference, where, documents,
                                  load_config(root, reference, where, Path(temp) / "parts-check"))
            qa = qa_folders(root, documents)
            configs = [f"**/{pattern}" for part in parts for pattern in part.profile["protected"]]
            configs += [in_part(part, name) for part in parts if part.profile["pinned"] for name in part.profile["pinned"]["files"]]
            evidence = [EVIDENCE.format(task=task)] if task is not None else []
            scan_ignores = [f"**/{pattern}" for part in parts for pattern in part.profile["scan_ignores"]] + [SECRET_IGNORE]
            earlier_ignores = base_scan_ignores(root, base, reference, profiles_dir)
            check_environment_kept(root, base, reference, parts)  # after the scan ignores, which read the same base data
            resolve_environment(parts)
            scan_ignores += earlier_ignores
            check_others(root, base, head, others, qa, configs, evidence, scan_ignores)
            check_tools(parts)
            make_caches(parts)
            check_versions(parts, Path(temp), timeout)
            check_pinned_environment(trees, parts)
            check_locked(root, reference, where, head, parts, timeout)
            pin = load_pin(SECRET_SCANNER)
            scanner = install_scanner(SECRET_SCANNER, pin, cache_folder(), Path(temp))
            skip = set(others)
            protected = protected_patterns(parts, qa) + earlier_ignores
            results = [check_protected(changed_paths(root, base, head, skip), protected)]
            results.append(check_secrets(root, base, head, scanner, pin["version"], Path(temp), timeout))
            files, images = binary_files(root, [f"{base}..{head}"])
            unscanned = {"files": files, "evidence_images": images}
            results += check_suppressions(root, base, head, parts, others, documents, qa)
            results += check_pinned(root, reference, where, head, parts, timeout)
            results += check_sources(root, head, parts, timeout)
            results += check_install_scripts(root, base, head, parts, others, trees)
            results += check_test_count(trees, parts)
            profile_results = check_profile(trees, parts)
            results += profile_results
            for result in profile_results:  # the checks a profile names as its scans (ADR 0104)
                kinds = {name: kind for part in parts if part.path == result.part
                         for kind, name in part.profile["scans"].items() if name is not None}
                result.scan = kinds.get(result.check)
            versions = read_versions(trees, parts) + [{"part": None, "profile": None,
                                                        "versions": [f"{SECRET_SCANNER} {pin['version']}"]}]
            gaps = scan_gaps(parts)
            try:
                stop_kept(trees.kept)  # the rerun starts its own daemons, never with the first run's (ADR 0065, 0126)
                mark_qa_only(root, head, Path(temp), trees, parts, qa, profile_results)
            except Exception:  # any problem here only leaves the lines unmarked
                # The mark only adds to a failure: when it cannot be found, the lines stay unmarked and the exit code
                # stays 1 (ADR 0065).
                for result in profile_results:
                    result.qa_only = False
        finally:
            trees.remove()
    return base, head, results, versions, gaps, unscanned


def secrets_history() -> int:
    """Scan every commit the repository has, with the gate's own scanner, as the gate scans a range: for the history from
    before keyturn, once, when it is set up (ADR 0130). Exit 0 when nothing is found, 1 on a finding, 2 when it cannot
    finish."""
    try:
        root = repo_root()
        with tempfile.TemporaryDirectory(prefix="keyturn-gate-") as temp:
            pin = load_pin(SECRET_SCANNER)
            scanner = install_scanner(SECRET_SCANNER, pin, cache_folder(), Path(temp))
            findings = scan_secrets(root, None, [], scanner, pin["version"], Path(temp), 60 * 60)
        files, images = binary_files(root, ["--all"])
    except SetupError as error:
        for problem in error.problems:
            print(f"setup error: {problem}", file=sys.stderr)
        return EXIT_SETUP
    except Exception as error:  # a clear message, never a traceback
        print(f"setup error: {SECRET_SCANNER} could not scan the history: {error}", file=sys.stderr)
        return EXIT_SETUP
    passed = f"{SECRET_SCANNER} {pin['version']}: no secret found"
    print(f"{'FAIL' if findings else 'PASS'} secrets: {'; '.join(findings) or passed}")
    if (line := unscanned_line({"files": files, "evidence_images": images})) is not None:
        print(line)
    return EXIT_FAIL if findings else EXIT_PASS


def unscanned_line(unscanned: dict) -> str | None:
    """The NOT SCANNED line of the files the secret scan could not read (ADR 0130), or None."""
    parts = []
    if unscanned["files"]:
        parts.append(f"{len(unscanned['files'])} binary files: {', '.join(unscanned['files'])}")
    if unscanned["evidence_images"]:
        parts.append(f"{unscanned['evidence_images']} images in keyturn/client/evidence/")
    return f"NOT SCANNED: secrets in {'; '.join(parts)}: Git gives no patch of a binary file" if parts else None


def main() -> int:
    parser = argparse.ArgumentParser(description="Run keyturn's gate on a Git range (ADR 0028).")
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("--secrets-history", action="store_true",
                       help="scan every commit of the repository for secrets, once, when keyturn is set up (ADR 0130), "
                            "and nothing else")
    where.add_argument("--base", help="the commit the change started from")
    where.add_argument("--task", help="a task run by deliver: find the base and the other roles' commits from the branch and "
                                      "its state file, as in CI (ADR 0043); needs --default-branch")
    parser.add_argument("--default-branch", help="with --task: the default branch the task branch left (for example origin/main)")
    parser.add_argument("--head", default="HEAD", help="the last commit of the change (default: HEAD)")
    parser.add_argument("--log", type=Path, help="also write the result as JSON to this file")
    parser.add_argument("--profiles", type=Path, default=PLUGIN_ROOT / "profiles",
                        help="the folder of keyturn's own stack profiles; it never replaces a project's own (ADR 0131)")
    parser.add_argument("--timeout-minutes", type=float, default=30, help="the limit for each command (default: 30)")
    parser.add_argument("--others", action="append", default=[], metavar="ROLE:COMMIT",
                        help="a commit in the range that is another role's (spec, design, conventions, qa, answer, security-review, review, deliver, merge); "
                             "repeat for each, or give all in one quoted value, separated by spaces (ADR 0029, ADR 0032, ADR 0058)")
    parser.add_argument("--evidence-task", metavar="TASK",
                        help="with --base: the task whose evidence folder (keyturn/client/evidence/TASK/, images only) a qa "
                             "commit may change (ADR 0069); with --task, that task's")
    parser.add_argument("--documents-vouched", default="", metavar="VALUE",
                        help="with --task: the value of the repository variable KEYTURN_DOCUMENTS (\"<task>:<full SHA> ...\"), "
                             "the state file version the maintainer vouched for after a redo of the documents (ADR 0057)")
    args = parser.parse_args()
    if args.task is not None and (args.others or args.default_branch is None):
        parser.error("--task needs --default-branch, and finds the other roles' commits itself (no --others)")
    if args.task is None and (args.default_branch is not None or args.documents_vouched):
        parser.error("--default-branch and --documents-vouched go with --task")
    if args.evidence_task is not None and (args.task is not None or not TASK_RE.fullmatch(args.evidence_task)):
        parser.error("--evidence-task goes with --base, and is a task name (lowercase letters and digits with single hyphens)")

    if args.secrets_history:
        return secrets_history()
    try:
        base_rev, others = args.base, args.others
        if args.task is not None and args.default_branch is not None:  # the parser refuses --task without it
            base_rev, others = task_range(repo_root(), args.task, args.default_branch, args.head, args.documents_vouched)
        task = args.task if args.task is not None else args.evidence_task
        base, head, results, versions, gaps, unscanned = gate(base_rev, args.head, args.profiles, args.timeout_minutes * 60, others, task)
    except SetupError as error:
        for problem in error.problems:
            print(f"setup error: {problem}", file=sys.stderr)
        return EXIT_SETUP
    except Exception as error:  # an unexpected error must never look like a pass
        print(f"setup error: unexpected: {error!r}", file=sys.stderr)
        return EXIT_SETUP
    passed = all(result.passed for result in results)
    for result in results:
        print(result.line())
    for record in versions:
        where = f" [{record['part']}]" if record["part"] is not None else " (the gate's own scanners)"
        print(f"VERSIONS{where}: {'; '.join(record['versions'])}")
    for gap in gaps:
        print(f"NOT SCANNED [{gap['part']}]: {', '.join(gap['kinds'])}: the profile {gap['profile']} has no scan for "
              "these, so they were not checked")
    if (line := unscanned_line(unscanned)) is not None:
        print(line)
    gap = "".join(f", not scanned{gap_where(g)}: {', '.join(g['kinds'])}" for g in gaps)
    if unscanned["files"] or unscanned["evidence_images"]:
        gap += f", not scanned: secrets in {len(unscanned['files']) + unscanned['evidence_images']} binary files"
    print(f"gate: {'passed' if passed else 'failed'}{gap} ({base[:12]}..{head[:12]})")
    if args.log is not None:
        record = {"base": base, "head": head, "passed": passed,
                  "checks": [{"check": r.check, "part": r.part, "passed": r.passed, "qa_only": r.qa_only, "scan": r.scan,
                              "details": r.details} for r in results],
                  "versions": versions, "not_scanned": gaps, "secrets_not_scanned": unscanned}
        try:
            args.log.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        except OSError as error:
            print(f"setup error: cannot write the log {args.log}: {error.strerror or error}", file=sys.stderr)
            return EXIT_SETUP
    return EXIT_PASS if passed else EXIT_FAIL


def stop_on_signal(signum: int, _frame: object) -> None:
    """SIGTERM and SIGHUP end the gate as Ctrl-C does, so that a running command's group is stopped and the checkouts are
    removed: the commands run in sessions of their own, so these signals no longer reach them."""
    raise KeyboardInterrupt(f"signal {signum}")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, stop_on_signal)
    signal.signal(signal.SIGHUP, stop_on_signal)
    sys.exit(main())
