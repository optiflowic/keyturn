"""Tests for environment_pins.py, with a temporary project and the network stood in. No test downloads anything."""

from __future__ import annotations

import datetime
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_settings  # noqa: E402
import environment_pins  # noqa: E402
import start_session  # noqa: E402

GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
NOW = datetime.datetime(2027, 1, 2, tzinfo=datetime.timezone.utc)
URL = "https://nodejs.org/dist/v26.15.1/node-v26.15.1-darwin-arm64.tar.xz"


def node_item(sha: str, url: str = URL, publisher: str = "nodejs.org") -> dict:
    return {"name": "node", "version": "26.15.1", "version_command": ["node", "--version"], "publisher": publisher,
            "commands": ["node", "npm"], "platforms": {"darwin_arm64": {"url": url, "sha256": sha,
                                                                        "folder": "node-v26.15.1-darwin-arm64/bin"}}}


class StandIn(environment_pins.Fetcher):
    """The network: a text for each URL, a date for each, and the bytes of each download."""

    def __init__(self, texts=None, dates=None, files=None):
        self.texts, self.dates, self.files = texts or {}, dates or {}, files or {}
        self.downloads: list[str] = []

    def text(self, url):
        return self.texts.get(url)

    def last_modified(self, url):
        return self.dates.get(url)

    def download(self, url, destination):
        self.downloads.append(url)
        if url not in self.files:
            return False
        Path(destination).write_bytes(self.files[url])
        return True


def archive_bytes() -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, data in (("node-v26.15.1-darwin-arm64/bin/node", b"#!/bin/sh\necho v26.15.1\n"),):
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), 0o755
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


