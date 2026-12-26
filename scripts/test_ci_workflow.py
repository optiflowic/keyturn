"""Checks of keyturn's own CI workflow (ADR 0109) that a change to the repository could break unnoticed."""

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"


def suites_in_workflow() -> list:
    """The folders the `tests` job runs, from its `for suite in ...; do` line."""
    text = WORKFLOW.read_text(encoding="utf-8")
    match = re.search(r"for suite in (.*?); do", text, re.DOTALL)
    if not match:
        raise AssertionError("the tests job has no `for suite in ...; do` line")
    return match.group(1).replace("\\", " ").split()


def folders_with_tests() -> list:
    """Every folder that holds a test file Git tracks."""
    listing = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--", "*test_*.py"],
                             capture_output=True, check=True).stdout.decode("utf-8")
    return sorted({str(Path(name).parent) for name in listing.split("\0") if name})


class CiWorkflowTest(unittest.TestCase):
    def test_every_folder_with_tests_runs_in_ci(self):
        self.assertEqual(sorted(suites_in_workflow()), folders_with_tests())

    def test_every_action_is_pinned_by_its_commit(self):
        for line in WORKFLOW.read_text(encoding="utf-8").splitlines():
            if "uses:" in line:
                self.assertRegex(line, r"uses: [\w.-]+/[\w.-]+@[0-9a-f]{40} # v\d", line)


if __name__ == "__main__":
    unittest.main()
