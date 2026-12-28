#!/usr/bin/env python3
"""The merge conditions of a task's pull request, checked from committed records only (ADR 0042, ADR 0046, ADR 0070).

Usage (from inside the project's repository):
  conditions.sh --task TASK --default-branch REV [--head REV] [--before-acceptance]
  conditions.sh --task TASK --base REV --others ROLE:COMMIT ... [--head REV] [--before-acceptance]
  conditions.sh --report PATH

With --default-branch, it finds the task's base and the other roles' commits as the gate does in CI (ADR 0043); with
--base, it takes them as given, as deliver runs the gate. It then checks, each reported as one PASS or FAIL line:
  findings [review]           in keyturn/internal/review.md at the head: no high or medium finding is open, a finding
                              marked "accepted: decision card <n>" is a medium one, not a security one, and that card,
                              as it was before the developer's first commit, is answered, and the
                              report's "Reviewed change" is one line of the form <base>..<head>, with nothing after it,
                              that ends at the developer's last commit
  findings [security-review]  the same in keyturn/internal/security-review.md, where no finding may be accepted
  documents                   the documents commit (deliver's newest commit that changed the acceptance guide, the test
                              report, or the delivery report) is deliver's and the one the state file's deliver row
                              records, and every commit after it is merge's or deliver's and changes only the
                              approvals, the state file, or (merge's) a decision card (ADR 0047)
  acceptance                  the newest acceptance row of the task in keyturn/client/approvals.md says accepted, names
                              the documents commit, and has the SHA-256 of the three documents at the head
With --before-acceptance, it leaves out the acceptance, says so, and exits 0 when the others hold: deliver runs it before
it sends the documents for acceptance, so that a condition that would never pass is found before the client reads them
(#229).

--report PATH checks only the form of one report in the working tree (keyturn/internal/review.md or
keyturn/internal/security-review.md, told apart by the file's name), before its role commits it: what the findings
checks read, without the repository. It prints `ok`, or each problem on a line of its own. An open finding is not a
problem of form.

It never runs the project's code, so it needs no stack tools. The translations the client read are local to the PM, so
only the form of their cells is checked here (none or a SHA-256, as approval.py checks it); `approval.py accept-status`
checks their hashes before the PM records the answer.

Exit codes: 0 every condition checked holds (or the report's form is right); 1 at least one does not; 2 the check could
not run (setup error).
Needs Python 3.9 or later and Git. Uses only the standard library.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import importlib.machinery
import importlib.util
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gate  # the gate's helpers, next to this file

SetupError = gate.SetupError


APPROVAL_SCRIPT = gate.PLUGIN_ROOT / "skills" / "spec" / "scripts" / "approval.py"


def load_approval():
    """approval.py of the spec skill, which owns the acceptance row's format (ADR 0046)."""
    try:
        loader = importlib.machinery.SourceFileLoader("keyturn_approval", str(APPROVAL_SCRIPT))
        spec = importlib.util.spec_from_loader("keyturn_approval", loader)
        if spec is None:
            raise ImportError("no module spec for it")
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
    except Exception as error:
        raise SetupError([f"cannot load {APPROVAL_SCRIPT}: {error}"]) from error
    return module


EXIT_PASS, EXIT_FAIL, EXIT_SETUP = 0, 1, 2
REPORTS = {"review": "keyturn/internal/review.md", "security-review": "keyturn/internal/security-review.md"}
APPROVALS = "keyturn/client/approvals.md"
DOCUMENTS = ("keyturn/client/acceptance-guide.md", "keyturn/client/test-report.md", "keyturn/client/delivery-report.md")
STATE_DIR = gate.STATE_DIR
CARD = "keyturn/client/decision-card-{}.md"

FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
FINDING_RE = re.compile(r"^### (F-\d+)\b")
FIELD_RE = re.compile(r"^- ([A-Za-z ]+): *(.*?)\s*$")
# Any list item that reads as a "Reviewed change" line, whatever its marker, emphasis, spacing, or case (#118).
LOOSE_RANGE_RE = re.compile(r"^[-*+]\s+\**\s*reviewed change\s*\**\s*:", re.MULTILINE | re.IGNORECASE)
RANGE_RE = re.compile(r"^- Reviewed change: *`?([0-9a-f]{7,40})`?\.\.`?([0-9a-f]{7,40})`?[ \t]*$", re.MULTILINE)
ACCEPTED_RE = re.compile(r"accepted: decision card ([1-9][0-9]*)")
SEVERITIES = ("high", "medium", "low")
DATE_RE = re.compile(r"\b[0-9]{4}-[0-9]{2}-[0-9]{2}\b")
PLACEHOLDER_RE = re.compile(r"<[^<>\n]+>")


class Result:
    def __init__(self, check: str, problems: list[str]):
        self.check, self.problems = check, problems

    @property
    def passed(self) -> bool:
        return not self.problems

    def lines(self) -> list[str]:
        if self.passed:
            return [f"PASS {self.check}"]
        return [f"FAIL {self.check}: {problem}" for problem in self.problems]


def without_fences_and_comments(text: str) -> list[str]:
    """The report's lines outside code fences, with HTML comments removed, so a template example never counts.

    The same rule as approval.py's shown_lines (a test compares them): a fence closes only with as many of its marks
    or more and nothing after them, `<!--` inside a fence is text, and a comment never closed hides nothing."""
    lines = text.splitlines()
    shown, fence, in_comment = [], None, False
    for index, line in enumerate(lines):
        if fence is not None:
            closing = re.match(r"^ {0,3}(`{3,}|~{3,})[ \t]*$", line)
            if closing and closing.group(1)[0] == fence[0] and len(closing.group(1)) >= len(fence):
                fence = None
            continue
        if in_comment:
            if "-->" not in line:
                continue
            line, in_comment = line.split("-->", 1)[1], False
        elif fence_match := FENCE_RE.match(line):
            fence = fence_match.group(1)
            continue
        line = re.sub(r"<!--.*?-->", "", line)
        if "<!--" in line and any("-->" in later for later in lines[index + 1:]):
            line, in_comment = line.split("<!--", 1)[0], True
        if line.strip() or not in_comment:
            shown.append(line)
    return shown


def findings(text: str) -> list[tuple[str, dict[str, str]]] | None:
    """The findings of the "Findings" section, as (number, {field: value}) with the fields before the text.

    None when the section cannot be read: no "## Findings" heading, or text in it that is neither "None." nor
    findings under "### F-<n>" headings. A report that cannot be read never counts as one without findings.
    """
    lines = without_fences_and_comments(text)
    start = next((i + 1 for i, line in enumerate(lines) if re.fullmatch(r"## Findings[ \t]*", line)), None)
    if start is None:
        return None
    end = next((i for i in range(start, len(lines)) if lines[i].startswith("## ")), len(lines))
    body = [line.strip() for line in lines[start:end] if line.strip()]
    if body == ["None."]:
        return []
    if not body or not FINDING_RE.match(body[0]) or any(line.startswith("#") and not FINDING_RE.match(line) for line in body):
        return None
    found: list[tuple[str, dict[str, str]]] = []
    for line in body:  # stripped, as checked above: an indented heading or field still counts
        head = FINDING_RE.match(line)
        if head:
            found.append((head.group(1), {}))
            continue
        field = FIELD_RE.match(line)
        if found and field and field.group(1).strip() not in found[-1][1]:
            found[-1][1][field.group(1).strip()] = field.group(2)
    return found


def card_answered(text: str) -> bool:
    """Whether a decision card's last section ("Your answer") is filled in: a date, and no template placeholder.

    The card is in the client's language, so its headings and its "Status" word are not read; the date is ISO in every
    language, and an unanswered card still has the template's text in angle brackets.
    """
    lines = without_fences_and_comments(text)
    starts = [i for i, line in enumerate(lines) if line.startswith("## ")]
    if not starts:
        return False
    last = "\n".join(lines[starts[-1] + 1:])
    return any(is_date(found) for found in DATE_RE.findall(last)) and not PLACEHOLDER_RE.search(last)


