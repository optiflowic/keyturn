"""The browser server that QA's tests drive, outside Claude Code's sandbox, in an OS sandbox of its own (ADR 0135).

start_session.py uses it. A profile says how its browser tool serves browsers, in the `browser_server` field of its
profile.json; this file names no tool. It:

- reads, at HEAD, the version and integrity hash of the tool's package in each part's lock file, for the parts whose
  profile has the field;
- asks the maintainer, yes or no, about that version and hash, and keeps the answer in the project's sandbox file;
- installs the package from the registry's URL fixed here, into a folder under ~/.keyturn/browsers/, which neither the
  agents' commands nor their file tools can write, with no package manager, so no configuration is read and no install
  script runs, and checks its hash against the approved one before it unpacks it;
- downloads the browsers the profile names for this system with the tool's own command, only when every address the
  tool's dry run prints starts with one of the profile's sources;
- starts the server under sandbox-exec, with adapters/claude/browser-server.sb, at 127.0.0.1 and a new random path, in a
  process group of its own, with a home and a temporary folder of the session's own (runs/<the script's process id>/),
  so that the next start stops what a killed script left, its browsers included, and no other session's (ADR 0135).

The session gets the profile's variables (the address), and KEYTURN_BROWSER_SERVER (`<package>@<version>`) and
KEYTURN_BROWSER_ADDRESS (`127.0.0.1:<port>`), which check_settings.py reports on.
"""

from __future__ import annotations

import base64
import fcntl
import hashlib
import io
import json
import os
import platform
import re
import secrets
import shutil
import signal
import socket
import subprocess
import tarfile
import time
import urllib.request
from pathlib import Path
from typing import Callable

ADAPTER = Path(__file__).resolve().parent.parent
SANDBOX_PROFILE = ADAPTER / "browser-server.sb"
PLUGIN = ADAPTER.parent.parent
# The official registries, fixed here and never read from a configuration (ADR 0135). A kind is added with its lock file.
REGISTRIES = {"npm": "https://registry.npmjs.org/"}
SERVER_VARIABLE = "KEYTURN_BROWSER_SERVER"
ADDRESS_VARIABLE = "KEYTURN_BROWSER_ADDRESS"
NAME_RE = re.compile(r"(@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*")
INTEGRITY_RE = re.compile(r"sha512-[A-Za-z0-9+/]{86}==")  # nothing else is shown in the question
VERSION_RE = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+([-+][0-9A-Za-z.-]+)?")
FIELDS = {"registry", "package", "runtime", "cli", "browsers", "dry_run", "install", "sources", "browsers_variable", "serve",
          "ready", "session_env"}
READY_SECONDS = 60


class Problem(Exception):
    """No server can start: the key of the line that says why, and its values."""

    def __init__(self, key: str, **values: object):
        super().__init__(key)
        self.key, self.values = key, values


def spec_problems(spec: object) -> list[str]:
    """What is wrong with a profile's `browser_server` field. The gate checks only that it is an object."""
    if not isinstance(spec, dict):
        return ["must be an object"]
    problems = [f"{key}: unknown field" for key in sorted(set(spec) - FIELDS)]
    problems += [f"{key}: missing" for key in sorted(FIELDS - set(spec))]
    if problems:
        return problems
    words = lambda value: isinstance(value, list) and all(isinstance(word, str) and word for word in value)  # noqa: E731
    if spec["registry"] not in REGISTRIES:
        problems.append(f"registry: one of {', '.join(sorted(REGISTRIES))}")
    if not isinstance(spec["package"], str) or not NAME_RE.fullmatch(spec["package"]):
        problems.append("package: a package name")
    for key in ("runtime", "cli", "browsers_variable", "ready"):
        if not isinstance(spec[key], str) or not spec[key]:
            problems.append(f"{key}: a text")
    for key in ("dry_run", "install", "serve"):
        if not words(spec[key]) or not spec[key]:
            problems.append(f"{key}: a non-empty list of words")
    browsers = spec["browsers"]
    if not isinstance(browsers, dict) or not all(isinstance(names, list) and all(words(b) and b for b in names)
                                                 for names in browsers.values()):
        problems.append("browsers: an object of systems, each a list of browsers, each a list of words")
    if not words(spec["sources"]) or not spec["sources"] or not all(s.startswith("https://") and s.endswith("/")
                                                                    for s in spec["sources"]):
        problems.append("sources: a non-empty list of https:// addresses, each ending with /")
    env = spec["session_env"]
    if not isinstance(env, dict) or not all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k) and isinstance(v, str)
                                            for k, v in env.items()):
        problems.append("session_env: an object of environment variables and texts")
    return problems


