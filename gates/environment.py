"""Install a project's pinned environment in CI, before the gate runs (ADR 0150).

The workflow template calls this one script, so it names no language. It finds the task's range and the reference commit
as the gate does (the newest conventions commit the state file records, or else the base), reads the parts' profiles
there, and, for each archive a project's own profile pins in `environment`, downloads the runner's platform's archive,
checks it against the pinned SHA-256, and unpacks it with the gate's limits into `~/.keyturn/environments/<sha256>/` of
the runner's account, where the gate finds it. It writes each commands folder to $GITHUB_PATH, when that is set, for the
steps after it. A profile with no `environment` (keyturn's own profiles, and a project's until `conventions` writes one)
pins nothing, and nothing is installed: the tools come from the steps the person added, as before.

Exit 0: installed, or nothing to install; 2: it could not install (the gate would stop on the same problem). It asks
nothing and checks no source: in CI, nothing asks the maintainer, and the acceptance before the merge is where a pin is
seen (ADR 0150, "Consequences").

Standard library only, Python 3.9 or later, like the gate.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gate  # noqa: E402
import pinned_environment  # noqa: E402


def install(item: dict, pin: dict, work: Path, root: Path | None = None) -> tuple[Path, bool]:
    """The item's installed folder, and whether it was installed now. A folder there already (a self-hosted runner, or a
    second run in one job) is used as it is: it is named by the archive's SHA-256, and only a checked archive is ever
    moved there."""
    destination = pinned_environment.installed_folder(pin["sha256"], root)
    if destination.is_dir() and not destination.is_symlink():
        return destination, False
    archive = work / pin["sha256"]
    archive.mkdir()
    partial = gate.download(item["name"], item["version"], pin["url"], archive / "archive", pin["sha256"])
    try:
        pinned_environment.unpack(partial, pin["sha256"], destination)
    except pinned_environment.UnpackError as error:
        raise gate.SetupError([f"{item['name']} {item['version']}: {error}"])
    finally:
        partial.unlink(missing_ok=True)
    return destination, True


def set_up(parts: list[gate.Part], platform_id: str, root: Path | None = None,
           say=print) -> list[str]:
    """Install every archive the parts pin for this platform, then check them as the gate will (no platform pin, two parts
    that pin one command differently, a commands folder that is not there), and return the commands folders."""
    items = [(part, item) for part in parts if part.profile.get("environment")
             for item in part.profile["environment"]["archives"]]
    # The gate's own check, first with nothing installed, finds a missing platform and two parts that pin one command
    # differently before anything is downloaded; only "not installed" is expected from it then.
    try:
        gate.resolve_environment([gate.Part(part.path, part.profile, part.project) for part in parts], root, platform_id)
    except gate.SetupError as error:
        problems = [problem for problem in error.problems if " is not installed (" not in problem]
        if problems:
            raise gate.SetupError(problems)
    with tempfile.TemporaryDirectory(prefix="keyturn-environment-") as folder:
        done: set[str] = set()
        for part, item in items:
            pin = item["platforms"][platform_id]
            if pin["sha256"] in done:
                continue
            done.add(pin["sha256"])
            started = time.monotonic()
            try:
                _, new = install(item, pin, Path(folder), root)
            except OSError as error:
                raise gate.SetupError([f"cannot install {item['name']} {item['version']} from {pin['url']}: {error}"])
            took = f" in {time.monotonic() - started:.1f} s" if new else " (installed already)"
            say(f"environment: {item['name']} {item['version']} for {platform_id}, profile {part.profile['name']}{took}")
    gate.resolve_environment(parts, root, platform_id)
    for part in parts:
        for item in part.profile["environment"]["installed"] if part.profile.get("environment") else []:
            say(f"environment: {item['name']} {item['version']} (profile {part.profile['name']}) is installed by a person: "
                "the workflow needs a step of its own for it (github/README.md); the gate checks its version")
    return list(dict.fromkeys(folder for part in parts for folder in part.bins))


def main() -> int:
    parser = argparse.ArgumentParser(description="Install the project's pinned environment in CI (ADR 0150).")
    parser.add_argument("--task", required=True, help="the task, as for the gate (task/<task> is the branch)")
    parser.add_argument("--default-branch", required=True, help="the default branch the task branch left (origin/main)")
    parser.add_argument("--head", default="HEAD", help="the last commit of the change (default: HEAD)")
    parser.add_argument("--documents-vouched", default="", metavar="VALUE",
                        help="the value of the repository variable KEYTURN_DOCUMENTS, as for the gate (ADR 0057)")
    parser.add_argument("--profiles", type=Path, default=gate.PLUGIN_ROOT / "profiles",
                        help="the folder of keyturn's own stack profiles, as for the gate")
    args = parser.parse_args()
    started = time.monotonic()
    try:
        root = gate.repo_root()
        base_rev, others = gate.task_range(root, args.task, args.default_branch, args.head, args.documents_vouched)
        base, head = gate.commit_of(root, base_rev), gate.commit_of(root, args.head)
        reference, where = gate.conventions_commit(root, base, head, gate.parse_others(root, others))
        with tempfile.TemporaryDirectory(prefix="keyturn-environment-") as temp:
            parts = gate.load_parts(root, reference, where, args.profiles, Path(temp))
        if not any(part.profile.get("environment") for part in parts):
            print(f"environment: no part's profile pins an environment at {where}: nothing to install")
            return gate.EXIT_PASS
        folders = set_up(parts, gate.platform_name())
        if path_file := os.environ.get("GITHUB_PATH"):
            with open(path_file, "a", encoding="utf-8") as stream:
                # GitHub puts the last line first: written in reverse, the first part's folders come first.
                stream.writelines(f"{folder}\n" for folder in reversed(folders))
    except gate.SetupError as error:
        for problem in error.problems:
            print(f"setup error: {problem}", file=sys.stderr)
        return gate.EXIT_SETUP
    except Exception as error:  # an unexpected error must never look like a set-up environment
        print(f"setup error: unexpected: {error!r}", file=sys.stderr)
        return gate.EXIT_SETUP
    print(f"environment: ready at {where}, in {time.monotonic() - started:.1f} s")
    return gate.EXIT_PASS


if __name__ == "__main__":
    sys.exit(main())