def is_date(text: str) -> bool:
    """Whether a YYYY-MM-DD is a day of the calendar: 2026-02-30 is not (#118)."""
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        return False
    return True


def reviewed_ranges(text: str) -> list[tuple[str, str]]:
    """Every "Reviewed change" line of the form <base>..<head>, with nothing after it, as (base, head).

    Read from what the report shows, never from a comment or a code block. The one reader of the line: the conditions,
    the report check, and post_findings.py all use it, so that none accepts what another refuses (#229).
    """
    joined = "\n".join(line.strip() for line in without_fences_and_comments(text))
    return [(match.group(1), match.group(2)) for match in RANGE_RE.finditer(joined)]


def range_lines(text: str) -> int:
    """How many "Reviewed change" lines the report shows, of any form: a second line that is malformed still counts,
    so that a report never has two ranges of which one is read (#118)."""
    joined = "\n".join(line.strip() for line in without_fences_and_comments(text))
    return len(LOOSE_RANGE_RE.findall(joined))


def reviewed_range(text: str) -> tuple[str, str] | None:
    """The report's reviewed range, only when it says it exactly once, on its only "Reviewed change" line."""
    ranges = reviewed_ranges(text)
    return ranges[0] if len(ranges) == 1 and range_lines(text) == 1 else None


def read_report(text: str, role: str, path: str) -> tuple[list[str], tuple[str, str] | None, list[tuple[str, str, str]]]:
    """What the conditions read from a report, without the repository: the problems of its form, its reviewed range,
    and each finding that reads well as (number, severity, status).

    A problem of form is one the role can fix in the report itself: a range that is not one line of the form
    <base>..<head>, a "Findings" section that cannot be read, a severity or a status that is not one of the fixed words,
    or an acceptance the report may never make. An open high or medium finding is not one: it is a condition.
    """
    problems = []
    ranges, lines = reviewed_ranges(text), range_lines(text)
    if len(ranges) != 1 or lines != 1:
        problems.append(f"{path}: not exactly one \"Reviewed change\" line of the form <base>..<head>, with nothing "
                        f"after the range on that line ({lines} found, {len(ranges)} of that form)")
    found = findings(text)
    if found is None:
        problems.append(f"{path}: its \"Findings\" section cannot be read: it must be \"None.\" or findings under "
                        "\"### F-<n>: <title>\" headings, as the template has them")
        found = []
    read = []
    for number, fields in found:
        severity, status = fields.get("Severity", ""), fields.get("Status", "")
        if severity not in SEVERITIES:
            problems.append(f"{path}: {number}: the severity is {severity or '(missing)'!r}; use high, medium, or low")
            continue
        if status in ("open", "fixed"):
            read.append((number, severity, status))
            continue
        if ACCEPTED_RE.fullmatch(status) is None:
            problems.append(f"{path}: {number}: the status is {status or '(missing)'!r}; use open, fixed, "
                            "or accepted: decision card <n>")
        elif role != "review":
            problems.append(f"{path}: {number}: a security finding is never accepted; it stays open until it is fixed (ADR 0042)")
        elif severity != "medium":
            problems.append(f"{path}: {number}: only a medium finding may be accepted on a decision card, "
                            f"not a {severity} one; it stays open until it is fixed (ADR 0042)")
        elif fields.get("Category", "").strip().lower() == "security":
            problems.append(f"{path}: {number}: a security finding is never accepted; it stays open until it is fixed (ADR 0042)")
        else:
            read.append((number, severity, status))
    return problems, (ranges[0] if len(ranges) == 1 and lines == 1 else None), read


