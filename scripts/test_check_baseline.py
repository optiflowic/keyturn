"""Tests for check_baseline.py."""

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_baseline  # noqa: E402


def finding(code):
    return {"code": code, "range": {"startColumn": 1, "endColumn": 2, "lineCount": 1}}


class CheckBaselineTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)

    def write(self, name, files):
        path = self.dir / name
        path.write_text(json.dumps({"files": files}), encoding="utf-8")
        return str(path)

    def run_on(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = check_baseline.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_the_same_or_fewer_findings_pass(self):
        base = self.write("base.json", {"./a.py": [finding("x"), finding("x")], "./b.py": [finding("y")]})
        head = self.write("head.json", {"./a.py": [finding("x")]})
        self.assertEqual(self.run_on(base, head)[0], 0)
        self.assertEqual(self.run_on(base, base)[0], 0)

    def test_a_new_finding_fails(self):
        base = self.write("base.json", {"./a.py": [finding("x")]})
        for files, named in (({"./a.py": [finding("x"), finding("x")]}, "./a.py: x grew from 1 to 2"),
                             ({"./a.py": [finding("x"), finding("z")]}, "./a.py: z grew from 0 to 1"),
                             ({"./a.py": [finding("x")], "./new.py": [finding("x")]}, "./new.py: x grew from 0 to 1")):
            with self.subTest(named=named):
                code, out, _ = self.run_on(base, self.write("head.json", files))
                self.assertEqual(code, 1)
                self.assertIn(named, out)

    def test_no_baseline_on_the_base_compares_nothing(self):
        head = self.write("head.json", {"./a.py": [finding("x")]})
        code, out, _ = self.run_on(str(self.dir / "none.json"), head)
        self.assertEqual(code, 0)
        self.assertIn("no baseline to compare with", out)

    def test_an_unreadable_baseline_is_exit_2(self):
        base = self.write("base.json", {"./a.py": [finding("x")]})
        bad = self.dir / "bad.json"
        for text in ("not json", "[]", '{"files": {"./a.py": "x"}}', '{"files": {"./a.py": [{}]}}'):
            with self.subTest(text=text):
                bad.write_text(text, encoding="utf-8")
                self.assertEqual(self.run_on(base, str(bad))[0], 2)
        self.assertEqual(self.run_on(base, str(self.dir / "missing.json"))[0], 2)
        self.assertEqual(self.run_on(base)[0], 2)

    def test_the_repository_s_baseline_reads(self):
        baseline = Path(__file__).resolve().parent.parent / ".basedpyright" / "baseline.json"
        self.assertEqual(self.run_on(str(baseline), str(baseline))[0], 0)


if __name__ == "__main__":
    unittest.main()