class EnvironmentPinsTest(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.temp, ignore_errors=True)
        self.root, self.home = self.temp / "project", self.temp / "home"
        self.root.mkdir()
        self.home.mkdir()
        patches = [mock.patch.dict(os.environ, GIT_ENV), mock.patch.object(Path, "home", return_value=self.home)]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        self.git("init", "-q", "-b", "main")
        self.archive = archive_bytes()
        self.sha = hashlib.sha256(self.archive).hexdigest()

    def git(self, *args: str) -> str:
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")} | GIT_ENV
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True, text=True,
                              env=env).stdout.strip()

    def default_branch(self) -> None:
        """origin/HEAD, as deliver requires (its step 2), at the current commit."""
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")

    def commit(self, profile: dict | None, message: str = "conventions") -> str:
        (self.root / "keyturn").mkdir(exist_ok=True)
        (self.root / "keyturn" / "config.json").write_text(json.dumps({"parts": [{"path": "app", "profile": "app"}]}))
        if profile is not None:
            folder = self.root / "keyturn" / "internal" / "profiles" / "app"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "profile.json").write_text(json.dumps(profile))
        self.git("add", "-A")
        self.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def profile(self, item: dict | None = None, hosts: list | None = None) -> dict:
        return {"environment": {"archives": [item or node_item(self.sha)], "installed": [], "locked": []},
                "hosts": hosts if hosts is not None else [{"host": "registry.npmjs.org", "for": "npm packages"},
                                                           {"host": "nodejs.org", "for": "the Node.js archive"}]}

    def published(self, sha: str | None = None, date: datetime.datetime | None = None) -> StandIn:
        return StandIn(texts={"https://nodejs.org/dist/v26.15.1/SHASUMS256.txt":
                              f"{sha or self.sha}  node-v26.15.1-darwin-arm64.tar.xz\n"},
                       dates={URL: date or datetime.datetime(2026, 12, 1, tzinfo=datetime.timezone.utc)},
                       files={URL: self.archive})

    def listing(self, items: list, language: str = "ja") -> list[str]:
        lines: list[str] = []
        with mock.patch.dict(os.environ, {"LC_ALL": f"{language}_JP.UTF-8" if language == "ja" else "C"}):
            for number, item in enumerate(items, start=1):
                environment_pins.show_item(item, number, len(items), start_session.say, lines.append)
        return lines

    def review(self, sandbox: dict, answers: list, fetch: StandIn, ask_again: bool = False) -> list[str]:
        """Run review with these answers; returns the questions it asked."""
        asked: list[str] = []

        def ask(question):
            asked.append(question)
            return answers.pop(0)

        environment_pins.review(self.root, "key", sandbox, ask_again, ask, lambda change: change(sandbox),
                                lambda _: None, start_session.say, fetch, NOW, "darwin_arm64")
        return asked

    def items(self, fetch: StandIn) -> list:
        return environment_pins.build_items(self.root, "key", "darwin_arm64", fetch, NOW, self.temp)

    def statuses(self, item) -> dict:
        return {check.name: check.status for check in item.checks}

    # --- The source, the waiting period, the hash, the host ---

    def test_an_archive_that_passes_every_check_can_be_approved(self):
        self.commit(self.profile())
        archive, npm, node_host = self.items(self.published())
        self.assertEqual(set(self.statuses(archive).values()), {"ok"})
        self.assertEqual(archive.blocked(), [])
        self.assertEqual(self.statuses(npm), {"host": "not_checked"})
        self.assertEqual(self.statuses(node_host), {"host": "ok"})
        self.assertEqual(npm.blocked(), [])

    def test_a_host_of_a_blocked_archive_is_not_vouched_for(self):
        self.commit(self.profile(node_item(self.sha, publisher="example.org"),
                                 hosts=[{"host": "nodejs.org", "for": "the archive"}]))
        host = self.items(self.published())[1]
        self.assertEqual(self.statuses(host), {"host": "not_checked"})

    def test_every_platform_s_url_is_shown_and_its_date_checked(self):
        item = node_item(self.sha)
        linux = URL.replace("darwin-arm64.tar.xz", "linux-x64.tar.xz")
        item["platforms"]["linux_x64"] = {"url": linux, "sha256": self.sha, "folder": "bin"}
        self.commit(self.profile(item, hosts=[]))
        fetch = self.published()
        fetch.texts["https://nodejs.org/dist/v26.15.1/SHASUMS256.txt"] += f"{self.sha}  node-v26.15.1-linux-x64.tar.xz\n"
        fetch.dates[linux] = NOW - datetime.timedelta(days=1)
        archive = self.items(fetch)[0]
        self.assertIn(linux, "\n".join(self.listing([archive])))
        self.assertEqual(self.statuses(archive)["waiting"], "problem")

    def test_a_source_not_under_the_publisher_cannot_be_approved(self):
        for url, publisher in (("https://nodejs.org.example.com/node.tar.xz", "nodejs.org"),
                               ("https://github.com/someone/node/releases/download/v1/node.tar.gz", "github.com/nodejs/node"),
                               ("https://github.com/nodejs/node/releases/download/v1/node.tar.gz", "github.com")):
            self.assertFalse(environment_pins.under_publisher(url, publisher), url)
        self.assertTrue(environment_pins.under_publisher("https://dl.nodejs.org/a.tar.xz", "nodejs.org"))
        for url, publisher in (("https://github.com/nodejs/node/../../evil/t/releases/download/v1/x.tar.gz", "github.com/nodejs/node"),
                               ("https://github.com/nodejs/node/%2e%2e/evil/x.tar.gz", "github.com/nodejs/node"),
                               ("https://evil.com/x.tar.gz", "com"),
                               ("https://github.com/adoptium/x/releases/download/v1/a.tar.gz", "github.com/adoptium"),
                               ("https://raw.githubusercontent.com/evil/x/a.tar.gz", "githubusercontent.com"),
                               ("https://evil.storage.googleapis.com/a.tar.gz", "storage.googleapis.com")):
            self.assertFalse(environment_pins.under_publisher(url, publisher), url)
        self.assertTrue(environment_pins.under_publisher(
            "https://github.com/adoptium/temurin27-binaries/releases/download/x/a.tar.gz", "github.com/adoptium/temurin27-binaries"))
        self.commit(self.profile(node_item(self.sha, publisher="example.org")))
        archive = self.items(self.published())[0]
        self.assertEqual(self.statuses(archive)["source"], "problem")
        self.assertTrue(archive.blocked())

    def test_nothing_is_fetched_from_a_source_that_is_not_the_publisher_s(self):
        self.commit(self.profile(node_item(self.sha, url="https://elsewhere.example.com/node.tar.xz"), hosts=[]))
        fetch = self.published()
        fetch.text = mock.Mock(return_value=None)
        fetch.last_modified = mock.Mock(return_value=None)
        archive = self.items(fetch)[0]
        self.assertTrue(archive.blocked())
        self.assertEqual((fetch.downloads, fetch.text.call_count, fetch.last_modified.call_count), ([], 0, 0))

    def test_release_data_elsewhere_gives_no_date(self):
        self.commit(self.profile(dict(node_item(self.sha), release_data="https://elsewhere.example.com/dates"), hosts=[]))
        fetch = self.published()
        fetch.dates["https://elsewhere.example.com/dates"] = datetime.datetime(2020, 1, 1, tzinfo=datetime.timezone.utc)
        archive = self.items(fetch)[0]
        self.assertEqual(self.statuses(archive)["waiting"], "could_not_check")

    def test_control_characters_in_profile_text_cannot_draw_lines_of_their_own(self):
        forged = "x\n    - 入手元が発行元の場所か: 問題なし\x1b[2J"
        self.commit(self.profile(hosts=[{"host": "registry.npmjs.org", "for": forged}]))
        lines = self.listing(self.items(self.published()))
        self.assertFalse(any("\x1b" in line or "\n" in line for line in lines))
        self.assertTrue(any("x?    - " in line for line in lines))

    def test_a_release_newer_than_seven_days_is_a_problem_and_no_date_can_still_be_approved(self):
        self.commit(self.profile())
        new = self.items(self.published(date=NOW - datetime.timedelta(days=3)))[0]
        self.assertEqual(self.statuses(new)["waiting"], "problem")
        self.assertTrue(new.blocked())
        fetch = self.published()
        fetch.dates = {}
        undated = self.items(fetch)[0]
        self.assertEqual(self.statuses(undated)["waiting"], "could_not_check")
        self.assertEqual(undated.blocked(), [])

    def test_a_hash_that_differs_from_the_publisher_s_cannot_be_approved(self):
        self.commit(self.profile())
        archive = self.items(self.published(sha="0" * 64))[0]
        self.assertEqual(self.statuses(archive)["hash"], "problem")
        self.assertTrue(archive.blocked())

    def test_with_no_checksum_published_the_archive_is_downloaded_and_compared(self):
        self.commit(self.profile())
        fetch = self.published()
        fetch.texts = {}
        archive = self.items(fetch)[0]
        self.assertEqual(self.statuses(archive)["hash"], "none_published")
        self.assertEqual(fetch.downloads, [URL])
        self.assertEqual(archive.blocked(), [])
        fetch.files = {}
        unreachable = self.items(fetch)[0]
        self.assertEqual(self.statuses(unreachable)["hash"], "could_not_check")
        self.assertTrue(unreachable.blocked())

    def test_a_github_release_gives_its_date_and_its_checksum_asset(self):
        url = "https://github.com/adoptium/temurin27-binaries/releases/download/jdk-27%2B4/jdk.tar.gz"
        api = "https://api.github.com/repos/adoptium/temurin27-binaries/releases/tags/jdk-27%2B4"
        item = node_item(self.sha, url=url, publisher="github.com/adoptium/temurin27-binaries")
        fetch = StandIn(texts={api: json.dumps({"published_at": "2026-11-17T10:00:00Z", "assets": [
            {"name": "jdk.tar.gz.sha256.txt", "browser_download_url": url + ".sha256.txt"}]}),
            url + ".sha256.txt": f"{self.sha}  jdk.tar.gz\n"})
        self.commit(self.profile(item, hosts=[]))
        archive = self.items(fetch)[0]
        self.assertEqual(set(self.statuses(archive).values()), {"ok"}, archive.checks)
        self.assertEqual(str(archive.checks[1].values["date"]), "2026-11-17")

    def test_no_pin_for_this_machine_cannot_be_approved(self):
        self.commit(self.profile(hosts=[]))
        archive = environment_pins.build_items(self.root, "key", "linux_x64", self.published(), NOW, self.temp)[0]
        self.assertEqual(self.statuses(archive)["platform"], "problem")

    # --- Where it is read ---

    def test_the_profile_is_read_at_the_newest_conventions_commit_not_at_head(self):
        conventions = self.commit(self.profile(hosts=[]))
        self.default_branch()
        self.git("switch", "-q", "-c", "task/t1")
        state = self.root / "keyturn" / "internal" / "state"
        state.mkdir(parents=True)
        (state / "t1.md").write_text(f"# t1\n\n## Commits\n\n- `{conventions[:12]}`: conventions, round 1\n\n## History\n")
        self.commit(self.profile(node_item(self.sha, publisher="example.org"), hosts=[]), "a later role changes it")
        self.assertEqual(check_settings.reference_commit(self.root), conventions)
        # Listed in another order, the newest by ancestry is still read.
        newer = self.commit(self.profile(hosts=[]), "conventions, round 2")
        (state / "t1.md").write_text(f"# t1\n\n## Commits\n\n- `{newer[:12]}`: conventions, round 2\n"
                                     f"- `{conventions[:12]}`: conventions, round 1\n\n## History\n")
        self.commit(None, "state")
        self.assertEqual(check_settings.reference_commit(self.root), newer)
        self.assertEqual(environment_pins.pinned_items(self.root)[0][1]["publisher"], "nodejs.org")

    def test_off_a_task_with_no_conventions_commit_the_branch_point_is_read(self):
        base = self.commit(None, "no profile")
        self.default_branch()
        self.git("switch", "-q", "-c", "task/t2")
        self.commit(self.profile(hosts=[]), "conventions, not recorded yet")
        self.assertEqual(check_settings.reference_commit(self.root), base)
        self.assertEqual(environment_pins.pinned_items(self.root), [])

    def test_two_items_that_provide_the_same_command_are_found(self):
        # Across parts: one profile's own duplicates are the gate's error already.
        item = node_item(self.sha)
        other = dict(item, version="26.15.0")
        self.assertEqual(environment_pins.conflicts([("web", item), ("api", other)]), ["node", "npm"])
        self.assertEqual(environment_pins.conflicts([("web", item), ("api", dict(item))]), [])

    # --- The list, the answers, the install, PATH ---

    def test_the_list_is_short_and_in_the_person_s_language(self):
        self.commit(self.profile())
        text = "\n".join(self.listing(self.items(self.published())))
        for words in ("node 26.15.1 を入れる", "入手元: nodejs.org（発行元の名前: nodejs.org）", "使い道: パート app",
                      "結果: 問題なし", URL, "AI が調べたもの", "npm packages", "確かめられるのは名前だけです",
                      "上で入れるものの入手元です", "公開日は 2026-"):
            self.assertIn(words, text)
        self.assertNotIn("no problem", text)
        new = "\n".join(self.listing(self.items(self.published(date=NOW - datetime.timedelta(days=2))), "en"))
        for words in ("Result: problem", "published 2 day(s) ago", "cannot be approved now", URL):
            self.assertIn(words, new)
        self.assertNotIn("問題", new)
        self.assertNotIn("AI", new.split("Result: problem")[1].split("[2/")[0])  # not asked, so no note

    def test_a_project_profile_with_the_name_of_keyturn_s_is_not_read(self):
        # As the gate: a profile in both places is an error, not the project's (ADR 0131).
        self.commit(self.profile())
        folder = self.root / "keyturn" / "internal" / "profiles" / "go"
        folder.mkdir(parents=True)
        (folder / "profile.json").write_text(json.dumps(self.profile()))
        self.git("add", "-A")
        self.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "go")
        with self.assertRaisesRegex(check_settings.CannotCheck, "profile go: both"):
            check_settings.profile_at(self.root, "go", self.git("rev-parse", "HEAD"))

    def test_answers_are_kept_by_the_item_s_hash_and_not_asked_again(self):
        self.commit(self.profile())
        sandbox: dict = {"hosts": {"approved": [], "declined": []}}
        self.assertEqual(len(self.review(sandbox, [True, False, True], self.published())), 3)
        key = environment_pins.item_key("key", node_item(self.sha))
        self.assertEqual(sandbox["environment"]["approved"], [key])
        self.assertEqual(sandbox["hosts"], {"approved": ["nodejs.org"], "declined": ["registry.npmjs.org"]})
        self.assertEqual(sandbox["environment"]["checked"][key],
                         {"kind": "archive", "answer": "approved", "at": "2027-01-02T00:00Z",
                          "results": {"source": "ok", "waiting": "ok", "hash": "ok"}})
        self.assertEqual(sandbox["environment"]["checked"]["registry.npmjs.org"]["results"], {"host": "not_checked"})
        # Answered: nothing is asked, checked, or fetched.
        quiet = self.published()
        quiet.text = mock.Mock(side_effect=AssertionError("fetched"))
        quiet.last_modified = mock.Mock(side_effect=AssertionError("fetched"))
        self.assertEqual(self.review(sandbox, [], quiet), [])
        self.assertEqual(quiet.downloads, [])
        # --ask-again checks and asks every one, with the answer now.
        asked = self.review(sandbox, [True, True, True], self.published(), ask_again=True)
        self.assertEqual(len(asked), 3)
        self.assertTrue(asked[0].endswith(start_session.say("now_allowed")))
        changed = node_item(self.sha, url=URL.replace("26.15.1", "26.15.2"))
        self.assertNotEqual(environment_pins.item_key("key", changed), environment_pins.item_key("key", node_item(self.sha)))
        self.assertNotEqual(environment_pins.item_key("other", node_item(self.sha)),
                            environment_pins.item_key("key", node_item(self.sha)))

    def test_a_blocked_item_is_not_asked(self):
        self.commit(self.profile(hosts=[]))
        self.assertEqual(self.review({"hosts": {"approved": [], "declined": []}}, [], self.published(sha="0" * 64)), [])

    def test_an_approval_that_fails_a_check_again_is_taken_back(self):
        self.commit(self.profile(hosts=[]))
        key = environment_pins.item_key("key", node_item(self.sha))
        sandbox: dict = {"hosts": {"approved": [], "declined": []}, "environment": {"approved": [key], "declined": []}}
        lines: list[str] = []
        recent = self.published(date=NOW - datetime.timedelta(days=2))
        environment_pins.review(self.root, "key", sandbox, True, mock.Mock(side_effect=AssertionError("asked")),
                                lambda change: change(sandbox), lines.append, start_session.say, recent, NOW,
                                "darwin_arm64")
        self.assertEqual(sandbox["environment"]["approved"], [])
        self.assertEqual(sandbox["environment"]["declined"], [])
        self.assertEqual(sandbox["environment"]["checked"][key]["answer"], "withdrawn")
        self.assertEqual(sandbox["environment"]["checked"][key]["results"]["waiting"], "problem")
        self.assertIn(start_session.say("pins_withdrawn"), lines)
        environments = self.home / ".keyturn" / "environments"
        environment_pins.install(node_item(self.sha), "darwin_arm64", self.published(), environments)
        self.assertEqual(environment_pins.session_path(self.root, "darwin_arm64", set(sandbox["environment"]["approved"]),
                                                       "key", environments), [])

    def test_an_approval_whose_check_could_not_be_done_again_is_kept(self):
        self.commit(self.profile(hosts=[]))
        key = environment_pins.item_key("key", node_item(self.sha))
        sandbox: dict = {"hosts": {"approved": [], "declined": []}, "environment": {"approved": [key], "declined": []}}
        lines: list[str] = []
        offline = StandIn()  # no checksum file, no date: the hash check, which is required, could not be done
        environment_pins.review(self.root, "key", sandbox, True, mock.Mock(side_effect=AssertionError("asked")),
                                lambda change: change(sandbox), lines.append, start_session.say, offline, NOW,
                                "darwin_arm64")
        self.assertEqual(sandbox["environment"]["approved"], [key])
        self.assertNotIn(start_session.say("pins_withdrawn"), lines)
        self.assertIn(start_session.say("pins_kept_unchecked"), lines)
        self.assertEqual(sandbox["environment"]["checked"][key]["answer"], "approved")  # the latest results, for the report
        self.assertEqual(sandbox["environment"]["checked"][key]["results"]["hash"], "could_not_check")
        environments = self.home / ".keyturn" / "environments"
        environment_pins.install(node_item(self.sha), "darwin_arm64", self.published(), environments)
        self.assertEqual(len(environment_pins.session_path(self.root, "darwin_arm64", {key}, "key", environments)), 1)

    def test_only_the_final_response_s_date_counts(self):
        fetch = environment_pins.Fetcher()
        headers = (b"HTTP/2 302\r\nlocation: https://example.org/b\r\nlast-modified: Tue, 01 Dec 2026 00:00:00 GMT\r\n\r\n"
                   b"HTTP/2 200\r\ncontent-length: 3\r\n\r\n")
        with mock.patch.object(fetch, "_curl", return_value=subprocess.CompletedProcess([], 0, headers, b"")):
            self.assertIsNone(fetch.last_modified("https://example.org/a"))
        dated = headers + b"last-modified: Wed, 02 Dec 2026 00:00:00 GMT\r\n"
        with mock.patch.object(fetch, "_curl", return_value=subprocess.CompletedProcess([], 0, dated, b"")):
            self.assertEqual(fetch.last_modified("https://example.org/a"),
                             datetime.datetime(2026, 12, 2, tzinfo=datetime.timezone.utc))

    def test_only_the_unanswered_item_is_checked(self):
        self.commit(self.profile())
        key = environment_pins.item_key("key", node_item(self.sha))
        sandbox = {"hosts": {"approved": [], "declined": []}, "environment": {"approved": [key], "declined": []}}
        quiet = self.published()
        quiet.text = mock.Mock(side_effect=AssertionError("fetched"))
        quiet.last_modified = mock.Mock(side_effect=AssertionError("fetched"))
        asked = self.review(sandbox, [True, True], quiet)
        self.assertEqual(len(asked), 2)  # the two hosts; the approved archive still vouches for nodejs.org
        self.assertEqual(sandbox["environment"]["checked"]["nodejs.org"]["results"], {"host": "ok"})

    def test_an_approved_archive_is_installed_and_its_folder_goes_on_path(self):
        self.commit(self.profile(hosts=[]))
        item = node_item(self.sha)
        environments = self.home / ".keyturn" / "environments"
        folder, new = environment_pins.install(item, "darwin_arm64", self.published(), environments)
        self.assertTrue(new)
        self.assertTrue((folder / "node-v26.15.1-darwin-arm64" / "bin" / "node").is_file())
        key = environment_pins.item_key("key", item)
        self.assertEqual(environment_pins.session_path(self.root, "darwin_arm64", {key}, "key", environments),
                         [str(folder / "node-v26.15.1-darwin-arm64" / "bin")])
        self.assertEqual(environment_pins.session_path(self.root, "darwin_arm64", set(), "key", environments), [])
        fetch = self.published()
        self.assertEqual(environment_pins.install(item, "darwin_arm64", fetch, environments), (folder, False))
        self.assertEqual(fetch.downloads, [], "an installed archive is not downloaded again")

    def test_an_archive_whose_bytes_differ_from_the_pin_is_not_installed(self):
        item = node_item("1" * 64)
        with self.assertRaises(environment_pins.pinned_environment.UnpackError):
            environment_pins.install(item, "darwin_arm64", self.published(), self.home / "environments")
        self.assertFalse((self.home / "environments" / ("1" * 64)).exists())

    def test_the_notes_for_the_delivery_report(self):
        profile = self.profile()
        profile["environment"]["installed"] = [{"name": "tool", "version": "2", "version_command": ["tool", "-v"],
                                                "commands": ["tool"]}]
        self.commit(profile)
        project = check_settings.project_key(self.root)
        key = environment_pins.item_key(project, node_item(self.sha))
        sandbox = self.home / ".keyturn" / "sandbox" / f"{project}.json"
        sandbox.parent.mkdir(parents=True)
        sandbox.write_text(json.dumps({
            "hosts": {"approved": ["nodejs.org", "registry.npmjs.org"], "declined": []},
            "environment": {"approved": [key], "declined": [], "checked": {
                key: {"kind": "archive", "answer": "approved", "results": {"source": "ok", "waiting": "could_not_check",
                                                                            "hash": "none_published"}},
                "nodejs.org": {"kind": "host", "answer": "approved", "results": {"host": "ok"}},
                "registry.npmjs.org": {"kind": "host", "answer": "approved", "results": {"host": "not_checked"}}}}}))
        self.assertEqual(environment_pins.report_notes(self.root, self.home), [
            "environment note: node 26.15.1 was approved without every check passing (hash: none_published, "
            "waiting: could_not_check)",
            "environment note: host registry.npmjs.org (npm packages, profile app) was approved without every check "
            "passing (host: not_checked)",
            "environment note: tool 2 (profile app) is installed by a person: only the version it says is checked, not "
            "where it came from or its contents"])

    def test_a_note_says_when_the_approvals_cannot_be_read(self):
        self.commit(self.profile())
        sandbox = self.home / ".keyturn" / "sandbox" / f"{check_settings.project_key(self.root)}.json"
        sandbox.parent.mkdir(parents=True)
        sandbox.write_text("{not json")
        notes = environment_pins.report_notes(self.root, self.home)
        self.assertEqual(len(notes), 1)
        self.assertTrue(notes[0].startswith("environment note: cannot read the approvals or the profiles ("), notes[0])

    def test_the_report_line_for_deliver(self):
        self.assertTrue(environment_pins.report(self.root, self.home, "darwin_arm64").startswith("environment: none"))
        self.commit(self.profile())
        line = environment_pins.report(self.root, self.home, "darwin_arm64")
        self.assertTrue(line.startswith("environment: pending ("), line)
        self.assertIn("node 26.15.1 is not approved", line)
        self.assertIn("host registry.npmjs.org is not answered", line)
        sandbox = self.home / ".keyturn" / "sandbox" / f"{check_settings.project_key(self.root)}.json"
        sandbox.parent.mkdir(parents=True)
        sandbox.write_text(json.dumps({"hosts": {"approved": ["nodejs.org"], "declined": ["registry.npmjs.org"]}}))
        (self.home / ".keyturn" / "environments" / self.sha).mkdir(parents=True)
        self.assertIn("node 26.15.1 is not approved",
                      environment_pins.report(self.root, self.home, "darwin_arm64", self.home / ".keyturn" / "environments"))
        key = environment_pins.item_key(check_settings.project_key(self.root), node_item(self.sha))
        sandbox.write_text(json.dumps({"hosts": {"approved": ["nodejs.org"], "declined": ["registry.npmjs.org"]},
                                       "environment": {"approved": [key], "declined": []}}))
        folder = self.home / ".keyturn" / "environments" / self.sha / "node-v26.15.1-darwin-arm64" / "bin"
        folder.mkdir(parents=True)
        other = self.temp / "version-manager"
        other.mkdir()
        for place in (folder, other):
            for command in ("node", "npm"):
                (place / command).write_text("#!/bin/sh\n")
                (place / command).chmod(0o755)
        environments = self.home / ".keyturn" / "environments"
        # Ready only when the pinned commands are the ones this session finds first.
        line = environment_pins.report(self.root, self.home, "darwin_arm64", environments, f"{other}{os.pathsep}{folder}")
        self.assertIn("this session finds node, npm elsewhere first", line)
        self.assertEqual(environment_pins.report(self.root, self.home, "darwin_arm64", environments,
                                                 f"{folder}{os.pathsep}{other}"), "environment: ready")
        sandbox.write_text(json.dumps({"hosts": {"approved": ["nodejs.org"], "declined": ["registry.npmjs.org"]},
                                       "environment": {"approved": [], "declined": [key]}}))
        self.assertIn("--ask-again", environment_pins.report(self.root, self.home, "darwin_arm64", environments))


if __name__ == "__main__":
    unittest.main()