def check_report(root: Path, head: str, role: str, developer_last: str, cards_at: str) -> Result:
    path = REPORTS[role]
    text = gate.file_at(root, head, path)
    if text is None:
        return Result(f"findings [{role}]", [f"{path}: missing at the head; the {role} step writes it"])
    problems, reviewed, read = read_report(text, role, path)
    if reviewed is not None and not developer_last.startswith(reviewed[1]):
        problems.append(f"{path}: reviews up to {reviewed[1]}, not the developer's last commit "
                        f"{developer_last[:12]}; the {role} step runs again on it")
    for number, severity, status in read:
        if status == "fixed" or (status == "open" and severity == "low"):
            continue
        if status == "open":
            problems.append(f"{path}: {number}: a {severity} finding is open")
            continue
        # Only a card the design step asked, before the developer's work: a card made later (for example in the
        # merge step, ADR 0047) never accepts a finding.
        accepted = ACCEPTED_RE.fullmatch(status)
        if accepted is None:  # the read above reports any other status as a problem
            problems.append(f"{path}: {number}: the status {status!r} is not one the report may have")
            continue
        card = CARD.format(accepted.group(1))
        card_text = gate.file_at(root, cards_at, card)
        if card_text is None:
            problems.append(f"{path}: {number}: accepted on {card}, which did not exist before the developer's work")
        elif not card_answered(card_text):
            problems.append(f"{path}: {number}: accepted on {card}, which is not answered; an unanswered card "
                            "accepts nothing (ADR 0009)")
    return Result(f"findings [{role}]", problems)


def check_report_file(path: Path) -> int:
    """`--report`: the form of one report in the working tree, before its role commits it (#229)."""
    roles = {Path(report).name: role for role, report in REPORTS.items()}
    role = roles.get(path.name)
    if role is None:
        raise SetupError([f"{path}: not a review report; its name is one of {', '.join(sorted(roles))}"])
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise SetupError([f"{path}: cannot be read: {error}"]) from error
    problems = read_report(text, role, str(path))[0]
    for problem in problems:
        print(problem)
    if not problems:
        print("ok")
    return EXIT_FAIL if problems else EXIT_PASS


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def blob(root: Path, commit: str, path: str) -> bytes | None:
    result = gate.subprocess.run(["git", "-C", str(root), "show", f"{commit}:{path}"], capture_output=True, env=gate.ENV)
    return result.stdout if result.returncode == 0 else None


def deliver_row_commit(state_text: str) -> str | None:
    """The "Commit" of the deliver row of the state file's steps table, without its backticks."""
    for line in gate.state_section(state_text, "Steps"):
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) >= 4 and cells[0] == "deliver":
            match = re.fullmatch(r"`([0-9a-f]{7,40})`", cells[3])
            return match.group(1) if match else None
    return None


def delivery_documents(root: Path, commits: list[str]) -> tuple[str | None, dict[str, list[str]]]:
    """deliver's newest commit that changed a delivery document (None when no commit did), and each commit's paths."""
    changed = {commit: gate.name_status(root, f"{commit}^", commit) for commit in commits}
    touching = [commit for commit in commits if any(path in DOCUMENTS for path in changed[commit])]
    return (touching[-1] if touching else None), changed


