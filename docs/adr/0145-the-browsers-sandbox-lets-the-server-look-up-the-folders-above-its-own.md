# 0145. The browsers' sandbox lets the server look up the folders above its own, for their metadata only

- Status: proposed
- Date: 2026-12-31
- Supersedes: in [0135](0135-browsers-run-outside-the-sandbox-and-the-tests-stay-inside.md), "The browsers' sandbox": that the profile denies reading the home folder with no exception but the runtime's folder and the server's own

## Context

ADR 0135 has the browser server's profile for `sandbox-exec` deny reading and writing the person's home folder, except the runtime's folder (read only) and the server's own folder. The start script keeps the server's folder under `~/.keyturn/browsers/`, which no agent can write (ADR 0137). With the profile written that way, Node.js did not start: `EPERM: operation not permitted, lstat '/Users/<name>'`. A program resolving its own path looks up each folder above it, and the profile denied looking up the home folder itself. The trial of ADR 0135 had the server's folder outside the home folder, so it did not meet this.

## Options considered

1. **Allow `file-read-metadata` of each folder from the home folder down to the server's and the runtime's folders, by exact path (`literal`).** The program can look those folders up; it cannot list them or read what is in them.
2. **Keep the server's folder outside the home folder** (for example, in the system's temporary folders). Every process of the person's could write it, so the program that runs outside the agents' sandbox would no longer be out of reach.

## Decision

Option 1. The profile in `adapters/claude/browser-server.sb` gets one `(allow file-read-metadata (literal ...))` rule for each folder from the home folder down to the server's and the runtime's folders, the folders themselves excluded, placed after the denials of the project, `~/.keyturn/`, and the credential locations.

## Reasons

- Metadata is what `stat` gives: the folder's kind, size, owner, and times, never the names in it or the contents of a file.
- The folders are named by exact path, so no other folder of the person's is opened.

## Consequences

- A browser can learn that those folders exist, and their times. In the trial (Chromium, Playwright 1.65.1, macOS 27.2.1), it still read no file in the home folder, in `~/.keyturn/`, or in the project.
