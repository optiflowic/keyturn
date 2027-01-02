<!--
Template: delivery report (client-facing). Filled in by the PM at delivery, from the gate logs, the test report, and the security and review findings.

- Write for a client who does not read code: no code, no unexplained jargon.
- Write in the client's language, unless the project uses English-only mode.
- Keep every ID (R-n, AC-n) exactly as it is, in every language.
- Report only what the records show. If something was not checked, say so under "What was not verified"; never write it as verified.
- Delete these comments, and every placeholder in <angle brackets>, when you fill in the template.
-->

# Delivery report: <name of what is being delivered>

Based on requirements version <n>. Test report: <link to test-report.md>. Acceptance guide: <link to acceptance-guide.md>.

## Summary

<!-- About three lines: what was delivered, whether every check passed, and the most important thing that was not verified or remains a risk. -->

<summary>

## What you need to do

<!-- Only what the client must do or decide now. Usually: do the acceptance check, and decide whether the remaining risks are acceptable. -->

> [!IMPORTANT]
> - <for example: read the test report, do the checks the acceptance guide asks of you (if any), read "Remaining risks", and accept the delivery or tell us what to change>

## What was delivered

<!--
One row per requirement in this delivery. Removed requirements are left out.
- Status is "delivered", "partly delivered", or "not delivered". Explain anything other than "delivered" in "Notes".
- "Covered by" lists the acceptance criteria that cover the requirement. Whether each one was tested is in "What was verified" and "What was not verified".
-->

| Requirement | Status | Covered by | Notes |
|---|---|---|---|
| R-<n>: <short title> | <delivered \| partly delivered \| not delivered> | AC-<n> | <notes> |

## What was verified

<!--
One row per kind of check that ran. Use these rows, and add others only if they ran.
Name who did each check in plain words, as in the rows below, not with internal role names:
- Automated checks (the gate): the mechanical checks (tests, lint, formatting, and, where the stack profile has them, scans for known vulnerability patterns, vulnerable dependencies, and leaked secrets).
  The dependency scan covers every component in the lock file, including the ones the chosen components pull in; say so in its result.
- Independent tester (QA): tests written from the requirements only, never from the code.
- Security reviewer: a review from an attacker's point of view, against the threat model.
- Code reviewer: design fit, readability, and conventions.
"How" says, in plain language, how the check was done. "Result" says what passed and what was found and fixed. "Details" links to the internal record.
-->

| Check | Done by | How | Result | Details |
|---|---|---|---|---|
| <what was checked> | Automated checks | <for example: ran the automated tests, the code style checks, and a scan for leaked passwords> | <result> | <link to the gate log> |
| Behavior matches the requirements | Independent tester | <for example: automated tests written from the requirements only, one or more per acceptance criterion, using the screens in a web browser as a person does> | <for example: all 9 acceptance criteria pass> | <link to the client's test report (test-report.md), and to QA's detailed report> |
| Security issues tools cannot find | Security reviewer | <for example: tried to reach another user's data and checked every threat in the threat model> | <result> | <link to the security findings> |
| The code follows the design and is easy to maintain | Code reviewer | <for example: read the changes against the design and the coding conventions> | <result> | <link to the review findings> |

## Criteria not met in this delivery

<!--
Each acceptance criterion that a line in the state file's "History" accepts as not met for one case, by the maintainer's decision, in effect at delivery (ADR 0101 in keyturn's `docs/adr/`), or "None."
- One item per criterion and case: the criterion, the case that is not met, and what the deliverable did in that case when it was last checked, at which commit, and that it was not checked again since (the delivery may have changed it), in plain words, in the document language. Never the maintainer's reasons in internal terms.
- The acceptance guide asks the client about each of them first ("What you need to do").
-->

- <AC-<n>: <short title>: in <the case>, <what it did when last checked>, checked at `<short commit>`; not checked again since>

## What was not verified

<!--
Everything that was not checked, and why: checks the stack profile cannot run, a stack without a profile (gate coverage is limited),
acceptance criteria QA could not test, threats without a verified mitigation, and checks that only the client can do by hand.
Every acceptance criterion of a Must requirement that the test report marks "partly tested" is listed here, with the part that was not tested.
While the gate has no dependency scan, list the components the chosen ones pull in (the indirect dependencies) here: nothing has checked them.
When the repository has no branch protection, say so in plain words: a change put on the main version of the code
without going through keyturn's checks is noticed afterwards and reported to the maintainer, not blocked.
When it could not be checked whether the repository has branch protection, say that it could not be checked,
and that the same then holds.
Name, in plain words, each part of the work done inside the AI tool's own session (for example, the programmer and the independent tester),
and say that its independence is not guaranteed: the tool may have given it what the maintainer said to that session.
The checks made in separate processes did not get those messages, but the session chose the commits they read and wrote the documents they judge the change against: say so too.
When the agents' sandbox was checked, say what it does not stop: quote the AI tool's own sentence that it is not a security boundary, say that the tool's file operations and hooks ran outside it,
list the internet hosts the agents' commands could reach, and say plainly when an exception was made for the project (Docker opened to the agents' commands, or the browsers the tests drove run outside it, in a sandbox of their own).
For each `environment note:` line of that check, say in plain words what it means for the client: a development tool a person installed, whose origin and contents nothing checked, only the version it reports;
or a tool or an internet host the maintainer approved although a check could not confirm it (for example, its maker publishes no fingerprint to compare it with, or only its name could be checked), with which check. Name no hash, and a host only by the name the check prints.
When it was not checked, say that the agents ran without a checked sandbox. Either way, say that the records do not show which sessions were checked.
Never leave this section empty: if everything listed in the stack profile ran, say what the profile itself cannot check.
-->

- <what was not verified>: <why>

## Remaining risks

<!--
Problems that are known but not fixed, and risks that follow from "What was not verified".
For each: what could happen, how likely and how serious it is in plain words, and what the client can do about it.
List every risk the client accepted on a decision card (the "Remaining risk" of a threat in the threat model), in every delivery report while the threat is in the threat model,
with the card and the date it was accepted, so the client can change their mind.
Leave the section with "None known." only when there is nothing to report.
-->

- <risk>: <what could happen>. <what you can do>
- <risk you accepted>: <what could happen>. You accepted this risk on <YYYY-MM-DD> ([decision card <n>](<link>)). <what you can do if you change your mind>

## Guardrails triggered

<!--
Every safety guardrail that stopped or flagged something during the task, and how it was resolved:
for example, a change outside the approved scope, an attempt to weaken a check, the rework limit, a budget limit, or a usage limit, and whether the maintainer decided to go on before its reset.
Also every point the design left open that was answered after the work started, without changing the design (`keyturn/internal/design-answers.md`, ADR 0058 in keyturn's `docs/adr/`): what was left open, in plain words, who asked (the programmer or the tester), and who answered it (the architect or the maintainer). Also every threat whose rating the architect raised or kept with a reason, by the maintainer's decision, after the security check found it too low (ADR 0060): the threat, in plain words, and the rating; for a raised one, that the threat model in this delivery still shows the earlier rating, and that the next design writes it in. Also every answer the maintainer had withdrawn (ADR 0062): what it was for, in plain words, why it was withdrawn, what took its place, and the criteria left not tested because of it.
Leave the section with "None." when nothing was triggered.
-->

- <what was triggered>: <how it was resolved>

## Models and tools used

<!-- The AI models and tool versions used, so the delivery can be traced and repeated. -->

| Used for | Model or tool | Version |
|---|---|---|
| <role or check> | <name> | <version> |
