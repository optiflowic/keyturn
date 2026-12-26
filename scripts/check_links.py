#!/usr/bin/env python3
"""Check that the relative links in Markdown files point to files that exist (keyturn's own CI, ADR 0109).

  check_links.py <file.md> ...

Prints each broken link as `<file>: <target>`, and each file it cannot read, and exits 1 if there is one, else 0.
A link to a URL (`https:`, `mailto:` and the like) or to an anchor in the same file is not checked, nor the anchor
part of a link. A target
with a placeholder in it (`<...>`, or `NNNN` as in the ADR template) is skipped: it names a file that a reader
fills in. Code spans and fenced code blocks are skipped. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import re
import sys
import urllib.parse
from pathlib import Path

FENCE = re.compile(r"^(```|~~~).*?^\1", re.MULTILINE | re.DOTALL)
CODE_SPAN = re.compile(r"`[^`\n]*`")
# [text](target) and ![alt](target), with an optional "title"; a target may be in angle brackets.
LINK = re.compile(r"!?\[[^\]\n]*\]\(\s*(<[^>\n]*>|[^)\s]+)(?:\s+\"[^\"\n]*\")?\s*\)")
SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
PLACEHOLDER = re.compile(r"<[^>]*>|NNNN")


def targets(text: str) -> list:
    text = FENCE.sub("", text)
    text = CODE_SPAN.sub("", text)
    found = []
    for match in LINK.finditer(text):
        target = match.group(1)
        if target.startswith("<") and target.endswith(">"):
            target = target[1:-1]
        found.append(target)
    return found


def broken(path: Path) -> list:
    result = []
    for target in targets(path.read_text(encoding="utf-8")):
        if SCHEME.match(target) or target.startswith("#"):
            continue
        name = urllib.parse.unquote(target.split("#", 1)[0])
        if not name or PLACEHOLDER.search(name):
            continue
        if not (path.parent / name).exists():
            result.append(target)
    return result


def main(argv: list | None = None) -> int:
    names = sys.argv[1:] if argv is None else argv
    failed = False
    for name in names:
        try:
            found = broken(Path(name))
        except (OSError, UnicodeDecodeError) as error:
            print(f"{name}: cannot be read ({getattr(error, 'strerror', None) or error})")
            failed = True
            continue
        for target in found:
            print(f"{name}: {target}")
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
