"""Size limits of the files every session or every role run loads (ADR 0071).

Run from the repository root: python3 -m unittest discover -s scripts

AGENTS.md is loaded into every session, and a role's SKILL.md into every run of that role.
A file over its limit fails here. Before raising a limit, reword what is there, or move what
only some sessions need out of the file (AGENTS.md "Keeping this file current").
"""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

AGENTS_MD_LIMIT = 20_000
SKILL_MD_LIMIT = 30_000

def size_in_bytes(path: Path) -> int:
    return len(path.read_bytes())


def skill_files() -> dict[str, Path]:
    return {path.parent.name: path for path in sorted(ROOT.glob("skills/*/SKILL.md"))}


class DocSizeTest(unittest.TestCase):
    def test_agents_md_is_within_its_limit(self):
        size = size_in_bytes(ROOT / "AGENTS.md")
        self.assertLessEqual(
            size,
            AGENTS_MD_LIMIT,
            f"AGENTS.md is {size} bytes, over its limit of {AGENTS_MD_LIMIT}",
        )

    def test_each_skill_md_is_within_its_limit(self):
        skills = skill_files()
        self.assertTrue(skills, "no skills/*/SKILL.md found")
        for name, path in skills.items():
            with self.subTest(skill=name):
                size = size_in_bytes(path)
                self.assertLessEqual(
                    size,
                    SKILL_MD_LIMIT,
                    f"skills/{name}/SKILL.md is {size} bytes, over its limit of {SKILL_MD_LIMIT}",
                )


if __name__ == "__main__":
    unittest.main()
