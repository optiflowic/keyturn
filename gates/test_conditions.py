"""Tests for conditions.py. Run from the repository root: python3 -m unittest discover -s gates"""

from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import cast

import test_gate

CONDITIONS = Path(__file__).with_name("conditions.py")
GUIDE = "# Acceptance guide\n\n## Checks we ask of you\n"
TESTS = "# Test report\n\n## Results\n"
REPORT = "# Delivery report\n\n## Summary\n"
APPROVALS = "keyturn/client/approvals.md"


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def report(title: str, base: str, head: str, *findings: tuple[str, str]) -> str:
    """A review report whose findings are (severity, status) pairs."""
    body = "".join(f"### F-{n}: finding {n}\n\n- Location: `app/src/main.py:1`\n- Severity: {severity}\n"
                   f"- Category: design fit\n- Based on: R-1\n- Status: {status}\n\nWhat is wrong.\n\n"
                   for n, (severity, status) in enumerate(findings, 1))
    return (f"# {title}: t1\n\n- Reviewed by: reviewer\n- Reviewed change: `{base[:7]}`..`{head[:7]}`\n\n"
            f"## Summary\n\nSome findings.\n\n## Findings\n\n<!--\n### F-9: example\n- Severity: high\n- Status: open\n-->\n\n"
            f"{body or 'None.'}\n")


CARD_ANSWERED = "# 判断: 数を表示するか\n\n- 状態: 回答済み\n\n## あなたの回答\n\n- 回答: B のままでよい\n- 日付: 2026-11-21\n"
CARD_WAITING = ("# 判断: 数を表示するか\n\n- 状態: 回答待ち\n\n## あなたの回答\n\n<!-- 2026-11-21 -->\n\n"
                "- 回答: <option, and any comment>\n- 日付: <YYYY-MM-DD>\n")


class ShownLinesTest(unittest.TestCase):
    def test_the_gate_and_approval_py_hide_the_same_lines(self):
        import conditions
        approval = conditions.load_approval()
        for text in ("a\n<!--\nb\n-->\nc\n", "a\n```\nb\n```\nc\n", "a\n~~~~\nb\n~~~~\nc\n", "a\n<!-- b\nc\n",
                     "a\n```\nb\n", "a <!-- b --> c\n    ```\nd\n", "```\n<!--\n```\nb\n-->\nc\n",
                     "````\nb\n```\nc\n````\nd\n", "```\nb\n``` x\nc\n```\nd\n", "a <!-- b\nc --> d\n"):
            self.assertEqual(conditions.without_fences_and_comments(text), approval.shown_lines(text), text)
        self.assertEqual(approval.shown_lines("a\n<!-- b\nc\n"), ["a", "<!-- b", "c"])
        self.assertEqual(approval.shown_lines("```\n<!--\n```\nb\n-->\nc\n"), ["b", "-->", "c"])
        self.assertEqual(approval.shown_lines("````\nb\n```\nc\n````\nd\n"), ["d"])
        self.assertEqual(approval.shown_lines("```\nb\n``` x\nc\n```\nd\n"), ["d"])
        self.assertEqual(approval.shown_lines("a <!-- b\nc --> d\n"), ["a ", " d"])


