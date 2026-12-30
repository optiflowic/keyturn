# 0116. A state commit is pushed before the next role, stop, or script that needs `origin`, not right after it; `resume` leaves a newly recorded answer to that push

- Status: accepted; pushing a stop for a secret superseded by [0130](0130-the-gate-s-secret-scan-runs-betterleaks-over-every-commit-of-the-range.md)
- Date: 2026-12-28
- Supersedes: in [0041](0041-agents-push-task-branches-and-open-pull-requests.md), "`deliver` pushes the task branch after every state commit" (when it pushes); in [0044](0044-task-branch-and-pull-request-kept-in-step-with-origin.md), that `resume` pushes first whatever it finds, for the one case named below; in [0045](0045-deliver-posts-the-review-reports-on-the-pull-request.md), "after every state commit" (when `deliver` posts the reviews): after every push

## Context

`deliver` pushed the task branch after every state commit (ADR 0041), and `resume` pushed what only the local branch had before anything else (ADR 0044). Each push starts the gate's workflow and `keyturn watch`, and on a ready pull request each one is a full run of the gate, about 6 billed minutes; a run cut short by the next push is billed for the time it ran (#327, split from #202).

Many of those pushes come back to back. In the third end-to-end delivery, its 30 pushes were matched with the commits each carried. Six of them were followed by another push with no role run between them, at these places (the time between the two pushes in brackets):

1. the record of `spec` → the stop (34 seconds);
2. the record of the client's approval of the requirements → the resume and the record of the delivery's size (70 seconds);
3. the record of `review` → sending the work back (50 seconds);
4. the record of `qa` → the stop for the usage limit (39 seconds);
5. the record of `deliver` → the request for the acceptance and the stop (136 seconds, with the short `spec` run that sends the documents between them);
6. the record of the client's acceptance → the resume and the finish (59 seconds).

The 8 resume commits of that delivery were each pushed with the commit after them, never alone, so a rule that only combines a resume with what follows it saves nothing.

The limits, from #327 and the maintainer: no work in progress is kept off `origin` for longer than now (a session that ends still leaves on `origin` what another machine needs to resume), a role's commits and a stop's record are never only local while the task waits, the client is asked only after the gate passed in CI (ADR 0091), what "Date sent" in `approvals.md` records does not change, and no guard is weakened.

## Options considered

1. **Push a resume commit together with the commit after it.** Saves none of the 30 pushes: no resume commit was pushed alone.
2. **Push before the next role, stop, or script that needs `origin`, and combine what comes between; leave a resume commit alone to the push after the role, as now; and let `resume` leave a client's answer, recorded after a stop that reached `origin`, to that push.** Saves the six pushes above; the resume needs a check of what only the local branch has.
3. **Option 2 without the exception for a resume commit.** Each resume followed by a role gets a push of its own before the role, which it did not have before.
4. **Option 2 without the change to `resume`.** Places 2 and 6 stay as they are.

## Decision

Option 2.

