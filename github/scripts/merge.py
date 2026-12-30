#!/usr/bin/env python3
"""Merge a task's pull request when its conditions hold, and nothing else (ADR 0042, ADR 0046, ADR 0048).

Usage (from inside the project's repository, on the branch task/TASK):
  merge.py TASK [--wait-minutes N]   (deliver passes --wait-minutes 9, so that one call fits in a tool call)
  merge.py TASK --gate [--wait-minutes N]
                                     only waits for the job "keyturn gate" on the pull request's head, which deliver does
                                     before it sends the delivery for acceptance (ADR 0091), and merges nothing
  merge.py TASK --findings RUN       prints the gate's FAIL lines of that run of the gate's workflow on the task's branch, from
                                     the job's log (exit 1 when it has none), and merges nothing
  merge.py TASK --moved              only checks that what the default branch got since the task started may be merged on
                                     (below), which deliver does once the maintainer changed a workflow for the task
                                     (ADR 0092), and merges nothing
  merge.py TASK --protection         prints "protected" when the default branch has branch protection (a ruleset or a
                                     classic rule) that requires both checks, "not protected" when GitHub showed both
                                     and neither does, and "not known" when either could not be read (GitHub answers 403
                                     both when the plan has no rulesets and when the token lacks a permission); merges
                                     nothing

It refuses (exit 1), and never merges, unless all of these hold, in this order:
  - the task's pull request is open, ready for review, goes to the default branch, and its branch is in this repository
    itself (a fork's pull request runs the fork's workflow, ADR 0043);
  - its head is the local HEAD and the task branch on origin;
  - that head contains the default branch's tip on origin ("up to date"), or every commit the default branch got since the
    task started changes only files under .github/workflows/ and is listed in the repository variable KEYTURN_VOUCHED,
    which only the maintainer can write, with KEYTURN_COMMIT and KEYTURN_START unchanged (ADR 0093). A task branch is
    never updated from the default branch (ADR 0031), so on any other move the maintainer decides;
  - that head changes nothing under .github/workflows/, so the gate's run on its pull request is the default branch's
    workflow, not one the branch brought (ADR 0049);
  - the newest run of the workflow .github/workflows/keyturn-gate.yml for that head, from a pull_request event in this
    repository, among those with a job named "keyturn gate" or "keyturn conditions" (a draft's run has neither: its gate
    job fails as "keyturn gate (draft, not checked)", and its conditions job is skipped under another name, ADR 0051, ADR 0115), was created after the default branch last moved, when it moved during the task (a
    run uses the workflow as it was then, and a re-run keeps it), has finished and passed, and so have its jobs "keyturn gate" and "keyturn
    conditions" (read through GitHub Actions' API, which the agents' token reads with Actions: Read, ADR 0049);
  - the newest run of .github/workflows/keyturn-watch.yml for the default branch's tip, among those that started after
    the last push to the default branch in the repository's activity, passed, and so did its job "keyturn watch", so
    that an old success on a commit the branch was reset to does not count (ADR 0048). When the workflow is not on the
    default branch, it refuses, with branch protection too: protection prevents, but does not find a reset or a deleted
    task branch;
  - the newest run of .github/workflows/keyturn-watch.yml for the head itself (the push of the task branch starts one)
    passed, so that a force push to the task branch, which that run finds, stops the merge too (ADR 0050);
  - keyturn's conditions check (gates/conditions.sh, next to this script's keyturn copy) passes on that head.
With --gate, only these of them count: the pull request, its head, the default branch's tip, no change under
.github/workflows/, and the job "keyturn gate" of that newest run, whatever the rest of the run says ("keyturn conditions"
fails until the acceptance is recorded). When that job failed, with or without --gate, the message has the lines the gate
printed in CI for its failing checks, read from the job's log.
It waits for the checks up to N minutes (default 9), since a push starts them and the merge step comes right after one
(ADR 0044). A run of keyturn watch that ended without a result (cancelled, skipped, timed out, stale, a startup failure,
or waiting for an approval) checked nothing, and is refused with a message of its own: the maintainer starts it again.
Right before merging, it reads the default branch's tip on origin again, and refuses if it moved since the checks. Then
it squash-merges the pull request naming that head, so that GitHub refuses the merge if the head moved meanwhile. A
merge GitHub refused is never tried again. After merging, it checks that the merge commit's only parent is the tip it
checked and that its tree is the head's, with the tip's workflows, since the default branch can move between the check
and the merge.

Exit codes: 0 merged (also when the merge call failed but GitHub shows the pull request merged), or, with --gate, the gate
passed; 1 refused (the message says why; the pull request is not merged); 2 it could not run (a wrong branch, no origin, no gh);
3 the checks have not finished yet (nothing else was wrong so far): run it again later; 4 merged, but the merge commit
is not the checked head on the checked tip, or could not be checked: the maintainer looks at it, and "keyturn watch"
fails on it too; 5 refused because the job "keyturn gate" itself did not pass in CI: the message has "CI run RUN".
Needs Python 3.9 or later, Git, and the GitHub CLI (`gh`). Uses only the standard library.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import task_branch  # the same checks of the branch, origin, and pull request as the push
from task_branch import EXIT_DONE, EXIT_REFUSED, EXIT_SETUP, Refused, SetupError, git, run

KEYTURN_ROOT = Path(__file__).resolve().parent.parent.parent
CONDITIONS = KEYTURN_ROOT / "gates" / "conditions.sh"
# The workflows by their files in the project, and the jobs each run must have passed (ADR 0049): the gate's on the
# pull request's head (github/workflows/keyturn-gate.yml), and the detecting one on the default branch's tip (ADR 0048).
WORKFLOWS_DIR = task_branch.WORKFLOWS_DIR
GATE_WORKFLOW = ".github/workflows/keyturn-gate.yml"
GATE = "keyturn gate"
CHECKS = (GATE, "keyturn conditions")
# The start of a line in a job's log: the time GitHub writes before it.
LOG_TIME_RE = re.compile(r"^\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z ")
# Colors and other terminal commands in a job's log, and control characters but the tab.
CONTROL_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|[\x00-\x08\x0b-\x1f\x7f-\x9f]")
# How much of a failing gate's output to repeat, so that a test's own long output does not fill the message.
MAX_LOG_LINES = 120
MAX_LOG_LINE = 500
# The gate's own result lines (Result.line in gates/gate.py), so that a test runner's "PASS src/x.test.js" is not one.
RESULT_RE = re.compile(r"(PASS|FAIL) [a-z0-9][a-z0-9-]*(?: \[[^\]]+\])?(?: \(QA's folders only\))?: ")
GATE_END_RE = re.compile(r"VERSIONS (?:\[|\()|gate: (?:passed|failed) \(|##\[(?:error|group|endgroup)\]")
WATCH_WORKFLOW = ".github/workflows/keyturn-watch.yml"
WATCH = "keyturn watch"
POLL_SECONDS = 30
# GitHub may not show a push on the pull request at once: how long to wait for its head to be the local one.
HEAD_WAIT_SECONDS = 30
EXIT_PENDING = 3
EXIT_MERGED_UNCHECKED = 4
EXIT_GATE_FAILED = 5


class GateFailed(Exception):
    """The job "keyturn gate" did not pass in CI: the maintainer decides who fixes it (ADR 0091)."""


class Pending(Exception):
    """The checks have not finished: not a refusal, the merge step runs again later."""


class MergedUnchecked(Exception):
    """Merged, but the merge commit is not what was checked: the maintainer looks at it."""


def remote_head(root: Path, branch: str) -> str:
    """The branch's commit on origin, read from origin itself (a fetch could be stale)."""
    output = git(root, "ls-remote", "--heads", "origin", f"refs/heads/{branch}")
    heads = [line.split()[0] for line in output.splitlines() if line.endswith(f"\trefs/heads/{branch}")]
    if not heads:
        raise Refused(f"{branch} is not on origin: push it first (task_branch.py push)")
    return heads[0]


