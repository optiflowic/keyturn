# Running the gate on your commits

Part of the `qa` skill. Read it only when its `SKILL.md` says (step 8, after the commit). Steps, sections, rules, and inputs named here are those of `SKILL.md`, and paths are as `SKILL.md` gives them (a path that starts with `../` is relative to the folder of `SKILL.md`).

Then run the gate on your commits, as the gate after the next `implement` will run it on them (ADR 0064 in keyturn's `docs/adr/`):

1. Run `gate.sh --base <the tested commit> --head HEAD --evidence-task <task> --others qa:<commit> ...`, with the task's name (only with it does the gate allow your screenshots), with the tested commit from step 6 and one `--others qa:<commit>` for each of your commits since it, each with its full hash (`git rev-list <the tested commit>..HEAD`). It checks out the head in a clean worktree, so it sees only what is committed, and runs every check of every part (lint, format, the tests, and the others its stack profile names), your tests included. It runs for a while: let it finish.
2. **Exit 0**: go on with step 9.
3. **Exit 1**: read every `FAIL` line. A line marked `(QA's folders only)` (`FAIL <check> [<part>] (QA's folders only): ...`) is one whose check passes with QA's folders removed: it fails only because of something in them, but it can still be a test that fails because the deliverable does not meet its criterion (ADR 0065). These are yours to fix:
   - a finding located in QA's folders or in the report: a lint, format, vet, or type error in your test files, a suppression comment in one (the gate checks your commits for them as it checks the developer's), or a test file that does not compile;
   - a test of yours that passed in your run (step 6) but fails here: it relies on something the gate's checkout does not have ("Rely only on what the gate has", step 5).

   Fix them only by changing your tests, in QA's folders: write the test so that the finding goes away (for example, split a long test into smaller ones), never with a suppression comment, a change to a tool's configuration, or a weaker check. These are not yours: a test that fails in your run too and matches its criterion (it stays `fail`, step 6), a failure in a file outside QA's folders, and a drop in the test count that "Summary" explains (a removed criterion, or a test taken out because its design answer was withdrawn). Do not fix them; report them in step 9 with their `FAIL` lines.

   After a fix, run your tests again as in step 6, on the same tested commit: start again what item 6 stopped and they need (item 2), items 3 to 5, then item 6. Then write the report again when a result or a count changed, check as above, commit the fix alone (`test(qa): fix QA's tests for the gate`), and run the gate again as in item 1, with every commit of yours since the tested commit. Run it at most three times in all; when something of yours still fails after the third, stop fixing, and report it in step 9.
4. **Exit 2**: the gate could not run (for example, a tool is missing, or `parts` is not in `keyturn/config.json`). Do not try to fix the gate or install its tools: report what it printed in step 9.
