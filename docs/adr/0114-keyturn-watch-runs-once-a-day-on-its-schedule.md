# 0114. keyturn watch runs once a day on its schedule

- Status: accepted
- Date: 2026-12-27

## Context

`keyturn watch` ([ADR 0048](0048-default-branch-guarded-in-three-layers.md), layer 2) runs on every push to the default branch and to `task/**`, on the deletion of a branch, when a person starts it, and on a schedule "at least daily". The template's schedule ran it every six hours: four runs a day on every project, task or no task, about 120 billed minutes a month (#202, part 6).

The schedule matters only for what no other trigger finds: a push that skipped workflows (`[skip ci]` and the like). A force push, a deletion, and every push that runs workflows start a run at once.

## Options considered

1. **Keep every six hours**: a skipped push is found within six hours.
2. **Once a day**: what ADR 0048 asks for, three runs a day fewer; a skipped push is found within a day.

## Decision

Option 2: the template's schedule runs `keyturn watch` once a day (`cron: '23 4 * * *'`). The other triggers stay as they are.

## Reasons

- A later find does not let a task merge on top of what it would find. `merge.py` merges only when the newest run of `keyturn watch` on the default branch's tip, among those that started at or after the last push to the default branch in the repository's activity, passed (`watch_state` in `github/scripts/merge.py`). A push that skipped workflows starts no run, so until the scheduled run, or one the maintainer starts by hand, there is no such run and `merge.py` waits (`pending`); when that run finds the commit, it fails, and `merge.py` refuses. The same holds on the task's head: `merge.py` needs a passing run on the head itself (ADR 0050), which a push that skipped workflows does not start.
- What waits longer is only the issue that tells the maintainer, and the next merge, which the maintainer can release at once by starting the run by hand, as `merge.py`'s message says.
- About 90 billed minutes a month less on every project.

## Consequences

- `github/workflows/keyturn-watch.yml` and `github/README.md` say once a day.
- A test checks that the schedule has one daily run.
