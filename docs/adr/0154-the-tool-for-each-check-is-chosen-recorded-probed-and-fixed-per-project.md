# 0154. The tool for each check is chosen, recorded, probed, and fixed per project, and a new browser tool is used only after a one-command trial

- Status: proposed
- Date: 2027-01-02
- Supersedes: [0015](0015-dependency-kinds.md), [0135](0135-browsers-run-outside-the-sandbox-and-the-tests-stay-inside.md), and [0150](0150-a-project-s-environment-is-pinned-in-its-profile-and-installed-the-same-way-locally-and-in-ci.md) in part, as "The parts this replaces" names them; their status lines and index rows name these parts once this is accepted

## Context

#134: keyturn holds no list of tools. Each project's own profile names its tool for each check: formatting, lint, types, tests, how the tests are counted, and the forms of a suppression ([ADR 0127](0127-every-project-gets-its-own-profile-and-conventions.md), [ADR 0128](0128-conventions-researched-from-primary-sources-and-grown.md)). [ADR 0015](0015-dependency-kinds.md) decides which tools need the client's approval by their kind, with a kind for "development tools the stack profile names", approved by keyturn's profile; [ADR 0129](0129-what-a-project-s-adrs-record-about-its-profile-and-conventions.md) already lets a development tool recorded in the project's ADR go without the client's agreement. How the environment is pinned and approved is in [ADR 0150](0150-a-project-s-environment-is-pinned-in-its-profile-and-installed-the-same-way-locally-and-in-ci.md).

Two parts are open:

- **The browser tool.** QA's screen tests drive browsers, which run outside the agents' sandbox, in one of their own, only when a trial showed them to stay inside it ([ADR 0135](0135-browsers-run-outside-the-sandbox-and-the-tests-stay-inside.md)). The profile's `browser_server` field names a registry and a runtime (`npm` and `node`), but the start script takes the tool only from npm's registry, at a URL fixed in the script, and runs it with Node.js; the only tool tried is Playwright. A project that chooses another end-to-end tool has no way in, and nobody has tried whether its browsers stay inside.
- **Where the probe runs.** Each tool is probed for the ways around it with the checklist of #353, by a context that did not choose it (#135). That context runs in the sandbox too: it needs the tool's hosts allowed and the tool installed.

## Options considered

1. **The browser tool.**
   - **Generalize `browser_server`**: its source is a pinned archive (ADR 0150) or a package registry at a URL the profile fixes, and a new tool is used only after the maintainer has tried that its browsers stay in their sandbox; until then, the screens have no test environment ([ADR 0069](0069-qa-checks-the-screens-end-to-end-in-a-browser.md)). The mechanism names no tool, and whether something may run outside the agents' sandbox stays the maintainer's call.
   - **Only tools whose server has been tried** (today, Playwright), among which `conventions` chooses: keyturn treats one tool specially, against ADR 0127.
   - **The context that chose the tool tries it**: what runs outside the agents' sandbox would be tried by an agent, a weaker guard.
2. **Where the probe runs.**
   - **In a scratch clone, inside the project's session**, with the hosts and tools the maintainer approved for the project, after the stop in which they were approved.
   - **In a session of its own**, with its own sandbox file: the maintainer would approve the same items twice, and what is probed could differ from what runs.

## Decision

By the maintainer's decision: for 1, generalize `browser_server`, with the trial one command; for 2, a scratch clone inside the project's session.