def git_show(root: Path, path: str) -> str | None:
    result = subprocess.run(["git", "-C", str(root), "show", f"HEAD:{path}"], capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else None


def parts(root: Path) -> list[tuple[str, str]]:
    """(folder, profile) of each part in keyturn/config.json at HEAD."""
    text = git_show(root, "keyturn/config.json")
    try:
        data = json.loads(text) if text else {}
    except ValueError:
        return []
    found = data.get("parts", []) if isinstance(data, dict) else []
    return [(part["path"], part["profile"]) for part in (found if isinstance(found, list) else [])
            if isinstance(part, dict) and isinstance(part.get("path"), str) and isinstance(part.get("profile"), str)
            and re.fullmatch(r"[a-z0-9][a-z0-9-]*", part["profile"])]


def profile_spec(name: str) -> dict | None:
    """A keyturn profile's `browser_server` field, or None. A project's own profiles come with #133 and #134. A field
    that is there but wrong is a Problem, so that it is never taken for a profile without one."""
    try:
        data = json.loads((PLUGIN / "profiles" / name / "profile.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    spec = data.get("browser_server") if isinstance(data, dict) else None
    if spec is None:
        return None
    problems = spec_problems(spec)
    if problems:
        raise Problem("browser_spec", profile=name, problems="; ".join(problems))
    return spec


def locked(root: Path, folder: str, spec: dict) -> tuple[str, str] | None:
    """The version and integrity hash the part's lock file names for the tool's package, at HEAD, or None."""
    lock = "package-lock.json" if folder in (".", "") else f"{folder.rstrip('/')}/package-lock.json"
    text = git_show(root, lock)
    try:
        packages = json.loads(text).get("packages", {}) if text else {}
    except (ValueError, AttributeError):
        return None
    entry = packages.get(f"node_modules/{spec['package']}") if isinstance(packages, dict) else None
    if not isinstance(entry, dict):
        return None
    version, integrity = entry.get("version"), entry.get("integrity")
    if not (isinstance(version, str) and VERSION_RE.fullmatch(version) and isinstance(integrity, str)
            and INTEGRITY_RE.fullmatch(integrity)):
        return None
    return version, integrity


def wanted(root: Path) -> dict | None:
    """The tool the project's lock files name: package, version, integrity, and the profile's spec; None when none does.
    Parts that name different versions of it start no server (one session has one address)."""
    found: dict[tuple[str, str, str], dict] = {}
    for folder, name in parts(root):
        spec = profile_spec(name)
        pin = locked(root, folder, spec) if spec else None
        if spec and pin:
            found[(spec["package"], *pin)] = {"package": spec["package"], "version": pin[0], "integrity": pin[1],
                                              "profile": name, "spec": spec}
    if len(found) > 1:
        raise Problem("browser_versions", versions=", ".join(f"{p}@{v}" for p, v, _ in sorted(found)))
    return next(iter(found.values()), None)


def approved(sandbox: dict, tool: dict, ask_again: bool, ask: Callable[[str], bool],
             say: Callable[..., str]) -> bool:
    """Whether the maintainer approves the tool's version and hash, asked once for each (ADR 0135)."""
    now = sandbox.get("browser_tool")
    same = isinstance(now, dict) and isinstance(now.get("approved"), bool) and all(
        now.get(key) == tool[key] for key in ("package", "version", "integrity"))
    before = now.get("approved") if same and isinstance(now, dict) else None
    if before is not None and not ask_again:
        return before
    note = "" if before is None else say("now_allowed") if before else say("now_declined")
    yes = ask(say("browser_question", package=tool["package"], version=tool["version"], integrity=tool["integrity"],
                  profile=tool["profile"]) + note)
    sandbox["browser_tool"] = {key: tool[key] for key in ("package", "version", "integrity")} | {"approved": yes}
    return yes


def server_folder(keyturn: Path, key: str, tool: dict) -> Path:
    """The server's own folder: ~/.keyturn/browsers/<project's key>/<package>@<version>/ (outside the project)."""
    return keyturn / "browsers" / key / f"{tool['package'].replace('/', '+')}@{tool['version']}"


def tarball_url(registry: str, package: str, version: str) -> str:
    base = package.split("/", 1)[-1]
    return f"{REGISTRIES[registry]}{package}/-/{base}-{version}.tgz"


def integrity_of(data: bytes) -> str:
    return "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode("ascii")


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "keyturn-start-session"})
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 (a fixed https:// address)
        return response.read()


def unpack(data: bytes, target: Path) -> None:
    """Unpack an npm tarball's `package/` folder into target: regular files and folders only, nothing outside it."""
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in archive.getmembers():
            name = member.name
            name = name[2:] if name.startswith("./") else name
            if not name.startswith("package/") or name == "package/":
                continue
            relative = Path(name[len("package/"):])
            if relative.is_absolute() or ".." in relative.parts:
                raise Problem("browser_unpack", name=member.name)
            destination = target / relative
            if member.isdir():
                destination.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                destination.parent.mkdir(parents=True, exist_ok=True)
                source = archive.extractfile(member)
                destination.write_bytes(source.read() if source else b"")
                destination.chmod(0o755 if member.mode & 0o111 else 0o644)
            else:
                raise Problem("browser_unpack", name=member.name)  # a link or a device: never from a tool's package


def install(folder: Path, tool: dict, get: Callable[[str], bytes] = fetch) -> Path:
    """The tool's package in folder/tool/, installed once, checked against the approved hash. Returns the package folder."""
    package = folder / "tool" / tool["package"]
    marker = folder / "tool" / ".integrity"
    if package.is_dir() and marker.is_file() and marker.read_text(encoding="utf-8").strip() == tool["integrity"]:
        return package
    url = tarball_url(tool["spec"]["registry"], tool["package"], tool["version"])
    try:
        data = get(url)
    except OSError as error:
        raise Problem("browser_download", url=url, error=error) from None
    if integrity_of(data) != tool["integrity"]:
        raise Problem("browser_hash", url=url)
    shutil.rmtree(folder / "tool", ignore_errors=True)
    unpack(data, package)
    manifest = json.loads((package / "package.json").read_text(encoding="utf-8"))
    if manifest.get("dependencies"):
        raise Problem("browser_dependencies", package=tool["package"])  # nothing else is installed with it
    marker.write_text(tool["integrity"] + "\n", encoding="utf-8")
    return package


TEMPORARY = (Path("/tmp"), Path("/private/tmp"), Path("/var/folders"), Path("/private/var/folders"))


def runtime_folder(runtime: str, home: Path, root: Path | None = None,
                   writable: list[Path] | None = None) -> tuple[Path, Path]:
    """The runtime's program, resolved, and the folder it is installed in (the parent of its bin folder), which the
    server may read. Never the home folder or a folder above it, which would open the whole home folder."""
    found = shutil.which(runtime)
    if found is None:
        raise Problem("browser_runtime", runtime=runtime)
    program = Path(found).resolve()
    folder = program.parent.parent
    if folder == home.resolve() or folder in home.resolve().parents:
        raise Problem("browser_runtime_folder", runtime=runtime, folder=folder)
    # It runs outside every sandbox: never one the agents' commands could have written (the project, a temporary folder).
    places = ([root.resolve()] if root else []) + [path.resolve() for path in TEMPORARY if path.exists()]
    places += [path.resolve() for path in writable or []]
    if any(program == path or path in program.parents for path in places):
        raise Problem("browser_runtime_place", runtime=runtime, program=program)
    return program, folder


def server_env(folder: Path, run: Path, program: Path, spec: dict) -> dict[str, str]:
    """The only environment the tool gets: no variable of the person's, so no download host or proxy of theirs. Home and
    temporary folders are the session's own (run), so that its browsers can be told apart from another session's."""
    home, temp = run / "home", run / "tmp"
    for path in (home, temp, folder / "browsers"):
        path.mkdir(parents=True, exist_ok=True)
    return {"PATH": f"{program.parent}:/usr/bin:/bin", "HOME": str(home), "CFFIXED_USER_HOME": str(home),
            "TMPDIR": str(temp), spec["browsers_variable"]: str(folder / "browsers")}


def download_browsers(folder: Path, run: Path, package: Path, program: Path, spec: dict, system: str,
                      runner: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> list[str]:
    """Download the browsers the profile names for this system, each only from its sources. Returns their names.
    It runs the tool outside any sandbox: the tool's folder is one no sandboxed process can write (browser-server.sb)."""
    env = server_env(folder, run, program, spec)
    names = []
    for browser in spec["browsers"].get(system, []):
        command = [str(program), str(package / spec["cli"])]
        try:
            dry = runner(command + spec["dry_run"] + browser, capture_output=True, text=True, env=env, cwd=run,
                         timeout=300)
        except (OSError, subprocess.SubprocessError):
            raise Problem("browser_dry_run", browser=" ".join(browser)) from None
        addresses = re.findall(r"https?://\S+", dry.stdout)
        if dry.returncode != 0 or not addresses:
            raise Problem("browser_dry_run", browser=" ".join(browser))
        stray = [address for address in addresses if not any(address.startswith(s) for s in spec["sources"])]
        if stray:
            raise Problem("browser_source", browser=" ".join(browser), address=stray[0])
        try:
            done = runner(command + spec["install"] + browser, capture_output=True, text=True, env=env, cwd=run,
                          timeout=1800)
        except (OSError, subprocess.SubprocessError):
            raise Problem("browser_install", browser=" ".join(browser)) from None
        if done.returncode != 0:
            raise Problem("browser_install", browser=" ".join(browser))
        names.append(" ".join(browser))
    return names


def sandbox_profile(hidden: list[Path], above: list[Path]) -> str:
    rules = "\n".join(f'(deny file-read* file-write* (subpath (param "HIDDEN_{n}")))' for n in range(len(hidden)))
    metadata = "\n".join(f'(allow file-read-metadata (literal (param "ABOVE_{n}")))' for n in range(len(above)))
    return SANDBOX_PROFILE.read_text(encoding="utf-8").replace("@HIDDEN@", rules).replace("@ANCESTORS@", metadata)


def folders_above(home: Path, folders: list[Path]) -> list[Path]:
    """The folders from the home folder down to each of folders, the home folder included, not the folders themselves."""
    found: list[Path] = []
    home = home.resolve()
    for folder in folders:
        folder = folder.resolve()
        for parent in reversed(folder.parents):
            if (parent == home or home in parent.parents) and parent not in found:
                found.append(parent)
    return found


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def fill(words: list[str], values: dict[str, str]) -> list[str]:
    return [word.format(**values) for word in words]


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def processes_with(text: str) -> list[int]:
    """The processes whose command line holds the folder text, or a path inside it, but this one (runs/12 never matches
    runs/123)."""
    shown = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True)
    found = []
    for line in shown.stdout.splitlines():
        pid, _, command = line.strip().partition(" ")
        if pid.isdigit() and int(pid) != os.getpid() and (text + os.sep in command or command.endswith(text)
                                                             or text + " " in command):
            found.append(int(pid))
    return found


def stop_group(pid: int, wait: float = 10.0) -> None:
    """Stop the process group the server leads: SIGTERM, then, after the leader exits or `wait` seconds, SIGKILL to
    whatever is left in the group."""
    try:
        os.killpg(pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        return
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        try:
            done, _ = os.waitpid(pid, os.WNOHANG)
        except ChildProcessError:
            done = pid if not alive(pid) else 0
        if done:
            break
        time.sleep(0.1)
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def stop_run(run: Path) -> bool:
    """Stop a session's server and every process started from its folder (its browsers, which may lead groups of their
    own). True when none is left, and the folder is removed then."""
    try:
        pid_text, _, started = (run / "server.pid").read_text(encoding="utf-8").strip().partition(" ")
        pid = int(pid_text)
    except (OSError, ValueError):
        pid, started = 0, ""
    same = (bool(pid) and bool(started) and run_of(pid) == str(run.resolve()) and started == start_time(pid))
    if same:
        stop_group(pid)
    for other in processes_with(str(run)):
        try:
            os.kill(other, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    time.sleep(0.2)
    left = processes_with(str(run)) + ([pid] if same and alive(pid) and started == start_time(pid) else [])
    if pid and not same and alive(pid) and str(run.parent.parent) in _command(pid):
        left.append(pid)  # a server of this folder that cannot be told apart: kept, and the folder too
    if not left:
        shutil.rmtree(run, ignore_errors=True)
    return not left


def start_time(pid: int) -> str:
    """When the process started, as ps gives it: with its process id, it names one process, never a later one."""
    shown = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True)
    return " ".join(shown.stdout.split()) if shown.returncode == 0 else ""


def run_of(pid: int) -> str:
    """The folder the process runs in (the server is started in its run's folder), as lsof gives it, or ""."""
    shown = subprocess.run(["lsof", "-a", "-d", "cwd", "-Fn", "-p", str(pid)], capture_output=True, text=True)
    return next((line[1:] for line in shown.stdout.splitlines() if line.startswith("n")), "")


def _command(pid: int) -> str:
    shown = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True)
    return shown.stdout if shown.returncode == 0 else ""


def stop_left_over(keyturn: Path, key: str) -> None:
    """Stop the servers earlier sessions of the project left, when their script was killed before it could, at any
    version: a session's folder whose script (its name) no longer runs. A running session's server is left alone."""
    for run in sorted((keyturn / "browsers" / key).glob("*/runs/*")):
        if run.is_dir() and run.name.isdigit() and not alive(int(run.name)):
            stop_run(run)


class Server:
    """A running server: its process, its session's folder, and what the session's environment gets."""

    def __init__(self, process: subprocess.Popen, run: Path, env: dict[str, str]):
        self.process, self.run, self.env = process, run, env

    def stop(self) -> None:
        if self.process.poll() is None:
            stop_group(self.process.pid)
        stop_run(self.run)  # its browsers too; the folder is kept for the next start when one is left


SANDBOX_EXEC = "/usr/bin/sandbox-exec"


def start(folder: Path, run: Path, package: Path, program: Path, runtime: Path, tool: dict, root: Path, keyturn: Path,
          hidden: list[Path], home: Path) -> Server:
    """Start the server under sandbox-exec, and wait for the line that says it listens (ADR 0135)."""
    spec = tool["spec"]
    profile = run / "browser-server.sb"
    above = folders_above(home, [folder, runtime])
    profile.write_text(sandbox_profile(hidden, above), encoding="utf-8")
    port, secret = str(free_port()), secrets.token_urlsafe(24)
    values = {"port": port, "secret": secret}
    parameters = {"HOME_FOLDER": home, "RUNTIME": runtime, "SERVER": folder, "TOOL": folder / "tool",
                  "BROWSERS": folder / "browsers", "PROJECT": root, "KEYTURN": keyturn}
    parameters |= {f"HIDDEN_{n}": path for n, path in enumerate(hidden)}
    parameters |= {f"ABOVE_{n}": path for n, path in enumerate(above)}
    command = [SANDBOX_EXEC, "-f", str(profile)]
    for name, value in parameters.items():
        command += ["-D", f"{name}={Path(value).resolve()}"]
    command += [str(program), str(package / spec["cli"]), *fill(spec["serve"], values)]
    log_path = run / "server.log"
    with open(log_path, "w", encoding="utf-8") as log:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                   env=server_env(folder, run, program, spec), cwd=run, start_new_session=True)
    server = Server(process, run, {})
    try:
        (run / "server.pid").write_text(f"{process.pid} {start_time(process.pid)}\n", encoding="utf-8")
        deadline = time.monotonic() + READY_SECONDS
        while time.monotonic() < deadline and process.poll() is None:
            if spec["ready"] in log_path.read_text(encoding="utf-8", errors="replace"):
                break
            time.sleep(0.2)
        else:
            kept = folder / "last-failed-start.log"  # the run's folder is removed when it stops
            shutil.copyfile(log_path, kept)
            raise Problem("browser_start", log=kept)
        server.env = {name: value.format(**values) for name, value in spec["session_env"].items()}
    except BaseException:
        server.stop()
        raise
    server.env[SERVER_VARIABLE] = f"{tool['package']}@{tool['version']}"
    server.env[ADDRESS_VARIABLE] = f"127.0.0.1:{port}"
    return server


def hidden_paths(home: Path, deny_read: list[str]) -> list[Path]:
    """Every credential location of ADR 0136, as the sandbox's denyRead names them. Those in the home folder too: the
    runtime's folder, which the profile opens after denying the home folder, may hold one."""
    found = []
    for entry in deny_read:
        path = home / entry[2:] if entry.startswith("~/") else Path(entry)
        if path.is_absolute() and path not in found:
            found.append(path)
    return found


def prepare(root: Path, keyturn: Path, key: str, sandbox: dict, ask_again: bool, ask: Callable[[str], bool],
            say: Callable[..., str], deny_read: list[str], notice: Callable[[str], None],
            writable: list[Path] | None = None, started: list[Server] | None = None,
            save: Callable[[dict], None] | None = None) -> Server | None:
    """Start the project's browser server, or say why none starts and return None (ADR 0135). writable: the folders the
    session's sandboxed commands may write, besides the project and the temporary folders, where no runtime may be."""
    try:
        stop_left_over(keyturn, key)
        tool = wanted(root)
    except Problem as problem:
        notice(say(problem.key, **problem.values))
        return None
    if tool is None:
        return None
    if platform.system() != "Darwin":
        notice(say("browser_linux"))  # bubblewrap is to do the same; not tried yet (ADR 0135)
        return None
    before = sandbox.get("browser_tool")
    yes = approved(sandbox, tool, ask_again, ask, say)
    if save is not None and sandbox.get("browser_tool") is not before:
        # A new answer only: an answer read from the file is never saved again over another session's later one.
        save(sandbox["browser_tool"])  # before anything is installed, and with the other answers kept
    if not yes:
        notice(say("browser_declined", package=tool["package"], version=tool["version"]))
        return None
    folder = server_folder(keyturn, key, tool)
    run = folder / "runs" / str(os.getpid())  # this session's own, named by the script's process id
    try:
        if run.exists():
            shutil.rmtree(run)  # never reused: anything there was left, or put there, by someone else
        run.mkdir(mode=0o700, parents=True)
        program, runtime = runtime_folder(tool["spec"]["runtime"], Path.home(), root, writable)
        with open(folder / ".install.lock", "w", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)  # one session at a time installs into the shared tool folder
            package = install(folder, tool)
            names = download_browsers(folder, run, package, program, tool["spec"], platform.system())
        server = start(folder, run, package, program, runtime, tool, root, keyturn, hidden_paths(Path.home(), deny_read),
                       Path.home())
        if started is not None:
            started.append(server)  # from here on, the caller's signal handler stops it
    except Problem as problem:
        notice(say(problem.key, **problem.values))
        return None
    except (OSError, ValueError, KeyError, tarfile.TarError, subprocess.SubprocessError) as error:
        notice(say("browser_failed", error=f"{type(error).__name__}: {error}"))
        return None
    notice(say("browser_started", package=tool["package"], version=tool["version"], browsers=", ".join(names)))
    return server


def reachable(address: str) -> bool:
    host, _, port = address.rpartition(":")
    try:
        with socket.create_connection((host, int(port)), timeout=5):
            return True
    except (OSError, ValueError):
        return False


def report(root: Path) -> str:
    """The line check_settings.py prints about the browser server, for deliver (ADR 0135)."""
    try:
        tool = wanted(root)
    except Problem as problem:
        if problem.key == "browser_spec":
            return f"browser server: none (the {problem.values['profile']} profile's browser_server is wrong: {problem.values['problems']})"
        return f"browser server: none (the parts' lock files name different versions: {problem.values['versions']})"
    if tool is not None and platform.system() != "Darwin" and not os.environ.get(SERVER_VARIABLE):
        return "browser server: none (on this system, the browsers' own sandbox is not tried yet, ADR 0135)"
    running = os.environ.get(SERVER_VARIABLE, "")
    address = os.environ.get(ADDRESS_VARIABLE, "")
    if tool is None:
        return f"browser server: {running or 'none'} (no lock file names a browser tool yet)"
    named = f"{tool['package']}@{tool['version']}"
    if not running:
        return f"browser server: none (the lock file names {named})"
    if running != named:
        return f"browser server: none (it runs {running}, and the lock file names {named})"
    if not reachable(address):
        return f"browser server: none ({named} does not answer at {address})"
    return f"browser server: {named}, at the lock file's version"