- **When `deliver` pushes.** After a state commit, the task branch is pushed (with `task_branch.py push`, then `open`, then the posts of the reviews, as before) right before the next of these: running a role (a skill run in a context of its own or in a separate process, and the `deliver` step's context that writes the documents), the gate of the `deliver` step (which runs for minutes after the last role, so that the last role's commits are not kept off `origin` through it), stopping or waiting (after the stop's commit, as now, and also before a stop that records nothing because the tool refused a call that recording needs, when it lets the push run), or running a script that needs the commits on `origin` (`task_branch.py ready` and `close`, `merge.py` and `merge.py --gate`). When the next thing is another state commit with no role run between them, the two go in one push. Nothing is pushed in the middle of a step, as before.
- **A resume commit alone.** Right before a role, when the only commit that `origin` does not have is the resume commit (`chore(state): resume …`), it is not pushed: it goes with the next push, as it did before.
- **A `spec` run that sends the documents for acceptance** (item 1 of the `merge` step, and a send again of the same documents after a delivery that was not accepted) is not a role run for this rule. It writes only `approvals.md`, changes no code, and needs nothing on `origin`; what is not pushed yet (the record of the `deliver` step, or the decision card's answer and the resume commit) goes with the stop's push after it, and so does the request for the acceptance, which stays on `origin` while the task waits. Every set of documents sent has passed `merge.py --gate` before (ADR 0091): changed documents come back through the `deliver` step, which runs it before the `merge` step, and a send again sends documents that passed it already.
- **`resume` leaves a newly recorded answer to the next push** when both hold: the state file at the head of `task/<task>` on `origin` says `Status: stopped`, and every commit that only the local branch has leaves the state file as it is (`git diff --quiet refs/remotes/origin/task/<task> HEAD -- <the state file>`). Then the stop reached `origin`, and what only this branch has was committed after it (the client's answer, recorded with `spec` or `design`, or a person's commit), and the next push carries it with the resume commit. This applies only when there is something to push: with nothing, `resume` runs `open` and the posts as before, so that a post that failed is made again. `resume` still runs `task_branch.py open`, which starts no workflow when the pull request is already open, so that a pull request closed or merged while the task waited stops the task before any role runs, as before. Otherwise `resume` pushes first, as ADR 0044 says. It pushes first too when the fetch failed (its view of `origin` may be old), and it pushes before it stops or waits without recording the resume.

The count, for the third delivery: each of its 30 pushes was matched with the commits it carried, and the flow was replayed with this rule: a push only right before a role run, a stop or a wait, or a script that needs `origin`; consecutive state commits with no role run between them in one push; a lone resume commit not pushed before a role. The six places above lose one push each: 30 → 24. Without the exception for a resume commit (option 3), a push is added before each role at which the resume commit was the only commit not on `origin`: four of the 8 resumes were (the others went on to a state commit, at places 2 and 6, or to a role with other commits not yet pushed, such as a client's answer), so 24 + 4 = 28.

## Reasons

- The six pushes saved are all of a state commit followed within about two minutes by another state commit, with no role run (and so no work of a role) between them. The window in which a commit is only local grows by at most those two minutes, and only for state commits; a role's commits are pushed before the next role runs, as before, since they are recorded in the state commit after them.
- Every stop and every wait is still pushed with its record, so a task that waits is on `origin` as it was committed, and another machine resumes it from there.
- A client's answer was already only local from the time it was recorded until `resume` ran, since `spec` and `design` commit it and do not push. Leaving it to the next push makes that time longer by a minute or so; it does not leave behind work that a failed push or an ended session left, which is what ADR 0044 pushes first for. That work changes the state file (a stop that was not pushed, or a resume and a role that ran after it), so the state file's check tells the two apart: after a resume whose session ended in a role, `origin` still says `stopped`, but the local resume commit changed the state file, so `resume` pushes first.
- The `spec` run that sends the documents is the one role run in the six places. Pushing before it would save nothing for resuming (the record of `deliver` changes no code and CI has already passed on the documents), and would start a full run on a ready pull request for a change of the state file alone.
- After the acceptance, the record of the answer, the resume commit, and the finish go in one push, right before `merge.py`: the ready pull request gets one push after the client's answer, and `keyturn gate` and `keyturn conditions` run on that head, the one `merge.py` checks and merges.
- No guard changes: every check runs on every push as before, `merge.py` and `keyturn watch` still need their checks on the head that is merged, and the documents are sent only after `merge.py --gate` passed (ADR 0091).

## Consequences

- `deliver`'s "Pushing" (`skills/deliver/references/pushing.md`), its `SKILL.md`, `resume`'s item 4 of step 3 (`skills/resume/references/pushing-first.md`), and "Resuming Work" in `docs/design/resuming-work.md` change in #327.
- A session that ends between a state commit and the next push leaves that commit only local; `resume` pushes it first, as before, since it changes the state file.
- When the usage hook denies every call (the hard stop), nothing can be pushed: the last record and the role's commits before it stay only local until `resume` pushes them first, where before they were pushed with that record. In the leave case of `resume`, the description that `open` writes links to the documents at a commit that `origin` gets with the next push.
- When a push fails, the task stops as "Pushing" says, and `resume` pushes first, as before; how many commits the failed push held does not matter.
- The posts of `review` and `security-review` come after the push that carries the report, so after `review` they come with the push that sends the work back, about a minute later than before. A post that could not run, after a failed push or an ended session, is made by `resume` after its push, as before.
- The billed minutes are measured before and after in the next real delivery, as #202 does.
