# 0135. The browsers QA's tests drive run outside the tool's sandbox, in an OS sandbox of their own, started with the person's session, and the tests stay inside

- Status: accepted; in "The browsers' sandbox", that the profile denies reading the home folder with no exception but the runtime's folder and the server's own superseded by [0145](0145-the-browsers-sandbox-lets-the-server-look-up-the-folders-above-its-own.md) (the folders above them may be looked up, for their metadata only); that the script asks for the browser tool's version, read from the lock file, on its own at the start of a session superseded by [0150](0150-a-project-s-environment-is-pinned-in-its-profile-and-installed-the-same-way-locally-and-in-ci.md) (it is pinned in the profile and asked in the same stop, after the script's checks); that the browser tool comes only from npm's registry at a URL fixed in the script superseded by [0154](0154-the-tool-for-each-check-is-chosen-recorded-probed-and-fixed-per-project.md) (from the source the profile gives and the maintainer approved, URL included; npm's stays for Playwright until a second tool is needed)
- Date: 2026-12-30
- Supersedes: in [0069](0069-qa-checks-the-screens-end-to-end-in-a-browser.md), "The browser": that QA downloads the browsers, when the agents run in the sandbox (the script that starts the person's session does, outside it)

## Context

QA checks a deliverable's screens in a real browser ([ADR 0069](0069-qa-checks-the-screens-end-to-end-in-a-browser.md), [ADR 0082](0082-qa-checks-every-named-browser-the-tool-runs.md)). Inside Claude Code's sandbox on macOS ([ADR 0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md)), Playwright's Chromium did not start: `bootstrap_check_in org.chromium.Chromium.MachPortRendezvousServer.<pid>: Permission denied`. That is a registration of a Mach service. `sandbox.network.allowMachLookup` allows only looking services up, and with `["org.chromium.Chromium.MachPortRendezvousServer.*", "*"]` Chromium failed the same way. The documentation, read on 2026-12-30, has no setting that allows a registration. Running the test runner outside the sandbox (`excludedCommands`) would take the tests and the deliverable they start out of it too.

Playwright can drive a browser that runs in another process: `playwright run-server` serves browsers over a WebSocket, and the test runner connects to it when `PW_TEST_CONNECT_WS_ENDPOINT` is set. What Playwright's documentation says (playwright.dev, `docs/docker` and the `BrowserType` API, read on 2026-12-30): "The Playwright Server has no authentication", and a client that can reach it "gets full control of the browsers and can act as the user that runs the server"; serve it at an unguessable path; the client's and the server's versions must match. In Playwright's source (`filterLaunchOptions` in `playwright-core`), a server started without `--unsafe` drops a client's `executablePath`, `args`, `ignoreDefaultArgs`, and `chromiumSandbox`, and keeps `channel`, `headless`, `proxy`, `slowMo`, and `timeout`. After it launches the browser, the connection may not launch another (`denyLaunch`).

What was tried, with Playwright 1.65.1 on macOS 27.2.1. The tests ran inside Claude Code's sandbox, with `PW_TEST_CONNECT_WS_ENDPOINT` and `PW_TEST_CONNECT_EXPOSE_NETWORK='<loopback>'`, against a server on `127.0.0.1` at a path of 32 random characters. Each check of a file used a file made for the trial, never a real credential.

- **The server with no sandbox of its own.** Chromium, Firefox, and WebKit each opened a page served on `localhost` by the tests, and took a screenshot. Each also opened, through `file://`, a file the sandbox hid from the tests, and reached a host the sandbox does not allow (`https://example.com`, 200). A client that sent `executablePath: /bin/echo` and an argument that opens a debugging port got the normal Chromium, and the port stayed closed.
- **The server in an OS sandbox of its own.** The server was started with `sandbox-exec` and a profile written for the trial. It allowed everything by default, so that the browsers can register their Mach services. It denied reading and writing the person's home folder, except the runtime's folder (read only) and the server's own folder (the tool, the browsers, and its home and temporary folders). It denied the project's folder, `~/.keyturn/`, and a folder hidden for the trial. It allowed outgoing connections to `localhost` only. The tool was installed from `https://registry.npmjs.org/` outside the project, with no `.npmrc` read and no install script run.
  - Chromium opened the page and took the screenshot. It reached none of four files (in the home folder, in `~/.keyturn/`, in the project, and in the hidden folder), and not `https://example.com`. Nothing changed when the client set a `proxy` of its own, or chose a branded browser with `channel` (`chrome`, `msedge`), which then started, confined the same way.
  - WebKit opened the page and took the screenshot, but read all four files. Its networking runs in XPC services, which launchd starts outside the profile.
  - Firefox did not start (`Could not find profile folder`). It looks for its folder in the home folder, which holds the person's own Firefox profiles and their saved passwords, so that folder was not opened to it.
- **What the sources say about `sandbox-exec`.** Apple's manual page on macOS 27.2.1 says: "sandbox-exec – execute within a sandbox (DEPRECATED)". Claude Code's sandbox uses the same mechanism: its documentation (`sandbox-environments`) speaks of "the same Seatbelt or bubblewrap isolation that the built-in Bash sandbox uses", and the README of Anthropic's `sandbox-runtime` says it uses "`sandbox-exec` on macOS, `bubblewrap` on Linux".

## Options considered

1. **The browsers outside the tool's sandbox, in an OS sandbox of their own, and the tests inside.** The tests and the deliverable stay in the tool's sandbox. The browsers run, but reach no file of the person's and no host but the machine itself. It works only for a browser that stays inside its profile.
2. **The same, with no OS sandbox around the browsers.** All three browsers run, but any test can have them read the person's files, credentials the tool's sandbox hides included, and send them anywhere.
3. **The test runner outside the sandbox (`excludedCommands`).** The tests, the deliverable, and everything they start run with all of the person's access.
4. **No browser tests on macOS; Linux or a virtual machine for them.** Nothing is weakened, but QA cannot check the screens on the machine the maintainer works on.

## Decision

Option 1, by the maintainer's decision, for the browsers that stay inside their own sandbox: on macOS, Chromium.

- **The rule, for any tool.** "Guardrails" 4 says: when the tool's sandbox keeps a browser from running, the browser runs outside it, in an OS sandbox of its own that keyturn writes, and the tests and the deliverable stay inside. Only a browser that a trial showed to stay inside that sandbox is used. The browsers are started with the person's session, never by an agent. The rule names no browser tool; a profile says how its tool does it.
- **The browsers' sandbox.** On macOS, the server runs under `sandbox-exec`, with a profile in the adapter:
  - it allows by default what it does not deny, so that the browsers can register their Mach services;
  - it denies reading and writing the person's home folder, except the runtime's folder (read only) and the server's own folder (the tool, the browsers, and the server's own home and temporary folders);
  - it denies the project's folder, `~/.keyturn/`, and every credential location of [ADR 0136](0136-the-sandbox-hides-the-credential-locations-too.md) outside the home folder;
  - it allows outgoing connections to `localhost` only.

  On Linux, `bubblewrap` is to do the same. That is not tried, and until it is, no browser runs this way on Linux.
