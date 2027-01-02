"""A project's pinned environment (ADR 0150): the fields `environment`, `hosts`, and `sources` of a project's profile, and
how a pinned release archive is checked and unpacked.

The unpacking runs outside the sandbox, in the script that starts the session and in CI's script, on an archive that a
pin an agent wrote names. So it checks the archive's SHA-256 before it reads anything, reads only .tar.gz, .tar.xz, and
.zip, caps the size and the number of entries, refuses absolute paths, paths and links that lead outside, device files
and other special files, and set-user or set-group bits, unpacks into a new temporary folder, and moves that into place
only when every entry passed. It runs nothing from the archive.

Standard library only, Python 3.9 or later, like the gate.
"""

from __future__ import annotations

import hashlib
import os
import pwd
import re
import shutil
import stat
import tarfile
import tempfile
import time
import urllib.parse
import zipfile
from pathlib import Path, PurePosixPath

NAME_RE = re.compile(r"[a-z0-9][a-z0-9._-]*")
COMMAND_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]*")
SHA256_RE = re.compile(r"[0-9a-f]{64}")
PLATFORM_RE = re.compile(r"(darwin|linux)_(x64|arm64)")
HOST_RE = re.compile(r"(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+(?![0-9]+$)[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
ENVIRONMENT_KEYS = {"archives", "installed", "locked"}
ARCHIVE_KEYS = {"name", "version", "version_command", "publisher", "commands", "platforms"}
OPTIONAL_ARCHIVE_KEYS = {"release_data"}
PLATFORM_KEYS = {"url", "sha256", "folder"}
INSTALLED_KEYS = {"name", "version", "version_command", "commands"}
# The commands keyturn's own scripts run by their name, so that a folder first on PATH would replace them (ADR 0155):
# the gate and its wrappers, the start script, the settings check, the hooks, the roles' scripts, github/scripts, and the
# gate's scanner. Found from the code: each subprocess call's command and each shutil.which name, and the wrappers' sh.
RESERVED_COMMANDS = frozenset({"bash", "betterleaks", "bwrap", "claude", "curl", "dirname", "docker", "gh", "git",
                               "lsof", "ps", "sh", "socat",
                               # What those start by name in turn: the sandboxes (macOS's sandbox-exec), the shells the
                               # AI tool runs commands in, and what git runs (ssh for a push, gpg for a signed commit).
                               "sandbox-exec", "zsh", "ssh", "gpg"})
RESERVED_HOW = ("a command keyturn's own scripts run by its name, which a pinned archive may not put on PATH (ADR 0155): "
                "move the tool from environment.archives to environment.installed, for a person to install it, or pin "
                "an archive whose folder of commands does not hold it")


def reserved_command(name: str) -> bool:
    """Whether a name on PATH would replace a command keyturn runs: any python too (python, python3, python3.13), and
    in any letter case, as a file system that ignores case finds Git for git."""
    name = name.lower()
    # git looks up git-<command> on PATH (git-lfs, git-credential-*), so every git- name is kept too.
    return (name in RESERVED_COMMANDS or name.startswith("git-")
            or re.fullmatch(r"python[0-9.]*", name) is not None)


def reserved_files_problems(label: str, folder: Path) -> list[str]:
    """Each file in a folder of commands that would go first on PATH whose name keyturn runs, whatever the profile's
    `commands` say (ADR 0155)."""
    if not folder.exists() and not folder.is_symlink():
        return []  # nothing there, so nothing goes on PATH from it
    try:
        names = sorted(entry.name for entry in folder.iterdir() if reserved_command(entry.name))
    except OSError as error:  # a folder that cannot be listed may still be searched: never put it on PATH unread
        return [f"{label}: its folder of commands cannot be listed ({error}), so what it would put on PATH is not known"]
    return [f"{label}: its folder of commands holds {name}, {RESERVED_HOW}" for name in names]


# A version as the gate compares it: digits, with dots or not (some official releases are a bare number, such as 26),
# and an optional pre-release or build part.
VERSION_RE = re.compile(r"[0-9]+(\.[0-9]+)*([-+][0-9A-Za-z.-]+)?")

# Caps on what one archive may unpack to. A runtime is a few hundred megabytes unpacked.
MAX_BYTES = 4 << 30
MAX_ENTRIES = 200_000
CHUNK = 1 << 20


class UnpackError(Exception):
    """The archive was not unpacked: nothing of it is left in place."""


def environments_root() -> Path:
    """Where the pinned archives are installed, one folder per archive, named by its SHA-256: under `~/.keyturn/`, which
    the agents' sandbox lets them read but not write (ADR 0137, ADR 0150). The home folder is the account's, not $HOME,
    which a caller could point elsewhere."""
    return Path(pwd.getpwuid(os.getuid()).pw_dir) / ".keyturn" / "environments"


def is_plain_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


def relative_folder(value: object) -> bool:
    """A folder inside an unpacked archive: relative, with no `..`, "." for the archive's top."""
    if not isinstance(value, str) or not value or "\\" in value or os.pathsep in value or ":" in value:
        return False  # the PATH separator would split it into two entries
    path = PurePosixPath(value)
    return not path.is_absolute() and ".." not in path.parts


def https_url(value: object) -> bool:
    """An https URL with a host, and no user, password, fragment, whitespace, or control character."""
    if not isinstance(value, str) or any(character.isspace() or ord(character) < 32 or ord(character) == 127
                                         for character in value):
        return False
    try:
        parts = urllib.parse.urlsplit(value)
        parts.port  # an invalid port raises here
    except ValueError:
        return False
    return (parts.scheme == "https" and bool(parts.hostname) and not parts.username and not parts.password
            and not parts.fragment)


def item_problems(at: str, item: dict) -> list[str]:
    """The name, the version, and the version command, which starts with one of the item's own commands."""
    problems = []
    if not (isinstance(item["name"], str) and NAME_RE.fullmatch(item["name"])):
        problems.append(f"{at}: name: must be a lowercase name")
    if not (isinstance(item["version"], str) and VERSION_RE.fullmatch(item["version"])):
        problems.append(f"{at}: version: must be the version as the tool prints it, digits with or without dots (such as 1.2.3 "
                        "or 26), with no prefix such as v")
    problems += commands_problems(at, item["commands"])
    command = item["version_command"]
    if not (isinstance(command, list) and command and all(isinstance(word, str) and word for word in command)):
        problems.append(f"{at}: version_command: must be a command, as a non-empty list of words")
    elif isinstance(item["commands"], list) and command[0] not in item["commands"]:
        problems.append(f"{at}: version_command: must start with one of the item's commands")
    return problems


def commands_problems(where: str, commands: object) -> list[str]:
    if not isinstance(commands, list) or not commands or not all(
            isinstance(command, str) and COMMAND_RE.fullmatch(command) for command in commands):
        return [f"{where}: commands: must be a non-empty list of command names, none of them a path"]
    if len(set(commands)) != len(commands):
        return [f"{where}: commands: each command once"]
    return []


def environment_problems(where: str, value: object) -> list[str]:
    """What is wrong with a profile's `environment` field (ADR 0150)."""
    where = f"{where}: environment"
    if not isinstance(value, dict) or set(value) != ENVIRONMENT_KEYS:
        return [f"{where}: must be an object with archives, installed, and locked (each a list, which may be empty)"]
    problems: list[str] = []
    archives, installed, locked = value["archives"], value["installed"], value["locked"]
    if not isinstance(archives, list):
        problems.append(f"{where}: archives: must be a list")
        archives = []
    for index, item in enumerate(archives):
        at = f"{where}: archives[{index}]"
        if not isinstance(item, dict) or not ARCHIVE_KEYS <= set(item) <= ARCHIVE_KEYS | OPTIONAL_ARCHIVE_KEYS:
            problems.append(f"{at}: must be an object with name, version, version_command, publisher, commands, and "
                            "platforms, and may have release_data")
            continue
        problems += item_problems(at, item)
        if not is_plain_text(item["publisher"]):
            problems.append(f"{at}: publisher: must be a text")
        if "release_data" in item and not (item["release_data"] is None or https_url(item["release_data"])):
            problems.append(f"{at}: release_data: must be null or an https URL")
        platforms = item["platforms"]
        if not isinstance(platforms, dict) or not platforms:
            problems.append(f"{at}: platforms: must name at least one platform (such as darwin_arm64 or linux_x64)")
            continue
        for name, pin in platforms.items():
            here = f"{at}: platforms: {name}"
            if not PLATFORM_RE.fullmatch(name):
                problems.append(f"{here}: not a platform the gate runs on (darwin or linux, x64 or arm64)")
            if not isinstance(pin, dict) or set(pin) != PLATFORM_KEYS:
                problems.append(f"{here}: must be an object with url, sha256, and folder")
                continue
            if not https_url(pin["url"]):
                problems.append(f"{here}: url: must be an https URL")
            elif not pin["url"].lower().endswith((".tar.gz", ".tgz", ".tar.xz", ".zip")):
                problems.append(f"{here}: url: must name a .tar.gz, .tar.xz, or .zip archive")
            if not (isinstance(pin["sha256"], str) and SHA256_RE.fullmatch(pin["sha256"])):
                problems.append(f"{here}: sha256: must be 64 lowercase hexadecimal digits")
            if not relative_folder(pin["folder"]):
                problems.append(f"{here}: folder: must be a folder inside the archive, with no `..`")
    if not isinstance(installed, list):
        problems.append(f"{where}: installed: must be a list")
        installed = []
    for index, item in enumerate(installed):
        at = f"{where}: installed[{index}]"
        if not isinstance(item, dict) or set(item) != INSTALLED_KEYS:
            problems.append(f"{at}: must be an object with name, version, version_command, and commands")
            continue
        problems += item_problems(at, item)
    if not isinstance(locked, list) or not all(isinstance(command, str) and COMMAND_RE.fullmatch(command)
                                               for command in locked):
        problems.append(f"{where}: locked: must be a list of command names")
        locked = []
    if not problems:
        seen: dict[str, str] = {}
        for kind, items in (("archives", archives), ("installed", installed)):
            for item in items:
                for command in item["commands"]:
                    if command in seen:
                        problems.append(f"{where}: {command} is provided by both {seen[command]} and {item['name']}")
                    seen[command] = item["name"]
        for command in locked:
            if command in seen:
                problems.append(f"{where}: {command} is both locked and provided by {seen[command]}")
            seen[command] = "the lock file"
    return problems


def reserved_problems(where: str, value: object) -> list[str]:
    """Each command a profile's archives provide whose name keyturn's scripts run (ADR 0155). Apart from
    environment_problems, so that a base from before the rule is still read, and its tool can move to `installed`."""
    archives = value.get("archives") if isinstance(value, dict) else None
    problems: list[str] = []
    for item in archives if isinstance(archives, list) else []:
        commands = item.get("commands") if isinstance(item, dict) else None
        problems += [f"{where}: environment: {item.get('name')} provides {command}, {RESERVED_HOW}"
                     for command in (commands if isinstance(commands, list) else [])
                     if isinstance(command, str) and reserved_command(command)]
    return problems


def hosts_problems(where: str, value: object) -> list[str]:
    where = f"{where}: hosts"
    if not isinstance(value, list) or not all(
            isinstance(item, dict) and set(item) == {"host", "for"} and isinstance(item["host"], str)
            and HOST_RE.fullmatch(item["host"]) and is_plain_text(item["for"]) for item in value):
        return [f"{where}: must be a list of {{\"host\", \"for\"}}: a lowercase host name, and what it is for"]
    names = [item["host"] for item in value]
    if len(set(names)) != len(names):
        return [f"{where}: each host once"]
    return []


def provided(environment: dict) -> dict[str, tuple[str, dict]]:
    """Each command the environment accounts for: (kind, item), kind "archive", "installed", or "locked"."""
    found: dict[str, tuple[str, dict]] = {}
    for item in environment["archives"]:
        for command in item["commands"]:
            found[command] = ("archive", item)
    for item in environment["installed"]:
        for command in item["commands"]:
            found[command] = ("installed", item)
    for command in environment["locked"]:
        found[command] = ("locked", {})
    return found


def installed_folder(sha256: str, root: Path | None = None) -> Path:
    return (environments_root() if root is None else root) / sha256


def source_host(line: str) -> str | None:
    """The host of a package source the profile's `sources` command printed, or None when it is not an https URL on the
    default port: a recorded host is a name, and a port would make it another service."""
    if not https_url(line) or urllib.parse.urlsplit(line).port not in (None, 443):
        return None
    return (urllib.parse.urlsplit(line).hostname or "").lower() or None


# --- Checking and unpacking an archive ------------------------------------------------------------------------------


def file_sha256(file: Path) -> str:
    digest = hashlib.sha256()
    with file.open("rb") as stream:
        for chunk in iter(lambda: stream.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def archive_kind(file: Path) -> str:
    """"tar" for .tar.gz and .tar.xz, "zip" for .zip, read from the file's first bytes, never from its name."""
    with file.open("rb") as stream:
        head = stream.read(6)
    if head[:2] == b"\x1f\x8b" or head == b"\xfd7zXZ\x00":
        return "tar"
    if head[:4] == b"PK\x03\x04":
        return "zip"
    raise UnpackError("not a .tar.gz, .tar.xz, or .zip archive")


def inside(name: str) -> PurePosixPath:
    """An entry's path, relative and normalized; an absolute path, or one that leads outside, stops the unpacking."""
    if not name or name.startswith("/") or "\\" in name or "\x00" in name:
        raise UnpackError(f"{name!r}: an absolute or unusual path")
    parts: list[str] = []
    for part in PurePosixPath(name).parts:
        if part in ("", "."):
            continue
        if part == "..":
            if not parts:
                raise UnpackError(f"{name!r}: leads outside the archive's folder")
            parts.pop()
        else:
            parts.append(part)
    return PurePosixPath(*parts) if parts else PurePosixPath(".")


def link_inside(entry: PurePosixPath, target: str) -> None:
    """A symbolic link's target, read from the link's own folder, stays inside the archive's folder."""
    if not target or target.startswith("/") or "\x00" in target:
        raise UnpackError(f"{entry}: a link to {target!r}, outside the archive's folder")
    inside(str(entry.parent / target))


def place(folder: Path, entry: PurePosixPath) -> Path:
    """Where an entry goes: no folder on the way, nor the entry itself, may be a link, or a later entry could be written
    through an earlier entry's link to where its lexical path does not lead."""
    current = folder
    for part in entry.parts:
        current = current / part
        if current.is_symlink():
            raise UnpackError(f"{entry}: would be written through the link {current.relative_to(folder)}")
    return folder / entry


def check_mode(entry: PurePosixPath, mode: int, folder: bool = False) -> None:
    """A set-user or set-group bit on a file stops the unpacking. On a folder it is dropped, never applied (settle sets
    every folder to 0755): official archives carry it on folders from the machine that built them (Temurin's JDK; ADR 0151)."""
    if not folder and mode & (stat.S_ISUID | stat.S_ISGID):
        raise UnpackError(f"{entry}: has a set-user or set-group bit")


def write_file(source, destination: Path, size_left: int, executable: bool) -> int:
    """Copy at most size_left bytes; more stops the unpacking, whatever the archive's header said."""
    written = 0
    with destination.open("xb") as stream:
        while chunk := source.read(CHUNK):
            written += len(chunk)
            if written > size_left:
                raise UnpackError(f"{destination.name}: the archive unpacks to more than the cap")
            stream.write(chunk)
    destination.chmod(0o755 if executable else 0o644)
    return written


def unpack_tar(file: Path, folder: Path, max_bytes: int, max_entries: int) -> None:
    total = 0
    with tarfile.open(file, "r:*") as bundle:
        members = []
        for count, member in enumerate(bundle, start=1):
            if count > max_entries:
                raise UnpackError(f"more than {max_entries} entries")
            members.append(member)
        names = {inside(member.name) for member in members}
        for member in members:
            entry = inside(member.name)
            check_mode(entry, member.mode, member.isdir())
            target = place(folder, entry)
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.isreg():
                if member.size > max_bytes - total:
                    raise UnpackError(f"{entry}: the archive unpacks to more than the cap")
                target.parent.mkdir(parents=True, exist_ok=True)
                source = bundle.extractfile(member)
                if source is None:
                    raise UnpackError(f"{entry}: cannot be read")
                with source:
                    total += write_file(source, target, max_bytes - total, bool(member.mode & 0o111))
            elif member.issym():
                link_inside(entry, member.linkname)
                target.parent.mkdir(parents=True, exist_ok=True)
                os.symlink(member.linkname, target)
            elif member.islnk():
                linked = inside(member.linkname)
                if linked not in names or linked == entry:
                    raise UnpackError(f"{entry}: a hard link to {member.linkname!r}, not a file of the archive")
                if not place(folder, linked).is_file():
                    raise UnpackError(f"{entry}: a hard link to {member.linkname!r}, which is not a file unpacked before it")
                target.parent.mkdir(parents=True, exist_ok=True)
                size = (folder / linked).stat().st_size
                if size > max_bytes - total:
                    raise UnpackError(f"{entry}: the archive unpacks to more than the cap")
                shutil.copyfile(folder / linked, target)  # a copy: no file of the folder is two names for one
                target.chmod((folder / linked).stat().st_mode & 0o755)
                total += size
            else:
                raise UnpackError(f"{entry}: a device file, a pipe, or another special file")


def unpack_zip(file: Path, folder: Path, max_bytes: int, max_entries: int) -> None:
    total = 0
    with zipfile.ZipFile(file) as bundle:
        members = bundle.infolist()
        if len(members) > max_entries:
            raise UnpackError(f"more than {max_entries} entries")
        for member in members:
            entry = inside(member.filename)
            mode = member.external_attr >> 16
            kind = stat.S_IFMT(mode)
            check_mode(entry, mode, member.is_dir() or kind == stat.S_IFDIR)
            target = place(folder, entry)
            if member.is_dir() or kind == stat.S_IFDIR:
                target.mkdir(parents=True, exist_ok=True)
            elif kind == stat.S_IFLNK:
                if member.file_size > 4096:
                    raise UnpackError(f"{entry}: a link target too long")
                linked = bundle.read(member).decode("utf-8", errors="strict")
                link_inside(entry, linked)
                target.parent.mkdir(parents=True, exist_ok=True)
                os.symlink(linked, target)
            elif kind in (0, stat.S_IFREG):
                if member.file_size > max_bytes - total:
                    raise UnpackError(f"{entry}: the archive unpacks to more than the cap")
                target.parent.mkdir(parents=True, exist_ok=True)
                with bundle.open(member) as source:
                    total += write_file(source, target, max_bytes - total, bool(mode & 0o111))
            else:
                raise UnpackError(f"{entry}: a device file, a pipe, or another special file")


def settle(folder: Path) -> None:
    """After unpacking: every link leads to something that is there, inside the folder (a loop, or a link to nothing, is
    refused), and no folder or file can be written by anyone but its owner, whatever the umask or the archive said."""
    top = folder.resolve()
    for current, folders, files in os.walk(folder):
        for name in folders + files:
            path = Path(current) / name
            if path.is_symlink():
                try:
                    resolved = path.resolve(strict=True)
                except (OSError, RuntimeError):
                    raise UnpackError(f"{path.relative_to(folder)}: a link that leads nowhere, or in a loop") from None
                if resolved != top and top not in resolved.parents:
                    raise UnpackError(f"{path.relative_to(folder)}: leads outside the archive's folder")
            elif path.is_dir():
                path.chmod(0o755)
            else:
                path.chmod(0o755 if path.stat().st_mode & 0o100 else 0o644)
    folder.chmod(0o755)


def remove_leftovers(parent: Path, name: str, older_than: float = 86400) -> None:
    """Remove what an unpacking killed before it finished left next to `name` a day or more ago."""
    try:
        entries = list(parent.glob(f".{name}.*"))
    except OSError:
        return
    for entry in entries:
        try:
            if entry.is_dir() and not entry.is_symlink() and time.time() - entry.stat().st_mtime > older_than:
                shutil.rmtree(entry, ignore_errors=True)
        except OSError:
            continue


def unpack(archive: Path, sha256: str, destination: Path, max_bytes: int = MAX_BYTES,
           max_entries: int = MAX_ENTRIES) -> Path:
    """Copy the archive into a new private folder, check the copy against the pinned SHA-256, unpack it into a new
    temporary folder next to `destination`, and move that folder to `destination` only when every entry passed. The copy
    is what is checked and read, so the archive cannot change between the two. An existing `destination` (a real
    folder, not a link) is kept as it is: it was moved into place whole, so it is complete. Raises UnpackError, leaving
    nothing behind. The decompression itself is not capped in time: a stream that expands hugely costs time, not disk."""
    if not SHA256_RE.fullmatch(sha256):
        raise UnpackError("the pinned SHA-256 is not 64 lowercase hexadecimal digits")
    if destination.is_symlink():
        raise UnpackError(f"{destination} is a link, not an installed archive")
    if destination.is_dir():
        return destination
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        remove_leftovers(destination.parent, destination.name)
        private = Path(tempfile.mkdtemp(prefix=f".{destination.name}.copy.", dir=destination.parent))  # mode 0700
    except OSError as error:
        raise UnpackError(f"{destination.parent} cannot hold the install: {error}") from None
    work = None
    try:
        copy = private / "archive"
        shutil.copyfile(archive, copy)
        actual = file_sha256(copy)
        if actual != sha256:
            raise UnpackError(f"the archive's SHA-256 is {actual}, not the pinned {sha256}")
        kind = archive_kind(copy)
        work = Path(tempfile.mkdtemp(prefix=f".{destination.name}.", dir=destination.parent))
        (unpack_tar if kind == "tar" else unpack_zip)(copy, work, max_bytes, max_entries)
        settle(work)
        try:
            os.rename(work, destination)
        except OSError:
            if destination.is_dir() and not destination.is_symlink():  # another run moved the same archive first
                return destination
            raise
        work = None
    except UnpackError:
        raise
    except Exception as error:  # a corrupt stream, an encrypted or unsupported member, a loop: all refusals
        raise UnpackError(f"cannot unpack the archive: {type(error).__name__}: {error}") from None
    finally:
        shutil.rmtree(private, ignore_errors=True)
        if work is not None:
            shutil.rmtree(work, ignore_errors=True)
    return destination
