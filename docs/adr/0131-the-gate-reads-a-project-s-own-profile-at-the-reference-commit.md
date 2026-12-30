# 0131. The gate reads a project's own profile at the reference commit, keeps its base checks for every stack, and is tested with a profile that names no language

- Status: accepted
- Date: 2026-12-30
- Supersedes: in [0028](0028-gate-interface.md), that `keyturn/config.json` is read at the head (for every part, whatever its profile), where a profile is read (`profiles/<name>/profile.json` under `--profiles`, for every part), and that a profile's commands are reviewed in keyturn's own pull requests; in [0037](0037-gate-records-tool-versions.md) and [0040](0040-profile-tools-at-conventions-versions.md), which profile the `versions` and `pinned` fields are read from (for a project's profile: the one at the reference commit); in [0029](0029-role-commits-passed-as-arguments.md), [0032](0032-gate-base-is-where-the-task-branch-left.md), and [0039](0039-conventions-writes-gitignore.md), what a `conventions` commit may change (also `keyturn/internal/profiles/**`)

## Context

By the maintainer's decision, every project gets its own profile, kept in `keyturn/internal/profiles/<name>/` and named by `parts` in `keyturn/config.json` ([ADR 0127](0127-every-project-gets-its-own-profile-and-conventions.md)). `conventions` writes and grows it ([ADR 0128](0128-conventions-researched-from-primary-sources-and-grown.md)). Today the gate reads only keyturn's own profiles, from `--profiles` (keyturn's `profiles/` by default), and `keyturn/config.json` at the head ([ADR 0028](0028-gate-interface.md)). Left to this decision (#132): how the gate finds and reads a project's profile, what stays in the gate for every stack, and how the gate is tested without naming a language.

What constrains it:

- A profile says what judges the developer. The developer must not be able to change it, or pick which one is read ("Guardrails" 1).
- In the first delivery, `conventions` writes the profile inside the task's range, so the base has none.
- `go` and `react-spa` must behave exactly as before until they leave keyturn (#356), and a project that uses one must be able to move it into the project (#355).
- A profile's commands must not hand the check to a script the project defines, which the developer could change (ADR 0028). Many such forms depend on the language, and keyturn names none (ADR 0127).

## Options considered

The maintainer chose among these for each question (#132).

1. **Which profile a name in `parts` is.**
   - a. The project's `keyturn/internal/profiles/<name>/` when it is there, and keyturn's `profiles/<name>/` otherwise (until #356). Both there is a setup error.
   - b. A `source` field (`project` or `keyturn`) on each part.
   - c. A mark on the name, such as `project:web`.
2. **The commit it is read at.**
   - a. The reference commit: the newest commit named as `conventions`' in `--others`, or the base when there is none, as for the tools' versions (ADR 0040). `parts` in `keyturn/config.json` is read at the same commit.
   - b. Always the base.
   - c. The documents' commit (the newest `spec`, `design`, or `conventions` commit, [ADR 0032](0032-gate-base-is-where-the-task-branch-left.md)).
3. **The checks that also run at the base** (such as `test-count`).
   - a. The profile at the reference commit, in both trees.
   - b. Each tree's own.
4. **That no project script runs a check.**
   - a. For a project's profile, the gate checks that the first word of every command is a command named in its `tools`, never a path in the repository (`./x`, `scripts/x`). The forms that depend on the language, such as a package manager running a script the project defines, are left to the probe of the profile (#135) and to the checklist of #353 ("A script that stands in for a tool").
   - b. Nothing in the gate, only the probe.
5. **The gate's own test profile.**
   - a. A small profile committed in `gates/test-profile/` (`profile.json` and `README.md`), which the tests copy into a scratch project's `keyturn/internal/profiles/`. Its README maps each item of the #353 checklist to the test that covers it.
   - b. A dictionary in `test_gate.py`, as today.
6. **The tests that read `go` and `react-spa`.**
   - a. Their behaviour tests move to the test profile. While the two are shipped, a check that the gate can read each and that it has a README stays, and #356 removes it.
   - b. Remove them.
7. **`--profiles`.**
   - a. Kept only for keyturn's own profiles (until #356). It never replaces a project's profile.
   - b. Also a way to replace a project's profile, which makes the tests simpler.
8. **The profile's `README.md`.**
   - a. The gate reads only `profile.json`, and does not check that a README is there: `conventions` and the probe (#135) do.
   - b. A missing README is a setup error.

## Decision

Option a for each question, by the maintainer's decision (#132):

- **Finding the profile.** A name in `parts` is the project's `keyturn/internal/profiles/<name>/profile.json` when that file is at the reference commit, and keyturn's `profiles/<name>/profile.json` otherwise, until #356 removes them. When both are there, the gate stops with a setup error (exit 2) that names both: a profile moved into the project (#355) takes a name keyturn does not use. When neither is there, or `keyturn/config.json` is not at the reference commit, the gate stops with a setup error too, as it does today without them (ADR 0028). In the first delivery, `conventions` writes the profile, and `parts` with it, in its own commit, which is then the reference commit. `keyturn/config.json` keeps its form, so `project-config` does not change.
- **The reference commit.** The gate reads `parts` and every project's profile at the reference commit: the newest commit in the range named as `conventions`' with `--others`, or the base. It is the same commit the tools' versions are compared with (ADR 0040), so there is one. It never reads them at the head. A developer commit that changes a profile, `keyturn/config.json`, or the conventions fails `protected-paths` as before: the fixed patterns `keyturn/internal/**` (but the developer's `handoff.md`) and `keyturn/config.json` cover them (ADR 0028). Another role's commit fails the check of what each role may write (ADR 0029, ADR 0032), but where that check allows it: `spec` and `conventions` may change `keyturn/config.json` as ADR 0032 says, and `conventions` now also `keyturn/internal/profiles/**`. A later task's change to a profile, to grow it (ADR 0128), is a `conventions` commit of that task, and so its reference commit.
- **One profile for both trees.** Every check that reads or runs a profile in the base's tree as well as the head's (`test-count`'s count, and `suppressions`' patterns and source files) uses the profile at the reference commit in both, so that counting the same tests the same way is what is compared, also when the base has no profile.
- **No project script named by its path** (new in this decision). For a profile found in the project, every command it runs (in `setup`, `checks`, `count_tests`, `versions`, `pinned.read`, and its scans) must start with a word that equals the `command` of one of its `tools`, and that word must not be a path (it has no `/`); otherwise the profile is a setup error (exit 2). A profile found in keyturn's `profiles/` (`go` and `react-spa`) keeps its commands as they are, unchecked, until #356 removes it. This stops only a command that is a file of the repository. A named tool that is given a project's script, such as `python3 scripts/check.py` with `python3` in `tools`, or a package manager running a script the project defines, passes it: those forms are the probe's (#135), with the #353 checklist.
- **The base checks** stay in the gate, the same for every stack, whichever profile a part has: protected paths, suppressions only with an accepted ADR, no drop in the number of tests, only committed files count, no command of a project's profile is a file of the repository (the item above), the tools unchanged since `conventions` (ADR 0040), the versions recorded (ADR 0037), and the secret scan (ADR 0104). What each stack needs comes only from the profile.
- **The test profile.** `gates/test-profile/` holds a small profile that names no language: its commands are short Python code, run with the Python the gate itself needs, which is not a project's language. The gate's tests copy it into `keyturn/internal/profiles/` of their scratch projects. Its README maps each item of the #353 checklist to the test that covers it, and the tests cover every base check with it.
- **The shipped profiles' tests.** The tests of behaviour that read `go` or `react-spa` move to the test profile. While the two are shipped, one test checks that the gate reads each of them and that each has a README; #356 removes it.
- **`--profiles`** names only the folder that keyturn's own profiles are read from (its default is the plugin's `profiles/`). A project's profile is read from the project, at the reference commit, whatever `--profiles` says.
- **The README** is for the roles. The gate reads only `profile.json`.

## Reasons

- The name alone finds the profile, so `keyturn/config.json` and `project-config` stay as they are, and #356 only takes keyturn's side away. A name in both places would leave the reader unsure which judged the work, so the gate stops.
- Reading at the reference commit lets `conventions` write or grow the profile in the same task, and nothing after it can change what is read. The same commit as the tools' versions keeps one reference, not two.
- One profile for both trees compares like with like, and changing how the tests are counted cannot change the count.
- A path to a file in the repository runs whatever the developer put there, in any language, so the gate can refuse it without naming one. What depends on the language cannot be written into the gate (ADR 0127), so the probe looks for it.
- A committed test profile shows, in one file, that the gate's tests name no language, and it is an example for the probe (#135).
- Letting `--profiles` replace a project's profile would make the call itself a way around the checks.
- The gate checks what it runs; whether the roles' documentation is there is the roles' to check.

## Consequences

- `gates/gate.py` changes (#132, its second pull request): it finds each profile by its name, reads it and `parts` at the reference commit, checks a project's profile's commands, lets a `conventions` commit change `keyturn/internal/profiles/**`, and gets the test profile.
- A profile `conventions` writes in a task judges that task's developer. One a later commit changes, other than `conventions`', is never read, and fails `protected-paths`.
- #355's steps give a moved profile a name that keyturn's `profiles/` does not use.
- A command form that runs a project's script without a path in the repository (a package manager's script, for example) is not stopped by the gate. The probe (#135) is what finds it, which leaves it to a context that did not write the profile.
- `go` and `react-spa` are not checked for project scripts, as today, until they leave.