def workflow_runs(root: Path, workflow: str, sha: str) -> list[dict]:
    """The runs of the workflow in that file for the commit, newest first. A run's path can carry the ref after an "@"."""
    found, page = [], 1
    while True:
        data = json.loads(task_branch.gh_api(root, f"repos/{{repo}}/actions/workflows/{Path(workflow).name}/runs"
                                                   f"?head_sha={sha}&per_page=100&page={page}"))
        batch = data.get("workflow_runs", []) if isinstance(data, dict) else []
        found += [item for item in batch
                  if item.get("head_sha") == sha and str(item.get("path", "")).split("@")[0] == workflow]
        if len(batch) < 100:
            break
        page += 1
    return sorted(found, key=lambda item: item.get("id", 0), reverse=True)


def run_jobs(root: Path, item: dict) -> dict[str, dict]:
    """A run's jobs by name."""
    data = json.loads(task_branch.gh_api(root, f"repos/{{repo}}/actions/runs/{item['id']}/jobs?per_page=100"))
    return {job.get("name"): job for job in (data.get("jobs", []) if isinstance(data, dict) else [])}


def run_state(root: Path, item: dict | None, jobs: tuple[str, ...],
              by_name: dict[str, dict] | None = None) -> tuple[str, str]:
    """('passed' | 'pending' | 'failed', why) for a workflow run and the jobs it must have passed."""
    if item is None:
        return "pending", "no run"
    url = item.get("html_url", "")
    if item.get("status") != "completed":
        return "pending", f"has not finished ({url})"
    if item.get("conclusion") != "success":
        return "failed", f"did not pass ({item.get('conclusion')}, {url})"
    if by_name is None:
        by_name = run_jobs(root, item)
    missing = [name for name in jobs if (by_name.get(name) or {}).get("conclusion") != "success"]
    if missing:
        return "failed", (f"the job{'s' if len(missing) > 1 else ''} {', '.join(missing)} did not pass "
                          f"({', '.join(str((by_name.get(name) or {}).get('conclusion', 'no job')) for name in missing)}, {url})")
    return "passed", ""


