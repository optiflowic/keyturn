#!/usr/bin/env python3
"""Check that the relative links in Markdown files point to files that exist (keyturn's own CI, ADR 0109).

  check_links.py <file.md> ...

Run it from the repository's root. Prints each broken link as `<file>: <target>`, each link that leads out of
the repository as `<file>: <target> (outside the repository)`, each file it cannot read, and each file that is, or
links to, a file outside the repository (which it does not read), and exits 1 if there is one, else 0.

What it reads:

- inline links and images (`[text](target)`, `![alt](target)`, a target in angle brackets, a title after it,
  one level of brackets in the text, such as a badge `[![alt](image)](target)`, whose links are both read, and one
  level of parentheses in a target), and reference definitions (`[name]: target`);
- a target that starts with `/` from the repository's root, any other from the file's folder, with its
  `?query` and `#anchor` left out, and symbolic links followed.

What it does not check:

- a link to a URL (`https:`, `mailto:`, and the like) or to an anchor in the same file;
- whether an anchor exists;
- a target with a placeholder in it (`<...>`, or `NNNN` as in the ADR template), which names a file a reader fills
  in;
- links inside code spans, fenced code blocks, and HTML comments (a fence is read at any indentation, so an
  indented code block that starts like one hides what follows it; an unclosed fence runs to the end of the file;
  a code span is read within one line);
- footnotes (`[^1]: ...`), and HTML links (`<a href>`).

Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import re
import sys
import urllib.parse
from pathlib import Path

# A backtick fence has no backtick after it on its line; otherwise the line starts with a code span.
OPENING_FENCE = re.compile(r"^\s*(`{3,}(?=[^`]*$)|~{3,})")
CODE_SPAN = re.compile(r"(`+)(?:(?!\1).)+?\1")
TITLE = r"(?:\s+(?:\"[^\"\n]*\"|'[^'\n]*'|\([^)\n]*\)))?"
# The text may hold one level of brackets, and with them an image, such as a badge.
TEXT = r"((?:[^\[\]\n]|\[[^\[\]\n]*\](?:\([^()\n]*\))?)*)"
INLINE = re.compile(r"!?\[" + TEXT + r"\]\(\s*(<[^>\n]*>|(?:[^()\s]|\([^()\s]*\))+)" + TITLE + r"\s*\)")
DEFINITION = re.compile(r"^ {0,3}\[(?!\^)[^\]\n]+\]:\s*(<[^>\n]*>|\S+)")
SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
PLACEHOLDER = re.compile(r"<[^>]*>|NNNN")


def without_code(text: str) -> list:
    """The file's lines, with fenced code blocks left out, and code spans and HTML comments blanked.

    A comment opens only outside code, so `<!--` in a fenced example or a code span hides nothing.
    """
    lines, fence, comment = [], None, False
    for line in text.splitlines():
        if fence:
            if line.strip().startswith(fence) and set(line.strip()) == {fence[0]}:
                fence = None
            continue
        if not comment:
            opening = OPENING_FENCE.match(line)
            if opening:
                fence = opening.group(1)
                continue
        kept, rest = [], CODE_SPAN.sub(" ", line)
        while rest:
            if comment:
                end = rest.find("-->")
                if end < 0:
                    break
                comment, rest = False, rest[end + 3:]
                continue
            start = rest.find("<!--")
            if start < 0:
                kept.append(rest)
                break
            kept.append(rest[:start])
            comment, rest = True, rest[start + 4:]
        lines.append(" ".join(kept))
    return lines


def inline(text: str) -> list:
    """The targets of the inline links in a line, and of those in their text."""
    found = []
    for match in INLINE.finditer(text):
        found.extend(inline(match.group(1)))
        found.append(match.group(2))
    return found


def targets(text: str) -> list:
    found = []
    for line in without_code(text):
        definition = DEFINITION.match(line)
        if definition:
            found.append(definition.group(1))
            continue
        found.extend(inline(line))
    return [target[1:-1] if target.startswith("<") and target.endswith(">") else target for target in found]


def inside(resolved: Path, root: Path) -> bool:
    return resolved == root or root in resolved.parents


def problems(path: Path, root: Path) -> list:
    if not inside(path.resolve(), root):
        return ["(the file is outside the repository: not read)"]
    result = []
    for target in targets(path.read_text(encoding="utf-8")):
        if SCHEME.match(target) or target.startswith("#"):
            continue
        name = urllib.parse.unquote(re.split(r"[?#]", target, maxsplit=1)[0])
        if not name or PLACEHOLDER.search(name):
            continue
        place = (root / name.lstrip("/")) if name.startswith("/") else (path.parent / name)
        resolved = place.resolve()
        if not inside(resolved, root):
            result.append(f"{target} (outside the repository)")
        elif not resolved.exists():
            result.append(target)
    return result


def main(argv: list | None = None, root: Path | None = None) -> int:
    names = sys.argv[1:] if argv is None else argv
    base = (root or Path.cwd()).resolve()
    failed = False
    for name in names:
        try:
            found = problems(Path(name), base)
        except (OSError, UnicodeDecodeError, RuntimeError) as error:  # RuntimeError: a loop of links, before 3.13
            print(f"{name}: cannot be read ({getattr(error, 'strerror', None) or error})")
            failed = True
            continue
        for problem in found:
            print(f"{name}: {problem}")
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
