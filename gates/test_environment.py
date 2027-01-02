"""Tests for environment.py, CI's install of a project's pinned environment (ADR 0150)."""

from __future__ import annotations

import io
import os
import shutil
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import environment  # noqa: E402

gate = environment.gate
PROFILE = {"name": "own", "tools": [{"name": "tool", "version": ["tool", "--version"], "install": "pinned"}]}


def make_archive(target: Path, files: dict[str, bytes]) -> str:
    with tarfile.open(target, "w:gz") as bundle:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), 0o755
            bundle.addfile(info, io.BytesIO(data))
    return gate.file_sha256(target)


class SetUpTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        self.root = self.folder / "environments"
        self.root.mkdir()
        self.archive = self.folder / "tool.tar.gz"
        self.sha = make_archive(self.archive, {"tool-1.0/bin/tool": b"#!/bin/sh\necho 1.0\n"})
        self.downloads: list[str] = []
        self.lines: list[str] = []
        patcher = mock.patch.object(gate, "download", side_effect=self.download)
        patcher.start()
        self.addCleanup(patcher.stop)

    def download(self, name: str, version: str, url: str, archive: Path, expected: str) -> Path:
        """The gate's download, with the archive from the test's folder: it returns a file only when the SHA-256 matches."""
        self.downloads.append(url)
        partial = archive.with_name(archive.name + ".part")
        shutil.copyfile(self.archive, partial)
        if gate.file_sha256(partial) != expected:
            partial.unlink()
            raise gate.SetupError([f"{name} {version}: the archive from {url} is not the pinned one"])
        return partial

    def item(self, sha: str | None = None, platform_id: str = "linux_x64", commands: tuple[str, ...] = ("tool",),
             version: str = "1.0") -> dict:
        return {"name": "tool", "version": version, "version_command": [commands[0], "--version"],
                "publisher": "example.org", "commands": list(commands),
                "platforms": {platform_id: {"url": f"https://example.org/tool-{version}.tar.gz", "sha256": sha or self.sha,
                                            "folder": "tool-1.0/bin"}}}

    def part(self, name: str, *items: dict, installed: list | None = None) -> gate.Part:
        environment_field = {"archives": list(items), "installed": installed or [], "locked": []}
        return gate.Part(name, dict(PROFILE, name=name, environment=environment_field), project=True)

    def set_up(self, *parts: gate.Part) -> list[str]:
        return environment.set_up(list(parts), "linux_x64", self.root, self.lines.append)

    def test_the_archive_is_checked_unpacked_and_its_folder_returned(self):
        folders = self.set_up(self.part("app", self.item()))
        self.assertEqual(folders, [str(self.root / self.sha / "tool-1.0" / "bin")])
        self.assertEqual((self.root / self.sha / "tool-1.0" / "bin" / "tool").read_bytes(), b"#!/bin/sh\necho 1.0\n")
        self.assertRegex(self.lines[0], r"^environment: tool 1\.0 for linux_x64, profile app in [0-9.]+ s$")

    def test_an_installed_archive_is_not_downloaded_again(self):
        self.set_up(self.part("app", self.item()))
        self.lines.clear()
        self.set_up(self.part("app", self.item()))
        self.assertEqual(len(self.downloads), 1)
        self.assertEqual(self.lines, ["environment: tool 1.0 for linux_x64, profile app (installed already)"])

    def test_one_archive_pinned_by_two_parts_is_installed_once(self):
        folders = self.set_up(self.part("api", self.item()), self.part("web", self.item()))
        self.assertEqual(len(self.downloads), 1)
        self.assertEqual(len(folders), 1)

    def test_an_archive_that_is_not_the_pinned_one_is_not_installed(self):
        with self.assertRaises(gate.SetupError) as raised:
            self.set_up(self.part("app", self.item(sha="b" * 64)))
        self.assertIn("is not the pinned one", raised.exception.problems[0])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_a_platform_with_no_pin_stops_before_any_download(self):
        with self.assertRaises(gate.SetupError) as raised:
            self.set_up(self.part("app", self.item(platform_id="darwin_arm64")))
        self.assertIn("has no pin for this platform (linux_x64)", raised.exception.problems[0])
        self.assertEqual(self.downloads, [])

    def test_two_parts_that_pin_one_command_differently_stop_before_any_download(self):
        with self.assertRaises(gate.SetupError) as raised:
            self.set_up(self.part("api", self.item()), self.part("web", self.item(sha="c" * 64, version="2.0")))
        self.assertIn("tool is pinned differently in the profiles api and web", raised.exception.problems[0])
        self.assertEqual(self.downloads, [])

    def test_an_archive_with_a_path_outside_is_not_installed(self):
        self.sha = make_archive(self.archive, {"../escape": b"x"})
        with self.assertRaises(gate.SetupError) as raised:
            self.set_up(self.part("app", self.item()))
        self.assertIn("tool 1.0:", raised.exception.problems[0])
        self.assertFalse((self.root / self.sha).exists())

    def test_a_commands_folder_the_archive_does_not_have_stops(self):
        item = self.item()
        item["platforms"]["linux_x64"]["folder"] = "bin"
        with self.assertRaises(gate.SetupError) as raised:
            self.set_up(self.part("app", item))
        self.assertIn("bin is not a folder of the installed archive", raised.exception.problems[0])

    def test_a_tool_a_person_installs_is_named_for_its_own_step(self):
        installed = [{"name": "other", "version": "3", "version_command": ["other", "--version"], "commands": ["other"]}]
        self.set_up(self.part("app", self.item(), installed=installed))
        self.assertIn("environment: other 3 (profile app) is installed by a person: the workflow needs a step of its own "
                      "for it (github/README.md); the gate checks its version", self.lines)