- **Choosing.** `conventions` chooses one tool for each check, from current primary sources, with sources and dates, compared in the one ADR made with the profile (ADR 0129). In an existing project, it keeps the tool the project uses for a check. A tool the client named when they chose the development tools themselves (ADR 0153, proposed in #133) is taken for a check the project has no tool for. When the two differ, the project's tool stays: replacing it is a change of conventions (its ADR in the project), made only when the client asks for it as a change. A tool the package manager installs stays in the lock file, with its hashes, as ADR 0150 says; a tool with an official release archive is pinned in `environment`.
- **Recording.** The tool, its version, where it comes from, and the checks it runs are in the project's profile and its ADR. A development tool recorded there needs no client agreement, unless the client asked to be consulted on it (ADR 0129, [ADR 0074](0074-decisions-the-client-asked-to-be-consulted-on-need-agreement.md)); a dependency that ships in the deliverable keeps ADR 0015's rules.
- **Probing.** Before a tool is used, a context that did not choose it probes it with the checklist of #353, which names no language, in a scratch clone of the project made inside the project's session, with the hosts and the pins the maintainer approved for it. It runs after the stop that approved them (ADR 0150), never before: what it probes is what the gate and the agents run. It runs for every tool chosen for a check, after `conventions`' second commit (ADR 0153), also for one that needs no new pin or host. It has no more access than the session itself: the same sandbox, hosts, and tools. What it finds goes back to `conventions`, as #135 builds; a change that brings another pin or host stops again for the maintainer (ADR 0150), and the probe runs again after it.
- **Fixed.** Once `implement` starts, the tools, their configurations, and their versions are what the profile and the lock file say at the reference commit ([ADR 0131](0131-the-gate-reads-a-project-s-own-profile-at-the-reference-commit.md)); a later change to them fails the gate, as a change to a protected path and to the pinned versions does. For the configurations, the mechanism is the profile's `protected` list: it names every configuration file each of its tools reads (the files a tool finds on its own, such as one in a parent folder, included), and the probe checks that it does, as an item of #353's checklist; a profile that leaves one out goes back to `conventions` before the tool is used ([ADR 0031](0031-documents-fixed-once-implement-starts.md), [ADR 0040](0040-profile-tools-at-conventions-versions.md)).
- **A new browser tool.** `browser_server` may name its source as a pinned archive (ADR 0150) or as a package registry at a URL the profile gives. The maintainer approves the registry's URL with the version and the hash, in ADR 0150's one stop, and the approval in the project's sandbox file binds all three: the start script fetches from the approved URL, never from one the profile names alone, so an agent cannot choose where a program that runs outside its sandbox comes from. A tool whose browsers have not been tried is not used: its screens have no test environment, and the criteria are `not tested`, as ADR 0069 says. The trial is one command the maintainer runs, in the same stop, which prints `passed` or `failed` for whether the tool's browsers stay in the browsers' sandbox ([ADR 0135](0135-browsers-run-outside-the-sandbox-and-the-tests-stay-inside.md)); the start script lists a tool not tried with that command, and starts its server only once a `passed` trial is recorded in the project's sandbox file with the tool's version. What the trial attempts is decided when it is built. Nothing of this is built before a project needs a second browser tool: until then, Playwright from npm's registry stays as ADR 0135 builds it.
- **The parts this replaces.**
  - In ADR 0015, for a project with its own profile, the line "any tool or library not covered by a profile, including the defaults a role assumes while no profile exists, falls under Everything else", for a tool chosen for a check: it is covered by the project's profile and its ADR, and needs no client agreement, as ADR 0129 says of a development tool recorded there. The kind approved by keyturn's profile was already replaced by ADR 0129.
  - In ADR 0135, that the browser tool comes only from npm's registry at a URL fixed in the script, never from a source a configuration names: it comes from the source the profile gives and the maintainer approved, URL included; npm's registry stays for Playwright until a second tool is needed.
  - In ADR 0150, that the browser tool comes from the registry the script fixes, in its source check: the registry is the approved one.

## Reasons

- keyturn then holds no tool for any check: it holds the way to choose, record, probe, and fix one, which is the same for every language.
- Whether something runs outside the agents' sandbox is the one decision here that an agent should not make; one command with a plain result lets the maintainer make it without research.
- Probing in the project's own session, after the approval, probes exactly what will run, and asks the maintainer nothing twice.
- Building the general browser mechanism only when a second tool is needed avoids code that nothing uses and nothing tests.

## Consequences

- PR 2 of #134 changes `conventions` (choosing and recording the tool for each check) and the gate (failing a change to the choice after `implement` starts), with the worked example and the second review stage. The probe itself is #135's.
- The status lines of ADR 0015 and ADR 0135 name these parts once this is accepted.
- Until a project needs a second browser tool, a project that chooses another end-to-end tool gets no screen checks, and its delivery report says so.
- The trial covers what its attempts try; a browser that escapes another way is not caught, as ADR 0135 says of its own trial.