class ConditionsTest(unittest.TestCase):
    """A task run to its end: the reports, the documents, and the client's acceptance (ADR 0046)."""

    # The attributes GateTest's setUp sets, which the borrowed helpers use.
    tmp: tempfile.TemporaryDirectory
    root: Path
    profiles: Path
    env: dict[str, str]
    base: str

    tearDown, write_profile, git, put, commit, assert_fails = (
        test_gate.GateTest.tearDown, test_gate.GateTest.write_profile, test_gate.GateTest.git, test_gate.GateTest.put,
        test_gate.GateTest.commit, test_gate.GateTest.assert_fails)
    record, roles, step = (test_gate.TaskRangeTest.record, test_gate.TaskRangeTest.roles, test_gate.TaskRangeTest.step)

    def state_text(self) -> str:
        """The gate test's state file, with the deliver row's "Commit" filled in, as deliver records it."""
        text = test_gate.TaskRangeTest.state_text(cast(test_gate.TaskRangeTest, self))  # borrowed, as above
        commit = getattr(self, "deliver_commit", None)
        return text.replace("| deliver | done | | | |", f"| deliver | done | | `{commit}` | |") if commit else text
    STEPS = test_gate.TaskRangeTest.STEPS + ("merge",)

    def setUp(self):
        test_gate.GateTest.setUp(cast(test_gate.GateTest, self))  # GateTest's setup, without inheriting its tests
        self.git("switch", "-q", "-c", "task/t1")
        self.lines: list[str] = []
        self.done: set[str] = set()
        self.record()  # started
        self.put("keyturn/client/requirements.md", "# Requirements\n")
        self.step("spec")
        self.put("keyturn/client/decision-card-1.md", CARD_ANSWERED)
        self.put("keyturn/client/decision-card-2.md", CARD_WAITING)
        self.step("design")
        self.put("keyturn/internal/conventions.md", "# Conventions\n")
        self.step("conventions")
        self.put("app/src/main.py", "print('task')\n")
        self.developer = self.step("implement")
        self.put("app/qa/test_more.txt", "")
        self.step("qa")

    def reports(self, review: tuple = (), security: tuple = (), head: str | None = None) -> None:
        head = head or self.developer
        self.put("keyturn/internal/security-review.md", report("Security review", self.base, head, *security))
        self.step("security-review")
        self.put("keyturn/internal/review.md", report("Review", self.base, head, *review))
        self.step("review")

    def documents(self) -> str:
        self.put("keyturn/client/acceptance-guide.md", GUIDE)
        self.put("keyturn/client/test-report.md", TESTS)
        self.put("keyturn/client/delivery-report.md", REPORT)
        self.put("keyturn/internal/gate/t1.json", "{}\n")
        commit = self.commit("deliver")
        self.roles[commit] = "deliver"
        self.done.add("deliver")
        self.deliver_commit = commit
        self.record()
        return commit

    def acceptance(self, documents: str, answer: str = "accepted", words: str = "受け入れます。",
                   guide: str = GUIDE, tests: str = TESTS, translations: str = "none | none | none") -> None:
        waiting = (f"| acceptance-guide.md, test-report.md, delivery-report.md | t1 | {documents} | Japanese (original) | "
                   f"{sha(guide)} | {sha(tests)} | {sha(REPORT)} | {translations} | 2026-11-22 | waiting | none | |\n")
        header = ("# 承認\n\n## 受け入れ\n\n| 文書 | タスク | 文書のコミット | 言語 | a | b | c | d | e | f | 送った日 | 回答 | "
                  "あなたの言葉 | 回答日 |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|---|\n")
        self.put(APPROVALS, header + waiting)
        self.step("merge")
        self.put(APPROVALS, header + waiting.replace("| waiting | none | |", f"| {answer} | {words} | 2026-11-23 |"))
        self.step("merge")

    def conditions(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(CONDITIONS), "--task", "t1", "--default-branch", "main", *args],
                              cwd=self.root, env=self.env, capture_output=True, text=True)

    def before_acceptance(self, *args: str) -> subprocess.CompletedProcess:
        """The check deliver runs after the documents commit, before it sends the documents (#229)."""
        return self.conditions("--before-acceptance", *args)

    def given(self, *args: str) -> subprocess.CompletedProcess:
        """The same, with the base and the other roles' commits given, as deliver gives them to the gate."""
        # Every commit but the developer's, the state commits as deliver's (as the state file lists them).
        commits = self.git("rev-list", "--reverse", f"{self.base}..HEAD").split()
        roles = [f"--others={self.roles.get(commit, 'deliver')}:{commit}" for commit in commits
                 if self.roles.get(commit) != "implement"]
        return subprocess.run([sys.executable, str(CONDITIONS), "--task", "t1", "--base", self.base, *roles,
                               "--before-acceptance", *args], cwd=self.root, env=self.env, capture_output=True, text=True)

    def finished(self, review: tuple = (), security: tuple = ()) -> subprocess.CompletedProcess:
        self.reports(review, security)
        self.acceptance(self.documents())
        return self.conditions()

    # Passing

    def test_a_task_with_its_findings_fixed_and_the_acceptance_recorded_passes(self):
        result = self.finished((("medium", "fixed"), ("low", "open")), (("high", "fixed"),))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines()[:4], ["PASS findings [review]", "PASS findings [security-review]",
                                                          "PASS documents", "PASS acceptance"])

    def test_a_medium_review_finding_accepted_on_an_answered_card_passes(self):
        result = self.finished((("medium", "accepted: decision card 1"),))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    # Findings

    def test_an_open_high_or_medium_finding_fails(self):
        self.assert_fails(self.finished((("medium", "open"),)), "FAIL findings [review]: keyturn/internal/review.md: F-1: a medium finding is open")

    def test_an_open_security_finding_fails(self):
        self.assert_fails(self.finished((), (("high", "open"),)), "FAIL findings [security-review]")

    def test_a_finding_accepted_on_an_unanswered_card_fails(self):
        self.assert_fails(self.finished((("medium", "accepted: decision card 2"),)), "FAIL findings [review]: keyturn/internal/review.md: F-1: accepted on keyturn/client/decision-card-2.md, which is not answered")

    def test_a_card_made_after_the_developer_s_work_accepts_nothing(self):
        self.reports((("medium", "accepted: decision card 3"),))
        documents = self.documents()
        self.put("keyturn/client/decision-card-3.md", CARD_ANSWERED)
        self.step("merge")
        self.acceptance(documents)
        self.assert_fails(self.conditions(), "FAIL findings [review]: keyturn/internal/review.md: F-1: accepted on keyturn/client/decision-card-3.md, which did not exist before")

    def test_a_card_of_the_merge_step_after_the_documents_passes(self):
        self.reports()
        documents = self.documents()
        self.put("keyturn/client/decision-card-3.md", CARD_ANSWERED)
        self.step("merge")
        self.acceptance(documents)
        result = self.conditions()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_finding_accepted_on_a_missing_card_fails(self):
        self.assert_fails(self.finished((("medium", "accepted: decision card 3"),)), "FAIL findings [review]")

    def test_a_high_finding_or_a_security_finding_is_never_accepted(self):
        result = self.finished((("high", "accepted: decision card 1"),), (("medium", "accepted: decision card 1"),))
        self.assert_fails(result, "FAIL findings [review]: keyturn/internal/review.md: F-1: only a medium finding")
        self.assertIn("FAIL findings [security-review]: keyturn/internal/security-review.md: F-1: a security finding is never accepted", result.stdout)

    def test_a_security_finding_of_the_reviewer_is_never_accepted(self):
        self.reports((("medium", "accepted: decision card 1"),))
        text = (self.root / "keyturn/internal/review.md").read_text().replace("Category: design fit", "Category: security")
        self.put("keyturn/internal/review.md", text)
        self.step("review")
        self.acceptance(self.documents())
        self.assert_fails(self.conditions(), "FAIL findings [review]: keyturn/internal/review.md: F-1: a security finding is never accepted")

    def test_an_unknown_status_or_severity_fails(self):
        result = self.finished((("medium", "wontfix"), ("critical", "fixed")))
        self.assert_fails(result, "FAIL findings [review]: keyturn/internal/review.md: F-1: the status is 'wontfix'")
        self.assertIn("F-2: the severity is 'critical'", result.stdout)

    def test_a_report_that_does_not_reach_the_developer_s_last_commit_fails(self):
        self.reports()
        self.put("app/src/main.py", "print('rework')\n")
        self.step("implement")
        self.acceptance(self.documents())
        self.assert_fails(self.conditions(), "FAIL findings [security-review]: keyturn/internal/security-review.md: reviews up to")

    def test_a_missing_report_fails(self):
        self.put("keyturn/internal/review.md", report("Review", self.base, self.developer))
        self.step("review")
        self.acceptance(self.documents())
        self.assert_fails(self.conditions(), "FAIL findings [security-review]: keyturn/internal/security-review.md: missing")

    def test_a_report_whose_findings_cannot_be_read_fails(self):
        good = report("Review", self.base, self.developer, ("high", "open"))
        for broken in (good.replace("## Findings", "## Issues"), good.replace("### F-1:", "#### F-1:"),
                       good.replace("### F-1: finding 1", "### Finding 1"), good.replace("### F-1: finding 1\n", "")):
            with self.subTest(broken=broken[:0]):
                self.put("keyturn/internal/security-review.md", report("Security review", self.base, self.developer))
                self.put("keyturn/internal/review.md", broken)
                self.step("review")
                self.assert_fails(self.conditions_now(), "FAIL findings [review]: keyturn/internal/review.md: its \"Findings\" section cannot be read")

    def conditions_now(self) -> subprocess.CompletedProcess:
        return self.conditions()

    # Acceptance

    def test_no_acceptance_row_fails(self):
        self.reports()
        self.documents()
        self.assert_fails(self.conditions(), "FAIL acceptance: keyturn/client/approvals.md: no acceptance row for t1")

    def test_an_answer_other_than_accepted_fails(self):
        self.reports()
        self.acceptance(self.documents(), answer="not accepted", words="R-3 を直してください")
        self.assert_fails(self.conditions(), "FAIL acceptance: keyturn/client/approvals.md: the newest acceptance row of t1 says 'not accepted'")

    def test_accepted_without_the_client_s_words_fails(self):
        self.reports()
        self.acceptance(self.documents(), words="none")
        self.assert_fails(self.conditions(), "FAIL acceptance: keyturn/client/approvals.md: the newest acceptance row of t1 says accepted without")

    def test_a_translation_cell_that_is_neither_none_nor_a_sha_fails(self):
        # The same form approval.py accept-status checks; the translations' hashes are local, so not checked here.
        self.reports()
        self.acceptance(self.documents(), translations=f"<SHA-256> | {sha('b')} | none")
        self.assert_fails(self.conditions(), "FAIL acceptance: keyturn/client/approvals.md: t1: the translation cell of "
                                             "acceptance-guide.md is neither none nor a SHA-256")

    def test_an_empty_translation_cell_fails(self):
        self.reports()
        self.acceptance(self.documents(), translations=f"{sha('a')} |  | none")
        self.assert_fails(self.conditions(), "FAIL acceptance: keyturn/client/approvals.md: t1: the translation cell of "
                                             "test-report.md is neither none nor a SHA-256")

    def test_translation_cells_with_a_sha_pass(self):
        self.reports()
        self.acceptance(self.documents(), translations=f"{sha('a')} | {sha('b')} | {sha('c')}")
        result = self.conditions()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_an_acceptance_of_another_text_fails(self):
        self.reports()
        self.acceptance(self.documents(), guide="# another guide\n")
        self.assert_fails(self.conditions(), "FAIL acceptance: keyturn/client/approvals.md: the SHA-256 of acceptance-guide.md")

    def test_an_acceptance_of_another_test_report_fails(self):
        self.reports()
        self.acceptance(self.documents(), tests="# another test report\n")
        self.assert_fails(self.conditions(), "FAIL acceptance: keyturn/client/approvals.md: the SHA-256 of test-report.md")

    def test_a_test_report_changed_after_the_acceptance_fails(self):
        self.reports()
        self.acceptance(self.documents())
        self.put("keyturn/client/test-report.md", TESTS + "changed\n")
        self.step("deliver")
        self.assert_fails(self.conditions(), "FAIL acceptance: keyturn/client/approvals.md: the newest acceptance row of t1 names")

    def test_documents_changed_after_the_acceptance_fail(self):
        self.reports()
        documents = self.documents()
        self.acceptance(documents)
        self.put("keyturn/client/delivery-report.md", REPORT + "changed\n")
        self.step("deliver")
        result = self.conditions()
        self.assert_fails(result, "FAIL acceptance: keyturn/client/approvals.md: the newest acceptance row of t1 names")

    def test_a_commit_after_the_documents_that_changes_something_else_fails(self):
        self.reports()
        self.acceptance(self.documents())
        self.put("keyturn/internal/gate/t1.json", "{\"again\": true}\n")
        self.step("deliver")
        self.assert_fails(self.conditions(), "FAIL documents: ")

    def test_documents_the_deliver_step_did_not_record_fail(self):
        self.reports()
        documents = self.documents()
        self.put("keyturn/client/acceptance-guide.md", GUIDE + "edited later\n")
        later = self.step("deliver")
        self.acceptance(later, guide=GUIDE + "edited later\n")
        self.assert_fails(self.conditions(), "FAIL documents: keyturn/internal/state/t1.md: the deliver step's \"Commit\" is")
        self.assertTrue(documents)

    def test_an_indented_heading_still_counts(self):
        self.put("keyturn/internal/security-review.md", report("Security review", self.base, self.developer))
        self.step("security-review")
        self.put("keyturn/internal/review.md", report("Review", self.base, self.developer, ("high", "open")).replace("### F-1", " ### F-1"))
        self.step("review")
        self.acceptance(self.documents())
        self.assert_fails(self.conditions(), "FAIL findings [review]: keyturn/internal/review.md: F-1: a high finding is open")

    def test_a_reviewed_range_in_a_comment_does_not_count(self):
        self.reports(head=self.base)
        text = (self.root / "keyturn/internal/review.md").read_text()
        self.put("keyturn/internal/review.md", text.replace("## Summary", f"<!--\n- Reviewed change: `{self.base[:7]}`..`{self.developer[:7]}`\n-->\n\n## Summary"))
        self.step("review")
        self.acceptance(self.documents())
        self.assert_fails(self.conditions(), "FAIL findings [review]: keyturn/internal/review.md: reviews up to")

    def test_a_malformed_newest_row_is_never_an_acceptance(self):
        self.reports()
        documents = self.documents()
        self.acceptance(documents)
        text = (self.root / APPROVALS).read_text()
        self.put(APPROVALS, text + f"| acceptance-guide.md, test-report.md, delivery-report.md | t1 | {documents} | waiting |\n")
        self.step("merge")
        self.assert_fails(self.conditions(), "FAIL acceptance: keyturn/client/approvals.md: the newest acceptance row of t1 has 4 cells")

    # Before the acceptance (#229)

    def test_before_the_acceptance_the_other_conditions_pass_and_the_acceptance_is_not_checked(self):
        self.reports()
        self.documents()
        result = self.before_acceptance()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(lines[:3], ["PASS findings [review]", "PASS findings [security-review]", "PASS documents"])
        self.assertTrue(lines[3].startswith("NOT CHECKED acceptance"), result.stdout)
        self.assertTrue(lines[4].startswith("conditions before the acceptance: hold"), result.stdout)
        self.assertEqual(self.conditions().returncode, 1)  # the full check still waits for the acceptance

    def test_before_the_acceptance_with_the_roles_given_passes(self):
        self.reports()
        self.documents()
        result = self.given()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_before_the_acceptance_a_report_with_text_after_its_range_fails(self):
        # The rehearsal's line (delivery-3): an explanation after the range, on the same line.
        self.reports()
        text = (self.root / "keyturn/internal/security-review.md").read_text()
        line = f"- Reviewed change: `{self.base[:7]}`..`{self.developer[:7]}`"
        self.put("keyturn/internal/security-review.md", text.replace(line, line + " (round 3, after the earlier report)"))
        self.step("security-review")
        self.documents()
        for result in (self.before_acceptance(), self.given()):
            self.assert_fails(result, "FAIL findings [security-review]: keyturn/internal/security-review.md: not exactly one")

    def test_before_the_acceptance_a_commit_after_the_documents_that_is_not_deliver_s_fails(self):
        self.reports()
        self.documents()
        self.put("keyturn/internal/review.md", (self.root / "keyturn/internal/review.md").read_text() + "\nMore.\n")
        self.step("review")
        self.assert_fails(self.before_acceptance(), "FAIL documents: ")

    def test_before_the_acceptance_a_missing_delivery_document_fails(self):
        self.reports()
        self.put("keyturn/client/acceptance-guide.md", GUIDE)
        self.put("keyturn/internal/gate/t1.json", "{}\n")
        commit = self.commit("deliver")
        self.roles[commit] = "deliver"
        self.done.add("deliver")
        self.deliver_commit = commit
        self.record()
        self.assert_fails(self.before_acceptance(), "FAIL documents: keyturn/client/test-report.md: missing at the head")

    def test_others_without_base_or_both_branch_options_stop(self):
        for args in (["--default-branch", "main", "--others", "qa:HEAD"], ["--default-branch", "main", "--base", "main"],
                     []):
            result = subprocess.run([sys.executable, str(CONDITIONS), "--task", "t1", *args],
                                    cwd=self.root, env=self.env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2, (args, result.stdout + result.stderr))

    # Setup

    def test_a_branch_without_a_developer_commit_stops(self):
        self.git("switch", "-q", "-c", "task/t2", self.base)
        result = subprocess.run([sys.executable, str(CONDITIONS), "--task", "t2", "--default-branch", "main"],
                                cwd=self.root, env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)


