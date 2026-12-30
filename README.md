<div align="center">

# keyturn

keyturn turns AI coding agents into a contractor team, with you as the client.

[![CI](https://github.com/optiflowic/keyturn/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/optiflowic/keyturn/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Plugin version](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Foptiflowic%2Fkeyturn%2Fmain%2F.claude-plugin%2Fplugin.json&query=%24.version&label=plugin)](.claude-plugin/plugin.json)
![Status: experimental](https://img.shields.io/badge/status-experimental-orange)

</div>

You do not read the code: you approve the requirements and acceptance criteria, read the reports, and do the final hands-on check yourself. The agents handle everything else, from specification and design to implementation, verification, and delivery.

A deliverable ships only because it passed mechanical checks (the build, the tests, the linters, and checks that the agents did not weaken them), not because an AI said it was fine. Every delivery report also lists what was not verified.

The name comes from a turnkey contract, where the contractor delivers something that is ready to use as soon as the client receives it.

> [!NOTE]
> keyturn is experimental. A request can go from its requirements to a merged pull request on GitHub, with Claude Code and the `go` and `react-spa` profiles, but expect rough edges, and stops that wait for you as the person who runs keyturn. The full design, and the order in which it is built, are in [`docs/DESIGN.md`](docs/DESIGN.md), an index of the files in [`docs/design/`](docs/design/). Progress is tracked in the [milestones](https://github.com/optiflowic/keyturn/milestones).

```mermaid
flowchart TB
  subgraph P1["1. Decide what to build"]
    direction LR
    R([Your request]) --> S[Requirements] --> A1[You approve]
  end
  subgraph P2["2. Decide how to build it"]
    direction LR
    D[Design] --> A2[You agree]
  end
  subgraph P3["3. Build and check"]
    direction LR
    B[Build] --> Q[QA, gate, reviews]
    Q -- fails --> B
  end
  subgraph P4["4. Deliver"]
    direction LR
    P[Delivery documents] --> A3[You accept] --> M([Merged])
  end
  P1 --> P2 --> P3 --> P4
  classDef you fill:#fde68a,stroke:#92400e,color:#1f2937
  classDef agents fill:#dbeafe,stroke:#1e40af,color:#1f2937
  class R,A1,A2,A3 you
  class S,D,B,Q,P,M agents
  classDef step fill:none,stroke:#9ca3af
  class P1,P2,P3,P4 step
```

Yellow: what you do. Blue: what the agents do.

## 🎯 Why

When the client never reads the code, a serious problem in production lands directly on them. So keyturn treats security and quality assurance as mandatory, and every delivery says **what was verified and what remains unverified**.

- **Specifications and evidence, not code**: the client reviews numbered requirements, acceptance criteria, and reports.
- **Separate judges**: QA and security are not given the developer's reasoning, only how to run the change. QA and the reviews run in a separate process; the developer and the document roles still run in subagents, which can see the session's messages (#312).
- **Mechanical ship/no-ship decisions**: gates decide; agents read the results and fix problems.
- **Agents cannot weaken their own checks**: the developer cannot change the gates, conventions, or tests it is judged by.
- **Work can always be resumed**: task state lives in the repository, not in a session.

Deliverables are not limited to applications. Anything that can be specified, built, and verified is in scope. Today that means new projects; existing repositories come in a later phase.

## 🔍 What is checked today, and what is not

| What is checked | Who checks (✅ machines / 🤖 AI / 🚧 not yet) | In short |
|---|---|---|
| Build, tests, formatting, types, and linters | ✅ The gate | Runs the profile's tools; each profile's README says what it runs and does not check: [`go`](profiles/go/README.md), [`react-spa`](profiles/react-spa/README.md). |
| Protected files | ✅ The gate | Fails when the developer changes QA's tests or the lint configuration. |
| The number of tests | ✅ The gate | Fails when it drops. |
| Comments that suppress a check | ✅ The gate | Fails when the developer adds one. |
| The same checks in CI | ✅ The gate, in GitHub Actions | Runs again on the pull request. |
| What may be merged | ✅ The merge conditions | The gate passed in CI, no high or medium review finding is open, and your acceptance is recorded. |
| Commits that skipped those conditions | ✅ A workflow, on any plan | Reports commits on the default branch that did not come from a task's pull request merged with them, once a day and on every push. |
| QA's tests | 🤖 QA | Written from the requirements; the gate then runs them. |
| The screens in a browser | 🤖 QA | The gate does not run this check. |
| Security | 🤖 The security review | In a context of its own. |
| The code | 🤖 The code review | In a context of its own. |
| Each new dependency | 🤖 The design | That it exists, is maintained, has no known vulnerability, and has a license that fits. |
| SAST, dependency and secret scanning | 🚧 Not built yet | The [Security](docs/design/phases.md#security) stage. |
| What the agents' commands can write and reach | ✅ Claude Code's sandbox, in strict mode | Only the project, the temporary folder, and the hosts you allowed. In the words of Claude Code's documentation, "Bash sandboxing isn't a security boundary. Anyone who can choose the commands Claude runs, for example through a malicious repository, can get around it." The file tools and hooks run outside it, held by the permission rules only, and Docker's socket, when a project needs it, gives most of it up: see "The sandbox" in [`adapters/claude/README.md`](adapters/claude/README.md#the-sandbox). |
| Skipped tests and coverage | 🚧 Not built yet | |
| Tools other than Claude Code | 🚧 Not built yet | Adapters come later. |

## 🚀 Getting started

You need Claude Code, `gh`, Git, Python 3.9 or later, and the tools of your project's profile, on macOS, Linux (with `bubblewrap` and `socat`), or WSL 2, where Claude Code's sandbox runs. The project is a GitHub repository.

1. Install keyturn as a Claude Code plugin:

   ```sh
   claude plugin marketplace add optiflowic/keyturn
   claude plugin install keyturn@keyturn
   ```

2. Set up the project's repository once, as [`github/README.md`](github/README.md) says ("One-time setup"), with a token for the agents.
3. Install the recommended permission rules ("Permission settings" in [`adapters/claude/README.md`](adapters/claude/README.md)), then start each session in the project's clone with the start script, which starts Claude Code in the sandbox: `GH_TOKEN=<the agents' token> python3 <path to the keyturn plugin>/adapters/claude/scripts/start_session.py` ("The sandbox" there).
4. Ask for your first delivery, in your own language, for example: `/keyturn:deliver A small task manager where each person sees only their own tasks.`
5. When it stops to wait for you, give your answer and continue with `/keyturn:resume <task>`.

<details>
<summary>More on each step</summary>

- **The tools**: the design chooses the profile, which you approve: Go and `golangci-lint` v2 for `go`, or Node.js (the newest LTS release) with npm for `react-spa`.
- **Step 2**: the two workflows, the repository variables, branch protection where your plan has it, and the agents' token.
- **Step 4**: keyturn asks which language you use, then writes the requirements for you to approve; the design that follows chooses the stack and its profile, for you to approve too.
- **Step 5**: it stops for approving the requirements, answering a decision card, and accepting the delivery, and near the usage limits.
- Contributors who change keyturn try it on a scratch repository as [`docs/trying-locally.md`](docs/trying-locally.md) says.

</details>

## 🌐 localize

`localize` lets you read a repository's English documents in your own language, as local files. The translations are never committed. It works on any Git repository, including ones that do not use keyturn.

Ask in the repository you want to read for a file, an issue, or a pull request in your language, for example: "Translate docs/design/concept.md into Japanese" or "Translate issue #9 into Japanese, with its comments." Issues and pull requests are fetched with `gh`; nothing is posted to GitHub.

Translations go to `.keyturn/i18n/<lang>/`, at the originals' paths. When a document changes, only the changed sections are translated again. See [`skills/localize/SKILL.md`](skills/localize/SKILL.md).

## 🧩 Supported tools

keyturn is not tied to one AI tool. Support comes in layers:

1. **Skills** (`skills/`) follow the [Agent Skills](https://agentskills.io) standard, so any tool that supports it can use them.
2. **`AGENTS.md`** is the instructions file, and many tools read it as it is.
3. **Plugin packaging**, which installs everything at once, is for Claude Code only today. Codex follows in a later phase, and other tools as needed.
4. **Tool-specific parts**, such as subagents and safety hooks, are in a thin adapter per tool in `adapters/`. Only the Claude Code adapter exists today.

See [ADR 0005](docs/adr/0005-repository-root-as-plugin-root.md) for how one `skills/` folder serves every tool.

## 📚 Documentation

- [`docs/DESIGN.md`](docs/DESIGN.md): the index of the design, one file per section in [`docs/design/`](docs/design/)
- [`docs/adr/`](docs/adr/): decisions about keyturn itself
- [`AGENTS.md`](AGENTS.md): instructions for AI agents working on this repository
- [`.github/SECURITY.md`](.github/SECURITY.md): how to report a vulnerability

## ⚖️ License

[MIT](LICENSE)
