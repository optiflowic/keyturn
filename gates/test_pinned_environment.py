"""Tests of pinned_environment.py: the pinned environment's fields, and how an archive is checked and unpacked (ADR 0150).

The unpacking runs outside the sandbox on an archive an agent pinned, so most tests here are bad archives, each of which
must stop the unpacking and leave nothing behind."""

from __future__ import annotations

import hashlib
import io
import os
import stat
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

import pinned_environment as environment


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tar_archive(folder: Path, entries: list[tarfile.TarInfo | tuple[tarfile.TarInfo, bytes]], mode: str = "w:gz",
                name: str = "a.tar.gz") -> Path:
    path = folder / name
    with (tarfile.open(path, "w:xz") if mode == "w:xz" else tarfile.open(path, "w:gz")) as bundle:
        for entry in entries:
            if isinstance(entry, tuple):
                info, data = entry
                info.size = len(data)
                bundle.addfile(info, io.BytesIO(data))
            else:
                bundle.addfile(entry)
    return path


def info(name: str, kind: bytes = tarfile.REGTYPE, mode: int = 0o644, link: str = "") -> tarfile.TarInfo:
    entry = tarfile.TarInfo(name)
    entry.type, entry.mode, entry.linkname = kind, mode, link
    return entry


def zip_archive(folder: Path, entries: list[tuple[str, int, bytes]]) -> Path:
    path = folder / "a.zip"
    with zipfile.ZipFile(path, "w") as bundle:
        for name, mode, data in entries:
            item = zipfile.ZipInfo(name)
            item.external_attr = mode << 16
            bundle.writestr(item, data)
    return path


class UnpackTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.destination = self.folder / "installed" / "x"

    def assert_refused(self, archive: Path, words: str, **limits):
        with self.assertRaises(environment.UnpackError) as caught:
            environment.unpack(archive, sha(archive), self.destination, **limits)
        self.assertIn(words, str(caught.exception))
        self.assertFalse(self.destination.exists())
        leftovers = list((self.folder / "installed").iterdir()) if (self.folder / "installed").exists() else []
        self.assertEqual(leftovers, [], "a refused archive leaves nothing behind")

    def test_a_good_archive_is_unpacked_with_its_commands_runnable(self):
        archive = tar_archive(self.folder, [info("tool-1.0", tarfile.DIRTYPE, 0o755),
                                            (info("tool-1.0/bin/tool", mode=0o755), b"#!/bin/sh\necho 1.0\n"),
                                            (info("tool-1.0/README", mode=0o644), b"read me"),
                                            info("tool-1.0/bin/alias", tarfile.SYMTYPE, link="tool")])
        self.assertEqual(environment.unpack(archive, sha(archive), self.destination), self.destination)
        self.assertTrue(os.access(self.destination / "tool-1.0/bin/tool", os.X_OK))
        self.assertFalse(os.access(self.destination / "tool-1.0/README", os.X_OK))
        self.assertEqual(os.readlink(self.destination / "tool-1.0/bin/alias"), "tool")

    def test_tar_xz_and_zip_are_read(self):
        archive = tar_archive(self.folder, [(info("bin/tool", mode=0o755), b"x")], mode="w:xz", name="a.tar.xz")
        environment.unpack(archive, sha(archive), self.destination)
        self.assertTrue((self.destination / "bin/tool").is_file())
        other = self.folder / "installed" / "y"
        archive = zip_archive(self.folder, [("bin/tool", stat.S_IFREG | 0o755, b"x")])
        environment.unpack(archive, sha(archive), other)
        self.assertTrue(os.access(other / "bin/tool", os.X_OK))

    def test_a_wrong_sha256_unpacks_nothing(self):
        archive = tar_archive(self.folder, [(info("bin/tool"), b"x")])
        with self.assertRaises(environment.UnpackError) as caught:
            environment.unpack(archive, "0" * 64, self.destination)
        self.assertIn("not the pinned", str(caught.exception))
        self.assertFalse(self.destination.exists())

    def test_another_kind_of_file_is_refused(self):
        archive = self.folder / "a.tar.gz"
        archive.write_bytes(b"#!/bin/sh\necho not an archive\n")
        self.assert_refused(archive, "not a .tar.gz")

    def test_paths_that_lead_outside_are_refused(self):
        for name in ("../evil", "bin/../../evil", "/etc/evil"):
            with self.subTest(name=name):
                self.assert_refused(tar_archive(self.folder, [(info(name), b"x")]), "outside" if ".." in name else "absolute")
        self.assert_refused(zip_archive(self.folder, [("../evil", stat.S_IFREG | 0o644, b"x")]), "outside")

    def test_links_that_point_outside_are_refused(self):
        for target in ("../../etc/passwd", "/etc/passwd", "a/../../x"):
            with self.subTest(target=target):
                self.assert_refused(tar_archive(self.folder, [info("link", tarfile.SYMTYPE, link=target)]), "outside")
        self.assert_refused(zip_archive(self.folder, [("link", stat.S_IFLNK | 0o777, b"../../etc/passwd")]), "outside")

    def test_a_file_written_through_an_earlier_link_is_refused(self):
        # x/y/z points at the top (inside, read lexically), so x/y/z/../w would land above the folder on disk.
        archive = tar_archive(self.folder, [info("x/y", tarfile.DIRTYPE, 0o755),
                                            info("x/y/z", tarfile.SYMTYPE, link="../.."),
                                            (info("x/y/z/w"), b"x")])
        self.assert_refused(archive, "through the link")

    def test_hard_links_to_anything_but_an_earlier_file_are_refused(self):
        self.assert_refused(tar_archive(self.folder, [info("h", tarfile.LNKTYPE, link="/etc/passwd")]), "absolute")
        self.assert_refused(tar_archive(self.folder, [info("h", tarfile.LNKTYPE, link="missing")]), "hard link")

    def test_a_hard_link_to_an_earlier_file_is_a_copy(self):
        archive = tar_archive(self.folder, [(info("bin/tool", mode=0o755), b"x"), info("bin/same", tarfile.LNKTYPE, link="bin/tool")])
        environment.unpack(archive, sha(archive), self.destination)
        self.assertEqual((self.destination / "bin/same").read_bytes(), b"x")
        self.assertNotEqual((self.destination / "bin/same").stat().st_ino, (self.destination / "bin/tool").stat().st_ino)

    def test_special_files_and_set_id_bits_are_refused(self):
        for kind in (tarfile.CHRTYPE, tarfile.BLKTYPE, tarfile.FIFOTYPE):
            with self.subTest(kind=kind):
                self.assert_refused(tar_archive(self.folder, [info("dev", kind)]), "special file")
        self.assert_refused(tar_archive(self.folder, [(info("bin/tool", mode=0o4755), b"x")]), "set-user")
        self.assert_refused(tar_archive(self.folder, [(info("bin/tool", mode=0o2755), b"x")]), "set-user")
        self.assert_refused(zip_archive(self.folder, [("bin/tool", stat.S_IFREG | 0o4755, b"x")]), "set-user")

    def test_a_folder_that_cannot_hold_the_install_is_an_unpack_error(self):
        archive = tar_archive(self.folder, [(info("a/b"), b"x")])
        (self.folder / "installed").write_text("a file where the folder goes")
        with self.assertRaises(environment.UnpackError):
            environment.unpack(archive, sha(archive), self.destination)

    def test_a_set_group_bit_on_a_folder_is_dropped_not_applied(self):
        # As in Temurin's JDK archive, whose folders carry it from the machine that built them.
        archive = tar_archive(self.folder, [info("jdk", tarfile.DIRTYPE, 0o2755), (info("jdk/bin/java", mode=0o755), b"x")])
        environment.unpack(archive, sha(archive), self.destination)
        self.assertEqual(stat.S_IMODE((self.destination / "jdk").stat().st_mode), 0o755)

    def test_too_large_or_too_many_is_refused(self):
        self.assert_refused(tar_archive(self.folder, [(info("big"), b"x" * 2000)]), "more than the cap", max_bytes=1000)
        self.assert_refused(tar_archive(self.folder, [(info("a"), b"x" * 600), (info("b"), b"x" * 600)]),
                            "more than the cap", max_bytes=1000)
        self.assert_refused(zip_archive(self.folder, [("big", stat.S_IFREG | 0o644, b"x" * 2000)]), "more than the cap",
                            max_bytes=1000)
        self.assert_refused(tar_archive(self.folder, [(info(f"f{n}"), b"") for n in range(5)]), "entries", max_entries=4)

    def test_a_zip_entry_larger_than_its_header_says_is_refused(self):
        archive = zip_archive(self.folder, [("big", stat.S_IFREG | 0o644, b"x" * 5000)])
        data = bytearray(archive.read_bytes())
        # Lower the sizes the central directory and the local header give, so that only the bytes read can tell.
        with zipfile.ZipFile(archive) as bundle:
            member = bundle.infolist()[0]
        real = (5000).to_bytes(4, "little")
        data = data.replace(real, (10).to_bytes(4, "little"))
        archive.write_bytes(bytes(data))
        with self.assertRaises(environment.UnpackError):
            environment.unpack(archive, sha(archive), self.destination, max_bytes=1000)
        self.assertFalse(self.destination.exists())
        self.assertTrue(member.file_size == 5000)

    def test_a_corrupt_stream_an_encrypted_member_and_a_link_loop_are_refusals(self):
        archive = tar_archive(self.folder, [(info("bin/tool"), os.urandom(50000))])
        archive.write_bytes(archive.read_bytes()[:len(archive.read_bytes()) // 2])  # a stream cut in the middle
        self.assert_refused(archive, "cannot unpack")
        path = self.folder / "a.zip"
        with zipfile.ZipFile(path, "w") as bundle:
            item = zipfile.ZipInfo("bin/tool")
            item.external_attr = (stat.S_IFREG | 0o755) << 16
            bundle.writestr(item, b"x")
        data = bytearray(path.read_bytes())  # mark the member encrypted, in its local header and the central directory
        data[6] |= 0x1
        central = data.index(b"PK\x01\x02")
        data[central + 8] |= 0x1
        path.write_bytes(bytes(data))
        self.assert_refused(path, "cannot unpack")
        loop = tar_archive(self.folder, [info("a", tarfile.SYMTYPE, link="b"), info("b", tarfile.SYMTYPE, link="a")])
        self.assert_refused(loop, "leads nowhere, or in a loop")
        self.assert_refused(tar_archive(self.folder, [info("a", tarfile.SYMTYPE, link="missing")]), "leads nowhere")

    def test_no_folder_or_file_can_be_written_by_others_whatever_the_umask(self):
        archive = tar_archive(self.folder, [info("d", tarfile.DIRTYPE, 0o777), (info("d/sub/tool", mode=0o777), b"x"),
                                            (info("d/data", mode=0o666), b"y")])
        old = os.umask(0)
        try:
            environment.unpack(archive, sha(archive), self.destination)
        finally:
            os.umask(old)
        for path in [self.destination, self.destination / "d", self.destination / "d/sub"]:
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o755, path)
        self.assertEqual(stat.S_IMODE((self.destination / "d/sub/tool").stat().st_mode), 0o755)
        self.assertEqual(stat.S_IMODE((self.destination / "d/data").stat().st_mode), 0o644)

    def test_an_installed_folder_that_is_a_link_is_refused(self):
        target = self.folder / "elsewhere"
        target.mkdir()
        self.destination.parent.mkdir(parents=True)
        os.symlink(target, self.destination)
        archive = tar_archive(self.folder, [(info("bin/tool"), b"x")])
        with self.assertRaises(environment.UnpackError):
            environment.unpack(archive, sha(archive), self.destination)

    def test_a_leftover_of_a_killed_run_is_removed_after_a_day(self):
        self.destination.parent.mkdir(parents=True)
        old = self.destination.parent / f".{self.destination.name}.abc"
        old.mkdir()
        os.utime(old, (0, 0))
        recent = self.destination.parent / f".{self.destination.name}.def"
        recent.mkdir()
        archive = tar_archive(self.folder, [(info("bin/tool"), b"x")])
        environment.unpack(archive, sha(archive), self.destination)
        self.assertFalse(old.exists())
        self.assertTrue(recent.exists())

    def test_links_that_resolve_outside_only_together_are_refused(self):
        # Each link reads inside on its own; together, d/l2 leads above the folder. The final walk is what catches it.
        archive = tar_archive(self.folder, [info("l1", tarfile.SYMTYPE, link="."), info("d", tarfile.DIRTYPE, 0o755),
                                            info("d/l2", tarfile.SYMTYPE, link="../l1/..")])
        self.assert_refused(archive, "outside")

    def test_duplicate_entries_are_refused(self):
        self.assert_refused(tar_archive(self.folder, [(info("a"), b"1"), (info("a"), b"2")]), "cannot unpack")

    def test_an_installed_folder_is_kept_as_it_is(self):
        self.destination.mkdir(parents=True)
        (self.destination / "marker").write_text("kept")
        archive = tar_archive(self.folder, [(info("bin/tool"), b"x")])
        environment.unpack(archive, sha(archive), self.destination)
        self.assertEqual((self.destination / "marker").read_text(), "kept")


GOOD_PIN = {"url": "https://example.org/tool-1.0-linux-x64.tar.gz", "sha256": "a" * 64, "folder": "tool-1.0/bin"}


def archive_item(**changes) -> dict:
    item = {"name": "tool", "version": "1.0", "version_command": ["tool", "--version"], "publisher": "example.org",
            "commands": ["tool"],
            "platforms": {"linux_x64": dict(GOOD_PIN)}}
    item.update(changes)
    return item


class FieldsTest(unittest.TestCase):
    def problems(self, value) -> list[str]:
        return environment.environment_problems("profile p", value)

    def test_a_good_environment_passes(self):
        value = {"archives": [archive_item(release_data="https://example.org/releases.json")],
                 "installed": [{"name": "other", "version": "2.0", "commands": ["other"], "version_command": ["other", "-v"]}], "locked": ["lint"]}
        self.assertEqual(self.problems(value), [])
        self.assertEqual(sorted(environment.provided(value)), ["lint", "other", "tool"])

    def test_an_archive_may_not_provide_a_command_keyturn_runs(self):
        for command in ("git", "python3", "Python3.13", "curl", "sh", "gh"):
            with self.subTest(command=command):
                item = archive_item(commands=["tool", command])
                value = {"archives": [item], "installed": [], "locked": []}
                self.assertEqual(self.problems(value), [])  # the field itself is right: a base from before still reads
                problems = environment.reserved_problems("profile p", value)
                self.assertTrue(any(f"tool provides {command}, a command keyturn's own scripts run" in p for p in problems),
                                problems)
                self.assertTrue(any("environment.installed" in p for p in problems))
        # Left to a person, the same command is allowed: keyturn does not put it on PATH.
        installed = [{"name": "python", "version": "3.13", "commands": ["python3"], "version_command": ["python3", "-V"]}]
        self.assertEqual(environment.reserved_problems("profile p", {"archives": [archive_item()], "installed": installed,
                                                                     "locked": []}), [])

    def test_a_folder_of_commands_is_read_for_names_keyturn_runs(self):
        folder = Path(tempfile.mkdtemp())
        for name in ("tool", "Git", "python3.12", "git-lfs", "ssh"):
            (folder / name).write_text("")
        problems = environment.reserved_files_problems("tool 1.0", folder)
        self.assertEqual(len(problems), 4, problems)
        self.assertTrue(problems[0].startswith("tool 1.0: its folder of commands holds Git"))
        self.assertEqual(environment.reserved_files_problems("tool 1.0", folder / "missing"), [])
        (folder / "a-file").write_text("")
        unreadable = environment.reserved_files_problems("tool 1.0", folder / "a-file")
        self.assertTrue(unreadable and "cannot be listed" in unreadable[0], unreadable)  # never put on PATH unread

    def test_bad_pins_are_named(self):
        cases = {
            "url: must be an https URL": {"url": "http://example.org/a.tar.gz"},
            "url: must name a .tar.gz": {"url": "https://example.org/installer.pkg"},
            "sha256": {"sha256": "ABC"},
            "folder: must be a folder inside": {"folder": "../bin"},
            "folder: must be a folder inside ": {"folder": "tools:bin"},  # two PATH entries
        }
        for words, change in cases.items():
            with self.subTest(words=words):
                item = archive_item(platforms={"linux_x64": {**GOOD_PIN, **change}})
                self.assertTrue(any(words in p for p in self.problems({"archives": [item], "installed": [], "locked": []})))
        item = archive_item(platforms={"windows_x64": dict(GOOD_PIN)})
        self.assertTrue(any("not a platform" in p for p in self.problems({"archives": [item], "installed": [], "locked": []})))
        item = archive_item(commands=["bin/tool"])
        self.assertTrue(any("commands" in p for p in self.problems({"archives": [item], "installed": [], "locked": []})))

    def test_versions_and_version_commands(self):
        for version in ("v1.2.3", "go1.23.4", "1.2 beta", "26."):
            with self.subTest(version=version):
                item = archive_item(version=version)
                self.assertTrue(any("version:" in p for p in self.problems({"archives": [item], "installed": [], "locked": []})))
        item = archive_item(version_command=["other", "--version"])
        self.assertTrue(any("must start with one of the item's commands" in p
                            for p in self.problems({"archives": [item], "installed": [], "locked": []})))
        self.assertEqual(self.problems({"archives": [archive_item(version="1.2.3-rc.1")], "installed": [], "locked": []}), [])
        self.assertEqual(self.problems({"archives": [archive_item(version="26")], "installed": [], "locked": []}), [])

    def test_a_command_is_accounted_for_once(self):
        value = {"archives": [archive_item()], "installed": [], "locked": ["tool"]}
        self.assertTrue(any("both locked and provided" in p for p in self.problems(value)))

    def test_the_three_lists_are_required(self):
        self.assertTrue(self.problems({"archives": []}))
        self.assertTrue(self.problems([]))

    def test_hosts(self):
        self.assertEqual(environment.hosts_problems("p", [{"host": "registry.example.org", "for": "packages"}]), [])
        for bad in ([{"host": "Registry.example.org", "for": "x"}], [{"host": "example.org"}], [{"host": "10.0.0.1", "for": "x"}],
                    [{"host": "https://example.org", "for": "x"}], "example.org",
                    [{"host": "a.example.org", "for": "x"}, {"host": "a.example.org", "for": "y"}]):
            with self.subTest(bad=bad):
                self.assertTrue(environment.hosts_problems("p", bad))

    def test_source_host(self):
        self.assertEqual(environment.source_host("https://Registry.example.org/pkg/-/pkg-1.0.tgz"), "registry.example.org")
        self.assertEqual(environment.source_host("https://registry.example.org:443/a"), "registry.example.org")
        for line in ("http://registry.example.org/a", "git+ssh://git@example.org/a", "file:../a", "a",
                     "https://registry.example.org:8443/a", "https://registry.example.org/a b", "https://x.example.org/a#f",
                     "https://user@registry.example.org/a"):
            self.assertIsNone(environment.source_host(line))


if __name__ == "__main__":
    unittest.main()