def when(text: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None


def last_push(root: Path, default: str, tip: str) -> datetime | None:
    """When the default branch last changed to the tip, from the repository's activity; None when the activity does
    not show the tip yet (it may lag a push). An activity that lists nothing is a refusal: without it, an old success
    on a commit the branch was reset to cannot be told from a new one (ADR 0048)."""
    try:
        data = json.loads(task_branch.gh_api(
            root, f"repos/{{repo}}/activity?ref=refs/heads/{default}&direction=desc&per_page=1"))
    except ValueError:
        raise Refused(f"the repository's activity for {default} is not JSON") from None
    if not isinstance(data, list) or not data:
        raise Refused(f"the repository's activity lists no push to {default}, so a run of {WATCH} after the last push "
                      f"cannot be told from an old one; the maintainer looks at it (ADR 0048)")
    activity = data[0]
    if activity.get("after") != tip:
        return None
    pushed = when(activity.get("timestamp"))
    if pushed is None:
        raise Refused(f"the repository's activity gives no time for the last push to {default}")
    return pushed


# A run that ended this way checked nothing: it found nothing wrong, but did not pass either.
NO_RESULT = ("cancelled", "skipped", "timed_out", "stale", "startup_failure", "action_required")


def no_result(item: dict) -> str | None:
    """The conclusion of a finished run that ended without checking, or None."""
    conclusion = item.get("conclusion")
    return conclusion if item.get("status") == "completed" and conclusion in NO_RESULT else None


def watch_state(root: Path, default: str, tip: str) -> tuple[str, str]:
    """('passed' | 'pending' | 'failed', why) for keyturn watch on the tip, counting only runs after the last push."""
    pushed = last_push(root, default, tip)
    if pushed is None:
        return "pending", f"the repository's activity does not show {default} at {tip[:12]} yet"
    runs = [item for item in workflow_runs(root, WATCH_WORKFLOW, tip)
            if (started := when(item.get("run_started_at"))) is not None and started >= pushed]
    since = f" since the last push to {default} ({pushed.isoformat()})"
    if not runs:
        return "pending", (f"no run of {WATCH} on {default}'s tip {tip[:12]}{since}; a commit that skipped the workflow "
                           f"gets one at its next scheduled run, or when the maintainer starts it by hand")
    if ended := no_result(runs[0]):
        return "failed", (f"{WATCH} on {default}'s tip {tip[:12]} ended {ended} without a result "
                          f"({runs[0].get('html_url', '')}): it checked nothing, so nothing is known to be wrong, but "
                          f"nothing passed; the maintainer starts it again by hand (Actions, {WATCH}, Run workflow), "
                          f"and the merge runs again after it passes")
    state, why = run_state(root, runs[0], (WATCH,))
    if state == "pending":
        return "pending", f"{WATCH} on {default}'s tip {tip[:12]} {why}"
    if state == "failed":
        return "failed", (f"{WATCH} on {default}'s tip {tip[:12]} {why}: a commit on {default} did not come from a "
                          f"task's pull request merged with the conditions met, or a push rewrote what keyturn trusts, "
                          f"and the maintainer puts it right first (ADR 0048)")
    return "passed", ""


def protection(root: Path, default: str) -> str:
    """'protected' when an active ruleset or a classic rule requires both checks on the default branch; 'not protected'
    when GitHub showed both and neither does; 'not known' when either could not be read. A 403 does not tell a plan
    without rulesets from a token that lacks a permission, so it is never read as "not protected"."""
    contexts: set[str] = set()
    known = True
    try:
        rules = json.loads(task_branch.gh_api(root, f"repos/{{repo}}/rules/branches/{default}"))
        for rule in rules:
            if rule.get("type") == "required_status_checks":
                contexts |= {check.get("context") for check in
                             (rule.get("parameters") or {}).get("required_status_checks", [])}
    except (Refused, SetupError, ValueError, AttributeError, TypeError):
        known = False
    try:
        branch = json.loads(task_branch.gh_api(root, f"repos/{{repo}}/branches/{default}"))
        required = ((branch.get("protection") or {}).get("required_status_checks") or {})
        if branch.get("protected"):
            contexts |= set(required.get("contexts") or [])
            contexts |= {check.get("context") for check in required.get("checks") or []}
    except (Refused, SetupError, ValueError, AttributeError, TypeError):
        known = False
    if set(CHECKS) <= contexts:
        return "protected"
    return "not protected" if known else "not known"


def fetch_default(root: Path, default: str) -> str:
    git(root, "fetch", "--quiet", "--no-tags", "origin", f"+refs/heads/{default}:refs/remotes/origin/{default}")
    return git(root, "rev-parse", f"refs/remotes/origin/{default}")


def newest_gate_run(root: Path, head: str) -> tuple[dict | None, dict[str, dict]]:
    """The newest run of the gate's workflow for the head, from a pull_request event in this repository, that has a job
    named as one of the checks. A draft's run has no job with a check's name (its gate job fails as "keyturn gate (draft,
    not checked)", and its conditions job is skipped under another name, ADR 0051, ADR 0115): it is passed over, so that it neither counts as the checks nor hides the run on the ready pull request. A run that lists
    no jobs yet (queued) or none at all is not passed over. With its jobs by name."""
    repository = task_branch.origin_repository(root)
    runs = [item for item in workflow_runs(root, GATE_WORKFLOW, head)
            if item.get("event") == "pull_request" and (item.get("head_repository") or {}).get("full_name") == repository]
    for item in runs:
        by_name = run_jobs(root, item)
        if by_name and not set(CHECKS) & set(by_name):
            continue
        return item, by_name
    return None, {}


def check_run_after(item: dict | None, moved: datetime | None) -> None:
    """Refuses a run created before the default branch moved during the task: it ran the workflow as it was before. Its
    creation counts, not its start: a re-run starts again with the workflow of the first run."""
    if item is None or moved is None:
        return
    created = when(item.get("created_at"))
    if created is None or created <= moved:
        raise Refused(f"the newest run of {GATE_WORKFLOW} ({item.get('html_url', '')}) is from before the default branch got "
                      f"its newest workflow ({moved.isoformat()}), and a re-run keeps the old one: resume the task, whose push "
                      f"starts a new run (ADR 0093)")


def gate_state(root: Path, head: str, moved: datetime | None = None) -> tuple[str, str]:
    """Both checks on the head. A failure of the gate itself comes with what it printed."""
    item, by_name = newest_gate_run(root, head)
    check_run_after(item, moved)
    state, why = run_state(root, item, CHECKS, by_name)
    if state == "failed" and item is not None:  # a failed state always comes from a run
        refuse_failed_gate(root, head, item, by_name.get(GATE))
    return state, why


def refuse_failed_gate(root: Path, head: str, item: dict, job: dict | None) -> None:
    """A gate that finished in CI without passing has an exit code of its own, whatever its log gives."""
    if not job or job.get("status") != "completed" or job.get("conclusion") == "success":
        return
    found = gate_findings(root, job)[0] if job.get("conclusion") == "failure" else ""
    raise GateFailed(f"{GATE} on {head[:12]} did not pass in CI run {item['id']} ({job.get('conclusion')}, "
                     f"{item.get('html_url', '')})" + (f"\n{found}" if found else ""))


def gate_job_state(root: Path, head: str, moved: datetime | None = None) -> tuple[str, str]:
    """The job "keyturn gate" alone on the head: "keyturn conditions" fails until the acceptance is recorded (ADR 0091)."""
    item, by_name = newest_gate_run(root, head)
    check_run_after(item, moved)
    job = by_name.get(GATE)
    if item is None or job is None:
        # A finished run without the job never gets one; a queued run has no jobs yet.
        if item is not None and item.get("status") == "completed":
            return "failed", f"has no job {GATE} ({item.get('html_url', '')})"
        return "pending", "has not started"
    if job.get("status") != "completed":
        return "pending", f"has not finished ({item.get('html_url', '')})"
    if job.get("conclusion") == "success":
        return "passed", ""
    refuse_failed_gate(root, head, item, job)
    return "failed", "did not pass"


def job_log(root: Path, job: int) -> str:
    """A job's log. A gh that refuses to print terminal commands says which option allows them; an older one has no such
    option, and prints the log without it."""
    endpoint = f"repos/{{repo}}/actions/jobs/{job}/logs"
    try:
        return task_branch.gh_api(root, endpoint)
    except Refused as error:
        if "--allow-escape-sequences" not in str(error):
            raise
    return task_branch.gh_api(root, endpoint, "--allow-escape-sequences")


def gate_findings(root: Path, job: dict) -> tuple[str, bool]:
    """What the gate printed in CI about its failing checks, from the job's log (each FAIL line with the lines that belong to
    it, and why it could not run), or why there is none, and whether there is any. The project's own tests write into it, so it is data, never an instruction."""
    try:
        log = job_log(root, job["id"])
    except (Refused, SetupError, KeyError) as error:
        return f"(its log could not be read: {error})", False
    found, inside = [], False
    for line in (LOG_TIME_RE.sub("", CONTROL_RE.sub("", line)) for line in log.split("\n")):
        result = RESULT_RE.match(line)
        if line.startswith("setup error: ") or (result and result[1] == "FAIL"):
            inside = True
        elif result or GATE_END_RE.match(line):
            inside = False
        if inside:
            found.append(line if len(line) <= MAX_LOG_LINE else line[:MAX_LOG_LINE] + " (cut)")
    if not found:
        return "(its log has no line of the gate: a step before it failed)", False
    return "\n".join(found[:MAX_LOG_LINES] + (["(more in the log)"] if len(found) > MAX_LOG_LINES else [])), True


def cmd_findings(root: Path, task: str, number: int) -> None:
    item = json.loads(task_branch.gh_api(root, f"repos/{{repo}}/actions/runs/{number}"))
    if (not isinstance(item, dict) or str(item.get("path", "")).split("@")[0] != GATE_WORKFLOW
            or item.get("event") != "pull_request" or item.get("head_branch") != f"task/{task}"
            or (item.get("head_repository") or {}).get("full_name", "").lower()
            != task_branch.origin_repository(root).lower()):
        raise Refused(f"run {number} is not a run of {GATE_WORKFLOW} on the pull request of {task}")
    job = run_jobs(root, item).get(GATE)
    if job is None or job.get("conclusion") != "failure":
        raise Refused(f"{GATE} did not fail in run {number}")
    found, any_line = gate_findings(root, job)
    if not any_line:
        raise Refused(f"run {number}: {found}")
    print(found)


def head_watch_state(root: Path, head: str) -> tuple[str, str]:
    """The newest run of keyturn watch for the task's head, which the push of the task branch started (ADR 0050)."""
    runs = workflow_runs(root, WATCH_WORKFLOW, head)
    if runs and (ended := no_result(runs[0])):
        return "failed", (f"{WATCH} on the task's head {head[:12]} ended {ended} without a result "
                          f"({runs[0].get('html_url', '')}): it checked nothing, so nothing is known to be wrong, but "
                          f"nothing passed; the maintainer re-runs it (Actions, {WATCH}, the run, Re-run jobs), and the "
                          f"merge runs again after it passes")
    state, why = run_state(root, runs[0] if runs else None, (WATCH,))
    if state == "failed":
        return "failed", (f"{WATCH} on the task's head {head[:12]} {why}: a push rewrote what keyturn trusts (a force "
                          f"push to a task branch, for example), and the maintainer puts it right first (ADR 0050)")
    if state == "pending":
        return "pending", (f"{WATCH} on the task's head {head[:12]}: {why}; the push of the task branch starts it, "
                           f"unless the push skipped workflows")
    return "passed", ""


def wait_for_checks(root: Path, head: str, default: str, tip: str, moved: datetime | None, wait_seconds: float) -> None:
    deadline = time.monotonic() + wait_seconds
    while True:
        gate, gate_why = gate_state(root, head, moved)
        if gate == "failed":
            raise Refused(f"the checks {', '.join(CHECKS)} on {head[:12]} did not pass: {GATE_WORKFLOW} {gate_why}")
        state, why = watch_state(root, default, tip)
        if state == "failed":
            raise Refused(why)
        on_head, head_why = head_watch_state(root, head)
        if on_head == "failed":
            raise Refused(head_why)
        if gate == "passed" and state == "passed" and on_head == "passed":
            return
        if time.monotonic() >= deadline:
            waiting = [f"the checks {', '.join(CHECKS)} on {head[:12]} have not finished (or not started): "
                       f"{GATE_WORKFLOW} {gate_why}"] if gate == "pending" else []
            waiting += [why] if state == "pending" else []
            waiting += [head_why] if on_head == "pending" else []
            raise Pending(f"{'; '.join(waiting)}, in {wait_seconds / 60:g} minutes; run merge.py again later")
        time.sleep(POLL_SECONDS)


VOUCHED_RE = re.compile(r"documents vouched for at `([0-9a-f]{40})`")


def recorded_vouch(root: Path, task: str, sha: str) -> list[str]:
    """The conditions' --documents-vouched for the vouch that resume recorded in "History" at the head, if any (ADR 0057).
    The agents do not read KEYTURN_DOCUMENTS; this local check only repeats the checks' run, which reads the variable
    itself, and merge.py merges only after those checks passed."""
    text = run(["git", "show", f"{sha}:keyturn/internal/state/{task}.md"], root).stdout
    found = VOUCHED_RE.findall(text or "")
    return ["--documents-vouched", f"{task}:{found[-1]}"] if found else []


def run_conditions(root: Path, task: str, default: str, sha: str) -> None:
    result = run([str(CONDITIONS), "--task", task, "--default-branch", f"origin/{default}", "--head", sha,
                  *recorded_vouch(root, task, sha)], root)
    output = (result.stdout + result.stderr).strip()
    if result.returncode != 0:
        raise Refused(f"the merge conditions do not hold on {sha[:12]} (conditions.sh exit {result.returncode}):\n{output}")


def check_merge_commit(root: Path, default: str, merge_sha: str | None, head: str, tip: str) -> None:
    """The merge commit's only parent is the checked tip, and its tree is the head's, with the tip's workflows (ADR 0048,
    ADR 0093)."""
    if not merge_sha:
        raise MergedUnchecked("GitHub gave no merge commit to check")
    try:
        # A fetch that times out raises SetupError too: the pull request is merged, so that is not "could not run".
        run(["git", "fetch", "--quiet", "--no-tags", "origin", f"+refs/heads/{default}:refs/remotes/origin/{default}"], root)
        if run(["git", "cat-file", "-e", f"{merge_sha}^{{commit}}"], root).returncode != 0:
            run(["git", "fetch", "--quiet", "--no-tags", "origin", merge_sha], root)
        parents = git(root, "rev-list", "--parents", "-n", "1", merge_sha).split()[1:]
        same_tree = task_branch.is_checked_tree(root, merge_sha, head, tip)
    except SetupError as error:
        raise MergedUnchecked(f"the merge commit {merge_sha[:12]} could not be read: {error}") from None
    if parents != [tip]:
        raise MergedUnchecked(f"the merge commit {merge_sha[:12]} has the parents {', '.join(p[:12] for p in parents) or 'none'}, "
                              f"not the checked tip {tip[:12]} of {default} alone: {default} moved between the check and "
                              f"the merge")
    if not same_tree:
        raise MergedUnchecked(f"the merge commit {merge_sha[:12]} does not have the tree of the checked head {head[:12]}")


def vouched_by_maintainer(root: Path) -> set[str]:
    """KEYTURN_VOUCHED, read with the agents' token's Variables: Read-only. Only the maintainer can write it."""
    try:
        value = json.loads(task_branch.gh_api(root, "repos/{repo}/actions/variables/KEYTURN_VOUCHED"))["value"]
        return task_branch.vouched_commits(str(value))
    except (Refused, SetupError, ValueError, KeyError, TypeError) as error:
        raise Refused(f"the default branch got a commit after the task started, and whether the maintainer vouched for it could "
                      f"not be read: {error}. The variable KEYTURN_VOUCHED must exist and list it, and the agents' token needs "
                      f"Variables: Read-only (github/README.md)") from None


def check_default_moved(root: Path, branch: str, head: str, default: str, tip: str) -> str:
    """The commit the task started from, once what the default branch got since then may be merged on (ADR 0093)."""
    base = task_branch.common_commit(root, tip, head)
    if not base:
        raise Refused(f"{branch} at {head[:12]} does not contain the tip {tip[:12]} of {default}: they share no history")
    if base != tip:
        # First without the variable, so that a move no vouch can allow says so.
        commits = set(git(root, "rev-list", f"{base}..{tip}").split())
        problem = task_branch.moved_default_problem(root, base, tip, commits)
        problem = problem or task_branch.moved_default_problem(root, base, tip, vouched_by_maintainer(root))
        if problem:
            raise Refused(f"{branch} at {head[:12]} does not contain the tip {tip[:12]} of {default}: {default} moved after "
                          f"the task started, and a task branch is never updated from it (ADR 0031); {problem}; the "
                          f"maintainer decides")
    return base


def moved_at(root: Path, default: str, base: str, tip: str) -> datetime | None:
    """When the default branch got its tip, when it moved during the task; None when it did not."""
    if base == tip:
        return None
    pushed = last_push(root, default, tip)
    if pushed is None:
        raise Pending(f"the repository's activity does not show {default} at {tip[:12]} yet; run merge.py again later")
    return pushed


def cmd_moved(root: Path, task: str) -> None:
    branch = task_branch.check_task(root, task)
    default = task_branch.default_branch(root)
    tip = fetch_default(root, default)
    base = check_default_moved(root, branch, git(root, "rev-parse", "HEAD"), default, tip)
    print(f"{default} did not move since the task started" if base == tip else
          f"{default} got only workflow changes the maintainer vouched for since the task started (now {tip[:12]})")


def ready_pull_request(root: Path, task: str) -> tuple[dict, str, str, str, datetime | None]:
    """The task's pull request, the default branch, the head, the default branch's tip, and when that branch moved during the
    task (None when it did not), once the pull request is one that could be merged but for its checks."""
    branch = task_branch.check_task(root, task)
    default = task_branch.default_branch(root)
    head = git(root, "rev-parse", "HEAD")
    deadline = time.monotonic() + HEAD_WAIT_SECONDS
    while True:
        pr = task_branch.open_pull_request(root, branch)  # never a fork's: those are left out
        if pr is None or pr.get("headRefOid") == head or time.monotonic() >= deadline:
            break
        time.sleep(5)
    if pr is None:
        raise Refused(f"no open pull request from {branch}")
    task_branch.check_base(pr, default)
    if pr.get("isDraft"):
        raise Refused(f"{pr['url']} is a draft; the deliver step marks it ready first (task_branch.py ready)")
    if pr.get("headRefOid") != head:
        if remote_head(root, branch) == head:  # pushed: GitHub has not shown it on the pull request yet
            raise Pending(f"{branch} on origin is at {head[:12]}, but {pr['url']} still shows "
                          f"{str(pr.get('headRefOid'))[:12]}; run merge.py again later")
        raise Refused(f"{pr['url']} is at {str(pr.get('headRefOid'))[:12]}, not at the local HEAD {head[:12]}; push first")
    if remote_head(root, branch) != head:
        raise Refused(f"{branch} on origin is not at the local HEAD {head[:12]}; push first")
    tip = fetch_default(root, default)
    base = check_default_moved(root, branch, head, default, tip)
    if task_branch.changed_paths(root, base, head, WORKFLOWS_DIR):
        raise Refused(f"{branch} at {head[:12]} changes files under {WORKFLOWS_DIR}: the gate's run on its pull request "
                      f"would be the branch's own workflow, not the default branch's (ADR 0049); the maintainer decides")
    return pr, default, head, tip, moved_at(root, default, base, tip)


def cmd_gate(root: Path, task: str, wait_seconds: float) -> None:
    pr, _, head, _, moved = ready_pull_request(root, task)
    deadline = time.monotonic() + wait_seconds
    while True:
        state, why = gate_job_state(root, head, moved)
        if state == "passed":
            print(f"{GATE} passed on {head[:12]} ({pr['url']})")
            return
        if state == "failed":
            raise Refused(f"{GATE} on {head[:12]} {why}")
        if time.monotonic() >= deadline:
            raise Pending(f"{GATE} on {head[:12]} {why}, in {wait_seconds / 60:g} minutes; run merge.py --gate again later")
        time.sleep(POLL_SECONDS)


def cmd_merge(root: Path, task: str, wait_seconds: float) -> None:
    pr, default, head, tip, moved = ready_pull_request(root, task)
    if run(["git", "cat-file", "-e", f"{tip}:{WATCH_WORKFLOW}"], root).returncode != 0:
        raise Refused(f"{WATCH_WORKFLOW} is not on {default}: add the {WATCH} workflow as the one-time setup says; it is "
                      f"needed with branch protection too (ADR 0048)")
    wait_for_checks(root, head, default, tip, moved, wait_seconds)
    run_conditions(root, task, default, head)
    # The checks above took minutes; a default branch that moved meanwhile would be found only after merging (exit 4).
    # The merge call names only the head, so a move after this read is still found then.
    if (now := fetch_default(root, default)) != tip:
        raise Refused(f"{default} on origin moved from {tip[:12]} to {now[:12]} while the checks ran: nothing is merged "
                      f"on a tip that was not checked; the maintainer looks at what reached {default}, and merge.py "
                      f"runs again after")
    # The sha makes GitHub refuse the merge if the head moved after the checks above.
    try:
        answer = task_branch.gh_api(root, f"repos/{{repo}}/pulls/{pr['number']}/merge", "-X", "PUT",
                                    "-f", "merge_method=squash", "-f", f"sha={head}",
                                    "-f", f"commit_title=keyturn: {task} (#{pr['number']})",
                                    # A message of its own, not GitHub's list of the task's commit messages: one with
                                    # [skip ci] would keep keyturn watch from running on the merge (ADR 0048).
                                    "-f", f"commit_message=Merged by keyturn's merge.py after its checks (task {task}).")
        try:
            merge_sha = json.loads(answer).get("sha")
        except (ValueError, AttributeError):
            merge_sha = None
    except (Refused, SetupError) as error:
        # A failed answer (or none, on a timeout) does not prove that nothing was merged: look before saying so, so
        # that a merged task is never recorded as stopped (a later state commit would be work not merged).
        state = pull_request(root, pr["number"])
        if not state.get("merged"):
            raise
        print(f"note: the merge call failed ({error}), but the pull request is merged", file=sys.stderr)
        merge_sha = state.get("merge_commit_sha")
    if not merge_sha:
        merge_sha = pull_request(root, pr["number"]).get("merge_commit_sha")
    try:
        # Also brings the local default branch up to the merge, so that `task_state.py unmerged` sees it at once.
        check_merge_commit(root, default, merge_sha, head, tip)
    except MergedUnchecked as error:
        raise MergedUnchecked(f"{pr['url']} is merged, but {error}; the maintainer looks at it, and {WATCH} fails on "
                              f"it too (ADR 0048)") from None
    print(f"merged {pr['url']} at {head[:12]}")


def pull_request(root: Path, number: int) -> dict:
    """The pull request as GitHub shows it now; a failed look is an empty one (not merged)."""
    try:
        data = json.loads(task_branch.gh_api(root, f"repos/{{repo}}/pulls/{number}"))
    except (Refused, SetupError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def main() -> int:
    parser = argparse.ArgumentParser(description="Merge a task's pull request when its conditions hold (ADR 0046).")
    parser.add_argument("task", help="the task's name; its branch is task/<task>")
    parser.add_argument("--wait-minutes", type=float, default=9, help="how long to wait for the checks (default: 9)")
    only = parser.add_mutually_exclusive_group()
    only.add_argument("--gate", action="store_true",
                      help="only wait for the gate in CI on the pull request's head, and merge nothing (ADR 0091)")
    only.add_argument("--findings", type=int, metavar="RUN",
                      help="print the gate's FAIL lines of that run in CI, and merge nothing (ADR 0091)")
    only.add_argument("--moved", action="store_true",
                      help="only check what the default branch got since the task started, and merge nothing (ADR 0093)")
    only.add_argument("--protection", action="store_true",
                      help="print whether the default branch's protection requires both checks, and merge nothing")
    args = parser.parse_args()
    try:
        root = task_branch.repo_root()
        if args.protection:
            task_branch.check_task(root, args.task)
            print(protection(root, task_branch.default_branch(root)))
            return EXIT_DONE
        if args.findings is not None:
            task_branch.check_task(root, args.task)
            cmd_findings(root, args.task, args.findings)
            return EXIT_DONE
        if args.moved:
            cmd_moved(root, args.task)
            return EXIT_DONE
        command = cmd_gate if args.gate else cmd_merge
        command(root, args.task, max(args.wait_minutes, 0) * 60)
    except SetupError as error:
        print(f"setup error: {error}", file=sys.stderr)
        return EXIT_SETUP
    except GateFailed as error:
        print(f"refused: {error}", file=sys.stderr)
        return EXIT_GATE_FAILED
    except Pending as error:
        print(f"not yet: {error}", file=sys.stderr)
        return EXIT_PENDING
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return EXIT_REFUSED
    except MergedUnchecked as error:
        print(f"merged, not as checked: {error}", file=sys.stderr)
        return EXIT_MERGED_UNCHECKED
    return EXIT_DONE


if __name__ == "__main__":
    sys.exit(main())
