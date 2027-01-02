# 0089. The gate runs every check in the same minimal environment on every machine, with caches of its own

- Status: accepted; the list of profile fields superseded by [0104](0104-security-scans-in-the-profiles-and-the-gate.md) (adds `scans` and `scan_ignores`), [0126](0126-the-gate-stops-what-a-command-left-running-unless-a-profile-declares-a-daemon.md) (adds `daemons`), and [0120](0120-the-gate-installs-each-scanner-from-a-pinned-checked-release.md) (adds `scanners`); that the trees the gate checks out are worktrees superseded by [0138](0138-the-gate-checks-out-the-base-and-the-head-in-shared-clones.md) (shared clones); the comparison of a tool between the caller's environment and the checks' superseded by [0150](0150-a-project-s-environment-is-pinned-in-its-profile-and-installed-the-same-way-locally-and-in-ci.md) for a pinned tool (it runs from its folder)
- Date: 2026-12-19
- Supersedes: in [0028](0028-gate-interface.md), that a profile command runs with the person's environment, and the list of profile fields (also `caches`, and a `version` for each tool)

## Context

A gate that passes on a developer's machine must pass in CI. In the run of #63 it did not (#245): a test passed locally because the AWS SDK found the person's `~/.aws/`, and failed in CI. The gate checked only committed files, but ran its commands with the caller's whole environment and home folder. [ADR 0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md) leaves this to the gate, as the part of its rule that works the same with every agent tool.

What was tried, on macOS with Go 1.27.4, npm 11.20.0, and Colima (the trials are in the pull request that adds this ADR):

- A version manager's command on `PATH` finds its tool through the home folder. Without it, it can fail, or run another version that comes later on `PATH`.
- Colima's socket is known only through a Docker context in `~/.docker`. With an empty home folder, a test could not reach Docker.
- With the module cache kept between runs, `go build` found a changed hash record in it (`checksum mismatch` against `go.sum`), but not a changed source file of a module already unpacked there: it built it. `go mod verify` found that too.
- With the npm cache kept, `npm ci` found changed content by the hash in `package-lock.json`, and downloaded the package again.

## Options considered

1. **A mode for CI's conditions**, which `qa` and `deliver` ask for. A call that forgets it passes on the machine's settings again, and CI and the local run stay two things.
2. **Take known credential variables out, and empty the home folder.** A list of what is taken out misses what nobody thought of: another cloud's variables, or a `DATABASE_URL` that points at the person's own database.
3. **Pass on only named variables, set the rest to fixed values, and empty the home folder, always.** A tool that needs more must be given it by a change to keyturn.
4. **Run the checks in a container.** The nearest to CI, but it needs a container tool on every machine, and an image per stack.

For the caches: a new one every run (as slow as CI's first run, each time); the person's own (fast, but it holds packages fetched with their credentials, which CI cannot fetch); or one of keyturn's own, kept between runs.

## Decision

Option 3, with no mode: the gate does it on every run, locally and in CI.

- **What is passed on**: `PATH`, `TMPDIR`, `USER`, `LOGNAME`, the proxy variables, `SSL_CERT_FILE` and `SSL_CERT_DIR`, and Docker's address (`DOCKER_HOST`, `DOCKER_TLS_VERIFY`, `DOCKER_CERT_PATH`). Nothing else.
- **What is fixed**: `CI=true`, `LANG=C.UTF-8`, `TZ=UTC`, the AWS SDKs' config and credentials files at the empty device, and their instance metadata service off (for a program that finds the home folder without `HOME`, or asks the machine it runs on).
- **The home folder** is a new, empty one for each worktree the gate makes, so that what the base's commands leave there does not help the head.
- **Docker**: when `DOCKER_HOST` is not set, the gate asks `docker context inspect` with the caller's environment, and passes the address on when it is a local socket (`unix://`). An address on another machine needs the person's keys, so it is not passed on. Without Docker, the gate goes on: a test that needs it says so.
- **Caches** are in `~/.cache/keyturn-gate/` (or under `XDG_CACHE_HOME`), apart from those the person's tools use. A profile names them in `caches`: an environment variable and a folder name for each (`GOMODCACHE` and `GOCACHE` for `go`, npm's cache for `react-spa`). Only the gate fills them, in this environment, so no credentials and nothing fetched with them get in.
- **What checks the cached packages**: npm compares each package with its hash in `package-lock.json` when it reads it from the cache. Go compares each module's recorded hash with `go.sum`, but not the unpacked files with that hash, so the `go` profile's setup runs `go mod verify`, which does.
- **The tools**: each tool in a profile has a `version` command. Before any check, the gate runs it in an empty folder with the caller's environment and with the checks'. When the two differ, or one fails, the gate stops with exit code 2 and says to put the folder that holds the tool itself first on `PATH`.
- `--others` takes several commits in one value, separated by spaces, so that a call does not depend on how a shell splits a variable into words.

The gate's own Git commands keep the caller's environment, without Git's variables, as before.

## Reasons

- A list of what is passed on fails on the safe side: a missing variable makes a check fail where a person sees it, and an unknown one never makes it pass.
- One environment for both places means that CI tests the same thing as the local run, and that nobody has to remember an option.
- keyturn's own cache gives most of the speed of the person's (in the trials, 23 seconds became 8 for a Go part, and 14 became 9 for a React part) without what they fetched.
- Comparing versions finds a version manager's command whatever its name is, so keyturn names none.

## Consequences

- A test that relied on a variable or a file of the machine now fails locally, as in CI.
- **What the gate still cannot see**: a service that runs on the machine can be reached through its port, and a program can find the real home folder through the system's user records, or read any file by its path. The first is for the design and the roles ([ADR 0090](0090-design-says-how-tests-get-their-services.md)), and the gate in CI finds what is left before the client is asked ([ADR 0091](0091-ci-gate-passes-before-the-acceptance.md)). The rest is the sandbox's (#119).
- The versions are compared in an empty folder, so a version manager that picks a version from a file in the project is compared only for its default. The `VERSIONS` line shows what the checks ran with.
- Go's build cache holds compiled output that no hash in the project covers. A process of the person's own could change it, as it could before in their own cache. CI starts without one.
- `DOCKER_CERT_PATH` and a proxy's address can lead to credentials: the checks need them to reach Docker or the network where the person set it up so.
- A library that mounts Docker's socket into a container of its own may need to be told the socket's path inside Colima's virtual machine. The tests set that themselves; the `go` profile's `README.md` has an example.
- A project's workflow runs the gate of the keyturn commit it names (`KEYTURN_COMMIT`), so CI gets this environment when the maintainer moves it.