- **Installing the tool.** The script that starts the person's session ([ADR 0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md)) installs the browser tool, outside the tool's sandbox:
  - from the official registry's URL, fixed in the script (for npm, `https://registry.npmjs.org/`), never from a source that a configuration names: it reads no `.npmrc` of the project's or the person's, and no configuration variable of the environment;
  - into a folder outside the project, which neither the agents' commands nor their file tools can write;
  - without running any install script;
  - at a version and integrity hash the maintainer approved, and checks what it installed against them. They are kept in the project's sandbox file under `~/.keyturn/` ([ADR 0133](0133-the-sandbox-s-network-allow-list-keyturn-s-hosts-and-the-project-s.md), [ADR 0137](0137-the-usage-records-are-out-of-the-agents-reach.md)), never read from the project's lock file alone, which the agents can change, version and hash together. The script shows the maintainer the lock file's version and hash and asks yes or no; the maintainer never edits the file. It never runs the tool from the project's `node_modules`.

  It then downloads the browsers it uses, with the same check of their source as the profile says, into the server's own folder. It starts the server, without `--unsafe`, on `127.0.0.1` at a new random path, and gives the session the address. It starts no server when the lock file does not name the tool yet, or names another version than the approved one.
- **When it is checked.** A server whose version is not the one the lock file names counts as none. In a task whose design has screens, `deliver` checks for a server at that version as early as it can know the version. That is at the start of the task, and of each resume, when the lock file already names the tool. Otherwise it is right after `conventions` has committed the lock file, which happens only the first time in a new project. When no server runs, `deliver` stops for the maintainer. The maintainer either approves the version and starts the session again with the script, and `resume` goes on, or says to go on without the browsers.
- **QA** runs the tests as before, in the browsers that are used, connected through the address the session has. QA downloads no browser inside the tool's sandbox. When there is no server, or it cannot be reached, the browser is a missing test environment, as ADR 0069 says: the criteria are `not tested`, and the test report says that the screens were not checked.
- **The browsers that are not used.** On macOS, Firefox did not start, and WebKit read files outside its sandbox, so neither is a browser the tool can run there. A named Firefox or Safari is then handled as [ADR 0082](0082-qa-checks-every-named-browser-the-tool-runs.md) handles a browser the tool does not support: the criterion is `partly tested`, and the test report says that the browser was not checked, for the client to check.
- **The profiles.** The `react-spa` profile's `README.md` says how it is done with Playwright: the server, the variables, the versions that must match, and which browsers stay inside their sandbox. A project's own profile says it for its tool.
- **What is said.** The delivery report of a task whose tests used the browser server says, under "What was not verified", that the browsers ran outside the tool's sandbox, in a sandbox of their own, with the risks below.