def check_documents(root: Path, head: str, task: str, commits: list[str], others: dict[str, str]) -> Result:
    """The documents commit is deliver's and the one the deliver step recorded, and every commit after it is merge's or
    deliver's and changes only the approvals, the state file, or (merge's) a decision card (ADR 0046, ADR 0047)."""
    state = f"{STATE_DIR}/{task}.md"
    documents, changed = delivery_documents(root, commits)
    if documents is None:
        return Result("documents", [f"no commit on the task branch adds any of {', '.join(DOCUMENTS)}; "
                                    "deliver's last step commits them"])
    problems: list[str] = [f"{path}: missing at the head; deliver's last step writes it"
                           for path in DOCUMENTS if blob(root, head, path) is None]
    recorded = deliver_row_commit(gate.file_at(root, head, state) or "")
    if recorded is None or not documents.startswith(recorded):
        problems.append(f"{state}: the deliver step's \"Commit\" is {recorded or '(none)'}, not the newest commit that "
                        f"changed a delivery document, {documents[:12]}; the documents the client "
                        "read are the ones the deliver step recorded")
    if others.get(documents) != "deliver":
        problems.append(f"{documents[:12]}: changes a delivery document, but is not deliver's")
    for commit in commits[commits.index(documents) + 1:]:
        role = others.get(commit)
        allowed = [APPROVALS, state] + ([CARD.format("*")] if role == "merge" else [])
        outside = [path for path in changed[commit] if not any(gate.matches(path, pattern) for pattern in allowed)]
        if role not in ("merge", "deliver") or outside:
            problems.append(f"{commit[:12]} ({role or 'not named'}): comes after the documents commit {documents[:12]}; "
                            f"only merge's and deliver's commits of {APPROVALS}, {state}, or (merge's) a decision card may"
                            + (f" (it changes {', '.join(outside)})" if outside else ""))
    return Result("documents", problems)


def check_acceptance(root: Path, head: str, task: str, commits: list[str]) -> Result:
    """The newest acceptance row of the task says accepted, with the client's words, for the documents commit and the
    documents at the head."""
    approval = load_approval()
    if (approval.APPROVALS, approval.DELIVERY_DOCUMENTS) != (APPROVALS, DOCUMENTS):
        raise SetupError([f"{APPROVAL_SCRIPT} names other files than this check; keyturn's copy is inconsistent"])
    documents, _ = delivery_documents(root, commits)
    problems: list[str] = []
    text = gate.file_at(root, head, APPROVALS)
    rows = approval.acceptance_rows(text or "", task)
    if not rows:
        problems.append(f"{APPROVALS}: no acceptance row for {task} at the head; the merge step records it")
        return Result("acceptance", problems)
    row = rows[-1]
    if len(row) != approval.ACCEPTANCE_CELLS:
        problems.append(f"{APPROVALS}: the newest acceptance row of {task} has {len(row)} cells, not "
                        f"{approval.ACCEPTANCE_CELLS}; a row that cannot be read is never an acceptance")
        return Result("acceptance", problems)
    answer, words = row[approval.ANSWER], row[approval.CLIENT_WORDS]
    if answer != "accepted":
        problems.append(f"{APPROVALS}: the newest acceptance row of {task} says {answer or '(empty)'!r}, not accepted; "
                        "no answer is not acceptance (ADR 0009)")
    elif words in ("", "none"):
        problems.append(f"{APPROVALS}: the newest acceptance row of {task} says accepted without the client's words")
    if documents is None or row[2] != documents:
        problems.append(f"{APPROVALS}: the newest acceptance row of {task} names {row[2][:12] or '(nothing)'}, not the "
                        f"documents commit {(documents or '(none)')[:12]}; the documents changed after they were sent")
    for path, cell in zip(DOCUMENTS, row[approval.SHAS]):
        data = blob(root, head, path)
        if data is None:
            problems.append(f"{path}: missing at the head")
        elif sha256(data) != cell:
            problems.append(f"{APPROVALS}: the SHA-256 of {Path(path).name} in the newest acceptance row of {task} "
                            "is not the one at the head; the client accepted another text")
    for path, cell in zip(DOCUMENTS, row[approval.TRANSLATION_SHAS]):
        cell_problem = approval.acceptance_translation_problem(task, path, cell)
        if cell_problem:
            problems.append(cell_problem)
    return Result("acceptance", problems)


