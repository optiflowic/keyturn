# After the design: the summary, the repositories, and the gate's workflow

Part of the `deliver` skill. Read it when its `SKILL.md` says (the `design` step, and before `conventions`). Steps, sections, and rules named here are those of `SKILL.md`.

## The summary sent for information

When nothing waits for the client, and `design` reports the summary's status as `not yet sent (for information)` (ADR 0077): then, if the newest resume line of "History" about the summary of that version has `(design summary of requirements version <the version in Requirements version> sent to the client, by the maintainer's decision`, and the summary is the one they decided on (`git diff --quiet <the commit that line resumed from> HEAD -- keyturn/client/design-summary.md` exits 0), have `design` record it (its step 9) with that line's time; if such a line, with the same check, has `(design summary of requirements version <that version> not sent, by the maintainer's decision` instead, leave the status, and record the step as done with `summary not sent, by the maintainer's decision` in "Notes". Otherwise tell the person to send the design summary (in English-only mode, its translation) to the client, with what changed in it from `design`'s report, and ask whether it reached them; the client is asked nothing. When they say in this session that it did, have `design` record it with the current time. Once it is recorded, record the step as done, with `summary sent for information <time>, by the maintainer` in "Notes". Without their word, keep the row `in progress`, with the commit of its outputs, add nothing to "Open questions", and stop: waiting for the maintainer, with `Can continue: when the maintainer decides: the design summary of requirements version <v> reached the client (sent for information)`. A rerun that leaves the summary `sent for information on <date>` or `agreed` needs no new word.

## Several repositories

`deliver` runs a task in one repository, so a design for several cannot be built by it yet (ADR 0094). When `design` reports that the design needs several repositories, stop right after its commit, before anything goes to the client: keep the `design` row `in progress`, with the commit, and wait for the maintainer, with `Can continue: when the maintainer decides: the design needs several repositories, which deliver cannot run yet`. Tell the person the reasons `design` gave, and the two ways on:

- **One repository**: they resume the task with that decision. The `design` step runs again: give `design` the decision from the newest resume line with `(one repository, by the maintainer's decision: <why>)`.
- **Several**: this task cannot go on; it stays stopped, until a person sets it aside as step 1 says.

## The gate's workflow

The design says in "The gate's workflow" whether the project's `.github/workflows/keyturn-gate.yml` runs what the design decided (ADR 0092). Do this last in the `design` step, after every stop its entry names (the client's answers, and the summary that has to reach them), and before the step is recorded as done; "Before `conventions`" below does part of it again.

1. Run `git fetch origin`, then `merge.py <task> --moved`. Exit 0: go on. Exit 1: the default branch got a commit the task cannot be merged on: stop, with the script's message in `Can continue: when the maintainer decides: <the message, in one line>`. When the message says that `KEYTURN_VOUCHED` does not list a commit, or could not be read, tell the person to put that right (steps 3 and 4 below) and resume. When it says that `KEYTURN_COMMIT` or `KEYTURN_START` changed, they can put the values back in another commit, vouched for too. On any other message, the commit stays on the default branch, so this task could never be merged: tell them that now, and that they can set the task aside and start it again. Exit 2: stop the same way.
2. Read "The gate's workflow" in `keyturn/internal/design.md`.
   - `Change needed: none`, and the blob on its "Compared with" line is what `git rev-parse <default branch>:.github/workflows/keyturn-gate.yml` prints: go on.
   - The blob is another one, there is no such section (a design from before it), it still has the template's text, or it says `not known`: the workflow was not compared as it is now. Run `design` again, once, for the comparison (its row `in progress`); when it still does not match, stop, waiting for the maintainer, and say so.
   - The default branch has no such workflow (`git rev-parse` prints no blob): stop the same way. Adding it brings a `KEYTURN_COMMIT`, which moves only between tasks, so this task cannot be merged: the person does the one-time setup of keyturn's `github/README.md`, sets the task aside, and starts it again.
   - `Change needed: yes`: stop in `design`, its row `in progress`, waiting for the maintainer, with `Can continue: when the maintainer decides: the gate's workflow needs the change that "The gate's workflow" in keyturn/internal/design.md gives`. Show the person the change, and tell them what to do, as "Changing the workflow during a task" in keyturn's `github/README.md` says:
     1. **Read the change before using it.** An agent wrote it, and the workflow is the check of the agents' work: it may set up tools, versions, and services, and nothing that makes the check weaker.
     2. From a terminal of their own, commit it on the default branch, in a commit that changes nothing outside `.github/workflows/`, leaving `KEYTURN_COMMIT` and `KEYTURN_START` as they are, and push it with the SSH URL (the agents' token cannot).
     3. Add that commit's full SHA to the repository variable `KEYTURN_VOUCHED`, keeping its other entries. Without it, the commit counts as one nobody looked at: `keyturn watch` fails, and the task is not merged (ADR 0093).
     4. Check that the agents' token has Variables: Read-only, start `keyturn watch` by hand, check that it passes, and close the issue a run before the entry opened.
     5. Resume the task. No decision is recorded: `design` compares the workflow again, and item 1 checks the entry, so their word alone does not carry the task on.

     Or the maintainer may rather change the design (ADR 0102): they resume the task with that decision, and the workflow stays as it is. Tell the person this way too, with the rows that differ.

### When the design changes instead of the workflow

The decision is the newest resume line of "History" with `(design changed instead of the gate's workflow, by the maintainer's decision: <what, and why>)`; a newer one replaces an earlier one, so the maintainer repeats in it what still applies. It is **unused** while no commit that "Commits" lists as `design`'s is in `git rev-list <the commit that line resumed from>..HEAD`. The `design` step gives an unused decision to `design`, word for word, on its run (its entry, "Give it"), and to no other role; `design` commits on every run with it, also when it does not follow it, so the decision is used once.

After that run, check what `design` reports, as the `design` step's entry says: what waits for the client stops the task there (a changed decision the client must agree to is sent again, also when they agreed to the earlier one), and after that, item 2 above compares again. When `design` reports that it did not follow the decision (it would break an approved requirement, a mitigation, or a rule), the workflow still differs: stop as for `Change needed: yes`, and tell the person why `design` did not follow it.

### Before `conventions`

Run `git fetch origin`, and do item 2 again: the workflow may have changed since the comparison. When it has to be compared again, set the `design` row back to `in progress` (keeping its commit and notes) and `Current step: design` in a state commit first (`chore(state): compare the design of <task> with the workflow again`), and then finish that step as above. Nothing else of the design changes, so the client is asked nothing again, unless the maintainer then decides that the design changes instead: that stop is in `design` too, so `resume` can record it, and the documents are not fixed until `implement` starts (ADR 0102).
