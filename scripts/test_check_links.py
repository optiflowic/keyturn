"""Tests for check_links.py."""

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_links  # noqa: E402


class CheckLinksTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "repo"
        (self.root / "docs").mkdir(parents=True)
        (self.root / "docs" / "there.md").write_text("x", encoding="utf-8")
        (self.root / "with space.md").write_text("x", encoding="utf-8")
        (self.root / "a(b).md").write_text("x", encoding="utf-8")
        (Path(temp.name) / "outside.md").write_text("x", encoding="utf-8")

    def run_on(self, *pages):
        out = io.StringIO()
        with redirect_stdout(out):
            code = check_links.main([str(page) for page in pages], root=self.root)
        return code, out.getvalue().splitlines()

    def check(self, text, where="page.md"):
        page = self.root / where
        page.write_text(text, encoding="utf-8")
        return self.run_on(page)

    def test_links_that_exist_pass(self):
        code, out = self.check("[a](docs/there.md) [b](docs/there.md#part) ![c](<with space.md>) "
                               "[d](with%20space.md \"title\") [e](./docs/) [f](a(b).md) [g](docs/there.md?plain=1) "
                               "[h](/docs/there.md)\n\n[ref]: docs/there.md\n")
        self.assertEqual((code, out), (0, []))

    def test_a_broken_link_is_named(self):
        code, out = self.check("See [the design](docs/gone.md) and [ok](docs/there.md).\n\n[r]: <docs/also gone.md>\n")
        self.assertEqual(code, 1)
        self.assertEqual(out, [f"{self.root / 'page.md'}: docs/gone.md", f"{self.root / 'page.md'}: docs/also gone.md"])

    def test_a_link_from_the_root_is_read_from_the_repository(self):
        code, out = self.check("[x](/docs/gone.md) [y](/there.md)\n", where="docs/page.md")
        self.assertEqual(code, 1)
        self.assertEqual(out, [f"{self.root / 'docs' / 'page.md'}: /docs/gone.md",
                               f"{self.root / 'docs' / 'page.md'}: /there.md"])

    def test_a_link_out_of_the_repository_fails(self):
        os.symlink(self.root.parent / "outside.md", self.root / "link.md")
        code, out = self.check("[up](../outside.md) [abs](/../outside.md) [link](link.md)\n")
        self.assertEqual(code, 1)
        self.assertEqual(len(out), 3)
        self.assertTrue(all(line.endswith("(outside the repository)") for line in out), out)

    def test_urls_anchors_placeholders_and_code_are_not_checked(self):
        code, out = self.check(
            "[u](https://example.com/x) [m](mailto:a@example.invalid) [h](#heading) "
            "[p](evidence/<task>/ac-<n>.png) [t](NNNN-short-title.md) `[c](gone.md)` ``a `[d](gone.md)` b``\n"
            "```\n[f](gone.md)\n```\n"
            "- a list item:\n\n  ```sh\n  [g](gone.md)\n  ```\n"
            "````\n```\n[i](gone.md)\n```\n[j](gone.md)\n````\n"
            "~~~\n[k](gone.md)\n")
        self.assertEqual((code, out), (0, []))

    def test_links_with_brackets_badges_and_code_spans_at_a_line_s_start_are_checked(self):
        code, out = self.check("```x``` inline\n[a](gone1.md)\n[![b](docs/there.md)](gone2.md) [a [b] c](gone3.md)\n")
        self.assertEqual(code, 1)
        self.assertEqual([line.split(": ", 1)[1] for line in out], ["gone1.md", "gone2.md", "gone3.md"])

    def test_footnotes_and_comments_are_not_links(self):
        code, out = self.check("Text.[^1]\n\n[^1]: See the notes.\n\n<!-- [x](gone.md)\n[y](gone.md) -->\n")
        self.assertEqual((code, out), (0, []))

    def test_a_comment_opener_in_code_hides_nothing(self):
        code, out = self.check("```html\n<!--\n```\n[broken](gone.md) `<!--` [two](gone2.md)\n<!-- a comment -->\n"
                               "x <!-- [c](gone3.md) --> [after](gone4.md)\n")
        self.assertEqual(code, 1)
        self.assertEqual([line.split(": ", 1)[1] for line in out], ["gone.md", "gone2.md", "gone4.md"])

    def test_a_file_outside_the_repository_is_not_read(self):
        os.symlink(self.root.parent / "outside.md", self.root / "page-link.md")
        for page in (self.root / "page-link.md", self.root.parent / "outside.md"):
            with self.subTest(page=page.name):
                code, out = self.run_on(page)
                self.assertEqual(code, 1)
                self.assertEqual(out, [f"{page}: (the file is outside the repository: not read)"])

    def test_a_loop_of_links_fails_with_a_message(self):
        os.symlink(self.root / "loop-b.md", self.root / "loop-a.md")
        os.symlink(self.root / "loop-a.md", self.root / "loop-b.md")
        code, out = self.check("[l](loop-a.md)\n")
        self.assertEqual(code, 1)
        self.assertEqual(len(out), 1, out)

    def test_a_link_from_a_subfolder_is_read_from_there(self):
        code, out = self.check("[up](../with%20space.md) [here](there.md) [no](../there.md)\n", where="docs/page.md")
        self.assertEqual(code, 1)
        self.assertEqual(out, [f"{self.root / 'docs' / 'page.md'}: ../there.md"])

    def test_a_file_that_cannot_be_read_fails_with_a_message(self):
        (self.root / "bad.md").write_bytes(b"\xff\xfe[a](x.md)")
        code, out = self.run_on(self.root / "gone.md", self.root / "bad.md")
        self.assertEqual(code, 1)
        self.assertEqual(len(out), 2)
        self.assertTrue(all("cannot be read" in line for line in out), out)


if __name__ == "__main__":
    unittest.main()
