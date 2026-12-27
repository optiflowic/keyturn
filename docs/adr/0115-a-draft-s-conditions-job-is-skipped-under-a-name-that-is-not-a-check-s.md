# 0115. On a draft pull request, the conditions job is skipped, under a name that is not a check's

- Status: accepted
- Date: 2026-12-27
- Supersedes: in [0051](0051-draft-checks-fail-under-other-names.md), that the gate's workflow has no job-level condition and that both jobs fail a draft under other names, for the conditions job only: it is now skipped on a draft, under a name that is never `keyturn conditions`

## Context

[ADR 0051](0051-draft-checks-fail-under-other-names.md) gave neither job of the gate's workflow a job-level condition: on a draft, each job took another name, `keyturn gate (draft, not checked)` and `keyturn conditions (draft, not checked)`, and failed in its first step. That way no check with a required check's name is ever skipped, since GitHub counts a skipped required check as passed. It costs two short jobs on every push of a draft, each billed as a minute (#202, part 1).

Skipping the conditions job on a draft would save one of them, but only if its check never has the name `keyturn conditions`. GitHub's documentation does not say what name a skipped job gets when its name is an expression.

On 2026-12-27, the maintainer checked it on a private test repository on GitHub Free, with a job skipped by `if: ${{ !github.event.pull_request.draft }}` on a draft pull request. GitHub did not evaluate the name of the skipped job; the check run, and the job in the jobs API, showed it as written:

- `name: ${{ github.event.pull_request.draft && '…' || '…' }}` showed as `github.event.pull_request.draft && 'keyturn conditions (draft, not checked)' || 'keyturn conditions'`.
- `name: keyturn conditions${{ github.event.pull_request.draft && ' (draft, not checked)' || '' }}` showed as `keyturn conditions${{ ((github.event.pull_request.draft && ' (draft, not checked)') || '') }}`.

When that skipped check was the draft's only one, `gh pr checks` printed "All checks were successful".

## Options considered

1. **Keep ADR 0051 as it is**: two failing jobs on every push of a draft.
2. **Skip both jobs on a draft, under names that are not a check's**: no job on a draft, but its checks then all show as skipped, and a draft reads as passed.
3. **Skip only the conditions job on a draft, with the name written as `keyturn conditions${{ … }}`**: the gate job still fails a draft under its other name, so a draft's checks show red; the skipped check's name starts with what it is, and is not `keyturn conditions`.
4. **The same, with the first form of name**: also not a check's name, but it reads as an expression, not as the name of a check.

## Decision

Option 3.

- The conditions job is skipped on a draft, and only on a draft: its job-level condition is `if: ${{ !github.event.pull_request.draft }}`, and nothing else can skip it. Its name is written `keyturn conditions${{ github.event.pull_request.draft && ' (draft, not checked)' || '' }}`, which is exactly `keyturn conditions` when the job runs on a pull request that is not a draft. Its first step still refuses a draft, should the condition ever be removed.
- The gate job is as ADR 0051 says: no job-level condition, the name `keyturn gate (draft, not checked)` on a draft, and a failure in its first step.
- `merge.py` and `keyturn watch` are unchanged. A draft's run has no job named `keyturn gate` or `keyturn conditions`, so they pass it over as ADR 0051 says, and they count a check only under its exact name and only when it concluded `success`.

## Reasons

- No check with a required check's name is ever skipped, which was ADR 0043's and ADR 0051's reason: the skipped check's name is not `keyturn conditions`, so it cannot satisfy that required check.
- A draft's checks still never read as passed, since the gate job fails under its other name.
- If GitHub ever evaluates the name of a skipped job, the check is named `keyturn conditions (draft, not checked)`, as under ADR 0051: still not a required check's name, so the guard is the same either way. That GitHub does not evaluate it is not in its documentation; the result above is from the day it was checked.
- One billed minute less on every push of a draft: with the 15 to 20 pushes of a draft in a task that ADR 0051 counted, about 15 to 20 minutes a task.

## Consequences

- `github/workflows/keyturn-gate.yml` and `github/README.md` say what a draft's checks show: `keyturn gate (draft, not checked)` failed, and the conditions job skipped under its name as written.
- `github/scripts/test_watch.py` checks that, for a pull request that is not a draft, each job's name is exactly its required check's name, that the conditions job's only condition is the draft one, and that the gate job has none. `test_merge.py` and `test_watch.py` check that a skipped job under the name as written is counted neither as a pass nor as a required check.
