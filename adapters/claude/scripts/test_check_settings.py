"""Tests for check_settings.py, with made-up settings files in a temporary home and project.

No test reads a credential file, and none is made: the check reads only settings files and the environment.
"""

from __future__ import annotations

import io
import json
import plistlib
import pwd
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_settings  # noqa: E402

SHIPPED = json.loads(check_settings.ENVIRONMENT.read_text(encoding="utf-8"))
ENV = SHIPPED["env"]
REQUIRED = check_settings.required_rules()
LOGIN = pwd.getpwuid(os.getuid()).pw_name


class CheckSettingsTest(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.temp, ignore_errors=True)
        self.home, self.root = self.temp / "home", self.temp / "project"
        (self.home / ".claude").mkdir(parents=True)
        (self.root / ".claude").mkdir(parents=True)
        # Never this machine's managed sources: only files the test writes.
        for table in (check_settings.MANAGED, check_settings.MANAGED_PLISTS):
            patcher = mock.patch.dict(table, {}, clear=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.cache = self.home / ".cache" / "keyturn-gate"
        self.tmpdir = self.temp / "tmp"
        self.tmpdir.mkdir()
        self.session_path = self.home / ".keyturn" / "sessions" / "project.settings.json"
        self.session_path.parent.mkdir(parents=True)
        self.write_session()
        self.refused = True
        self.task: str | None = None
        self.approved = False
        for name, value in (("gate_cache_folder", lambda: self.cache), ("write_refused", lambda folder: self.refused),
                            ("current_task", lambda root: self.task), ("socket_approved", lambda root, task: self.approved)):
            patcher = mock.patch.object(check_settings, name, side_effect=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def session(self) -> dict:
        """The session's settings, as start_session.py writes them."""
        data = json.loads(json.dumps(SHIPPED))
        data["sandbox"]["filesystem"]["allowWrite"] = [str(self.cache)]
        return data

    def write_session(self, data: dict | None = None) -> None:
        self.session_path.write_text(json.dumps(self.session() if data is None else data), encoding="utf-8")

    def write(self, path, deny):
        path.write_text(json.dumps({"permissions": {"deny": deny}}), encoding="utf-8")

    def run_check(self, env=None):
        environment = {key: value for key, value in os.environ.items()
                       if key not in ENV and key not in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_USE_BEDROCK",
                                                         check_settings.SESSION_VARIABLE)}
        if env is None or "KEYTURN_USAGE_FILE" not in env:
            environment.pop("KEYTURN_USAGE_FILE", None)
        environment["TMPDIR"] = str(self.tmpdir)
        environment.update(ENV if env is None else env)
        environment.setdefault(check_settings.SESSION_VARIABLE, str(self.session_path))
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, environment, clear=True), \
                mock.patch.object(Path, "home", return_value=self.home), \
                mock.patch.object(check_settings, "project_root", return_value=self.root), redirect_stdout(out), redirect_stderr(err):
            code = check_settings.main([])
        return code, out.getvalue(), err.getvalue()

    def test_the_rules_are_the_credential_ones_and_each_read_has_an_edit(self):
        self.assertIn("Read(~/.aws/**)", REQUIRED)
        self.assertIn("Edit(~/.ssh/**)", REQUIRED)
        self.assertIn("Edit(~/.keyturn/**)", REQUIRED)  # the usage records and the sandbox's files (ADR 0137)
        reads = {rule[5:] for rule in REQUIRED if rule.startswith("Read(")}
        edits = {rule[5:] for rule in REQUIRED if rule.startswith("Edit(")} - {"~/.keyturn/**)"}
        self.assertEqual(reads, edits)

    def test_the_shipped_settings_hide_every_location_the_deny_rules_name(self):
        hidden = SHIPPED["sandbox"]["filesystem"]["denyRead"]
        reads = [rule[5:-1].removesuffix("/**") for rule in REQUIRED if rule.startswith("Read(")]
        self.assertEqual(sorted(hidden), sorted(reads))
        self.assertNotIn("excludedCommands", SHIPPED["sandbox"])

    # The sandbox (ADR 0132)

    def in_place(self) -> None:
        self.write(self.root / ".claude" / "settings.local.json", REQUIRED)

    def sandbox_lines(self) -> list[str]:
        code, out, err = self.run_check()
        self.assertEqual(code, 1, out + err)
        return [line for line in out.splitlines() if line.startswith("missing: sandbox:")]

    def test_the_project_s_profiles_need_their_hosts_and_caches_in_the_session(self):
        # A part added after the session started (conventions writes `parts`): the session must start again (ADR 0133, 0141).
        self.in_place()
        with mock.patch.object(check_settings, "profile_hosts", return_value=[("proxy.golang.org", "go")]), \
                mock.patch.object(check_settings, "profile_caches", return_value={"GOCACHE": "go-build"}):
            lines = self.sandbox_lines()
            self.assertTrue(any("needs proxy.golang.org" in line for line in lines), lines)
            self.assertTrue(any("does not set GOCACHE" in line for line in lines), lines)
            data = self.session()
            data["sandbox"]["network"]["allowedDomains"].append("proxy.golang.org")
            data.setdefault("env", {})["GOCACHE"] = str(self.cache.resolve() / "session" / check_settings.project_key(self.root) / "go-build")
            self.write_session(data)
            code, out, err = self.run_check()
            self.assertEqual(code, 0, out + err)
            # A host the maintainer declined does not stop it again.
            data["sandbox"]["network"]["allowedDomains"].remove("proxy.golang.org")
            self.write_session(data)
            answers = self.home / ".keyturn" / "sandbox" / f"{check_settings.project_key(self.root)}.json"
            answers.parent.mkdir(parents=True)
            answers.write_text(json.dumps({"hosts": {"approved": [], "declined": ["proxy.golang.org"]}}), encoding="utf-8")
            code, out, err = self.run_check()
            self.assertEqual(code, 0, out + err)

    def test_the_keyturn_folder_stays_apart_even_with_the_records_elsewhere(self):
        self.in_place()
        records = self.temp / "records"
        records.mkdir()
        rules = REQUIRED + [f"Edit(/{records}/**)"]
        self.write(self.root / ".claude" / "settings.local.json", rules)
        data = self.session()
        data["sandbox"]["filesystem"]["allowWrite"].append(str(self.home))
        self.write_session(data)
        env = dict(ENV, KEYTURN_USAGE_FILE=str(records / "usage.json"))
        code, out, _ = self.run_check(env)
        self.assertEqual(code, 1)
        self.assertIn(f"{(self.home / '.keyturn').resolve()}, which holds", out)

    def test_with_managed_rules_only_the_records_folder_rule_must_be_a_managed_one(self):
        records = self.temp / "records"
        records.mkdir()
        managed = self.temp / "managed-settings.json"
        managed.write_text(json.dumps({"allowManagedPermissionRulesOnly": True, "permissions": {"deny": REQUIRED}}),
                           encoding="utf-8")
        self.write(self.root / ".claude" / "settings.local.json", [f"Edit(/{records.resolve()}/**)"])
        env = dict(ENV, KEYTURN_USAGE_FILE=str(records / "usage.json"))
        with mock.patch.dict(check_settings.MANAGED, {check_settings.platform.system(): managed}):
            code, out, _ = self.run_check(env)
            self.assertEqual(code, 1)
            self.assertIn(f"no Edit deny rule covers {records.resolve()}", out)
            managed.write_text(json.dumps({"allowManagedPermissionRulesOnly": True,
                                           "permissions": {"deny": REQUIRED + [f"Edit(/{records.resolve()}/**)"]}}), encoding="utf-8")
            code, out, err = self.run_check(env)
            self.assertNotIn("no Edit deny rule covers", out, out + err)

    def test_a_session_not_started_with_the_script(self):
        self.in_place()
        code, out, _ = self.run_check(dict(ENV, **{check_settings.SESSION_VARIABLE: ""}))
        self.assertEqual(code, 1)
        self.assertIn("was not started with start_session.py", out)

    def test_a_write_to_the_records_that_is_not_refused_means_no_sandbox(self):
        self.in_place()
        self.refused = False
        self.assertTrue(any("the sandbox is not on" in line for line in self.sandbox_lines()))

    def test_each_strict_setting_and_keyturn_s_hosts_are_needed(self):
        self.in_place()
        for keys in (("enabled",), ("failIfUnavailable",), ("allowUnsandboxedCommands",), ("network", "strictAllowlist")):
            data = self.session()
            box = data["sandbox"]
            for key in keys[:-1]:
                box = box[key]
            del box[keys[-1]]
            self.write_session(data)
            self.assertTrue(any(f"sandbox.{'.'.join(keys)}" in line for line in self.sandbox_lines()), keys)
        data = self.session()
        data["sandbox"]["network"]["allowedDomains"].remove("api.github.com")
        self.write_session(data)
        self.assertTrue(any("keyturn's host api.github.com" in line for line in self.sandbox_lines()))

    def test_a_hidden_location_missing_and_another_folder_to_write(self):
        self.in_place()
        data = self.session()
        data["sandbox"]["filesystem"]["denyRead"].remove("~/.config/gh")
        data["sandbox"]["filesystem"]["allowWrite"].append("~/.cache")
        self.write_session(data)
        lines = self.sandbox_lines()
        self.assertTrue(any("does not hide ~/.config/gh" in line for line in lines))
        self.assertTrue(any("allowWrite must be the gate's cache folder alone" in line for line in lines))

    def test_any_settings_file_that_weakens_the_sandbox(self):
        self.in_place()
        for sandbox in ({"excludedCommands": ["docker *"]}, {"enableWeakerNetworkIsolation": True},
                        {"credentials": {"preset": "none"}}, {"network": {"allowAllUnixSockets": True}},
                        {"filesystem": {"allowRead": ["~/.ssh"]}}, {"filesystem": {"disabled": True}},
                        {"filesystem": {"allowWrite": ["~/.keyturn"]}}, {"network": {"allowedDomains": ["example.com"]}}):
            (self.home / ".claude" / "settings.json").write_text(json.dumps({"sandbox": sandbox}), encoding="utf-8")
            self.assertTrue(any("settings.json sets sandbox." in line for line in self.sandbox_lines()), sandbox)

    def test_a_managed_file_that_turns_it_off(self):
        self.in_place()
        managed = self.temp / "managed.json"
        managed.write_text(json.dumps({"sandbox": {"allowUnsandboxedCommands": True}}), encoding="utf-8")
        with mock.patch.dict(check_settings.MANAGED, {check_settings.platform.system(): managed}):
            self.assertTrue(any("over the session's settings" in line for line in self.sandbox_lines()))

    def test_a_socket_only_with_the_maintainer_s_decision(self):
        self.in_place()
        data = self.session()
        data["sandbox"]["network"]["allowUnixSockets"] = ["/var/run/docker.sock"]
        self.write_session(data)
        self.assertTrue(any("no decision of the maintainer's" in line for line in self.sandbox_lines()))
        self.task, self.approved = "t1", True
        with mock.patch.object(check_settings, "reference_commit", return_value="HEAD"):  # a task branch, stood in
            code, out, err = self.run_check()
        self.assertEqual(code, 0, out + err)
        self.assertIn("docker socket: open", out)
        hosts = ", ".join(data["sandbox"]["network"]["allowedDomains"])
        self.assertIn(f"sandbox hosts: {hosts}\n", out)

    def test_the_records_folder_must_be_apart_from_where_commands_write_and_have_a_deny_rule(self):
        self.in_place()
        for named in (self.tmpdir / "usage.json", self.root / "keyturn-usage" / "usage.json"):
            named.parent.mkdir(exist_ok=True)
            code, out, _ = self.run_check(dict(ENV, KEYTURN_USAGE_FILE=str(named)))
            self.assertEqual(code, 1)
            self.assertIn("overlap", out)
        self.write(self.root / ".claude" / "settings.local.json", [r for r in REQUIRED if r != "Edit(~/.keyturn/**)"])
        code, out, _ = self.run_check()
        self.assertIn("no Edit deny rule covers", out)

    def test_static_problems_for_the_start_script_need_no_session(self):
        self.in_place()
        with mock.patch.dict(os.environ, {"TMPDIR": str(self.tmpdir)}), mock.patch.object(Path, "home", return_value=self.home):
            self.assertEqual(check_settings.static_problems(self.root, self.home, self.session(), self.session_path), [])

    def test_both_in_place(self):
        self.write(self.root / ".claude" / "settings.local.json", REQUIRED)
        code, out, err = self.run_check()
        self.assertEqual(code, 0, out + err)
        self.assertIn("ok:", out)

    def test_rules_spread_over_the_user_and_the_project_settings(self):
        half = len(REQUIRED) // 2
        self.write(self.home / ".claude" / "settings.json", REQUIRED[:half])
        self.write(self.root / ".claude" / "settings.json", REQUIRED[half:])
        self.assertEqual(self.run_check()[0], 0)

    def test_a_missing_rule_is_named(self):
        self.write(self.root / ".claude" / "settings.local.json", [r for r in REQUIRED if r != "Read(~/.aws/**)"])
        code, out, _ = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual([line for line in out.splitlines() if line.startswith("missing:")],
                         ["missing: deny rule Read(~/.aws/**), in permissions.deny of your user or project settings"])

    def test_no_settings_at_all(self):
        code, out, _ = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual(sum(line.startswith("missing: deny rule") for line in out.splitlines()), len(REQUIRED))

    def test_a_wider_or_absolute_rule_covers(self):
        absolute = "//" + str(self.home).lstrip("/")
        rules = ["Read(~/**)", f"Edit({absolute}/**)"]
        self.write(self.root / ".claude" / "settings.local.json", rules)
        self.assertEqual(self.run_check()[0], 0)
        self.write(self.root / ".claude" / "settings.local.json", ["Read(~/.aws/config)", "Bash(cat ~/.aws/**)"])
        code, out, _ = self.run_check()
        self.assertIn("missing: deny rule Read(~/.aws/**)", out)  # a narrower rule does not cover

    def test_an_allow_rule_does_not_count(self):
        (self.root / ".claude" / "settings.local.json").write_text(
            json.dumps({"permissions": {"allow": REQUIRED}}), encoding="utf-8")
        self.assertEqual(self.run_check()[0], 1)

    def test_the_environment_without_the_settings_file(self):
        self.write(self.root / ".claude" / "settings.local.json", REQUIRED)
        env = dict(ENV)
        del env["AWS_CONFIG_FILE"]
        env["AWS_SECRET_ACCESS_KEY"] = "a-real-looking-value"
        code, out, _ = self.run_check(env)
        self.assertEqual(code, 1)
        self.assertIn("missing: environment: AWS_CONFIG_FILE is not set", out)
        self.assertIn("missing: environment: AWS_SECRET_ACCESS_KEY is set to another value", out)
        self.assertNotIn("a-real-looking-value", out)  # never printed

    def test_bedrock_skips_the_environment_only(self):
        self.write(self.root / ".claude" / "settings.local.json", REQUIRED)
        code, out, _ = self.run_check({"CLAUDE_CODE_USE_BEDROCK": "1"})
        self.assertEqual(code, 0, out)
        self.assertIn("environment not checked: Claude Code runs through Amazon Bedrock", out)
        (self.root / ".claude" / "settings.local.json").unlink()
        self.assertEqual(self.run_check({"CLAUDE_CODE_USE_BEDROCK": "1"})[0], 1)

    def test_the_config_dir_and_the_managed_settings_are_read(self):
        config = self.temp / "config"
        config.mkdir()
        self.write(config / "settings.json", REQUIRED[:1])
        managed = self.temp / "managed.json"
        self.write(managed, REQUIRED[1:])
        with mock.patch.dict(check_settings.MANAGED, {check_settings.platform.system(): managed}):
            env = dict(ENV, CLAUDE_CONFIG_DIR=str(config))
            self.assertEqual(self.run_check(env)[0], 0)

    # Every managed source (#376)

    def managed_sources(self):
        """A made-up managed file, its drop-in folder, and a configuration profile, as this machine would have them."""
        folder = self.temp / "ClaudeCode"
        (folder / "managed-settings.d").mkdir(parents=True)
        profiles = self.temp / "Managed Preferences"
        (profiles / LOGIN).mkdir(parents=True)
        system = check_settings.platform.system()
        patches = [mock.patch.dict(check_settings.MANAGED, {system: folder / "managed-settings.json"}),
                   mock.patch.dict(check_settings.MANAGED_PLISTS, {system: [
                       profiles / "com.anthropic.claudecode.plist",
                       profiles / "{user}" / "com.anthropic.claudecode.plist"]})]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        return folder, profiles

    def test_each_managed_source_that_weakens_the_sandbox_is_found(self):
        self.in_place()
        folder, profiles = self.managed_sources()
        weak = {"sandbox": {"allowUnsandboxedCommands": True}}
        sources = [folder / "managed-settings.d" / "10-policy.json", profiles / "com.anthropic.claudecode.plist",
                   profiles / LOGIN / "com.anthropic.claudecode.plist", self.home / ".claude" / "remote-settings.json"]
        for source in sources:
            with self.subTest(source=source.name):
                if source.suffix == ".plist":
                    source.write_bytes(plistlib.dumps(weak))
                else:
                    source.write_text(json.dumps(weak), encoding="utf-8")
                code, out, _ = self.run_check(dict(ENV, USER="someone-else"))  # the login counts, not $USER
                self.assertEqual(code, 1, out)
                self.assertIn(f"{source} sets sandbox.allowUnsandboxedCommands to true, over the session's settings", out)
                source.unlink()
        self.assertEqual(self.run_check()[0], 0)

    def test_the_remote_cache_s_settings_object_is_read_too(self):
        self.in_place()
        cache = self.home / ".claude" / "remote-settings.json"
        cache.write_text(json.dumps({"settings": {"sandbox": {"enabled": False}}}), encoding="utf-8")
        code, out, _ = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn(f"{cache} sets sandbox.enabled to false", out)

    def test_a_drop_in_s_weakening_key_and_its_rules_only_policy_are_read(self):
        self.in_place()
        folder, _ = self.managed_sources()
        drop_ins = folder / "managed-settings.d"
        (drop_ins / "20-net.json").write_text(json.dumps({"sandbox": {"network": {"allowAllUnixSockets": True}}}),
                                              encoding="utf-8")
        (drop_ins / ".hidden.json").write_text(json.dumps({"sandbox": {"excludedCommands": ["docker"]}}), encoding="utf-8")
        (drop_ins / "notes.txt").write_text("{", encoding="utf-8")
        code, out, _ = self.run_check()
        self.assertIn("20-net.json sets sandbox.network.allowAllUnixSockets, which weakens the sandbox", out)
        self.assertNotIn("excludedCommands", out)  # hidden files and other names are not Claude Code's
        (drop_ins / "20-net.json").write_text(json.dumps({"allowManagedPermissionRulesOnly": True}), encoding="utf-8")
        code, out, _ = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn("missing: deny rule", out)  # the project's rules no longer count

    def test_a_managed_source_it_cannot_read_is_said_and_does_not_stop_it(self):
        self.in_place()
        _, profiles = self.managed_sources()
        plist = profiles / "com.anthropic.claudecode.plist"
        plist.write_bytes(b"not a property list")
        code, out, _ = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertIn(f"managed settings not checked: {plist} cannot be read", out)

    def test_a_drop_in_that_is_not_json_cannot_be_checked(self):
        self.in_place()
        folder, _ = self.managed_sources()
        (folder / "managed-settings.d" / "10-bad.json").write_text("{", encoding="utf-8")
        code, out, err = self.run_check()
        self.assertEqual(code, 0, out + err)
        self.assertIn("10-bad.json is not JSON", out)

    def test_only_the_highest_managed_source_s_deny_rules_count(self):
        """Claude Code applies only the highest managed source that sets a policy key, so a lower one's rules are not
        counted."""
        folder, _ = self.managed_sources()
        self.write(folder / "managed-settings.json", REQUIRED)
        self.assertEqual(self.run_check()[0], 0)
        self.write(self.home / ".claude" / "remote-settings.json", ["Read(~/.other/**)"])
        self.write(self.root / ".claude" / "settings.local.json", [])
        code, out, _ = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn("missing: deny rule", out)
        (self.home / ".claude" / "remote-settings.json").write_text(json.dumps({"managedSourcesBehavior": "merge"}),
                                                                      encoding="utf-8")
        self.assertEqual(self.run_check()[0], 0)  # a control key alone is not a policy

    def test_a_drop_in_folder_it_cannot_list_and_a_profile_that_is_not_a_dictionary_are_said(self):
        self.in_place()
        folder, profiles = self.managed_sources()
        (profiles / "com.anthropic.claudecode.plist").write_bytes(plistlib.dumps(["a list"]))
        with mock.patch.object(Path, "iterdir", side_effect=PermissionError("denied")):
            code, out, _ = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertIn("com.anthropic.claudecode.plist is not a dictionary of settings", out)
        self.assertIn(f"{folder / 'managed-settings.d'} cannot be listed", out)

    def test_rules_below_a_managed_source_it_cannot_read_do_not_count(self):
        """The source it cannot read may be the one Claude Code applies, so the lower ones' rules do not count."""
        self.in_place()
        folder, profiles = self.managed_sources()
        self.write(folder / "managed-settings.json", REQUIRED)
        (self.root / ".claude" / "settings.local.json").unlink()
        self.assertEqual(self.run_check()[0], 0)
        (profiles / "com.anthropic.claudecode.plist").write_bytes(b"<?xml version='1.0'?><plist><dict><key>a</key>")
        code, out, _ = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn("managed settings not checked:", out)  # a cut XML file is a source not read, not a crash
        self.assertIn("missing: deny rule", out)

    def test_the_managed_file_and_its_drop_ins_are_one_source(self):
        """Claude Code merges them: rules in a drop-in count with a rules-only policy in the file."""
        self.in_place()
        folder, _ = self.managed_sources()
        (folder / "managed-settings.json").write_text(json.dumps({"allowManagedPermissionRulesOnly": True}),
                                                      encoding="utf-8")
        self.write(folder / "managed-settings.d" / "10-credentials.json", REQUIRED)
        (self.root / ".claude" / "settings.local.json").unlink()
        self.assertEqual(self.run_check()[0], 0)

    def test_of_two_configuration_profiles_only_the_rules_of_both_count(self):
        self.in_place()
        _, profiles = self.managed_sources()
        (self.root / ".claude" / "settings.local.json").unlink()
        computer, user = profiles / "com.anthropic.claudecode.plist", profiles / LOGIN / "com.anthropic.claudecode.plist"
        computer.write_bytes(plistlib.dumps({"permissions": {"deny": REQUIRED}}))
        self.assertEqual(self.run_check()[0], 0)
        user.write_bytes(plistlib.dumps({"permissions": {"deny": REQUIRED[1:]}}))
        code, out, _ = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn(f"missing: deny rule {REQUIRED[0]}", out)

    def test_the_remote_cache_s_metadata_is_not_a_policy(self):
        """Only its settings object is read for the policy: an empty one with metadata beside it leaves the managed
        file's rules in force."""
        self.in_place()
        folder, _ = self.managed_sources()
        self.write(folder / "managed-settings.json", REQUIRED)
        (self.root / ".claude" / "settings.local.json").unlink()
        (self.home / ".claude" / "remote-settings.json").write_text(
            json.dumps({"settings": {}, "etag": "x", "permissions": ["scope"]}), encoding="utf-8")
        code, out, _ = self.run_check()
        self.assertEqual(code, 0, out)

    def test_a_managed_source_with_permissions_claude_code_cannot_read_is_a_source_not_read(self):
        self.in_place()
        folder, _ = self.managed_sources()
        (folder / "managed-settings.json").write_text(json.dumps({"permissions": []}), encoding="utf-8")
        code, out, _ = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertIn("managed settings not checked:", out)

    def test_a_file_named_like_the_drop_in_folder_is_not_read(self):
        self.in_place()
        folder, _ = self.managed_sources()
        (folder / "managed-settings.d").rmdir()
        (folder / "managed-settings.d").write_text(json.dumps({"sandbox": {"excludedCommands": ["x"]}}),
                                                   encoding="utf-8")
        code, out, _ = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertNotIn("managed-settings.d", out)

    def test_a_user_with_no_login_name_is_said_and_does_not_crash(self):
        self.in_place()
        self.managed_sources()
        with mock.patch.object(check_settings.pwd, "getpwuid", side_effect=KeyError("uid not found")):
            code, out, _ = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertIn("this user has no login name", out)

    def test_with_merge_a_lock_in_a_lower_source_stops_the_user_s_rules_counting(self):
        self.in_place()
        folder, _ = self.managed_sources()
        (folder / "managed-settings.json").write_text(json.dumps({"allowManagedPermissionRulesOnly": True}),
                                                      encoding="utf-8")
        self.write(self.home / ".claude" / "remote-settings.json", ["Read(~/.other/**)"])
        self.assertEqual(self.run_check()[0], 0)  # first-wins: the cache applies, and the file's lock does not
        (self.home / ".claude" / "remote-settings.json").write_text(json.dumps(
            {"managedSourcesBehavior": "merge", "permissions": {"deny": ["Read(~/.other/**)"]}}), encoding="utf-8")
        code, out, _ = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn("missing: deny rule", out)
        self.write(folder / "managed-settings.d" / "10-credentials.json", REQUIRED)
        self.assertEqual(self.run_check()[0], 0)  # merge: every group's rules count

    def test_a_managed_sources_behavior_that_is_not_text_does_not_crash(self):
        self.in_place()
        folder, _ = self.managed_sources()
        (folder / "managed-settings.json").write_text(json.dumps({"managedSourcesBehavior": ["merge"]}),
                                                      encoding="utf-8")
        self.assertEqual(self.run_check()[0], 0)

    def test_a_settings_file_that_is_not_json(self):
        (self.root / ".claude" / "settings.json").write_text("{", encoding="utf-8")
        code, _, err = self.run_check()
        self.assertEqual(code, 2)
        self.assertIn("is not JSON", err)

    def test_bedrock_off_in_other_spellings_is_checked(self):
        self.write(self.root / ".claude" / "settings.local.json", REQUIRED)
        for value in ("0", "false", "False", "no", "off"):
            env = {key: v for key, v in ENV.items() if key != "AWS_CONFIG_FILE"}
            env["CLAUDE_CODE_USE_BEDROCK"] = value
            self.assertEqual(self.run_check(env)[0], 1, value)

    def test_a_settings_file_that_is_not_utf8(self):
        (self.root / ".claude" / "settings.json").write_bytes(b"\xff\xfe{")
        code, _, err = self.run_check()
        self.assertEqual(code, 2)
        self.assertIn("is not UTF-8", err)

    def test_it_runs_only_from_the_repository_s_root(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "sub").mkdir()
        cwd = os.getcwd()
        try:
            os.chdir(self.root)
            self.assertEqual(check_settings.project_root().resolve(), self.root.resolve())
            os.chdir(self.root / "sub")
            with self.assertRaises(check_settings.CannotCheck):
                check_settings.project_root()
        finally:
            os.chdir(cwd)

    def test_outside_a_repository_or_without_git_it_cannot_check(self):
        cwd = os.getcwd()
        try:
            os.chdir(self.root)
            with mock.patch.dict(os.environ, {"GIT_CEILING_DIRECTORIES": str(self.temp)}), \
                    self.assertRaises(check_settings.CannotCheck):
                check_settings.project_root()
            with mock.patch.object(check_settings.subprocess, "run", side_effect=FileNotFoundError(2, "No such file")), \
                    self.assertRaises(check_settings.CannotCheck):
                check_settings.project_root()
        finally:
            os.chdir(cwd)

    def test_a_deny_that_is_not_a_list_of_rules_cannot_be_checked(self):
        for permissions in ({"deny": {rule: True for rule in REQUIRED}}, ["x"], {"deny": [1]}):
            (self.root / ".claude" / "settings.local.json").write_text(
                json.dumps({"permissions": permissions}), encoding="utf-8")
            code, _, err = self.run_check()
            self.assertEqual(code, 2, permissions)
            self.assertIn("check_settings:", err)

    def test_managed_rules_only_ignores_the_others(self):
        managed = self.temp / "managed.json"
        managed.write_text(json.dumps({"allowManagedPermissionRulesOnly": True}), encoding="utf-8")
        self.write(self.root / ".claude" / "settings.local.json", REQUIRED)
        with mock.patch.dict(check_settings.MANAGED, {check_settings.platform.system(): managed}):
            self.assertEqual(self.run_check()[0], 1)
            managed.write_text(json.dumps({"allowManagedPermissionRulesOnly": True,
                                           "permissions": {"deny": REQUIRED}}), encoding="utf-8")
            self.assertEqual(self.run_check()[0], 0)

    def test_no_arguments(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(check_settings.main(["--x"]), 2)


if __name__ == "__main__":
    unittest.main()
