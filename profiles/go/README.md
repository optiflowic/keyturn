# `go` profile

What "verified" means for a Go part, for the MVP gate ("Stack Profiles" in [`docs/design/stack-profiles.md`](../../docs/design/stack-profiles.md), [ADR 0003](../../docs/adr/0003-first-stack-profiles.md)). [`profile.json`](profile.json) is what the gate runs, in the format of [ADR 0028](../../docs/adr/0028-gate-interface.md); this file is what the roles read: the tools it approves, where QA's tests live, how the tests are counted, and what it does not check.

A part with this profile is a folder that holds one Go module (its `go.mod`), named in `keyturn/config.json` as `{"path": "<folder>", "profile": "go"}`.

## What the gate runs

In the part's folder, at the head of the range, in this order:

| Check | Command | Fails when |
|---|---|---|
| `module` | `go mod edit -json` | `go.mod` has an `ignore` directive, which would hide folders (QA's included) from every `./...` below, or a `replace` to a folder, whose code the gate does not check (replace with a module version instead) |
| `build` | `go build ./...` | a package does not compile |
| `test` | `go test -count=1 ./...` | a test fails, or a test package does not compile; QA's tests run here too |
| `format` | `gofmt -l .` | a Go file is not formatted as `gofmt` formats it (the files are listed) |
| `vet` | `go vet ./...` | `go vet` reports a problem |
| `lint` | `golangci-lint run --config <file> ./...` | a linter the project's config turns on reports a problem |

Every `go` and `golangci-lint` command runs with `GOWORK=off` and `GOFLAGS=-mod=readonly`. A `go.work` file anywhere above the part is not used, so it cannot swap a module for other code. A committed `vendor/` folder is not used either, and every module is checked against `go.sum`.

Before the checks, the setup runs `go mod verify`: the modules are kept in keyturn's own cache between runs, and `go.sum` alone does not find a file changed there after it was unpacked ([ADR 0089](../../docs/adr/0089-gate-runs-every-check-in-the-same-minimal-environment.md)). `go build` and `go test` download the modules that `go.mod` and `go.sum` name. When the setup fails with `dir has been modified`, the cache on this machine is damaged, not the project: `GOMODCACHE=~/.cache/keyturn-gate/go-mod go clean -modcache` empties it.

A check that fails only because of QA's folders is marked on its line, `FAIL <check> [<part>] (QA's folders only): ...`, and with `qa_only` in the log: the gate checks the head once more in a new checkout with QA's files removed, in the same order, and marks a failing check that passes there; a `suppressions` check is marked when every finding is in QA's folders ([ADR 0065](../../docs/adr/0065-gate-marks-failures-only-in-qa-s-folders.md)). `deliver` gives a marked failure to QA instead of the developer. The exit code stays 1.

The gate also records the versions of Go and `golangci-lint` that ran (`go version` and `golangci-lint --version`), in its output and its log ([ADR 0037](../../docs/adr/0037-gate-records-tool-versions.md)). It does not pin them: the `golangci-lint` on `PATH` is used, whatever its version (the profile is written for v2, and the gate does not check it).

The gate looks for the `golangci-lint` config in the part's folder, then in each folder above it up to the repository root, and passes the first one it finds with `--config`. Without one, it passes `--no-config`, and `golangci-lint` runs its default linters: a config outside the repository (in a folder above it, or in the home folder) is never used. The config is the standards role's (`conventions`): every limit and rule `conventions` sets for Go goes there.

Its tools leave nothing running after a command, so it declares no `daemons`: the gate stops whatever a command left behind when it ends ([ADR 0126](../../docs/adr/0126-the-gate-stops-what-a-command-left-running-unless-a-profile-declares-a-daemon.md)).

## Tools

Install them before the gate runs; it stops with exit code 2 and says how when one is missing.

- **Toolchain** (covered by approving the stack, ADR 0015): Go at the version the design names (the newest stable release, since Go has no LTS release, [ADR 0054](../../docs/adr/0054-newest-stable-versions-checked-against-the-runtime.md); 1.24 at least, for the `tool` directive), with `gofmt` and `go vet`, and the standard library's `testing` and `net/http/httptest` for tests.
- **Profile tools** (approved by this profile, ADR 0015; the design still lists each with its kind and a passing check): `golangci-lint` v2 (2.0 or later), with the linters it ships (for example `staticcheck`, `errcheck`, `unused`, `gocyclo`, `funlen`, `nestif`, `depguard`, and `forbidigo`).

Any other development tool, a test library such as `testify` included, is an other tool: it needs the client's agreement through the design.

## Network hosts

The hosts this profile's tools reach, inside the agents' sandbox ([ADR 0133](../../docs/adr/0133-the-sandbox-s-network-allow-list-keyturn-s-hosts-and-the-project-s.md)). `start_session.py` asks the maintainer about each one, for a project with a part of this profile. Each was seen in use, a redirect target included. A host marked "(open to anyone)" is one where anyone can make a place to store files: `start_session.py` then tells the maintainer that allowing it also opens a way for the agents to send files out, and that it can be declined first and allowed only when a download fails (the maintainer's decision on #374):

- `proxy.golang.org`: Go's module proxy, for `go mod download`, `go build`, and `go test`.
- `sum.golang.org`: Go's checksum database, which the go command checks each new module against.
- `storage.googleapis.com` (open to anyone): where `proxy.golang.org` redirects a larger module's archive (seen for `github.com/klauspost/compress@v1.18.0`; a smaller one, such as `golang.org/x/text@v0.21.0`, comes from the proxy itself). It is Google Cloud Storage: allowing it allows every bucket there.

## Installing packages

Go modules have no install scripts: `go get`, `go mod download`, `go build`, and `go test` run no code from a module when they download it, so a role installs them as usual ([ADR 0055](../../docs/adr/0055-installs-skip-install-scripts.md)). `go generate` runs commands that the code names, but only when someone runs it; it is not part of installing, and the gate never runs it. So the profile has no `install-scripts` check (`"install_scripts": null`).

## Where the rules go

`conventions` writes the Go rules in the `golangci-lint` config (`.golangci.yml`, in v2's format):

- readability limits with `gocyclo` (complexity), `funlen` (function length), and `nestif` (nesting);
- boundaries between parts with `depguard` (which package may import which);
- forbidden patterns with `forbidigo` (calls the design or the threat model forbids).

Every file named under `protected` in `profile.json` may change only in the standards role's commits: the `golangci-lint` configs (`.golangci.yml`, `.yaml`, `.toml`, `.json`), `staticcheck.conf`, and Semgrep rule files (`.semgrep.yml`, `.semgrep.yaml`, `.semgrep/`), wherever they are in the repository. A config `conventions` writes under any other name stops the gate (the commit changes a path a `conventions` commit may not), so write the rules only in these files. The gate does not run Semgrep: a rule only Semgrep can express is not enforced yet, and is listed in `conventions.md` as waiting.

## Files the deliverable writes when it runs

The design names every file a Go part writes when it runs, under "Files it writes when it runs", with its default path ([ADR 0081](../../docs/adr/0081-files-the-deliverable-writes-when-it-runs.md)). For example, a SQLite database goes in a folder of its own at the top of the part, `data/` (for a part `api`, `api/data/tasks.db`, which SQLite writes `tasks.db-wal`, `tasks.db-shm`, or `tasks.db-journal` next to), and the server creates the folder when it is missing (`os.MkdirAll`). `conventions` adds `/data/` to the part's `.gitignore`, so running the server leaves the working tree clean. This profile names no other `.gitignore` entry. A plain `go build` of a command writes its binary into the current folder, so "How to run" starts the server with `go run`, or builds it with `-o` to a path outside the repository.

## QA's tests

QA's tests live in `qa/` at the root of the part (for a part `api`, `api/qa/**`), as a Go package of their own whose files all end in `_test.go`. They test the deliverable through what it exports or through its HTTP interface (for example, with `net/http/httptest` on the exported handler), never through its unexported code. `go test ./...` runs them with the rest, so a failing QA test fails the `test` check. The design names this folder under "QA's tests", and never under "Areas the work may change".

## Services in tests

The design says how the tests get a service such as a database ([ADR 0090](../../docs/adr/0090-design-says-how-tests-get-their-services.md)). When the tests start it in a container, they find Docker through `DOCKER_HOST`, which the gate passes on, also from a Docker context such as Colima's. No other variable reaches them, so what a library needs is set in the tests. For example, `testcontainers-go` (an other tool, with the client's agreement) mounts Docker's socket into a container of its own, which fails with Colima unless `TestMain` sets `TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE` to `/var/run/docker.sock`, the socket's path where the daemon runs (tried on 2026-12-19). That path holds on a Linux CI runner too.

## How the tests are counted

`go test -list . ./...` lists the top-level `Test`, `Fuzz`, and `Example` functions of every package in the part (benchmarks are not counted), and the count is the number of those names. A part's folder that is not there yet counts 0. A count that cannot run (for example, a test package that does not compile) fails the `test-count` check.

## Suppressions

An added line in a `.go` file fails the `suppressions` check when it has `//nolint`, `//lint:ignore` or `//lint:file-ignore` (staticcheck), `#nosec` (gosec), or a generated-file mark (`Code generated ... DO NOT EDIT`, which makes `golangci-lint` skip the whole file), unless an accepted ADR allows it (ADR 0028): the line names the ADR (`//nolint:errcheck // ADR-0005`), or the ADR allows it in a folder ([ADR 0038](../../docs/adr/0038-suppressions-allowed-in-a-folder.md)). Generated code therefore needs an accepted ADR that allows its mark, and since the generator writes the mark, the ADR allows it in the generated code's folder, with the mark as the generator writes it: `- Allows in api/internal/db/**: Code generated by sqlc. DO NOT EDIT.`

## What this profile does not check

Each delivery report made with this profile lists these under "What was not verified":

- **Hand-written code in a generated folder**: an ADR that allows the generated-file mark in a folder ([ADR 0038](../../docs/adr/0038-suppressions-allowed-in-a-folder.md)) allows it on every file there, so code the developer writes by hand in that folder, with the same mark, is skipped by `golangci-lint` and passes the gate; and the gate does not run the generator to compare its output. The review reads what changed in such a folder.
- **The tools' versions**: the gate records the versions of Go and `golangci-lint` it ran, and does not keep them fixed, or check that `golangci-lint` is v2 ([ADR 0037](../../docs/adr/0037-gate-records-tool-versions.md)).
- **Security checks**: no SAST (for example `gosec`), and no scan of the modules for known vulnerabilities (`govulncheck`), until phase 5. `scans` is `null` for both kinds a profile runs, so the gate prints both on its `NOT SCANNED` line ([ADR 0104](../../docs/adr/0104-security-scans-in-the-profiles-and-the-gate.md)). Secrets are scanned by the gate itself, the same for every stack ([`gates/README.md`](../../gates/README.md)).
- **Tests**: subtests (`t.Run`) are not counted, so a dropped subtest is not found; skipped tests (`t.Skip`) and coverage are not checked; the count can also be inflated by `TestX`-like lines that `init` or `TestMain` print.
- **Code that runs during the tests**: `go test` runs the project's own code, including `init` functions and `TestMain` in the developer's packages. The gate does not stop code that changes how the tests run; the review and the security review read it.
- **Builds outside the default**: files behind a build constraint (`//go:build`) that the default build leaves out are not built, tested, or linted.
- **Code that `./...` does not reach**: a folder inside the part with its own `go.mod` (a nested module), and folders whose names start with `.` or `_` or are named `testdata`, are not built, tested, linted, or counted. The review reads any new `go.mod` in the change.
- **The toolchain the module asks for**: a `toolchain` line in `go.mod` can make `go` download and run another Go version, with the network the gate runs in.
- **Structure and secure defaults**: this profile does not give a recommended project structure or secure defaults yet; the architect takes them from Go's own documentation and says so in the stack's ADR.
