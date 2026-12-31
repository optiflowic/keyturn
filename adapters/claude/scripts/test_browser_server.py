"""Tests for browser_server.py, with a temporary project and stand-ins for the registry and the tool. No test starts a
browser or sandbox-exec."""

import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from pathlib import Path
from typing import Optional
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import browser_server  # noqa: E402

GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
SPEC = json.loads((browser_server.PLUGIN / "profiles" / "react-spa" / "profile.json").read_text())["browser_server"]


def tarball(files: dict, extra: Optional[list] = None) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, text in files.items():
            data = text.encode("utf-8")
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
        for info in extra or []:
            archive.addfile(info)
    return buffer.getvalue()


def say(key: str, **values: object) -> str:
    return key + (" " + json.dumps(values, default=str, sort_keys=True) if values else "")


def alive_pid(pid: int) -> bool:
    return browser_server.alive(pid)


class BrowserServerTest(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.temp, ignore_errors=True)
        self.root = self.temp / "project"
        self.root.mkdir()
        self.git("init", "-q", "-b", "main")

    def git(self, *args: str) -> None:
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")} | GIT_ENV
        subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True, env=env)

    def commit(self, files: dict) -> None:
        for name, data in files.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(json.dumps(data), encoding="utf-8")
        self.git("add", "-A")
        self.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "files")

    def lock(self, version: str = "1.65.1", integrity: str = "sha512-AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA==") -> dict:
        return {"packages": {"node_modules/playwright-core": {"version": version, "integrity": integrity}}}

    def test_the_react_spa_profile_s_field_is_valid_and_a_bad_one_is_not(self):
        self.assertEqual(browser_server.spec_problems(SPEC), [])
        self.assertTrue(browser_server.spec_problems({**SPEC, "registry": "elsewhere"}))
        self.assertTrue(browser_server.spec_problems({**SPEC, "sources": ["http://cdn.example.com/"]}))
        self.assertIn("extra: unknown field", browser_server.spec_problems({**SPEC, "extra": 1}))
        self.assertEqual(browser_server.spec_problems([]), ["must be an object"])

    def test_the_tool_is_read_from_the_lock_file_at_head(self):
        self.commit({"keyturn/config.json": {"parts": [{"path": "web", "profile": "react-spa"}]}})
        self.assertIsNone(browser_server.wanted(self.root))  # no lock file yet
        self.commit({"web/package-lock.json": self.lock()})
        tool = browser_server.wanted(self.root)
        assert tool is not None
        self.assertEqual((tool["package"], tool["version"], tool["integrity"]), ("playwright-core", "1.65.1", "sha512-AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=="))
        (self.root / "web" / "package-lock.json").write_text(json.dumps(self.lock("9.9.9")), encoding="utf-8")
        self.assertEqual((browser_server.wanted(self.root) or {}).get("version"), "1.65.1")  # the working tree is not read
        self.commit({"keyturn/config.json": {"parts": [{"path": "web", "profile": "react-spa"},
                                                        {"path": "admin", "profile": "react-spa"}]},
                     "admin/package-lock.json": self.lock("1.66.0", "sha512-" + "B" * 86 + "==")})
        with self.assertRaises(browser_server.Problem) as caught:
            browser_server.wanted(self.root)
        self.assertEqual(caught.exception.key, "browser_versions")
        self.assertTrue(browser_server.report(self.root).startswith("browser server: none (the parts' lock files"))
        spec_path = browser_server.PLUGIN / "profiles" / "react-spa" / "profile.json"
        broken = json.loads(spec_path.read_text())
        broken["browser_server"] = {**SPEC, "registry": "elsewhere"}
        with mock.patch.object(browser_server, "PLUGIN", self.temp / "plugin"):
            (self.temp / "plugin" / "profiles" / "react-spa").mkdir(parents=True)
            (self.temp / "plugin" / "profiles" / "react-spa" / "profile.json").write_text(json.dumps(broken))
            self.assertIn("browser_server is wrong", browser_server.report(self.root))
        self.commit({"keyturn/config.json": {"parts": [{"path": "web", "profile": "react-spa"}]},
                     "web/package-lock.json": self.lock(integrity="sha512-abc\n\u001b[2Jyes")})
        self.assertIsNone(browser_server.wanted(self.root))  # a hash that could rewrite the question is not one
        self.commit({"keyturn/config.json": {"parts": [{"path": "api", "profile": "go"}]}})
        self.assertIsNone(browser_server.wanted(self.root))  # a profile without the field

    def test_the_version_and_hash_are_asked_once_and_again_when_either_changes(self):
        questions: list[str] = []
        answers = [True, False, True]

        def ask(question: str) -> bool:
            questions.append(question)
            return answers.pop(0)

        sandbox: dict = {}
        tool = {"package": "playwright-core", "version": "1.65.1", "integrity": "sha512-abc", "profile": "react-spa"}
        self.assertTrue(browser_server.approved(sandbox, tool, False, ask, say))
        self.assertTrue(browser_server.approved(sandbox, tool, False, ask, say))
        self.assertEqual(len(questions), 1)
        self.assertIn("sha512-abc", questions[0])
        self.assertFalse(browser_server.approved(sandbox, {**tool, "integrity": "sha512-new"}, False, ask, say))
        self.assertEqual(sandbox["browser_tool"]["approved"], False)
        self.assertTrue(browser_server.approved(sandbox, {**tool, "integrity": "sha512-new"}, True, ask, say))
        self.assertTrue(questions[-1].endswith("now_declined"))

    def test_install_checks_the_hash_and_unpacks_only_files_and_folders(self):
        data = tarball({"package/package.json": "{}", "package/cli.js": "x"})
        tool = {"package": "playwright-core", "version": "1.65.1", "integrity": browser_server.integrity_of(data),
                "spec": SPEC}
        urls: list[str] = []
        package = browser_server.install(self.temp / "server", tool, lambda url: urls.append(url) or data)
        self.assertEqual(urls, ["https://registry.npmjs.org/playwright-core/-/playwright-core-1.65.1.tgz"])
        self.assertEqual((package / "cli.js").read_text(), "x")
        browser_server.install(self.temp / "server", tool, lambda url: self.fail("downloaded again"))
        with self.assertRaises(browser_server.Problem) as caught:
            browser_server.install(self.temp / "other", {**tool, "integrity": "sha512-other"}, lambda url: data)
        self.assertEqual(caught.exception.key, "browser_hash")
        self.assertFalse((self.temp / "other" / "tool").exists())
        link = tarfile.TarInfo("package/link")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        for bad, key in ((tarball({"package/package.json": "{}"}, [link]), "browser_unpack"),
                         (tarball({"package/../escape": "x"}), "browser_unpack"),
                         (tarball({"package/package.json": '{"dependencies": {"x": "1"}}'}), "browser_dependencies")):
            with self.subTest(key=key), self.assertRaises(browser_server.Problem) as caught:
                browser_server.install(self.temp / "bad", {**tool, "integrity": browser_server.integrity_of(bad)},
                                       lambda url, bad=bad: bad)
            self.assertEqual(caught.exception.key, key)
        self.assertFalse((self.temp / "escape").exists())
        self.assertEqual(browser_server.tarball_url("npm", "@playwright/test", "1.0.0"),
                         "https://registry.npmjs.org/@playwright/test/-/test-1.0.0.tgz")

    def test_browsers_come_only_from_the_profile_s_sources_with_none_of_the_person_s_variables(self):
        calls: list[tuple[list, dict]] = []

        def run(command, **kwargs):
            calls.append((command, kwargs["env"]))
            out = "Download url: https://cdn.playwright.dev/builds/x.zip\n" if "--dry-run" in command else ""
            return subprocess.CompletedProcess(command, 0, out, "")

        folder, program = self.temp / "server", Path("/usr/bin/node")
        run_folder = folder / "runs" / "1"
        names = browser_server.download_browsers(folder, run_folder, folder / "tool", program, SPEC, "Darwin", run)
        self.assertEqual(names, ["chromium --only-shell"])
        self.assertEqual([command[2:] for command, _ in calls],
                         [["install", "--dry-run", "chromium", "--only-shell"], ["install", "chromium", "--only-shell"]])
        env = calls[0][1]
        self.assertEqual(env["PLAYWRIGHT_BROWSERS_PATH"], str(folder / "browsers"))
        self.assertEqual((env["HOME"], env["CFFIXED_USER_HOME"]), (str(run_folder / "home"),) * 2)
        self.assertNotIn("PLAYWRIGHT_DOWNLOAD_HOST", env)
        self.assertEqual(browser_server.download_browsers(folder, run_folder, folder, program, SPEC, "Linux", run), [])

        def stray(command, **kwargs):
            out = "Download url: https://cdn.playwright.dev/a.zip\nDownload fallback 1: https://evil.example.com/a.zip\n"
            self.assertIn("--dry-run", command)  # never installs after a stray address
            return subprocess.CompletedProcess(command, 0, out, "")

        with self.assertRaises(browser_server.Problem) as caught:
            browser_server.download_browsers(folder, run_folder, folder, program, SPEC, "Darwin", stray)
        self.assertEqual(caught.exception.values["address"], "https://evil.example.com/a.zip")

    def test_the_sandbox_profile_is_filled_in_and_hides_what_lies_outside_the_home_folder(self):
        home = self.temp / "home"
        above = browser_server.folders_above(home, [home / ".keyturn" / "browsers" / "k" / "v", self.temp / "node"])
        self.assertEqual(above, [home.resolve(), (home / ".keyturn").resolve(), (home / ".keyturn" / "browsers").resolve(),
                                 (home / ".keyturn" / "browsers" / "k").resolve()])
        profile = browser_server.sandbox_profile([Path("/etc/secret")], above)
        self.assertNotIn("@", profile)
        self.assertIn('(deny file-read* file-write* (subpath (param "HIDDEN_0")))', profile)
        self.assertIn('(allow file-read-metadata (literal (param "ABOVE_3")))', profile)
        self.assertLess(profile.index('(subpath (param "RUNTIME"))'), profile.index("HIDDEN_0"))
        self.assertLess(profile.index("HIDDEN_0"), profile.index('(subpath (param "SERVER"))'))
        self.assertLess(profile.index('(subpath (param "SERVER"))'), profile.index('(deny file-write* (subpath (param "TOOL"))'))
        self.assertEqual(browser_server.hidden_paths(home, ["~/.aws", "/etc/secret", "relative"]),
                         [home / ".aws", Path("/etc/secret")])

    def test_a_runtime_in_the_home_folder_itself_or_above_it_is_refused(self):
        home = self.temp / "home"
        for program in (home / "bin" / "node", self.temp / "node"):
            program.parent.mkdir(parents=True, exist_ok=True)
            program.write_text("#!/bin/sh\n")
            program.chmod(0o755)
            with self.subTest(program=program), mock.patch.object(browser_server.shutil, "which", return_value=str(program)):
                with self.assertRaises(browser_server.Problem) as caught:
                    browser_server.runtime_folder("node", home)
                self.assertEqual(caught.exception.key, "browser_runtime_folder")
        program = home / ".local" / "node" / "bin" / "node"
        program.parent.mkdir(parents=True)
        program.write_text("")
        with mock.patch.object(browser_server.shutil, "which", return_value=str(program)), \
                mock.patch.object(browser_server, "TEMPORARY", ()):
            self.assertEqual(browser_server.runtime_folder("node", home)[1], (home / ".local" / "node").resolve())
        with mock.patch.object(browser_server.shutil, "which", return_value=str(program)), self.assertRaises(browser_server.Problem) as caught:
            browser_server.runtime_folder("node", home)  # in a temporary folder, which sandboxed commands can write
        self.assertEqual(caught.exception.key, "browser_runtime_place")

    def test_start_waits_for_the_server_and_stopping_leaves_no_process_of_its_folder(self):
        folder = self.temp / "server"
        run = folder / "runs" / str(os.getpid())
        run.mkdir(parents=True)
        package = folder / "tool" / "fake"
        package.mkdir(parents=True)
        # A stand-in for the server: says it listens, and starts a child in a process group of its own, as a browser.
        (package / "cli.js").write_text(
            "import os, subprocess, sys, time\n"
            "subprocess.Popen(['sh', '-c', 'sleep 60; :', os.environ['TMPDIR']], start_new_session=True)\n"
            "print('Listening on ' + sys.argv[-1], flush=True)\ntime.sleep(60)\n")
        fake = self.temp / "sandbox-exec"
        fake.write_text('#!/bin/sh\nwhile [ "$1" = -f ] || [ "$1" = -D ]; do shift 2; done\nexec "$@"\n')
        fake.chmod(0o755)
        tool = {"package": "fake", "version": "1.0.0", "spec": {**SPEC, "serve": ["{port}", "/{secret}"]}}
        with mock.patch.object(browser_server, "SANDBOX_EXEC", str(fake)):
            server = browser_server.start(folder, run, package, Path(sys.executable), self.temp, tool, self.root,
                                          self.temp / "keyturn", [], self.temp / "home")
        self.addCleanup(server.stop)
        self.assertTrue(server.env["PW_TEST_CONNECT_WS_ENDPOINT"].startswith("ws://127.0.0.1:"))
        self.assertEqual(server.env["KEYTURN_BROWSER_SERVER"], "fake@1.0.0")
        time.sleep(0.3)
        self.assertTrue(browser_server.processes_with(str(run)))
        server.stop()
        self.assertEqual(browser_server.processes_with(str(run)), [])
        self.assertFalse(run.exists())

        (package / "cli.js").write_text("raise SystemExit(1)\n")
        run.mkdir(parents=True)
        with mock.patch.object(browser_server, "SANDBOX_EXEC", str(fake)), self.assertRaises(browser_server.Problem) as caught:
            browser_server.start(folder, run, package, Path(sys.executable), self.temp, tool, self.root,
                                 self.temp / "keyturn", [], self.temp / "home")
        self.assertEqual(caught.exception.key, "browser_start")
        self.assertTrue(Path(str(caught.exception.values["log"])).is_file())  # kept after the run's folder is removed
        with mock.patch.dict(os.environ, {}), mock.patch.object(browser_server.platform, "system", return_value="Linux"):
            os.environ.pop("KEYTURN_BROWSER_SERVER", None)
            self.commit({"keyturn/config.json": {"parts": [{"path": "web", "profile": "react-spa"}]},
                         "web/package-lock.json": self.lock()})
            self.assertIn("not tried yet", browser_server.report(self.root))

    def test_a_server_left_by_a_killed_script_is_stopped_and_a_running_session_s_is_not(self):
        keyturn = self.temp / "keyturn"
        dead = subprocess.Popen(["true"])
        dead.wait()
        runs = {name: keyturn / "browsers" / "key" / "tool@1.0.0" / "runs" / name for name in (str(dead.pid), str(os.getpid()))}
        sleepers = {}
        for name, run in runs.items():
            run.mkdir(parents=True)
            sleepers[name] = subprocess.Popen(["sh", "-c", "sleep 60; :", str(run)], start_new_session=True)
            self.addCleanup(sleepers[name].kill)
        near = keyturn / "browsers" / "key" / "tool@1.0.0" / "runs" / (str(dead.pid) + "0")  # runs/12 is not runs/120
        near.mkdir(parents=True)
        nearby = subprocess.Popen(["sh", "-c", "sleep 60; :", str(near / "tmp")], start_new_session=True)
        self.addCleanup(nearby.kill)
        browser_server.stop_left_over(keyturn, "key")
        time.sleep(0.2)
        self.assertIsNotNone(sleepers[str(dead.pid)].poll())
        self.assertFalse(runs[str(dead.pid)].exists())
        self.assertIsNone(sleepers[str(os.getpid())].poll())  # this process stands for a session that still runs
        if not alive_pid(int(near.name)):
            self.assertFalse(near.exists())  # its own script is gone too: stopped as its own folder

    @unittest.skipUnless(shutil.which("lsof"), "needs lsof, which gives a process's working folder")
    def test_a_recorded_server_is_signalled_only_when_its_start_time_and_folder_match(self):
        run = self.temp / "server" / "runs" / "1"
        run.mkdir(parents=True)
        other = subprocess.Popen(["sh", "-c", "sleep 60; :"], start_new_session=True, cwd=run)
        self.addCleanup(other.kill)
        time.sleep(0.2)
        for record in (f"{other.pid}\n", f"{other.pid} Mon Jan  1 00:00:00 2001\n"):  # none, or another process's
            with self.subTest(record=record), mock.patch.object(browser_server, "stop_group") as stop:
                run.mkdir(parents=True, exist_ok=True)  # an unmatched record's folder is removed
                (run / "server.pid").write_text(record)
                browser_server.stop_run(run)
                stop.assert_not_called()
        matching = self.temp / "server" / "runs" / "2"  # a folder no earlier case removed while a process ran in it
        matching.mkdir(parents=True)
        server = subprocess.Popen(["sh", "-c", "sleep 60; :"], start_new_session=True, cwd=matching)
        self.addCleanup(server.kill)
        time.sleep(0.2)
        with mock.patch.object(browser_server, "stop_group") as stop:
            (matching / "server.pid").write_text(f"{server.pid} {browser_server.start_time(server.pid)}\n")
            browser_server.stop_run(matching)
            stop.assert_called_once_with(server.pid)

    def test_the_report_compares_the_session_s_server_with_the_lock_file(self):
        self.commit({"keyturn/config.json": {"parts": [{"path": "web", "profile": "react-spa"}]},
                     "web/package-lock.json": self.lock()})
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        self.addCleanup(listener.close)
        address = f"127.0.0.1:{listener.getsockname()[1]}"
        cases = [({}, "none (the lock file names playwright-core@1.65.1)"),
                 ({"KEYTURN_BROWSER_SERVER": "playwright-core@1.64.0", "KEYTURN_BROWSER_ADDRESS": address},
                  "none (it runs playwright-core@1.64.0, and the lock file names playwright-core@1.65.1)"),
                 ({"KEYTURN_BROWSER_SERVER": "playwright-core@1.65.1", "KEYTURN_BROWSER_ADDRESS": "127.0.0.1:1"},
                  "none (playwright-core@1.65.1 does not answer at 127.0.0.1:1)"),
                 ({"KEYTURN_BROWSER_SERVER": "playwright-core@1.65.1", "KEYTURN_BROWSER_ADDRESS": address},
                  "playwright-core@1.65.1, at the lock file's version")]
        for env, expected in cases:
            with self.subTest(env=env), mock.patch.dict(os.environ, env), \
                    mock.patch.object(browser_server.platform, "system", return_value="Darwin"):
                if not env:
                    os.environ.pop("KEYTURN_BROWSER_SERVER", None)
                self.assertEqual(browser_server.report(self.root), f"browser server: {expected}")

    def test_prepare_starts_nothing_without_the_tool_on_linux_or_when_declined(self):
        notices: list[str] = []
        args = (self.root, self.temp / "keyturn", "key")
        self.assertIsNone(browser_server.prepare(*args, {}, False, lambda q: True, say, [], notices.append))
        self.assertEqual(notices, [])
        self.commit({"keyturn/config.json": {"parts": [{"path": "web", "profile": "react-spa"}]},
                     "web/package-lock.json": self.lock()})
        with mock.patch.object(browser_server.platform, "system", return_value="Linux"):
            self.assertIsNone(browser_server.prepare(*args, {}, False, lambda q: True, say, [], notices.append))
        with mock.patch.object(browser_server.platform, "system", return_value="Darwin"):
            self.assertIsNone(browser_server.prepare(*args, {}, False, lambda q: False, say, [], notices.append))
        self.assertEqual([line.split()[0] for line in notices], ["browser_linux", "browser_declined"])
        self.assertFalse((self.temp / "keyturn").exists())

    def test_prepare_saves_a_new_answer_and_never_one_read_from_the_file(self):
        self.commit({"keyturn/config.json": {"parts": [{"path": "web", "profile": "react-spa"}]},
                     "web/package-lock.json": self.lock()})
        args = (self.root, self.temp / "keyturn", "key")
        saved: list[dict] = []
        sandbox: dict = {}
        with mock.patch.object(browser_server.platform, "system", return_value="Darwin"):
            browser_server.prepare(*args, sandbox, False, lambda q: False, say, [], lambda line: None, save=saved.append)
            self.assertEqual([answer["approved"] for answer in saved], [False])
            browser_server.prepare(*args, sandbox, False, lambda q: True, say, [], lambda line: None, save=saved.append)
        self.assertEqual(len(saved), 1)  # the second run read the answer and asked nothing


if __name__ == "__main__":
    unittest.main()
