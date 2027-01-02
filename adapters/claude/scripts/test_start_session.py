"""Tests for start_session.py, with a temporary home and project, and `claude` stood in. No test starts Claude Code."""

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_settings  # noqa: E402
import start_session  # noqa: E402

GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
REAL_PLATFORM_PROBLEM = start_session.platform_problem


class StartSessionTest(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.temp, ignore_errors=True)
        self.home, self.root = self.temp / "home", self.temp / "project"
        (self.home / ".claude").mkdir(parents=True)
        self.root.mkdir()
        self.git("init", "-q", "-b", "main")
        self.commit_config([{"path": "web", "profile": "react-spa"}])
        rules = check_settings.required_rules()
        (self.home / ".claude" / "settings.json").write_text(json.dumps({"permissions": {"deny": rules}}), encoding="utf-8")
        self.answers: list[bool] = []
        self.questions: list[str] = []
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        self.env.update(GIT_ENV, GH_TOKEN="a-token-value", TMPDIR=str(self.temp / "tmp"))
        self.env.pop("KEYTURN_USAGE_FILE", None)
        for name in ("LC_ALL", "LC_MESSAGES"):
            self.env.pop(name, None)
        self.env["LANG"] = "en_US.UTF-8"
        self.env.pop("CLAUDE_CONFIG_DIR", None)
        (self.temp / "tmp").mkdir()
        patches = [
            mock.patch.object(Path, "home", return_value=self.home),
            mock.patch.dict(os.environ, self.env, clear=True),
            mock.patch.dict(check_settings.MANAGED, {}, clear=True),
            mock.patch.dict(check_settings.MANAGED_PLISTS, {}, clear=True),
            mock.patch.object(check_settings, "gate_cache_folder", return_value=self.home / ".cache" / "keyturn-gate"),
            mock.patch.object(start_session, "platform_problem", return_value=None),
            mock.patch.object(start_session, "claude_problem", return_value=None),
            mock.patch.object(start_session, "ask", side_effect=self.answer),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)

    def git(self, *args: str) -> str:
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")} | GIT_ENV
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True, text=True,
                              env=env).stdout.strip()

    def commit_config(self, parts: list) -> None:
        (self.root / "keyturn").mkdir(exist_ok=True)
        (self.root / "keyturn" / "config.json").write_text(json.dumps({"parts": parts}), encoding="utf-8")
        self.git("add", "-A")
        self.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "config")

    def answer(self, question: str) -> bool:
        self.questions.append(question)
        return self.answers.pop(0)

    def prepare(self, ask_again: bool = False) -> dict:
        path, settings, *_ = start_session.prepare(self.root, ask_again)
        self.assertEqual(path.parent, self.home / ".keyturn" / "sessions")
        start_session.write_private(path, settings)
        return json.loads(path.read_text(encoding="utf-8"))

    def sandbox_file(self) -> dict:
        files = list((self.home / ".keyturn" / "sandbox").glob("*.json"))
        self.assertEqual(len(files), 1)
        return json.loads(files[0].read_text(encoding="utf-8"))

    def test_the_profile_s_hosts_are_asked_once_and_kept(self):
        hosts = check_settings.readme_hosts((start_session.Path(start_session.__file__).resolve().parents[3]
                                            / "profiles" / "react-spa" / "README.md").read_text(encoding="utf-8"))
        self.assertTrue(hosts)
        self.answers = [True] + [False] * (len(hosts) - 1)
        settings = self.prepare()
        self.assertEqual(len(self.questions), len(hosts))
        self.assertIn(hosts[0], settings["sandbox"]["network"]["allowedDomains"])
        for host in hosts[1:]:
            self.assertNotIn(host, settings["sandbox"]["network"]["allowedDomains"])
        self.assertEqual(self.sandbox_file()["hosts"], {"approved": hosts[:1], "declined": hosts[1:]})
        self.questions = []
        self.prepare()
        self.assertEqual(self.questions, [])  # nothing asked again
        # --ask-again asks about every host, with the answer now, and the new answer replaces it.
        self.answers = [False] + [True] * (len(hosts) - 1)
        settings = self.prepare(ask_again=True)
        self.assertNotIn(hosts[0], settings["sandbox"]["network"]["allowedDomains"])  # declined now: not reachable
        self.assertEqual(len(self.questions), len(hosts))
        self.assertTrue(self.questions[0].endswith("(now: allowed)"))
        self.assertTrue(all(question.endswith("(now: declined)") for question in self.questions[1:]))
        self.assertEqual(self.sandbox_file()["hosts"], {"approved": hosts[1:], "declined": hosts[:1]})

    def test_a_project_profile_s_pins_and_hosts_are_listed_asked_once_and_installed_first_on_path(self):
        import environment_pins
        import test_environment_pins as pins
        archive = pins.archive_bytes()
        sha = hashlib.sha256(archive).hexdigest()
        item = pins.node_item(sha)
        folder = self.root / "keyturn" / "internal" / "profiles" / "app"
        folder.mkdir(parents=True)
        (folder / "profile.json").write_text(json.dumps({
            "environment": {"archives": [item], "installed": [], "locked": []},
            "hosts": [{"host": "nodejs.org", "for": "the Node.js archive"}]}), encoding="utf-8")
        self.commit_config([{"path": "app", "profile": "app"}])
        fetch = pins.StandIn(texts={"https://nodejs.org/dist/v26.15.1/SHASUMS256.txt":
                                    f"{sha}  node-v26.15.1-darwin-arm64.tar.xz\n"},
                             dates={pins.URL: pins.NOW - pins.datetime.timedelta(days=30)}, files={pins.URL: archive})
        self.answers = [True, True]
        listed = io.StringIO()
        # The installed folders are under the account's home as the system records it, as the gate finds them.
        root = mock.patch.object(environment_pins.pinned_environment, "environments_root",
                                 return_value=self.home / ".keyturn" / "environments")
        root.start()
        self.addCleanup(root.stop)
        with mock.patch.object(environment_pins, "Fetcher", return_value=fetch), \
                mock.patch.object(environment_pins, "platform_name", return_value="darwin_arm64"), \
                redirect_stderr(listed):
            settings = self.prepare()
            self.assertEqual(len(self.questions), 2, self.questions)
            self.assertEqual(self.questions[0], "Install it?")
            self.assertIn("nodejs.org", settings["sandbox"]["network"]["allowedDomains"])
            folders = start_session.install_pins(self.root, self.sandbox_file())
        self.assertIn("[1/2] install node 26.15.1 (commands: node, npm)", listed.getvalue())
        self.assertIn("Result: no problem", listed.getvalue())
        installed = self.home / ".keyturn" / "environments" / sha / "node-v26.15.1-darwin-arm64" / "bin"
        self.assertEqual(folders, [str(installed)])
        self.assertTrue((installed / "node").is_file())
        self.questions = []
        with mock.patch.object(environment_pins, "Fetcher", return_value=fetch), \
                mock.patch.object(environment_pins, "platform_name", return_value="darwin_arm64"), \
                redirect_stderr(io.StringIO()):
            self.prepare()
        self.assertEqual(self.questions, [])

    def test_it_speaks_japanese_when_the_environment_does(self):
        for variables, expected in (({"LANG": "ja_JP.UTF-8"}, "ja"), ({"LC_ALL": "C", "LANG": "ja_JP.UTF-8"}, "en"),
                                    ({"LC_MESSAGES": "ja_JP", "LANG": "en_US.UTF-8"}, "ja"), ({"LANG": "fr_FR"}, "en"),
                                    ({"LANG": ""}, "en")):
            with mock.patch.dict(os.environ, variables):
                self.assertEqual(start_session.language(), expected, variables)
        with mock.patch.dict(os.environ, {"LANG": "ja_JP.UTF-8"}):
            self.answers = [True] * 5
            self.prepare()
            self.assertTrue(self.questions[0].startswith("エージェントのコマンドが registry.npmjs.org に接続するのを許しますか？"))
            with mock.patch.dict(os.environ, {"GH_TOKEN": ""}), self.assertRaises(start_session.Stop) as raised:
                start_session.prepare(self.root, False)
            self.assertTrue(str(raised.exception).startswith("GH_TOKEN がありません。"))

    def test_every_language_says_every_message_with_the_same_values(self):
        import string
        english = start_session.MESSAGES["en"]
        for code, table in start_session.MESSAGES.items():
            self.assertEqual(set(table), set(english), code)
            for key, text in table.items():
                names = {name for _, name, _, _ in string.Formatter().parse(text) if name}
                wanted = {name for _, name, _, _ in string.Formatter().parse(english[key]) if name}
                self.assertEqual(names, wanted, (code, key))
        docker = start_session.MESSAGES["ja"]["docker_question"]
        self.assertTrue(docker.startswith("許すと、エージェントがこの Mac のほとんどすべてを操作できるようになります"))

    def test_the_session_settings(self):
        self.commit_config([])
        settings = self.prepare()
        box = settings["sandbox"]
        self.assertIs(box["enabled"], True)
        self.assertIs(box["network"]["strictAllowlist"], True)
        self.assertEqual(box["filesystem"]["allowWrite"], [str((self.home / ".cache" / "keyturn-gate").resolve())])
        self.assertTrue((self.home / ".cache" / "keyturn-gate").is_dir())
        gh = Path(settings["env"]["GH_CONFIG_DIR"])
        self.assertTrue(gh.is_dir())
        self.assertEqual(list(gh.iterdir()), [])
        self.assertNotIn("allowUnixSockets", box["network"])
        self.assertEqual(settings["env"][check_settings.SESSION_VARIABLE],
                         str(next((self.home / ".keyturn" / "sessions").iterdir())))
        if start_session.platform.system() == "Darwin":
            self.assertEqual(settings["env"]["SSL_CERT_FILE"], "/etc/ssl/cert.pem")
        self.assertNotIn("a-token-value", json.dumps(settings))
        mode = next((self.home / ".keyturn" / "sessions").iterdir()).stat().st_mode & 0o777
        self.assertEqual(mode, 0o600)

    def test_the_profiles_cache_variables_point_under_the_gate_s_cache(self):
        self.commit_config([{"path": "api", "profile": "go"}])
        self.answers = [True, True, True]
        env = self.prepare()["env"]
        session = self.home / ".cache" / "keyturn-gate" / "session" / start_session.project_key(self.root)
        self.assertEqual(env["GOCACHE"], str((session / "go-build").resolve()))
        self.assertEqual(env["GOMODCACHE"], str((session / "go-mod").resolve()))
        self.assertTrue((session / "go-build").is_dir())

    def test_without_gh_token_or_with_a_weakening_setting_it_stops(self):
        self.commit_config([])
        with mock.patch.dict(os.environ, {"GH_TOKEN": ""}), self.assertRaises(start_session.Stop) as raised:
            start_session.prepare(self.root, False)
        self.assertIn("GH_TOKEN is not set", str(raised.exception))
        (self.root / ".claude").mkdir()
        (self.root / ".claude" / "settings.local.json").write_text(
            json.dumps({"sandbox": {"excludedCommands": ["docker *"]}}), encoding="utf-8")
        with self.assertRaises(start_session.Stop) as raised:
            start_session.prepare(self.root, False)
        self.assertIn("excludedCommands", str(raised.exception))
        self.assertFalse((self.home / ".keyturn" / "sessions").exists())

    def test_the_socket_is_asked_only_with_the_task_s_decision(self):
        self.commit_config([])
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        self.git("switch", "-q", "-c", "task/t1")
        state = self.root / "keyturn" / "internal" / "state"
        state.mkdir(parents=True)
        (state / "t1.md").write_text("# State\n\n## History\n\n- 2026-12-30T00:00Z: started\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "state")
        with mock.patch.object(start_session, "docker_socket", return_value="/Users/x/.colima/docker.sock"), \
                mock.patch.object(start_session.platform, "system", return_value="Darwin"):
            self.assertNotIn("allowUnixSockets", self.prepare()["sandbox"]["network"])
            (state / "t1.md").write_text("# State\n\n## History\n\n- 2026-12-30T00:00Z: started\n- 2026-12-30T01:00Z: "
                                         "resumed: in conventions, from abc (Docker's socket opened, by the maintainer's "
                                         "decision: the tests need PostgreSQL)\n", encoding="utf-8")
            self.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-am", "decision")
            self.answers = [True]
            settings = self.prepare()
            self.assertEqual(settings["sandbox"]["network"]["allowUnixSockets"], ["/Users/x/.colima/docker.sock"])
            self.assertEqual(settings["env"]["DOCKER_HOST"], "unix:///Users/x/.colima/docker.sock")
            self.assertIn("Task t1's tests", self.questions[-1])
            self.assertTrue(self.questions[-1].startswith("If you say yes, the agents can control almost everything on this Mac"))
            self.questions = []
            self.prepare()
            self.assertEqual(self.questions, [])
            # Elsewhere than on that task, the approval opens nothing, and the start does not stop.
            self.git("switch", "-q", "main")
            self.assertNotIn("allowUnixSockets", self.prepare()["sandbox"]["network"])
            self.assertNotIn("docker_socket", self.sandbox_file())
            # A declined socket is asked again only with --ask-again.
            self.git("switch", "-q", "task/t1")
            self.answers = [False]
            self.assertNotIn("allowUnixSockets", self.prepare()["sandbox"]["network"])
            self.questions = []
            self.prepare()
            self.assertEqual(self.questions, [])
            self.answers = [True]
            self.assertIn("allowUnixSockets", self.prepare(ask_again=True)["sandbox"]["network"])
            self.assertEqual(len(self.questions), 1)
            self.assertTrue(self.questions[0].endswith("(now: declined)"))
        # On Linux, the socket stays closed, and the session still starts.
        with mock.patch.object(start_session.platform, "system", return_value="Linux"), redirect_stderr(io.StringIO()) as err:
            settings = start_session.session_settings(self.sandbox_after(), Path("/x"))
            self.assertNotIn("allowUnixSockets", settings["sandbox"]["network"])
            self.assertIn("stays closed", err.getvalue())

    def sandbox_after(self) -> dict:
        sandbox = start_session.read_sandbox_file(
            self.home / ".keyturn" / "sandbox" / f"{start_session.project_key(self.root)}.json", self.root)
        start_session.approve(sandbox, self.root, False)
        return sandbox

    def test_options_cannot_add_settings_and_profiles_cannot_change_the_session_s_variables(self):
        self.commit_config([])
        with mock.patch.object(check_settings, "project_root", return_value=self.root), \
                mock.patch.object(start_session.os, "execvp") as execvp, redirect_stderr(io.StringIO()):
            self.assertEqual(start_session.main(["--", "--settings", "/other.json"]), 2)
            self.assertEqual(start_session.main(["--", "--settings=/other.json"]), 2)
        execvp.assert_not_called()
        settings = start_session.session_settings({"hosts": {"approved": []}}, Path("/x"),
                                                  {"GH_CONFIG_DIR": "go-build", "HOME": "h", "GOCACHE": "go-build"})
        self.assertTrue(Path(settings["env"]["GH_CONFIG_DIR"]).name.startswith("keyturn-gh-"))
        self.assertNotIn("HOME", settings["env"])
        self.assertTrue(settings["env"]["GOCACHE"].endswith("go-build"))
        # Each project has its own caches (ADR 0141).
        one = start_session.session_settings({"hosts": {"approved": []}}, Path("/x"), {"GOCACHE": "go-build"}, "aaaa")
        two = start_session.session_settings({"hosts": {"approved": []}}, Path("/x"), {"GOCACHE": "go-build"}, "bbbb")
        self.assertNotEqual(one["env"]["GOCACHE"], two["env"]["GOCACHE"])
        self.assertEqual(Path(one["env"]["GOCACHE"]).parent.name, "aaaa")

    def test_the_files_it_writes_are_private_and_odd_config_does_not_crash_it(self):
        (self.root / "keyturn").mkdir(exist_ok=True)
        (self.root / "keyturn" / "config.json").write_text("[]", encoding="utf-8")
        self.git("add", "-A")
        self.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "odd config")
        self.prepare()
        for folder in ("sandbox", "sessions"):
            for name in (self.home / ".keyturn" / folder).iterdir():
                self.assertEqual(name.stat().st_mode & 0o777, 0o600, name)

    def test_a_sandbox_file_of_another_repository_stops_it(self):
        self.commit_config([])
        path = self.home / ".keyturn" / "sandbox" / f"{start_session.project_key(self.root)}.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"repository": "/elsewhere"}), encoding="utf-8")
        with self.assertRaises(start_session.Stop):
            start_session.prepare(self.root, False)

    def test_main_starts_claude_with_the_settings_and_the_options_after_the_separator(self):
        self.commit_config([])
        with mock.patch.object(check_settings, "project_root", return_value=self.root), \
                mock.patch.object(start_session.os, "execvp") as execvp, redirect_stderr(io.StringIO()):
            start_session.main(["--", "--plugin-dir", "/p"])
        command = execvp.call_args.args[1]
        self.assertEqual(command[:2], ["claude", "--settings"])
        self.assertEqual(command[3:], ["--plugin-dir", "/p"])

    def test_a_pin_that_would_replace_a_command_keyturn_runs_stops_the_session(self):
        import environment_pins
        import test_environment_pins as pins
        archive = pins.archive_bytes()
        sha = hashlib.sha256(archive).hexdigest()
        folder = self.root / "keyturn" / "internal" / "profiles" / "app"
        folder.mkdir(parents=True)
        profile = folder / "profile.json"
        item = pins.node_item(sha)
        # Named in the profile: it stops before anything is asked (ADR 0155).
        profile.write_text(json.dumps({"environment": {"archives": [dict(item, commands=["node", "git"])],
                                                       "installed": [], "locked": []},
                                       "hosts": [{"host": "nodejs.org", "for": "the Node.js archive"}]}), encoding="utf-8")
        self.commit_config([{"path": "app", "profile": "app"}])
        with mock.patch.object(environment_pins, "platform_name", return_value="darwin_arm64"), \
                self.assertRaisesRegex(start_session.Stop, "provides git"):
            self.prepare()
        self.assertEqual(self.questions, [])
        # Not named, but in the folder that would go first on PATH: it stops too, after the install.
        profile.write_text(json.dumps({"environment": {"archives": [item], "installed": [], "locked": []}}),
                           encoding="utf-8")
        self.commit_config([{"path": "app", "profile": "app"}])
        environments = self.home / ".keyturn" / "environments"
        installed = environments / sha / "node-v26.15.1-darwin-arm64" / "bin"
        installed.mkdir(parents=True)
        (installed / "node").write_text("")
        (installed / "sh").write_text("")
        key = environment_pins.item_key(check_settings.project_key(self.root), item)
        with mock.patch.object(environment_pins.pinned_environment, "environments_root", return_value=environments), \
                mock.patch.object(environment_pins, "platform_name", return_value="darwin_arm64"), \
                self.assertRaisesRegex(start_session.Stop, "holds sh"):
            start_session.install_pins(self.root, {"environment": {"approved": [key], "declined": []}})

    def test_main_puts_the_pins_first_on_path_in_the_session_s_settings_and_says_only_a_new_install(self):
        self.commit_config([])
        pinned = self.temp / "pinned-bin"
        pinned.mkdir()
        with mock.patch.object(check_settings, "project_root", return_value=self.root), \
                mock.patch.object(start_session, "install_pins", return_value=[str(pinned)]), \
                mock.patch.object(start_session.os, "execvp") as execvp, redirect_stderr(io.StringIO()):
            start_session.main(["--"])
        settings = json.loads(Path(execvp.call_args.args[1][2]).read_text(encoding="utf-8"))
        self.assertEqual(settings["env"]["PATH"].split(os.pathsep)[0], str(pinned))

    def test_the_install_is_said_only_when_it_is_new(self):
        import environment_pins
        item = {"name": "node", "version": "26.15.1", "platforms": {"darwin_arm64": {"folder": "bin"}}}
        sandbox = {"environment": {"approved": [environment_pins.item_key(check_settings.project_key(self.root), item)]}}
        said = []
        for new in (True, False):
            err = io.StringIO()
            with mock.patch.object(environment_pins, "pinned_items", return_value=[("app", item)]), \
                    mock.patch.object(environment_pins, "platform_name", return_value="darwin_arm64"), \
                    mock.patch.object(environment_pins, "install", return_value=(self.temp, new)), \
                    mock.patch.object(environment_pins, "session_path", return_value=[]), redirect_stderr(err):
                start_session.install_pins(self.root, sandbox)
            said.append("is installed in" in err.getvalue())
        self.assertEqual(said, [True, False])

    def test_main_says_which_managed_source_it_could_not_read(self):
        self.commit_config([])
        drop_in = self.temp / "ClaudeCode" / "managed-settings.d" / "10-bad.json"
        drop_in.parent.mkdir(parents=True)
        drop_in.write_text("{", encoding="utf-8")
        err = io.StringIO()
        with mock.patch.dict(check_settings.MANAGED, {check_settings.platform.system(): drop_in.parent.parent /
                                                      "managed-settings.json"}), \
                mock.patch.object(check_settings, "project_root", return_value=self.root), \
                mock.patch.object(start_session.os, "execvp"), redirect_stderr(err):
            start_session.main(["--"])
        self.assertIn("start_session: a managed settings source cannot be read, so the sandbox's settings are not fully "
                      f"checked: {drop_in} is not JSON", err.getvalue())
        self.assertIn("サンドボックスの設定は確かめきれていません", start_session.MESSAGES["ja"]["managed_unread"])

    def test_a_host_marked_open_to_anyone_says_so_and_a_declined_one_says_how_to_allow_it(self):
        self.commit_config([{"path": "api", "profile": "go"}])
        self.answers = [True, True, False]
        self.prepare()
        marked = [question for question in self.questions if "storage.googleapis.com" in question]
        self.assertEqual(len(marked), 1)
        self.assertIn("send files out", marked[0])
        self.assertTrue(all("send files out" not in q for q in self.questions if "storage.googleapis.com" not in q))
        self.assertEqual(check_settings.declined_hosts(self.root, self.home), ["storage.googleapis.com"])
        self.assertIn("--ask-again", start_session.say("declined_hosts", hosts="storage.googleapis.com"))

    def test_with_a_browser_server_claude_is_a_child_and_the_server_stops_when_it_exits(self):
        server = mock.Mock()
        with mock.patch.object(start_session.signal, "signal"):
            code = start_session.run_claude([sys.executable, "-c", "raise SystemExit(3)"], server)
        self.assertEqual(code, 3)
        server.stop.assert_called_once()
        server = mock.Mock()
        with mock.patch.object(start_session.signal, "signal"), self.assertRaises(OSError):
            start_session.run_claude([str(self.temp / "no-such-claude")], server)
        server.stop.assert_called_once()

    def test_a_question_outside_a_terminal_stops_it(self):
        with mock.patch.object(start_session, "ask", side_effect=start_session.Stop("a question needs your answer")), \
                self.assertRaises(start_session.Stop):
            start_session.prepare(self.root, False)

    def test_an_answer_is_saved_with_the_answers_another_session_wrote_since(self):
        self.commit_config([])
        self.prepare()
        path = next((self.home / ".keyturn" / "sandbox").glob("*.json"))
        other = json.loads(path.read_text())
        other["hosts"]["declined"].append("registry.npmjs.org")  # another session's later answer
        path.write_text(json.dumps(other))
        start_session.save_answer(path, self.root, "browser_tool", {"approved": False})
        saved = json.loads(path.read_text())
        self.assertEqual(saved["hosts"]["declined"], ["registry.npmjs.org"])
        self.assertEqual(saved["browser_tool"], {"approved": False})

    def test_prepare_keeps_an_answer_another_session_saved_after_this_one_read_the_file(self):
        self.commit_config([])
        self.prepare()
        path = next((self.home / ".keyturn" / "sandbox").glob("*.json"))
        read = start_session.read_sandbox_file
        reads: list[Path] = []

        def read_then_other_session_saves(sandbox_path: Path, root: Path) -> dict:
            data = read(sandbox_path, root)
            reads.append(sandbox_path)
            if len(reads) == 1:  # right after this session's first read
                start_session.save_answer(sandbox_path, root, "browser_tool", {"approved": False})
            return data

        with mock.patch.object(start_session, "read_sandbox_file", side_effect=read_then_other_session_saves):
            self.prepare(ask_again=True)
        self.assertEqual(json.loads(path.read_text())["browser_tool"], {"approved": False})

    def test_a_host_answered_here_is_saved_with_another_session_s_answer_given_meanwhile(self):
        path = self.home / ".keyturn" / "sandbox" / f"{start_session.project_key(self.root)}.json"

        def answer_while_another_session_answers(question: str) -> bool:
            if not self.questions:  # while this session waits for its first answer
                start_session.save_answers(path, self.root, [
                    lambda data: start_session.set_host(data, "other.example.com", True)])
            self.questions.append(question)
            return False

        with mock.patch.object(start_session, "ask", side_effect=answer_while_another_session_answers):
            self.prepare()
        hosts = self.sandbox_file()["hosts"]
        self.assertEqual(hosts["approved"], ["other.example.com"])
        self.assertEqual(len(hosts["declined"]), len(self.questions))

    def test_the_latest_answer_wins_when_another_session_answers_the_same_host_before_this_one_finishes(self):
        self.commit_config([{"path": "web", "profile": "react-spa"}, {"path": "api", "profile": "go"}])
        path = self.home / ".keyturn" / "sandbox" / f"{start_session.project_key(self.root)}.json"
        hosts = [host for host, _profile in check_settings.profile_hosts(self.root)]
        self.assertGreater(len(hosts), 1)

        def answer(question: str) -> bool:
            if len(self.questions) == 1:  # this session approved the first host; another session declines it now
                start_session.save_answers(path, self.root, [
                    lambda data: start_session.set_host(data, hosts[0], False)])
            self.questions.append(question)
            return True

        with mock.patch.object(start_session, "ask", side_effect=answer):
            settings = self.prepare()
        self.assertIn(hosts[0], self.sandbox_file()["hosts"]["declined"])  # the other session's later decline stays
        self.assertNotIn(hosts[0], settings["sandbox"]["network"]["allowedDomains"])

    def test_only_a_host_marked_right_after_its_name_is_open_to_anyone(self):
        text = ("## Network hosts\n\n- `a.example.com`: says (open to anyone) later\n- `b.example.com` (open to anyone): x\n"
                "\n## Other\n\n- `c.example.com` (open to anyone): not in the section\n")
        self.assertEqual(check_settings.readme_open_hosts(text), ["b.example.com"])

    def test_a_claude_stopped_by_a_signal_gives_128_plus_its_number(self):
        server = mock.Mock()
        with mock.patch.object(start_session.signal, "signal"):
            code = start_session.run_claude([sys.executable, "-c", "import os, signal; os.kill(os.getpid(), signal.SIGTERM)"],
                                            server)
        self.assertEqual(code, 128 + 15)
        server.stop.assert_called_once()

    def test_readme_hosts_reads_only_its_section(self):
        text = "## Tools\n\n- `npm`: x\n\n## Network hosts\n\n- `registry.npmjs.org`: npm\n- `not a host`: x\n\n## Other\n\n- `b.example.com`\n"
        self.assertEqual(check_settings.readme_hosts(text), ["registry.npmjs.org"])

    def test_platforms(self):
        with mock.patch.object(start_session.platform, "system", return_value="Windows"):
            self.assertIn("WSL 2", REAL_PLATFORM_PROBLEM() or "")
        with mock.patch.object(start_session.platform, "system", return_value="Linux"), \
                mock.patch.object(start_session.shutil, "which", return_value=None), \
                mock.patch.object(start_session.Path, "read_text", return_value="Linux version 6 (microsoft-standard-WSL2)"):
            self.assertIn("apt-get install bubblewrap socat", REAL_PLATFORM_PROBLEM() or "")


if __name__ == "__main__":
    unittest.main()
