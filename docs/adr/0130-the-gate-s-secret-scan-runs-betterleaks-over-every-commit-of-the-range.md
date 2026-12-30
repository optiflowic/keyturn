# 0130. The gate's secret scan runs Betterleaks over every commit of the range, and only the maintainer lets a finding through

- Status: proposed
- Date: 2026-12-30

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
2. **Betterleaks 2.0.3** (2026-12-16, MIT), by the author of Gitleaks. It found all six, and it named the AWS key `aws-access-token` when the key was in AWS's own alphabet. Its release publishes checksums with a Sigstore signature. Its help says that it never loads a config file from the repository it scans, never loads an ignore file unless one is passed, and checks what it finds against a provider only when asked to. `--no-allow-signatures` turns off its markers on a line (such as `betterleaks:allow`).
3. **TruffleHog 3.101.0** (2026-12-22, AGPL-3.0). It found all six. By default, it checks each secret it finds against the provider's API, so a run sends the secret over the network unless `--no-verification` is given. Its release publishes checksums signed with cosign.
4. **Kingfisher 2.25.0** (2026-12-22, Apache-2.0). It found five of the six: it missed the AWS key pair in the YAML file. Its release has a SLSA provenance attestation, which `gh attestation verify` checked, and no checksums file.

## Decision

Option 2, Betterleaks 2.0.3, run as below.

- **The pin.** `gates/scanners.json` pins Betterleaks 2.0.3: its archive's URL and a SHA-256 for each platform the gate may be run on (macOS and Linux, on arm64 and amd64). Every project runs this scan, so all four are pinned. The values come from the release's `checksums.txt`. The archives downloaded for this decision matched it. Its Sigstore signature is not verified: it matched the public key of the certificate in `checksums.txt.sigstore.json`, which names the release workflow `https://github.com/betterleaks/betterleaks/.github/workflows/release.yml@refs/tags/v2.0.3`, but the certificate's chain to Sigstore's root and its transparency-log entry were not checked (cosign was not installed), and without them the match proves nothing. The gate installs it as ADR 0120 says, and records `betterleaks 2.0.3` with the tools' versions.
- **What it scans.** `betterleaks git` on the repository, over `<base>..<head>`: every commit in the range, with merges and commit messages, whatever path a file has (not only the parts), and also a secret that a later commit removes. Not the history before the base, which an earlier task already checked. It runs in the gate's small environment with an empty home folder ([ADR 0089](0089-gate-runs-every-check-in-the-same-minimal-environment.md)), with no check against providers, so nothing is sent.
- **What the gate passes.** The gate passes the scanner's flags itself: `--redact`, no size limit on a file (`--git-max-blob-mib=0`), and `--no-allow-signatures`. It also passes the rules: the pinned version's own (`betterleaks config show toml`), without its `prefilter`, which skips whole paths before any rule runs (in the trial: `node_modules/`, images, `go.sum`, and lock files). Nothing in the repository can change them, and the scanner reads no config or ignore file from the repository.
- **Failing closed.** The `secrets` check fails on any finding. A scan that is not complete stops the gate (exit 2), so that a `FAIL secrets` line always means a secret was found. A scan is not complete on an exit code other than 0 or 1, on any line in the scanner's log other than its count of findings, and on a report that does not say the scan was complete, by the pinned version, with as many findings as it lists. A line in the scanner's log can be, for example, a file it skipped because of its size, which the trial showed it does with a warning and exit 0.
- **What it prints.** Each finding is named by its rule, its file and line (or "a commit message"), and its commit, on the `FAIL secrets` line and in the log, never by its value. The scanner's report stays in the run's temporary folder, which is removed when the run ends.
- **Letting a finding through.** Only the maintainer can let a finding through. They add the finding's fingerprint (the SHA-256 that Betterleaks gives the value, not the value) to `keyturn/secret-scan-ignore.txt` in the project, outside a task, with an accepted ADR of the project that says why. The gate reads that file at the base, and protects it for every role, `conventions` too, as a profile's `scan_ignores` (ADR 0104). No folder, file name, or rule is ever ignored as a whole.
- **Fixed test values.** A test's fixed credential is a value that does not look like a real one (for example, `test-key`). One that the scan finds fails like any other, and the developer changes the value. Tests get no exception, so that no folder or name can hide a real secret.
- **After a finding.** No later commit takes a secret out of the range, so `deliver` stops at the first `FAIL secrets` line and leaves it to the maintainer, never sending it back to the developer. The maintainer revokes the secret first, then decides how the task goes on. `gates/README.md` says how.

## Reasons

- Betterleaks found every planted secret. It is kept up by the author of the most used tool of its kind, now that Gitleaks gets only security patches. Its defaults suit a gate: nothing in the scanned repository configures it, and nothing is sent unless asked.
- Its checksums are signed, so the probe of a later pin (ADR 0120) can check more than the checksum. Gitleaks's checksums are not signed.
- TruffleHog sends what it finds by default, and a flag left out would leak the secret to a third party. Kingfisher missed one of the six.
- Scanning every commit, and failing on anything incomplete, gives no way around the scan: removing the value later, putting it outside a part, in a commit message, or in a file too large to scan.
- One ignore file, read at the base and changed only by the maintainer, keeps the developer from letting a finding through. A fingerprint names one value, not a place, so it lets nothing else through.

## Consequences

- `gates/gate.py` installs Betterleaks on its first run on a machine, which needs network access to GitHub's release host. Later runs use the archive in the cache, checked again. Every gate run, and keyturn's own tests of the gate, run the scan.
- The gate no longer prints `NOT SCANNED: secrets`. Its log marks each check that is a security scan with its kind (`scan`). `security-review` gets the `secrets` line with the other scan results: in Claude Code, `run_role.py` runs the gate on the range itself and gives the role those lines. `deliver` stops on a `FAIL secrets` line.
- A test whose fixed value looks like a real secret fails, and the developer changes it.
- A finding that is not a secret also fails, until the maintainer lets it through with an ADR. That costs the maintainer a step, which the protection is worth.
- Known gaps, listed in `gates/README.md`:
  - A secret of a kind that no rule of the pinned version knows passes, and so does a value that a generic rule's own filter leaves out by its line or its kind of file.
  - The history before the base is not scanned.
  - A file Git takes for binary (a NUL byte near its start, or UTF-16 text) gets no patch, so its content is not scanned: open, for the maintainer's decision.
  - The Sigstore signature of this pin was not verified, and the probe of later pins is #135.
- Moving the pin is a pull request to keyturn that checks the new release as ADR 0054 and ADR 0120 say, with a new plugin version.
