#!/usr/bin/env python3
"""Bookkeeping for local translations: hashes, sections, and the cache.

The AI tool does the translating. This script only decides what needs
translating and assembles the result, so it works with any tool.

Commands (run from anywhere inside the repository; PATH is relative to the
repository root):

  status  LANG PATH...  Print fresh, stale, or missing for each translation.
  prepare LANG PATH     Write a work file with the sections to translate.
  apply   LANG PATH     Merge the translated work file into the translation.
  fetch   NUMBER        Save a GitHub issue or pull request as a local source file.
  ignore                Make sure .keyturn/ is git-ignored, without committing.

Layout, relative to the repository root:

  .keyturn/i18n/<lang>/<path>        translation of <path>
  .keyturn/i18n/.work/<lang>/<path>  work file for the AI to translate
  .keyturn/i18n/.work/<lang>/<path>.localize.json  hashes for the work file (not for the AI)
  .keyturn/github/<owner>/<repo>/issues/<n>.md     fetched issue, translated like any file
  .keyturn/github/<owner>/<repo>/pulls/<n>.md      fetched pull request

The work file marks sections with short numbers instead of hashes, because
models copying long hashes by hand sometimes get a character wrong.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import posixpath
import re
import subprocess
import unicodedata
import sys
from dataclasses import dataclass
from pathlib import Path

KEYTURN_DIR = ".keyturn"
I18N_DIR = Path(KEYTURN_DIR) / "i18n"
WORK_DIR = I18N_DIR / ".work"
GITHUB_DIR = Path(KEYTURN_DIR) / "github"

SOURCE_MARKER = '<!-- localize source="{path}" lang="{lang}" sha256="{sha}" sections="{count}" -->'
SECTION_MARKER = '<!-- localize-section sha256="{sha}" -->'
SOURCE_MARKER_RE = re.compile(
    r'^<!-- localize source="(.*)" lang="(.*)" sha256="([0-9a-f]{64})" sections="(\d+)" -->$'
)
SECTION_MARKER_RE = re.compile(r'^<!-- localize-section sha256="([0-9a-f]{64})" -->$')
WORK_HEADER = "<!-- localize: translate the text between markers; keep every marker line as it is -->"
WORK_MARKER = "<!-- localize-section {number} -->"
WORK_MARKER_RE = re.compile(r"^<!-- localize-section (\d+) -->$")

HEADING_RE = re.compile(r"^ {0,3}#{1,6}(\s|$)")
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
MARKDOWN_SUFFIXES = {".md", ".markdown", ".mdx"}
# A Markdown image: ![alt](target) or ![alt](<target> "title"). Its target is pointed at the repository's file.
IMAGE_RE = re.compile(r'(!\[[^\]]*\]\(\s*)(<[^>\n]+>|[^\s)]+)((?:\s+"[^"\n]*")?\s*\))')

REPO_RE = re.compile(r"[A-Za-z0-9-]+/(?![.]{1,2}$)[A-Za-z0-9._-]+")
BODY_HEADING_RE = re.compile(r"^ {0,3}(#{1,6})(?=\s|$)", re.MULTILINE)
BODY_TOP_LEVEL = 3  # comment bodies start at ###, below the ## heading of each comment
# Inline code is matched first so that a comment written inside it is kept.
INLINE_CODE_OR_HTML_COMMENT_RE = re.compile(r"(`+)[\s\S]*?\1|<!--[\s\S]*?-->")


class LocalizeError(Exception):
    """A problem the user can fix; printed without a traceback."""


@dataclass
class Section:
    """A piece of a file and the hash of its source text."""

    sha: str
    text: str


@dataclass
class Source:
    """A source file: its path from the repository root, hash, and sections."""

    rel_path: str
    sha: str
    sections: list[Section]


def sha256(text: str) -> str:
    """Hash text exactly as stored, line endings included."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_text(path: Path) -> str:
    """Read UTF-8 text without translating line endings, so CRLF changes are seen."""
    try:
        with open(path, encoding="utf-8", newline="") as file:
            return file.read()
    except UnicodeDecodeError:
        raise LocalizeError(f"{path} is not UTF-8 text") from None


