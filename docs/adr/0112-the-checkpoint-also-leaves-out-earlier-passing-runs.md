# 0112. The maintainer's checkpoint also leaves out the passing runs that started before it, and may not be in the future

- Status: accepted
- Date: 2026-12-27
- Supersedes: in [0048](0048-default-branch-guarded-in-three-layers.md), only "the checkpoint moves only where the activity is read from" ("Recovering after a failed run")

## Context

`keyturn watch` ([ADR 0048](0048-default-branch-guarded-in-three-layers.md), layer 2) fails when the default branch's tip that the newest earlier passing run checked is no longer an ancestor of the tip: the branch was reset or rewritten. Failed runs never become passing runs, so after a reset that passing run stays the newest one for as long as its record is kept.

ADR 0048's recovery has the maintainer put the branch right and set `KEYTURN_CHECKED_UNTIL` past what they looked at, and says that "the checkpoint moves only where the activity is read from". So after a reset, the very one that `github/README.md` names as a way to put a failure right, the checkpoint cannot clear the ancestor check, every later run fails, and no task can merge (#318). In the third end-to-end run, the maintainer got past it only by deleting the passing runs on the old tip by hand, a step no document has, and one that removes a record.

## Options considered

1. **Document deleting the passing runs on the old tip**: no code change, but the maintainer deletes records of what was checked, needs a permission to delete runs, and must find every such run.
2. **The checkpoint also leaves out the passing runs that started before it**: the same variable the maintainer already sets, which the agents' token cannot change. Everything after it is still checked: the activity, read from the checkpoint, lists any later force push or reset, and the next passing run that starts after it is required to stay an ancestor again.
3. **A new variable that names the passing runs, or the old tips, to leave out**: precise, but one more setting to get right, for the same effect as option 2.

## Decision

Option 2, replacing in ADR 0048 only the sentence "the checkpoint moves only where the activity is read from":

- `KEYTURN_CHECKED_UNTIL` moves where the activity is read from, and leaves out of the ancestor check every passing run that started before it, not only the newest one. The newest passing run on the default branch that started at or after it is the one whose tip must still be an ancestor of the tip.
- It still never changes which commits are checked: every commit on the default branch after the starting commit is checked in full on every run.
- A `KEYTURN_CHECKED_UNTIL` in the future fails the run as a setting error, as one that is not an ISO 8601 time does: it would skip the activity, and leave out the passing runs, until then, so a typing error would turn checks off.
- `github/README.md`'s "Recovering after a failed run" says so in its step 3.

## Reasons

- The maintainer who sets the checkpoint has looked at everything before it, the reset included: that is what the variable already means. Requiring a tip they chose to remove helps nothing.
- Nothing an agent can do moves the checkpoint: the agents' token cannot change repository variables, a passing run on a task branch is not a run of the default branch, and a task's state file is not read by the watch.
- What happens after the checkpoint is found as before, by the activity and by the next passing run, so the guard is as strong as it was for everything the maintainer did not look at.
- Between the checkpoint and the first passing run after it, no passing run is required: the activity, read from the checkpoint with the usual hour of overlap, still lists any reset in that time, and step 4 of the recovery (a run started by hand that must pass) makes that first passing run at once.
- Refusing a time in the future keeps a mistyped year from turning off the activity and the ancestor check for that long.

## Consequences

- `github/scripts/watch.py` leaves out the passing runs that started before `KEYTURN_CHECKED_UNTIL`, and refuses one in the future; its tests show the recovery after a rewrite, that a later reset and a passing run after the checkpoint on a removed tip are still found, that a run on a task branch hides nothing, and that a commit pushed without a pull request is still found.
- `github/README.md` describes the check and the recovery this way. Projects get it when they move `KEYTURN_COMMIT` to a keyturn commit with this change.
