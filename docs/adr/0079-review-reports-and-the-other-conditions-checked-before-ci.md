# 0079. The review reports' form, and every merge condition but the acceptance, are checked before CI, with the conditions' own code

- Status: accepted
- Date: 2026-11-30

## Context

Found in the end-to-end rehearsal (delivery-3, #229). On a rerun, the security role wrote its "Reviewed change" line with an explanation after the range, on the same line. `gates/conditions.py` reads the line only when nothing follows the range, so the merge conditions counted no range, and could never hold. `github/scripts/post_findings.py` read the same line with its own copy of the expression, without the end of the line, so it accepted the line, and posting the reviews showed nothing wrong.

Nothing found it before the last CI run, after the client had accepted:

- The review roles, and `deliver` after their steps, did not check the reports' lines. The gate, which `deliver` runs locally in every round, does not run the merge conditions.
- "keyturn conditions" runs only in CI, where it is expected to fail most of the time it runs: on a draft on purpose, and after the pull request is ready until the client's acceptance is recorded. A failure for another reason was read as "waiting for the client".
- By then, the documents had gone to the client and the client had accepted them, and only the security role may change its report.

It is the same shape as #228 ([ADR 0078](0078-commit-roles-from-the-repository-and-checked-before-the-push.md)): a role's record checked only in CI, at the end of the task. What constrains the answer: the conditions stay the merge's machine check ([ADR 0042](0042-pm-merges-on-machine-checked-conditions.md), [ADR 0046](0046-acceptance-record-conditions-check-and-merge-script.md)); a rule must not be written twice, since two readers drift apart; and a problem should be found where the role that made it can still fix it.

## Options considered

1. **Accept text after the range in the conditions.** Fixes this line, but the reports' form would still be checked nowhere before CI, and the next drift (a status word, a severity) would be found at the same late point.
2. **A separate format checker for the reports, in the review skills.** Catches the problem early, but writes the rule a second time, next to the conditions' and `post_findings.py`'s.
3. **The conditions' own code, run earlier.** `conditions.py` gets a report check (`--report <path>`) that reads one report in the working tree as the findings conditions do, without the repository, and a mode that checks every condition but the acceptance (`--before-acceptance`). `post_findings.py` reads the range with the same function.

## Decision

Option 3.

- `conditions.sh --report <path>` checks the form of `keyturn/internal/review.md` or `keyturn/internal/security-review.md` (told apart by the file's name): exactly one "Reviewed change" line of the form `<base>..<head>`, with nothing after the range; a "Findings" section the conditions can read; each finding's severity and status one of the fixed words; and no acceptance the report may never make (a security finding, or one that is not medium). It prints `ok` or each problem. An open finding is not a problem of form. The merge conditions use the same function, so the rule is written once.
- `security-review` and `review` run it before they commit their report, and fix the report until it prints `ok`. The two skills say that nothing may follow the range on that line. `deliver` runs it again when it records those steps, and stops for the maintainer when it does not print `ok`, while the step can still be run again.
- `post_findings.py` reads the range through the conditions' function: a report the conditions refuse gets no line comment, and its post says that its range was not read.
- `conditions.sh --before-acceptance` checks both reports' findings and the documents (the documents commit is `deliver`'s and the one the state file records, and every commit after it is `merge`'s or `deliver`'s, changing only what they may), says that the acceptance was not checked, and exits 0 when those hold. With `--base` and `--others`, it takes the base and the other roles' commits as given, as `deliver` runs the gate, instead of finding them as in CI. The full check prints the documents on a line of their own (`documents`), apart from `acceptance`.
- `deliver` runs `--before-acceptance` locally after it records the documents commit, before it pushes it, opens the pull request's description, and marks it ready, and stops for the maintainer when it fails. A condition that could never hold is then found before the client reads the documents.
- The way out of that stop is in the same change. Since nothing has been sent for acceptance yet, the maintainer may decide, through `resume`, that `security-review`, `review`, both, or neither run again, and the documents are written again. `deliver` sets those steps and its own back without adding to `Rework`, gives each rerun role the conditions' reasons for its report, and then writes the documents again from its first item, so that the new delivery report lists the stop, why, and what was run again under "Guardrails triggered". A finding a rerun leaves open sends the work back as in any round. Without that decision, a resume runs the same check again.

How CI shows the conditions other than the acceptance apart from the acceptance changes the workflow template, which a person copies into each project; it is an enhancement after the MVP (#233): two steps in the conditions job, the conditions other than the acceptance first, under the same check name.

## Reasons

- One reader of the reports' form: the conditions, the report check, and the post cannot disagree on a line again.
- The role that wrote the report finds the problem before its commit, when it can fix it at no cost; `deliver`'s check is a second line, before the step is taken in.
- The check before the acceptance finds what would fail in CI before the documents go out, so the client never accepts a delivery that cannot be merged for a reason of keyturn's own records.
- Taking the roles' commits as given, as for the gate, needs neither the default branch's ref nor the repository variable that vouches for a redo of the documents ([ADR 0057](0057-documents-redone-before-implement-vouched-by-the-maintainer.md)), which the agents cannot read; CI still finds them itself.

## Consequences

- `gates/conditions.py` has the report check, the mode before the acceptance, and the given base and commits, with tests; its output has a `documents` line. `github/scripts/post_findings.py` imports it from `gates/`.
- `skills/security-review/SKILL.md`, `skills/review/SKILL.md`, and `skills/deliver/SKILL.md` run the checks; the review template says that nothing follows the range. `skills/resume/SKILL.md` takes the new decision, and `skills/deliver/references/rerun-before-acceptance.md` carries it out.
- The report check reads one file and no repository, so it does not check that the range ends at the developer's last commit, or that a card that accepts a finding is answered: the conditions do, at `deliver`'s check before the acceptance and in CI.
- A task already stuck in `merge` for its report's form is not unstuck by this: the procedure has no step that lets the role rewrite its report after the documents commit. Such a task needs a maintainer's decision. A task that `deliver`'s check before the acceptance stops does not have that problem: the rerun above comes before the acceptance is sent.
