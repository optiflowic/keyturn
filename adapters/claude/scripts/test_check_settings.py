"""Tests for check_settings.py, with made-up settings files in a temporary home and project.

No test reads a credential file, and none is made: the check reads only settings files and the environment.
"""

import io
import json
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

ENV = json.loads(check_settings.ENVIRONMENT.read_text(encoding="utf-8"))["env"]
REQUIRED = check_settings.required_rules()


class CheckSettingsTest(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.temp, ignore_errors=True)
        self.home, self.root = self.temp / "home", self.temp / "project"
        (self.home / ".claude").mkdir(parents=True)
        (self.root / ".claude").mkdir(parents=True)
        self.managed = mock.patch.dict(check_settings.MANAGED, {}, clear=True)
        self.managed.start()
        self.addCleanup(self.managed.stop)

    def write(self, path, deny):
        path.write_text(json.dumps({"permissions": {"deny": deny}}), encoding="utf-8")

    def run_check(self, env=None):
        environment = {key: value for key, value in os.environ.items()
                       if key not in ENV and key not in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_USE_BEDROCK")}
        environment.update(ENV if env is None else env)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, environment, clear=True), \
                mock.patch.object(Path, "home", return_value=self.home), \
                mock.patch.object(check_settings, "project_root", return_value=self.root), redirect_stdout(out), redirect_stderr(err):
            code = check_settings.main([])
        return code, out.getvalue(), err.getvalue()

    def test_the_rules_are_the_credential_ones_and_each_read_has_an_edit(self):
        self.assertIn("Read(~/.aws/**)", REQUIRED)
        self.assertIn("Edit(~/.ssh/**)", REQUIRED)
        reads = {rule[5:] for rule in REQUIRED if rule.startswith("Read(")}
        edits = {rule[5:] for rule in REQUIRED if rule.startswith("Edit(")}
        self.assertEqual(reads, edits)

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
