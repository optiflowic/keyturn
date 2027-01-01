# 0148. The gate closes the gaps around reading a project's profile at the reference commit

- Status: proposed
- Date: 2027-01-01

## Context

[ADR 0131](0131-the-gate-reads-a-project-s-own-profile-at-the-reference-commit.md) has the gate read `parts` and a project's own profile at the reference commit (the newest `conventions` commit named with `--others`, or the base), and check that each command of a project's profile starts with one of its tools. The review before the pull request that built it (#132) found ways around it that the ADR did not consider:

- The scan ignore files (`scan_ignores`) come from the profile at the reference commit, which is the `conventions` commit itself. So one `conventions` commit could take a file out of `scan_ignores`, name it in `protected` (which a `conventions` commit may change), and change it, though only the maintainer changes a scan's ignore file ([ADR 0104](0104-security-scans-in-the-profiles-and-the-gate.md)).
- A `spec` commit may change `keyturn/config.json` (ADR 0032). One that changes `parts` after the reference commit, or in a task with no `conventions` commit, went unread: a part it added was not checked, where the gate before #132 (reading `parts` at the head) checked it.
- Each tool's `version` command runs once with the caller's environment, to compare it with the checks' environment ([ADR 0089](0089-gate-runs-every-check-in-the-same-minimal-environment.md)). Those commands were keyturn's own, reviewed in its pull requests; a project's profile is not, so its code would get every token the caller has, in CI too.
- A project's `profile.json` that is in the tree but not a file (a submodule entry) read as missing, so a keyturn profile of the same name was read instead.
- A tool's bare name, run with a relative or empty entry in `PATH`, can find a file of the checkout a command runs in, which a project's profile may never run.

## Options considered

1. **Close each in the gate, failing closed**: keep the base's scan ignore files protected and no role's; stop when `parts` at the newest document commit differ from the reference; drop the variables whose names say they hold a secret from the caller's environment for a project's profile's `version` commands; stop on a profile entry that is not a file; stop on a relative `PATH` entry when a project's profile is read.
2. **Leave them to the probe of the profile (#135)**: it reads what `conventions` wrote, but not a later `spec` commit, nor the caller's environment.

## Decision

Option 1:

- **Scan ignore files.** When the reference commit is not the base, the scan ignore files the profiles at the base name (read from their `scan_ignores` alone, so that a base profile that fails another check still keeps them) are kept as protected paths and as files no role's commit may change, with those of the reference commit's profile. A base with no configuration, or a part with no profile there, adds none (the first delivery); a configuration or profile at the base that is there but cannot be read (a link, not a file, not UTF-8, not JSON, or no list of scan ignore files) is a setup error, so the gate never goes on without them.
- **`parts`.** When the newest document commit is later than the reference commit and its `parts` differ from those at the reference, the gate stops with a setup error (exit 2): a change to the parts is committed before `conventions`, which then runs again.
- **The tools' `version` commands.** For a project's profile, the run that stands for the caller gets the caller's environment without the variables whose names say they hold a secret (`TOKEN`, `SECRET`, `PASSWORD`, `KEY`, `CREDENTIAL`, `AUTH`, and the like). Keyturn's own profiles keep the caller's environment, as before.
- **A profile that is not a file.** A project's `profile.json` that is in the tree at the reference commit as anything but a regular file is a setup error.
- **The `react-spa` profile's own command tests.** ADR 0131 moves the tests of behaviour that read `go` or `react-spa` to the test profile. The two tests that run `react-spa`'s own lock-file commands (`install_scripts.read` and `installed`, in Node.js) test that profile, not the gate, so they cannot move: they stay, with the check of its `browser_server` field, until #356 removes the profile. Every test of the gate's behaviour uses the test profile.
- **`PATH`.** When a part's profile is the project's, an entry of `PATH` that is not an absolute folder (`.`, `node_modules/.bin`, or an empty one) is a setup error.

## Reasons

- Each gap lets a commit other than the maintainer's change what judges the developer, or gives a project's code the caller's credentials, which "Guardrails" 1 and ADR 0089 rule out.
- Failing closed keeps the rule simple: a stop names what to do, and none of them happens in a task run as `deliver` runs it.
- The comparison of the gate before and after, on projects that use `go` and `react-spa` (with `--base`, with the document roles named, and with `--task`), gave the same lines and exit codes.

## Consequences

- `gates/gate.py` and its tests change in the pull request of #132.
- A later delivery that changes `parts` runs `conventions` again after the change.
- A `version` command of a project's profile that needs a secret-named variable to say its version fails the comparison; it should not need one.
