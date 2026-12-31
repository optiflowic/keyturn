# 0144. The agents' sandbox allows binding local ports

- Status: proposed
- Date: 2026-12-31

## Context

ADR 0135 keeps the tests and the deliverable inside Claude Code's sandbox, and has the browser, outside it, open the deliverable on the machine itself. The deliverable, and a test's own small server, then listen on a local port. In the trial of the browser server (macOS, Claude Code's sandbox as `environment-settings.json` set it), a Node.js server in a sandboxed command could not listen on `127.0.0.1`: `listen EPERM: operation not permitted`. Claude Code's documentation (`sandbox-reference`, read on 2026-12-30) has `sandbox.network.allowLocalBinding` for that, on macOS only. The trials of #119 had it on, and `environment-settings.json` left it out.

## Options considered

1. **Turn `allowLocalBinding` on in `environment-settings.json`.** The deliverable and the tests listen on local ports, as QA needs.
2. **Leave it off.** No sandboxed command listens on a port, so QA cannot run a deliverable that serves anything, with or without a browser.

## Decision

Option 1. `environment-settings.json` sets `sandbox.network.allowLocalBinding` to `true`. On Linux the setting does not apply.

## Reasons

- QA checks a deliverable through its interfaces, and a web deliverable serves on a port. Without it, every check of the screens is `not tested`.
- It opens listening only. Outgoing connections still go through the sandbox's proxy, to the allowed hosts alone.

## Consequences

- Any process on the machine can connect to a port a sandboxed command listens on while it runs, as with any local development server. The delivery report's list of what the sandbox does not stop gains nothing new: the browser server's line (ADR 0135) already says that the machine's own services are reachable.
- `check_settings.py` does not require it: without it, the tests that serve fail, and QA reports a missing test environment.