class MainTest(unittest.TestCase):
    """main(), with the task's range and the profiles stood in: what it writes for the steps after it."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        for name, value in {"repo_root": self.folder, "task_range": ("base", []), "commit_of": "c" * 40,
                            "conventions_commit": ("r" * 40, "the base"), "platform_name": "linux_x64"}.items():
            patcher = mock.patch.object(gate, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.argv = ["environment.py", "--task", "t", "--default-branch", "origin/main"]

    def run_main(self, parts: list, folders: list[str] | None = None) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(gate, "load_parts", return_value=parts), \
                mock.patch.object(environment, "set_up", return_value=folders or []), \
                mock.patch.object(sys, "argv", self.argv), mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
            code = environment.main()
        return code, out.getvalue(), err.getvalue()

    def test_a_profile_with_no_environment_installs_nothing(self):
        with mock.patch.dict(os.environ, {"GITHUB_PATH": str(self.folder / "path")}):
            code, out, _ = self.run_main([gate.Part(".", dict(PROFILE, name="go"))])
        self.assertEqual(code, 0)
        self.assertIn("environment: no part's profile pins an environment at the base: nothing to install", out)
        self.assertFalse((self.folder / "path").exists())

    def test_the_folders_are_written_for_the_later_steps_with_the_first_part_s_first(self):
        part = gate.Part(".", dict(PROFILE, environment={"archives": [{}], "installed": [], "locked": []}), project=True)
        with mock.patch.dict(os.environ, {"GITHUB_PATH": str(self.folder / "path")}):
            code, out, _ = self.run_main([part], ["/e/a/bin", "/e/b/bin"])
        self.assertEqual(code, 0)
        # GitHub puts each line first on PATH in turn, so the last line written comes first.
        self.assertEqual((self.folder / "path").read_text(), "/e/b/bin\n/e/a/bin\n")
        self.assertRegex(out, r"environment: ready at the base, in [0-9.]+ s")

    def test_a_setup_error_exits_2(self):
        with mock.patch.object(gate, "load_parts", side_effect=gate.SetupError(["profile x: wrong"])), \
                mock.patch.object(sys, "argv", self.argv), mock.patch("sys.stderr", io.StringIO()) as err:
            code = environment.main()
        self.assertEqual(code, 2)
        self.assertIn("setup error: profile x: wrong", err.getvalue())


if __name__ == "__main__":
    unittest.main()
