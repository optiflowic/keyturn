# The gate

`gate.sh` runs a project's stack-profile checks and the guardrail checks on a Git range ([ADR 0028](../docs/adr/0028-gate-interface.md)); `gate.py`'s docstring lists every check. `conditions.sh` checks the merge conditions ([ADR 0046](../docs/adr/0046-acceptance-record-conditions-check-and-merge-script.md)). This file is about the gate's own secret scan, which is the same for every stack ([ADR 0130](../docs/adr/0130-the-gate-s-secret-scan-runs-betterleaks-over-every-commit-of-the-range.md)).

## The secret scan

The `secrets` check runs [Betterleaks](https://github.com/betterleaks/betterleaks) over every commit of the range, with merges and commit messages, on every path of the repository: the gate gives it the pinned version's own rules without the filter that skips whole paths, which the gate writes from `betterleaks config show toml` on each run. It fails on any finding, and on a scan that did not finish or skipped something. Each finding is named by its rule, file, line, and commit, never by its value.

The gate installs Betterleaks itself, from the release archive that `scanners.json` pins, checked against its SHA-256 on every run ([ADR 0120](../docs/adr/0120-the-gate-installs-each-scanner-from-a-pinned-checked-release.md)). The archive is kept in `~/.cache/keyturn-gate/scanners/` (or under `XDG_CACHE_HOME`). The first run on a machine downloads it from GitHub's release host.

Pinned now: Betterleaks 2.0.3, for `darwin_arm64`, `darwin_x64`, `linux_arm64`, and `linux_x64`.

- Release: <https://github.com/betterleaks/betterleaks/releases/tag/v2.0.3>
- Checksums: <https://github.com/betterleaks/betterleaks/releases/download/v2.0.3/checksums.txt>, signed in <https://github.com/betterleaks/betterleaks/releases/download/v2.0.3/checksums.txt.sigstore.json>

### Moving the pin

In a pull request to keyturn, with a new plugin version:

1. Take the newest stable release that is at least 7 days old ([ADR 0054](../docs/adr/0054-newest-stable-versions-checked-against-the-runtime.md)), and check it for supply-chain risks as that ADR says.
2. Download `checksums.txt`, its signature, and the four archives. Check each archive against `checksums.txt`, and the signature against the release workflow of `betterleaks/betterleaks` (for example, with `cosign verify-blob`).
3. Put the version and the four SHA-256 values in `scanners.json`. The gate's tests check that it still reads them.
4. Run the gate's tests: they plant fake secrets and check that each fails the gate.

### After a finding

A secret in any commit of the range stays in that commit, even after a later commit removes it. So `deliver` stops at a `FAIL secrets` line and leaves the task to the maintainer. The maintainer:

1. **Revokes the secret first**, at the service that issued it, and makes a new one if it is still needed. Do this even when nothing was pushed: the agents that ran the task, and their tool's logs, have read it.
2. Finds where it is from the `FAIL secrets` line: the file, the line, and the commit.
3. Decides how the task goes on. A role never rewrites a branch, and a force push of a pushed branch is not allowed.
   - If the task branch was not pushed yet (the gate runs before `deliver` pushes it, [ADR 0041](../docs/adr/0041-agents-push-task-branches-and-open-pull-requests.md)), the maintainer may take the commit out of the local branch themselves, and resume the task.
   - If it was pushed, the branch is not merged: the maintainer closes its pull request, and starts the work again on a new branch.

### Letting a finding through

Only for a value that is not a secret (for example, a public example key that a library's documentation uses). The maintainer, outside a task:

1. Writes an accepted ADR in the project that says what the value is and why it is not a secret.
2. Adds the finding's fingerprint to `keyturn/secret-scan-ignore.txt`, one per line. The fingerprint is the SHA-256 of the value, with no newline: `read -rs value && printf '%s' "$value" | shasum -a 256` prints it without the value going into the shell's history (the gate never prints it, nor the value). A SHA-256 of a short or guessable value can be reversed by trying values, which is why the file is only for values that are not secrets. It is not the value.

A fingerprint names a value, not a place: once it is in the file, that value passes in every file and every commit.

The gate reads that file at the base, never at the head, and protects it for every role, `conventions` too. A role's change to it fails the gate.

A test's fixed credentials ([ADR 0088](../docs/adr/0088-credentials-kept-from-agents-and-the-processes-they-start.md)) are values that do not look like real ones (for example, `test-key`). The developer changes one that the scan finds: tests get no exception.

### What it does not check

- A secret of a kind that no rule of the pinned version knows, and a value split up or encoded so that no rule matches it.
- What a rule leaves out on purpose: Betterleaks's generic rules (such as `generic-api-key` and `generic-password`) skip some values by what their line looks like, and a few of them by the kind of file. The gate takes out only the filter that skips whole paths before any rule runs (for example, `node_modules/`, `vendor/`, images, and lock files).
- A secret in a file's name, or in an author's or committer's name or email.
- A secret in a file that Git takes for binary (a NUL byte near its start, as in images, fonts, databases, and UTF-16 text): Betterleaks reads the commits' patches, and Git gives none for such a file. This is open, for the maintainer to decide (#270).
- What Git LFS keeps on its server: only the pointer is committed and scanned.
- An archive nested deeper than the scanner goes (8 levels), or encrypted.
- The history before the base, which an earlier task's gate checked.
- What is not committed: the gate checks only commits.