class ReportTest(unittest.TestCase):
    """`--report`: the form of one report in the working tree, before its role commits it (#229)."""

    BASE, HEAD = "80e4c1d93ba50d8c39610b06dcec8931e55f9b43", "cde319f50caabd22827698c78507ee8fea4ad238"

    def check(self, text: str, name: str = "security-review.md") -> subprocess.CompletedProcess:
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / name
            path.write_bytes(text.encode("utf-8"))
            return subprocess.run([sys.executable, str(CONDITIONS), "--report", str(path)], capture_output=True, text=True)

    def test_a_report_in_the_template_s_form_is_ok_with_an_open_finding(self):
        result = self.check(report("Security review", self.BASE, self.HEAD, ("high", "open"), ("low", "fixed")))
        self.assertEqual((result.returncode, result.stdout), (0, "ok\n"), result.stderr)

    def test_a_second_malformed_range_line_still_counts(self):
        import conditions
        text = report("Review", self.BASE, self.HEAD).replace(
            "## Summary", f"- Reviewed change: {self.BASE}..{self.HEAD} and more\n\n## Summary", 1)
        result = self.check(text, "review.md")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("2 found, 1 of that form", result.stdout)
        self.assertIsNone(conditions.reviewed_range(text))
        for second in ("* Reviewed change: 1111111..2222222", "-  Reviewed change: 1111111..2222222",
                       "- **Reviewed change**: 1111111..2222222", "- reviewed change : 1111111..2222222"):
            other = report("Review", self.BASE, self.HEAD).replace("## Summary", f"{second}\n\n## Summary", 1)
            self.assertIsNone(conditions.reviewed_range(other), second)
        fenced = report("Review", self.BASE, self.HEAD).replace(
            "## Summary", "```\n- Reviewed change: 1111111..2222222\n```\n\n## Summary", 1)
        self.assertIsNotNone(conditions.reviewed_range(fenced))

    def test_report_takes_no_head_or_vouched_documents(self):
        for extra in (["--head", "HEAD"], ["--documents-vouched", "t:abc"]):
            result = subprocess.run([sys.executable, str(CONDITIONS), "--report", "/nonexistent/review.md", *extra],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("takes no other option", result.stderr)

    def test_full_hashes_without_backticks_are_ok(self):
        text = report("Review", self.BASE, self.HEAD).replace(f"`{self.BASE[:7]}`..`{self.HEAD[:7]}`", f"{self.BASE}..{self.HEAD}")
        self.assertEqual(self.check(text, "review.md").returncode, 0)

    def test_the_rehearsal_s_line_with_text_after_the_range_fails(self):
        line = (f"- Reviewed change: {self.BASE}..{self.HEAD} (documents and content read at the documents' commit "
                "ed19fc8…; the change reviewed is ed19fc8…..cde319f…; round 3)")
        text = report("Security review", self.BASE, self.HEAD).replace(
            f"- Reviewed change: `{self.BASE[:7]}`..`{self.HEAD[:7]}`", line)
        result = self.check(text)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("not exactly one \"Reviewed change\" line", result.stdout)
        self.assertNotIn("ok", result.stdout.splitlines())

    def test_two_ranges_or_none_fail(self):
        text = report("Review", self.BASE, self.HEAD)
        line = f"- Reviewed change: `{self.BASE[:7]}`..`{self.HEAD[:7]}`"
        self.assertEqual(self.check(text.replace(line, line + "\n" + line), "review.md").returncode, 1)
        self.assertEqual(self.check(text.replace(line, "- Reviewed change: the whole branch"), "review.md").returncode, 1)

    def test_a_finding_the_conditions_cannot_read_fails(self):
        cases = [
            (report("Review", self.BASE, self.HEAD, ("severe", "open")), "review.md", "F-1: the severity is 'severe'"),
            (report("Review", self.BASE, self.HEAD, ("low", "wontfix")), "review.md", "F-1: the status is 'wontfix'"),
            (report("Review", self.BASE, self.HEAD, ("high", "accepted: decision card 1")), "review.md",
             "only a medium finding may be accepted"),
            (report("Security review", self.BASE, self.HEAD, ("medium", "accepted: decision card 1")),
             "security-review.md", "a security finding is never accepted"),
            (report("Review", self.BASE, self.HEAD).replace("None.", "Nothing to report."), "review.md",
             "its \"Findings\" section cannot be read"),
        ]
        for text, name, expected in cases:
            result = self.check(text, name)
            self.assertEqual(result.returncode, 1, (expected, result.stdout))
            self.assertIn(expected, result.stdout)

    def test_an_unclosed_comment_in_a_finding_hides_no_later_finding(self):
        import conditions
        text = report("Review", self.BASE, self.HEAD, ("low", "open"), ("high", "open"))
        text = text.replace("### F-2", "A row after a lone `<!--` is hidden.\n\n### F-2", 1)
        problems, _, read = conditions.read_report(text, "review", "review.md")
        self.assertEqual(problems, [])
        self.assertIn(("F-2", "high", "open"), read)

    def test_a_medium_finding_accepted_on_a_card_is_ok_in_the_review(self):
        result = self.check(report("Review", self.BASE, self.HEAD, ("medium", "accepted: decision card 2")), "review.md")
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_another_file_or_another_option_stops(self):
        self.assertEqual(self.check("# Notes\n", "notes.md").returncode, 2)
        result = subprocess.run([sys.executable, str(CONDITIONS), "--report", "review.md", "--task", "t1"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        result = subprocess.run([sys.executable, str(CONDITIONS), "--report", "/nonexistent/review.md"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)


class WrapperTest(unittest.TestCase):
    def test_without_python3_the_wrappers_exit_2(self):
        import tempfile
        with tempfile.TemporaryDirectory() as empty:
            for name in ("gate.sh", "conditions.sh"):
                result = subprocess.run(["/bin/sh", str(CONDITIONS.parent / name), "--help"], capture_output=True,
                                        text=True, env={"PATH": empty})
                self.assertEqual(result.returncode, 2, name)
                self.assertIn("setup error: python3 not found", result.stderr)


class CardTest(unittest.TestCase):
    def test_a_card_is_answered_only_with_a_date_and_no_placeholder(self):
        import conditions
        self.assertTrue(conditions.card_answered(CARD_ANSWERED))
        self.assertFalse(conditions.card_answered(CARD_WAITING))
        self.assertFalse(conditions.card_answered("# Decision\n\n## Your answer\n\n- Answer: A\n"))
        self.assertFalse(conditions.card_answered(CARD_ANSWERED.replace("2026-11-21", "2026-02-30")))
        self.assertTrue(conditions.card_answered(CARD_ANSWERED.replace("2026-11-21", "2026-02-30, then 2026-11-21")))


if __name__ == "__main__":
    unittest.main()
