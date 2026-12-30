#!/usr/bin/env python3
"""Start a Claude Code session that runs keyturn, in the sandbox (ADR 0132). The same command starts a task and resumes one.

  GH_TOKEN=<the agents' token> python3 <path to the keyturn plugin>/adapters/claude/scripts/start_session.py [--ask-again] [-- <claude options>]

Run it in a terminal of your own, from the root of the project's repository. It:

- stops, with one line that says how to fix it, where the sandbox cannot run (a platform Claude Code's sandbox does not
  support, or Linux without bubblewrap and socat), where `claude` is missing or older than the sandbox settings need, where
  `GH_TOKEN` is not set (it never prints its value), and where a settings file would weaken the sandbox or a credential deny
  rule is missing (the same checks as check_settings.py, before the session starts);
- asks you, yes or no, about each host the project's profiles say their tools need, and about Docker's socket when the
  task's state file records your decision to open it (ADR 0133, ADR 0134); it keeps the answers in the project's sandbox
  file under ~/.keyturn/sandbox/, which no agent can write (ADR 0137), and asks only about what it has no answer for
  (`--ask-again` asks again about the hosts and the socket you declined);
- writes the session's settings file under ~/.keyturn/sessions/ from environment-settings.json, the approved hosts and
  socket, the gate's cache folder as this machine resolves it (ADR 0138), the project's profiles' cache variables set to
  the project's own folders under it (ADR 0141), an empty `gh` configuration folder (ADR 0136), and, on macOS, the system's certificate file
  for `gh` (ADR 0133);
- then runs `claude --settings <that file>`, with the options after `--` (for example `--plugin-dir <path>`), and the
  environment it was started with, `GH_TOKEN` included.

Exit codes: it becomes `claude` when it starts it; 2 when it stops before that.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_settings  # noqa: E402

# The oldest Claude Code whose sandbox has every setting the session's file uses (sandbox.credentials, ADR 0136).
MIN_CLAUDE = (2, 1, 341)
CERT_FILE = "/etc/ssl/cert.pem"
SOCKET_QUESTION = ("Task {task}'s History records your decision to open Docker's socket. The design's tests start containers, which need Docker's socket ({socket}) opened to the sandbox; "
                   "the sandbox then does almost nothing: a command can control Docker, and through it the machine, "
                   "including the usage records and the project's sandbox file (ADR 0134). Open it?")


class Stop(Exception):
    """The session cannot start: one line that says what to do."""


def platform_problem() -> str | None:
    """Why Claude Code's sandbox cannot run here, as a line that says how to fix it, or None."""
    system = platform.system()
    if system == "Darwin":
        return None if Path("/usr/bin/sandbox-exec").exists() else "macOS has no /usr/bin/sandbox-exec, which the sandbox uses"
    if system == "Linux":
        try:
            version = Path("/proc/version").read_text(encoding="utf-8", errors="replace")
        except OSError:
            version = ""
        if "Microsoft" in version and "microsoft-standard" not in version.lower():
            return "WSL 1 has no sandbox: run it in WSL 2 (wsl --set-version <distribution> 2)"
        missing = [tool for tool in ("bwrap", "socat") if shutil.which(tool) is None]
        if missing:
            return f"the sandbox needs {' and '.join(missing)} on Linux: install bubblewrap and socat (for example, sudo apt-get install bubblewrap socat)"
        return None
    return f"Claude Code's sandbox does not run on {system or 'this system'}: run keyturn on macOS, Linux, or WSL 2"


def claude_problem() -> str | None:
    if shutil.which("claude") is None:
        return "claude is not on PATH: install Claude Code"
    try:
        out = subprocess.run(["claude", "--version"], capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired) as error:
        return f"claude --version did not answer ({error}): check the Claude Code installation"
    found = re.search(r"(\d+)\.(\d+)\.(\d+)", out)
    if found is None:
        return f"claude --version printed no version ({out.strip()[:80]!r}): check the Claude Code installation"
    version = tuple(int(part) for part in found.groups())
    if version < MIN_CLAUDE:
        return f"Claude Code {'.'.join(map(str, version))} is older than the sandbox settings need: update it to {'.'.join(map(str, MIN_CLAUDE))} or later (claude update)"
    return None


