# 0109. keyturn's own CI runs every test on GitHub, and main requires one check that is never skipped

- Status: accepted; `.basedpyright/baseline.json` and `scripts/check_baseline.py` among the files read by hand superseded by [0117](0117-the-type-check-has-no-baseline.md): they no longer exist, and the type check no longer has a baseline that could grow or be rewritten
- Date: 2026-12-26

## Context

keyturn's repository had no workflow (#314). The tests AGENTS.md lists ran only where the agent that wrote a change ran them, on one Python, and their result reached the maintainer as text under "How It Was Verified". Python 3.9, the oldest the scripts support ([ADR 0006](0006-localize-helper-script.md), [ADR 0028](0028-gate-interface.md)), ran nowhere. On macOS's own Python 3.9, one gate test failed: that Python writes its bytecode cache into the empty home folder a check gets.

The maintainer asked for:

- every test on every pull request and every push to `main`, on Python 3.9 and the newest Python;
- a type check, used only while developing (ADR 0110);
- nothing run on drafts, and only a light check on a change to documentation only;
- no required check skipped and counted as passed;
- an older run cancelled by a new push;
- read-only permissions, and every action pinned by its commit;
- `main` requiring the result, set by the maintainer.

A job skipped by an `if` reports success to branch protection. [ADR 0051](0051-draft-checks-fail-under-other-names.md) met the same problem for a task's pull request: a draft fails under other names.

## Options considered

1. **One workflow whose last job, `checks`, always runs and is the one check `main` requires.** The other jobs may be skipped: on a draft, or, for the full checks, on a change to documentation only. `checks` reads their results and passes only when what the change needs passed. On a draft it fails under another name.
2. **Require each job's check** (`tests (Python 3.9)`, `type check`, and the others). A job skipped on a documentation change would then count as passed, and the skip conditions would decide what `main` gets.
3. **Path filters on the workflow** (`paths-ignore`). A filtered workflow does not run, so its required check waits forever on a documentation change, and the maintainer has to merge around it.

## Decision

Option 1: `.github/workflows/ci.yml`.

- **When it runs.** On every pull request into `main` (opened, pushed, reopened, marked ready, or turned back into a draft), and on every push to `main`.
- **Read-only and pinned.** `permissions: contents: read`, and no stored credentials in the checkout. Every tool CI installs is pinned: each action by its commit, as `github/workflows/` does, the Python packages by their hashes, and the npm packages by their lockfile's integrity. Only the versions of Python (`3.x`) and Node (`24`) float, on purpose: the newest Python is what the tests must pass on, so a new release can fail `main` without a change of ours.
- **Cancelled runs.** A new push to a pull request cancels the runs on its older commits. Each commit on `main` has a concurrency group of its own, so none is cancelled or left waiting behind another.
- **Scope.**
  - The `scope` job reads the change. A change to documentation only touches nothing but Markdown at the root, under `docs/`, or under `.github/`. It gets the `documentation` job: the size limits.
  - Anything else, and every push to `main`, gets the full checks:
    - every suite AGENTS.md lists, on Python 3.9 and the newest Python (`3.x`);
    - the type check (ADR 0110);
    - `plugin`: `claude plugin validate --strict .`, with Claude Code from `scripts/ci/package-lock.json`, installed with no install script but its own, which links its locked binary.
  - Every run that is not a draft's gets `links`: the links of every Markdown file Git tracks outside `skills/`, `templates/`, and `evals/` (`scripts/check_links.py`), so that a renamed or deleted file is found in the links to it. Those three folders are left out because their links name files of the project keyturn works on.
- **The check `main` requires: `checks`.**
  - It needs every other job and runs whatever they did (`always()`).
  - It passes only when `scope` and `links` passed and, for `scope`'s decision, every job that decision needs passed. Skipped, failed, or cancelled does not count.
  - `scope` lists both sides of a rename, so moving code to `docs/` is not a change to documentation only.
  - On a draft, nothing else runs (the other jobs show as skipped), and `checks` fails at once under the name `checks (draft, not checked)`, so a draft's own run never reports `checks`. A pull request turned back into a draft keeps the `checks` of its earlier run on the same commit; GitHub does not merge a draft, and marking it ready runs everything again.
- **Setting it.** The maintainer makes `checks` required for `main` (branch protection or a ruleset), with GitHub Actions as its only source, so that a commit status named `checks` from another app does not count. The pull request gives the steps.
- **What CI cannot check.** A pull request runs its own copy of `ci.yml`, so a change to the workflow can make `checks` pass without checking anything. The same holds for what the checks read: `pyrightconfig.json`, `.basedpyright/baseline.json`, `scripts/ci/`, `scripts/check_baseline.py`, `scripts/check_links.py`, `scripts/test_ci_workflow.py`, and a new `# type: ignore` or `# pyright: ignore` comment. The maintainer judges every change to them by reading it, as for `github/workflows/keyturn-gate.yml`. The type check guards what it can itself (ADR 0110): a baseline that grew, or that the run rewrote, fails it.
- **The macOS test failure.** The gate test that failed lists only the files in the check's home folder, and leaves out macOS Python's own cache.

## Reasons

- One required check that always runs is the only form in which a skip can never count as a pass. Option 2 lets a condition decide what `main` requires. Option 3 blocks every documentation change.
- Failing a draft under another name keeps ADR 0051's rule for keyturn's own repository: a draft is never read as passed, and runs no tests.
- The full checks on every push to `main` catch what a merge of two passing pull requests breaks.

## Consequences

- A pull request shows `checks` and the jobs it read. The maintainer needs to require only `checks`.
- A change to documentation only waits seconds, not the 3 minutes of the gate's tests.
- The documentation scope is narrow on purpose. A Markdown file under `skills/`, `templates/`, `evals/`, `adapters/`, `profiles/`, or `github/` gets the full checks: a skill reads it, or it sits next to code.
- Claude Code's version is pinned in `scripts/ci/package.json`, so the validation stays the same until someone updates it. Like keyturn's other dependencies, it is updated by a pull request.
- AGENTS.md's checks still run before a pull request. CI checks them again, on two Pythons, where the maintainer can see the result.
- A pull request that gets no run leaves `checks` waiting, which blocks the merge, the safe way: one moved onto `main` after it was opened, or whose head commit says `[skip ci]`. For the first, a push, or closing and reopening it, starts a run. For the second, only a new head commit without the skip instruction does: GitHub keeps skipping every event while that commit is the head.
- `scripts/test_ci_workflow.py` fails when a folder with tests is missing from the `tests` job, or an action is not pinned by its commit.
