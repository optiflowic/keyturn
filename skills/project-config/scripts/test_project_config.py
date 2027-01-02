"""Tests for project_config.py. Run from the repository root: python3 -m unittest discover -s skills/project-config/scripts"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("project_config.py")
VALID = b'{\n  "client_language": "ja",\n  "english_only": false\n}\n'


class ProjectConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.config = self.root / "keyturn" / "config.json"

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, data: bytes) -> None:
        self.config.parent.mkdir(parents=True, exist_ok=True)
        self.config.write_bytes(data)

    def run_script(self, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd or self.root, capture_output=True, text=True)

    def assert_problems(self, *problems: str) -> None:
        result = self.run_script("check")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, "".join(f"error: {p}\n" for p in problems))

    # Valid files

    def test_a_valid_file_is_ok(self):
        self.write(VALID)
        result = self.run_script("check")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "ok\n", ""))

    def test_english_only_true_and_a_regional_code_are_ok(self):
        self.write(b'{"client_language": "pt-BR", "english_only": true}')
        self.assertEqual(self.run_script("check").stdout, "ok\n")

    # Parts (ADR 0028)

    def test_parts_are_optional_and_checked_when_set(self):
        self.write(b'{"client_language": "ja", "english_only": false, "parts": [{"path": "api", "profile": "go"}, {"path": "web", "profile": "react-spa"}]}')
        self.assertEqual(self.run_script("check").stdout, "ok\n")
        self.assertEqual(self.run_script("get", "parts").stdout,
                         '[{"path": "api", "profile": "go"}, {"path": "web", "profile": "react-spa"}]\n')

    def test_get_of_an_unset_optional_setting_fails(self):
        self.write(VALID)
        result = self.run_script("get", "parts")
        self.assertEqual((result.returncode, result.stderr), (1, "error: parts: not set\n"))

    def test_the_whole_repository_can_be_one_part(self):
        self.write(b'{"client_language": "ja", "english_only": false, "parts": [{"path": ".", "profile": "go"}]}')
        self.assertEqual(self.run_script("check").stdout, "ok\n")

    def test_parts_must_be_a_non_empty_list_of_path_and_profile(self):
        shape = 'parts: must be a non-empty list of {"path": "<folder>", "profile": "<stack profile>"}'
        self.write(b'{"client_language": "ja", "english_only": false, "parts": []}')
        self.assert_problems(shape)
        self.write(b'{"client_language": "ja", "english_only": false, "parts": [{"path": "api"}]}')
        self.assert_problems(f"{shape} (part 1)")

    def test_part_paths_and_profiles_are_checked(self):
        self.write(b'{"client_language": "ja", "english_only": false, "parts": ['
                   b'{"path": "../api", "profile": "go"}, {"path": "web/", "profile": "React"}]}')
        self.assert_problems(
            'parts: part 1: path: not a folder inside the repository: "../api" (use e.g. "api", or "." for the whole repository)',
            'parts: part 2: path: not a folder inside the repository: "web/" (use e.g. "api", or "." for the whole repository)',
            'parts: part 2: profile: not a profile name: "React" (use e.g. "go", "react-spa")')

    def test_a_folder_belongs_to_one_part_only(self):
        self.write(b'{"client_language": "ja", "english_only": false, "parts": ['
                   b'{"path": "api", "profile": "go"}, {"path": "api/web", "profile": "react-spa"}]}')
        self.assert_problems('parts: "api" and "api/web": a folder belongs to one part only')

    def test_rework_limit_is_optional_and_checked_when_set(self):
        self.write(b'{"client_language": "ja", "english_only": false, "rework_limit": 0}')
        self.assertEqual(self.run_script("get", "rework_limit").stdout, "0\n")
        self.write(b'{"client_language": "ja", "english_only": false, "rework_limit": 10}')
        self.assertEqual(self.run_script("check").stdout, "ok\n")
        self.write(b'{"client_language": "ja", "english_only": false}')
        result = self.run_script("get", "rework_limit")
        self.assertEqual((result.returncode, result.stderr), (1, "error: rework_limit: not set\n"))

    def test_rework_limit_must_be_a_whole_number_from_0_to_10(self):
        for value in (b"11", b"-1", b"2.5", b'"3"', b"true", b"null"):
            with self.subTest(value=value):
                self.write(b'{"client_language": "ja", "english_only": false, "rework_limit": ' + value + b"}")
                self.assert_problems(f"rework_limit: must be a whole number from 0 to 10, not {value.decode()}")

    def test_environment_is_optional_and_checked_when_set(self):
        for value in ('"keyturn"', '"project"', '{"runtime": "Node.js 24"}',
                      '{"runtime": "Python", "package_manager": "uv", "version_file": ".python-version"}'):
            self.write(('{"client_language": "ja", "english_only": false, "environment": %s}' % value).encode())
            self.assertEqual(self.run_script("check").stdout, "ok\n", value)
        self.assertEqual(self.run_script("get", "environment").stdout,
                         '{"runtime": "Python", "package_manager": "uv", "version_file": ".python-version"}\n')
        self.write(b'{"client_language": "ja", "english_only": false, "environment": "keyturn"}')
        self.assertEqual(self.run_script("get", "environment").stdout, "keyturn\n")

    def test_environment_must_be_a_word_or_the_client_s_choices(self):
        for value, problem in (('"mine"', 'environment: must be "keyturn", "project", or an object'),
                               ('{}', 'environment: must be "keyturn"'),
                               ('{"language": "Go"}', 'environment: must be "keyturn"'),
                               ('{"runtime": ""}', "environment: runtime: must be one line of text"),
                               ('{"runtime": " Go"}', "environment: runtime: must be one line of text"),
                               ('{"runtime": "Go\\nand more"}', "environment: runtime: must be one line of text"),
                               ('{"package_manager": 3}', "environment: package_manager: must be one line of text"),
                               ('{"version_file": "%s"}' % ("x" * 201), "environment: version_file: must be one line"),
                               ('{"runtime": "", "runtime": "Python"}', "environment: runtime: set more than once"),
                               ('{"runtime": "", "runtime": "Python"}', 'environment: runtime: must be one line of text, with no space at either end, at most 200 characters, not ""')):
            self.write(('{"client_language": "ja", "english_only": false, "environment": %s}' % value).encode())
            result = self.run_script("check")
            self.assertEqual(result.returncode, 1, value)
            self.assertIn(problem, result.stderr, value)

    def test_get_prints_one_setting(self):
        self.write(VALID)
        self.assertEqual(self.run_script("get", "client_language").stdout, "ja\n")
        self.assertEqual(self.run_script("get", "english_only").stdout, "false\n")

    def test_paths_are_relative_to_the_repository_root_from_any_folder(self):
        self.write(VALID)
        sub = self.root / "a" / "b"
        sub.mkdir(parents=True)
        self.assertEqual(self.run_script("check", cwd=sub).stdout, "ok\n")

    # Problems

    def test_a_missing_file_is_reported(self):
        self.assert_problems("keyturn/config.json: missing (create it with: project_config.py init)")

    def test_missing_settings_are_each_reported(self):
        self.write(b"{}")
        self.assert_problems("client_language: missing", "english_only: missing")

    def test_invalid_values_are_reported(self):
        self.write(b'{"client_language": "Japanese!", "english_only": "yes"}')
        self.assert_problems(
            'client_language: not a language code: "Japanese!" (use e.g. "ja", "de", "pt-BR")',
            'english_only: must be true or false, not "yes"',
        )

    def test_a_number_is_not_a_boolean(self):
        self.write(b'{"client_language": "ja", "english_only": 0}')
        self.assert_problems("english_only: must be true or false, not 0")

    def test_unknown_settings_are_reported_in_name_order(self):
        self.write(b'{"client_language": "ja", "english_only": false, "zeta": 1, "alpha": 2}')
        self.assert_problems("alpha: unknown setting", "zeta: unknown setting")

    def test_a_setting_given_twice_is_reported(self):
        self.write(b'{"client_language": "ja", "client_language": "de", "english_only": false}')
        self.assert_problems("client_language: set more than once")

    def test_an_invalid_first_value_is_not_hidden_by_a_valid_later_one(self):
        self.write(b'{"client_language": "Japanese!", "client_language": "ja", "english_only": false}')
        self.assert_problems(
            "client_language: set more than once",
            'client_language: not a language code: "Japanese!" (use e.g. "ja", "de", "pt-BR")',
        )

    def test_a_duplicate_does_not_hide_the_other_problems(self):
        self.write(b'{"client_language": "ja", "client_language": "de", "extra": 1}')
        self.assert_problems("client_language: set more than once", "english_only: missing", "extra: unknown setting")

    def test_malformed_json_is_reported_with_its_position(self):
        self.write(b'{"client_language": "ja",, "english_only": false}')
        result = self.run_script("check")
        self.assertEqual(result.returncode, 1)
        self.assertRegex(result.stderr, r"^error: keyturn/config.json: not valid JSON: .+ \(line 1, column \d+\)\n$")

    def test_a_json_value_that_is_not_an_object_is_reported(self):
        self.write(b'["ja", false]')
        self.assert_problems("the configuration must be a JSON object ({...})")

    def test_text_that_is_not_utf8_is_reported(self):
        self.write('{"client_language": "ja", "english_only": false}'.encode("utf-16"))
        self.assert_problems("keyturn/config.json: not UTF-8 text")

    def test_get_refuses_a_broken_file_and_an_unknown_setting(self):
        self.write(b"{}")
        result = self.run_script("get", "client_language")
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.write(VALID)
        result = self.run_script("get", "model")
        self.assertEqual(result.returncode, 1)
        self.assertIn("model: unknown setting", result.stderr)

    def test_the_same_file_always_gives_the_same_result(self):
        self.write(b'{"zeta": 1, "english_only": "no", "alpha": 2}')
        results = {(r.returncode, r.stdout, r.stderr) for r in (self.run_script("check") for _ in range(3))}
        self.assertEqual(len(results), 1)

    # init

    def test_init_writes_the_canonical_file(self):
        result = self.run_script("init", "--client-language", "ja", "--no-english-only")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.config.read_bytes(), VALID)
        self.assertEqual(self.run_script("check").stdout, "ok\n")

    def test_init_refuses_to_overwrite(self):
        self.write(b'{"client_language": "de", "english_only": true}')
        result = self.run_script("init", "--client-language", "ja", "--english-only")
        self.assertEqual(result.returncode, 1)
        self.assertIn("already exists", result.stderr)
        self.assertEqual(self.config.read_bytes(), b'{"client_language": "de", "english_only": true}')

    def test_init_does_not_write_through_a_broken_symbolic_link(self):
        target = self.root / "elsewhere.json"
        self.config.parent.mkdir(parents=True)
        self.config.symlink_to(target)
        result = self.run_script("init", "--client-language", "ja", "--english-only")
        self.assertEqual(result.returncode, 1)
        self.assertIn("already exists", result.stderr)
        self.assertFalse(target.exists())

    def test_init_reports_a_file_it_cannot_write_without_a_traceback(self):
        (self.root / "keyturn").write_bytes(b"a file where the folder should be")
        result = self.run_script("init", "--client-language", "ja", "--english-only")
        self.assertEqual(result.returncode, 1)
        self.assertRegex(result.stderr, r"^error: keyturn/config.json: cannot write: .+\n$")
        self.assertNotIn("Traceback", result.stderr)

    def test_init_refuses_an_invalid_language_and_needs_a_mode(self):
        result = self.run_script("init", "--client-language", "../x", "--english-only")
        self.assertEqual(result.returncode, 1)
        self.assertFalse(self.config.exists())
        result = self.run_script("init", "--client-language", "ja")
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.config.exists())


if __name__ == "__main__":
    unittest.main()
