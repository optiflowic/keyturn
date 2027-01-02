# 0133. The sandbox's network allow list is keyturn's hosts, tried, and the hosts the project's own tools need, approved by the maintainer

- Status: accepted; that the script asks for each host on its own at the start of a session superseded by [0150](0150-a-project-s-environment-is-pinned-in-its-profile-and-installed-the-same-way-locally-and-in-ci.md) (they are asked in one stop, after the script's checks)
- Date: 2026-12-30

## Context

With `sandbox.network.strictAllowlist` on ([ADR 0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md)), a sandboxed command reaches only the hosts listed in `sandbox.network.allowedDomains`. Some hosts every task needs, whatever its stack. Others depend on the project's tools: a package registry, a module proxy. keyturn names no language in its own rules ([ADR 0127](0127-every-project-gets-its-own-profile-and-conventions.md)), so it cannot list a stack's hosts for every project.

What the documentation says, read on 2026-12-30:

- An entry matches only the host it names, so a host that a download is redirected to must be listed too. An entry without a port matches every port.
- "A command can send anything it reads to a host you allow, so avoid broad hosts such as `github.com`."
- The proxy checks host names, which can leave room for domain fronting.
- Under `strictAllowlist`, Claude Code ignores a repository's allowlist entries.
- On macOS, `gh` and other Go programs fail to verify TLS in the sandbox, because it blocks the system's TLS trust service. `sandbox.enableWeakerNetworkIsolation` opens that service (`com.apple.trustd.agent`) to sandboxed commands. The documentation says it is meant for a MITM proxy with a custom CA, and that it "reduces security by opening a potential data exfiltration path through the trust service". For other cases, it suggests listing the failing tools in `excludedCommands`, which runs them outside the sandbox.

What was tried, on macOS, inside the sandbox:

- The gate's secret scanner downloads from `github.com`, which redirects to `release-assets.githubusercontent.com` (seen in the `Location` header of the release URL, and downloaded through both).
- `git` over HTTPS reached `github.com`, `gh` reached `api.github.com`, and `claude -p` (as `run_role.py` starts it, [ADR 0108](0108-reviews-and-back-translations-run-in-a-separate-process.md)) reached `api.anthropic.com`. The last also tried `mcp-proxy.anthropic.com` and a host for its logs, which were refused; its result still came back.
- `gh` failed TLS verification as the documentation says. With `SSL_CERT_FILE=/etc/ssl/cert.pem`, it reached `api.github.com` without `enableWeakerNetworkIsolation` (the request was answered with 401 for a token made up for the trial, after TLS).

## Options considered

1. **keyturn's hosts in the adapter, and each project's in the project, with the maintainer's approval.** keyturn lists only what its own steps need. A project's hosts are decided where its tools are.
2. **Every host written by the person by hand.** Nothing to build, but each person finds the hosts by trial and error, and nothing records why a host is there.
3. **One broad list for every stack in the adapter.** Easy to start with, but it opens hosts a project does not use, and keyturn would name languages again.

## Decision

Option 1, by the maintainer's decision.

- **keyturn's hosts.** `adapters/claude/environment-settings.json` lists only the hosts keyturn's own steps need, each one tried: `github.com` and `api.github.com` (Git and the GitHub CLI), `release-assets.githubusercontent.com` (the gate's scanner downloads, redirected from `github.com`), and `api.anthropic.com` (`run_role.py`). A host goes in only after it has been seen in use, a redirect target included. When a release moves to another host, the trial in `docs/trying-locally.md` finds it.
- **The project's hosts.** The hosts the project's tools need (its package registries, module proxies, and the like) are decided with those tools, when the project's environment is decided (#133, #134), and approved by the maintainer. The maintainer approves each one when the script that starts the session shows it and asks yes or no. The script keeps the approved hosts in the project's sandbox file under `~/.keyturn/`, which neither the agents' commands nor their file tools can write ([ADR 0137](0137-the-usage-records-are-out-of-the-agents-reach.md)). The maintainer never edits that file. The script adds the hosts to the session's settings ([ADR 0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md)). #133 and #134 decide how the choice of the project's tools proposes them. Until then, each of keyturn's two profiles names the hosts its tools use, tried, in its `README.md`, and the script offers those of the project's profiles for approval.
- **TLS for `gh` on macOS.** On macOS, the settings set `SSL_CERT_FILE` to the system's certificate file (`/etc/ssl/cert.pem`), so that `gh` verifies TLS inside the sandbox. `enableWeakerNetworkIsolation` is not used, and `gh` is not excluded from the sandbox. The gate passes `SSL_CERT_FILE` on to its checks already ([ADR 0089](0089-gate-runs-every-check-in-the-same-minimal-environment.md)).

## Reasons

- keyturn can only vouch for the hosts its own steps use. The project's tools are chosen per project, so their hosts belong to the same decision and the same approval.
- A redirect target that is not listed makes a download fail, so listing only what was seen in use keeps the list both short and complete.
- `SSL_CERT_FILE` lets `gh` work without opening the trust service, and without running `gh` outside the sandbox, where it could read the person's own GitHub login.

## Consequences

- `github.com` is a broad host: a command can send what it reads to any repository there that the token can write to, or to any public endpoint on it. The sandbox does not close that; the agents' token, scoped to the project's repositories, limits what can be written. The delivery report lists the allowed hosts.
- Domain fronting through an allowed host is not closed.
- A project with no approved hosts yet cannot install its packages inside the sandbox. The task stops with the refused host named, rather than going on without the check.
- The adapter's file, the profiles' `README.md` files, and the trial come in the next pull request of #119.
- `SSL_CERT_FILE` is set for the whole session, as the environment of ADR 0088 is. A program that reads it uses the system's certificates, which are the ones it would use anyway on macOS. It is set on macOS only: on Linux the file is elsewhere or missing, Go programs read the system's files without it, and a wrong path would break TLS for every program that reads the variable. The script that starts the session sets it on macOS only ([ADR 0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md)).