def conditions(task: str, default_rev: str, head_rev: str, vouched: str = "", base_rev: str = "",
               others_values: list[str] | None = None, acceptance: bool = True) -> tuple[str, str, list[Result]]:
    """The conditions on a task's head. With `base_rev`, the base and the other roles' commits are the ones given, as
    deliver gives them to the gate; otherwise they are found as in CI (ADR 0043). Without `acceptance`, every condition
    but the client's acceptance (#229)."""
    root = gate.repo_root()
    head = gate.commit_of(root, head_rev)  # resolved once, so that every check reads the same head (#118)
    if base_rev:
        base = gate.commit_of(root, base_rev)
        values = others_values or []
    else:
        if others_values:
            raise SetupError(["--others needs --base: in CI the other roles' commits are found from the state file"])
        base, values = gate.task_range(root, task, default_rev, head, vouched)
    others = gate.parse_others(root, values)
    commits = [commit for commit, _ in gate.range_commits(root, base, head)]
    developer = [commit for commit in commits if commit not in others]
    if not developer:
        raise SetupError(["the task branch has no developer commit; there is nothing to merge"])
    cards_at = gate.git(root, "rev-parse", f"{developer[0]}^").strip()
    results = [check_report(root, head, role, developer[-1], cards_at) for role in REPORTS]
    results.append(check_documents(root, head, task, commits, others))
    if acceptance:
        results.append(check_acceptance(root, head, task, commits))
    return base, head, results


def main() -> int:
    parser = argparse.ArgumentParser(description="Check a task's merge conditions from committed records (ADR 0046).")
    parser.add_argument("--report", type=Path, metavar="PATH",
                        help="check only the form of one review report in the working tree, before it is committed, "
                             "and print ok or each problem (#229); every other option is then left out")
    parser.add_argument("--task", help="the task, whose branch is task/<task>")
    parser.add_argument("--default-branch", help="the default branch the task branch left (for example origin/main)")
    parser.add_argument("--head", help="the head to check (default: HEAD)")
    parser.add_argument("--documents-vouched", default="", metavar="VALUE",
                        help="the value of the repository variable KEYTURN_DOCUMENTS, as for gate.sh --task (ADR 0057)")
    parser.add_argument("--base", default="", metavar="REV",
                        help="the task's base, given with --others instead of --default-branch, as deliver runs the gate")
    parser.add_argument("--others", action="append", default=[], metavar="ROLE:COMMIT",
                        help="another role's commit in the range, as for gate.sh (with --base; repeat for each, or give all in one quoted value, separated by spaces)")
    parser.add_argument("--before-acceptance", action="store_true",
                        help="check every condition but the client's acceptance, before the documents are sent (#229)")
    args = parser.parse_args()
    try:
        if args.report is not None:
            if (args.task or args.default_branch or args.base or args.others or args.before_acceptance
                    or args.head is not None or args.documents_vouched):
                raise SetupError(["--report checks one file and takes no other option"])
            return check_report_file(args.report)
        if not args.task:
            raise SetupError(["--task is required"])
        if bool(args.base) == bool(args.default_branch):
            raise SetupError(["give either --default-branch (as in CI) or --base with --others (as deliver runs it)"])
        head_rev = "HEAD" if args.head is None else args.head
        base, head, results = conditions(args.task, args.default_branch or "", head_rev, args.documents_vouched,
                                         args.base, args.others, not args.before_acceptance)
    except SetupError as error:
        for problem in error.problems:
            print(f"setup error: {problem}", file=sys.stderr)
        return EXIT_SETUP
    except Exception as error:  # an unexpected error must never look like a pass
        print(f"setup error: unexpected: {error!r}", file=sys.stderr)
        return EXIT_SETUP
    for result in results:
        for line in result.lines():
            print(line)
    passed = all(result.passed for result in results)
    if args.before_acceptance:
        print("NOT CHECKED acceptance: the client's acceptance is checked only without --before-acceptance")
        print(f"conditions before the acceptance: {'hold' if passed else 'do not hold'} ({base[:12]}..{head[:12]})")
    else:
        print(f"conditions: {'hold' if passed else 'do not hold'} ({base[:12]}..{head[:12]})")
    return EXIT_PASS if passed else EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main())
