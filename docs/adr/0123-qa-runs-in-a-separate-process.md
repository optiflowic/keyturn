# 0123. QA runs in a separate process, given only what a script reads from the records

- Status: accepted
- Date: 2026-12-28
- Replaces part of: [0108](0108-reviews-and-back-translations-run-in-a-separate-process.md) (that `qa` stays in a subagent until #312 decides); [0101](0101-accepted-fails-and-requests-in-history.md) (for `qa`, that a request or a withdrawal is given only to the first run after it, also when that run does not count)
- Relates to: [0035](0035-subagent-tools-and-models.md), [0064](0064-qa-runs-the-gate-on-its-tests-and-fixes-them.md), [0065](0065-gate-marks-failures-only-in-qa-s-folders.md), [0078](0078-commit-roles-from-the-repository-and-checked-before-the-push.md), [0091](0091-ci-gate-passes-before-the-acceptance.md), [0118](0118-the-maintainer-can-send-the-work-back-after-the-gate-gives-other-lines-in-qa.md)

## Context

[ADR 0108](0108-reviews-and-back-translations-run-in-a-separate-process.md) moved `review`, `security-review`, and the back-translations to a separate process, started by `adapters/claude/scripts/run_role.py`, because Claude Code copies the user's messages to the orchestrating session into every subagent it starts in auto and plan mode (#286). The other roles stayed in subagents until #312 decides. `qa` writes its tests from the specification only ("Separate the 'what' from the 'who'"), so a maintainer's message about the implementation could reach the tester.

The maintainer decided (#312) that `qa` moves first, alone. `implement` is decided after the next real delivery; `spec`, `design`, `conventions`, and the documents' context stay as they are. Three conditions came with the decision:

1. What QA is given holds no free text the caller writes, as for the reviews. The acceptances and requests come from the committed state file, the gate's lines from the gate's own result, and the range and the commits as hashes.
2. A run that does not count (a denied call, a time limit, an abnormal end) has a defined effect on the commits QA already made and on its uncommitted changes, and a rerun never reads the earlier run's partial result as a pass.
3. The cleanup stops the Docker containers QA started too, not only its process groups, and never another project's containers or processes.

The rule that one denied call makes a run not count stays, for now; the next real delivery shows how often it stops QA.

## Options considered

1. **`qa` as a role of `run_role.py`, its prompt written by the script from the records** (the state file at `HEAD`, the gate's log, and `merge.py`'s findings), with `deliver` giving only hashes, the task's name, and which records to fetch.
2. **`qa` as a role of `run_role.py`, with `deliver` writing its prompt as it does for the subagent.** Less to build, but the caller's words would reach QA, which is what the separate process is for.
3. **Keep `qa` in a subagent until Claude Code stops copying the messages.** Nothing changes, but QA keeps reading what the maintainer said to the session.

## Decision

Option 1, by the maintainer's decision.

- **How it starts.** `run_role.py qa --task <task> --base <base> [--other <role>:<commit> ...] [--gate <commit>] [--fixing [--ci-run <run>]]`, run from the task branch with a clean working tree. QA tests `HEAD`. It runs with the `keyturn:qa` subagent definition's tools, model, and instructions, and its skill, for up to 3 hours. Every other rule of ADR 0108 applies: no GitHub token, the person's permission rules, auto mode with no prompt that waits, the usage recorded, one run per repository at a time.
- **What it is given**, written by the script:
  - the task's name, the tested commit, the base, and that the task covers every requirement that is not removed;
  - from the state file at `HEAD`: every acceptance in effect (no withdrawal after it), and the withdrawals and the requests for `qa` recorded after the newest commit listed as `qa` of a run that counted, as their History lines read (ADR 0101); and, with `--fixing`, the newest line of the maintainer's decision that QA fixes its tests;
  - with `--gate <commit>`: the `FAIL` lines of the gate, which the script runs itself on `<base>..<commit>` with the `--other` commits, built from the gate's own log. In the `qa` step it gives only lines marked `(QA's folders only)`. It exits 3 instead of starting QA when the gate gives other lines (`run_role: gate: other lines: ...`), or cannot run (`run_role: gate: cannot run: ...`). With `--fixing`, it gives every `FAIL` line, and exits 3 when the gate passes (`run_role: gate: passes`);
  - with `--ci-run <run>`: everything `merge.py <task> --findings <run>` prints from its first `FAIL` or `setup error:` line. When the log has no line of the gate (a time limit, a log that is gone), QA gets the maintainer's decision alone, whose words take the lines' place as [ADR 0091](0091-ci-gate-passes-before-the-acceptance.md)'s procedure says. When the run is not the task's or its gate job did not fail, it exits 3 (`run_role: CI findings: none: ...`).
  - Only on the task branch `task/<task>`, with `--gate` an ancestor of `HEAD`. The script names on stderr the `FAIL` checks it gives QA, so that what QA was told to fix is in the session's record.
  - Each record goes in a tagged block that it cannot close. A History line counts only when the decision is the first parenthesis of a resume line, as `resume` writes it, so a line that quotes another decision is not read as it. Nothing else reaches QA: no `--head`, no prompt, and no text of the caller's.
  - What this does not change: `deliver` writes the state file, so a History line is the maintainer's decision as `resume` recorded it, not text the maintainer typed into QA's prompt. And the gate's and CI's lines hold names the developer chose (files, tests, lint messages): with `--fixing`, every `FAIL` line reaches QA, cut at 500 characters and 200 lines, with `</` escaped.
- **A run that does not count** (exit 1). Its commits are listed as `qa` in "Commits", once `deliver` has checked that each changes only what QA may write; otherwise the task stops for the maintainer. They are listed so that the gate does not take them for the developer's. Its uncommitted changes are discarded only when "Interrupted outputs" allows it (`qa` is the current step, and they are QA's alone); otherwise the task stops for the maintainer with them named. The `qa` row stays `in progress`, with `run not counted: <the full hashes of its commits>` added to its "Notes", and the task stops for the maintainer. None of that run's results ever counts. The script reads that mark from every version of the state file since the base, so a later edit of the row (a send-back, ADR 0118) does not drop it, and names those commits on stderr (`run_role: runs that did not count: ...`). On the next run, the script tells QA that an earlier run did not count, names its commits, and says that QA runs every test again and writes the report anew; it gives the requests and withdrawals again, counted from the newest `qa` commit before that run's. It also says so whenever the newest commit that changed the test report is not listed as `qa`'s. After a run that counts, in each of the three places that run `qa`, the newest commit that changes the test report must be one of that run's, or one listed as `qa` that no `run not counted:` names; otherwise `deliver` stops for the maintainer. The row's "Notes" are then written anew, without the mark.
- **Cleanup.** As for the reviews, every process group the process started is stopped when it ends, however it ends, and so is the gate the script runs before it. With Docker on `PATH`, the script also lists the running containers before the run. Afterwards, it stops each container that began to run during the run (compose may start one again that an earlier run left stopped) that compose started in this repository (its `com.docker.compose.project.working_dir` label is inside it) or that mounts a path inside it. A new container that is not tied to the repository is named on stderr (`run_role: left running: ...`) and never stopped: another project may have started it. `deliver` copies that line, and any container that could not be listed or stopped, into the `qa` row's "Notes" and the delivery report.
- **`deliver`** starts `qa` this way in the `qa` step, in "QA fixing its tests", and in the run of `qa` for an acceptance. It no longer runs the gate itself to find QA's lines, and it maps the script's exit 3 lines to the stops it already has. The step's "Notes" say `separate process`, so the delivery report no longer names QA among the roles that ran in a subagent.

## Reasons

- QA's independence is principle 4. With the subagent, it rested on what the orchestrating session chose to write. Now it rests on what the script reads from committed records and the gate.
- The gate's lines come from the gate's own log, not from text a session copied. Running the gate inside the script costs one run of it, but `deliver` no longer runs it for the same purpose.
- Listing a run's commits as `qa` keeps the gate's commit-by-commit checks right. Telling the next run that none of its results counts keeps a partial report from becoming a pass.
- A container is tied to the repository only by evidence Docker records (the compose label, a mount), so the cleanup cannot stop another project's container. A test container started some other way (for example, by testcontainers) is stopped by its own reaper once the test process's group is stopped.

## Consequences

- `run_role.py` gets the `qa` role, its inputs, exit 3, and the container cleanup, with tests. `deliver`'s `step-qa.md`, `a-role-in-a-separate-process.md`, `qa-fixing-its-tests.md`, and `accepted-fails-and-requests.md` change. The code-word trial in `docs/trying-locally.md` covers `qa`.
- A run of QA that a denied call stops costs the time it ran, and stops the task until the maintainer resumes it. The next real delivery shows how often that happens; the rule may change then.
- A container started during the run that neither compose in the repository nor a mount ties to it is left running and named: a plain `docker run` of a test database, for example, testcontainers' reaper, and a container QA's own run of the gate starts. A container the gate that the script runs before QA starts is already running when the list is taken, and is neither stopped nor named. A container someone else starts in the repository while QA runs is stopped too. Networks and volumes stay, and a script killed with SIGKILL stops no container.
- `implement`, `spec`, `design`, `conventions`, and the documents' context still run in a subagent, and the delivery report names them.
