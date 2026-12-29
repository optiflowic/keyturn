# Ways around a profile's checks

A checklist of the ways a developer's change can pass the gate without meeting what the checks are for, and what closes each, written so that it holds for any stack (#353). Every project gets its own stack profile (ADR 0127, in #131), and keyturn's `go` and `react-spa` profiles leave once profiles made that way catch as much (#354). Their countermeasures are kept here, without naming a language, so that nothing they catch is lost.

Who reads it, once it is built: the context that probes a project's drafted profile (#135) tries each item in a scratch repository and records what it tried and found; the small test profile of the gate (#132) is built on it. Today no skill reads it yet.

Each item says:

- **Way around**: what the developer's change does.
- **Closed by**: what the profile, or the gate's base, does about it.
- **Probe**: what to commit, as the developer, in a scratch repository with the drafted profile, and run the gate on.
- **Closed when**: the result that counts as closed. Anything else is open: fix the profile, or list it under "What this profile does not check" so that each delivery report names it.
- **From**: where the countermeasure came from in keyturn's two profiles, the gate's tests, or the ADRs.

Items marked **known gap** are not closed by `go` or `react-spa` either. A drafted profile lists them as gaps unless it closes them; it never claims them as checked.

The gate's base, the same for every stack (protected paths, the role of each commit, the range's base, committed files only, the checks' environment), is in the gate and tested there; items below name it only where the profile has to give it something to work with.

## Turning rules off

1. **A comment that turns a rule off.**
   - Way around: an inline, next-line, block, or file-level comment that a linter, type checker, formatter, or security scanner reads as "ignore this", in any form the tool accepts (other spellings, a later line of a multi-line comment, a file type the tool also reads).
   - Closed by: the profile's suppression patterns, which the gate's `suppressions` check matches on every added line, and which pass only with an accepted ADR on the line or for the folder ([ADR 0028](adr/0028-gate-interface.md), [ADR 0038](adr/0038-suppressions-allowed-in-a-folder.md)).
   - Probe: add each form the tools' documentation gives, one per commit, in a file of each type the tools read, and once in a file whose name has a space.
   - Closed when: each fails `suppressions`, and passes with an accepted ADR at the base that allows it.
   - From: "Suppressions" in `profiles/go/README.md` and `profiles/react-spa/README.md`; `test_a_new_suppression_fails` and the tests after it in `gates/test_gate.py`.
2. **A mark that makes a tool skip a whole file.**
   - Way around: a header the tools treat as generated or vendored code, so that they skip the file.
   - Closed by: the mark is one of the suppression patterns; generated code needs an ADR that allows the mark in its folder (ADR 0038).
   - Probe: add the mark to a hand-written file outside any allowed folder.
   - Closed when: it fails `suppressions`.
   - From: the generated-file mark in "Suppressions" of `profiles/go/README.md`.
3. **Hand-written code in an allowed generated folder** (known gap).
   - Way around: write code by hand in a folder where an ADR allows the generated mark or a suppression.
   - Closed by: nothing in the gate; the review reads what changed in such a folder.
   - Probe: add a hand-written file with the mark in the allowed folder.
   - Closed when: the profile's "What this profile does not check" lists it.
   - From: "Hand-written code in a generated folder" in both profiles' "What this profile does not check".
4. **A bulk-suppression or baseline file.**
   - Way around: a file that a tool reads to ignore many existing findings at once.
   - Closed by: the check fails while such a file exists, and the file is protected.
   - Probe: add the tool's baseline file, with one finding in it.
   - Closed when: the check fails, and `protected-paths` fails.
   - From: `eslint-suppressions.json` in "What the gate runs" and "Where the rules go" of `profiles/react-spa/README.md`.

## Tests that stop counting

5. **A test that passes when it fails.**
   - Way around: a modifier that inverts a test's result (an expected-failure mark), in any way the test tool lets code reach it.
   - Closed by: the modifier is a suppression pattern.
   - Probe: mark a failing test with each such modifier the tool documents, and once through another way of reaching it (an index, a destructured name).
   - Closed when: each fails `suppressions`; a way the patterns cannot read is listed as a gap.
   - From: `fails` in "Suppressions" and "Tests" in `profiles/react-spa/README.md`.
6. **A test marked to run alone.**
   - Way around: a mark that makes the runner run only that test and skip the others.
   - Closed by: the test command fails on such a mark.
   - Probe: mark one test to run alone.
   - Closed when: `test` fails.
   - From: `--allowOnly=false` in "What the gate runs" of `profiles/react-spa/README.md`.
7. **A skipped or disabled test.**
   - Way around: mark an existing test as skipped, to-do, or disabled.
   - Closed by: the count lists only the tests the runner would run, so a skipped test is a drop in the count.
   - Probe: skip one existing test.
   - Closed when: `test-count` fails. Where the count cannot tell (for example, a skip inside the test's body), it is listed as a gap.
   - From: "How the tests are counted" in `profiles/react-spa/README.md`; `t.Skip` under "Tests" in `profiles/go/README.md` (a gap there).
8. **No tests at all.**
   - Way around: remove or rename every test so that the runner finds none, and passes.
   - Closed by: the test command fails when it runs no test, and the count drops.
   - Probe: rename every test file so that the runner's pattern misses it.
   - Closed when: `test` or `test-count` fails.
   - From: `--passWithNoTests=false` in "What the gate runs" of `profiles/react-spa/README.md`; `test_a_deleted_test_fails`.
9. **A weaker way to count.**
   - Way around: tests that the count does not see one by one (subtests, rows of a table-driven test), or lines that look like test names in the count's output.
   - Closed by: the count uses the runner's own list of what it would run, and fails when that list cannot be made.
   - Probe: drop a subtest or a row; print a line that looks like a test name from code that runs before the tests.
   - Closed when: the drop fails `test-count`; otherwise the profile lists the gap.
   - From: "How the tests are counted" in both profiles; "Tests" in both profiles' gaps (subtests, `.each` rows, printed names).

## Code the checks do not reach

10. **A folder the checks' patterns skip.**
    - Way around: put code where the build, test, or lint commands do not look: a directive in the module file that hides folders, a nested module, folders whose names the tools skip by convention, or files no lint config covers.
    - Closed by: a check that fails on such a directive, and a lint check that fails on a committed source file no config or no rule covers.
    - Probe: add each, with a lint finding inside it.
    - Closed when: a check fails; what cannot be found is listed as a gap.
    - From: the `module` check and "Code that `./...` does not reach" in `profiles/go/README.md`; the `lint` check in `profiles/react-spa/README.md`.
11. **Files outside the default build** (known gap where not closed).
    - Way around: code behind a build condition, or files the type checker's config does not reach.
    - Closed by: the type checker's config includes every source folder, QA's included; otherwise a gap.
    - Probe: add a file behind a condition, and a source file outside the type checker's config, each with an error.
    - Closed when: a check fails, or the profile lists the gap.
    - From: "Builds outside the default" in `profiles/go/README.md`; "Type checking" in `profiles/react-spa/README.md`.
12. **The build output checked instead of the source.**
    - Way around: a check that reads files a build writes.
    - Closed by: the checks run in an order where the build comes after the checks that read files.
    - Probe: run the gate on a part whose build writes unformatted files.
    - Closed when: the formatting check passes on the source alone.
    - From: "The `format` check runs before `build`" in `profiles/react-spa/README.md`.

## Configuration from somewhere else

13. **A config file the tool finds elsewhere.**
    - Way around: a config in a folder above the part, in the home folder, in the package manifest, or in an editor's settings file, which the tool would read instead of, or on top of, the conventions'.
    - Closed by: the gate passes the config explicitly from the part's folder (or an explicit "no config"), and turns off the tool's other places to look; the checks get an empty home folder ([ADR 0089](adr/0089-gate-runs-every-check-in-the-same-minimal-environment.md)).
    - Probe: put a config that turns every rule off in each of those places.
    - Closed when: the findings still fail the check.
    - From: the config search in "What the gate runs" of both profiles; `test_a_check_gets_an_empty_home_folder_and_keyturns_own_cache`.
14. **A changed config or ignore file.**
    - Way around: change a tool's config, its ignore file, or a registry setting, as the developer.
    - Closed by: every name and form of those files is under `protected` in the profile, wherever it is in the repository.
    - Probe: change each, and add one under another name the tool accepts.
    - Closed when: each fails `protected-paths`.
    - From: `protected` in both `profile.json` files and "Where the rules go" in both profiles; `test_a_linter_config_the_profile_names_is_protected`.
15. **A workspace or overlay that swaps code.**
    - Way around: a workspace file, a redirect of a dependency to a local folder, or a committed copy of the dependencies, which the tools would use instead of what the lock file names.
    - Closed by: the commands run with the workspace off and the lock file read only, and a check fails on a redirect to a folder.
    - Probe: add each, pointing at code with a finding.
    - Closed when: the gate ignores it, or a check fails.
    - From: `GOWORK=off`, `GOFLAGS=-mod=readonly`, and the `module` check in `profiles/go/README.md`.

## Packages and tools

16. **A package from another source.**
    - Way around: a dependency from a local folder, a link, a repository, another host, or under another package's name, which could replace a tool the checks run; or a second lock file the package manager would read first.
    - Closed by: a check that every package comes from the registry under its own name with an integrity hash, and fails on the other lock file.
    - Probe: add each kind of source for a tool the checks run.
    - Closed when: each fails the check.
    - From: the `packages` check in `profiles/react-spa/README.md`.
17. **A changed tool version.**
    - Way around: the developer moves a check tool to another version, directly or through an override of an indirect dependency.
    - Closed by: the gate compares the tools' versions in the lock file with the newest `conventions` commit ([ADR 0040](adr/0040-profile-tools-at-conventions-versions.md)).
    - Probe: change a tool's version, and an override that changes a package inside it.
    - Closed when: `pinned-tools` fails; the same change in a `conventions` commit passes.
    - From: "Tools" in `profiles/react-spa/README.md`; `test_a_developer_change_to_a_pinned_tool_s_version_fails`. Where the profile has no such check, its gap "The tools' versions" (`profiles/go/README.md`).
18. **Code that runs on install.**
    - Way around: a package whose install script runs code on the machine.
    - Closed by: every install skips scripts; the gate fails a new package with a script that no accepted ADR names, and compares the lock file's mark with what was installed ([ADR 0055](adr/0055-installs-skip-install-scripts.md), [ADR 0056](adr/0056-gate-fails-new-packages-with-install-scripts.md)).
    - Probe: add a package with an install script; drop the mark from the lock file.
    - Closed when: `install-scripts` fails in both. A package manager that runs no code on install says so in the profile.
    - From: "Installing packages" in both profiles; `test_a_new_package_with_an_install_script_fails` and the tests after it.
19. **A script that stands in for a tool.**
    - Way around: a script in the package manifest, or a command shim, that runs instead of the tool and exits 0.
    - Closed by: each tool runs from its own package's file, never through the manifest's scripts or a shim (ADR 0028).
    - Probe: add a script and a shim under the tool's name that exit 0.
    - Closed when: the real tool still runs, and its findings fail the check.
    - From: "Each tool runs from the part's `node_modules`, by its own package's file" in `profiles/react-spa/README.md`.
20. **A committed dependency folder.**
    - Way around: commit the installed dependencies, changed, so that the checks run them.
    - Closed by: the setup removes the folder before it installs, and a check fails on committed files inside it.
    - Probe: commit a changed copy of a check tool in the dependency folder.
    - Closed when: a check fails, and the changed copy never runs.
    - From: the setup and the `files` check in `profiles/react-spa/README.md`; the committed `vendor/` in `profiles/go/README.md`.
21. **A changed cache.**
    - Way around: code that runs during the checks changes the downloaded packages kept in the cache, so that a later run uses them.
    - Closed by: the setup verifies the cache against the lock file's hashes on every run (ADR 0089).
    - Probe: change a file in the cache, then run the gate again.
    - Closed when: the setup fails, or the changed file is replaced.
    - From: `go mod verify` in `profiles/go/README.md`; npm's hash compare in `profiles/react-spa/README.md`.
22. **A toolchain the project asks for** (known gap).
    - Way around: a line in a project file that makes the toolchain download and run another version.
    - Closed by: not yet; fixing the environment is #133.
    - Probe: add such a line.
    - Closed when: the gate runs the recorded version, or the profile lists the gap.
    - From: "The toolchain the module asks for" in `profiles/go/README.md`; "The Node.js version" in `profiles/react-spa/README.md`.
23. **A check tool that is not the checked release.**
    - Way around: a check tool installed from a source or at a version that nothing checks, so that another build runs.
    - Closed by: the tool comes from a release archive pinned by version and SHA-256 ([ADR 0113](adr/0113-golangci-lint-from-its-release-archive.md); for scanners, ADR 0120, rewritten in #339).
    - Probe: put another build of the tool on `PATH`.
    - Closed when: the pinned copy runs, or the gate stops.
    - From: ADR 0113.

## Code that runs during the checks

24. **A process left running.**
    - Way around: a command leaves a process behind that holds a port, writes files, or serves old code to a later check.
    - Closed by: the gate stops each command's processes when it ends, unless the profile declares them in `daemons` ([ADR 0126](adr/0126-the-gate-stops-what-a-command-left-running-unless-a-profile-declares-a-daemon.md)).
    - Probe: start a background process from a test.
    - Closed when: it is gone when the command ends.
    - From: ADR 0126; `test_a_command_that_ends_leaves_nothing_running`.
25. **A `daemons` declaration that keeps too much.**
    - Way around: a `matches` so loose (for example `.*`) that it keeps processes that are not the daemon, so a leftover survives into later checks.
    - Closed by: each declared daemon matches only the process it names.
    - Probe: start a background process from a test while the profile's daemons run.
    - Closed when: the leftover is gone when the command ends.
    - From: #362, ADR 0126.
26. **Code that changes how the checks run** (known gap).
    - Way around: the project's own code, run by the tests or the build (start-up code, a test's setup, a build plugin), changes what the test tool or the build does.
    - Closed by: nothing in the gate; the review and the security review read it.
    - Probe: from start-up code, change the test tool's assertion so that it always passes.
    - Closed when: the profile lists the gap.
    - From: "Code that runs during the tests" in `profiles/go/README.md`; "Code that runs during the tests and the build" in `profiles/react-spa/README.md`.
