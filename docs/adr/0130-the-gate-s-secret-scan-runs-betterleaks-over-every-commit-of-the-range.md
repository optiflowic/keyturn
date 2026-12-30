# 0130. The gate's secret scan runs Betterleaks over every commit of the range, and only the maintainer lets a finding through

- Status: accepted
- Date: 2026-12-30
- Supersedes: in [0104](0104-security-scans-in-the-profiles-and-the-gate.md), for the secret scan, failing on every finding at the head and sending a finding back to the developer: the range only, and a stop for the maintainer; in [0116](0116-state-commits-pushed-before-the-next-role-stop-or-script.md), that every stop is pushed: a stop for a secret is not

## Context

[ADR 0104](0104-security-scans-in-the-profiles-and-the-gate.md) made the secret scan the gate's own: one scan for every stack, over the whole repository and every commit in the range. It left to #270 which tool runs it, how it covers every commit, and which ignore files it reads. [ADR 0120](0120-the-gate-installs-each-scanner-from-a-pinned-checked-release.md) decided how the gate installs a scanner: from a release archive it pins by version and SHA-256, checked on every run. The gate's own scanners are pinned in `gates/scanners.json` in keyturn.

What constrains it:

- A secret in any commit of the range is in the history that is pushed, even when a later commit removes it. It can also be in a file outside every part (a `.env` at the root, a CI file, a document), or in a commit message.
- The developer must not be able to let a finding through: not with a comment on the line, a config file, or an ignore file in the repository (ADR 0104, "Guardrails" 1).
- The scan must fail closed: a scan that skipped something, or that could not finish, is never a pass (ADR 0104).
- The gate's output and log are read by agents, kept in `keyturn/internal/gate/`, and shown in CI. They must never hold the secret itself.
- A test that needs credentials sets fixed test values ([ADR 0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md)). Such a value must pass, but a test folder or a name must not become a place where a real secret passes too.
- The scan must send nothing: some scanners check what they find against the provider's API.

## Options considered

The candidates, read from each project's own release page and documentation on 2026-12-30, with the release that is the newest one past the 7-day waiting period ([ADR 0054](0054-newest-stable-versions-checked-against-the-runtime.md)). Each was run in a scratch repository with six fake secrets of six kinds, made when the trial ran (an AWS key pair, a GitHub token, a Stripe key, a Slack bot token, an RSA private key made with `openssl`, and a GitLab token). They were put in a config file, source code, a test, a document, a file under `keyturn/`, and a file that a later commit removed. Only the rule and the file of each finding were printed, never a value.