def project_key(root: Path) -> str:
    return check_settings.project_key(root)


def keyturn_folder() -> Path:
    return Path.home() / ".keyturn"


def read_sandbox_file(path: Path, root: Path) -> dict:
    try:
        data = check_settings.read_json(path) or {}
    except check_settings.CannotCheck as error:
        raise Stop(f"{error}: move the file away, and start again") from None
    if not isinstance(data.get("hosts", {}), dict):
        raise Stop(f"{path}: hosts is not an object: move the file away, and start again")
    if not isinstance(data.get("docker_socket", {}), dict):
        data.pop("docker_socket")  # asked again, if the task records the decision
    if data and data.get("repository") != str(root.resolve()):
        raise Stop(f"{path} is for {data.get('repository')!r}, not this repository: move it away, and start again")
    data["repository"] = str(root.resolve())
    hosts = data.setdefault("hosts", {})
    for key in ("approved", "declined"):
        if not isinstance(hosts.setdefault(key, []), list):
            raise Stop(f"{path}: hosts.{key} is not a list: move the file away, and start again")
    return data


def write_private(path: Path, data: dict) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".new")
    if temp.exists():
        temp.unlink()
    descriptor = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    temp.replace(path)


def docker_socket() -> str | None:
    """The local socket Docker's client uses, or None."""
    host = os.environ.get("DOCKER_HOST", "")
    if not host and shutil.which("docker"):
        try:
            host = subprocess.run(["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"],
                                  capture_output=True, text=True, timeout=30).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            host = ""
    return host[len("unix://"):] if host.startswith("unix:///") else None


