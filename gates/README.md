# The gate

`gate.sh` runs a project's stack-profile checks and the guardrail checks on a Git range ([ADR 0028](../docs/adr/0028-gate-interface.md)); `gate.py`'s docstring lists every check. `conditions.sh` checks the merge conditions ([ADR 0046](../docs/adr/0046-acceptance-record-conditions-check-and-merge-script.md)). This file is about the gate's own secret scan, which is the same for every stack ([ADR 0130](../docs/adr/0130-the-gate-s-secret-scan-runs-betterleaks-over-every-commit-of-the-range.md)).

## The profile it reads

Each name in `parts` is the project's own profile, `keyturn/internal/profiles/<name>/profile.json`, when that file is there, or else keyturn's `profiles/<name>/profile.json` (`go` and `react-spa`, until #356); a name in both places, or in neither, is a setup error ([ADR 0131](../docs/adr/0131-the-gate-reads-a-project-s-own-profile-at-the-reference-commit.md)). The gate reads `keyturn/config.json` and the project's profiles at the reference commit, the newest commit named as `conventions`' with `--others`, or else the base, from the commit itself, never from a checkout or the head, and uses that profile in the base's tree and the head's. So a profile `conventions` writes or grows in a task judges that task, and a later commit's change to it is never read: it fails `protected-paths`, or, in a commit named as another role's, stops the gate. `--profiles` names only the folder of keyturn's own profiles; it never replaces a project's.

Every command of a project's profile (its setup, checks, test count, versions, tools' version commands, and lock readers) must start with the `command` of one of its `tools`, which is not a path: a command that is a file of the repository (`./check`, `scripts/check`) is a setup error. A named tool given a project's script (`python3 scripts/check.py`, `sh check.sh`, `env ./check`, or a package manager running a script the project defines) passes whenever that tool is in `tools`; the probe of the profile looks for it (#135). With a project's profile, a relative entry in `PATH` is a setup error too. Keyturn's own profiles are not checked for this.

Around that reading ([ADR 0148](../docs/adr/0148-the-gate-closes-the-gaps-around-reading-a-project-s-profile-at-the-reference-commit.md)): the base profile's scan ignore files stay protected and no role's, whatever a `conventions` commit writes; `parts` changed at a later document commit than the reference stops the gate; a project's profile's tool `version` commands get the caller's environment without its secret-named variables; and a `profile.json` that is not a regular file stops the gate.

### A project's pinned environment

A project's profile may pin its environment ([ADR 0150](../docs/adr/0150-a-project-s-environment-is-pinned-in-its-profile-and-installed-the-same-way-locally-and-in-ci.md)). Three optional fields, which keyturn's own profiles do not have:

- `environment`: `{"archives", "installed", "locked"}`, each a list.
  - `archives`: each runtime or tool that has an official release archive which works once unpacked: its `name`, `version` (digits, with dots or without, such as `1.2.3` or `26`, as the tool prints it, with no prefix such as `v`), `version_command` (which starts with one of its commands), `publisher` (the official domain, or the owner and repository on a code host), the `commands` it provides, an optional `release_data` URL under the publisher (where the start script reads the release date when the source itself gives none), and, for each platform the gate runs on (`darwin_arm64`, `darwin_x64`, `linux_x64`, `linux_arm64`), the archive's `url` (`.tar.gz`, `.tar.xz`, or `.zip`, over HTTPS), its `sha256`, and the `folder` inside it that holds the commands.
  - `installed`: each one a person installs (no official archive, or one that needs an installer run or a build): its `name`, `version`, `version_command`, and `commands`.
  - `locked`: the commands the package manager installs, pinned by the lock file: the gate stops (exit 2) on one that the lock file at the reference or at the head does not pin.
- `hosts`: `[{"host", "for"}]`, each host the tools reach, package sources among them.
- `sources`: `{"lock", "read"}`: a lock file in the part's folder, and a command that reads its text on standard input and prints each package's source, one https URL a line.

What the gate does with them:

