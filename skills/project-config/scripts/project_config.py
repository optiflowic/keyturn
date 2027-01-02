#!/usr/bin/env python3
"""Create, check, and read keyturn's project configuration (keyturn/config.json). See ADR 0014.

Usage:
  project_config.py check                   Print "ok", or every problem (one per line) and exit 1.
  project_config.py get SETTING             Check the file, then print one setting's value.
  project_config.py init --client-language LANG (--english-only | --no-english-only)
                                            Write a new configuration. Refuses to overwrite one.

Paths are resolved from the root of the Git repository, whatever the current folder.
The result is deterministic: the same file always gives the same output and exit code.
Needs Python 3.9 or later and Git. Uses only the standard library.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

CONFIG_PATH = Path("keyturn") / "config.json"
LANG_RE = re.compile(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*")

# Every setting, in the order problems are reported. Add a setting here, and to the tests, in the pull request that uses it.
SETTINGS = ("client_language", "english_only", "parts", "rework_limit", "environment")
# Settings a configuration may leave out. Only what reads them needs them: the gate stops without "parts" (ADR 0028),
# deliver uses 3 rounds without "rework_limit" (ADR 0030), and stops before conventions without "environment" (ADR 0153).
OPTIONAL = ("parts", "rework_limit", "environment")
MAX_REWORK_LIMIT = 10
PROFILE_RE = re.compile(r"[a-z0-9][a-z0-9-]*")
# How the project's environment is chosen (ADR 0153): left to keyturn, kept as an existing project has it, or what the
# client chose on the card, in their words, for any of these three; what they left blank is keyturn's to choose.
ENVIRONMENT_WORDS = ("keyturn", "project")
ENVIRONMENT_CHOICES = ("runtime", "package_manager", "version_file")
MAX_CHOICE_LENGTH = 200


class ConfigError(Exception):
    """The configuration cannot be used. Holds every problem found."""

    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = problems


def repo_root() -> Path:
    result = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if result.returncode != 0:
        raise ConfigError(["not inside a Git repository"])
    return Path(result.stdout.strip())


def setting_problems(name: str, value: object) -> list[str]:
    """Return the problems with one known setting's value."""
    if name == "client_language":
        if not isinstance(value, str) or not LANG_RE.fullmatch(value):
            return [f"client_language: not a language code: {json.dumps(value)} (use e.g. \"ja\", \"de\", \"pt-BR\")"]
    elif name == "english_only":
        if not isinstance(value, bool):
            return [f"english_only: must be true or false, not {json.dumps(value)}"]
    elif name == "parts":
        return parts_problems(value)
    elif name == "environment":
        return environment_problems(value)
    elif name == "rework_limit":
        # bool is a subclass of int in Python, so true and false are refused explicitly.
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_REWORK_LIMIT:
            return [f"rework_limit: must be a whole number from 0 to {MAX_REWORK_LIMIT}, not {json.dumps(value)}"]
    return []


def environment_problems(value: object) -> list[str]:
    """Problems with "environment": "keyturn", "project", or the client's choices, one to three of runtime,
    package_manager, and version_file, each a line of plain text."""
    if isinstance(value, str) and value in ENVIRONMENT_WORDS:
        return []
    usage = ('environment: must be "keyturn", "project", or an object with one or more of '
             f"{', '.join(ENVIRONMENT_CHOICES)}, not {json.dumps(value, ensure_ascii=False)}")
    if not isinstance(value, dict) or not value or set(value) - set(ENVIRONMENT_CHOICES):
        return [usage]
    pairs = value.pairs if isinstance(value, Pairs) else list(value.items())
    keys = [key for key, _ in pairs]
    problems = [f"environment: {key}: set more than once" for key in ENVIRONMENT_CHOICES if keys.count(key) > 1]
    for key, choice in pairs:  # every occurrence, so an invalid first value is not hidden by a later one
        if not (isinstance(choice, str) and choice.strip() and choice == choice.strip()
                                 and len(choice) <= MAX_CHOICE_LENGTH and choice.isprintable()):
            problems.append(f"environment: {key}: must be one line of text, with no space at either end, at most "
                            f"{MAX_CHOICE_LENGTH} characters, not {json.dumps(choice, ensure_ascii=False)}")
    return problems


def parts_problems(value: object) -> list[str]:
    """Problems with "parts": a non-empty list of {"path", "profile"}, with folders that neither repeat nor nest."""
    shape = 'parts: must be a non-empty list of {"path": "<folder>", "profile": "<stack profile>"}'
    if not isinstance(value, list) or not value:
        return [shape]
    problems = []
    paths = []
    for index, part in enumerate(value, 1):
        if not isinstance(part, dict) or set(part) != {"path", "profile"}:
            problems.append(f"{shape} (part {index})")
            continue
        path, profile = part["path"], part["profile"]
        if not isinstance(path, str) or not path_is_relative(path):
            problems.append(f"parts: part {index}: path: not a folder inside the repository: {json.dumps(path)} (use e.g. \"api\", or \".\" for the whole repository)")
        else:
            paths.append(path)
        if not isinstance(profile, str) or not PROFILE_RE.fullmatch(profile):
            problems.append(f"parts: part {index}: profile: not a profile name: {json.dumps(profile)} (use e.g. \"go\", \"react-spa\")")
    for first in range(len(paths)):
        for second in range(first + 1, len(paths)):
            a, b = paths[first], paths[second]
            if a == b or a == "." or b == "." or a.startswith(b + "/") or b.startswith(a + "/"):
                problems.append(f"parts: {json.dumps(a)} and {json.dumps(b)}: a folder belongs to one part only")
    return problems