def ask(question: str) -> bool:
    if not sys.stdin.isatty():
        raise Stop(f"a question needs your answer, and this is not a terminal: run it in a terminal of your own ({question})")
    while True:
        try:
            answer = input(f"{question} [y/n] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            raise Stop("no answer was given: start again, and answer y or n") from None
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False


def approve(sandbox: dict, root: Path, ask_again: bool) -> None:
    hosts = sandbox["hosts"]
    if ask_again:
        hosts["declined"] = []
    for host, profile in check_settings.profile_hosts(root):
        if host in hosts["approved"] or host in hosts["declined"]:
            continue
        yes = ask(f"The profile {profile} says its tools reach {host}. Allow the sandboxed commands to reach it?")
        hosts["approved" if yes else "declined"].append(host)
    task = check_settings.current_task(root)
    if task is None or not check_settings.socket_approved(root, task):
        # An answer for another task, or one whose decision is gone, opens nothing (ADR 0134).
        sandbox.pop("docker_socket", None)
        return
    if platform.system() != "Darwin":
        sandbox.pop("docker_socket", None)
        print(f"start_session: task {task} records your decision to open Docker's socket, but opening one socket is a "
              "macOS setting: the socket stays closed, and the task stops before conventions again (ADR 0134)", file=sys.stderr)
        return
    socket = docker_socket()
    if socket is None:
        raise Stop("the task records your decision to open Docker's socket, but no local socket was found: start Docker (or set DOCKER_HOST to unix://<socket>), and start again")
    current = sandbox.get("docker_socket") or {}
    if current.get("path") == socket and current.get("task") == task and (current.get("approved") or not ask_again):
        return
    sandbox["docker_socket"] = {"path": socket, "task": task, "approved": ask(SOCKET_QUESTION.format(socket=socket, task=task))}


def session_settings(sandbox: dict, settings_path: Path, caches: dict[str, str] | None = None, key: str = "") -> dict:
    data = check_settings.read_json(check_settings.ENVIRONMENT)
    if data is None:
        raise Stop(f"{check_settings.ENVIRONMENT} is missing: reinstall the keyturn plugin")
    env = data.setdefault("env", {})
    if check_settings.uses_bedrock():
        env = data["env"] = {name: value for name, value in env.items() if not name.startswith("AWS_")}
    if platform.system() == "Darwin":
        env["SSL_CERT_FILE"] = CERT_FILE
    env["GH_CONFIG_DIR"] = tempfile.mkdtemp(prefix="keyturn-gh-")
    env[check_settings.SESSION_VARIABLE] = str(settings_path)
    box = data.setdefault("sandbox", {})
    network = box.setdefault("network", {})
    network["allowedDomains"] = list(network.get("allowedDomains", [])) + [
        host for host in sandbox["hosts"]["approved"] if host not in network.get("allowedDomains", [])]
    socket = sandbox.get("docker_socket") or {}
    if socket.get("approved"):
        network["allowUnixSockets"] = [socket["path"]]
        env["DOCKER_HOST"] = f"unix://{socket['path']}"  # Docker's own context file is hidden (ADR 0136)
    cache = check_settings.gate_cache_folder()
    cache.mkdir(parents=True, exist_ok=True)
    cache = cache.resolve()  # the sandbox matches the path as the system resolves it (on macOS, /tmp is /private/tmp)
    box.setdefault("filesystem", {})["allowWrite"] = [str(cache)]
    for variable, folder in (caches or {}).items():
        if variable in env or variable == "HOME":
            continue  # a profile never changes what the session itself sets
        # Apart from the gate's own folders, which the gate's checks use (ADR 0141).
        # One folder for each project, so that no project's session uses what another project's agents wrote (ADR 0141).
        folder_path = check_settings.session_cache(cache, key, folder)
        folder_path.mkdir(parents=True, exist_ok=True)
        env[variable] = str(folder_path)
    return data


def prepare(root: Path, ask_again: bool) -> Path:
    for problem in (platform_problem(), claude_problem()):
        if problem:
            raise Stop(problem)
    if not os.environ.get("GH_TOKEN"):
        raise Stop("GH_TOKEN is not set: start it as GH_TOKEN=<the agents' token> python3 ... (github/README.md, One-time setup, step 5)")
    key = project_key(root)
    sandbox_path = keyturn_folder() / "sandbox" / f"{key}.json"
    sandbox = read_sandbox_file(sandbox_path, root)
    approve(sandbox, root, ask_again)
    write_private(sandbox_path, sandbox)
    settings_path = keyturn_folder() / "sessions" / f"{key}.{os.getpid()}.settings.json"  # one per session
    settings = session_settings(sandbox, settings_path, check_settings.profile_caches(root), key)
    problems = [f"deny rule {rule} is missing from permissions.deny of your user or project settings"
                for rule in check_settings.missing_rules(root, Path.home())]
    problems += check_settings.static_problems(root, Path.home(), settings, settings_path)
    if problems:
        raise Stop("; ".join(problems))
    write_private(settings_path, settings)
    return settings_path


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Start a keyturn session in the sandbox (ADR 0132).")
    parser.add_argument("--ask-again", action="store_true", help="ask again about the hosts and the socket you declined")
    parser.add_argument("claude_options", nargs="*", help="options for claude, after --")
    args = parser.parse_args(argv)
    if any(option == "--settings" or option.startswith("--settings=") for option in args.claude_options):
        print("start_session: --settings is the script's own: leave it out of the options after --", file=sys.stderr)
        return 2
    try:
        root = check_settings.project_root()
        settings_path = prepare(root, args.ask_again)
    except (Stop, check_settings.CannotCheck) as error:
        print(f"start_session: {error}", file=sys.stderr)
        return 2
    print(f"start_session: the sandbox's settings are in {settings_path}", file=sys.stderr)
    command = ["claude", "--settings", str(settings_path), *args.claude_options]
    os.execvp(command[0], command)
    return 2  # never reached


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
