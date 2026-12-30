#!/usr/bin/env python3
"""Push a task's branch and open its pull request on GitHub, and nothing else (ADR 0041).

Usage (from inside the project's repository):
  task_branch.py push TASK    push HEAD to refs/heads/task/TASK on origin; never with force
  task_branch.py open TASK    open the task's pull request as a draft, to the default branch, or update its description
  task_branch.py ready TASK   write its description again, from the head, and mark it ready for review
  task_branch.py close TASK   close the task's pull request, with a comment, when the state file at HEAD says the task is
                              closed (ADR 0047); the branch stays, as the record

`push` checks that the current branch is task/TASK and that it is not the default branch, and pushes only that branch,
without a "+" or --force, so a push that would rewrite the remote branch is refused by Git. `open` and `ready` use the
GitHub CLI (`gh`) and act only on the open pull request whose branch is task/TASK in this repository (never a fork's);
when that pull request was closed or merged, they stop instead of opening another. The description carries the delivery
report's first two sections (its summary and what the client needs to do) and links the client's documents on the
branch; the files stay the source of truth.

Before it pushes, `push` scans every commit that origin does not have yet with the gate's own secret scanner, the same
way and with the same fingerprints as the gate (ADR 0130): every role's commits and the state commits. What origin has
is asked of origin (`git ls-remote`). On a finding, or when the scan cannot finish, it pushes nothing, and prints what the
maintainer runs next.

Exit codes: 0 done; 1 the push or the pull request was refused (the message says why); 2 it could not run (a wrong
branch, no origin, no default branch, no gh); 3 not pushed: a secret was found in a commit origin does not have yet; 4
not pushed: the scan of those commits could not finish, so whether they hold a secret is not known.
Needs Python 3.9 or later, Git, and, for open and ready, the GitHub CLI. Uses only the standard library.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

TASK_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
# The client's documents, in the order a reader meets them, linked in the description when they exist on the branch.
DOCUMENTS = [
    ("Requirements", "keyturn/client/requirements.md"),
    ("Approvals", "keyturn/client/approvals.md"),
    ("Design summary", "keyturn/client/design-summary.md"),
    ("Test report", "keyturn/client/test-report.md"),
    ("Acceptance guide", "keyturn/client/acceptance-guide.md"),
    ("Delivery report", "keyturn/client/delivery-report.md"),
]
# The delivery report's sections the description carries, by their place in the template (the headings are in the
# client's language): "Summary" and "What you need to do".
REPORT = "keyturn/client/delivery-report.md"
REPORT_SECTIONS = 2
EXIT_DONE, EXIT_REFUSED, EXIT_SETUP, EXIT_SECRET, EXIT_SCAN = 0, 1, 2, 3, 4
GATE = Path(__file__).resolve().parent.parent.parent / "gates" / "gate.py"
SCAN_TIMEOUT_SECONDS = 30 * 60
# The variables that would point git at another repository, or gh at another repository or host, are dropped; the ones
# that authenticate (GIT_ASKPASS, GIT_SSH_COMMAND, GH_TOKEN, ...) are kept. Nothing may wait for a terminal prompt.
REPOSITORY_VARIABLES = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_COMMON_DIR",
                        "GIT_NAMESPACE", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GH_REPO", "GH_HOST")
ENV = {name: value for name, value in os.environ.items()
       if name not in REPOSITORY_VARIABLES and not name.startswith("GIT_CONFIG")}
ENV["GIT_TERMINAL_PROMPT"] = "0"
ENV["GH_PROMPT_DISABLED"] = "1"
TIMEOUT_SECONDS = 300
WORKFLOWS_DIR = ".github/workflows/"
KEYTURN_WORKFLOWS = (f"{WORKFLOWS_DIR}keyturn-gate.yml", f"{WORKFLOWS_DIR}keyturn-watch.yml")
PIN_RE = re.compile(r"\s*(KEYTURN_COMMIT|KEYTURN_START)\s*:\s*([^\s#]+)")
GITHUB_URL_RE = re.compile(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?")


class SetupError(Exception):
    pass


class Refused(Exception):
    pass


class SecretFound(Exception):
    pass


class ScanIncomplete(Exception):
    pass


def load_gate():
    """The gate's module, for its secret scan: one scanner, pinned and installed in one place (ADR 0120, ADR 0130)."""
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader("keyturn_gate", str(GATE))
    spec = importlib.util.spec_from_loader("keyturn_gate", loader)
    if spec is None:
        raise SetupError(f"cannot load {GATE}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # its dataclasses look their module up there
    try:
        loader.exec_module(module)
    finally:
        del sys.modules[spec.name]
    return module


def scan_before_push(root: Path, task: str, branch: str, head: str) -> None:
    """Scan the commits origin does not have yet, with the fingerprints as they are where the task left the default
    branch, and refuse the push on a finding (SecretFound) or on a scan that could not finish (ScanIncomplete).

    What origin has is asked of origin itself (`git ls-remote`), never read from the remote-tracking refs, which any
    process on this machine can move to hide a commit from the scan."""
    try:
        default = default_branch(root)
        heads = run(["git", "ls-remote", "origin", f"refs/heads/{branch}", f"refs/heads/{default}"], root)
        if heads.returncode != 0:
            raise SetupError(f"cannot ask origin for its branches: {heads.stderr.strip() or 'git ls-remote failed'}")
        remote = {line.split()[1]: line.split()[0] for line in heads.stdout.splitlines() if len(line.split()) == 2}
        if f"refs/heads/{default}" not in remote:
            raise SetupError(f"origin has no {default} branch")
        known = [sha for sha in remote.values() if run(["git", "cat-file", "-e", f"{sha}^{{commit}}"], root).returncode == 0]
        if f"refs/heads/{default}" not in [ref for ref, sha in remote.items() if sha in known]:
            raise SetupError(f"this clone does not have origin's {default} at {remote[f'refs/heads/{default}'][:12]}: fetch first")
        commits = git(root, "rev-list", head, "--not", *known).split()
        if not commits:
            return
        gate = load_gate()
        base = git(root, "merge-base", head, remote[f"refs/heads/{default}"])
        files, images = gate.binary_files(root, ["--no-walk", *commits])  # before the scan: a failure loses no finding
        with tempfile.TemporaryDirectory(prefix="keyturn-push-scan-") as folder:
            listed = Path(folder) / "commits.txt"
            listed.write_text("\n".join(commits) + "\n", encoding="utf-8")
            pin = gate.load_pin(gate.SECRET_SCANNER)
            scanner = gate.install_scanner(gate.SECRET_SCANNER, pin, gate.cache_folder(), Path(folder))
            findings = gate.scan_secrets(root, base, [f"--commit-list-file={listed}"], scanner, pin["version"], Path(folder),
                                         SCAN_TIMEOUT_SECONDS)
    except SetupError as error:
        raise ScanIncomplete(f"the secret scan before the push could not finish: {error}. Nothing was pushed. Whether "
                             f"those commits hold a secret is not known until a scan finishes. Fix the cause and "
                             f"resume the task: its first push scans again; reset nothing.") from None
    except Exception as error:  # the gate's SetupError, and anything else the scan raises: never a push
        problems = getattr(error, "problems", None)
        detail = "; ".join(problems) if isinstance(problems, list) else (str(error) or type(error).__name__)
        raise ScanIncomplete(f"the secret scan before the push could not finish: {detail}. Nothing was pushed. Whether "
                             f"those commits hold a secret is not known until a scan finishes. Fix the cause and "
                             f"resume the task: its first push scans again; reset nothing.") from None
    if files or images:
        print(f"not scanned for secrets: {len(files)} binary files{': ' + ', '.join(files) if files else ''}"
              f"{f'; {images} images in keyturn/client/evidence/' if images else ''}", file=sys.stderr)
    if findings:
        on_origin = f"refs/heads/{branch}" in remote
        raise SecretFound(f"a secret is in a commit origin does not have: {'; '.join(findings)}. Nothing was pushed. "
                          + next_steps(task, branch, default, on_origin))


def next_steps(task: str, branch: str, default: str, on_origin: bool) -> str:
    """What the maintainer runs, in their own terminal, as gates/README.md says ("After a finding")."""
    if on_origin:
        return (f"Revoke the secret first. Then run: git reset --hard refs/remotes/origin/{branch} (after git fetch "
                f"origin), and resume the task {task}, telling resume the kind and the file named above (never the "
                f"value), so that the step whose run held the secret is done again from what origin has.")
    return (f"Revoke the secret first. {branch} is not on origin yet, so the task starts again: run git switch {default} "
            f"and git branch -D {branch}, then start the task {task} again.")


def run(args: list[str], root: Path | None = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(args, cwd=root, capture_output=True, text=True, env=ENV, stdin=subprocess.DEVNULL,
                              timeout=TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        raise SetupError(f"{' '.join(args[:3])}: no answer in {TIMEOUT_SECONDS // 60} minutes") from None


def git(root: Path, *args: str) -> str:
    result = run(["git", *args], root)
    if result.returncode != 0:
        raise SetupError(f"git {' '.join(args)}: {result.stderr.strip() or 'failed'}")
    return result.stdout.strip()


def repo_root() -> Path:
    result = run(["git", "rev-parse", "--show-toplevel"])
    if result.returncode != 0:
        raise SetupError("not inside a Git repository")
    return Path(result.stdout.strip())


def origin_repository(root: Path) -> str:
    """origin's GitHub repository, as OWNER/NAME; the push and every gh call go to it, and nowhere else."""
    # The URLs as configured: what gh reads. (`git remote get-url` applies url.<base>.insteadOf, which gh does not.)
    fetch = run(["git", "config", "--get", "remote.origin.url"], root)
    if fetch.returncode != 0:
        raise SetupError("no remote named origin: a task is delivered through a pull request on it")
    url = fetch.stdout.strip()
    pushurls = run(["git", "config", "--get-all", "remote.origin.pushurl"], root).stdout.split()
    if any(push != url for push in pushurls):
        raise SetupError(f"origin pushes to {', '.join(pushurls)}, not to {url}: the pull request would not be where the push went")
    return github_name(url)


def github_name(url: str) -> str:
    match = GITHUB_URL_RE.fullmatch(url)
    if match is None:
        raise SetupError(f"origin is not a GitHub repository: {url}")
    return f"{match.group(1)}/{match.group(2)}"


def default_branch(root: Path) -> str:
    """The default branch's name, from origin's HEAD."""
    origin_repository(root)
    result = run(["git", "symbolic-ref", "--short", "refs/remotes/origin/HEAD"], root)
    if result.returncode != 0 or not result.stdout.strip().startswith("origin/"):
        raise SetupError("origin's default branch is not known (run: git remote set-head origin --auto)")
    return result.stdout.strip()[len("origin/"):]


def check_task(root: Path, task: str) -> str:
    """The task's branch name, after checking that it is the current branch and not the default branch."""
    if not TASK_RE.fullmatch(task):
        raise SetupError(f"{task}: not a task name (lowercase letters and digits with single hyphens)")
    branch = f"task/{task}"
    current = run(["git", "symbolic-ref", "--quiet", "--short", "HEAD"], root).stdout.strip()
    if current != branch:
        raise SetupError(f"the current branch is {current or 'none (a detached HEAD)'}, not {branch}")
    if default_branch(root) == branch:
        raise SetupError(f"{branch} is the default branch; a task's branch never is")
    return branch


def cmd_push(root: Path, task: str) -> None:
    branch = check_task(root, task)
    head = git(root, "rev-parse", "--verify", "HEAD^{commit}")  # one commit, scanned and pushed: never a later HEAD
    scan_before_push(root, task, branch, head)
    # An explicit refspec without "+": only this branch, and Git refuses anything but a fast-forward.
    # No tags, no submodules, whatever the configuration says: only this branch.
    result = run(["git", "-c", "push.followTags=false", "-c", "push.recurseSubmodules=no", "push", "--no-verify",
                  "--no-follow-tags", "--recurse-submodules=no", "origin", f"{head}:refs/heads/{branch}"], root)
    if result.returncode != 0:
        message = f"the push of {branch} was refused: {result.stderr.strip()}"
        if re.search(r"non-fast-forward|fetch first|\[rejected\]", result.stderr):
            message += (f"; {branch} on origin has commits this branch does not have: the maintainer looks at them and "
                        "discards them (keyturn's github/README.md, \"When the task branch on origin moved\")")
        raise Refused(message)
    print(f"pushed {branch} at {head[:12]}")


def gh(root: Path, *args: str) -> str:
    """A gh command on origin's repository only (--repo), never on the one gh would pick by itself."""
    try:
        result = run(["gh", *args[:2], "--repo", origin_repository(root), *args[2:]], root)
    except FileNotFoundError:
        raise SetupError("the GitHub CLI (gh) is not installed: https://cli.github.com/") from None
    if result.returncode != 0:
        raise Refused(f"gh {args[0]} {args[1] if len(args) > 1 else ''}: {result.stderr.strip() or 'failed'}")
    return result.stdout


def vouched_commits(text: str) -> set[str]:
    """The full SHAs in KEYTURN_VOUCHED, separated by spaces, commas, or new lines."""
    vouched = set(re.split(r"[\s,]+", text.strip())) - {""}
    if bad := sorted(sha for sha in vouched if not re.fullmatch(r"[0-9a-f]{40}", sha)):
        raise SetupError(f"KEYTURN_VOUCHED lists what is not a full commit SHA: {', '.join(bad)}")
    return vouched


def keyturn_pins(root: Path, commit: str) -> list[str]:
    """The lines of keyturn's workflows at the commit that name the keyturn commit and the starting commit."""
    pins = []
    for path in KEYTURN_WORKFLOWS:
        shown = run(["git", "show", f"{commit}:{path}"], root)
        lines = shown.stdout.splitlines() if shown.returncode == 0 else []
        pins += [f"{path}: {match[1]}: {match[2]}" for match in map(PIN_RE.match, lines) if match]
    return pins


def changed_paths(root: Path, old: str, new: str, *paths: str) -> list[str]:
    """Every path that differs, submodules too: a project's .gitmodules can otherwise hide one from git diff."""
    return git(root, "diff", "--name-only", "--no-renames", "--ignore-submodules=none", old, new, "--", *paths).splitlines()


def common_commit(root: Path, one: str, other: str) -> str:
    """The commit both histories come from, or "" when they share none."""
    result = run(["git", "merge-base", one, other], root)
    if result.returncode not in (0, 1):
        raise SetupError(f"git merge-base: {result.stderr.strip() or 'failed'}")
    return result.stdout.strip()


def moved_default_problem(root: Path, base: str, tip: str, vouched: set[str]) -> str:
    """Why a task that started at base cannot be merged on tip, or "" when it can (ADR 0093): every commit the default
    branch got in between changes only workflows and is one the maintainer vouched for, and none moves keyturn's pins.
    merge.py asks it before a merge, and watch.py after one."""
    for line in git(root, "rev-list", "--reverse", "--parents", f"{base}..{tip}").splitlines():
        commit, *parents = line.split()
        if len(parents) != 1:
            return f"the commit {commit} has {len(parents)} parents, not one (a pull request is squash-merged)"
        changed = changed_paths(root, parents[0], commit)
        if not changed or not all(path.startswith(WORKFLOWS_DIR) for path in changed):
            return f"the commit {commit} does not change only files under {WORKFLOWS_DIR}"
        if commit not in vouched:
            return (f"the commit {commit} changes the workflows that check the work, and KEYTURN_VOUCHED does not list it: "
                    f"the maintainer looks at it, and adds its full SHA when it is theirs (github/README.md)")
    if keyturn_pins(root, base) != keyturn_pins(root, tip):
        return "KEYTURN_COMMIT or KEYTURN_START changed while the task ran: they move only between tasks (github/README.md)"
    return ""


def is_checked_tree(root: Path, merged: str, head: str, tip: str) -> bool:
    """Whether the merge commit's tree is the head's, with the workflows of the tip it was merged on (the same tree as the
    head's when the default branch did not move)."""
    return (all(path.startswith(WORKFLOWS_DIR) for path in changed_paths(root, head, merged))
            and not changed_paths(root, tip, merged, WORKFLOWS_DIR))


def gh_api(root: Path, endpoint: str, *args: str) -> str:
    """A gh api call; {repo} in the endpoint is origin's repository, never the one gh would pick by itself."""
    endpoint = endpoint.replace("{repo}", origin_repository(root))
    try:
        result = run(["gh", "api", endpoint, *args], root)
    except FileNotFoundError:
        raise SetupError("the GitHub CLI (gh) is not installed: https://cli.github.com/") from None
    if result.returncode != 0:
        raise Refused(f"gh api {endpoint}: {(result.stderr or result.stdout).strip() or 'failed'}")
    return result.stdout


def open_pull_request(root: Path, branch: str) -> dict | None:
    """The open pull request from the task's branch in this repository, or None when it never had one.

    A task has one pull request: when it was closed or merged, a person decides what happens, so this stops instead of
    letting a new one be opened (a task's name, and so its branch, is never used again).
    """
    found = json.loads(gh(root, "pr", "list", "--head", branch, "--state", "all", "--limit", "100",
                          "--json", "number,url,state,isDraft,isCrossRepository,baseRefName,headRefOid"))
    found = [pr for pr in found if not pr.get("isCrossRepository")]
    opened = [pr for pr in found if pr.get("state", "OPEN") == "OPEN"]
    if len(opened) > 1:
        raise Refused(f"more than one open pull request from {branch}: " + ", ".join(pr["url"] for pr in opened))
    if opened:
        return opened[0]
    if found:
        raise Refused(f"the pull request from {branch} was " + ", ".join(f"{pr['state'].lower()} ({pr['url']})" for pr in found)
                      + ": it is never opened again by this script; ask the maintainer what to do")
    return None


def report_sections(root: Path) -> list[str]:
    """The delivery report's first sections at HEAD, without comments, or nothing before the report exists."""
    result = run(["git", "show", f"HEAD:{REPORT}"], root)
    if result.returncode != 0:
        return []
    text = re.sub(r"<!--.*?-->", "", result.stdout, flags=re.DOTALL)
    sections = re.split(r"^(?=## )", text, flags=re.MULTILINE)[1:1 + REPORT_SECTIONS]
    return [re.sub(r"\n{3,}", "\n\n", section).strip() for section in sections]


def description(root: Path, task: str) -> str:
    # Links to the documents at the pushed commit: a pull request description does not resolve relative paths, and the
    # commit pins what the client reads.
    head = git(root, "rev-parse", "HEAD")
    blob = f"https://github.com/{origin_repository(root)}/blob/{head}"
    lines = [f"Delivery of the task `{task}` by keyturn.", "",
             "The client decides from these documents; the code is here for the reviews and the record.", ""]
    for section in report_sections(root):
        lines += [section.replace("## ", "### ", 1), ""]
    for name, path in DOCUMENTS:
        if run(["git", "cat-file", "-e", f"HEAD:{path}"], root).returncode == 0:
            lines.append(f"- [{name}]({blob}/{path})")
    lines += ["", f"The task's state is in `keyturn/internal/state/{task}.md`."]
    return "\n".join(lines) + "\n"


def with_description(root: Path, task: str, act) -> None:
    """Write the description to a file, and give its path to act."""
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as body:
        body.write(description(root, task))
    try:
        act(body.name)
    finally:
        os.unlink(body.name)


def check_base(existing: dict, base: str) -> None:
    if existing["baseRefName"] != base:
        raise Refused(f"{existing['url']} goes to {existing['baseRefName']}, not to the default branch {base}")


def cmd_open(root: Path, task: str) -> None:
    branch = check_task(root, task)
    base = default_branch(root)
    existing = open_pull_request(root, branch)

    def act(body: str) -> None:
        if existing is None:
            url = gh(root, "pr", "create", "--draft", "--base", base, "--head", branch,
                     "--title", f"keyturn: {task}", "--body-file", body).strip()
            print(f"opened {url}")
        else:
            check_base(existing, base)
            gh(root, "pr", "edit", str(existing["number"]), "--body-file", body)
            print(f"updated {existing['url']}")

    with_description(root, task, act)


def cmd_ready(root: Path, task: str) -> None:
    branch = check_task(root, task)
    existing = open_pull_request(root, branch)
    if existing is None:
        raise Refused(f"no open pull request from {branch}: open it first")
    check_base(existing, default_branch(root))
    # Written again from the head, so that what the client reads first is the delivery that is ready.
    with_description(root, task, lambda body: gh(root, "pr", "edit", str(existing["number"]), "--body-file", body))
    if existing["isDraft"]:
        gh(root, "pr", "ready", str(existing["number"]))
    print(f"ready {existing['url']}")


def cmd_close(root: Path, task: str) -> None:
    branch = check_task(root, task)
    state = run(["git", "show", f"HEAD:keyturn/internal/state/{task}.md"], root)
    if state.returncode != 0 or not re.search(r"^- Status: closed\s*$", state.stdout, re.MULTILINE):
        raise Refused(f"keyturn/internal/state/{task}.md at HEAD does not say \"Status: closed\"; commit the closed state first")
    remote = run(["git", "ls-remote", "--heads", "origin", f"refs/heads/{branch}"], root).stdout.split()
    if not remote or remote[0] != git(root, "rev-parse", "HEAD"):
        raise Refused(f"{branch} on origin is not at the local HEAD; push the closed state first")
    existing = open_pull_request(root, branch)
    if existing is None:
        raise Refused(f"no open pull request from {branch}")
    gh(root, "pr", "close", str(existing["number"]), "--comment",
       f"keyturn closed the task `{task}`: the client chose to stop it. The branch is kept as the record; "
       f"see `keyturn/internal/state/{task}.md`.")
    print(f"closed {existing['url']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Push a task's branch and open its pull request (ADR 0041).")
    parser.add_argument("command", choices=["push", "open", "ready", "close"])
    parser.add_argument("task", help="the task's name; its branch is task/<task>")
    args = parser.parse_args()
    try:
        root = repo_root()
        {"push": cmd_push, "open": cmd_open, "ready": cmd_ready, "close": cmd_close}[args.command](root, args.task)
    except SetupError as error:
        print(f"setup error: {error}", file=sys.stderr)
        return EXIT_SETUP
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return EXIT_REFUSED
    except SecretFound as error:
        print(f"not pushed: {error}", file=sys.stderr)
        return EXIT_SECRET
    except ScanIncomplete as error:
        print(f"not pushed: {error}", file=sys.stderr)
        return EXIT_SCAN
    return EXIT_DONE


if __name__ == "__main__":
    sys.exit(main())