def write_text(path: Path, text: str) -> None:
    """Write UTF-8 text without translating line endings."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as file:
        file.write(text)


def next_fence(line: str, open_fence: str | None) -> str | None:
    """Return the open code fence after this line, following CommonMark.

    A fence closes only with the same character, at least as many of them as
    the opener, and nothing but spaces after it.
    """
    match = FENCE_RE.match(line.rstrip("\r\n"))
    if not match:
        return open_fence
    marker, rest = match.groups()
    if open_fence is None:
        if marker[0] == "`" and "`" in rest:
            return None  # not a fence: backtick fences cannot have backticks in the info string
        return marker
    closes = marker[0] == open_fence[0] and len(marker) >= len(open_fence) and rest.strip() == ""
    return None if closes else open_fence


def split_sections(text: str, is_markdown: bool) -> list[Section]:
    """Split Markdown at headings outside code fences. Other files are one section."""
    if not is_markdown:
        return [Section(sha256(text), text)] if text else []

    chunks: list[list[str]] = [[]]
    open_fence = None
    for line in text.splitlines(keepends=True):
        starts_section = open_fence is None and HEADING_RE.match(line)
        if starts_section and chunks[-1]:
            chunks.append([])
        chunks[-1].append(line)
        open_fence = next_fence(line, open_fence)

    joined = ["".join(chunk) for chunk in chunks if chunk]
    return [Section(sha256(chunk), chunk) for chunk in joined]


def parse_translation(text: str) -> tuple[str | None, list[Section]]:
    """Read a translation file: the recorded source hash and its sections in order.

    A translation whose section count does not match its header has lost a
    marker, so its text can no longer be matched to sections. It is treated
    as empty, and everything is translated again.
    """
    source_sha = None
    expected_count = None
    sections: list[Section] = []
    for line in text.splitlines(keepends=True):
        bare = line.rstrip("\r\n")
        source_match = SOURCE_MARKER_RE.match(bare)
        section_match = SECTION_MARKER_RE.match(bare)
        if source_match and source_sha is None and not sections:
            source_sha = source_match.group(3)
            expected_count = int(source_match.group(4))
        elif section_match:
            sections.append(Section(section_match.group(1), ""))
        elif sections:
            sections[-1].text += line
    if source_sha is None or len(sections) != expected_count:
        return None, []
    return source_sha, sections


def render_translation(source: Source, lang: str, sections: list[Section]) -> str:
    """Write the source marker, then each section after its hash marker."""
    header = SOURCE_MARKER.format(path=source.rel_path, lang=lang, sha=source.sha, count=len(sections))
    parts = [header + "\n"]
    for section in sections:
        parts.append(SECTION_MARKER.format(sha=section.sha) + "\n")
        parts.append(section.text)
        if not section.text.endswith("\n"):
            parts.append("\n")
    return "".join(parts)


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    """Run a Git command in the repository and capture its output."""
    return subprocess.run(["git", *args], cwd=root, capture_output=True, encoding="utf-8")


def repo_root() -> Path:
    """Return the root of the repository that contains the current folder."""
    result = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, encoding="utf-8")
    if result.returncode != 0:
        raise LocalizeError("not inside a Git repository")
    return Path(result.stdout.strip())


def refuse_tracked_keyturn_files(root: Path) -> None:
    """Stop if Git tracks anything under .keyturn/, because ignore rules do not protect it."""
    tracked = git(root, "ls-files", "--", KEYTURN_DIR).stdout.split()
    if tracked:
        listed = ", ".join(tracked[:5]) + (" ..." if len(tracked) > 5 else "")
        raise LocalizeError(
            f"Git tracks files under {KEYTURN_DIR}/ ({listed}); localize writes nothing "
            "there until they are untracked"
        )


def check_lang(lang: str) -> str:
    """Accept only language codes, so the code is safe to use as a folder name."""
    if not re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*", lang):
        raise argparse.ArgumentTypeError(f"not a language code: {lang!r} (use e.g. ja, de, pt-BR)")
    return lang


def load_source(root: Path, path: str) -> Source:
    """Read a source file given relative to the root, refusing paths outside it."""
    source_file = (root / path).resolve()
    try:
        rel_path = source_file.relative_to(root.resolve()).as_posix()
    except ValueError:
        raise LocalizeError(f"{path} is outside the repository") from None
    is_fetched = rel_path.startswith(GITHUB_DIR.as_posix() + "/")
    if (rel_path == KEYTURN_DIR or rel_path.startswith(KEYTURN_DIR + "/")) and not is_fetched:
        raise LocalizeError(f"{path} is inside {KEYTURN_DIR}/ and is not translated")
    if not source_file.is_file():
        raise LocalizeError(f"{path} is not a file in the repository")

    text = read_text(source_file)
    is_markdown = source_file.suffix.lower() in MARKDOWN_SUFFIXES
    return Source(rel_path, sha256(text), split_sections(text, is_markdown))


def target_path(root: Path, lang: str, source: Source) -> Path:
    """Return where the translation of the source lives."""
    return root / I18N_DIR / lang / source.rel_path


def work_paths(root: Path, lang: str, source: Source) -> tuple[Path, Path]:
    """Return the work file for the AI and the hashes file that only this script reads."""
    work_file = root / WORK_DIR / lang / source.rel_path
    return work_file, work_file.with_name(work_file.name + ".localize.json")


def existing_sections(target: Path) -> tuple[str | None, list[Section]]:
    """Read a translation if there is one."""
    return parse_translation(read_text(target)) if target.is_file() else (None, [])


def translation_status(root: Path, lang: str, source: Source) -> str:
    """fresh only if the recorded hash matches and every section marker is intact."""
    target = target_path(root, lang, source)
    if not target.is_file():
        return "missing"
    recorded_sha, sections = existing_sections(target)
    intact = [s.sha for s in sections] == [s.sha for s in source.sections]
    return "fresh" if recorded_sha == source.sha and intact else "stale"


def write_work_file(work_file: Path, sections: list[Section]) -> None:
    """Write the sections to translate, each after a short numbered marker."""
    parts = [WORK_HEADER + "\n"]
    for number, section in enumerate(sections, start=1):
        parts.append(WORK_MARKER.format(number=number) + "\n")
        parts.append(section.text)
    write_text(work_file, "".join(parts))


def read_work_file(work_file: Path, expected_count: int) -> list[str]:
    """Return the translated text of each numbered section, in order."""
    texts: dict[int, list[str]] = {}
    current = None
    for line in read_text(work_file).splitlines(keepends=True):
        marker = WORK_MARKER_RE.match(line.rstrip("\r\n"))
        if marker:
            current = int(marker.group(1))
            if current in texts:
                raise LocalizeError(f"section marker {current} appears twice in {work_file.name}")
            texts[current] = []
        elif current is not None:
            texts[current].append(line)

    expected = set(range(1, expected_count + 1))
    if set(texts) != expected:
        missing = sorted(expected - set(texts))
        raise LocalizeError(
            f"the work file is missing section markers {missing}; keep every "
            "localize-section marker and run apply again"
        )
    return ["".join(texts[number]) for number in sorted(texts)]


def cmd_status(lang: str, paths: list[str]) -> None:
    """Print fresh, stale, or missing for each path."""
    root = repo_root()
    for path in paths:
        source = load_source(root, path)
        print(f"{translation_status(root, lang, source)} {source.rel_path}")


def cmd_prepare(lang: str, path: str) -> None:
    """Write the sections that have no translation yet, numbered, plus their hashes."""
    root = repo_root()
    refuse_tracked_keyturn_files(root)
    source = load_source(root, path)
    if translation_status(root, lang, source) == "fresh":
        print(f"fresh {source.rel_path}: nothing to translate")
        return

    _, old_sections = existing_sections(target_path(root, lang, source))
    translated = {s.sha for s in old_sections}
    to_translate: list[Section] = []
    for section in source.sections:
        if section.sha not in translated:
            to_translate.append(section)
            translated.add(section.sha)  # a repeated section is translated once

    work_file, hashes_file = work_paths(root, lang, source)
    write_work_file(work_file, to_translate)
    hashes = {"source_sha256": source.sha, "sections": [s.sha for s in to_translate]}
    write_text(hashes_file, json.dumps(hashes, indent=2) + "\n")

    reused = len(source.sections) - len(to_translate)
    print(f"work file: {work_file.relative_to(root).as_posix()}")
    print(f"sections to translate: {len(to_translate)} (reused: {reused})")


def point_images_at_repository(text: str, rel_path: str, lang: str) -> str:
    """Rewrite each relative image target of a source section so that it opens the image in the repository.

    Images are not translated, so a relative link copied into the translation, which lives under
    .keyturn/i18n/<lang>/, would point at a file that is not there (ADR 0069). Links outside images, links in
    code, absolute paths, and URLs are left as they are, and so is a target that would leave the repository.
    """
    folder = posixpath.dirname(rel_path)
    translation_folder = posixpath.join(I18N_DIR.as_posix(), lang, folder)

    def rewrite(match: re.Match) -> str:
        target = match.group(2)
        bracketed = target.startswith("<")
        bare = target[1:-1] if bracketed else target
        if not bare or re.match(r"[A-Za-z][A-Za-z0-9+.-]*:|[/#]", bare):
            return match.group(0)
        in_repository = posixpath.normpath(posixpath.join(folder, bare))
        if in_repository == ".." or in_repository.startswith("../"):
            return match.group(0)
        new = posixpath.relpath(in_repository, translation_folder)
        return match.group(1) + (f"<{new}>" if bracketed else new) + match.group(3)

    out: list[str] = []
    open_fence = None
    for line in text.splitlines(keepends=True):
        if open_fence is None and not FENCE_RE.match(line.rstrip("\r\n")):
            pieces = re.split(r"(`+[^`]*`+)", line)
            line = "".join(piece if piece.startswith("`") else IMAGE_RE.sub(rewrite, piece) for piece in pieces)
        out.append(line)
        open_fence = next_fence(line, open_fence)
    return "".join(out)


ANCHOR_RE = re.compile(r'^<a id="([^"]+)"></a>$')
LINK_TO_SECTION_RE = re.compile(r"\]\(\s*<?#([^)\s>]+)>?(?:\s+\"[^\"\n]*\")?\s*\)")


def heading_lines(text: str) -> list[tuple[int, str]]:
    """The index and the text of each ATX heading line outside code fences."""
    found, open_fence = [], None
    lines = text.splitlines(keepends=True)
    for index, line in enumerate(lines):
        if open_fence is None and HEADING_RE.match(line):
            text = re.sub(r"^ {0,3}#{1,6}", "", line.rstrip("\r\n"))
            found.append((index, re.sub(r"(^|\s)#+\s*$", "", text).strip()))  # a closing sequence needs a space before it
        open_fence = next_fence(line, open_fence)
    return found


def slug(heading: str) -> str:
    """The anchor GitHub gives a heading: its visible text, lowercased, with punctuation dropped and spaces as hyphens.

    An approximation: emphasis, inline code, links, and HTML tags are reduced to their text, and character
    references outside inline code to the characters they stand for.
    """
    heading = "".join(piece if piece.startswith("`") else html.unescape(piece)
                      for piece in re.split(r"(`+[^`]*`+)", heading))
    text = re.sub(r"!?\[([^\]]*)\](\([^)]*\)|\[[^\]]*\])", r"\1", heading)  # links and images: their text
    text = re.sub(r"(?<!\w)_+|_+(?!\w)", "", text)  # emphasis with underscores, not snake_case
    text = re.sub(r"<[^>]+>", "", text).replace("`", "")
    kept = (c for c in text.lower() if c in "-_ " or unicodedata.category(c)[0] in "LNM")  # marks too, as GitHub keeps them
    return "".join(kept).replace(" ", "-")


def numbered_slugs(headings: list[str]) -> list[str]:
    """Slugs in document order, a repeated one numbered -1, -2, ... as GitHub does: a number is never one that an
    earlier heading already has (Notes, Notes, Notes-1 give notes, notes-1, notes-1-1)."""
    count: dict[str, int] = {}
    taken: set[str] = set()
    out = []
    for heading in headings:
        base = candidate = slug(heading)
        while candidate in taken:
            count[base] = count.get(base, 0) + 1
            candidate = f"{base}-{count[base]}"
        taken.add(candidate)
        out.append(candidate)
    return out


def keep_source_anchors(source_texts: list[str], translated_texts: list[str]) -> list[str]:
    """Put the source heading's anchor before each translated heading whose own anchor differs (#254).

    Links to a section (`#slug`) are kept as they are in the translation, so the source's slugs must still lead
    somewhere. An anchor this function put there earlier, with another id (the source's numbering changed), is
    replaced. A section whose headings do not line up one to one with the source's is left as it is: `apply` refuses
    a newly translated one (headings_that_differ).
    """
    source_slugs = iter(numbered_slugs([h for text in source_texts for _, h in heading_lines(text)]))
    all_own = numbered_slugs([h for text in translated_texts for _, h in heading_lines(text)])
    translated_slugs = iter(all_own)
    out = []
    for source_text, text in zip(source_texts, translated_texts):
        source_count, headings = len(heading_lines(source_text)), heading_lines(text)
        wanted = [next(source_slugs) for _ in range(source_count)]
        own = [next(translated_slugs, "") for _ in headings]
        if len(headings) != source_count:
            out.append(text)
            continue
        lines = text.splitlines(keepends=True)
        for (index, _), want, have in reversed(list(zip(headings, wanted, own))):
            before = ANCHOR_RE.match(lines[index - 1].rstrip("\r\n")) if index else None
            ending = lines[index][len(lines[index].rstrip("\r\n")):] or "\n"
            if before and (before.group(1) != want or want == have):
                del lines[index - 1]  # an earlier anchor that no longer fits
                index -= 1
            # Never an id another translated heading already has: the link would lead to that one.
            if want and want != have and want not in all_own and not (before and before.group(1) == want):
                lines.insert(index, f'<a id="{want}"></a>{ending}')
        out.append("".join(lines))
    return out


def anchor_collisions(source_texts: list[str], translated_texts: list[str], new: set[int]) -> list[str]:
    """Each source slug that, in the translation, is another heading's own anchor, so that a link to it would lead
    to the wrong section, where either heading is in a section whose index is in new (just translated)."""
    source = list(zip([i for i, text in enumerate(source_texts) for _ in heading_lines(text)],
                      numbered_slugs([h for text in source_texts for _, h in heading_lines(text)])))
    own = list(zip([i for i, text in enumerate(translated_texts) for _ in heading_lines(text)],
                   numbered_slugs([h for text in translated_texts for _, h in heading_lines(text)])))
    if len(source) != len(own):
        return []
    holder = {name: i for i, name in own}
    return [f"#{want} (section {i + 1})" for (i, want), (_, have) in zip(source, own)
            if want != have and want in holder and (i in new or holder[want] in new)]


def prose(text: str) -> str:
    """The text without fenced code, HTML comments, and inline code, each code span found within its paragraph."""
    lines, open_fence = [], None
    for line in text.splitlines(keepends=True):
        fence = next_fence(line, open_fence)
        if open_fence is None and fence is None:
            lines.append(line)
        else:
            lines.append("\n")
        open_fence = fence
    text = re.sub(r"<!--[\s\S]*?-->", "", "".join(lines))
    return "".join(re.sub(r"(`+)[\s\S]*?\1", "", block) for block in re.split(r"(\r?\n[ \t]*\r?\n|\r[ \t]*\r)", text))


def headings_that_differ(source_texts: list[str], translated_texts: list[str]) -> list[str]:
    """Each work-file section, by its marker number and its source's first heading, whose translation has another
    number of headings than its source."""
    return [f"section {number} ({(heading_lines(source)[:1] or [(0, 'the text before the first heading')])[0][1]})"
            for number, (source, text) in enumerate(zip(source_texts, translated_texts), start=1)
            if len(heading_lines(source)) != len(heading_lines(text))]


def broken_section_links(text: str, links_in: str | None = None) -> list[str]:
    """The `#slug` links of a Markdown text (or only those in links_in, a part of it) that lead to no heading or
    anchor in it."""
    targets = set(numbered_slugs([h for _, h in heading_lines(text)]))
    rendered = prose(text)
    targets |= {m.group(1) for line in rendered.splitlines() if (m := ANCHOR_RE.match(line.strip()))}
    targets |= set(re.findall(r'<a (?:id|name)="([^"]+)"', rendered))
    plain = prose(text if links_in is None else links_in)
    return sorted({m.group(1) for m in LINK_TO_SECTION_RE.finditer(plain) if m.group(1) not in targets})


def cmd_apply(lang: str, path: str) -> None:
    """Merge the translated work file with the reused sections, in source order."""
    root = repo_root()
    refuse_tracked_keyturn_files(root)
    source = load_source(root, path)

    work_file, hashes_file = work_paths(root, lang, source)
    if not (work_file.is_file() and hashes_file.is_file()):
        raise LocalizeError(f"no work file for {source.rel_path}; run prepare first")
    hashes = json.loads(read_text(hashes_file))
    if hashes["source_sha256"] != source.sha:
        raise LocalizeError(f"{source.rel_path} changed after prepare; run prepare again")
    new_texts = read_work_file(work_file, len(hashes["sections"]))
    if posixpath.splitext(source.rel_path)[1].lower() in MARKDOWN_SUFFIXES:
        new_texts = [point_images_at_repository(text, source.rel_path, lang) for text in new_texts]

    target = target_path(root, lang, source)
    _, old_sections = existing_sections(target)
    available = {s.sha: s.text for s in old_sections}
    available.update(zip(hashes["sections"], new_texts))
    if posixpath.splitext(source.rel_path)[1].lower() in MARKDOWN_SUFFIXES:
        by_sha = {s.sha: s.text for s in source.sections}
        differ = headings_that_differ([by_sha[sha] for sha in hashes["sections"]], new_texts)
        if differ:
            raise LocalizeError(
                f"the translation of {source.rel_path} has another number of headings than the source in: "
                + "; ".join(differ) + "; keep every heading, one for one, in the work file, and run apply again"
            )

    merged: list[Section] = []
    for section in source.sections:
        if section.sha not in available:
            raise LocalizeError(f"no translation for a section of {source.rel_path}; run prepare again")
        merged.append(Section(section.sha, available[section.sha]))

    if posixpath.splitext(source.rel_path)[1].lower() in MARKDOWN_SUFFIXES:
        texts = keep_source_anchors([s.text for s in source.sections], [s.text for s in merged])
        merged = [Section(s.sha, text) for s, text in zip(merged, texts)]
        new_shas = set(hashes["sections"])
        collisions = anchor_collisions([s.text for s in source.sections], texts,
                                       {i for i, s in enumerate(merged) if s.sha in new_shas})
        if collisions:
            raise LocalizeError(
                f"the translation of {source.rel_path} gives a heading the anchor of another section of the source: "
                + ", ".join(collisions)
                + "; translate the headings so that no two sections share a heading, and run apply again"
            )
        source_broken = set(broken_section_links("".join(s.text for s in source.sections)))
        # Only the links of the sections just translated: a reused one cannot be fixed in the work file.
        new_part = "".join(text for s, text in zip(merged, texts) if s.sha in new_shas)
        broken = [name for name in broken_section_links("".join(texts), new_part) if name not in source_broken]
        if broken:
            raise LocalizeError(
                f"the translation of {source.rel_path} links to sections it does not have: "
                + ", ".join(f"#{name}" for name in broken)
                + "; keep each link's target as in the source, in the work file, and run apply again"
            )

    write_text(target, render_translation(source, lang, merged))
    work_file.unlink()
    hashes_file.unlink()
    print(f"fresh {source.rel_path}: {target.relative_to(root).as_posix()}")


def gh(*args: str) -> str:
    """Run a read-only GitHub CLI command and return its output."""
    try:
        result = subprocess.run(["gh", *args], capture_output=True, encoding="utf-8")
    except FileNotFoundError:
        raise LocalizeError("the GitHub CLI (gh) is not installed") from None
    if result.returncode != 0:
        raise LocalizeError(f"gh {args[0]} failed: {result.stderr.strip()}")
    return result.stdout


def gh_list(endpoint: str) -> list[dict]:
    """Fetch every page of a GitHub API list, one JSON object per line."""
    output = gh("api", "--paginate", "--jq", ".[]", f"{endpoint}?per_page=100")
    return [json.loads(line) for line in output.splitlines() if line.strip()]


def check_repo(repo: str) -> str:
    """Accept only OWNER/REPO, so it is safe to use as a folder name."""
    if not REPO_RE.fullmatch(repo):
        raise argparse.ArgumentTypeError(f"not a repository: {repo!r} (use OWNER/REPO)")
    return repo


def check_number(number: str) -> int:
    """Accept only a positive issue or pull request number."""
    if not number.isdigit() or int(number) == 0:
        raise argparse.ArgumentTypeError(f"not an issue or pull request number: {number!r}")
    return int(number)


def fenced_blocks(lines: list[str]) -> tuple[list[tuple[bool, str]], str | None]:
    """Group lines into (inside a code fence, text) blocks; also return a fence left open."""
    blocks: list[tuple[bool, str]] = []
    open_fence = None
    for line in lines:
        inside = open_fence is not None
        if blocks and blocks[-1][0] == inside:
            blocks[-1] = (inside, blocks[-1][1] + line)
        else:
            blocks.append((inside, line))
        open_fence = next_fence(line, open_fence)
    return blocks, open_fence


def drop_html_comments(text: str) -> str:
    """Remove hidden HTML comments, keeping any written inside inline code."""
    text = INLINE_CODE_OR_HTML_COMMENT_RE.sub(lambda m: m.group(0) if m.group(1) else "", text)
    return re.sub(r"\n{3,}", "\n\n", text)


def move_headings_down(text: str, shift: int) -> str:
    """Add `shift` levels to every heading, up to the Markdown limit of six."""
    def deeper(match: re.Match) -> str:
        level = min(6, len(match.group(1)) + shift)
        return match.group(0).replace(match.group(1), "#" * level, 1)
    return BODY_HEADING_RE.sub(deeper, text) if shift else text


def clean_body(body: str | None) -> str:
    """Make a GitHub body predictable to translate and safe to put in one file.

    - Hidden HTML comments are dropped: readers do not see them on GitHub,
      and bots keep long hidden data there.
    - Line endings become LF.
    - Headings move down so the body's top heading is ###, below the ##
      heading that starts each comment.
    - A code fence left open is closed, so it cannot swallow the next comment.
    - A line that looks like a localize marker is indented by one space, so
      the script never mistakes it for one.
    """
    text = (body or "").replace("\r\n", "\n").replace("\r", "\n")
    blocks, open_fence = fenced_blocks(text.splitlines(keepends=True))
    blocks = [(inside, block if inside else drop_html_comments(block)) for inside, block in blocks]

    outside = "".join(block for inside, block in blocks if not inside)
    levels = [len(m.group(1)) for m in BODY_HEADING_RE.finditer(outside)]
    shift = max(0, BODY_TOP_LEVEL - min(levels)) if levels else 0
    text = "".join(block if inside else move_headings_down(block, shift) for inside, block in blocks)

    text = text.strip("\n")
    if text and open_fence is not None:
        text += "\n" + open_fence
    text = re.sub(r"^(?=<!-- localize)", " ", text, flags=re.MULTILINE)
    return text + "\n" if text else ""


def when(timestamp: str) -> str:
    """Turn 2026-11-07T12:58:36Z into 2026-11-07 12:58 UTC."""
    return timestamp[:10] + " " + timestamp[11:16] + " UTC"


def login(item: dict) -> str:
    """Return the author's login; GitHub shows a deleted account as "ghost"."""
    return (item.get("user") or {}).get("login") or "ghost"


def comment_items(repo: str, number: int, is_pull: bool) -> list[tuple[str, int, str, str]]:
    """Return every comment as (time, id, heading, body), oldest first."""
    items = []
    for comment in gh_list(f"repos/{repo}/issues/{number}/comments"):
        heading = f"Comment by {login(comment)} on {when(comment['created_at'])}"
        items.append((comment["created_at"], comment["id"], heading, comment["body"]))
    if is_pull:
        for review in gh_list(f"repos/{repo}/pulls/{number}/reviews"):
            if not review.get("submitted_at"):
                continue  # a pending review is visible only to its author
            state = review["state"].lower().replace("_", " ")
            if state == "commented" and not clean_body(review["body"]):
                continue  # only a container for the inline comments listed below
            heading = f"Review by {login(review)} on {when(review['submitted_at'])}: {state}"
            items.append((review["submitted_at"], review["id"], heading, review["body"]))
        for comment in gh_list(f"repos/{repo}/pulls/{number}/comments"):
            # The original line does not move when later commits shift the diff,
            # so the heading (and the section hash) stays the same.
            line = comment.get("original_line") or comment.get("line")
            place = f"`{comment['path']}`" + (f" line {line}" if line else "")
            kind = "Reply" if comment.get("in_reply_to_id") else "Review comment"
            heading = f"{kind} by {login(comment)} on {when(comment['created_at'])} ({place})"
            items.append((comment["created_at"], comment["id"], heading, comment["body"]))
    return sorted(items)


def render_github_source(issue: dict, items: list[tuple[str, int, str, str]]) -> str:
    """Write the issue or pull request as Markdown, one section per comment."""
    kind = "Pull request" if "pull_request" in issue else "Issue"
    parts = [
        f"# {issue['title']} (#{issue['number']})\n\n",
        f"- {kind}: {issue['html_url']}\n",
        f"- Opened by {login(issue)} on {when(issue['created_at'])}\n",
        f"- State: {issue['state']}\n\n",
        "## Description\n\n",
        (clean_body(issue["body"]) or "_No description provided._\n") + "\n",
    ]
    for _, _, heading, body in items:
        text = clean_body(body)
        if text:  # a comment with only hidden content shows nothing on GitHub either
            parts.append(f"## {heading}\n\n{text}\n")
    # Every section ends with a blank line, even the last one, so that a new
    # comment does not change the section before it.
    return "".join(parts)


def cmd_fetch(number: int, repo: str | None) -> None:
    """Save an issue or pull request, with its comments, as a local source file."""
    root = repo_root()
    refuse_tracked_keyturn_files(root)
    repo = repo or gh("repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner").strip()
    if not REPO_RE.fullmatch(repo):
        raise LocalizeError(f"gh returned an unexpected repository name: {repo!r}")
    issue = json.loads(gh("api", f"repos/{repo}/issues/{number}"))
    is_pull = "pull_request" in issue

    text = render_github_source(issue, comment_items(repo, number, is_pull))
    rel_path = (GITHUB_DIR / repo / ("pulls" if is_pull else "issues") / f"{number}.md").as_posix()
    write_text(root / rel_path, text)
    print(f"source: {rel_path}")


def cmd_ignore() -> None:
    """Add .keyturn/ to the local exclude file unless Git already ignores it."""
    root = repo_root()
    refuse_tracked_keyturn_files(root)
    probe = (I18N_DIR / "probe").as_posix()
    if git(root, "check-ignore", "-q", probe).returncode == 0:
        print(f"{KEYTURN_DIR}/ is already git-ignored")
        return

    exclude_path = git(root, "rev-parse", "--git-path", "info/exclude").stdout.strip()
    exclude_file = root / exclude_path
    existing = read_text(exclude_file) if exclude_file.is_file() else ""
    separator = "" if existing == "" or existing.endswith("\n") else "\n"
    write_text(exclude_file, existing + separator + KEYTURN_DIR + "/\n")
    print(f"added {KEYTURN_DIR}/ to {exclude_path}")


def main() -> int:
    """Parse the command line and run one command."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)

    status = commands.add_parser("status", help="show whether translations are up to date")
    status.add_argument("lang", type=check_lang)
    status.add_argument("paths", nargs="+")

    for name, help_text in [("prepare", "write the sections to translate"), ("apply", "merge the translated sections")]:
        command = commands.add_parser(name, help=help_text)
        command.add_argument("lang", type=check_lang)
        command.add_argument("path")

    fetch = commands.add_parser("fetch", help="save a GitHub issue or pull request as a local source file")
    fetch.add_argument("number", type=check_number)
    fetch.add_argument("--repo", type=check_repo, help="OWNER/REPO (default: the current repository)")

    commands.add_parser("ignore", help="git-ignore .keyturn/ without committing")

    args = parser.parse_args()
    try:
        if args.command == "status":
            cmd_status(args.lang, args.paths)
        elif args.command == "prepare":
            cmd_prepare(args.lang, args.path)
        elif args.command == "apply":
            cmd_apply(args.lang, args.path)
        elif args.command == "fetch":
            cmd_fetch(args.number, args.repo)
        else:
            cmd_ignore()
    except LocalizeError as error:
        print(f"localize: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