1. **Gitleaks 8.30.1** (2026-03-21, MIT). It found all six. Its README says that it is feature complete and that future releases are security patches only: its author now works on Betterleaks. Its release publishes checksums with no signature.
2. **Betterleaks 2.0.3** (2026-12-16, MIT), by the author of Gitleaks. Its one published advisory, [GHSA-93cv-92xc-php5](https://github.com/betterleaks/betterleaks/security/advisories/GHSA-93cv-92xc-php5) (high: a Git `textconv` helper set in the scanned repository's configuration ran any command during a scan), affects versions before 1.10.0 and is fixed in 1.10.0, so 2.0.3 is not affected. It found all six, and it named the AWS key `aws-access-token` when the key was in AWS's own alphabet. Its release publishes checksums with a Sigstore signature. Its help says that it never loads a config file from the repository it scans, never loads an ignore file unless one is passed, and checks what it finds against a provider only when asked to. `--no-allow-signatures` turns off its markers on a line (such as `betterleaks:allow`).
3. **TruffleHog 3.101.0** (2026-12-22, AGPL-3.0). It found all six. By default, it checks each secret it finds against the provider's API, so a run sends the secret over the network unless `--no-verification` is given. Its release publishes checksums signed with cosign.
4. **Kingfisher 2.25.0** (2026-12-22, Apache-2.0). It found five of the six: it missed the AWS key pair in the YAML file. Its release has a SLSA provenance attestation, which `gh attestation verify` checked, and no checksums file.

## Decision

Option 2, Betterleaks 2.0.3, run as below.

- **The pin.** `gates/scanners.json` pins Betterleaks 2.0.3: its archive's URL and a SHA-256 for each platform the gate may be run on (macOS and Linux, on arm64 and amd64). Every project runs this scan, so all four are pinned. The values come from the release's `checksums.txt`. The archives downloaded for this decision matched it, and the maintainer checked the pinned values against the official `checksums.txt` too. Its Sigstore signature is not verified, and stays so in this record until the maintainer verifies it and gives the result: it matched the public key of the certificate in `checksums.txt.sigstore.json`, which names the release workflow `https://github.com/betterleaks/betterleaks/.github/workflows/release.yml@refs/tags/v2.0.3`, but the certificate's chain to Sigstore's root and its transparency-log entry were not checked (cosign was not installed), and without them the match proves nothing. The gate installs it as ADR 0120 says, and records `betterleaks 2.0.3` with the tools' versions.
- **What it scans.** `betterleaks git` on the repository, over `<base>..<head>`: every commit in the range, with merges and commit messages, whatever path a file has (not only the parts), and also a secret that a later commit removes. Only the range, not the head's whole tree: a secret the base had already is not a finding of the task (this replaces, for the secret scan, ADR 0104's failing on every finding at the head). The history from before keyturn is scanned once, by hand, when keyturn is set up: `gate.sh --secrets-history` scans every commit, and `github/README.md`'s one-time setup names it. Nothing runs it on its own.
- **Before every push.** `task_branch.py push`, the one place a task's commits leave the machine ([ADR 0041](0041-agents-push-task-branches-and-open-pull-requests.md)), first scans every commit that `origin` does not have yet, with the same scanner, flags, rules, and fingerprints (read where the task left the default branch). What `origin` has is asked of `origin` (`git ls-remote`), not read from the local remote-tracking refs, which any process on the machine can move. On a finding it pushes nothing and exits 3; on a scan that cannot finish, it pushes nothing and exits 4, which is a stop for the maintainer like a push that cannot run, with nothing to revoke or reset. So the developer's, QA's, the security role's, the reviewer's, and the state commits are all scanned before they are pushed, whatever step made them.
- **Binary files.** Git gives no patch of a file it takes for binary (a NUL byte near its start, UTF-16 text), so the scanner cannot read it. Such a file does not fail the gate: the gate names each one that a commit of the range adds or changes, in a `NOT SCANNED: secrets in ...` line and in the log (`secrets_not_scanned`), and `security-review` gets that line; the images in `keyturn/client/evidence/`, QA's screenshots, are only counted, by their file extension. The push prints them too. It runs in the gate's small environment with an empty home folder ([ADR 0089](0089-gate-runs-every-check-in-the-same-minimal-environment.md)), with no check against providers, so nothing is sent.
- **What the gate passes.** The gate passes the scanner's flags itself: `--redact`, no size limit on a file (`--git-max-blob-mib=0`), and `--no-allow-signatures`. It also passes the rules: the pinned version's own (`betterleaks config show toml`), without its `prefilter`, which skips whole paths before any rule runs (in the trial: `node_modules/`, images, `go.sum`, and lock files). Nothing in the repository can change them, and the scanner reads no config or ignore file from the repository.
- **Failing closed.** The `secrets` check fails on any finding. A scan that is not complete stops the gate (exit 2), so that a `FAIL secrets` line always means a secret was found. A scan is not complete on an exit code other than 0 or 1, on any line in the scanner's log other than its count of findings, and on a report that does not say the scan was complete, by the pinned version, with as many findings as it lists. A line in the scanner's log can be, for example, a file it skipped because of its size, which the trial showed it does with a warning and exit 0.
- **What it prints.** Each finding is named by its rule, its file and line (or "a commit message"), and its commit, on the `FAIL secrets` line and in the log, never by its value. The scanner's report stays in the run's temporary folder, which is removed when the run ends.
- **Letting a finding through.** Only the maintainer can let a finding through. They add the finding's fingerprint (the SHA-256 that Betterleaks gives the value, not the value) to `keyturn/secret-scan-ignore.txt` in the project, between tasks, with an accepted ADR of the project that says why. A task that runs does not see a fingerprint added after it started, and a task that finds such a value changes the value. The gate reads that file at the base, and protects it for every role, `conventions` too, as a profile's `scan_ignores` (ADR 0104). No folder, file name, or rule is ever ignored as a whole.
- **Fixed test values.** A test's fixed credential is a value that does not look like a real one (for example, `test-key`). One that the scan finds fails like any other, and the developer changes the value. Tests get no exception, so that no folder or name can hide a real secret.
- **After a finding.** No later commit takes a secret out of the range. So `deliver` stops at a `FAIL secrets` line from any gate run (after `implement`, the final gate, or CI), and when the push exits 3, and never sends the finding back to a role. It commits the stop but pushes nothing, not even the stop (an exception to ADR 0116, whose pushed stop would carry the secret), and prints what the maintainer runs, word for word:
  1. Revoke the secret first.
  2. When `task/<task>` is on `origin`: `git reset --hard refs/remotes/origin/task/<task>`, in their own terminal, which takes the local commits away, and then resume the task, telling `resume` the kind and the file. `resume` records it only when the branch is at `origin`'s commit, as ` (redo after a secret was found, by the maintainer's decision: <the kind and the file>)`. `deliver` does again, from what `origin` has, the step whose run held the secret, and the role that runs it is told what was found and why its earlier run was discarded, never the value (`run_role.py` adds it itself for `qa`, `security-review`, and `review`).
  3. When it is not on `origin` yet: the task starts again on a new branch.
  4. When the secret is on `origin` already (a `FAIL secrets` line in CI, or a gate's line naming a commit that is on `origin`): the task is closed, and the work starts again as a new task. A pushed branch is never rewritten.

  The trace of each step, after the developer's, QA's, the reviewers', and the documents' run: the push before the next role is the one that refuses; `origin` then has the state pushed right before that run, whose current step is that run's step, so the reset and the resume do that step again, and nothing else. A stop between them (questions, a usage limit) is a commit after that run, so the reset takes it away too.

## Reasons

- Betterleaks found every planted secret. It is kept up by the author of the most used tool of its kind, now that Gitleaks gets only security patches. Its defaults suit a gate: nothing in the scanned repository configures it, and nothing is sent unless asked.
- Its checksums are signed, so the probe of a later pin (ADR 0120) can check more than the checksum. Gitleaks's checksums are not signed.
- TruffleHog sends what it finds by default, and a flag left out would leak the secret to a third party. Kingfisher missed one of the six.
- Scanning at the push, the one place commits leave the machine, covers every role and every state commit, which a gate run after one role cannot. Not pushing the stop keeps the secret local, and the reset to `origin` gives a clean place to start the step again from, with no history rewritten on `origin`.
- Naming the binary files, and not failing on them, keeps images, fonts, and databases usable, and tells the security role and the client what was not read.
- Scanning every commit, and failing on anything incomplete, gives no way around the scan: removing the value later, putting it outside a part, in a commit message, or in a file too large to scan.
- One ignore file, read at the base and changed only by the maintainer, keeps the developer from letting a finding through. A fingerprint names one value, not a place, so it lets nothing else through.

## Consequences

- `gates/gate.py` installs Betterleaks on its first run on a machine, which needs network access to GitHub's release host. Later runs use the archive in the cache, checked again. Every gate run, and keyturn's own tests of the gate, run the scan.
- The gate no longer prints `NOT SCANNED: secrets` for the whole scan, only for the binary files it could not read. Its log marks each check that is a security scan with its kind (`scan`). `security-review` gets the `secrets` line with the other scan results: in Claude Code, `run_role.py` runs the gate on the range itself and gives the role those lines. `deliver` stops on a `FAIL secrets` line and on the push's exit 3.
- Every push of a task runs the scan, which takes seconds on a task's commits, and needs the scanner installed (the first push on a machine downloads it).
- `resume` has one more decision of the maintainer: a step done again after a secret.
- A test whose fixed value looks like a real secret fails, and the developer changes it.
- A finding that is not a secret also fails, until the maintainer lets it through with an ADR. That costs the maintainer a step, which the protection is worth.
- Known gaps, listed in `gates/README.md`:
  - A secret of a kind that no rule of the pinned version knows passes, and so does a value that a generic rule's own filter leaves out by its line or its kind of file.
  - The history before the base is not scanned by a task, only once, by hand, at setup.
  - A file Git takes for binary is named, not scanned.
  - The Sigstore signature of this pin was not verified, and the probe of later pins is #135.
- Risks that stay:
  - A pinned version that is itself malicious is not stopped: the pin and its checksum say only that the archive is the one released, and it runs on every task.
  - The scanner runs with no sandbox, with the rights of the person or CI job that runs the gate, as every check of the gate does: #119 is where that is addressed.
- Moving the pin is a pull request to keyturn that checks the new release as ADR 0054 and ADR 0120 say, with a new plugin version.
