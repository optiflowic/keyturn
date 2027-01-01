"""Tests of run_tests.py, with made-up suites in a temporary folder."""

from __future__ import annotations

import io
import shutil
import sys
import tempfile
import textwrap
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_tests  # noqa: E402

PASSING = textwrap.dedent("""\
    import unittest
    class T(unittest.TestCase):
        def test_one(self): pass
        def test_two(self): pass
    """)
FAILING = textwrap.dedent("""\
    import unittest
    class T(unittest.TestCase):
        def test_fails(self): self.fail("made to fail")
    """)


class RunTestsTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)

    def suite(self, name: str, files: dict) -> None:
        folder = self.root / name
        folder.mkdir(parents=True)
        for file, text in files.items():
            (folder / file).write_text(text, encoding="utf-8")

    def run_main(self, *args: str, environment: dict | None = None) -> tuple[int, str]:
        out = io.StringIO()
        # Never the caller's GITHUB_ACTIONS: CI sets it for these tests too.
        with mock.patch.dict("os.environ", {"GITHUB_ACTIONS": "", **(environment or {})}), redirect_stdout(out):
            code = run_tests.main(list(args), root=self.root)
        return code, out.getvalue()

    def test_each_file_runs_in_a_process_of_its_own_and_finds_the_same_tests(self):
        self.suite("a", {"test_x.py": PASSING, "test_y.py": PASSING, "helper.py": ""})
        self.assertEqual([command[-1] for command in run_tests.commands(self.root, "a", False)],
                         ["test_x.py", "test_y.py"])
        code, out = self.run_main("a")
        self.assertEqual(code, 0, out)
        self.assertIn("ok   a: 4 tests", out)
        self.assertIn("== a/test_x.py", out)
        self.assertIn("all: 4 tests in ", out)

    def test_a_whole_suite_runs_as_one_command(self):
        self.suite("g", {"test_x.py": PASSING, "test_y.py": PASSING})
        self.assertEqual(run_tests.commands(self.root, "g", True),
                         [[sys.executable, "-m", "unittest", "discover", "-s", "g"]])
        code, out = self.run_main("--whole", "g", "g")
        self.assertEqual(code, 0, out)
        self.assertIn("== g\n", out)
        self.assertIn("ok   g: 4 tests", out)

    def test_a_failing_file_fails_its_suite_and_the_run_and_its_output_is_shown(self):
        self.suite("a", {"test_x.py": PASSING})
        self.suite("b", {"test_x.py": PASSING, "test_z.py": FAILING})
        code, out = self.run_main("a", "b", "--jobs", "1")
        self.assertEqual(code, 1, out)
        self.assertIn("ok   a: 2 tests", out)
        self.assertIn("FAIL b: 3 tests", out)
        self.assertIn("made to fail", out)
        self.assertIn("failed: b", out)

    def test_a_suite_with_no_test_fails(self):
        self.suite("empty", {"helper.py": ""})
        code, out = self.run_main("empty")
        self.assertEqual(code, 1, out)
        self.assertIn("FAIL empty: 0 tests", out)

    def test_on_github_actions_each_output_is_a_group_and_a_failure_an_error(self):
        self.suite("b", {"test_z.py": FAILING})
        code, out = self.run_main("b", environment={"GITHUB_ACTIONS": "true"})
        self.assertEqual(code, 1)
        self.assertIn("::group::b/test_z.py", out)
        self.assertIn("::endgroup::", out)
        self.assertIn("::error::failed: b", out)

    def test_a_file_that_prints_a_ran_line_is_counted_by_its_own_summary(self):
        self.suite("a", {"test_x.py": PASSING + "print('Ran 99 tests in 1.0s')\n"})
        code, out = self.run_main("a")
        self.assertEqual(code, 0, out)
        self.assertIn("ok   a: 2 tests", out)

    def test_a_command_that_takes_too_long_is_stopped_and_fails_its_suite(self):
        self.suite("a", {"test_x.py": "import time, unittest\nclass T(unittest.TestCase):\n"
                                      "    def test_slow(self): time.sleep(30)\n"})
        code, out = self.run_main("a", "--timeout", "1")
        self.assertEqual(code, 1, out)
        self.assertIn("run_tests: stopped after 1 s", out)
        self.assertIn("FAIL a: 0 tests", out)

    def test_output_that_is_not_utf_8_does_not_stop_the_run(self):
        self.suite("a", {"test_x.py": PASSING + "import sys\nsys.stdout.buffer.write(b'\\xff\\n')\n"})
        code, out = self.run_main("a")
        self.assertEqual(code, 0, out)

    def test_windows_line_ends_and_a_process_that_cannot_start(self):
        self.assertEqual(run_tests.text(b"Ran 2 tests in 0.1s\r\n\r\nOK\r\n"), "Ran 2 tests in 0.1s\n\nOK\n")
        self.assertEqual(run_tests.RAN.findall(run_tests.text(b"Ran 2 tests in 0.1s\r\n\r\nOK\r\n")), ["2"])
        self.suite("a", {"test_x.py": PASSING})
        with mock.patch.object(run_tests.subprocess, "run", side_effect=OSError(24, "Too many open files")):
            code, out = self.run_main("a")
        self.assertEqual(code, 1, out)
        self.assertIn("run_tests: could not start: Too many open files", out)

    def test_wrong_arguments(self):
        self.suite("a", {"test_x.py": PASSING})
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, outside, ignore_errors=True)
        (self.root / "link").symlink_to(outside)
        for args in (["missing"], ["--whole", "missing", "a"], ["--whole", "a"], ["--jobs", "0", "a"],
                     ["--timeout", "0", "a"], ["link"], [str(outside)]):
            with self.subTest(args=args), redirect_stdout(io.StringIO()), \
                    mock.patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit) as stop:
                run_tests.main(args, root=self.root)
            self.assertEqual(stop.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
