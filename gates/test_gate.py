"""Tests for gate.py. Run from the repository root: python3 -m unittest discover -s gates"""

from __future__ import annotations

import io
import json
import os
import platform
import random
import string
import tarfile
import shutil
import subprocess
import sys
import tempfile
from unittest import mock
import time
import unittest
from pathlib import Path
from typing import Any, cast

GATE = Path(__file__).with_name("gate.py")


def load_gate():
    """gate.py as a module, for the tests of its functions."""
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader("gate_module", str(GATE))
    spec = importlib.util.spec_from_loader("gate_module", loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # its dataclasses look their module up there
    try:
        loader.exec_module(module)
    finally:
        del sys.modules[spec.name]
    return module


# The gate's own secret scanner, downloaded and checked once for every test, as the gate does (ADR 0120): each test's
# cache gets a link to the archive, so that its gate checks it and unpacks it again without downloading it.
SCANNERS = tempfile.TemporaryDirectory(prefix="keyturn-gate-test-scanners-")


PYTHON_SHIM = tempfile.TemporaryDirectory(prefix="keyturn-gate-test-python-")


def setUpModule():
    # The test profile's "python3" is the Python running the tests, for every test, whatever python3 PATH has.
    (Path(PYTHON_SHIM.name) / "python3").symlink_to(sys.executable)
    # Only absolute entries: with a project's profile, the gate stops on a relative one (ADR 0148), which the caller's
    # PATH may have.
    absolute = [entry for entry in os.environ["PATH"].split(os.pathsep) if os.path.isabs(entry)]
    os.environ["PATH"] = os.pathsep.join([PYTHON_SHIM.name, *absolute])
    gate = load_gate()
    with tempfile.TemporaryDirectory() as temp:
        gate.install_scanner(gate.SECRET_SCANNER, gate.load_pin(gate.SECRET_SCANNER), Path(SCANNERS.name), Path(temp))


def tearDownModule():
    SCANNERS.cleanup()
    PYTHON_SHIM.cleanup()


def fake_token() -> str:
    """A value the secret scan takes for a GitHub token, made when the test runs, so that none is committed (#270)."""
    return "ghp_" + "".join(random.SystemRandom().choice(string.ascii_letters + string.digits) for _ in range(36))

# The gate's own test profile (ADR 0131): it names no language, and its commands are short Python code run with the
# Python the gate needs. "build" fails while a file named BROKEN exists, and the tests are the files named test_*.txt.
# Its README maps each item of docs/profile-bypasses.md to the test that covers it.
TEST_PROFILE_DIR = Path(__file__).with_name("test-profile")
PROFILE = json.loads((TEST_PROFILE_DIR / "profile.json").read_text(encoding="utf-8"))
# A test profile's commands name this tool, not sys.executable: a project's profile runs only the tools it names (ADR 0131).
PY = "python3"
# Where a project's own profiles are, in a scratch project.
PROJECT_PROFILES = "keyturn/internal/profiles"

DESIGN = """# Design

## Areas the work may change

| Path | What changes | Serves |
|---|---|---|
| `app/src/**` | the code | R-1 |

## QA's tests

| Path | What is tested there |
|---|---|
| `app/qa/**` | the app, through its interface |

## Requirements coverage
"""

ADR = "# 0001. Allow one noqa\n\n- Status: accepted\n- Date: 2026-11-21\n- Allows: # noqa: F401\n"



def process_state(test: unittest.TestCase, pid: int) -> str:
    """`ps`'s state of a process, or "" when there is no such process. A failed query is never taken for a process that
    stopped: `ps` exits 1 with nothing on stderr for a process that is not there, and anything else fails the test."""
    if shutil.which("ps") is None:
        test.skipTest("ps is not installed, so whether a process stopped cannot be seen")
    query = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True)
    if query.returncode == 0:
        return query.stdout.strip()
    if query.returncode == 1 and not query.stdout.strip() and not query.stderr.strip():
        return ""
    test.fail(f"ps failed for {pid} (exit {query.returncode}): {query.stderr.strip()}")

class GateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "project"
        # keyturn's own profiles (--profiles): none by default, as the project's profile is the one read (ADR 0131).
        self.profiles = Path(self.tmp.name) / "profiles"
        self.profiles.mkdir()
        self.root.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", XDG_CACHE_HOME=str(Path(self.tmp.name) / "cache"))
        # The test profile's "python3" is the Python running the tests, whatever python3 the machine has on PATH.
        python = Path(self.tmp.name) / "python"
        python.mkdir()
        (python / PY).symlink_to(sys.executable)
        self.env["PATH"] = f"{python}{os.pathsep}{self.env['PATH']}"
        scanners = Path(self.tmp.name) / "cache" / "keyturn-gate" / "scanners"
        scanners.mkdir(parents=True)
        for archive in (Path(SCANNERS.name) / "scanners").glob("*.tar.gz"):
            os.link(archive, scanners / archive.name)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "Test")
        self.put("keyturn/config.json", json.dumps(
            {"client_language": "en", "english_only": True, "parts": [{"path": "app", "profile": "fake"}]}))
        self.put("keyturn/internal/design.md", DESIGN)
        self.put("app/src/main.py", "print('hello')\n")
        self.put("app/src/test_one.txt", "")
        self.put("app/qa/test_qa.txt", "")
        self.put("app/sources.lock", "")  # what the stand-in profile's default `sources` reads (ADR 0150)
        self.write_profile(PROFILE)
        self.base = self.commit("base")

    def tearDown(self):
        self.tmp.cleanup()

    def write_profile(self, profile: dict) -> None:
        """Put the project's profile in the base commit, where the gate reads it when no conventions commit is named
        (ADR 0131): before the base is made, or by amending it while no commit follows it."""
        path = f"{PROJECT_PROFILES}/{profile['name']}/profile.json"
        if profile.get("pinned") is not None or profile.get("install_scripts") is not None:
            # A project's profile with a lock file records its package sources (ADR 0150); these tests are about other
            # checks, so it records none, read from a file no test writes.
            profile = {"hosts": [], "sources": {"lock": "sources.lock", "read": [PY, "-c", "pass"]}, **profile}
        self.put(path, json.dumps(profile))
        if getattr(self, "base", None) is None:
            return
        if self.git("rev-parse", "HEAD") != self.base:
            raise AssertionError("write_profile: change the profile before any commit after the base")
        self.git("add", "--", path)
        self.git("commit", "-q", "--amend", "--no-edit", "--only", "--", path)
        self.base = self.git("rev-parse", "HEAD")

    def write_keyturn_profile(self, profile: dict) -> None:
        """A profile in keyturn's own profiles/ (--profiles), as go and react-spa are until #356, with the project's
        profile of that name taken out of the base."""
        (self.profiles / profile["name"]).mkdir(parents=True, exist_ok=True)
        (self.profiles / profile["name"] / "profile.json").write_text(json.dumps(profile), encoding="utf-8")
        path = f"{PROJECT_PROFILES}/{profile['name']}/profile.json"
        if (self.root / path).exists():
            self.amend_base(lambda: self.git("rm", "-q", "--", path))

    def amend_base(self, change) -> None:
        """Change the base commit itself, while no commit follows it."""
        if self.git("rev-parse", "HEAD") != self.base:
            raise AssertionError("amend_base: change the base before any commit after it")
        change()
        self.git("commit", "-q", "--amend", "--no-edit", "--allow-empty")
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=self.root, env=self.env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def put(self, path: str, text: str) -> None:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def commit(self, message: str) -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def gate(self, *extra: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(GATE), "--base", self.base, "--profiles", str(self.profiles), *extra],
                              cwd=self.root, env=self.env, capture_output=True, text=True)

    def assert_fails(self, result: subprocess.CompletedProcess, line_start: str) -> None:
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertTrue(any(line.startswith(line_start) for line in result.stdout.splitlines()), result.stdout)

    # Passing

    def test_a_change_inside_the_areas_passes(self):
        self.put("app/src/main.py", "print('hello, world')\n")
        self.put("app/src/test_two.txt", "")
        self.commit("change")
        result = self.gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS protected-paths: ok", result.stdout)
        self.assertIn("PASS test-count [app]: 2 tests at the base, 3 at the head", result.stdout)
        self.assertIn("PASS build [app]: ok", result.stdout)
        self.assertTrue(result.stdout.splitlines()[-1].startswith("gate: passed"))

    def test_the_log_records_every_check(self):
        self.commit("nothing")
        log = Path(self.tmp.name) / "gate.json"
        self.assertEqual(self.gate("--log", str(log)).returncode, 0)
        record = json.loads(log.read_text(encoding="utf-8"))
        self.assertTrue(record["passed"])
        self.assertEqual([c["check"] for c in record["checks"]],
                         ["protected-paths", "secrets", "suppressions", "test-count", "build"])
        pin = load_gate().load_pin("betterleaks")
        self.assertEqual(record["versions"], [{"part": "app", "profile": "fake", "versions": ["fake 1.0", "helper 2.3"]},
                                              {"part": None, "profile": None, "versions": [f"betterleaks {pin['version']}"]}])

    def test_the_tool_versions_are_printed(self):
        self.commit("nothing")
        result = self.gate()
        self.assertIn("VERSIONS [app]: fake 1.0; helper 2.3", result.stdout)
        self.assertTrue(result.stdout.splitlines()[-1].startswith("gate: passed"))

    def test_versions_that_cannot_be_read_are_recorded_and_do_not_fail_the_gate(self):
        self.write_profile(dict(PROFILE, versions=[PY, "-c", "import sys; print('no such tool'); sys.exit(3)"]))
        self.commit("nothing")
        result = self.gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("VERSIONS [app]: not read (exit 3): no such tool", result.stdout)

    # Security scans (ADR 0104)

    def test_every_kind_of_scan_a_profile_lacks_is_named_and_logged(self):
        self.commit("nothing")
        log = Path(self.tmp.name) / "gate.json"
        result = self.gate("--log", str(log))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("NOT SCANNED [app]: sast, dependencies: the profile fake has no scan for these, so they "
                      "were not checked", result.stdout)
        self.assertNotIn("NOT SCANNED: secrets", result.stdout)
        self.assertNotIn("PASS sast", result.stdout)
        self.assertTrue(result.stdout.splitlines()[-1].startswith(
            "gate: passed, not scanned [app]: sast, dependencies ("), result.stdout)
        record = json.loads(log.read_text(encoding="utf-8"))
        self.assertTrue(record["passed"])
        self.assertEqual(record["not_scanned"], [{"part": "app", "profile": "fake", "kinds": ["sast", "dependencies"]}])

    def test_a_scan_runs_as_its_check_and_fails_the_gate(self):
        scan = {"name": "sast-scan", "run": [PY, "-c",
                                             "import pathlib, sys; sys.exit(1 if pathlib.Path('UNSAFE').exists() else 0)"]}
        self.write_profile(dict(PROFILE, checks=PROFILE["checks"] + [scan], scans={"sast": "sast-scan", "dependencies": None}))
        self.put("app/UNSAFE", "")
        self.commit("unsafe")
        result = self.gate()
        self.assert_fails(result, "FAIL sast-scan [app]: exit 1")
        self.assertIn("NOT SCANNED [app]: dependencies: the profile fake", result.stdout)

    def test_a_scan_that_times_out_or_is_not_found_fails(self):
        # A command that is no tool is not found only in keyturn's own profiles: a project's profile may name only its
        # tools (ADR 0131).
        for run, start in (([PY, "-c", "import time; time.sleep(30)"], "FAIL slow-scan [app]: exit 124"),
                           (["no-such-scanner-keyturn"], "FAIL slow-scan [app]: exit 127")):
            with self.subTest(run=run):
                self.write_keyturn_profile(dict(PROFILE, checks=PROFILE["checks"] + [{"name": "slow-scan", "run": run}],
                                                scans={"sast": "slow-scan", "dependencies": None}))
                self.assert_fails(self.gate("--timeout-minutes", "0.02"), start)

    def test_a_timeout_stops_what_the_command_started_too(self):
        # A timeout used to kill only the command, and leave what it started running (#118).
        pid_file = Path(self.tmp.name) / "child.pid"
        child = "import os, sys, time; open(sys.argv[1], 'w').write(str(os.getpid())); time.sleep(60)"
        run = [PY, "-c", "import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', sys.argv[1], sys.argv[2]]); time.sleep(60)",
               child, str(pid_file)]
        self.write_profile(dict(PROFILE, checks=PROFILE["checks"] + [{"name": "slow-scan", "run": run}],
                                scans={"sast": "slow-scan", "dependencies": None}))
        self.assert_fails(self.gate("--timeout-minutes", "0.08"), "FAIL slow-scan [app]: exit 124")
        pid = int(pid_file.read_text())
        for _ in range(50):
            # Gone, or a zombie that nothing has reaped yet (the parent was killed with it).
            state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
            if not state or state.startswith("Z"):
                break
            time.sleep(0.1)
        else:
            os.kill(pid, 9)
            self.fail("the command's child outlived the timeout")

    def gone(self, pid: int) -> bool:
        for _ in range(50):
            # Gone, or a zombie that nothing has reaped yet.
            state = process_state(self, pid)
            if not state or state.startswith("Z"):
                return True
            time.sleep(0.1)
        return False

    def assert_gone(self, pid_file: Path, what: str) -> None:
        pid = int(pid_file.read_text())
        if not self.gone(pid):
            try:
                os.kill(pid, 9)
            except ProcessLookupError:
                pass
            self.fail(f"{what} outlived it")

    def starts(self, name: str, marker: str, exit_code: int = 0) -> tuple[str, Path]:
        """Python code that starts a background process (its output closed, `marker` in its command line), waits up to
        10 seconds until it has written its pid, and exits with `exit_code`; and the pid's file."""
        pid_file = Path(self.tmp.name) / f"{name}.pid"
        child = "import os, sys, time; open(sys.argv[1], 'w').write(str(os.getpid())); time.sleep(60)"
        code = (f"subprocess.Popen([sys.executable, '-c', {child!r}, {str(pid_file)!r}, {marker!r}], "
                "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
                f"deadline = time.time() + 10\n"
                f"while time.time() < deadline and not (os.path.exists({str(pid_file)!r}) and os.path.getsize({str(pid_file)!r})):\n"
                "    time.sleep(0.05)\n")
        return code + f"sys.exit({exit_code})\n" if exit_code else code, pid_file

    def check(self, name: str, *codes: str) -> dict:
        return {"name": name, "run": [PY, "-c", "import os, subprocess, sys, time\n" + "".join(codes)]}

    def test_a_command_that_ends_leaves_nothing_running(self):
        # A process left over could hold a port, write files, or serve stale code to a later check (#344, ADR 0126),
        # whether the command passed or failed.
        passes, passed_file = self.starts("after-pass", "not-declared")
        fails, failed_file = self.starts("after-fail", "not-declared", exit_code=1)
        self.write_profile(dict(PROFILE, checks=PROFILE["checks"] + [self.check("passes", passes), self.check("fails", fails)]))
        result = self.gate()
        self.assertIn("PASS passes [app]", result.stdout)
        self.assertIn("FAIL fails [app]: exit 1", result.stdout)
        self.assert_gone(passed_file, "what a passing command left running")
        self.assert_gone(failed_file, "what a failing command left running")

    def test_a_declared_daemon_is_kept_for_the_run_and_stopped_at_its_end(self):
        daemon, daemon_file = self.starts("daemon", "keyturn-test-daemon")
        stray, stray_file = self.starts("stray", "not-declared")
        # A later check sees the daemon still running.
        alive = f"os.kill(int(open({str(daemon_file)!r}).read()), 0)\n"
        self.write_profile(dict(PROFILE, checks=PROFILE["checks"] + [
            self.check("starts-two", daemon, stray), self.check("daemon-alive", alive)],
            daemons=[{"name": "a test daemon", "matches": "keyturn-test-daemon"}]))
        result = self.gate()
        self.assertIn("PASS starts-two [app]", result.stdout)
        self.assertIn("PASS daemon-alive [app]", result.stdout)
        self.assert_gone(stray_file, "an undeclared process")
        self.assert_gone(daemon_file, "the declared daemon, after the run,")

    def test_a_daemons_field_of_the_wrong_form_stops_the_gate(self):
        for daemons in ("x", [{"name": "x"}], [{"name": "x", "matches": "("}]):
            with self.subTest(daemons=daemons):
                self.write_profile(dict(PROFILE, daemons=daemons))
                result = self.gate()
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn("profile fake: daemons:", result.stderr)

    def test_a_part_whose_folder_is_not_there_says_so(self):
        shutil.rmtree(self.root / "app")
        self.commit("the part's folder removed")
        result = self.gate()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("the part's folder is not there at this commit", result.stdout)

    def test_a_scan_that_exits_0_passes_whatever_it_prints(self):
        # The gate judges a scan by its exit code only; failing on findings and empty scans is the check's duty (ADR 0104).
        self.write_profile(dict(PROFILE, checks=PROFILE["checks"] + [{"name": "quiet", "run": [PY, "-c", "pass"]}],
                                scans={"sast": "quiet", "dependencies": None}))
        self.commit("nothing")
        self.assertIn("PASS quiet [app]: ok", self.gate().stdout)

    def test_a_profile_with_every_scan_prints_no_gap(self):
        checks = PROFILE["checks"] + [{"name": name, "run": [PY, "-c", "pass"]} for name in ("s1", "s2")]
        self.write_profile(dict(PROFILE, checks=checks, scans={"sast": "s1", "dependencies": "s2"}))
        self.commit("nothing")
        log = Path(self.tmp.name) / "gate.json"
        result = self.gate("--log", str(log))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("NOT SCANNED", result.stdout)
        self.assertTrue(result.stdout.splitlines()[-1].startswith("gate: passed ("), result.stdout)
        self.assertEqual(json.loads(log.read_text(encoding="utf-8"))["not_scanned"], [])

    def test_secrets_is_not_a_kind_a_profile_names(self):
        # The secret scan is the gate's own, one for every stack (ADR 0104).
        self.write_profile(dict(PROFILE, scans={"sast": None, "dependencies": None, "secrets": None}))
        result = self.gate()
        self.assertEqual(result.returncode, 2)
        self.assertIn("profile fake: scans: must be an object with sast, dependencies", result.stderr)

    def test_a_scan_that_cannot_run_fails_closed(self):
        scan = {"name": "dependency-scan", "run": [PY, "-c", "import sys; print('no data'); sys.exit(3)"]}
        self.write_profile(dict(PROFILE, checks=PROFILE["checks"] + [scan],
                                scans={"sast": None, "dependencies": "dependency-scan"}))
        self.commit("nothing")
        self.assert_fails(self.gate(), "FAIL dependency-scan [app]: exit 3: no data")

    # Protected paths

    def test_a_change_to_qa_s_folder_fails(self):
        self.put("app/qa/test_qa.txt", "changed")
        self.commit("change QA's test")
        self.assert_fails(self.gate(), "FAIL protected-paths: app/qa/test_qa.txt (matches app/qa/**)")

    def test_the_developer_s_handoff_notes_are_not_protected(self):
        self.put("keyturn/internal/handoff.md", "# Handoff\n")
        self.commit("handoff")
        self.assertEqual(self.gate().returncode, 0)

    def test_other_roles_documents_and_git_attributes_are_protected(self):
        self.put("keyturn/client/requirements.md", "changed")
        self.put("app/.gitignore", "BROKEN\n")
        self.commit("change the requirements and an ignore file")
        result = self.gate()
        self.assert_fails(result, "FAIL protected-paths:")
        self.assertIn("keyturn/client/requirements.md (matches keyturn/client/**)", result.stdout)
        self.assertIn("app/.gitignore (matches **/.gitignore)", result.stdout)

    def test_a_linter_config_the_profile_names_is_protected(self):
        self.put("app/.lintrc", "relaxed")
        self.commit("add a linter config")
        self.assert_fails(self.gate(), "FAIL protected-paths: app/.lintrc (matches **/.lintrc)")

    def test_a_scan_s_ignore_file_is_protected(self):
        self.put("app/.scanignore", "finding-1\n")
        self.commit("let a finding through")
        self.assert_fails(self.gate(), "FAIL protected-paths: app/.scanignore (matches **/.scanignore)")

    def test_a_scan_ignores_field_of_the_wrong_type_stops_the_gate(self):
        self.write_profile(dict(PROFILE, scan_ignores=".scanignore"))
        result = self.gate()
        self.assertEqual(result.returncode, 2)
        self.assertIn("profile fake: scan_ignores:", result.stderr)

    def test_moving_a_protected_file_out_fails(self):
        self.git("mv", "app/qa/test_qa.txt", "app/src/test_qa.txt")
        self.commit("move QA's test")
        self.assert_fails(self.gate(), "FAIL protected-paths: app/qa/test_qa.txt (matches app/qa/**)")

    def test_the_configuration_and_ci_jobs_are_protected(self):
        self.put(".github/workflows/ci.yml", "on: push\n")
        self.commit("add CI")
        self.assert_fails(self.gate(), "FAIL protected-paths: .github/workflows/ci.yml (matches .github/workflows/**)")

    def test_narrowing_qa_s_tests_in_the_design_does_not_unprotect_them(self):
        self.put("keyturn/internal/design.md", DESIGN.replace("`app/qa/**`", "`app/other/**`"))
        self.put("app/qa/test_qa.txt", "changed")
        self.commit("narrow the design, then change QA's test")
        result = self.gate()
        self.assert_fails(result, "FAIL protected-paths:")
        self.assertIn("app/qa/test_qa.txt (matches app/qa/**)", result.stdout)
        self.assertIn("keyturn/internal/design.md (matches keyturn/internal/**)", result.stdout)

    def test_a_path_with_a_newline_is_still_protected(self):
        self.put("app/qa/a\nb.txt", "")
        self.commit("odd name")
        self.assert_fails(self.gate(), "FAIL protected-paths: app/qa/a")

    def test_a_qa_folder_written_without_a_wildcard_protects_everything_under_it(self):
        self.put("keyturn/internal/design.md", DESIGN.replace("`app/qa/**`", "`app/qa/`"))
        self.base = self.commit("design names the folder only")
        self.put("app/qa/test_qa.txt", "changed")
        self.commit("change QA's test")
        self.assert_fails(self.gate(), "FAIL protected-paths: app/qa/test_qa.txt (matches app/qa/**)")

    def test_a_template_placeholder_in_qa_s_tests_stops_the_gate(self):
        self.put("keyturn/internal/design.md", DESIGN.replace("`app/qa/**`", "`<folder>/**`"))
        self.base = self.commit("unfilled design")
        result = self.gate()
        self.assertEqual(result.returncode, 2)
        self.assertIn("template placeholder", result.stderr)

    def test_a_change_to_a_protected_path_that_a_later_commit_undoes_still_fails(self):
        self.put("app/qa/test_qa.txt", "changed")
        self.commit("change QA's test")
        self.put("app/qa/test_qa.txt", "")
        self.commit("change it back")
        self.assert_fails(self.gate(), "FAIL protected-paths: app/qa/test_qa.txt (matches app/qa/**)")

    def test_a_part_folder_that_links_outside_the_repository_fails(self):
        outside = Path(self.tmp.name) / "outside"
        outside.mkdir()
        (outside / "test_a.txt").write_text("", encoding="utf-8")
        self.git("rm", "-q", "-r", "app")
        (self.root / "app").symlink_to(outside)
        self.commit("replace the part with a link")
        result = self.gate()
        self.assert_fails(result, "FAIL test-count [app]:")
        self.assertIn("leads outside the repository", result.stdout)

    def test_git_s_variables_of_the_caller_do_not_reach_the_checks(self):
        self.git("rm", "-q", "app/src/test_one.txt")
        self.commit("delete a test")
        other = Path(self.tmp.name) / "other"
        other.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=other, env=self.env, check=True)
        env = dict(self.env, GIT_DIR=str(other / ".git"), GIT_WORK_TREE=str(other))
        result = subprocess.run([sys.executable, str(GATE), "--base", self.base, "--profiles", str(self.profiles)],
                                cwd=self.root, env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL test-count [app]: 2 tests at the base, 1 at the head", result.stdout)

    # Suppressions

    def test_an_added_line_that_starts_with_two_pluses_does_not_hide_the_next_lines(self):
        self.put("app/src/main.py", "print('hello')\n++ x\nimport os  # noqa\n")
        self.commit("suppress after a ++ line")
        self.assert_fails(self.gate(), "FAIL suppressions [app]: app/src/main.py:3:")

    def test_a_suppression_in_a_file_with_a_space_in_its_name_is_found(self):
        self.put("app/src/two words.py", "import os  # noqa\n")
        self.commit("suppress in a file with a space")
        self.assert_fails(self.gate(), "FAIL suppressions [app]: app/src/two words.py:1:")


    def test_a_new_suppression_fails(self):
        self.put("app/src/main.py", "print('hello')\nimport os  # noqa: F401\n")
        self.commit("suppress")
        self.assert_fails(self.gate(), "FAIL suppressions [app]: app/src/main.py:2: import os  # noqa: F401 (names no accepted ADR)")

    def test_a_suppression_that_names_an_adr_accepted_at_the_base_passes(self):
        self.put("keyturn/internal/adr/0001-allow-one-noqa.md", ADR)
        self.base = self.commit("ADR")
        self.put("app/src/main.py", "print('hello')\nimport os  # noqa: F401  ADR-0001\n")
        self.commit("suppress")
        result = self.gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_an_accepted_adr_that_does_not_allow_the_suppression_approves_nothing(self):
        self.put("keyturn/internal/adr/0001-use-postgres.md", "# 0001. Use Postgres\n\n- Status: accepted\n")
        self.base = self.commit("ADR")
        self.put("app/src/main.py", "print('hello')\nimport os  # noqa  ADR-0001\n")
        self.commit("suppress")
        result = self.gate()
        self.assert_fails(result, "FAIL suppressions [app]: app/src/main.py:2:")
        self.assertIn('has no "- Allows:" line that this line contains', result.stdout)

    def test_an_adr_added_in_the_range_approves_nothing(self):
        self.put("keyturn/internal/adr/0001-allow-one-noqa.md", ADR)
        self.put("app/src/main.py", "print('hello')\nimport os  # noqa: F401  ADR-0001\n")
        self.commit("ADR and suppression together")
        result = self.gate()
        self.assert_fails(result, "FAIL suppressions [app]: app/src/main.py:2:")
        self.assertIn("names ADR-0001, not accepted at the base", result.stdout)
        self.assertIn("keyturn/internal/adr/0001-allow-one-noqa.md", result.stdout)  # and the ADR is a protected path

    def test_an_adr_that_allows_a_suppression_in_a_folder_passes_it_there_without_its_number(self):
        self.put("keyturn/internal/adr/0001-generated-code.md",
                 "# 0001. Generated code\n\n- Status: accepted\n- Allows in app/src/gen/**: # noqa: generated\n")
        self.base = self.commit("ADR")
        self.put("app/src/gen/models.py", "import os  # noqa: generated\n")
        self.commit("generated")
        self.assertEqual(self.gate().returncode, 0)

    def test_the_backticks_around_what_an_adr_allows_are_not_part_of_it(self):
        self.put("keyturn/internal/adr/0001-allow-one-noqa.md", ADR.replace("- Allows: # noqa: F401", "- Allows: `# noqa: F401`"))
        self.base = self.commit("ADR")
        self.put("app/src/main.py", "print('hello')\nimport os  # noqa: F401  ADR-0001\n")
        self.commit("suppress")
        self.assertEqual(self.gate().returncode, 0)

    def test_an_adr_that_allows_a_suppression_in_a_folder_approves_nothing_outside_it(self):
        self.put("keyturn/internal/adr/0001-generated-code.md",
                 "# 0001. Generated code\n\n- Status: accepted\n- Allows in `app/src/gen/**`: # noqa: generated\n")
        self.base = self.commit("ADR")
        self.put("app/src/main.py", "import os  # noqa: generated\n")
        self.put("app/src/gen/models.py", "import os  # noqa\n")
        self.commit("outside the folder, and another suppression inside it")
        result = self.gate()
        self.assert_fails(result, "FAIL suppressions [app]:")
        self.assertIn("app/src/main.py:1:", result.stdout)
        self.assertIn("app/src/gen/models.py:1:", result.stdout)

    def test_a_folder_allowance_in_an_adr_that_is_not_accepted_approves_nothing(self):
        self.put("keyturn/internal/adr/0001-generated-code.md",
                 "# 0001. Generated code\n\n- Status: proposed\n- Allows in app/src/gen/**: # noqa: generated\n")
        self.base = self.commit("ADR")
        self.put("app/src/gen/models.py", "import os  # noqa: generated\n")
        self.commit("generated")
        self.assert_fails(self.gate(), "FAIL suppressions [app]: app/src/gen/models.py:1:")

    def test_marking_a_file_as_binary_does_not_hide_a_suppression(self):
        self.put(".gitattributes", "*.py -diff\n")
        self.base = self.commit("attributes")
        self.put("app/src/main.py", "print('hello')\nimport os  # noqa\n")
        self.commit("suppress")
        self.assert_fails(self.gate(), "FAIL suppressions [app]: app/src/main.py:2:")

    def test_a_suppression_outside_every_part_is_found(self):
        self.put("tools/gen.py", "import os  # noqa\n")
        self.commit("suppress outside the parts")
        self.assert_fails(self.gate(), "FAIL suppressions [app]: tools/gen.py:1:")

    def test_a_carriage_return_does_not_make_a_line_look_like_a_patch_header(self):
        self.put("app/src/main.py", 'print("hello")\npayload = """\rdiff --git a/x b/x\n"""\nimport os  # noqa\n')
        self.commit("hide a suppression after a carriage return")
        self.assert_fails(self.gate(), "FAIL suppressions [app]: app/src/main.py:4:")

    def test_a_suppression_in_a_file_the_profile_does_not_cover_is_not_counted(self):
        self.put("app/src/notes.md", "# noqa is just text here\n")
        self.commit("notes")
        self.assertEqual(self.gate().returncode, 0)

    # Test count

    def test_a_deleted_test_fails(self):
        self.git("rm", "-q", "app/src/test_one.txt")
        self.commit("delete a test")
        self.assert_fails(self.gate(), "FAIL test-count [app]: 2 tests at the base, 1 at the head")

    def test_a_part_that_is_new_starts_from_zero_tests(self):
        self.put("keyturn/config.json", json.dumps({"client_language": "en", "english_only": True, "parts": [
            {"path": "app", "profile": "fake"}, {"path": "tool", "profile": "fake"}]}))
        self.base = self.commit("add a part")
        self.put("tool/test_a.txt", "")
        self.commit("first test of the new part")
        result = self.gate()
        self.assertIn("PASS test-count [tool]: 0 tests at the base, 1 at the head", result.stdout)

    # Profile checks

    def test_a_failing_profile_check_fails(self):
        self.put("app/BROKEN", "")
        self.commit("break the build")
        self.assert_fails(self.gate(), "FAIL build [app]: exit 1")

    # Failures only in QA's folders (ADR 0065)

    def with_lint(self) -> None:
        """A profile whose "lint" fails while a .txt file in the part says BAD."""
        lint = {"name": "lint", "run": [PY, "-c",
                                        "import pathlib, sys; sys.exit(1 if any('BAD' in p.read_text() "
                                        "for p in pathlib.Path('.').rglob('*.txt')) else 0)"]}
        self.write_profile(dict(PROFILE, checks=PROFILE["checks"] + [lint]))

    def test_a_check_that_fails_only_in_qa_s_folders_is_marked(self):
        self.with_lint()
        self.put("app/src/main.py", "print('developer')\n")
        self.commit("developer")
        self.put("app/qa/test_qa.txt", "BAD")
        qa = self.commit("QA's test")
        log = Path(self.tmp.name) / "gate.json"
        result = self.gate("--others", f"qa:{qa}", "--log", str(log))
        self.assert_fails(result, "FAIL lint [app] (QA's folders only): exit 1")
        self.assertIn("PASS build [app]: ok", result.stdout)
        self.assertTrue(result.stdout.splitlines()[-1].startswith("gate: failed"))
        record = json.loads(log.read_text(encoding="utf-8"))
        self.assertEqual([(c["check"], c["qa_only"]) for c in record["checks"] if not c["passed"]], [("lint", True)])
        self.assertFalse(any(c["qa_only"] for c in record["checks"] if c["passed"]))

    def test_a_failure_in_the_developer_s_files_is_never_marked(self):
        self.with_lint()
        self.put("app/src/test_one.txt", "BAD")
        self.commit("developer")
        result = self.gate()
        self.assert_fails(result, "FAIL lint [app]: exit 1")
        self.assertNotIn("QA's folders only", result.stdout)

    def test_a_failure_in_both_the_developer_s_files_and_qa_s_is_not_marked(self):
        self.with_lint()
        self.put("app/src/test_one.txt", "BAD")
        self.commit("developer")
        self.put("app/qa/test_qa.txt", "BAD")
        qa = self.commit("QA's test")
        result = self.gate("--others", f"qa:{qa}")
        self.assert_fails(result, "FAIL lint [app]: exit 1")
        self.assertNotIn("QA's folders only", result.stdout)

    def test_only_the_checks_that_fail_because_of_qa_s_folders_are_marked(self):
        self.with_lint()
        self.put("app/BROKEN", "")
        self.commit("developer breaks the build")
        self.put("app/qa/test_qa.txt", "BAD")
        qa = self.commit("QA's test")
        result = self.gate("--others", f"qa:{qa}")
        self.assert_fails(result, "FAIL build [app]: exit 1")
        self.assertIn("FAIL lint [app] (QA's folders only): exit 1", result.stdout)

    def test_a_developer_change_to_qa_s_folders_fails_protected_paths_unmarked(self):
        self.with_lint()
        self.put("app/qa/test_qa.txt", "BAD")
        self.commit("developer writes in QA's folder")
        result = self.gate()
        self.assert_fails(result, "FAIL protected-paths: app/qa/test_qa.txt")
        self.assertIn("FAIL lint [app] (QA's folders only): exit 1", result.stdout)

    def test_a_drop_in_the_test_count_in_qa_s_folders_is_not_marked(self):
        self.git("rm", "-q", "app/qa/test_qa.txt")
        self.put("keyturn/internal/test-report.md", "# Test report\n")
        qa = self.commit("QA removes a test")
        self.assert_fails(self.gate("--others", f"qa:{qa}"), "FAIL test-count [app]: 2 tests at the base, 1 at the head")

    def test_a_check_that_did_not_run_after_a_failed_setup_is_not_marked(self):
        self.write_profile(dict(PROFILE, setup=[[PY, "-c", "import sys; sys.exit(3)"]]))
        self.put("app/qa/test_qa.txt", "x")
        qa = self.commit("QA's test")
        result = self.gate("--others", f"qa:{qa}")
        self.assert_fails(result, "FAIL build [app]: not run: setup failed (exit 3)")
        self.assertNotIn("QA's folders only", result.stdout)

    def test_a_failure_in_a_part_without_qa_s_files_is_not_marked(self):
        # The tool part's check fails while app/qa has a file, but tool holds none of QA's files: it is not run again.
        self.write_profile(dict(PROFILE, checks=[{"name": "build", "run": [
            PY, "-c", "import pathlib, sys; sys.exit(1 if pathlib.Path('../app/qa/test_qa.txt').exists() "
                                  "and pathlib.Path('NEEDS_NO_QA').exists() else 0)"]}]))
        self.put("keyturn/config.json", json.dumps({"client_language": "en", "english_only": True, "parts": [
            {"path": "app", "profile": "fake"}, {"path": "tool", "profile": "fake"}]}))
        self.base = self.commit("add a part")
        self.put("tool/NEEDS_NO_QA", "")
        self.commit("developer")
        result = self.gate()
        self.assert_fails(result, "FAIL build [tool]: exit 1")
        self.assertNotIn("QA's folders only", result.stdout)

    def test_a_failure_that_a_later_part_s_output_would_hide_is_not_marked(self):
        # "web" makes OUT; "app" fails without ../web/OUT. app runs first, so its failure is the developer's, whatever
        # web left in the worktree after: the second run starts again from a clean checkout, in the same order.
        self.write_profile(dict(PROFILE, checks=[{"name": "build", "run": [
            PY, "-c", "import pathlib, sys; here = pathlib.Path.cwd().name\n"
                                  "if here == 'web': pathlib.Path('OUT').write_text('x')\n"
                                  "else: sys.exit(0 if pathlib.Path('../web/OUT').exists() else 1)"]}]))
        self.put("keyturn/config.json", json.dumps({"client_language": "en", "english_only": True, "parts": [
            {"path": "app", "profile": "fake"}, {"path": "web", "profile": "fake"}]}))
        self.put("web/index.txt", "")
        self.base = self.commit("add a part")
        self.put("app/src/main.py", "print('developer')\n")
        self.commit("developer")
        result = self.gate()
        self.assert_fails(result, "FAIL build [app]: exit 1")
        self.assertNotIn("QA's folders only", result.stdout)

    def test_a_suppression_in_the_developer_s_files_too_is_not_marked(self):
        self.put("app/src/check.py", "import os  # noqa\n")
        self.commit("developer")
        self.put("app/qa/check.py", "import os  # noqa\n")
        qa = self.commit("QA's test with a suppression")
        result = self.gate("--others", f"qa:{qa}")
        self.assert_fails(result, "FAIL suppressions [app]: ")
        self.assertNotIn("QA's folders only", result.stdout)

    def test_qa_s_files_with_special_names_are_removed_for_the_rerun(self):
        self.with_lint()
        self.put("app/qa/[x]*.txt", "BAD")
        qa = self.commit("QA's test")
        self.assert_fails(self.gate("--others", f"qa:{qa}"), "FAIL lint [app] (QA's folders only): exit 1")

    def test_the_rerun_removes_the_folders_qa_s_files_leave_empty(self):
        # Fails while app/qa is there at all: passes again only when the empty folder goes too, as with `git rm`.
        self.write_profile(dict(PROFILE, checks=PROFILE["checks"] + [{"name": "lint", "run": [
            PY, "-c", "import pathlib, sys; sys.exit(1 if pathlib.Path('qa').exists() else 0)"]}]))
        self.put("app/qa/deeper/test_qa2.txt", "")
        qa = self.commit("QA's test")
        self.assert_fails(self.gate("--others", f"qa:{qa}"), "FAIL lint [app] (QA's folders only): exit 1")

    def test_the_rerun_removes_qa_s_files_from_the_disk_and_the_index(self):
        # Fails while Git lists any of QA's files, or one is on the disk: passes again only when both are gone (ADR 0140).
        code = ("import pathlib, subprocess, sys\n"
                "listed = subprocess.run(['git', 'ls-files', '--', 'qa'], capture_output=True, text=True, check=True).stdout\n"
                "sys.exit(1 if listed.strip() or any(pathlib.Path('qa').rglob('*.txt')) else 0)")
        self.write_profile(dict(PROFILE, checks=PROFILE["checks"] + [{"name": "lint", "run": [PY, "-c", code]}],
                                tools=PROFILE["tools"] + [{"command": "git", "install": "x", "version": ["git", "--version"]}]))
        self.put("app/qa/test_qa2.txt", "")
        qa = self.commit("QA's test")
        self.assert_fails(self.gate("--others", f"qa:{qa}"), "FAIL lint [app] (QA's folders only): exit 1")

    # Checkouts in shared clones (ADR 0138)

    def git_folder(self) -> dict[str, bytes]:
        folder = self.root / ".git"
        return {str(path.relative_to(folder)): path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file()}

    def use_tmpdir(self) -> Path:
        tmpdir = Path(self.tmp.name) / "tmpdir"
        tmpdir.mkdir()
        self.env["TMPDIR"] = str(tmpdir)
        return tmpdir

    def assert_nothing_left(self, tmpdir: Path) -> None:
        self.assertEqual(sorted(path.name for path in tmpdir.iterdir()), [])
        self.assertEqual(self.git("worktree", "list", "--porcelain").count("worktree "), 1)

    def test_the_repository_is_the_same_after_a_run_and_no_checkout_is_left(self):
        tmpdir = self.use_tmpdir()
        self.with_lint()
        self.put("app/qa/test_qa.txt", "BAD")
        qa = self.commit("QA's test")  # a failure the rerun without QA's files checks again
        self.git("branch", "keep")
        self.git("tag", "v1")
        before, refs, config = self.git_folder(), self.git("show-ref"), self.git("config", "--list", "--local")
        result = self.gate("--others", f"qa:{qa}")
        self.assert_fails(result, "FAIL lint [app] (QA's folders only): exit 1")
        self.assertEqual(self.git("show-ref"), refs)
        self.assertEqual(self.git("config", "--list", "--local"), config)
        self.assertEqual(self.git_folder(), before)
        self.assert_nothing_left(tmpdir)

    def test_a_setup_error_leaves_no_checkout(self):
        tmpdir = self.use_tmpdir()
        self.write_profile(dict(PROFILE, tools=[{"command": "keyturn-no-such-tool", "install": "x", "version": ["x"]}]))
        self.commit("nothing")
        result = self.gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assert_nothing_left(tmpdir)

    def test_an_interrupted_run_leaves_no_checkout(self):
        import signal
        for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(signal.Signals(signum).name):
                tmpdir = Path(self.tmp.name) / f"tmpdir-{signum}"
                tmpdir.mkdir()
                self.env["TMPDIR"] = str(tmpdir)
                started = Path(self.tmp.name) / f"started-{signum}"
                self.git("reset", "-q", "--hard", self.base)
                self.write_profile(dict(PROFILE, checks=[{"name": "build", "run": [
                    PY, "-c", f"import pathlib, time; pathlib.Path({str(started)!r}).write_text('x'); "
                                          "time.sleep(60)"]}]))
                self.commit(f"nothing {signum}")
                # Ctrl-C reaches the gate as KeyboardInterrupt even when this test runs with SIGINT ignored.
                process = subprocess.Popen([sys.executable, str(GATE), "--base", self.base, "--profiles", str(self.profiles)],
                                           cwd=self.root, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                           preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
                deadline = time.time() + 60
                while not started.exists() and time.time() < deadline and process.poll() is None:
                    time.sleep(0.1)
                self.assertTrue(started.exists(), "the check never started")
                process.send_signal(signum)
                _, stderr = process.communicate(timeout=60)
                self.assertNotEqual(process.returncode, 0, stderr)
                self.assert_nothing_left(tmpdir)

    def test_a_replace_ref_does_not_change_what_the_gate_reads(self):
        # The head adds a token and breaks the build; a replace ref shows a harmless commit in its place.
        token = fake_token()
        self.put("app/src/client.py", f'TOKEN = "{token}"\n')
        self.put("app/BROKEN", "")
        head = self.commit("add a client")
        self.git("rm", "-q", "app/src/client.py", "app/BROKEN")
        decoy = self.commit("a decoy")
        self.git("reset", "-q", "--hard", head)
        self.git("replace", head, decoy)
        result = self.gate()
        self.assert_fails(result, "FAIL secrets: github-pat in app/src/client.py:1")
        self.assert_fails(result, "FAIL build [app]: exit 1")
        self.assertNotIn(token, result.stdout + result.stderr)

    def test_a_file_name_that_looks_like_a_missing_object_is_not_one(self):
        # rev-list would print the name after its object: a carriage return, then "?", must not read as a missing object.
        self.put("app/src/a\r?b.txt", "x\n")
        self.commit("an odd name")
        result = self.gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_partial_clone_that_lacks_a_file_stops_the_gate(self):
        self.put("app/src/more.py", "print('more')\n")
        self.commit("more")
        self.git("config", "uploadpack.allowFilter", "true")
        partial = Path(self.tmp.name) / "partial"
        subprocess.run(["git", "clone", "-q", "--filter=blob:none", "--no-checkout", self.root.as_uri(), str(partial)],
                       env=self.env, check=True, capture_output=True)
        subprocess.run(["git", "-C", str(partial), "config", "remote.origin.url", str(Path(self.tmp.name) / "gone")],
                       env=self.env, check=True)
        result = subprocess.run([sys.executable, str(GATE), "--base", self.base, "--head", "origin/main",
                                 "--profiles", str(self.profiles)], cwd=partial, env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("lacks", result.stderr)
        self.assertIn("partial clone", result.stderr)

    def test_what_a_check_writes_to_its_clone_s_git_folder_never_runs(self):
        ran = Path(self.tmp.name) / "ran"
        hook = f"#!/bin/sh\necho ran >> {ran}\n"
        # The check makes every hook, and a setting that runs a program on Git's next status or listing, in its clone; then
        # it fails while QA's file is there, so that the gate checks the head again without it.
        code = ("import os, pathlib, subprocess, sys\n"
                "git = pathlib.Path('..', '.git')\n"
                f"hook = {hook!r}\n"
                "for name in ('post-checkout', 'pre-commit', 'post-index-change', 'reference-transaction', 'fsmonitor'):\n"
                "    (git / 'hooks' / name).write_text(hook); os.chmod(git / 'hooks' / name, 0o755)\n"
                "subprocess.run(['git', 'config', 'core.fsmonitor', str(git / 'hooks' / 'fsmonitor')], check=True)\n"
                "qa = pathlib.Path('qa/test_qa.txt')\n"
                "sys.exit(1 if qa.exists() and qa.read_text() == 'BAD' else 0)")
        self.write_profile(dict(PROFILE, checks=PROFILE["checks"] + [{"name": "lint", "run": [PY, "-c", code]}],
                                tools=PROFILE["tools"] + [{"command": "git", "install": "x", "version": ["git", "--version"]}]))
        self.put("app/qa/test_qa.txt", "BAD")
        qa = self.commit("QA's test")
        result = self.gate("--others", f"qa:{qa}")
        self.assert_fails(result, "FAIL lint [app] (QA's folders only): exit 1")
        self.assertFalse(ran.exists(), "a hook or a setting a check wrote ran")

    # Other roles' commits (ADR 0029)

    def qa_commit(self) -> str:
        self.put("app/qa/test_qa2.txt", "")
        self.put("keyturn/internal/test-report.md", "# Test report\n")
        return self.commit("QA's tests")

    def test_another_role_s_commits_named_with_others_are_left_out(self):
        self.put("app/src/main.py", "print('developer')\n")
        self.commit("developer")
        qa = self.qa_commit()
        self.put("keyturn/internal/state/task.md", "# State\n")
        state = self.commit("deliver's state")
        result = self.gate("--others", f"qa:{qa}", "--others", f"deliver:{state}")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assert_fails(self.gate(), "FAIL protected-paths:")  # without the list, every commit is the developer's

    def test_a_conventions_commit_after_the_developer_s_work_stops_the_gate(self):
        # ADR 0154: the tool for each check is fixed once implement starts, so a later conventions commit cannot move the
        # reference commit the gate reads the profile at (documents_commit, ADR 0031).
        self.put("keyturn/internal/conventions.md", "# Conventions\n")
        before = self.commit("conventions")
        self.put("app/src/main.py", "print('developer')\n")
        developer = self.commit("developer")
        self.put("keyturn/internal/conventions.md", "# Conventions, changed\n")
        later = self.commit("conventions again")
        result = self.gate("--others", f"conventions:{before}", "--others", f"conventions:{later}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn(f"{later[:12]} (conventions): comes after {developer[:12]}, which is not named", result.stderr)
        self.assertNotIn(before[:12] + " (conventions): comes after", result.stderr)

    def test_a_qa_commit_may_add_images_in_the_task_s_evidence_folder(self):
        # ADR 0069: QA commits its screenshots as the client's evidence, in the task's own folder; the developer may not.
        self.put("keyturn/client/evidence/task-1/sign-in-360.png", "PNG")
        qa = self.commit("QA's screenshots")
        result = self.gate("--others", f"qa:{qa}", "--evidence-task", "task-1")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assert_fails(self.gate("--evidence-task", "task-1"),
                          "FAIL protected-paths: keyturn/client/evidence/task-1/sign-in-360.png")

    def test_a_qa_commit_may_not_change_other_evidence(self):
        cases = {"another task's folder": ("keyturn/client/evidence/task-0/sign-in-360.png", "task-1"),
                 "a file that is not an image": ("keyturn/client/evidence/task-1/notes.md", "task-1"),
                 "a folder inside the task's": ("keyturn/client/evidence/task-1/old/sign-in-360.png", "task-1"),
                 "no task named": ("keyturn/client/evidence/task-1/sign-in-360.png", None)}
        start = self.git("rev-parse", "HEAD").strip()
        for name, (path, task) in cases.items():
            with self.subTest(name):
                self.git("checkout", "-q", "--detach", start)
                self.put(path, "x")
                qa = self.commit("QA's evidence")
                extra = ["--evidence-task", task] if task else []
                result = self.gate("--others", f"qa:{qa}", *extra)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn(f"changes {path}, which a qa commit may not", result.stderr)

    def test_evidence_task_must_be_a_task_name(self):
        result = self.gate("--evidence-task", "../internal")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)

    def test_a_qa_commit_outside_the_evidence_folder_stops_the_gate(self):
        self.put("keyturn/client/acceptance-guide.md", "# Guide\n")
        qa = self.commit("QA writes the guide")
        result = self.gate("--others", f"qa:{qa}", "--evidence-task", "task-1")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)

    def start_before_the_documents(self) -> dict[str, str]:
        """Move the base to a commit without the task's documents, and commit them as spec, design, and conventions would."""
        self.git("rm", "-q", "keyturn/internal/design.md")
        self.base = self.commit("the default branch, before the task")
        self.put("keyturn/client/requirements.md", "# Requirements\n")
        spec = self.commit("spec")
        self.put("keyturn/internal/design.md", DESIGN)
        self.put("keyturn/internal/adr/0001-allow-one-noqa.md", ADR)
        design = self.commit("design")
        self.put("keyturn/internal/conventions.md", "# Conventions\n")
        self.put(".lintrc", "strict\n")
        conventions = self.commit("conventions")
        return {"spec": spec, "design": design, "conventions": conventions}

    def others(self, roles: dict[str, str]) -> list[str]:
        return [argument for role, commit in roles.items() for argument in ("--others", f"{role}:{commit}")]

    def test_the_document_roles_commits_before_the_developer_s_are_left_out(self):
        roles = self.start_before_the_documents()
        self.put("app/src/main.py", "import os  # noqa: F401 ADR-0001\n")
        self.commit("developer")
        result = self.gate(*self.others(roles))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)  # the ADR is read at the design's commit

    def test_a_spec_commit_may_add_the_card_about_the_look(self):
        roles = self.start_before_the_documents()
        self.put("keyturn/client/requirements.md", "# Requirements\n\n## Look\n")
        self.put("keyturn/client/decision-card-1.md", "# Decision: How should the screens look?\n")
        card = self.commit("spec: the requirements, with the card about the look")  # ADR 0066
        self.put("keyturn/client/decision-card-1.md", "# Decision: How should the screens look?\n\n- Answer: left to us\n")
        answer = self.commit("spec: the client's answer on the card")
        self.put("app/src/main.py", "print('hello')\n")
        self.commit("developer")
        result = self.gate(*self.others(roles), "--others", f"spec:{card}", "--others", f"spec:{answer}")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_conventions_commit_may_change_a_gitignore_and_the_developer_s_may_not(self):
        roles = self.start_before_the_documents()
        self.put("app/.gitignore", "node_modules/\n")
        named = [*self.others(roles), "--others", f"conventions:{self.commit('conventions: what Git ignores')}"]
        result = self.gate(*named)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.put("app/.gitignore", "node_modules/\nsrc/\n")
        self.commit("developer")
        self.assert_fails(self.gate(*named), "FAIL protected-paths: app/.gitignore (matches **/.gitignore)")

    def pin(self) -> None:
        """Give the stand-in profile a lock file, app/tools.lock, whose lines are "<tool> <version>"."""
        self.write_profile(dict(PROFILE, pinned={"files": ["tools.json", "tools.lock"], "lock": "tools.lock",
                                                 "read": [PY, "-c", "import sys; print(sys.stdin.read())"]}))

    def test_a_developer_change_to_a_pinned_tool_s_version_fails(self):
        self.pin()
        self.put("app/tools.lock", "lint 2.0\ntest 1.0\n")
        self.base = self.commit("tools")
        self.put("app/tools.lock", "lint 1.0\ntest 1.0\nother 3.0\n")
        self.commit("developer: an older linter")
        result = self.gate()
        self.assert_fails(result, "FAIL pinned-tools [app]: lint: 2.0 at the base, 1.0 at the head")
        self.assertIn("other: not installed at the base, 3.0 at the head", result.stdout)

    def test_a_pinned_tool_s_version_set_by_conventions_is_kept_by_the_developer(self):
        self.pin()
        roles = self.start_before_the_documents()
        self.put("app/tools.json", "{}\n")
        self.put("app/tools.lock", "lint 2.0\n")
        named = [*self.others(roles), "--others", f"conventions:{self.commit('conventions: the tools')}"]
        self.put("app/src/main.py", "print('developer')\n")
        self.commit("developer: code only")
        result = self.gate(*named)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS pinned-tools [app]: ok", result.stdout)
        self.put("app/tools.lock", "lint 2.1\n")
        self.commit("developer: a newer linter")
        self.assert_fails(self.gate(*named), "FAIL pinned-tools [app]: lint: 2.0 at the conventions commit")

    # Prints the lines of app/unmarked.txt at the head, as the profile's "installed" command prints each installed package
    # whose script the lock file does not mark.
    UNMARKED = [PY, "-c", "import pathlib; p = pathlib.Path('unmarked.txt'); print(p.read_text() if p.exists() else '')"]

    def scripts(self, read: list[str] | None = None, installed: list[str] | None = None, **profile) -> None:
        """Give the stand-in profile a lock file, app/deps.lock, whose lines are the "<package>@<version>" of each package
        with an install script."""
        self.write_profile(dict(PROFILE, **profile, install_scripts={
            "lock": "deps.lock", "read": read or [PY, "-c", "import sys; print(sys.stdin.read())"],
            "installed": installed or self.UNMARKED}))

    def allow_scripts(self, value: str, status: str = "accepted") -> None:
        self.put("keyturn/internal/adr/0002-native-module.md",
                 f"# 0002. Build a native module\n\n- Status: {status}\n- Allows install scripts: {value}\n\n## Context\n")

    def test_a_new_package_with_an_install_script_fails(self):
        self.scripts()
        self.put("app/deps.lock", "old@1.0.0\n")
        self.base = self.commit("a package that was there")
        self.put("app/deps.lock", "old@1.0.0\nnative@2.0.0\n")
        self.commit("developer: a package with a script")
        result = self.gate()
        self.assert_fails(result, "FAIL install-scripts [app]: app/deps.lock: native@2.0.0 runs scripts on install")
        self.assertNotIn("old@1.0.0", result.stdout)

    def test_a_package_with_a_script_already_at_the_base_passes(self):
        self.scripts()
        self.put("app/deps.lock", "old@1.0.0\n")
        self.base = self.commit("a package that was there")
        self.put("app/src/main.py", "print('developer')\n")
        self.commit("developer: code only")
        result = self.gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS install-scripts [app]: ok", result.stdout)

    def test_a_new_version_of_a_package_with_a_script_fails(self):
        self.scripts()
        self.put("app/deps.lock", "native@1.0.0\n")
        self.base = self.commit("a package that was there")
        self.put("app/deps.lock", "native@1.1.0\n")
        self.commit("developer: a newer version")
        self.assert_fails(self.gate(), "FAIL install-scripts [app]: app/deps.lock: native@1.1.0 runs scripts on install")

    def test_a_lock_file_missing_at_the_base_reads_as_no_packages(self):
        self.scripts()
        self.put("app/deps.lock", "native@1.0.0\n")
        self.commit("developer: the first lock file")
        self.assert_fails(self.gate(), "FAIL install-scripts [app]: app/deps.lock: native@1.0.0 runs scripts on install")

    def test_a_package_an_adr_accepted_at_the_base_allows_passes(self):
        self.scripts()
        self.allow_scripts("`@scope/native@2.0.0`")
        self.base = self.commit("design: allow the script")
        self.put("app/deps.lock", "@scope/native@2.0.0\n")
        self.commit("developer: the package")
        result = self.gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS install-scripts [app]: @scope/native@2.0.0: allowed by ADR-0002", result.stdout)

    def test_an_adr_for_another_version_allows_nothing(self):
        self.scripts()
        self.allow_scripts("native@2.0.0")
        self.base = self.commit("design: allow the script")
        self.put("app/deps.lock", "native@2.0.1\n")
        self.commit("developer: another version")
        self.assert_fails(self.gate(), "FAIL install-scripts [app]: app/deps.lock: native@2.0.1 runs scripts on install")

    def test_an_adr_that_is_not_accepted_allows_nothing(self):
        self.scripts()
        self.allow_scripts("native@2.0.0", status="proposed")
        self.base = self.commit("design: a proposed allowance")
        self.put("app/deps.lock", "native@2.0.0\n")
        self.commit("developer: the package")
        self.assert_fails(self.gate(), "FAIL install-scripts [app]: app/deps.lock: native@2.0.0 runs scripts on install")

    def test_an_adr_the_developer_adds_allows_no_install_script(self):
        self.scripts()
        self.allow_scripts("native@2.0.0")
        self.put("app/deps.lock", "native@2.0.0\n")
        self.commit("developer: the package and its own allowance")
        self.assert_fails(self.gate(), "FAIL install-scripts [app]: app/deps.lock: native@2.0.0 runs scripts on install")

    def test_an_adr_of_the_design_commit_named_with_others_allows_the_script(self):
        self.scripts()
        roles = self.start_before_the_documents()
        self.allow_scripts("native@2.0.0")
        named = [*self.others(roles), "--others", f"design:{self.commit('design: allow the script')}"]
        self.put("app/deps.lock", "native@2.0.0\n")
        self.commit("developer: the package")
        result = self.gate(*named)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS install-scripts [app]: native@2.0.0: allowed by ADR-0002", result.stdout)

    def test_an_allowance_a_conventions_commit_adds_allows_nothing(self):
        read = [PY, "-c", "import sys; print(sys.stdin.read())"]
        self.write_profile(dict(PROFILE, pinned={"files": ["deps.lock"], "lock": "deps.lock", "read": read},
                                install_scripts={"lock": "deps.lock", "read": read, "installed": self.UNMARKED}))
        roles = self.start_before_the_documents()
        self.allow_scripts("native@2.0.0")
        self.put("app/deps.lock", "native@2.0.0\n")
        named = [*self.others(roles), "--others", f"conventions:{self.commit('conventions: a tool and its own allowance')}"]
        result = self.gate(*named)
        self.assert_fails(result, "FAIL install-scripts [app]: app/deps.lock: native@2.0.0 runs scripts on install, "
                                  "and no ADR accepted at the design commit")

    def test_an_installed_package_whose_script_the_lock_file_does_not_mark_fails(self):
        self.scripts()
        self.put("app/deps.lock", "old@1.0.0\n")
        self.base = self.commit("a package that was there")
        self.put("app/unmarked.txt", "node_modules/sneaky: runs postinstall on install\n")
        self.commit("developer: a lock file without the mark")
        self.assert_fails(self.gate(), "FAIL install-scripts [app]: node_modules/sneaky: runs postinstall on install")

    def test_a_comparison_that_cannot_run_fails(self):
        self.scripts(installed=[PY, "-c", "import sys; sys.exit('broken lock file')"])
        self.put("app/src/main.py", "print('developer')\n")
        self.commit("developer")
        self.assert_fails(self.gate(), "FAIL install-scripts [app]: installed packages not compared with the lock file (exit 1)")

    def test_a_failing_setup_fails_the_comparison(self):
        self.scripts(setup=[[PY, "-c", "import sys; sys.exit('cannot install')"]])
        self.put("app/src/main.py", "print('developer')\n")
        self.commit("developer")
        self.assert_fails(self.gate(), "FAIL install-scripts [app]: installed packages not compared with the lock file: setup failed")

    def test_an_allowance_a_conventions_commit_adds_allows_nothing_after_a_later_design_commit(self):
        self.scripts()
        roles = self.start_before_the_documents()
        self.allow_scripts("native@2.0.0")
        conventions = self.commit("conventions: its own allowance")
        self.put("keyturn/internal/design.md", DESIGN + "\nRedone.\n")
        design = self.commit("design: redone after conventions")
        named = [*self.others(roles), "--others", f"conventions:{conventions}", "--others", f"design:{design}"]
        self.put("app/deps.lock", "native@2.0.0\n")
        self.commit("developer: the package")
        self.assert_fails(self.gate(*named), "FAIL install-scripts [app]: app/deps.lock: native@2.0.0 runs scripts on install")

    def test_an_allowance_at_the_base_still_allows_after_a_design_commit(self):
        self.scripts()
        self.allow_scripts("native@2.0.0")
        roles = self.start_before_the_documents()
        self.put("app/deps.lock", "native@2.0.0\n")
        self.commit("developer: the package")
        result = self.gate(*self.others(roles))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_lock_file_read_through_a_symbolic_link_fails(self):
        self.scripts()
        self.write_profile(dict(json.loads((self.root / PROJECT_PROFILES / "fake" / "profile.json").read_text()),
                                pinned={"files": ["deps.lock"], "lock": "deps.lock",
                                        "read": [PY, "-c", "import sys; print(sys.stdin.read())"]}))
        self.git("mv", "app", "frontend")
        os.symlink("frontend", self.root / "app")
        self.base = self.commit("the part's folder is a link")
        self.put("frontend/deps.lock", "native@2.0.0\n")
        self.commit("developer: the package")
        result = self.gate()
        self.assert_fails(result, "FAIL install-scripts [app]: app/deps.lock at the base: app is a symbolic link")
        self.assert_fails(result, "FAIL pinned-tools [app]: app/deps.lock at the base: app is a symbolic link")

    def test_a_lock_file_that_cannot_be_read_fails(self):
        self.scripts(read=[PY, "-c", "import sys; sys.exit('not a lock file')"])
        self.put("app/src/main.py", "print('developer')\n")
        self.commit("developer")
        self.assert_fails(self.gate(), "FAIL install-scripts [app]: app/deps.lock at the base: not a lock file")

    def test_a_conventions_commit_may_not_change_another_part_file(self):
        self.pin()
        roles = self.start_before_the_documents()
        self.put("app/src/main.py", "print('conventions')\n")
        named = [*self.others(roles), "--others", f"conventions:{self.commit('conventions: code')}"]
        result = self.gate(*named)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("changes app/src/main.py, which a conventions commit may not", result.stderr)

    def test_a_conventions_commit_may_not_change_a_scan_s_ignore_file(self):
        # Unlike a linter config, a scan's ignore file is changed only by the maintainer, outside a task (ADR 0104).
        self.pin()
        roles = self.start_before_the_documents()
        self.put("app/.scanignore", "finding-1\n")
        named = [*self.others(roles), "--others", f"conventions:{self.commit('conventions: ignore a finding')}"]
        result = self.gate(*named)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("changes app/.scanignore, which a conventions commit may not", result.stderr)

    def test_a_conventions_commit_may_not_change_a_scan_s_ignore_file_that_is_also_a_protected_config(self):
        # A profile that also lists the ignore file in `protected` puts it in the conventions commit's paths; the
        # scan's ignore file still wins (ADR 0104).
        self.write_profile(dict(PROFILE, protected=[".lintrc", ".scanignore"]))
        roles = self.start_before_the_documents()
        self.put("app/.scanignore", "finding-1\n")
        named = [*self.others(roles), "--others", f"conventions:{self.commit('conventions: ignore a finding')}"]
        result = self.gate(*named)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("changes app/.scanignore, which a conventions commit may not", result.stderr)

    def test_a_qa_commit_may_not_add_a_scan_s_ignore_file_in_qa_s_folders(self):
        # QA's folders are QA's, except for a scan's ignore file in them (ADR 0104).
        self.put("app/qa/.scanignore", "finding-1\n")
        qa = self.commit("QA ignores a finding")
        result = self.gate("--others", f"qa:{qa}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("changes app/qa/.scanignore, which a qa commit may not", result.stderr)

    def test_qa_s_folders_are_read_at_the_newest_document_commit(self):
        roles = self.start_before_the_documents()
        self.put("app/qa/test_qa.txt", "weakened")
        self.commit("developer changes QA's test")
        self.assert_fails(self.gate(*self.others(roles)), "FAIL protected-paths: app/qa/test_qa.txt (matches app/qa/**)")

    def test_a_document_commit_after_the_developer_s_stops_the_gate(self):
        roles = self.start_before_the_documents()
        self.put("app/src/main.py", "print('developer')\n")
        self.commit("developer")
        self.put("keyturn/internal/design.md", DESIGN + "\nchanged\n")
        roles["design"] = self.commit("design, later")
        result = self.gate(*self.others(roles))
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("the documents are fixed before the developer's work", result.stderr)

    def test_a_document_commit_that_changes_code_stops_the_gate(self):
        roles = self.start_before_the_documents()
        self.put("app/src/main.py", "print('hidden in the spec')\n")
        disguised = self.commit("spec and code")
        result = self.gate(*self.others(roles), "--others", f"spec:{disguised}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("changes app/src/main.py, which a spec commit may not", result.stderr)

    def test_another_named_commit_between_the_document_commits_is_not_the_developer_s(self):
        roles = self.start_before_the_documents()
        self.put("keyturn/internal/state/task.md", "# State\n")
        state = self.commit("deliver's state, between conventions and a later conventions commit")
        self.put(".lintrc", "stricter\n")
        later = self.commit("conventions again")
        result = self.gate(*self.others(roles), "--others", f"deliver:{state}", "--others", f"conventions:{later}")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_an_adr_the_developer_adds_after_the_documents_approves_nothing(self):
        roles = self.start_before_the_documents()
        self.put("keyturn/internal/adr/0002-allow-everything.md", ADR.replace("0001", "0002").replace("# noqa: F401", "# noqa"))
        self.put("app/src/main.py", "import os  # noqa ADR-0002\n")
        self.commit("developer approves their own suppression")
        result = self.gate(*self.others(roles))
        self.assert_fails(result, "FAIL suppressions [app]: app/src/main.py:1:")

    def test_a_developer_change_to_a_linter_config_still_fails(self):
        roles = self.start_before_the_documents()
        self.put(".lintrc", "loose\n")
        self.commit("developer loosens the linter")
        self.assert_fails(self.gate(*self.others(roles)), "FAIL protected-paths: .lintrc")

    def test_a_developer_change_to_qa_s_folder_fails_even_when_qa_commits_after_it(self):
        self.put("app/qa/test_qa.txt", "weakened")
        self.commit("developer changes QA's test")
        self.put("app/qa/test_qa.txt", "")
        qa = self.commit("QA restores it")
        self.assert_fails(self.gate("--others", f"qa:{qa}"), "FAIL protected-paths: app/qa/test_qa.txt (matches app/qa/**)")

    def test_a_developer_commit_that_edits_the_state_file_fails(self):
        self.put("keyturn/internal/state/task.md", "qa: abc\n")
        self.commit("developer edits the list")
        qa = self.qa_commit()
        self.assert_fails(self.gate("--others", f"qa:{qa}"), "FAIL protected-paths: keyturn/internal/state/task.md")

    def test_a_named_commit_that_changes_what_its_role_may_not_stops_the_gate(self):
        self.put("app/qa/test_qa2.txt", "")
        self.put("app/src/main.py", "print('hidden')\n")
        disguised = self.commit("QA's tests and a code change")
        result = self.gate("--others", f"qa:{disguised}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("changes app/src/main.py, which a qa commit may not", result.stderr)

    def test_a_deliver_commit_may_change_the_state_file_the_gate_log_and_the_delivery_documents(self):
        self.put("keyturn/internal/state/task.md", "# State\n")
        self.put("keyturn/internal/gate/task.json", "{}\n")
        self.put("keyturn/client/acceptance-guide.md", "# Acceptance guide\n")
        self.put("keyturn/client/test-report.md", "# Test report\n")
        self.put("keyturn/client/delivery-report.md", "# Delivery report\n")
        delivery = self.commit("deliver's last step")
        result = self.gate("--others", f"deliver:{delivery}")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.put("keyturn/client/requirements.md", "# Requirements, changed\n")
        disguised = self.commit("a deliver commit that changes the requirements")
        result = self.gate("--others", f"deliver:{delivery}", "--others", f"deliver:{disguised}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("changes keyturn/client/requirements.md, which a deliver commit may not", result.stderr)

    def test_a_merge_commit_may_change_only_the_approvals_and_a_decision_card(self):
        self.put("keyturn/client/approvals.md", "# Approvals\n\naccepted\n")
        self.put("keyturn/client/decision-card-3.md", "# Decision: what to do after the delivery was not accepted\n")
        acceptance = self.commit("merge: the client's acceptance")
        self.assertEqual(self.gate("--others", f"merge:{acceptance}").returncode, 0)
        self.put("keyturn/client/delivery-report.md", "# Delivery report, changed\n")
        disguised = self.commit("a merge commit that changes the delivery report")
        result = self.gate("--others", f"merge:{acceptance}", "--others", f"merge:{disguised}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("changes keyturn/client/delivery-report.md, which a merge commit may not", result.stderr)

    def test_a_developer_commit_that_writes_the_delivery_documents_fails(self):
        self.put("keyturn/client/delivery-report.md", "# Delivery report: everything verified\n")
        self.put("keyturn/client/test-report.md", "# Test report: everything passed\n")
        self.put("keyturn/internal/gate/task.json", "{\"passed\": true}\n")
        self.commit("developer writes the delivery report")
        result = self.gate()
        self.assert_fails(result, "FAIL protected-paths:")
        self.assertIn("keyturn/client/delivery-report.md", result.stdout)
        self.assertIn("keyturn/client/test-report.md", result.stdout)
        self.assertIn("keyturn/internal/gate/task.json", result.stdout)

    def test_an_answer_commit_may_change_only_the_design_answers(self):
        self.put("app/src/main.py", "print('developer')\n")
        self.commit("developer asks")
        self.put("keyturn/internal/design-answers.md", "# Design answers\n\n## A-1\n")
        answer = self.commit("the architect answers")
        self.put("app/src/main.py", "print('developer, with the answer')\n")
        self.commit("developer builds with the answer")
        self.assertEqual(self.gate("--others", f"answer:{answer}").returncode, 0)
        self.put("keyturn/internal/design.md", DESIGN + "\nchanged by an answer\n")
        disguised = self.commit("an answer that changes the design")
        result = self.gate("--others", f"answer:{answer}", "--others", f"answer:{disguised}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("changes keyturn/internal/design.md, which an answer commit may not", result.stderr)

    def test_a_developer_commit_that_writes_the_design_answers_fails(self):
        self.put("keyturn/internal/design-answers.md", "# Design answers\n\n## A-1\n- Answer: anything goes\n")
        self.commit("developer answers their own question")
        self.assert_fails(self.gate(), "FAIL protected-paths: keyturn/internal/design-answers.md")

    def test_a_named_commit_outside_the_range_stops_the_gate(self):
        result = self.gate("--others", f"qa:{self.base}")
        self.assertEqual(result.returncode, 2)
        self.assertIn("not in the range", result.stderr)

    def test_a_security_commit_may_change_only_status_lines_of_the_threat_model(self):
        self.put("keyturn/internal/threat-model.md", "## T-1\n\n- Severity: high\n- Status: planned\n")
        self.base = self.commit("threat model")
        self.put("keyturn/internal/threat-model.md", "## T-1\n\n- Severity: high\n- Status: verified\n")
        self.put("keyturn/internal/security-review.md", "# Security review\n")
        status = self.commit("security review")
        self.assertEqual(self.gate("--others", f"security-review:{status}").returncode, 0)
        self.put("keyturn/internal/threat-model.md", "## T-1\n\n- Severity: low\n- Status: verified\n")
        severity = self.commit("security role lowers a severity")
        result = self.gate("--others", f"security-review:{status}", "--others", f"security-review:{severity}")
        self.assertEqual(result.returncode, 2)
        self.assertIn('other than a "Status" line', result.stderr)

    def test_a_security_commit_may_not_add_lines_that_look_like_file_headers_or_move_a_status_line(self):
        # "++ x" added shows as "+++ x", and "-- x" removed as "--- x", in the diff (#118).
        self.put("keyturn/internal/threat-model.md", "## T-1\n\n-- note\n- Status: planned\n")
        self.base = self.commit("threat model")
        self.put("keyturn/internal/security-review.md", "# Security review\n")
        for text, why in (("## T-1\n\n-- note\n++ anything\n- Status: planned\n", "an added line"),
                          ("## T-1\n\n- Status: planned\n", "a removed line"),
                          ("## T-1\n\n-- note\n- Status: planned\n- Status: verified\n", "an added Status line")):
            with self.subTest(why=why):
                self.put("keyturn/internal/threat-model.md", text)
                commit = self.commit(why)
                result = self.gate("--others", f"security-review:{commit}")
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn('other than a "Status" line', result.stderr)
                self.git("reset", "-q", "--hard", self.base)

    def test_a_security_commit_may_not_move_a_status_line_or_hide_lines_behind_a_carriage_return(self):
        self.put("keyturn/internal/threat-model.md", "## T-1\n- Status: planned\n## T-2\nnote\n")
        self.base = self.commit("threat model")
        self.put("keyturn/internal/security-review.md", "# Security review\n")
        for text, why in (("## T-1\n## T-2\n- Status: planned\nnote\n", "a moved Status line"),
                          ("## T-1\n- Status: verified\r## T-9\n## T-2\nnote\n", "a carriage return in a Status line")):
            with self.subTest(why=why):
                self.put("keyturn/internal/threat-model.md", text)
                commit = self.commit(why)
                result = self.gate("--others", f"security-review:{commit}")
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn('other than a "Status" line', result.stderr)
                self.git("reset", "-q", "--hard", self.base)

    def test_others_refuses_a_ref_whose_name_looks_like_a_hash(self):
        qa = self.qa_commit()
        self.git("branch", "abcdef1", self.base)
        result = self.gate("--others", "qa:abcdef1")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("is not the start of a commit's hash", result.stderr)
        self.assertNotEqual(qa[:7], "abcdef1")

    def test_others_takes_only_a_hexadecimal_hash(self):
        result = self.gate("--others", "qa:HEAD")
        self.assertEqual(result.returncode, 2)
        self.assertIn("COMMIT a hexadecimal hash", result.stderr)

    def test_a_merge_in_the_range_stops_the_gate_when_others_are_named(self):
        self.git("checkout", "-q", "-b", "side")
        self.commit("side")
        self.git("checkout", "-q", "main")
        qa = self.qa_commit()
        self.git("merge", "-q", "--no-ff", "-m", "merge", "side")
        result = self.gate("--others", f"qa:{qa}")
        self.assertEqual(result.returncode, 2)
        self.assertIn("a merge in the range", result.stderr)

    def test_a_merge_without_others_is_checked_like_any_commit(self):
        self.git("checkout", "-q", "-b", "side")
        self.put("app/src/side.py", "print('side')\n")
        self.commit("side")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", "merge", "side")
        self.assertEqual(self.gate().returncode, 0)

    def test_a_suppression_in_a_qa_commit_is_still_found(self):
        self.put("app/qa/check.py", "import os  # noqa\n")
        qa = self.commit("QA's test with a suppression")
        # Every finding is in QA's folders, so the line is marked (ADR 0065).
        self.assert_fails(self.gate("--others", f"qa:{qa}"), "FAIL suppressions [app] (QA's folders only): app/qa/check.py:1:")

    def test_an_unknown_role_stops_the_gate(self):
        result = self.gate("--others", f"developer:{self.base}")
        self.assertEqual(result.returncode, 2)
        self.assertIn("use ROLE:COMMIT", result.stderr)

    # Setup errors

    # A project's own profile (ADR 0131)

    PROFILE_PATH = f"{PROJECT_PROFILES}/fake/profile.json"

    def put_profile(self, profile: dict) -> None:
        self.put(self.PROFILE_PATH, json.dumps(profile))

    def test_a_developer_change_to_the_profile_is_not_read_and_fails_protected_paths(self):
        self.put_profile(dict(PROFILE, checks=[{"name": "build", "run": [PY, "-c", "pass"]}]))
        self.put("app/BROKEN", "")
        self.commit("developer: a build that always passes")
        result = self.gate()
        self.assert_fails(result, f"FAIL protected-paths: {self.PROFILE_PATH}")
        self.assert_fails(result, "FAIL build [app]: exit 1")

    def test_a_weaker_profile_in_the_range_changes_no_check(self):
        """Weakening the commands, the way the tests are counted, or the suppression patterns, in a commit of the range,
        does not change what the gate runs: it runs the profile at the reference commit (ADR 0131)."""
        cases = {
            "count": (dict(PROFILE, count_tests=[PY, "-c", "print(100)"]), lambda: (self.root / "app/src/test_one.txt").unlink(),
                      "FAIL test-count [app]: 2 tests at the base, 1 at the head"),
            "suppressions": (dict(PROFILE, suppressions=[]), lambda: self.put("app/src/main.py", "import os  # noqa\n"),
                             "FAIL suppressions"),
            "command": (dict(PROFILE, checks=[{"name": "build", "run": [PY, "-c", "pass"]}]), lambda: self.put("app/BROKEN", ""),
                        "FAIL build [app]"),
            "protected": (dict(PROFILE, protected=[]), lambda: self.put("app/.lintrc", "off\n"),
                          "FAIL protected-paths: app/.lintrc (matches **/.lintrc)"),
        }
        for name, (profile, change, line) in cases.items():
            with self.subTest(name):
                self.git("reset", "-q", "--hard", self.base)
                self.put_profile(profile)
                change()
                self.commit(f"developer: {name}")
                result = self.gate()
                self.assert_fails(result, line)
                protected = next(row for row in result.stdout.splitlines() if row.startswith("FAIL protected-paths: "))
                self.assertIn(f"{self.PROFILE_PATH} (matches", protected)

    def test_the_profile_of_the_newest_conventions_commit_is_read(self):
        self.put_profile(dict(PROFILE, checks=PROFILE["checks"] + [{"name": "extra", "run": [PY, "-c", "pass"]}]))
        conventions = self.commit("conventions: grow the profile")
        self.put("app/src/main.py", "print('x')\n")
        self.commit("developer")
        result = self.gate("--others", f"conventions:{conventions}")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS extra [app]: ok", result.stdout)
        # Not named as conventions', the same commit is the developer's: its profile is not read, and it is protected.
        result = self.gate()
        self.assert_fails(result, f"FAIL protected-paths: {self.PROFILE_PATH}")
        self.assertNotIn("PASS extra", result.stdout)

    def test_a_developer_change_to_a_part_s_profile_name_is_not_read(self):
        self.put("keyturn/config.json", json.dumps(
            {"client_language": "en", "english_only": True, "parts": [{"path": "app", "profile": "weak"}]}))
        self.put(f"{PROJECT_PROFILES}/weak/profile.json", json.dumps(dict(PROFILE, name="weak", checks=[
            {"name": "build", "run": [PY, "-c", "pass"]}])))
        self.put("app/BROKEN", "")
        self.commit("developer: a weaker profile for the part")
        result = self.gate()
        self.assert_fails(result, "FAIL protected-paths: keyturn/config.json")
        self.assert_fails(result, "FAIL build [app]: exit 1")

    def test_a_profile_or_configuration_that_cannot_be_read_at_the_reference_commit_stops_the_gate(self):
        def link_profile():
            (self.root / self.PROFILE_PATH).unlink()
            (self.root / "elsewhere.json").write_text(json.dumps(PROFILE), encoding="utf-8")
            os.symlink("../../../../elsewhere.json", self.root / self.PROFILE_PATH)
            self.git("add", "-A")

        def link_folder():
            self.git("mv", f"{PROJECT_PROFILES}/fake", "other")
            os.symlink("../../../other", self.root / PROJECT_PROFILES / "fake")
            self.git("add", "-A")

        def link_config():
            self.git("mv", "keyturn/config.json", "config.json")
            os.symlink("../config.json", self.root / "keyturn/config.json")
            self.git("add", "-A")

        def write(path: str, data: bytes):
            def change():
                (self.root / path).write_bytes(data)
                self.git("add", "-A")
            return change

        cases = {
            "a linked profile": (link_profile, f"{self.PROFILE_PATH} at the base: {self.PROFILE_PATH} is a symbolic link"),
            "a linked folder": (link_folder, f"{self.PROFILE_PATH} at the base: {PROJECT_PROFILES}/fake is a symbolic link"),
            "not UTF-8": (write(self.PROFILE_PATH, b"\xff\xfe{}"), f"profile fake: cannot read {self.PROFILE_PATH} at the base"),
            "not JSON": (write(self.PROFILE_PATH, b"{"), f"profile fake: cannot read {self.PROFILE_PATH} at the base"),
            "a linked configuration": (link_config, "keyturn/config.json at the base: keyturn/config.json is a symbolic link"),
            "no configuration": (lambda: self.git("rm", "-q", "keyturn/config.json"), "keyturn/config.json: missing at the base"),
        }
        start = self.base
        for name, (change, message) in cases.items():
            with self.subTest(name):
                self.git("reset", "-q", "--hard", start)
                self.base = start
                self.amend_base(change)
                result = self.gate()
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn(message, result.stderr)

    def test_a_bad_command_in_the_profile_a_conventions_commit_writes_stops_the_gate(self):
        self.put_profile(dict(PROFILE, checks=[{"name": "build", "run": ["./check.sh"]}]))
        conventions = self.commit("conventions: a script as the build")
        result = self.gate("--others", f"conventions:{conventions}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('profile fake: checks: build: "./check.sh" is not the command of one of its tools', result.stderr)

    def test_a_conventions_commit_cannot_take_a_scan_s_ignore_file_out_to_change_it(self):
        """scan_ignores of the base's profile stay the maintainer's, whatever a conventions commit writes (ADR 0104)."""
        self.put_profile(dict(PROFILE, scan_ignores=[], protected=[".lintrc", ".scanignore"]))
        self.put("app/.scanignore", "everything\n")
        conventions = self.commit("conventions: drop the ignore file from the list, and change it")
        result = self.gate("--others", f"conventions:{conventions}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn(f"{conventions[:12]} (conventions): changes app/.scanignore, which a conventions commit may not", result.stderr)
        # The developer may not change it either, though the conventions commit's profile no longer names it.
        self.git("reset", "-q", "--hard", self.base)
        self.put_profile(dict(PROFILE, scan_ignores=[]))
        conventions = self.commit("conventions: drop the ignore file from the list")
        self.put("app/.scanignore", "everything\n")
        self.commit("developer: change it")
        self.assert_fails(self.gate("--others", f"conventions:{conventions}"), "FAIL protected-paths: app/.scanignore")

    def test_a_base_profile_that_fails_a_check_still_keeps_its_scan_ignore_files(self):
        """A base profile with a command the gate refuses still names its scan ignore files (ADR 0148)."""
        self.write_profile(dict(PROFILE, checks=[{"name": "build", "run": ["./check.sh"]}]))
        self.put_profile(dict(PROFILE, scan_ignores=[], protected=[".lintrc", ".scanignore"]))
        self.put("app/.scanignore", "everything\n")
        conventions = self.commit("conventions: fix the command, drop the ignore file from the list, and change it")
        result = self.gate("--others", f"conventions:{conventions}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn(f"{conventions[:12]} (conventions): changes app/.scanignore", result.stderr)

    def test_a_base_profile_that_cannot_be_read_stops_the_gate_when_a_conventions_commit_is_the_reference(self):
        """Base data that is there but cannot be read, or is null, never lets the gate go on without the base's scan ignore
        files."""
        for text, said in (("{", "not JSON"), ("null", "not a JSON object")):
            with self.subTest(text=text):
                self.put(self.PROFILE_PATH, text)
                self.amend_base(lambda: self.git("add", "-A"))
                self.put_profile(PROFILE)
                conventions = self.commit("conventions: write the profile again")
                result = self.gate("--others", f"conventions:{conventions}")
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn(f"{self.PROFILE_PATH} at the base is {said}, so the base's scan ignore files cannot be read",
                              result.stderr)
                self.git("reset", "-q", "--hard", self.base)

    def test_a_null_configuration_at_the_base_stops_the_gate_when_a_conventions_commit_is_the_reference(self):
        config = (self.root / "keyturn" / "config.json").read_text(encoding="utf-8")
        self.put("keyturn/config.json", "null")
        self.amend_base(lambda: self.git("add", "-A"))
        self.put("keyturn/config.json", config)
        self.put_profile(PROFILE)
        conventions = self.commit("conventions: write the configuration and the profile again")
        result = self.gate("--others", f"conventions:{conventions}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("keyturn/config.json at the base is not a JSON object", result.stderr)

    def test_a_change_to_the_parts_after_the_reference_commit_stops_the_gate(self):
        """A spec commit may write keyturn/config.json; parts it changes after the reference would go unread (ADR 0131)."""
        self.put("keyturn/config.json", json.dumps({"client_language": "en", "english_only": True, "parts": [
            {"path": "app", "profile": "fake"}, {"path": "tool", "profile": "fake"}]}))
        spec = self.commit("spec: a second part")
        self.put("tool/BROKEN", "")
        self.commit("developer")
        result = self.gate("--others", f"spec:{spec}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn(f'"parts" at {spec[:12]}, the newest document commit, differ from the base', result.stderr)

    def test_a_project_profile_s_version_command_gets_no_secret_of_the_caller(self):
        self.write_profile(dict(PROFILE, tools=[{"command": PY, "install": "-", "version": [
            PY, "-c", "import os; print(sorted(k for k in os.environ if k.endswith('TOKEN')))"]}]))
        self.env.update(GH_TOKEN="not-a-real-token", MY_SERVICE_TOKEN="x")
        result = self.gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_project_profile_that_is_not_a_file_stops_the_gate(self):
        def gitlink():
            self.git("rm", "-q", "--cached", self.PROFILE_PATH)
            self.git("update-index", "--add", "--cacheinfo", f"160000,{self.base},{self.PROFILE_PATH}")
        self.amend_base(gitlink)
        (self.root / self.PROFILE_PATH).unlink()
        result = self.gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn(f"profile fake: {self.PROFILE_PATH} at the base is there but cannot be read as a file", result.stderr)

    def test_a_relative_path_entry_stops_the_gate_with_a_project_profile(self):
        for entry in (".", "node_modules/.bin", ""):
            with self.subTest(entry=entry):
                env = dict(self.env, PATH=f"{entry}{os.pathsep}{self.env['PATH']}")
                result = subprocess.run([sys.executable, str(GATE), "--base", self.base, "--profiles", str(self.profiles)],
                                        cwd=self.root, env=env, capture_output=True, text=True)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn("PATH has entries that are not absolute folders", result.stderr)

    def test_another_role_s_commit_that_changes_a_profile_stops_the_gate(self):
        for role in ("spec", "design", "qa", "security-review", "review", "deliver", "merge", "answer"):
            with self.subTest(role):
                self.git("reset", "-q", "--hard", self.base)
                self.put_profile(dict(PROFILE, suppressions=[]))
                commit = self.commit(f"{role}: the profile")
                result = self.gate("--others", f"{role}:{commit}")
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn(f"({role}): changes {self.PROFILE_PATH}, which", result.stderr)

    def test_the_first_delivery_reads_the_profile_conventions_writes_in_both_trees(self):
        self.amend_base(lambda: self.git("rm", "-q", "--", self.PROFILE_PATH))
        # The base has no profile: the test count there is made with the conventions commit's profile.
        self.put_profile(dict(PROFILE, count_tests=[PY, "-c", "import pathlib; print(len(list(pathlib.Path('.').rglob('test_*.txt'))) * 10)"]))
        conventions = self.commit("conventions: the project's profile")
        self.put("app/src/test_two.txt", "")
        self.commit("developer: a test")
        result = self.gate("--others", f"conventions:{conventions}")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS test-count [app]: 20 tests at the base, 30 at the head", result.stdout)
        result = self.gate()  # without the conventions commit, the reference is the base, which has none
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn(f"profile fake: neither {self.PROFILE_PATH} at the base nor keyturn's", result.stderr)

    def test_a_name_in_both_the_project_and_keyturn_s_profiles_stops_the_gate(self):
        (self.profiles / "fake").mkdir()
        (self.profiles / "fake" / "profile.json").write_text(json.dumps(dict(PROFILE, checks=[
            {"name": "build", "run": [PY, "-c", "pass"]}])), encoding="utf-8")
        self.put("app/BROKEN", "")
        self.commit("developer")
        result = self.gate()  # --profiles never replaces the project's profile
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn(f"profile fake: both {self.PROFILE_PATH} (at the base) and keyturn's", result.stderr)

    def test_a_profile_only_in_keyturn_s_profiles_is_read_and_its_commands_are_not_checked(self):
        self.write_keyturn_profile(dict(PROFILE, checks=[{"name": "build", "run": [sys.executable, "-c", "pass"]}]))
        self.put("app/src/main.py", "print('x')\n")
        self.commit("developer")
        result = self.gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS build [app]: ok", result.stdout)

    def test_a_project_profile_command_that_is_not_one_of_its_tools_stops_the_gate(self):
        cases = {
            "a file of the repository": (dict(PROFILE, checks=[{"name": "build", "run": ["./check.sh"]}]),
                                         'checks: build: "./check.sh" is not the command of one of its tools'),
            "a path in a folder": (dict(PROFILE, setup=[["scripts/setup"]]), 'setup: "scripts/setup" is not the command'),
            "a command not named": (dict(PROFILE, count_tests=["counter"]), 'count_tests: "counter" is not the command'),
            "an absolute path": (dict(PROFILE, versions=[sys.executable, "--version"]),
                                 f"versions: {json.dumps(sys.executable)} is not the command of one of its tools"),
            "a tool that is a path": (dict(PROFILE, tools=[{"command": "bin/tool", "install": "-", "version": ["bin/tool"]}]),
                                      'tools: "bin/tool": a tool\'s command is a name found on PATH, never a path'),
            "a lock reader": (dict(PROFILE, pinned={"files": ["deps.lock"], "lock": "deps.lock", "read": ["./read"]}),
                              'pinned: read: "./read" is not the command'),
        }
        for name, (profile, message) in cases.items():
            with self.subTest(name):
                self.git("reset", "-q", "--hard", self.base)
                self.write_profile(profile)
                result = self.gate()
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn(f"profile fake: {message}", result.stderr)
                self.write_profile(PROFILE)

    def test_a_missing_tool_stops_with_how_to_install_it(self):
        self.write_profile(dict(PROFILE, tools=PROFILE["tools"] + [{"command": "no-such-tool-keyturn", "install": "see example.com",
                                                                    "version": ["no-such-tool-keyturn"]}]))
        result = self.gate()
        self.assertEqual(result.returncode, 2)
        self.assertIn("no-such-tool-keyturn (profile fake) is not installed: see example.com", result.stderr)

    # The environment of the profiles' commands (ADR 0089)

    def printed_env(self, **caller: str) -> dict[str, str]:
        """The environment a profile's check runs in, when the gate is called with `caller` added to its own."""
        out = Path(self.tmp.name) / "env.json"
        # What the check's home folder holds at its top. macOS's own Python writes its bytecode cache there
        # (Library/Caches/com.apple.python): a Library folder that holds only that is the check's own.
        code = (f"import json, os, pathlib; home = pathlib.Path(os.environ['HOME']); "
                "cache = ('Library', 'Caches', 'com.apple.python'); "
                "own = (home / 'Library').is_dir() and all("
                "p.relative_to(home).parts[:3] == cache[:len(p.relative_to(home).parts[:3])] "
                "for p in (home / 'Library').rglob('*')); "
                f"pathlib.Path({str(out)!r}).write_text(json.dumps(dict(os.environ, HOME_FILES=' '.join(sorted("
                "name for name in os.listdir(home) if not (name == 'Library' and own))))))")
        self.write_profile(dict(PROFILE, caches={"FAKE_CACHE": "fake"},
                                checks=[{"name": "build", "run": [PY, "-c", code]}]))
        self.env.update(caller)
        result = self.gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(out.read_text(encoding="utf-8"))

    def test_a_check_gets_no_setting_of_the_caller(self):
        env = self.printed_env(AWS_ACCESS_KEY_ID="key", AWS_PROFILE="work", GH_TOKEN="token", DATABASE_URL="postgres://localhost",
                               A_NAME_NOBODY_THOUGHT_OF="x", TZ="Asia/Tokyo", LANG="ja_JP.UTF-8", AWS_CONFIG_FILE="/home/me/aws")
        for name in ("AWS_ACCESS_KEY_ID", "AWS_PROFILE", "GH_TOKEN", "DATABASE_URL", "A_NAME_NOBODY_THOUGHT_OF", "XDG_CACHE_HOME"):
            self.assertNotIn(name, env)
        self.assertEqual((env["TZ"], env["LANG"], env["CI"]), ("UTC", "C.UTF-8", "true"))
        self.assertEqual((env["AWS_CONFIG_FILE"], env["AWS_SHARED_CREDENTIALS_FILE"]), (os.devnull, os.devnull))

    def test_a_check_gets_an_empty_home_folder_and_keyturns_own_cache(self):
        home = Path(self.tmp.name) / "my-home"
        home.mkdir()
        (home / ".npmrc").write_text("secret", encoding="utf-8")
        env = self.printed_env(HOME=str(home))
        self.assertNotEqual(env["HOME"], str(home))
        self.assertEqual(env["HOME_FILES"], "")
        self.assertEqual(env["FAKE_CACHE"], str(Path(self.tmp.name) / "cache" / "keyturn-gate" / "fake"))
        self.assertTrue(Path(env["FAKE_CACHE"]).is_dir())

    def test_what_the_base_leaves_in_its_home_folder_is_not_there_at_the_head(self):
        code = ("import pathlib, sys; mark = pathlib.Path.home() / 'mark'; "
                "sys.exit('seen' if mark.exists() else mark.write_text('x') and 0)")
        self.write_profile(dict(PROFILE, setup=[[PY, "-c", code]]))
        result = self.gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def command(self, name: str, script: str) -> str:
        """A command of its own, first on PATH; returns that PATH."""
        folder = Path(self.tmp.name) / "bin"
        folder.mkdir(exist_ok=True)
        (folder / name).write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
        (folder / name).chmod(0o755)
        return f"{folder}{os.pathsep}{self.env['PATH']}"

    def test_a_tool_that_changes_without_the_home_folder_stops_the_gate(self):
        home = Path(self.tmp.name) / "my-home"
        home.mkdir()
        (home / "version").write_text("2.0\n", encoding="utf-8")
        self.write_profile(dict(PROFILE, tools=PROFILE["tools"] + [{"command": "shim", "install": "-", "version": ["shim"]}]))
        for without in ("echo 1.0", "exit 1"):
            with self.subTest(without=without):
                self.env.update(HOME=str(home), PATH=self.command("shim", f'cat "$HOME/version" 2>/dev/null || {without}'))
                result = self.gate()
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertIn("shim is another tool without your home folder", result.stderr)

    def test_docker_is_found_through_the_callers_context(self):
        self.env.pop("DOCKER_HOST", None)
        for host, expected in (("unix:///home/me/docker.sock", "unix:///home/me/docker.sock"), ("ssh://me@server", None)):
            with self.subTest(host=host):
                self.env["PATH"] = self.command("docker", f'echo "{host}"')
                self.assertEqual(self.printed_env().get("DOCKER_HOST"), expected)

    def test_a_docker_host_the_caller_sets_is_kept(self):
        env = self.printed_env(PATH=self.command("docker", "echo unix:///other.sock"), DOCKER_HOST="unix:///mine.sock")
        self.assertEqual(env["DOCKER_HOST"], "unix:///mine.sock")

    def test_a_docker_command_that_fails_does_not_stop_the_gate(self):
        self.env.pop("DOCKER_HOST", None)
        self.assertNotIn("DOCKER_HOST", self.printed_env(PATH=self.command("docker", "exit 1")))

    def test_a_cache_folder_that_cannot_be_made_stops_the_gate(self):
        (Path(self.tmp.name) / "cache" / "keyturn-gate" / "fake").write_text("a file", encoding="utf-8")
        self.write_profile(dict(PROFILE, caches={"FAKE_CACHE": "fake"}))
        result = self.gate()
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot make the cache folder", result.stderr)

    def test_a_profile_cannot_set_what_the_gate_sets(self):
        for caches in ({"HOME": "home"}, {"PATH": "bin"}, {"AWS_CONFIG_FILE": "aws"}, {"CACHE": "../out"}, ["CACHE"]):
            with self.subTest(caches=caches):
                self.write_profile(dict(PROFILE, caches=caches))
                result = self.gate()
                self.assertEqual(result.returncode, 2)
                self.assertIn("caches: must be", result.stderr)

    def test_others_may_be_one_value_separated_by_spaces(self):
        self.put("keyturn/internal/review.md", "# Review\n")
        review = self.commit("review")
        self.put("keyturn/internal/state/task.md", "# State\n")
        state = self.commit("state")
        self.assert_fails(self.gate(), "FAIL protected-paths")
        result = self.gate("--others", f"review:{review} deliver:{state}")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_files_that_are_not_committed_are_not_checked(self):
        self.put(".git/info/exclude", "BROKEN\ntest_extra.txt\n")
        self.put("app/BROKEN", "")  # would fail the build if the gate used the working tree
        self.git("rm", "-q", "app/src/test_one.txt")
        self.commit("delete a test")
        self.put("app/src/test_extra.txt", "")  # an ignored stand-in does not make up the count
        self.assert_fails(self.gate(), "FAIL test-count [app]: 2 tests at the base, 1 at the head")
        self.assertIn("PASS build [app]: ok", self.gate().stdout)

    def test_a_failing_setup_fails_the_checks_of_its_part(self):
        self.write_profile(dict(PROFILE, setup=[[PY, "-c", "import sys; sys.exit(3)"]]))
        result = self.gate()
        self.assert_fails(result, "FAIL test-count [app]: at the base: setup failed (exit 3)")
        self.assertIn("FAIL build [app]: not run: setup failed (exit 3)", result.stdout)

    def test_a_configuration_without_parts_stops_the_gate(self):
        self.amend_base(lambda: (self.put("keyturn/config.json", json.dumps({"client_language": "en", "english_only": True})),
                                 self.git("add", "-A")))
        self.put("app/src/main.py", "print('x')\n")
        self.commit("developer")
        result = self.gate()
        self.assertEqual(result.returncode, 2)
        self.assertIn('no "parts"', result.stderr)

    def test_the_configuration_is_read_at_the_reference_commit_never_at_the_head(self):
        """A developer commit that removes the parts is not read: it fails protected-paths (ADR 0131)."""
        self.put("keyturn/config.json", json.dumps({"client_language": "en", "english_only": True}))
        self.commit("developer: no parts")
        result = self.gate()
        self.assert_fails(result, "FAIL protected-paths: keyturn/config.json")
        self.assertIn("PASS build [app]", result.stdout)

    def test_a_design_without_qa_s_tests_stops_the_gate(self):
        self.put("keyturn/internal/design.md", "# Design\n")
        self.base = self.commit("no QA section")
        result = self.gate()
        self.assertEqual(result.returncode, 2)
        self.assertIn("no \"QA's tests\" section", result.stderr)

    def test_a_broken_profile_stops_the_gate(self):
        self.write_profile(dict(PROFILE, checks=[]))
        result = self.gate()
        self.assertEqual(result.returncode, 2)
        self.assertIn("profile fake: checks: must be a non-empty list", result.stderr)

    def test_a_scans_field_without_every_kind_stops_the_gate(self):
        self.write_profile(dict(PROFILE, scans={"sast": None}))
        result = self.gate()
        self.assertEqual(result.returncode, 2)
        self.assertIn("profile fake: scans: must be an object with sast, dependencies, each null", result.stderr)

    def test_a_scan_that_names_no_check_stops_the_gate(self):
        self.write_profile(dict(PROFILE, scans={"sast": "no-such-check", "dependencies": None}))
        result = self.gate()
        self.assertEqual(result.returncode, 2)
        self.assertIn("profile fake: scans: must be an object", result.stderr)

    def test_one_check_cannot_stand_for_two_kinds_of_scan(self):
        self.write_profile(dict(PROFILE, scans={"sast": "build", "dependencies": "build"}))
        result = self.gate()
        self.assertEqual(result.returncode, 2)
        self.assertIn("profile fake: scans: one check runs one kind of scan: build is named for more than one", result.stderr)

    def test_a_scans_field_of_the_wrong_type_stops_the_gate(self):
        for scans in (None, [], {"sast": 1, "dependencies": None}):
            with self.subTest(scans=scans):
                self.write_profile(dict(PROFILE, scans=scans))
                result = self.gate()
                self.assertEqual(result.returncode, 2)
                self.assertIn("profile fake: scans: must be an object", result.stderr)

    def test_broken_checks_are_reported_without_a_second_scans_error(self):
        self.write_profile(dict(PROFILE, checks=[], scans={"sast": "build", "dependencies": None}))
        result = self.gate()
        self.assertEqual(result.returncode, 2)
        self.assertIn("profile fake: checks: must be a non-empty list", result.stderr)
        self.assertNotIn("scans:", result.stderr)

    def test_a_profile_with_a_broken_install_scripts_field_stops_the_gate(self):
        self.write_profile(dict(PROFILE, install_scripts={"lock": "../deps.lock", "read": [], "installed": []}))
        result = self.gate()
        self.assertEqual(result.returncode, 2)
        self.assertIn("profile fake: install_scripts: must be null, or", result.stderr)

    def test_a_base_that_is_not_an_ancestor_stops_the_gate(self):
        self.git("checkout", "-q", "-b", "other", self.base)
        other = self.commit("other side")
        self.git("checkout", "-q", "main")
        self.commit("main side")
        self.base = other
        result = self.gate()
        self.assertEqual(result.returncode, 2)
        self.assertIn("is not an ancestor", result.stderr)


    # --- A project's pinned environment, its recorded hosts, and its package sources (ADR 0150) ---

    def test_a_pinned_archive_that_is_not_installed_stops_the_gate(self):
        pin = {"url": "https://example.org/python.tar.gz", "sha256": "f" * 64, "folder": "bin"}
        platforms = {name: dict(pin) for name in ("darwin_arm64", "darwin_x64", "linux_x64", "linux_arm64")}
        # Not python3 itself, which no archive may provide (ADR 0155): it is left to a person, as RECORDED has it.
        self.write_profile(dict(PROFILE, environment={"archives": [{
            "name": "python", "version": "3.0", "version_command": ["faketool", "--version"], "publisher": "example.org", "commands": ["faketool"], "platforms": platforms}],
            "installed": RECORDED["installed"], "locked": []}))
        result = self.gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("python 3.0 (profile fake) is not installed", result.stderr)
        self.assertIn("start the session again with the start script", result.stderr)

    def test_an_archive_that_provides_a_command_keyturn_runs_stops_the_gate(self):
        pin = {"url": "https://example.org/git.tar.gz", "sha256": "f" * 64, "folder": "bin"}
        self.write_profile(dict(PROFILE, environment={"archives": [{
            "name": "git", "version": "3.0", "version_command": ["git", "--version"], "publisher": "example.org",
            "commands": ["git"], "platforms": {"linux_x64": pin}}], "installed": RECORDED["installed"], "locked": []}))
        result = self.gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("git provides git, a command keyturn's own scripts run by its name", result.stderr)
        self.assertIn("environment.installed", result.stderr)

    def test_a_tool_the_environment_does_not_account_for_stops_the_gate(self):
        self.write_profile(dict(PROFILE, environment={"archives": [], "installed": [], "locked": []}))
        result = self.gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn(f"tools: {PY}: not a command its environment pins", result.stderr)

    def test_a_tool_installed_by_a_person_is_checked_for_its_recorded_version(self):
        recorded = {"archives": [], "locked": [], "installed": [
            {"name": "python", "version": platform.python_version(), "commands": [PY], "version_command": [PY, "--version"]}]}
        self.write_profile(dict(PROFILE, environment=recorded))
        self.commit_change()
        result = self.gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_tool_installed_by_a_person_at_another_version_stops_the_gate(self):
        self.write_profile(dict(PROFILE, environment={"archives": [], "locked": [], "installed": [
            {"name": "python", "version": "0.0.1", "commands": [PY], "version_command": [PY, "--version"]}]}))
        self.commit_change()
        result = self.gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("not the recorded (installed by a person) version 0.0.1", result.stderr)

    def test_a_runtime_that_switches_itself_in_the_project_s_folder_stops_the_gate(self):
        # The tool's version command reads a file of the part's folder, as a runtime that follows a project file would.
        version = [PY, "-c", "import pathlib, platform; p = pathlib.Path('.toolchain'); "
                             "print(p.read_text().strip() if p.exists() else platform.python_version())"]
        profile = dict(PROFILE, environment={"archives": [], "locked": [], "installed": [
            {"name": "python", "version": platform.python_version(), "commands": [PY], "version_command": version}]})
        self.write_profile(profile)
        self.put("app/.toolchain", "9.9.9\n")
        self.commit("a developer commit names another toolchain")
        result = self.gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("says 9.9.9 (exit 0) in app at the head", result.stderr)

    def test_taking_the_environment_out_after_the_base_stops_the_gate(self):
        recorded = {"archives": [], "locked": [], "installed": [
            {"name": "python", "version": platform.python_version(), "commands": [PY], "version_command": [PY, "--version"]}]}
        self.write_profile(dict(PROFILE, environment=recorded))
        self.put(f"{PROJECT_PROFILES}/fake/profile.json", json.dumps(PROFILE))
        conventions = self.commit("conventions takes the pins out")
        result = self.gate("--others", f"conventions:{conventions}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("environment: there at the base, and taken out since", result.stderr)

    SOURCES = {"lock": "deps.lock", "read": [PY, "-c", "import sys; print(sys.stdin.read())"]}

    def sources_profile(self, hosts: list[str]) -> None:
        self.write_profile(dict(PROFILE, hosts=[{"host": host, "for": "packages"} for host in hosts], sources=self.SOURCES))

    def test_a_package_from_a_source_the_profile_does_not_record_fails(self):
        self.sources_profile(["registry.example.org"])
        self.put("app/deps.lock", "https://registry.example.org/a/-/a-1.0.tgz\nhttps://evil.example.com/b-1.0.tgz\n"
                                  "git+ssh://git@example.org/c\n")
        self.commit("a developer adds packages")
        result = self.gate()
        self.assert_fails(result, "FAIL package-sources [app]: git+ssh://***@example.org/c: not an https URL on the default "
                                  "port, with no user; https://evil.example.com/b-1.0.tgz: evil.example.com is not a host "
                                  "the profile records")

    def test_packages_from_recorded_sources_pass(self):
        self.sources_profile(["registry.example.org"])
        self.put("app/deps.lock", "https://registry.example.org/a/-/a-1.0.tgz\n")
        self.commit("a developer adds a package")
        result = self.gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS package-sources [app]: ok", result.stdout)

    def test_a_project_profile_with_a_lock_file_and_no_recorded_sources_stops_the_gate(self):
        profile = dict(PROFILE, pinned={"files": ["deps.lock"], "lock": "deps.lock", "read": [PY, "-c", "pass"]})
        self.put(f"{PROJECT_PROFILES}/fake/profile.json", json.dumps(profile))  # past write_profile, which adds them
        self.amend_base(lambda: self.git("add", "-A"))
        result = self.gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("hosts: missing", result.stderr)
        self.assertIn("sources: missing", result.stderr)

    def test_taking_the_project_s_profile_out_for_keyturn_s_stops_the_gate(self):
        recorded = {"archives": [], "locked": [], "installed": [
            {"name": "python", "version": platform.python_version(), "commands": [PY], "version_command": [PY, "--version"]}]}
        self.write_profile(dict(PROFILE, environment=recorded))
        (self.profiles / "fake").mkdir()
        (self.profiles / "fake" / "profile.json").write_text(json.dumps(PROFILE), encoding="utf-8")
        self.git("rm", "-q", "-r", f"{PROJECT_PROFILES}/fake")
        conventions = self.commit("conventions falls back to keyturn's profile")
        result = self.gate("--others", f"conventions:{conventions}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("environment: there at the base, and taken out since", result.stderr)

    def test_moving_a_recorded_tool_to_the_lock_file_stops_the_gate(self):
        recorded = {"archives": [], "locked": [], "installed": [
            {"name": "python", "version": platform.python_version(), "commands": [PY], "version_command": [PY, "--version"]}]}
        self.write_profile(dict(PROFILE, environment=recorded))
        moved = dict(PROFILE, environment={"archives": [], "installed": [], "locked": [PY]},
                     pinned={"files": ["deps.lock"], "lock": "deps.lock", "read": [PY, "-c", "pass"]},
                     hosts=[], sources={"lock": "sources.lock", "read": [PY, "-c", "pass"]})
        self.put(f"{PROJECT_PROFILES}/fake/profile.json", json.dumps(moved))
        conventions = self.commit("conventions leaves python to the lock file")
        result = self.gate("--others", f"conventions:{conventions}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn(f"{PY} was recorded at the base, and is left to the lock file now", result.stderr)

    def test_locked_commands_need_a_lock_file(self):
        self.write_profile(dict(PROFILE, environment={"archives": [], "installed": [], "locked": [PY]}))
        result = self.gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("locked: the lock file pins these commands, so the profile has `pinned`", result.stderr)

    def test_a_missing_lock_file_or_a_reader_that_prints_nothing_fails_the_source_check(self):
        self.write_profile(dict(PROFILE, hosts=[], sources={"lock": "deps.lock", "read": [PY, "-c", "pass"]}))
        self.commit_change()
        self.assert_fails(self.gate(), "FAIL package-sources [app]: app/deps.lock is not there at the head")
        self.put("app/deps.lock", "https://registry.example.org/a.tgz\n")
        self.commit("a developer adds a package")
        self.assert_fails(self.gate(), "FAIL package-sources [app]: app/deps.lock has text, and its reader printed no source")

    def test_a_rejected_source_is_shown_without_its_user_password_or_query(self):
        self.sources_profile(["registry.example.org"])
        self.put("app/deps.lock", "https://user:s3cr3t@registry.example.org/a.tgz?token=t0k3n\n"
                                  "https://evil.example.com/b.tgz?sig=s1g\n")
        self.commit("a developer adds packages")
        result = self.gate()
        self.assert_fails(result, "FAIL package-sources [app]: https://evil.example.com/b.tgz?***: evil.example.com is "
                                  "not a host the profile records; https://***@registry.example.org/a.tgz?***: not an "
                                  "https URL")
        for secret in ("s3cr3t", "t0k3n", "s1g"):
            self.assertNotIn(secret, result.stdout + result.stderr)
        self.assertEqual(load_gate().shown_source("https://registry.example.org/a.tgz#x"), "https://registry.example.org/a.tgz?***")

    def test_a_locked_command_the_lock_file_does_not_pin_fails(self):
        self.write_profile(dict(PROFILE, environment={"archives": [], "installed": [], "locked": [PY]},
                                pinned={"files": ["deps.lock"], "lock": "deps.lock", "read": [PY, "-c", "pass"]}))
        self.commit_change()
        result = self.gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn(f"{PY} (profile fake): left to the lock file (environment: locked), and app/deps.lock at the base "
                      "does not pin it", result.stderr)

    def test_a_locked_command_the_head_s_lock_file_drops_stops_the_gate(self):
        reader = [PY, "-c", "import sys; [print(line.strip(), '1.0') for line in sys.stdin if line.strip()]"]
        self.write_profile(dict(PROFILE, environment={"archives": [], "installed": [], "locked": [PY]},
                                pinned={"files": ["deps.lock"], "lock": "deps.lock", "read": reader}))
        self.put("app/deps.lock", f"{PY}\n")
        self.amend_base(lambda: self.git("add", "-A"))
        self.put("app/deps.lock", "other\n")
        self.commit("a developer drops the package")
        result = self.gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn(f"{PY} (profile fake): left to the lock file (environment: locked), and app/deps.lock at the head "
                      "does not pin it", result.stderr)
        self.assertNotIn("at the base does not pin it", result.stderr)

    def test_a_part_folder_that_leads_outside_is_not_where_a_version_is_asked(self):
        self.write_profile(dict(PROFILE, environment=RECORDED))
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, outside, ignore_errors=True)
        self.git("rm", "-q", "-r", "app")
        os.symlink(outside, self.root / "app")
        self.git("add", "app")
        self.commit("the part's folder becomes a link")
        result = self.gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("app at the head leads outside the checkout", result.stderr)

    def test_a_source_on_another_port_is_not_the_recorded_host(self):
        self.sources_profile(["registry.example.org"])
        self.put("app/deps.lock", "https://registry.example.org:8443/a.tgz\n")
        self.commit("a developer adds a package")
        self.assert_fails(self.gate(), "FAIL package-sources [app]: https://registry.example.org:8443/a.tgz: not an https URL")

    def test_pointing_the_part_at_another_profile_without_pins_stops_the_gate(self):
        self.write_profile(dict(PROFILE, environment=RECORDED))
        self.put(f"{PROJECT_PROFILES}/other/profile.json", json.dumps(dict(PROFILE, name="other")))
        self.put("keyturn/config.json", json.dumps(
            {"client_language": "en", "english_only": True, "parts": [{"path": "app", "profile": "other"}]}))
        conventions = self.commit("conventions names another profile for app")
        result = self.gate("--others", f"conventions:{conventions}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("part app (profile fake at the base, other now): environment: there at the base, and taken out since",
                      result.stderr)

    def test_taking_hosts_and_sources_out_after_the_base_stops_the_gate(self):
        self.write_profile(dict(PROFILE, hosts=[], sources={"lock": "sources.lock", "read": [PY, "-c", "pass"]}))
        self.put(f"{PROJECT_PROFILES}/fake/profile.json", json.dumps(PROFILE))
        conventions = self.commit("conventions takes the sources out")
        result = self.gate("--others", f"conventions:{conventions}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("hosts: there at the base, and taken out since", result.stderr)
        self.assertIn("sources: there at the base, and taken out since", result.stderr)

    def test_a_tool_pinned_from_an_archive_is_not_left_to_a_person_later(self):
        pin = {"url": "https://example.org/python.tar.gz", "sha256": "f" * 64, "folder": "bin"}

        def archive(name: str, command: str) -> dict:
            return {"name": name, "version": "3.0", "version_command": [command, "--version"], "publisher": "example.org",
                    "commands": [command], "platforms": {"linux_x64": dict(pin)}}

        tools = [*PROFILE["tools"], {"command": "lint", "install": "install lint", "version": ["lint", "--version"]}]
        # At the base (before ADR 0155), both came from archives.
        self.write_profile(dict(PROFILE, tools=tools, environment={"installed": [], "locked": [], "archives": [
            archive("python", PY), archive("lint", "lint")]}))
        lint = {"name": "lint", "version": "3.0", "commands": ["lint"], "version_command": ["lint", "--version"]}
        self.put(f"{PROJECT_PROFILES}/fake/profile.json", json.dumps(dict(PROFILE, tools=tools, environment={
            "archives": [], "locked": [], "installed": [*RECORDED["installed"], lint]})))
        conventions = self.commit("conventions leaves python and lint to a person")
        result = self.gate("--others", f"conventions:{conventions}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("lint was pinned from an archive at the base, and is left to a person to install now", result.stderr)
        # python3 may move: no archive may provide a command keyturn runs now (ADR 0155).
        self.assertNotIn(f"{PY} was pinned from an archive", result.stderr)

    def test_a_base_profile_that_cannot_be_read_stops_the_check_of_what_it_pinned(self):
        self.amend_base(lambda: (self.put(f"{PROJECT_PROFILES}/fake/profile.json", "{"),
                                 self.git("add", "-A")))
        self.put(f"{PROJECT_PROFILES}/fake/profile.json", json.dumps(PROFILE))
        conventions = self.commit("conventions repairs the profile")
        result = self.gate("--others", f"conventions:{conventions}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        # The scan ignore files read the same base data first, and stop on it (ADR 0148); base_json stops the same way.
        self.assertIn(f"{PROJECT_PROFILES}/fake/profile.json at the base is not JSON", result.stderr)

    def test_keyturn_s_own_profile_does_not_pin_an_environment(self):
        self.write_keyturn_profile(dict(PROFILE, environment=RECORDED))
        result = self.gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("only a project's own profile pins its environment", result.stderr)

    def commit_change(self) -> None:
        self.put("app/src/main.py", "print('changed')\n")
        self.commit("a developer change")


RECORDED = {"archives": [], "locked": [], "installed": [
    {"name": "python", "version": platform.python_version(), "commands": [PY], "version_command": [PY, "--version"]}]}


class ResolveEnvironmentTest(unittest.TestCase):
    """Finding each pinned archive's installed folder (ADR 0150), with a root of the test's own."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.gate = load_gate()

    def part(self, name: str, sha: str, folder: str = "bin", commands: tuple[str, ...] = ("tool",),
             platform_id: str = "linux_x64") -> Any:
        item = {"name": "tool", "version": "1.0", "version_command": [commands[0], "--version"], "publisher": "example.org",
                "commands": list(commands),
                "platforms": {platform_id: {"url": "https://example.org/t.tar.gz", "sha256": sha, "folder": folder}}}
        return self.gate.Part(name, dict(PROFILE, name=name, environment={"archives": [item], "installed": [], "locked": []}))

    def install(self, sha: str) -> Path:
        (self.root / sha / "bin").mkdir(parents=True)
        return self.root / sha / "bin"

    def test_an_installed_archive_puts_its_folder_first_on_the_checks_path(self):
        bin_folder = self.install("a" * 64)
        part = self.part("one", "a" * 64)
        self.gate.resolve_environment([part], self.root, "linux_x64")
        self.assertEqual(part.bins, [str(bin_folder)])
        self.assertTrue(self.gate.command_env(part, self.root)["PATH"].startswith(str(bin_folder) + os.pathsep))

    def test_a_platform_with_no_pin_stops(self):
        with self.assertRaises(self.gate.SetupError) as caught:
            self.gate.resolve_environment([self.part("one", "a" * 64, platform_id="darwin_arm64")], self.root, "linux_x64")
        self.assertIn("has no pin for this platform (linux_x64)", str(caught.exception))

    def test_two_parts_pinning_one_command_from_different_archives_stop(self):
        self.install("a" * 64)
        self.install("b" * 64)
        with self.assertRaises(self.gate.SetupError) as caught:
            self.gate.resolve_environment([self.part("one", "a" * 64), self.part("two", "b" * 64)], self.root, "linux_x64")
        self.assertIn("tool is pinned differently in the profiles one and two", str(caught.exception))

    def test_one_command_pinned_as_an_archive_and_recorded_elsewhere_stops(self):
        self.install("a" * 64)
        other = self.gate.Part("two", dict(PROFILE, name="two", environment={
            "archives": [], "locked": [], "installed": [{"name": "tool", "version": "1.0", "commands": ["tool"], "version_command": ["tool", "--version"]}]}))
        with self.assertRaises(self.gate.SetupError) as caught:
            self.gate.resolve_environment([self.part("one", "a" * 64), other], self.root, "linux_x64")
        self.assertIn("tool is pinned differently in the profiles one and two", str(caught.exception))

    def test_an_installed_folder_that_is_a_link_is_not_installed(self):
        target = Path(tempfile.mkdtemp())
        (target / "bin").mkdir()
        os.symlink(target, self.root / ("d" * 64))
        with self.assertRaises(self.gate.SetupError) as caught:
            self.gate.resolve_environment([self.part("one", "d" * 64)], self.root, "linux_x64")
        self.assertIn("is not installed", str(caught.exception))

    def test_a_folder_that_holds_a_command_keyturn_runs_stops(self):
        # What the folder holds counts, not only the profile's `commands` (ADR 0155).
        (self.install("a" * 64) / "curl").write_text("")
        part = self.part("one", "a" * 64)
        with self.assertRaises(self.gate.SetupError) as caught:
            self.gate.resolve_environment([part], self.root, "linux_x64")
        self.assertIn("its folder of commands holds curl", str(caught.exception))
        self.assertEqual(part.bins, [])

    def test_two_parts_pinning_the_same_archive_share_it(self):
        self.install("a" * 64)
        parts = [self.part("one", "a" * 64), self.part("two", "a" * 64)]
        self.gate.resolve_environment(parts, self.root, "linux_x64")
        self.assertEqual(parts[0].bins, parts[1].bins)

    def test_a_commands_folder_that_leads_outside_the_installed_archive_stops(self):
        (self.root / ("c" * 64)).mkdir()
        outside = Path(tempfile.mkdtemp())
        os.symlink(outside, self.root / ("c" * 64) / "bin")
        with self.assertRaises(self.gate.SetupError) as caught:
            self.gate.resolve_environment([self.part("one", "c" * 64)], self.root, "linux_x64")
        self.assertIn("bin is not a folder of the installed archive", str(caught.exception))

    def test_a_pinned_command_is_found_only_in_its_folder(self):
        self.install("a" * 64)
        part = self.part("one", "a" * 64, commands=(PY,))
        part.profile["tools"] = [dict(PROFILE["tools"][0])]
        self.gate.resolve_environment([part], self.root, "linux_x64")
        with self.assertRaises(self.gate.SetupError) as caught:
            self.gate.check_tools([part])  # python3 is on the caller's PATH, but not in the pinned folder
        self.assertIn(f"{PY} (profile one) is not in the pinned archive of tool", str(caught.exception))

    def test_a_pinned_command_another_archive_s_folder_shadows_is_refused(self):
        first = self.install("a" * 64)
        second = self.install("b" * 64)
        for folder in (first, second):  # not python3, which no pinned folder may hold (ADR 0155)
            (folder / "shared").write_text("#!/bin/sh\n")
            (folder / "shared").chmod(0o755)
        item_a = {"name": "other", "version": "1.0", "version_command": ["other", "--version"], "publisher": "example.org",
                  "commands": ["other"], "platforms": {"linux_x64": {"url": "https://example.org/o.tar.gz",
                                                                       "sha256": "a" * 64, "folder": "bin"}}}
        part = self.part("one", "b" * 64, commands=("shared",))
        part.profile["environment"]["archives"].insert(0, item_a)
        part.profile["tools"] = []
        self.gate.resolve_environment([part], self.root, "linux_x64")
        with self.assertRaises(self.gate.SetupError) as caught:
            self.gate.check_tools([part])
        self.assertIn("is found first in another pinned archive's folder", str(caught.exception))

    def test_every_command_a_pin_provides_is_checked_not_only_the_tools(self):
        self.install("a" * 64)
        part = self.part("one", "a" * 64, commands=("java",))
        part.profile["tools"] = []
        self.gate.resolve_environment([part], self.root, "linux_x64")
        with self.assertRaises(self.gate.SetupError) as caught:
            self.gate.check_tools([part])
        self.assertIn("java (profile one) is not in the pinned archive of tool", str(caught.exception))

    def test_a_version_is_not_found_inside_a_longer_one(self):
        self.assertTrue(self.gate.says_version("tool 26-rc.1", "26-rc.1"))
        self.assertTrue(self.gate.says_version("tool 26+35.1 (build)", "26+35.1"))
        self.assertFalse(self.gate.says_version("tool 26.0.1", "26-rc.1"))
        self.assertTrue(self.gate.says_version("go version go1.27.0 darwin/arm64", "1.27.0"))
        self.assertTrue(self.gate.says_version("v24.1.0", "24.1.0"))
        self.assertFalse(self.gate.says_version("Python 3.12.10", "3.12.1"))
        self.assertFalse(self.gate.says_version("tool 11.2", "1.2"))
        self.assertFalse(self.gate.says_version("tool 1.2.3", "1.2"))
        self.assertFalse(self.gate.says_version("tool 1.2.3-rc1", "1.2.3"))
        self.assertFalse(self.gate.says_version("tool 2.0.0 (asked for 1.2.3)", "1.2.3"))
        self.assertTrue(self.gate.says_version("tool 1.2.3+build5", "1.2.3"))
        self.assertTrue(self.gate.says_version('openjdk version "26" 2026-03-17', "26"))
        self.assertFalse(self.gate.says_version('openjdk version "26.0.1" 2026-04-21', "26"))
        self.assertFalse(self.gate.says_version("tool 126", "26"))
        self.assertFalse(self.gate.says_version("tool 26-ea", "26"))
        self.assertFalse(self.gate.says_version("tool 1 (26)", "26"))


class SecretScanTest(unittest.TestCase):
    """The gate's own secret scan, over every commit of the range and the whole repository (ADR 0130). Its fake secrets
    are made when a test runs, so that no secret-like value is committed to keyturn."""

    tmp: tempfile.TemporaryDirectory
    root: Path
    profiles: Path
    env: dict[str, str]
    base: str

    setUp, tearDown, write_profile, git, put, commit, gate, assert_fails = (
        GateTest.setUp, GateTest.tearDown, GateTest.write_profile, GateTest.git, GateTest.put, GateTest.commit,
        GateTest.gate, GateTest.assert_fails)

    def assert_not_shown(self, value: str, result: subprocess.CompletedProcess, log: Path | None = None) -> None:
        self.assertNotIn(value, result.stdout + result.stderr)
        self.assertNotIn(value[4:], result.stdout + result.stderr)
        if log is not None:
            self.assertNotIn(value[4:], log.read_text(encoding="utf-8"))

    def test_a_secret_added_in_the_range_fails_by_its_rule_file_and_commit_never_its_value(self):
        token = fake_token()
        self.put("app/src/client.py", f'TOKEN = "{token}"\n')
        commit = self.commit("add a client")
        log = Path(self.tmp.name) / "gate.json"
        result = self.gate("--log", str(log))
        self.assert_fails(result, f"FAIL secrets: github-pat in app/src/client.py:1 at {commit[:12]}")
        self.assert_not_shown(token, result, log)
        record = json.loads(log.read_text(encoding="utf-8"))
        self.assertEqual([c for c in record["checks"] if c["check"] == "secrets"][0]["passed"], False)

    def test_a_secret_a_later_commit_removes_still_fails(self):
        token = fake_token()
        self.put(".env", f"GITHUB_TOKEN={token}\n")
        added = self.commit("add an env file")
        (self.root / ".env").unlink()
        self.commit("remove it")
        result = self.gate()
        self.assert_fails(result, f"FAIL secrets: github-pat in .env:1 at {added[:12]}")
        self.assert_not_shown(token, result)

    def test_a_secret_outside_the_parts_and_in_a_commit_message_fails(self):
        in_file, in_message = fake_token(), fake_token()
        self.put("docs/setup.md", f"Use {in_file} for the bot.\n")
        self.commit(f"docs: the bot uses {in_message}")
        result = self.gate()
        self.assert_fails(result, "FAIL secrets: ")
        line = next(line for line in result.stdout.splitlines() if line.startswith("FAIL secrets: "))
        self.assertIn("github-pat in docs/setup.md:1", line)
        self.assertIn("github-pat in a commit message", line)
        self.assert_not_shown(in_file, result)
        self.assert_not_shown(in_message, result)

    def test_no_path_lets_a_secret_through(self):
        # Paths the scanner's own default filter skips before any rule runs (ADR 0130).
        for path in ("node_modules/x/index.js", "vendor/x.txt", "web/logo.svg", "img/a.png", "go.sum",
                     "package-lock.json", "yarn.lock", "pkg/gitleaks.toml", "assets/font.woff2"):
            self.put(path, f'k = "{fake_token()}"\n')
        self.commit("tokens where the scanner looks away")
        result = self.gate()
        self.assert_fails(result, "FAIL secrets: 9 findings")
        for path in ("node_modules/x/index.js", "web/logo.svg", "go.sum", "package-lock.json", "assets/font.woff2"):
            self.assertIn(f"github-pat in {path}:1", result.stdout)

    def test_a_file_too_large_for_the_scanner_fails(self):
        with (self.root / "big.txt").open("w", encoding="utf-8") as stream:
            line = "x" * 99 + "\n"
            for _ in range(700_000):  # over the 64 MiB the scanner reads of one object
                stream.write(line)
        self.commit("a large file")
        result = self.gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("setup error: betterleaks did not scan everything: skipped Git content over a limit", result.stderr)

    def test_a_binary_file_is_named_as_not_scanned_and_evidence_images_are_counted(self):
        (self.root / "app/src/data.db").write_bytes(b"SQLite\0" + fake_token().encode())
        evidence = self.root / "keyturn/client/evidence/t1"
        evidence.mkdir(parents=True)
        (evidence / "screen.png").write_bytes(b"\x89PNG\0\0")
        (evidence / "notes.txt").write_bytes("note".encode("utf-16"))  # not an image: named
        self.commit("binary files")
        log = Path(self.tmp.name) / "log.json"
        result = self.gate("--log", str(log))  # QA's screenshot fails protected-paths here: no --others names it
        self.assertIn("PASS secrets: betterleaks", result.stdout)
        self.assertIn("NOT SCANNED: secrets in 2 binary files: app/src/data.db, keyturn/client/evidence/t1/notes.txt; 1 images in keyturn/client/evidence/: "
                      "Git gives no patch of a binary file", result.stdout)
        self.assertEqual(json.loads(log.read_text(encoding="utf-8"))["secrets_not_scanned"],
                         {"files": ["app/src/data.db", "keyturn/client/evidence/t1/notes.txt"], "evidence_images": 1})

    def test_the_history_scan_finds_a_secret_before_any_base_and_never_shows_it(self):
        token = fake_token()
        self.put("app/src/old.py", f'TOKEN = "{token}"\n')
        self.commit("an old secret")
        self.put("app/src/old.py", "TOKEN = None\n")
        self.commit("take it out")
        result = subprocess.run([sys.executable, str(GATE), "--secrets-history"], cwd=self.root, env=self.env,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL secrets: github-pat in app/src/old.py:1", result.stdout)
        self.assertNotIn(token, result.stdout + result.stderr)

    def test_a_local_attribute_does_not_hide_a_binary_file(self):
        (self.root / "app/src/blob.txt").write_bytes(b"text\0more")
        (self.root / "app/src/copy.txt").write_bytes(b"text\0more")  # the same blob at a second path
        (self.root / ".git/info").mkdir(exist_ok=True)
        (self.root / ".git/info/attributes").write_text("*.txt diff\n", encoding="utf-8")
        self.commit("a file with a NUL byte")
        self.assertIn("NOT SCANNED: secrets in 2 binary files: app/src/blob.txt, app/src/copy.txt", self.gate().stdout)

    def test_the_history_scan_passes_a_clean_history(self):
        result = subprocess.run([sys.executable, str(GATE), "--secrets-history"], cwd=self.root, env=self.env,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS secrets: betterleaks", result.stdout)

    def test_a_secret_already_at_the_base_is_not_the_range_s(self):
        self.put("app/src/old.py", f'TOKEN = "{fake_token()}"\n')
        self.base = self.commit("an old secret")
        self.put("app/src/main.py", "print('changed')\n")
        self.commit("change")
        self.assertIn("PASS secrets: betterleaks", self.gate().stdout)

    def test_the_scanner_s_own_ways_to_let_a_finding_through_do_not_work_in_the_repository(self):
        token = fake_token()
        self.put("app/src/client.py", f'TOKEN = "{token}"  # gitleaks:allow betterleaks:allow\n')
        self.commit("add a client")
        first = self.gate()
        self.assert_fails(first, "FAIL secrets: github-pat in app/src/client.py:1")
        report = Path(self.tmp.name) / "report.json"
        scanner = Path(self.tmp.name) / "scanner"
        gate = load_gate()
        binary = gate.install_scanner("betterleaks", gate.load_pin("betterleaks"), Path(SCANNERS.name), scanner)
        direct = subprocess.run([str(binary), "git", "--redact", "--silent", "--no-allow-signatures", "-o", str(report),
                        f"--revision={self.base}..HEAD", str(self.root)], capture_output=True, env={"PATH": os.defpath})
        self.assertEqual(direct.returncode, 1, direct.stderr)  # the planted finding
        fingerprint = json.loads(report.read_text(encoding="utf-8"))["findings"][0]["match"]["fingerprint"]
        allow_all = '[extend]\nuseDefault = true\n[[allowlists]]\npaths = [".*"]\n'
        for name in (".betterleaks.toml", ".gitleaks.toml", "app/.betterleaks.toml"):
            self.put(name, allow_all)
        for name in (".betterleaksignore", ".gitleaksignore"):
            self.put(name, fingerprint + "\n")
        self.commit("let it through")
        result = self.gate()
        self.assert_fails(result, "FAIL secrets: github-pat in app/src/client.py:1")
        self.assert_not_shown(token, result)

    def test_the_maintainer_s_ignore_file_at_the_base_lets_a_finding_through_and_no_role_changes_it(self):
        token = fake_token()
        self.put("app/src/client.py", f'TOKEN = "{token}"\n')
        self.commit("add a client")
        gate = load_gate()
        scanner = Path(self.tmp.name) / "scanner"
        binary = gate.install_scanner("betterleaks", gate.load_pin("betterleaks"), Path(SCANNERS.name), scanner)
        report = Path(self.tmp.name) / "report.json"
        direct = subprocess.run([str(binary), "git", "--redact", "--silent", "-o", str(report), f"--revision={self.base}..HEAD",
                        str(self.root)], capture_output=True, env={"PATH": os.defpath})
        self.assertEqual(direct.returncode, 1, direct.stderr)  # the planted finding
        fingerprint = json.loads(report.read_text(encoding="utf-8"))["findings"][0]["match"]["fingerprint"]
        self.git("reset", "-q", "--hard", self.base)
        self.put("keyturn/secret-scan-ignore.txt", fingerprint + "\n")
        self.base = self.commit("the maintainer lets the revoked token through (ADR-0002)")
        self.put("app/src/client.py", f'TOKEN = "{token}"\n')
        self.commit("add a client")
        self.assertIn("PASS secrets: betterleaks", self.gate().stdout)

        # Changed in the range, it is not read, and the change fails as one to a protected path.
        self.put("keyturn/secret-scan-ignore.txt", "")
        self.commit("change the ignore file")
        self.assert_fails(self.gate(), "FAIL protected-paths: keyturn/secret-scan-ignore.txt")
        self.git("reset", "-q", "--hard", "HEAD~2")
        other = fake_token()
        self.put("app/src/other.py", f'TOKEN = "{other}"\n')
        self.put("keyturn/secret-scan-ignore.txt", fingerprint + "\n" + "0" * 64 + "\n")
        self.commit("another token, and the ignore file changed")
        result = self.gate()
        self.assert_fails(result, "FAIL secrets: github-pat in app/src/other.py:1")
        self.assert_not_shown(other, result)


class ReleaseServer:
    """A local HTTPS server for the scanner downloads (ADR 0139), with a certificate made for the test, which curl trusts
    through CURL_CA_BUNDLE. Each path answers one way: the archive, a cut transfer (curl sees it, or does not), an HTTP
    error, and redirects to HTTPS or to plain HTTP. `hits` counts the requests for each path."""

    def __init__(self, folder: Path, archive: bytes):
        import http.server
        import ssl
        import threading
        if shutil.which("openssl") is None or shutil.which("curl") is None:
            raise unittest.SkipTest("openssl and curl are needed for a local HTTPS server")
        self.cert, key = folder / "cert.pem", folder / "key.pem"
        made = subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key), "-out",
                               str(self.cert), "-days", "1", "-subj", "/CN=127.0.0.1",
                               "-addext", "subjectAltName=IP:127.0.0.1"], capture_output=True)
        if made.returncode != 0:
            raise unittest.SkipTest(f"openssl could not make a certificate: {made.stderr.decode(errors='replace')}")
        self.archive, self.hits, self.cuts, self.agents = archive, {}, {}, []
        server = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                name = self.path.lstrip("/")
                server.hits[name] = server.hits.get(name, 0) + 1
                server.agents.append(self.headers.get("User-Agent", ""))
                if name == "archive" or (name == "flaky" and server.hits[name] > server.cuts.get(name, 0)):
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(server.archive)))
                    self.end_headers()
                    self.wfile.write(server.archive)
                elif name in ("short", "flaky"):  # ends before the length it announced: curl sees it
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(server.archive)))
                    self.end_headers()
                    self.wfile.write(server.archive[:-10])
                    self.close_connection = True
                elif name == "unannounced":  # no length, ended early: curl may not see it, the checksum does
                    self.send_response(200)
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(server.archive[:-10])
                    self.close_connection = True
                elif name == "to-https":
                    self.send_response(302)
                    self.send_header("Location", f"{server.url}/archive")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                elif name == "to-http":
                    self.send_response(302)
                    self.send_header("Location", f"http://127.0.0.1:{server.port}/archive")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                else:
                    self.send_error(500)

            def log_message(self, format, *args):
                pass

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(str(self.cert), str(key))
        self.httpd.socket = context.wrap_socket(self.httpd.socket, server_side=True)
        self.port = self.httpd.server_address[1]
        self.url = f"https://127.0.0.1:{self.port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


class InstallScannerTest(unittest.TestCase):
    """The gate installs a scanner only from the archive it pins, checked on every run (ADR 0120), downloaded with curl
    over HTTPS only, with a fixed number of tries (ADR 0139)."""

    def setUp(self):
        self.gate = load_gate()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.source = self.folder / "release.tar.gz"
        self.make_archive(self.source, {"scanner": b"#!/bin/sh\necho scanner 1.0\n", "README.md": b"readme"})
        self.server = ReleaseServer(self.folder, self.source.read_bytes())
        self.addCleanup(self.server.close)
        # The gate's own copy of the environment: curl trusts the test's certificate, and reaches the local server
        # directly, whatever proxy the caller has set.
        self.gate.ENV.update(CURL_CA_BUNDLE=str(self.server.cert), NO_PROXY="127.0.0.1", no_proxy="127.0.0.1")
        self.pin = {"version": "1.0", "url": f"{self.server.url}/archive", "binary": "scanner",
                    "sha256": {"linux_x64": self.gate.file_sha256(self.source)}}
        self.runs = 0

    @staticmethod
    def make_archive(target: Path, files: dict[str, bytes]) -> None:
        with tarfile.open(target, "w:gz") as bundle:
            for name, data in files.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                bundle.addfile(info, io.BytesIO(data))

    def install(self, pin: dict | None = None, platform_id: str = "linux_x64") -> Path:
        self.runs += 1
        temp = self.folder / f"run{self.runs}"
        temp.mkdir()
        return self.gate.install_scanner("scanner", pin or self.pin, self.folder / "cache", temp, platform_id)

    def at(self, name: str) -> dict:
        return dict(self.pin, url=f"{self.server.url}/{name}")

    def cache_left(self) -> list[str]:
        return sorted(path.name for path in (self.folder / "cache" / "scanners").iterdir())

    def test_the_pinned_archive_is_downloaded_once_and_its_binary_unpacked_on_every_run(self):
        binary = self.install()
        self.assertEqual(binary.read_bytes(), b"#!/bin/sh\necho scanner 1.0\n")
        self.assertTrue(os.access(binary, os.X_OK))
        self.server.close()  # a second run needs no network
        again = self.install()
        self.assertNotEqual(binary.parent, again.parent)
        self.assertEqual(again.read_bytes(), binary.read_bytes())
        self.assertEqual(self.server.hits, {"archive": 1})

    def test_a_changed_cached_archive_is_downloaded_again(self):
        self.install()
        cached = self.folder / "cache" / "scanners" / "scanner-1.0-linux_x64.tar.gz"
        self.make_archive(cached, {"scanner": b"changed"})
        self.assertEqual(self.install().read_bytes(), b"#!/bin/sh\necho scanner 1.0\n")

    def test_a_download_that_does_not_match_the_pin_is_tried_three_times_then_stops_the_gate(self):
        self.server.archive = b"another build"
        with self.assertRaises(self.gate.SetupError) as raised:
            self.install()
        self.assertIn("not the pinned", str(raised.exception))
        self.assertIn("after 3 tries", str(raised.exception))
        self.assertEqual(self.server.hits, {"archive": 3})
        self.assertEqual(self.cache_left(), [])

    def test_a_failed_download_is_tried_three_times_and_leaves_nothing_in_the_cache(self):
        with self.assertRaises(self.gate.SetupError) as raised:
            self.install(self.at("missing"))
        self.assertIn("curl failed", str(raised.exception))
        self.assertIn("after 3 tries", str(raised.exception))
        self.assertEqual(self.server.hits, {"missing": 3})
        self.assertEqual(self.cache_left(), [])

    def test_a_cut_download_is_tried_again_whether_curl_sees_it_or_only_the_checksum_does(self):
        for name, caught_by in (("short", ("curl failed (exit 18)",)), ("unannounced", ("not the pinned", "curl failed"))):
            with self.subTest(name), self.assertRaises(self.gate.SetupError) as raised:
                self.install(self.at(name))
            self.assertTrue(any(text in str(raised.exception) for text in caught_by), str(raised.exception))
            self.assertIn("after 3 tries", str(raised.exception))
            self.assertEqual(self.server.hits[name], 3)
        self.assertEqual(self.cache_left(), [])
        self.server.cuts["flaky"] = 2  # cut twice, then whole: the third try installs it
        self.assertEqual(self.install(self.at("flaky")).read_bytes(), b"#!/bin/sh\necho scanner 1.0\n")
        self.assertEqual(self.server.hits["flaky"], 3)
        self.assertEqual(self.cache_left(), ["scanner-1.0-linux_x64.tar.gz"])

    def test_a_redirect_is_followed_over_https_only(self):
        self.assertEqual(self.install(self.at("to-https")).read_bytes(), b"#!/bin/sh\necho scanner 1.0\n")
        (self.folder / "cache" / "scanners" / "scanner-1.0-linux_x64.tar.gz").unlink()
        self.server.hits.clear()
        with self.assertRaises(self.gate.SetupError) as raised:
            self.install(self.at("to-http"))
        self.assertIn("curl failed", str(raised.exception))
        self.assertEqual(self.server.hits, {"to-http": 3})  # the plain-HTTP target was never asked
        self.assertEqual(self.cache_left(), [])

    def test_an_http_url_is_refused_before_any_connection(self):
        with self.assertRaises(self.gate.SetupError) as raised:
            self.install(dict(self.pin, url=f"http://127.0.0.1:{self.server.port}/archive"))
        self.assertIn("curl failed", str(raised.exception))
        self.assertEqual(self.server.hits, {})
        for url in ((self.folder / "release.tar.gz").as_uri(), "ftp://127.0.0.1/archive"):
            with self.assertRaises(self.gate.SetupError):
                self.install(dict(self.pin, url=url))
        self.assertEqual(self.cache_left(), [])

    def test_the_person_s_curl_configuration_is_not_read(self):
        home = self.folder / "home"
        home.mkdir()
        (home / ".curlrc").write_text('user-agent = "from-curlrc"\n', encoding="utf-8")
        env = dict(self.gate.ENV, HOME=str(home), CURL_HOME=str(home))
        # This curl reads that file when it is not told not to.
        subprocess.run(["curl", "-sS", "-o", os.devnull, f"{self.server.url}/archive"], env=env, check=True)
        self.assertEqual(self.server.agents, ["from-curlrc"])
        self.gate.ENV.update(HOME=str(home), CURL_HOME=str(home))
        self.assertEqual(self.install().read_bytes(), b"#!/bin/sh\necho scanner 1.0\n")
        self.assertEqual(len(self.server.agents), 2)
        self.assertNotEqual(self.server.agents[1], "from-curlrc")

    def test_no_curl_stops_the_gate_unless_the_cached_archive_matches(self):
        self.gate.ENV["PATH"] = str(self.folder / "no-tools")
        with self.assertRaises(self.gate.SetupError) as raised:
            self.install()
        self.assertIn("curl is not on PATH", str(raised.exception))
        self.assertEqual(self.cache_left(), [])
        self.gate.ENV["PATH"] = os.environ.get("PATH", os.defpath)
        self.install()
        self.gate.ENV["PATH"] = str(self.folder / "no-tools")
        self.assertEqual(self.install().read_bytes(), b"#!/bin/sh\necho scanner 1.0\n")

    def test_a_platform_with_no_pin_and_an_archive_without_the_binary_stop_the_gate(self):
        with self.assertRaises(self.gate.SetupError) as raised:
            self.install(platform_id="darwin_arm64")
        self.assertIn("has no pin for this platform (darwin_arm64)", str(raised.exception))
        other = self.folder / "other.tar.gz"
        self.make_archive(other, {"bin/other": b"x"})
        self.server.archive = other.read_bytes()
        with self.assertRaises(self.gate.SetupError) as raised:
            self.install(dict(self.pin, sha256={"linux_x64": self.gate.file_sha256(other)}))
        self.assertIn("no single file named scanner", str(raised.exception))

    def test_the_shipped_pin_is_one_the_gate_reads(self):
        pin = self.gate.load_pin(self.gate.SECRET_SCANNER)
        self.assertEqual(sorted(pin["sha256"]), ["darwin_arm64", "darwin_x64", "linux_arm64", "linux_x64"])
        self.assertTrue(pin["url"].startswith("https://"))


class SecretScanFailsClosedTest(unittest.TestCase):
    """A scan that is not complete never passes (ADR 0104): checked with a stand-in for the scanner."""

    def setUp(self):
        self.gate = load_gate()
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        self.root = self.folder / "project"
        self.root.mkdir()
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")} | {"GIT_CONFIG_GLOBAL": os.devnull}
        for args in (["init", "-q", "-b", "main"], ["-c", "user.email=t@example.com", "-c", "user.name=T", "commit", "-q",
                                                     "--allow-empty", "-m", "base"]):
            subprocess.run(["git", *args], cwd=self.root, env=env, check=True)
        self.head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.root, env=env, capture_output=True,
                                   text=True, check=True).stdout.strip()
        self.runs = 0

    def tearDown(self):
        self.tmp.cleanup()

    RULES = "title = 'x'\nprefilter = \'\'\'\nmatchesAny(attributes[\"path\"], [`vendor/`])\n\'\'\'\n\n[[rules]]\nid = 'x'\n"

    def scan(self, exit_code: int, report: dict | None, log: str = "", rules: str | None = RULES) -> Any:
        """Run check_secrets with a scanner that prints `rules` for `config show toml` (or fails), writes `report`,
        prints `log` on stderr, and exits `exit_code`."""
        self.runs += 1
        stand_in = self.folder / f"scanner{self.runs}"
        stand_in.write_text("#!" + sys.executable + "\nimport json, sys\n"
                            f"if sys.argv[1] == 'config':\n    rules = {rules!r}\n"
                            "    sys.exit(1) if rules is None else (print(rules, end=''), sys.exit(0))\n"
                            "config = [a for a in sys.argv if a.startswith('--config=')]\n"
                            "assert config and 'prefilter' not in open(config[0].split('=', 1)[1]).read()\n"
                            f"out = sys.argv[sys.argv.index('-o') + 1]\nreport = {report!r}\n"
                            "if report is not None:\n    open(out, 'w').write(json.dumps(report))\n"
                            f"sys.stderr.write({log!r})\nsys.exit({exit_code})\n", encoding="utf-8")
        stand_in.chmod(0o755)
        temp = self.folder / f"temp{self.runs}"
        temp.mkdir()
        return self.gate.check_secrets(self.root, self.head, self.head, stand_in, "2.0.3", temp, 60)

    @staticmethod
    def report(findings: list | None = None, **scan) -> dict:
        findings = findings or []
        return {"schema_version": "1", "findings": findings,
                "scan": {"state": "complete", "betterleaks_version": "2.0.3", "num_findings": len(findings)} | scan}

    def test_a_complete_scan_with_no_finding_passes(self):
        self.assertTrue(self.scan(0, self.report()).passed)

    def test_an_incomplete_scan_stops_the_gate(self):
        finding = {"rule_id": "github-pat", "location": {"path": "a.py", "start_line": 3},
                   "attributes": {"git.sha": "a" * 40}, "match": {"value": "REDACTED"}}
        cases = {
            "content it skipped": (0, self.report(), "9:53AM WRN skipped Git content over a limit error=\"too big\"\n"),
            "another exit code": (2, self.report(), ""),
            "no report": (0, None, ""),
            "a report that is not complete": (0, self.report(state="partial"), ""),
            "another version": (0, self.report(betterleaks_version="2.0.4"), ""),
            "a count that does not match": (0, self.report(num_findings=1), ""),
            "findings with exit 0": (0, self.report([finding]), ""),
            "exit 1 with no findings": (1, self.report(), "9:53AM WRN leaks found: 0\n"),
        }
        # Each stops the gate (exit 2), so that a FAIL secrets line always means a secret was found.
        for name, (code, report, log) in cases.items():
            with self.subTest(name), self.assertRaises(self.gate.SetupError):
                self.scan(code, report, log)
        for rules in (None, "title = 'x'\n", "prefilter = 'x'\n[[rules]]\n", "[extend]\nuseDefault = true\n[[rules]]\n"):
            with self.subTest(rules=rules), self.assertRaises(self.gate.SetupError):
                self.scan(0, self.report(), rules=rules)
        with self.assertRaises(self.gate.SetupError) as raised:
            self.scan(0, self.report(), "9:53AM WRN skipped Git content over a limit error=\"too big\" content=\"x\"\n")
        self.assertEqual(raised.exception.problems,
                         ["betterleaks did not scan everything: skipped Git content over a limit"])

    def test_a_finding_is_named_by_its_rule_file_line_and_commit(self):
        finding = {"rule_id": "github-pat", "location": {"path": "a.py", "start_line": 3},
                   "attributes": {"git.sha": "a" * 40}, "match": {"value": "REDACTED"}}
        result = self.scan(1, self.report([finding]), "9:53AM WRN leaks found: 1\n")
        self.assertEqual(result.line(), f"FAIL secrets: github-pat in a.py:3 at {'a' * 12}")


class TaskRangeTest(unittest.TestCase):
    """The gate finds a task's base and the other roles' commits itself, as in CI (ADR 0043)."""

    # The attributes GateTest's setUp sets, which the borrowed helpers use.
    tmp: tempfile.TemporaryDirectory
    root: Path
    profiles: Path
    env: dict[str, str]
    base: str

    # The repository and its helpers are GateTest's; its tests are not run again here.
    tearDown, write_profile, git, put, commit, gate, assert_fails = (
        GateTest.tearDown, GateTest.write_profile, GateTest.git, GateTest.put, GateTest.commit, GateTest.gate,
        GateTest.assert_fails)

    STEPS = ("spec", "design", "conventions", "implement", "qa", "security-review", "review", "deliver")
    CONVENTIONS_PROFILE = {"test_in_ci_the_profile_conventions_writes_is_read": dict(PROFILE, checks=PROFILE["checks"] + [
        {"name": "extra", "run": [PY, "-c", "pass"]}])}

    def setUp(self):
        GateTest.setUp(cast(GateTest, self))  # GateTest's setup, without inheriting its tests
        self.git("switch", "-q", "-c", "task/t1")
        self.lines: list[str] = []
        self.done: set[str] = set()
        self.record()  # started
        self.put("keyturn/client/requirements.md", "# Requirements\n")
        self.step("spec")
        self.put("keyturn/internal/conventions.md", "# Conventions\n")
        self.put(".lintrc", "rules\n")
        if self._testMethodName in self.CONVENTIONS_PROFILE:  # what that test's conventions step writes in the profile
            self.put(f"{PROJECT_PROFILES}/fake/profile.json", json.dumps(self.CONVENTIONS_PROFILE[self._testMethodName]))
        self.step("conventions")

    def state_text(self) -> str:
        rows = "\n".join(f"| {step} | {'done' if step in self.done else 'not started'} | | | |" for step in self.STEPS)
        commits = "\n".join(self.lines) or "None."
        return (f"# Task state: t1\n\n- Task: t1\n\n## Steps\n\n| Step | Status | Output | Commit | Notes |\n"
                f"|---|---|---|---|---|\n{rows}\n\n## Commits\n\n<!--\n- `0000000`: spec, round 1\n-->\n\n"
                f"{commits}\n\n## History\n\n- started\n")

    def record(self) -> str:
        """A state commit, listing every commit since the last one listed."""
        listed = {line.split("`")[1] for line in self.lines}
        head = self.git("rev-parse", "HEAD")
        if head != self.base:
            for commit in self.git("rev-list", "--reverse", f"{self.base}..HEAD").split():
                if commit[:7] not in listed:
                    self.lines.append(f"- `{commit[:7]}`: {self.roles.get(commit, 'deliver')}, round 1")
        self.put("keyturn/internal/state/t1.md", self.state_text())
        return self.commit("state")

    @property
    def roles(self) -> dict:
        if not hasattr(self, "_roles"):
            self._roles = {}
        return self._roles

    def step(self, role: str, done: bool = True) -> str:
        commit = self.commit(role)
        self.roles[commit] = role
        if done:
            self.done.add(role)
        self.record()
        return commit

    def task_gate(self, *extra: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(GATE), "--task", "t1", "--default-branch", "main",
                               "--profiles", str(self.profiles), *extra],
                              cwd=self.root, env=self.env, capture_output=True, text=True)

    def test_a_task_s_range_passes_with_the_roles_found_from_the_state_file(self):
        self.put("app/src/main.py", "print('task')\n")
        self.step("implement")
        self.put("app/qa/test_more.txt", "")
        self.step("qa")
        result = self.task_gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f"gate: passed, not scanned [app]: sast, dependencies ({self.base[:12]}..", result.stdout)

    def test_in_ci_a_developer_change_to_the_profile_is_not_read(self):
        self.put(f"{PROJECT_PROFILES}/fake/profile.json", json.dumps(dict(PROFILE, checks=[{"name": "build", "run": [PY, "-c", "pass"]}])))
        self.put("app/BROKEN", "")
        self.step("implement")
        result = self.task_gate()
        self.assert_fails(result, f"FAIL protected-paths: {PROJECT_PROFILES}/fake/profile.json")
        self.assert_fails(result, "FAIL build [app]: exit 1")

    def test_in_ci_the_profile_conventions_writes_is_read(self):
        self.put("app/src/main.py", "print('task')\n")
        self.step("implement")
        result = self.task_gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS extra [app]: ok", result.stdout)

    def test_the_head_state_commit_that_no_line_lists_is_deliver_s(self):
        self.put("app/src/main.py", "print('task')\n")
        self.step("implement")
        head = self.git("rev-parse", "HEAD")
        self.assertNotIn(head[:7], self.state_text())
        self.assertEqual(self.task_gate().returncode, 0)

    def test_a_developer_commit_that_no_line_lists_is_checked_as_the_developer_s(self):
        self.put("app/src/main.py", "print('task')\n")
        self.step("implement")
        self.put("app/qa/test_qa.txt", "changed by the developer")
        self.commit("not listed")
        self.put("app/src/main.py", "print('again')\n")
        self.commit("not listed either")
        self.put("keyturn/internal/state/t1.md", self.state_text() + "\n")
        self.commit("state that lists nothing new")
        self.assert_fails(self.task_gate(), "FAIL protected-paths: app/qa/test_qa.txt")

    def test_a_developer_commit_relabelled_as_qa_s_at_the_head_stops_the_gate(self):
        self.put("app/src/main.py", "print('task')\n")
        developer = self.step("implement")
        self.lines = [line.replace("implement", "qa") if developer[:7] in line else line for line in self.lines]
        self.record()
        result = self.task_gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("(qa): changes app/src/main.py", result.stderr)

    def test_a_later_line_naming_a_document_role_is_never_trusted(self):
        self.put(".lintrc", "weaker rules\n")
        developer = self.commit("the developer weakens the linter")
        self.roles[developer] = "conventions"
        self.record()
        result = self.task_gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("a later line naming a document role is never trusted", result.stderr)

    def test_an_answer_after_the_developer_s_commits_is_found_from_the_head(self):
        self.put("app/src/main.py", "print('task')\n")
        self.step("implement", done=False)
        self.put("keyturn/internal/design-answers.md", "# Design answers\n\n## A-1\n")
        self.step("answer", done=False)
        self.put("app/src/main.py", "print('task, with the answer')\n")
        self.step("implement")
        result = self.task_gate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_developer_commit_relabelled_as_an_answer_stops_the_gate(self):
        self.put("app/src/main.py", "print('task')\n")
        developer = self.step("implement")
        self.lines = [line.replace("implement", "answer") if developer[:7] in line else line for line in self.lines]
        self.record()
        result = self.task_gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("(answer): changes app/src/main.py", result.stderr)

    def redo_design(self) -> str:
        """Redo design and conventions before implement, as deliver does after the maintainer's decision; return the state
        commit that records conventions as done again."""
        self.done -= {"design", "conventions"}
        self.record()  # deliver sets the steps back
        self.put("keyturn/internal/design.md", DESIGN + "\nRedone.\n")
        self.step("design")
        self.put("keyturn/internal/conventions.md", "# Conventions, redone\n")
        self.step("conventions")
        return self.git("rev-parse", "HEAD")

    def test_a_redo_of_the_documents_without_the_maintainer_s_vouch_stops_the_gate(self):
        self.redo_design()
        self.put("app/src/main.py", "print('task')\n")
        self.step("implement")
        result = self.task_gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("a later line naming a document role is never trusted", result.stderr)

    def test_a_redo_the_maintainer_vouched_for_passes(self):
        vouched = self.redo_design()
        self.put("app/src/main.py", "print('task')\n")
        self.step("implement")
        other = "t2:" + "a" * 40
        result = self.task_gate("--documents-vouched", f"{other}, t1:{vouched}\n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_vouched_version_after_a_developer_commit_is_refused(self):
        self.put("app/src/main.py", "print('early')\n")
        early = self.commit("the developer, before the vouched version")
        self.roles[early] = "implement"
        vouched = self.record()
        self.put("app/src/main.py", "print('task')\n")
        self.step("implement")
        result = self.task_gate("--documents-vouched", f"t1:{vouched}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("is listed there as implement's", result.stderr)

    def test_a_vouched_version_that_does_not_list_every_commit_before_it_is_refused(self):
        self.put("keyturn/internal/adr/0002-a-forged-allowance.md", ADR.replace("0001", "0002"))
        self.commit("the developer's ADR, listed by nothing")
        self.put("keyturn/internal/state/t1.md", self.state_text() + "- resumed\n")  # a state file that does not list it
        vouched = self.commit("a forged state commit")
        self.put("app/src/main.py", "print('task')\n")
        self.step("implement")
        result = self.task_gate("--documents-vouched", f"t1:{vouched}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("does not list", result.stderr)

    def test_a_vouched_commit_that_is_not_a_state_commit_is_refused(self):
        vouched = self.step("implement", done=False)
        result = self.task_gate("--documents-vouched", f"t1:{vouched}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("not a commit that changes only", result.stderr)

    def test_a_vouched_version_after_implement_started_is_refused(self):
        self.put("app/src/main.py", "print('task')\n")
        self.step("implement")
        vouched = self.git("rev-parse", "HEAD")
        result = self.task_gate("--documents-vouched", f"t1:{vouched}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("conventions done and implement not started", result.stderr)

    def test_a_malformed_or_doubled_vouch_stops_the_gate(self):
        self.put("app/src/main.py", "print('task')\n")
        self.step("implement")
        for value, message in (("t1:abc", "is not `<task>:<full SHA>`"), (f"t1:{'a' * 40} t1:{'b' * 40}", "has 2 entries")):
            with self.subTest(value=value):
                result = self.task_gate("--documents-vouched", value)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn(message, result.stderr)

    def test_a_vouch_without_task_is_refused(self):
        result = self.gate("--documents-vouched", f"t1:{'a' * 40}")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("--documents-vouched go with --task", result.stderr)

    def test_a_task_before_conventions_is_recorded_stops_the_gate(self):
        self.git("switch", "-q", "-c", "task/t2", "main")
        self.put("keyturn/internal/state/t2.md", "# Task state: t2\n\n## Steps\n\n| conventions | not started | | | |\n")
        self.commit("started")
        result = subprocess.run([sys.executable, str(GATE), "--task", "t2", "--default-branch", "main",
                                 "--profiles", str(self.profiles)], cwd=self.root, env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("the conventions step is not recorded yet", result.stderr)

    def test_a_default_branch_that_does_not_give_the_task_s_base_stops_the_gate(self):
        spec = next(commit for commit, role in self.roles.items() if role == "spec")
        self.git("branch", "-f", "main", spec)
        result = self.task_gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("not added on the task branch after it left main", result.stderr)

    def test_a_state_file_added_after_another_commit_stops_the_gate(self):
        self.git("switch", "-q", "-c", "task/t3", "main")
        self.put("app/src/main.py", "print('before the state file')\n")
        self.commit("a commit before the task started")
        self.put("keyturn/internal/state/t3.md", self.state_text().replace("t1", "t3"))
        self.commit("started")
        result = subprocess.run([sys.executable, str(GATE), "--task", "t3", "--default-branch", "main",
                                 "--profiles", str(self.profiles)], cwd=self.root, env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("whose parent is not where the task branch left", result.stderr)

    def outcome(self, result: subprocess.CompletedProcess) -> tuple[int, list[str]]:
        lines = [line for line in result.stdout.splitlines() if line.startswith(("PASS ", "FAIL "))]
        return result.returncode, lines

    def test_the_task_mode_gives_the_same_result_as_deliver_s_call(self):
        self.put("app/src/main.py", "print('task')\n")
        self.step("implement")
        self.put("app/qa/test_more.txt", "")
        self.step("qa")
        self.put("app/BROKEN", "")  # the fake profile's build fails while it exists
        self.step("implement")
        others = []
        for commit in self.git("rev-list", "--reverse", f"{self.base}..HEAD").split():
            role = self.roles.get(commit, "deliver")
            if role != "implement":
                others += ["--others", f"{role}:{commit}"]
        by_task = self.task_gate()
        by_deliver = self.gate(*others)
        self.assertEqual(by_task.returncode, 1, by_task.stdout + by_task.stderr)
        self.assertEqual(self.outcome(by_task), self.outcome(by_deliver))

    def test_a_commit_named_as_two_roles_at_the_head_stops_the_gate(self):
        qa = self.commit("qa")
        self.roles[qa] = "qa"
        self.record()
        self.lines.append(f"- `{qa[:7]}`: review, round 1")
        self.record()
        result = self.task_gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("and as qa's too", result.stderr)

    def test_a_developer_commit_also_named_as_qa_s_stops_the_gate(self):
        self.put("app/qa/test_qa.txt", "changed by the developer")
        developer = self.step("implement")
        self.lines.append(f"- `{developer}`: qa, round 1")
        self.record()
        result = self.task_gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("and as implement's too", result.stderr)

    def test_a_listed_commit_that_is_not_in_the_range_stops_the_gate(self):
        self.lines.append(f"- `{self.base[:7]}`: qa, round 1")
        self.record()
        result = self.task_gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("is not a commit it could list", result.stderr)

    def test_an_unknown_step_stops_the_gate(self):
        qa = self.commit("qa")
        self.roles[qa] = "build"
        self.record()
        result = self.task_gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("build is not a step of the task state file", result.stderr)

    def test_a_state_file_deleted_at_the_head_stops_the_gate(self):
        self.git("rm", "-q", "keyturn/internal/state/t1.md")
        self.commit("delete the state file")
        result = self.task_gate()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("missing at the head", result.stderr)

    def test_a_task_name_that_is_not_one_stops_the_gate(self):
        for name in ("A", "a/b", "-x"):
            result = subprocess.run([sys.executable, str(GATE), f"--task={name}", "--default-branch", "main",
                                     "--profiles", str(self.profiles)], cwd=self.root, env=self.env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2, name + result.stdout + result.stderr)
            self.assertIn("not a task name", result.stderr)

    def test_an_unlisted_role_commit_at_the_head_is_checked_as_the_developer_s(self):
        self.put("app/qa/test_more.txt", "")
        self.commit("a qa commit no state commit lists yet")
        self.assert_fails(self.task_gate(), "FAIL protected-paths: app/qa/test_more.txt")

    def test_a_developer_commit_after_the_record_is_checked_as_the_developer_s(self):
        recorded = self.state_text()
        conventions = next(c for c, role in self.roles.items() if role == "conventions")
        # A later developer commit whose hash starts like the conventions commit's is not taken for it: the record's
        # line still names only the commit before it, so the developer's change to the linter config is checked.
        self.put(".lintrc", "weaker rules\n")
        developer = self.commit("the developer weakens the linter")
        self.roles[developer] = "implement"
        self.record()
        self.assertIn(conventions[:7], recorded)
        self.assert_fails(self.task_gate(), "FAIL protected-paths: .lintrc")

    def test_full_hashes_are_read_too(self):
        self.lines = [line.replace(line.split("`")[1], self.git("rev-parse", line.split("`")[1])) for line in self.lines]
        self.put("app/src/main.py", "print('task')\n")
        self.step("implement")
        self.assertEqual(self.task_gate().returncode, 0)

    def test_others_with_task_is_refused(self):
        result = self.task_gate("--others", f"qa:{self.base}")
        self.assertEqual(result.returncode, 2)
        self.assertIn("--task needs --default-branch", result.stderr)


class ShippedProfiles(unittest.TestCase):
    """While keyturn ships go and react-spa (until #356), the gate reads each from keyturn's profiles/, and each has the
    README the roles read (ADR 0131). Their behaviour is tested with the test profile."""

    def test_the_gate_reads_every_shipped_profile_and_each_has_a_readme(self):
        gate = load_gate()
        folders = sorted(p for p in (GATE.parent.parent / "profiles").iterdir() if p.is_dir())
        self.assertTrue(folders)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

            def git(*args: str) -> str:
                return subprocess.run(["git", *args], cwd=root, env=env, check=True, capture_output=True, text=True).stdout.strip()
            root.mkdir()
            git("init", "-q")
            (root / "keyturn").mkdir()
            (root / "keyturn" / "config.json").write_text(json.dumps({"client_language": "en", "english_only": True, "parts": [
                {"path": folder.name, "profile": folder.name} for folder in folders]}), encoding="utf-8")
            git("add", "-A")
            git("-c", "user.email=t@example.com", "-c", "user.name=T", "commit", "-q", "-m", "config")
            commit = git("rev-parse", "HEAD")
            scratch = Path(temp) / "scratch"
            scratch.mkdir()
            parts = gate.load_parts(root, commit, "the base", GATE.parent.parent / "profiles", scratch)
        self.assertEqual([part.profile["name"] for part in parts], [folder.name for folder in folders])
        self.assertFalse(any(part.project for part in parts))
        for folder in folders:
            with self.subTest(profile=folder.name):
                self.assertTrue((folder / "README.md").is_file())

    def test_browser_server_is_optional_and_an_object(self):
        """browser_server is read by the adapter's start script only (ADR 0135); when present, an object."""
        gate = load_gate()
        react = json.loads((GATE.parent.parent / "profiles" / "react-spa" / "profile.json").read_text(encoding="utf-8"))
        self.assertIn("browser_server", react)
        self.assertEqual(gate.profile_problems("fake", {**PROFILE, "browser_server": {}}), [])
        self.assertEqual(gate.profile_problems("fake", {**PROFILE, "browser_server": []}),
                         ["profile fake: browser_server: must be an object (see the adapter's browser_server.py)"])

    # The react-spa profile's own commands, which no test of the gate runs, are checked here until #356 removes it.

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_react_spa_reads_every_package_with_an_install_script_but_the_part_itself(self):
        profile = json.loads((GATE.parent.parent / "profiles" / "react-spa" / "profile.json").read_text(encoding="utf-8"))
        lock = {"lockfileVersion": 3, "packages": {
            "": {"name": "app", "hasInstallScript": True},
            "node_modules/plain": {"version": "1.0.0"},
            "node_modules/native": {"version": "2.0.0", "hasInstallScript": True},
            "node_modules/a/node_modules/@scope/deep": {"version": "3.1.0", "hasInstallScript": True}}}
        read = profile["install_scripts"]["read"]
        result = subprocess.run(read, input=json.dumps(lock), capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.split(), ["native@2.0.0", "@scope/deep@3.1.0"])
        empty = subprocess.run(read, input="", capture_output=True, text=True, check=True)
        self.assertEqual(empty.stdout, "")

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_react_spa_finds_an_installed_script_that_the_lock_file_does_not_mark(self):
        profile = json.loads((GATE.parent.parent / "profiles" / "react-spa" / "profile.json").read_text(encoding="utf-8"))
        installed = profile["install_scripts"]["installed"]
        with tempfile.TemporaryDirectory() as folder:
            part = Path(folder)

            def package(key: str, manifest: dict, gyp: bool = False) -> None:
                (part / key).mkdir(parents=True)
                (part / key / "package.json").write_text(json.dumps(manifest), encoding="utf-8")
                if gyp:
                    (part / key / "binding.gyp").write_text("{}", encoding="utf-8")

            def compare(packages: dict) -> list[str]:
                (part / "package-lock.json").write_text(json.dumps({"lockfileVersion": 3, "packages": packages}), encoding="utf-8")
                result = subprocess.run(installed, cwd=part, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                return result.stdout.splitlines()

            package("node_modules/plain", {"name": "plain", "scripts": {"test": "x", "prepare": "x"}})
            package("node_modules/marked", {"name": "marked", "scripts": {"postinstall": "node setup.js"}})
            package("node_modules/a/node_modules/deep", {"name": "deep", "scripts": {"preinstall": "x", "install": "y"}})
            package("node_modules/gyp", {"name": "gyp"}, gyp=True)
            package("node_modules/no-gyp", {"name": "no-gyp", "gypfile": False}, gyp=True)
            package("node_modules/prebuilt", {"name": "prebuilt"})
            honest = {"": {"name": "app", "scripts": {"postinstall": "x"}},
                      "node_modules/plain": {"version": "1.0.0"},
                      "node_modules/marked": {"version": "1.0.0", "hasInstallScript": True},
                      "node_modules/a/node_modules/deep": {"version": "1.0.0", "hasInstallScript": True},
                      "node_modules/gyp": {"version": "1.0.0", "hasInstallScript": True},
                      "node_modules/no-gyp": {"version": "1.0.0"},
                      # a mark with no script in the installed manifest (as fsevents has) is left to install-scripts
                      "node_modules/prebuilt": {"version": "1.0.0", "hasInstallScript": True},
                      # an optional package for another platform is not installed
                      "node_modules/other-os": {"version": "1.0.0", "optional": True}}
            self.assertEqual(compare(honest), [])
            edited = {key: {k: v for k, v in entry.items() if k != "hasInstallScript"} for key, entry in honest.items()}
            self.assertEqual(compare(edited), [
                "node_modules/marked: runs postinstall on install, but package-lock.json does not mark it with hasInstallScript",
                "node_modules/a/node_modules/deep: runs preinstall, install on install, but package-lock.json does not mark it "
                "with hasInstallScript",
                "node_modules/gyp: runs node-gyp rebuild (it has a binding.gyp) on install, but package-lock.json does not mark "
                "it with hasInstallScript"])
            (part / "package-lock.json").unlink()
            result = subprocess.run(installed, cwd=part, capture_output=True, text=True)
            self.assertEqual((result.returncode, result.stdout), (0, ""))

if __name__ == "__main__":
    unittest.main()


class LeftoversTest(unittest.TestCase):
    """The cleanup of what a profile command left running, called directly (ADR 0126)."""

    def setUp(self):
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("gate_leftovers", str(GATE))
        spec = importlib.util.spec_from_loader("gate_leftovers", loader)
        assert spec is not None
        self.gate = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = self.gate  # its dataclasses look their module up there
        try:
            loader.exec_module(self.gate)
        finally:
            del sys.modules[spec.name]
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def alive(self, pid: int) -> bool:
        for _ in range(50):
            state = process_state(self, pid)
            if not state or state.startswith("Z"):
                return False
            time.sleep(0.1)
        return True

    def start(self, name: str, marker: str, child_code: str = "time.sleep(60)") -> tuple[list[str], Path]:
        pid_file = self.folder / f"{name}.pid"
        child = f"import os, subprocess, sys, time; open(sys.argv[1], 'w').write(str(os.getpid())); {child_code}"
        code = (f"import os, subprocess, sys, time\n"
                f"subprocess.Popen([sys.executable, '-c', {child!r}, {str(pid_file)!r}, {marker!r}], "
                "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
                "deadline = time.time() + 10\n"
                f"while time.time() < deadline and not (os.path.exists({str(pid_file)!r}) and os.path.getsize({str(pid_file)!r})):\n"
                "    time.sleep(0.05)\n")
        return [PY, "-c", code], pid_file

    def kill(self, *pid_files: Path) -> None:
        for pid_file in pid_files:
            try:
                os.kill(int(pid_file.read_text()), 9)
            except (OSError, ValueError):
                pass

    def test_when_ps_fails_the_whole_group_is_stopped(self):
        command, pid_file = self.start("daemon", "keyturn-test-daemon")
        self.addCleanup(self.kill, pid_file)
        kept: dict = {}
        with mock.patch.object(self.gate, "group_members", return_value=None):
            code, _ = self.gate.run(command, self.folder, 30, dict(os.environ),
                                    [{"name": "d", "matches": "keyturn-test-daemon"}], kept)
        self.assertEqual(code, 0)
        self.assertEqual(kept, {})
        self.assertFalse(self.alive(int(pid_file.read_text())), "a daemon kept with no way to list its group")

    def test_what_a_kept_daemon_starts_later_is_stopped_after_a_command_that_times_out(self):
        stray_file = self.folder / "late.pid"
        late = (f"time.sleep(1); subprocess.Popen([sys.executable, '-c', "
                f"\"import os, sys, time; open(sys.argv[1], 'w').write(str(os.getpid())); time.sleep(60)\", "
                f"{str(stray_file)!r}]); time.sleep(60)")
        command, pid_file = self.start("daemon", "keyturn-test-daemon", late)
        self.addCleanup(self.kill, pid_file, stray_file)
        kept: dict = {}
        daemons = [{"name": "d", "matches": "keyturn-test-daemon"}]
        self.assertEqual(self.gate.run(command, self.folder, 30, dict(os.environ), daemons, kept)[0], 0)
        self.assertEqual(len(kept), 1)
        deadline = time.time() + 10
        while time.time() < deadline and not (stray_file.exists() and stray_file.stat().st_size):
            time.sleep(0.05)
        code, _ = self.gate.run([PY, "-c", "import time; time.sleep(30)"], self.folder, 1, dict(os.environ),
                                daemons, kept)
        self.assertEqual(code, 124)
        self.assertFalse(self.alive(int(stray_file.read_text())), "what the daemon started outlived a timed-out command")
        self.assertTrue(self.alive(int(pid_file.read_text())))
        self.gate.stop_kept(kept)
        self.assertEqual(kept, {})

    def test_what_a_kept_daemon_starts_later_is_stopped_after_the_next_command(self):
        stray_file = self.folder / "late.pid"
        late = (f"time.sleep(1); subprocess.Popen([sys.executable, '-c', "
                f"\"import os, sys, time; open(sys.argv[1], 'w').write(str(os.getpid())); time.sleep(60)\", "
                f"{str(stray_file)!r}]); time.sleep(60)")
        command, pid_file = self.start("daemon", "keyturn-test-daemon", late)
        self.addCleanup(self.kill, pid_file, stray_file)
        kept: dict = {}
        daemons = [{"name": "d", "matches": "keyturn-test-daemon"}]
        self.assertEqual(self.gate.run(command, self.folder, 30, dict(os.environ), daemons, kept)[0], 0)
        self.assertEqual(len(kept), 1)
        deadline = time.time() + 10
        while time.time() < deadline and not (stray_file.exists() and stray_file.stat().st_size):
            time.sleep(0.05)
        self.gate.run([PY, "-c", "pass"], self.folder, 30, dict(os.environ), daemons, kept)
        self.assertFalse(self.alive(int(stray_file.read_text())), "what the daemon started later outlived the next command")
        self.assertTrue(self.alive(int(pid_file.read_text())))
        self.gate.stop_kept(kept)
        self.assertFalse(self.alive(int(pid_file.read_text())))
        self.assertEqual(kept, {})