- Once a project's profile has `environment`, every command in `tools` must be one that `environment` accounts for, once, and `locked` needs `pinned`. What each part's project profile had at the base (read by the part's folder, with the base's `parts`), the part's profile at the reference commit still has, whatever profile it names now: taking out `environment`, `hosts`, or `sources` is a setup error, and so is a tool the base pinned from an archive that is now left to a person, the lock file, or nothing, or one it recorded that is now left to the lock file or nothing. Base data that is there but cannot be read stops the gate. keyturn's own profiles may not have these fields.
- A project's profile with a lock file (`pinned`, `install_scripts`, or `sources`) must have `hosts` and `sources`.
- Each pinned archive is found installed in `~/.keyturn/environments/<sha256>/` (the account's home folder, not `$HOME`), put there by the script that starts the session, or by CI's environment step. Its commands folder goes first on the checks' `PATH`; a pinned command must be in its own archive's folder, and no other pinned folder may come first with the same name. CI's step installs into the same folder of the runner's account. An archive that is not installed, a platform with no pin (so an archive pinned for some platforms only stops the gate on every other machine), a folder there that is a link, and two parts that pin one command differently (another archive, a version installed by a person, or the lock file) are setup errors. A pinned tool is not compared with the caller's (ADR 0089).
- Before any check, each pinned or person-installed item's `version_command` runs in each part's folder of the base and the head, as the checks run, once per item (a runtime's bundled package manager prints its own version, so only the item's command is compared). A version that is not the recorded one is a setup error, which catches a runtime that switches itself to a version a project file names.
- The check `package-sources`, per part with `sources`, fails each source at the head that is not an https URL, on the default port, on a host in `hosts`; it also fails when the lock file is not there at the head, or has text and its reader prints no source. A rejected source is shown without what is before `@` in it (a user or a password) and without its query or fragment, any of which may hold a token.

No pinned archive may provide a command keyturn's own scripts run by its name (`RESERVED_COMMANDS` in `pinned_environment.py`): a profile that names one in an archive's `commands`, and an installed folder of commands that holds a file of such a name, stop the gate with a setup error that says to leave the tool to a person (`environment.installed`) instead ([ADR 0155](../docs/adr/0155-a-pinned-archive-may-not-provide-a-command-keyturn-runs-and-a-recheck-takes-back-only-on-a-problem.md)).

In CI, `environment.sh` (its logic in `environment.py`, tested by `test_environment.py`) installs the pins before the gate runs, called by the workflow template's step "Set up the pinned environment" with the gate's `--task`, `--default-branch`, and `--documents-vouched` ([ADR 0150](../docs/adr/0150-a-project-s-environment-is-pinned-in-its-profile-and-installed-the-same-way-locally-and-in-ci.md), [ADR 0152](../docs/adr/0152-the-workflow-template-s-steps-for-keyturn-s-profiles-move-to-its-readme.md)). It reads `parts` and the profiles at the reference commit the gate finds, checks them as the gate does, stops before any download on a platform with no pin or two parts that pin one command differently, downloads each archive for the runner's platform with the gate's download (curl, HTTPS only, the SHA-256 checked), unpacks it with `pinned_environment.unpack` into `~/.keyturn/environments/<sha256>/`, checks the result as the gate will, and names each tool left to a person. It does not write `$GITHUB_PATH`: a pin could then replace a command a later step runs, such as the `python3` that runs the gate. An installed folder is used as it is. It prints how long each install took. Exit 0: installed, or nothing pinned; 2: it could not install. It asks nothing and checks no source (ADR 0150, "Consequences").

`pinned_environment.py` holds the fields' checks and the unpacking that the start script and CI's step use: it checks the SHA-256 first, reads only those three kinds of archive, caps the size and the number of entries, refuses absolute paths, paths and links that lead outside, writing through a link, hard links to anything but an earlier file, special files, and set-user or set-group bits on files (on a folder, as in Temurin's JDK archive, the bit is dropped, never applied, [ADR 0151](../docs/adr/0151-a-set-group-bit-on-a-folder-of-a-pinned-archive-is-dropped.md)), checks and reads a private copy of the archive, refuses a link that leads nowhere or in a loop, makes every folder and file writable by its owner only, whatever the umask or the archive says (a zip entry with no mode, as Windows tools write, is not executable), moves the folder into place only when every entry passed, and removes what a killed run left a day or more before. It runs nothing from the archive. It does not cap the decompression's time: an archive that expands hugely costs time, not disk.

The gate reads only `profile.json`; the profile's `README.md` is for the roles.

The gate's tests use only the small profile in [`test-profile/`](test-profile/README.md), which names no language: its commands are short Python code run with the `python3` the gate itself needs. The tests put it in the scratch project's `keyturn/internal/profiles/fake/`. Until #356, one test checks that the gate reads each of keyturn's shipped profiles and that each has its README, and the `react-spa` profile's own lock-file commands keep their tests (with Node.js).

## The secret scan

The same scan runs in two places: the gate's `secrets` check on the range, and `task_branch.py push` on every commit that `origin` does not have yet (asked of `origin` with `git ls-remote`, never read from the local remote-tracking refs), before it pushes them (keyturn's `github/README.md`, "Pushing and the pull request"). A scan there that cannot finish exits 4: nothing was pushed, whether the commits hold a secret is not known until a scan finishes, and the task resumes once its cause is fixed, with nothing reset. The push is where every role's commits and every state commit leave the machine, so no commit reaches `origin` unscanned.

The `secrets` check runs [Betterleaks](https://github.com/betterleaks/betterleaks) over every commit of the range, with merges and commit messages, on every path of the repository: the gate gives it the pinned version's own rules without the filter that skips whole paths, which the gate writes from `betterleaks config show toml` on each run. It fails on any finding, and on a scan that did not finish or skipped something. Each finding is named by its rule, file, line, and commit, never by its value.

The gate installs Betterleaks itself, from the release archive that `scanners.json` pins, checked against its SHA-256 on every run ([ADR 0120](../docs/adr/0120-the-gate-installs-each-scanner-from-a-pinned-checked-release.md)). The archive is kept in `~/.cache/keyturn-gate/scanners/` (or under `XDG_CACHE_HOME`). The first run on a machine, and the first after the pin moves, downloads it from GitHub's release host with `curl` ([ADR 0139](../docs/adr/0139-the-gate-downloads-its-scanners-with-curl.md)), over HTTPS only (redirects included), with no configuration file of yours, up to 3 tries; without `curl` on `PATH`, that run stops with a setup error, and a run that finds a matching archive in the cache needs no `curl`. Besides `curl` for a download, the gate needs Python 3.9 or later and Git.

The gate checks out the base and the head in shared clones in its run's temporary folder, never in worktrees, and writes nothing in the project's repository ([ADR 0138](../docs/adr/0138-the-gate-checks-out-the-base-and-the-head-in-shared-clones.md)). In a clone, it runs Git only to make the clone and check the commit out, and, for the rerun without QA's files, to remove them with `git rm` ([ADR 0140](../docs/adr/0140-the-rerun-without-qa-s-files-removes-them-with-git-rm-before-any-check.md)), with hooks off, before any check runs there; every other Git command it runs is in the project's repository. The clones are removed when the run ends, on a setup error, Ctrl-C, SIGTERM, or SIGHUP too. A clone has what CI's checkout has, not all that a worktree had: the commit, detached, with the project's branches as `origin/<name>`, and no notes, stash, or replace refs; the gate reads every commit with replace refs off. A partial clone that lacks some of a commit's files stops the gate with a setup error, since a clone cannot fetch them.

Pinned now: Betterleaks 2.0.3, for `darwin_arm64`, `darwin_x64`, `linux_arm64`, and `linux_x64`.

- Release: <https://github.com/betterleaks/betterleaks/releases/tag/v2.0.3>
- Checksums: <https://github.com/betterleaks/betterleaks/releases/download/v2.0.3/checksums.txt>, signed in <https://github.com/betterleaks/betterleaks/releases/download/v2.0.3/checksums.txt.sigstore.json>. The maintainer verified that signature with `cosign verify-blob` on 2026-12-30 (`Verified OK`): the certificate's identity is the release workflow `https://github.com/betterleaks/betterleaks/.github/workflows/release.yml@refs/tags/v2.0.3`, issued for `https://token.actions.githubusercontent.com`.

### Moving the pin

In a pull request to keyturn, with a new plugin version:

1. Take the newest stable release that is at least 7 days old ([ADR 0054](../docs/adr/0054-newest-stable-versions-checked-against-the-runtime.md)), and check it for supply-chain risks as that ADR says.
2. Download `checksums.txt`, its signature, and the four archives. Check each archive against `checksums.txt`, and the signature against the release workflow of `betterleaks/betterleaks` (for example, with `cosign verify-blob`).
3. Put the version and the four SHA-256 values in `scanners.json`. The gate's tests check that it still reads them.
4. Run the gate's tests: they plant fake secrets and check that each fails the gate.

### After a finding

A secret in any commit stays in that commit, even after a later commit removes it. So `deliver` stops at a `FAIL secrets` line, or when `task_branch.py push` refuses, and pushes nothing, not even its stop: the stop is committed on the local branch only. It prints what the maintainer runs, and never sends the finding to a role. The maintainer, in a terminal of their own:

1. **Revokes the secret first**, at the service that issued it, and makes a new one if it is still needed. Do this even though nothing was pushed: the agents that ran the task, and their tool's logs, have read it.
2. Finds where it is from the line `deliver` printed: the kind, the file, and the commit.
3. Discards the local commits that `origin` does not have: `git fetch origin`, then `git reset --hard refs/remotes/origin/task/<task>`. That takes away the commits with the secret, and the stop.
4. Resumes the task, telling `resume` the kind and the file (never the value). `resume` records it, and `deliver` does again, from what `origin` has, the step whose run held the secret; the role that runs it is told what was found, and why its earlier run was discarded.

When `task/<task>` is not on `origin` yet (its first push was refused), the task starts again instead: `git switch <the default branch>`, `git branch -D task/<task>`, and start the task again. When the secret is on `origin` already (the gate fails on it in CI, or on a commit that is on `origin`), the maintainer closes the task, and the work starts again as a new task: a pushed branch is never rewritten.

### Letting a finding through

Only for a value that is not a secret (for example, a public example key that a library's documentation uses), and only between tasks: the gate and the push read the file where the task left the default branch, so a fingerprint added while a task runs does not reach it. A task that finds such a value changes the value instead (for example, to one that does not look like a key). The maintainer, outside a task:

1. Writes an accepted ADR in the project that says what the value is and why it is not a secret.
2. Adds the finding's fingerprint to `keyturn/secret-scan-ignore.txt`, one per line. The fingerprint is the SHA-256 of the value, with no newline: `read -rs value && printf '%s' "$value" | shasum -a 256` prints it without the value going into the shell's history (the gate never prints it, nor the value). A SHA-256 of a short or guessable value can be reversed by trying values, which is why the file is only for values that are not secrets. It is not the value.

A fingerprint names a value, not a place: once it is in the file, that value passes in every file and every commit.

The gate reads that file at the base, never at the head, and protects it for every role, `conventions` too. A role's change to it fails the gate.

A test's fixed credentials ([ADR 0088](../docs/adr/0088-credentials-kept-from-agents-and-the-processes-they-start.md)) are values that do not look like real ones (for example, `test-key`). The developer changes one that the scan finds: tests get no exception.

### What it does not check

- A secret of a kind that no rule of the pinned version knows, and a value split up or encoded so that no rule matches it.
- What a rule leaves out on purpose: Betterleaks's generic rules (such as `generic-api-key` and `generic-password`) skip some values by what their line looks like, and a few of them by the kind of file. The gate takes out only the filter that skips whole paths before any rule runs (for example, `node_modules/`, `vendor/`, images, and lock files).
- A secret in a file's name, or in an author's or committer's name or email.
- A secret in a file that Git takes for binary (a NUL byte near its start, as in images, fonts, databases, and UTF-16 text): Betterleaks reads the commits' patches, and Git gives none for such a file. Such a file does not fail the gate: the gate names it in a `NOT SCANNED: secrets in ...` line and in the log (`secrets_not_scanned`), which `security-review` gets, and the push names it on its output. The images in `keyturn/client/evidence/` (`.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`), QA's screenshots, are only counted; any other binary file there is named.
- What Git LFS keeps on its server: only the pointer is committed and scanned.
- An archive nested deeper than the scanner goes (8 levels), or encrypted.
- The history before the base: an earlier task's gate checked its own range, and the history from before keyturn is scanned once, by hand, when keyturn is set up ("Scanning the history once", below).
- What is not committed: the gate checks only commits.

### Scanning the history once

The gate and the push scan only the commits of a task. When keyturn is set up on a project that has history already, the maintainer scans every commit once, by hand, before the first task (keyturn's `github/README.md`, "One-time setup"): from the root of the project's repository,

```sh
<path to the keyturn plugin>/gates/gate.sh --secrets-history
```

It installs the pinned scanner as the gate does, scans every commit with no fingerprints, and prints a `PASS secrets` or `FAIL secrets` line, named as the gate names a finding, and a `NOT SCANNED` line for the binary files. Exit 0: nothing found; 1: something found; 2: it could not finish. On a finding, revoke the secret first; the history keeps it, so it counts as published, and the maintainer decides whether to rewrite the history. Nothing runs it again on its own.
