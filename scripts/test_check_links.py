"""Tests for check_links.py."""

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_links  # noqa: E402


class CheckLinksTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "docs").mkdir()
        (self.root / "docs" / "there.md").write_text("x", encoding="utf-8")
        (self.root / "with space.md").write_text("x", encoding="utf-8")

    def check(self, text):
        page = self.root / "page.md"
        page.write_text(text, encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            code = check_links.main([str(page)])
        return code, out.getvalue()

    def test_links_that_exist_pass(self):
        code, out = self.check("[a](docs/there.md) [b](docs/there.md#part) ![c](<with space.md>) "
                               "[d](with%20space.md \"title\") [e](./docs/)\n")
        self.assertEqual((code, out), (0, ""))

    def test_a_broken_link_is_named(self):
        code, out = self.check("See [the design](docs/gone.md) and [ok](docs/there.md).\n")
        self.assertEqual(code, 1)
        self.assertEqual(out.strip(), f"{self.root / 'page.md'}: docs/gone.md")

    def test_urls_anchors_placeholders_and_code_are_not_checked(self):
        code, out = self.check(
            "[u](https://example.com/x) [m](mailto:a@example.invalid) [h](#heading) "
            "[p](evidence/<task>/ac-<n>.png) [t](NNNN-short-title.md) `[c](gone.md)`\n"
            "```\n[f](gone.md)\n```\n")
        self.assertEqual((code, out), (0, ""))

    def test_a_link_from_a_subfolder_is_read_from_there(self):
        page = self.root / "docs" / "page.md"
        page.write_text("[up](../with%20space.md) [here](there.md) [no](../there.md)\n", encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            code = check_links.main([str(page)])
        self.assertEqual(code, 1)
        self.assertEqual(out.getvalue().strip(), f"{page}: ../there.md")

    def test_a_file_that_cannot_be_read_fails_with_a_message(self):
        (self.root / "bad.md").write_bytes(b"\xff\xfe[a](x.md)")
        out = io.StringIO()
        with redirect_stdout(out):
            code = check_links.main([str(self.root / "gone.md"), str(self.root / "bad.md")])
        self.assertEqual(code, 1)
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(all("cannot be read" in line for line in lines), lines)


if __name__ == "__main__":
    unittest.main()