## Reasons

- The tests and the deliverable, which the agents write, stay inside the tool's sandbox. Only the browser runs outside, and its own sandbox keeps it from the person's files and from the network. Neither the agents nor the project's code supply the browser.
- Without a sandbox around the browsers (option 2), any test could use the browser to read the credentials the tool's sandbox hides, and send them anywhere. The tool's sandbox would then protect nothing in a project with screens.
- Options 3 and 4 either take everything QA runs out of the sandbox or leave the screens unchecked on the maintainer's machine.
- The tool comes from a fixed source, at an approved version, into a folder the agents cannot write. So the program that runs outside the tool's sandbox stays out of the agents' hands, and Playwright drops the launch options that would change it.
- Using only the browsers a trial showed to stay inside follows the same rule as every other exception: nothing is relied on that has not been shown to hold.

## Consequences

- **Risks that remain.**
  - The browsers' profile allows by default what it does not deny. A browser can read and write what lies outside the home folder and is open to the person, such as the system's files and the shared temporary folders.
  - A browser can reach any service on the machine itself, and any Mach service. Such a service may act outside the profile, as WebKit's did.
  - Anything that knows the address controls the browsers, with no authentication, and every sandboxed command can read the address from the environment.
  - A client still chooses `channel` (a branded browser installed on the machine, which then runs confined the same way), `headless`, and a `proxy`, which cannot reach beyond the machine.
- **Apple has deprecated `sandbox-exec`.** It still works on macOS 27.2.1. Claude Code's own sandbox is built on the same mechanism, so if Apple removed it, both would stop working together. The trial in `docs/trying-locally.md` is run again on each new macOS release.
- On macOS, a named Firefox or Safari is left to the client's check until a trial shows it confined.
- A project without screens starts no server, and keeps the whole sandbox.
- The next pull request of #119 brings the script, the profile for `sandbox-exec`, the checks in `deliver`, the profile's text, and the trial. ADR 0069's check of where the browsers come from moves into the script unchanged.
