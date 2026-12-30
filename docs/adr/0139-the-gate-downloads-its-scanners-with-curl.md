# 0139. The gate downloads its scanners with curl, over HTTPS only, with a fixed number of tries

- Status: accepted
- Date: 2026-12-30

## Context

The gate installs each scanner from a release it pins, downloading the archive into its cache when it is missing or does not match, and checking it against the pinned SHA-256 on every run ([ADR 0120](0120-the-gate-installs-each-scanner-from-a-pinned-checked-release.md)). It downloads with Python's `urllib`. `task_branch.py push` installs the same scanner to scan before it pushes.

Inside Claude Code's sandbox ([ADR 0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md)), connections go through the sandbox's proxy. Tried on macOS with Betterleaks 2.0.3 (11,140,897 bytes): `urllib` stopped short of the end in 4 of 5 downloads (`IncompleteRead`, 1 to 34 KB missing), and the gate stopped twice on a wrong checksum, which was a cut download. `curl` got the whole archive every time, through the same proxy, from the same hosts. Outside the sandbox, both got it whole.

## Options considered

1. **curl.** It worked every time in the trial, it is on macOS and on the CI runners, and it can refuse every protocol but HTTPS, redirects included. It is a program the gate needs besides Python and Git.
2. **`urllib`, tried again on a cut download.** No new program, but with 4 of 5 failing, a run would often need many tries, and the cause is not understood.
3. **The archive downloaded outside the sandbox once, by the person, into the cache.** No change to the gate, but every new pin, and every new machine or CI cache, needs a step by hand.

## Decision

Option 1, by the maintainer's decision.

- **How it downloads.** The gate runs `curl` by itself, with no configuration file of the person's (`--disable`, given first), following redirects (`--location`, at most 5, `--max-redirs 5`), only HTTPS for the URL and for every redirect (`--proto =https --proto-redir =https`), failing on an HTTP error (`--fail`), with the same time limit as now, into the same partial file in the cache. curl reports some short transfers as errors (one that ends before the length the server announced); the checksum catches those it does not.
- **Tries.** The gate's own loop, not curl's: up to 3 tries in all, on a failed or cut transfer or a download whose checksum does not match the pin (a server can end a response early without curl seeing it), and no more. Each try writes a new partial file, removed when the try fails. When all fail, the gate stops with exit 2 and the last error, as a failed download does now.
- **The checksum.** It is checked on every run, as ADR 0120 says, whether the archive was downloaded or found in the cache. A download is never trusted for having come over HTTPS.
- **No curl.** When `curl` is not on `PATH`, the gate stops with exit 2 and a setup error that names curl, and says that the scanner is downloaded with it. An archive already in the cache that matches its checksum needs no curl.
- `task_branch.py`, which uses the gate's installer, follows it unchanged.

## Reasons

- Only curl downloaded the archive whole inside the sandbox in the trial. A cut download fails safe on the checksum, but leaves the gate unable to run on a new machine.
- Refusing every protocol but HTTPS on redirects too keeps a redirect from sending the download over plain HTTP; the checksum would still catch a changed archive, but nothing is gained by allowing it.
- A fixed number of tries keeps a run from waiting on a host that is down.

## Consequences

- The gate needs curl, besides Python 3.9 or later and Git, when it downloads. `gates/README.md`, the gate's usage text, and `adapters/claude/README.md` say so.
- `gates/gate.py` and its tests change in the next pull request of #119: an HTTP URL, a redirect to HTTP, a failed download tried 3 times, a missing curl, and a cut download each have a test.
- `urllib` is no longer used for downloads. Why it was cut inside the sandbox is not known; if a later trial shows it works, nothing needs it back.
