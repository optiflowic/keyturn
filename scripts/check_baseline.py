#!/usr/bin/env python3
"""Fail when the type check's baseline holds a finding the base commit's baseline did not (ADR 0110).

  check_baseline.py <the base's baseline.json> <the head's baseline.json>

The baseline (`.basedpyright/baseline.json`) holds the findings that were in the code when the type check came in,
so that only new ones fail. It may shrink, as findings are fixed. It must never grow: a new finding is fixed, not
added to it (`basedpyright --writebaseline` would add it). For each file and rule, the head may hold no more
findings than the base. A base path that does not exist means there was no baseline yet: nothing is compared.

It counts, and does not compare findings one by one, so it misses a finding fixed and another of the same rule
added in the same file, with the baseline rewritten: the count stays the same (ADR 0110).

Prints each file and rule whose count grew, and exits 1 if there is one, 2 if a baseline cannot be read, else 0.
Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path


class Unreadable(Exception):
    pass


def counts(path: Path) -> Counter:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as error:
        raise Unreadable(f"{path}: cannot be read as a baseline ({error})") from None
    files = data.get("files") if isinstance(data, dict) else None
    if not isinstance(files, dict):
        raise Unreadable(f"{path}: has no \"files\" object")
    result = Counter()
    for name, findings in files.items():
        if not isinstance(findings, list):
            raise Unreadable(f"{path}: the findings of {name} are not a list")
        for finding in findings:
            code = finding.get("code") if isinstance(finding, dict) else None
            if not isinstance(code, str):
                raise Unreadable(f"{path}: a finding of {name} has no rule")
            result[(name, code)] += 1
    return result


def main(argv: list | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print("usage: check_baseline.py <the base's baseline.json> <the head's baseline.json>", file=sys.stderr)
        return 2
    base, head = Path(args[0]), Path(args[1])
    try:
        if not base.exists():
            print(f"{base} does not exist: no baseline to compare with")
            return 0
        before, after = counts(base), counts(head)
    except Unreadable as error:
        print(error, file=sys.stderr)
        return 2
    grew = sorted(key for key in after if after[key] > before.get(key, 0))
    for name, code in grew:
        print(f"{name}: {code} grew from {before.get((name, code), 0)} to {after[(name, code)]}")
    if grew:
        print("The baseline holds new findings. Fix them instead of adding them to the baseline (ADR 0110).")
    return 1 if grew else 0


if __name__ == "__main__":
    sys.exit(main())
