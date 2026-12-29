#!/usr/bin/env python3
"""Check that the credential settings of ADR 0088 are in place for the session that runs keyturn (ADR 0125).

  check_settings.py

Run it as a command of the session, from the root of the project's repository: it reads the environment the session
gives its commands, and the settings files Claude Code reads.

- The environment: every variable that `environment-settings.json` sets has the value it sets, so the session was
  started with `claude --settings <that file>`. Skipped, and said so, when `CLAUDE_CODE_USE_BEDROCK` is set: the file
  is not used then (adapters/claude/README.md, "Credentials").
- The deny rules: every `Read` and `Edit` rule of a location under the home folder in `permission-settings.json` is in
  `permissions.deny` of a settings file Claude Code reads (managed, user, project, or local), or a rule there covers it.

It never opens a credential file, and never asks for one to be read: a missing rule would let the read succeed and
show the value (the maintainer's decision on #258).

Exit codes:
  0  both are in place (or only the environment is skipped, with its reason on stdout)
  1  something is missing: one line on stdout for each, starting with `missing:`
  2  the check could not run: a settings file it cannot read as Claude Code does, keyturn's own files missing, or
     a folder other than the repository's root (or no repository, or no Git)
"""

from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
from pathlib import Path

ADAPTER = Path(__file__).resolve().parent.parent
ENVIRONMENT = ADAPTER / "environment-settings.json"
PERMISSIONS = ADAPTER / "permission-settings.json"
MANAGED = {
    "Darwin": Path("/Library/Application Support/ClaudeCode/managed-settings.json"),
    "Linux": Path("/etc/claude-code/managed-settings.json"),
}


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


def settings_files(root: Path, home: Path) -> list:
    """The settings files Claude Code reads for a session in `root`, as its documentation lists them."""
    config = Path(os.environ["CLAUDE_CONFIG_DIR"]) if os.environ.get("CLAUDE_CONFIG_DIR") else home / ".claude"
    files = [config / "settings.json", root / ".claude" / "settings.json", root / ".claude" / "settings.local.json"]
    managed = MANAGED.get(platform.system())
    return ([managed] if managed else []) + files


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
    deny, managed_only = [], False
    files = settings_files(root, home)
    managed = MANAGED.get(platform.system())
    for path in files:
        data = read_json(path)
        if data is None:
            continue
        if path == managed and data.get("allowManagedPermissionRulesOnly") is True:
            managed_only = True  # Claude Code then ignores every other file's rules
        deny.append((path == managed, deny_rules(path, data)))
    deny = [rule for is_managed, rules in deny if is_managed or not managed_only for rule in rules]
    return [wanted for wanted in required_rules() if not any(covers(rule, wanted, home) for rule in deny)]


def environment() -> tuple[list, str | None]:
    """The variables that do not have the value the file sets, or why the environment is not checked."""
    if os.environ.get("CLAUDE_CODE_USE_BEDROCK", "").strip().lower() in ("1", "true", "yes", "on"):
        return [], "Claude Code runs through Amazon Bedrock, so environment-settings.json is not used (README, Credentials)"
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
        rules = missing_rules(project_root(), Path.home())
    except CannotCheck as error:
        print(f"check_settings: {error}", file=sys.stderr)
        return 2
    for line in wrong:
        print(f"missing: environment: {line}: start the session with --settings {ENVIRONMENT}")
    for rule in rules:
        print(f"missing: deny rule {rule}, in permissions.deny of your user or project settings")
    if skipped:
        print(f"environment not checked: {skipped}")
    if wrong or rules:
        return 1
    print("ok: the credential deny rules are in place" + ("" if skipped else ", and the environment settings too"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
