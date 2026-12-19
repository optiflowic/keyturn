# 0093. A task may be merged on a default branch that got workflow changes during it, only when the maintainer vouched for each of them

- Status: accepted
- Date: 2026-12-20
- Supersedes: in [0048](0048-default-branch-guarded-in-three-layers.md), that a commit that changes only files under `.github/workflows/` passes `keyturn watch` without a vouch, that the head must contain the default branch's tip in every case, and that the merge commit's tree is the head's in every case; in [0042](0042-pm-merges-on-machine-checked-conditions.md) and 0048, that the agents' token has no Variables permission at all (it gets read access); in [0057](0057-documents-redone-before-implement-vouched-by-the-maintainer.md), that the agents cannot read `KEYTURN_DOCUMENTS` (they still cannot write it)

## Context

A design can need a change to the gate's workflow while its task runs ([ADR 0092](0092-design-compared-with-the-gate-s-workflow.md)). The maintainer pushes it to the default branch. A task branch is never updated from the default branch ([ADR 0031](0031-documents-fixed-once-implement-starts.md)), so its head then misses the tip, and `merge.py` refused it. The only way on was to close the task and start again.

On a pull request, GitHub runs the workflow as the merge of the pull request with the default branch has it ([ADR 0049](0049-workflow-runs-read-instead-of-check-runs.md)). So a run that starts after the change uses the new workflow, although the branch does not have it.

The workflow is the gate itself. Whoever changes it can make every check pass. Until now, `keyturn watch` let any commit through that changes only workflows, because the agents' token cannot push one.

## Options considered

1. **Merge the default branch into the task branch.** The gate and the reviews rely on a range without merges ([ADR 0032](0032-gate-base-is-where-the-task-branch-left.md)), and a merge commit can carry a change of its own.
2. **Accept any commit on the default branch that changes only workflows.** Simple, but a weakened gate on the default branch would be noticed by neither `merge.py` nor `keyturn watch`: one token with too many permissions would be enough.
3. **Accept such a commit only when the maintainer vouched for it**, by its full SHA in `KEYTURN_VOUCHED`.

For how `merge.py` knows about the vouch:

- **From a passing `keyturn watch` on the tip**: no new permission, but the workflow that runs the watch is one of the files in question, and a commit that replaces it would pass its own check.
- **From the variable itself**, with the agents' token reading variables.

## Decision

Option 3, and `merge.py` reads the variable itself.

- `merge.py` merges a head that misses the default branch's tip only when every commit the default branch got since the task started has one parent, changes only files under `.github/workflows/`, and is listed in `KEYTURN_VOUCHED`; and when `KEYTURN_COMMIT` and `KEYTURN_START` are unchanged, since they move only between tasks. Any other move stops the task, as before.
- The gate's run must have been created after the default branch got its tip. A re-run keeps the workflow of the first run, so its creation counts, not its start.
- The merge commit's tree must be the head's, with the workflows of the tip it was merged on.
- `watch.py` holds the same conditions for each merged task, with the same code. It also needs a vouch for every commit that changes only workflows, whether or not a task runs.
- `merge.py <task> --moved` checks the first point alone. `deliver` runs it in the design step, so that a missing vouch is found there and not at the merge.
- The agents' token gets Variables: Read-only. It still cannot write a variable.

## Reasons

- A vouch is the maintainer saying "I looked at this commit", in a place the agents cannot write. It is already how their other commits pass.
- Asking for it between tasks too closes the same hole at its other end: a workflow weakened while no task runs would be every later task's check.
- Read access opens every repository variable to the agents, `KEYTURN_DOCUMENTS` and `KEYTURN_MAINTAINER` included. They hold SHAs, a time, and an account name, all visible elsewhere in the repository. What counts is that the agents cannot write them. Nothing secret belongs in a variable.

## Consequences

- The maintainer adds a SHA for every workflow change: also the commit that adds keyturn's workflows, and each move of `KEYTURN_COMMIT`. `github/README.md` gives the steps.
- A project moving to a keyturn with this decision moves `KEYTURN_START` to the tip as before, so its earlier workflow commits need no entry. The agents' token needs the new permission only when a workflow changes during a task; without it, `merge.py` refuses and says so.
- With branch protection, "Require branches to be up to date before merging" refuses such a merge. The rule stays, and the maintainer turns it off for that one merge.
- A commit that replaces `keyturn-watch.yml` can still silence the watch itself. `merge.py` finds it when it came during a task, and nothing does between tasks, except branch protection. The agents' token cannot push such a commit.
- That GitHub uses the changed workflow for the task's next run is to be tried on a real repository (`docs/trying-locally.md`).
