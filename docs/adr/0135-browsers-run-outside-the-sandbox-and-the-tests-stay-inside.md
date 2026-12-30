# 0135. The browsers QA's tests drive run outside the sandbox, started with the person's session, and the tests stay inside

- Status: accepted
- Date: 2026-12-30
- Supersedes: in [0069](0069-qa-checks-the-screens-end-to-end-in-a-browser.md), "The browser": that QA downloads the browsers, when the agents run in the sandbox (the person's session start does, outside it)

## Context

QA checks a deliverable's screens in a real browser ([ADR 0069](0069-qa-checks-the-screens-end-to-end-in-a-browser.md), [ADR 0082](0082-qa-checks-every-named-browser-the-tool-runs.md)). Inside Claude Code's sandbox on macOS ([ADR 0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md)), Playwright's Chromium did not start: `bootstrap_check_in org.chromium.Chromium.MachPortRendezvousServer.<pid>: Permission denied`. That is a registration of a Mach service. `sandbox.network.allowMachLookup` allows only looking services up, and with `["org.chromium.Chromium.MachPortRendezvousServer.*", "*"]` Chromium failed the same way. The documentation, read on 2026-12-30, has no setting that allows a registration. Running the test runner outside the sandbox (`excludedCommands`) would take the tests and the deliverable they start out of it too.

Playwright can drive a browser that runs in another process: `playwright run-server` serves browsers over a WebSocket, and the test runner connects to it when `PW_TEST_CONNECT_WS_ENDPOINT` is set. What Playwright's documentation says (playwright.dev, `docs/docker` and the `BrowserType` API, read on 2026-12-30): "The Playwright Server has no authentication", and a client that can reach it "gets full control of the browsers and can act as the user that runs the server"; serve it at an unguessable path; the client's and the server's versions must match.

What was tried, with Playwright 1.65.1 on macOS: the server ran outside the sandbox, listening on `127.0.0.1` only, at a path of 32 random characters. The tests ran inside, with `PW_TEST_CONNECT_WS_ENDPOINT` and `PW_TEST_CONNECT_EXPOSE_NETWORK='<loopback>'`.

- In Chromium, Firefox, and WebKit, a test opened a page served by a server the test started inside the sandbox on `localhost`, and took a screenshot.
- The browsers, which run outside, opened a file through `file://` that the sandbox hid from the tests, and reached a host the sandbox does not allow (`https://example.com`, 200).
- What a client can change. In Playwright's source (`filterLaunchOptions` in `playwright-core`), a server started without `--unsafe` drops a client's `executablePath`, `args`, `ignoreDefaultArgs`, and `chromiumSandbox`, and keeps `channel`, `headless`, `proxy`, `slowMo`, and `timeout`. After it launches the browser, the connection may not launch another (`denyLaunch`). Tried: a client that sent `executablePath: /bin/echo` and an argument that opens a debugging port got the normal Chromium, and the port stayed closed. A client that asked for `electron` was refused.

## Options considered

1. **The browsers outside, through Playwright's server, and the tests inside.** The tests and the deliverable stay in the sandbox. The browsers run as the person, with the person's files and network.
2. **The test runner outside the sandbox (`excludedCommands`), only for a project with screens and with the maintainer's approval.** It works as it is, but the tests, the deliverable, and everything they start run with all of the person's access, and compound commands stay inside.
3. **No browser tests on macOS; Linux or a virtual machine for them.** Nothing is weakened, but QA cannot check the screens on the machine the maintainer works on.

## Decision

Option 1, by the maintainer's decision.

- **The rule, for any tool.** "Guardrails" 4 says: when the sandbox keeps a browser from running, the browser runs outside it, and the tests and the deliverable stay inside. The browsers are started with the person's session, never by an agent. The rule names no browser tool; a profile says how its tool does it.
- **Started with the session.** The script that starts the person's session ([ADR 0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md)), outside the sandbox, installs the browser tool at a version and integrity hash the maintainer approved, into a folder the sandbox cannot write. The approved version and hash are in the project's sandbox file under `~/.keyturn/` ([ADR 0133](0133-the-sandbox-s-network-allow-list-keyturn-s-hosts-and-the-project-s.md), [ADR 0137](0137-the-usage-records-are-out-of-the-agents-reach.md)), never read from the project's lock file alone, which the agents can change, version and hash together. The script shows the maintainer the lock file's version and hash to approve, and starts no server while the two differ. It never runs the tool from the project's `node_modules`, which the agents can change too. It downloads the browsers the task needs, with the same check of their source as the profile says. It then starts the server on `127.0.0.1` at a new random path, and gives the session the address. A browser the server runs is never one an agent could write. It starts no server when the project's lock file does not name the tool yet, or names another version than the approved one.
- **QA** runs the tests as before. They connect to the server through the address the session has. A server whose version is not the one the lock file names at the tested commit counts as none.
- **Before `qa`.** In a task whose design has screens, `deliver` checks, before the `qa` step, that a server runs at the version the lock file names, and stops for the maintainer when none does (in a new project, the first time is after `conventions` has committed the lock file). The maintainer approves the version, starts the session again with the script, and `resume` goes on; or says to go on without it. When there is no server, or it cannot be reached, the browser is a missing test environment, as ADR 0069 says: the criteria are `not tested`, and the test report says that the screens were not checked. QA downloads no browser inside the sandbox.
- **The profiles.** The `react-spa` profile's `README.md` says how it is done with Playwright: the server, the variables, and the versions that must match. A project's own profile says it for its tool.
- **What is said.** The delivery report of a task whose tests used the browser server says, under "What was not verified", that the browsers ran outside the sandbox, as the person, with the risks below.

## Reasons

- The tests and the deliverable, which the agents write, stay inside the sandbox. Only the browser, which neither the agents nor the project's code supply, runs outside.
- Options 2 and 3 either take everything QA runs out of the sandbox or leave the screens unchecked on the maintainer's machine.
- A server started with the person's session, from files the agents cannot write, keeps the program that runs outside out of the agents' hands. Playwright drops the launch options that would change it.

## Consequences

- **Risks that remain.** A test can have the browser read any file the person can read (`file://`), and send what it reads to any host, since the browser's network is not the sandbox's. Anything that knows the address controls the browsers, with no authentication: every sandboxed command can read it from the environment. A client still chooses `channel` (a branded browser installed on the machine, which then runs with a new profile), `headless`, and a `proxy`. So, for a task with screens, the sandbox does not keep the person's files and network from an agent that drives the browser to reach them. Narrowing what the browser may open (a server that launches the browser itself, with a proxy and options the client cannot change) is left to a follow-up issue.
- A project without screens starts no server, and keeps the whole sandbox.
- The session start step, the profile's text, and the trial come in the next pull request of #119. ADR 0069's check of where the browsers come from moves into that step unchanged.
- On Linux, a browser may run inside the sandbox (Playwright already passes `--no-sandbox` to Chromium); not tried. Until a trial shows it does, the sandbox is taken to keep it from running there too, and the same server is used.