def path_is_relative(path: str) -> bool:
    """A POSIX folder path inside the repository, written one way only: no "..", no "./", no trailing or doubled "/"."""
    if path == ".":
        return True
    names = path.split("/")
    return bool(path) and not path.startswith("/") and all(name not in ("", ".", "..") for name in names) and "\\" not in path


class Pairs(dict):
    """A parsed JSON object that also keeps every key-value pair as written, repeated keys included."""

    def __init__(self, pairs: list[tuple[str, object]]):
        super().__init__(pairs)
        self.pairs = pairs


def validate(data: object) -> list[str]:
    """Return every problem with parsed configuration data, in a fixed order.

    Order: settings given more than once, then each known setting (missing, or each invalid value as written), then unknown settings.
    """
    if not isinstance(data, dict):
        return ["the configuration must be a JSON object ({...})"]
    pairs = data.pairs if isinstance(data, Pairs) else list(data.items())
    names = [name for name, _ in pairs]
    problems = [f"{name}: set more than once" for name in sorted({n for n in names if names.count(n) > 1})]
    for name in SETTINGS:
        values = [value for key, value in pairs if key == name]
        if not values and name not in OPTIONAL:
            problems.append(f"{name}: missing")
        for value in values:  # every occurrence, so an invalid first value is not hidden by a valid later one
            for problem in setting_problems(name, value):
                if problem not in problems:
                    problems.append(problem)
    for name in sorted(set(names) - set(SETTINGS)):
        problems.append(f"{name}: unknown setting")
    return problems


def load(root: Path) -> dict:
    """Read and check the configuration. Raise ConfigError with every problem if it cannot be used."""
    path = root / CONFIG_PATH
    if not path.is_file():
        raise ConfigError([f"{CONFIG_PATH}: missing (create it with: project_config.py init)"])
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise ConfigError([f"{CONFIG_PATH}: not UTF-8 text"]) from None
    except OSError as error:
        raise ConfigError([f"{CONFIG_PATH}: cannot read: {error.strerror or error}"]) from None

    try:
        # Keep every pair as written, so repeated settings and each of their values are checked, not only the last one.
        data = json.loads(text, object_pairs_hook=Pairs)
    except json.JSONDecodeError as error:
        raise ConfigError([f"{CONFIG_PATH}: not valid JSON: {error.msg} (line {error.lineno}, column {error.colno})"]) from None
    problems = validate(data)
    if problems:
        raise ConfigError(problems)
    return data


def render(data: dict) -> str:
    """The canonical text of a configuration: settings in order, two-space indent, final newline."""
    return json.dumps({name: data[name] for name in SETTINGS if name in data}, indent=2, ensure_ascii=False) + "\n"


def cmd_check(root: Path) -> None:
    load(root)
    print("ok")


def cmd_get(root: Path, name: str) -> None:
    if name not in SETTINGS:
        raise ConfigError([f"{name}: unknown setting (known: {', '.join(SETTINGS)})"])
    data = load(root)
    if name not in data:
        raise ConfigError([f"{name}: not set"])
    value = data[name]
    print(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))


def cmd_init(root: Path, client_language: str, english_only: bool) -> None:
    path = root / CONFIG_PATH
    exists = ConfigError([f"{CONFIG_PATH}: already exists; edit it, then run check"])
    if os.path.lexists(path):  # also true for a broken symbolic link, which exists() misses
        raise exists
    data = {"client_language": client_language, "english_only": english_only}
    problems = validate(data)
    if problems:
        raise ConfigError(problems)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:  # for example, "keyturn" is a file, or the folder is read-only
        raise ConfigError([f"{CONFIG_PATH}: cannot write: {error.strerror or error}"]) from None
    try:
        # "x" fails if anything appeared at the path since the check above, so nothing is ever overwritten.
        with open(path, "xb") as file:
            file.write(render(data).encode("utf-8"))
    except FileExistsError:
        raise exists from None
    except OSError as error:
        raise ConfigError([f"{CONFIG_PATH}: cannot write: {error.strerror or error}"]) from None
    print(f"wrote {CONFIG_PATH}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Create, check, and read keyturn/config.json.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="check the configuration")
    get = commands.add_parser("get", help="check the configuration, then print one setting")
    get.add_argument("setting")
    init = commands.add_parser("init", help="write a new configuration")
    init.add_argument("--client-language", required=True)
    mode = init.add_mutually_exclusive_group(required=True)
    mode.add_argument("--english-only", dest="english_only", action="store_true")
    mode.add_argument("--no-english-only", dest="english_only", action="store_false")
    args = parser.parse_args()

    try:
        root = repo_root()
        if args.command == "check":
            cmd_check(root)
        elif args.command == "get":
            cmd_get(root, args.setting)
        else:
            cmd_init(root, args.client_language, args.english_only)
    except ConfigError as error:
        for problem in error.problems:
            print(f"error: {problem}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
