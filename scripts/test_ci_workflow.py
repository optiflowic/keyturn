"""Checks of keyturn's own CI workflow (ADR 0109) that a change to the repository could break unnoticed."""

import os
import re
import subprocess
import unittest
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"


def suites_in_workflow() -> list:
    """The folders the `tests` job runs, from its `python scripts/run_tests.py ...` command."""
    text = WORKFLOW.read_text(encoding="utf-8")
    match = re.search(r"python scripts/run_tests\.py ((?:\\\n|[^\n])*)", text)
    if not match:
        raise AssertionError("the tests job has no `python scripts/run_tests.py ...` command")
    words = match.group(1).replace("\\\n", " ").split()
    suites, index = [], 0
    while index < len(words):
        if words[index] in ("--whole", "--jobs", "--timeout"):
            index += 2  # the option and its value
            continue
        if words[index].startswith("-"):
            raise AssertionError(f"the tests job gives run_tests.py an option this check does not know: {words[index]}")
        suites.append(words[index])
        index += 1
    return suites


def folders_with_tests() -> list:
    """Every folder that holds a file `unittest discover` runs (its pattern, `test*.py`) that Git tracks."""
    try:
        # Without the caller's GIT_* settings, which could point Git at another repository or index.
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        listing = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--", "*.py"],
                                 capture_output=True, check=True, env=env).stdout.decode("utf-8")
    except (OSError, subprocess.CalledProcessError) as error:
        raise AssertionError(f"cannot list the files Git tracks: {error}") from None
    names = [PurePosixPath(name) for name in listing.split("\0") if name]
    return sorted({str(name.parent) for name in names if name.name.startswith("test")})


class CiWorkflowTest(unittest.TestCase):
    def test_every_folder_with_tests_runs_in_ci(self):
        self.assertEqual(sorted(suites_in_workflow()), folders_with_tests())

    def test_every_action_is_pinned_by_its_commit(self):
        for line in WORKFLOW.read_text(encoding="utf-8").splitlines():
            if "uses:" in line:
                self.assertRegex(line, r"^\s*(- )?uses: [\w.-]+/[\w.-]+@[0-9a-f]{40} # v\d[\w.]*$", line)


if __name__ == "__main__":
    unittest.main()
