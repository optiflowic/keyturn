# keyturn

keyturn turns AI coding agents into a contractor team, with you as the client. You do not read the code: you approve the requirements and acceptance criteria, read the reports, and do the final hands-on check yourself. The agents handle everything else, from specification and design to implementation, verification, and delivery.

A deliverable ships only because it passed mechanical checks (the build, the tests, the linters, and checks that the agents did not weaken them), not because an AI said it was fine. Every delivery report also lists what was not verified.

The name comes from a turnkey contract, where the contractor delivers something that is ready to use as soon as the client receives it.

> [!NOTE]
> keyturn is experimental. A request can go from its requirements to a merged pull request on GitHub, with Claude Code and the `go` and `react-spa` profiles, but expect rough edges, and stops that wait for you as the person who runs keyturn. The full design, and the order in which it is built, are in [`docs/DESIGN.md`](docs/DESIGN.md), an index of the files in [`docs/design/`](docs/design/). Progress on each stage and phase is tracked in the [milestones](https://github.com/optiflowic/keyturn/milestones).

## Why

When the client never reads the code, a serious problem in production lands directly on them. So keyturn treats security and quality assurance as mandatory, and every delivery says **what was verified and what remains unverified**.

- **Specifications and evidence, not code**: the client reviews numbered requirements, acceptance criteria, and reports.
- **Separate judges**: QA and security are not given the developer's reasoning, only how to run the change. QA and the reviews run in a separate process; the developer and the document roles still run in subagents, which can see the session's messages (#312).
- **Mechanical ship/no-ship decisions**: gates decide; agents read the results and fix problems.
- **Agents cannot weaken their own checks**: the developer cannot change the gates, conventions, or tests it is judged by.
- **Work can always be resumed**: task state lives in the repository, not in a session.

Deliverables are not limited to applications. Anything that can be specified, built, and verified is in scope. Today that means new projects; existing repositories come in a later phase.

## What is checked today, and what is not

Checked by machines, on every delivery built with one of the two profiles:

- **The gate**, run by the agents and again in GitHub Actions: for `go`, the build, `go test`, `gofmt`, `go vet`, and `golangci-lint`; for `react-spa`, Prettier, `tsc`, ESLint, Vitest, and `vite build`. It also fails when the developer changes a protected file (QA's tests, the lint configuration), when the number of tests drops, or when it adds a comment that suppresses a check. Each profile's README says exactly what it runs and what it does not check: [`profiles/go/README.md`](profiles/go/README.md), [`profiles/react-spa/README.md`](profiles/react-spa/README.md).
- **The merge conditions**: the pull request is merged only when the gate passed in CI, no high or medium finding of the reviews is open, and the client's acceptance is recorded. On any plan, a workflow reports commits on the default branch that did not come from a task's pull request merged with those conditions met (it checks the records, once a day and on every push).

Done by agents, in contexts of their own (judgment by AI, not mechanical checks): writing QA's tests (which the gate then runs), QA's check of the screens in a browser (which the gate does not run), the security review, the code review, and the check of each new dependency (that it exists, is maintained, has no known vulnerability, and has a license that fits).

Not built yet, so not checked: SAST, dependency and secret scanning in the gate (the [Security](docs/design/phases.md#security) stage), running the agents in a sandbox, skipped tests and coverage, and adapters for tools other than Claude Code.

## Getting started

You need Claude Code, the GitHub CLI (`gh`), Git, Python 3.9 or later, and the tools of the profile the design chooses for your project, which you approve: Go and `golangci-lint` v2 for `go`, or Node.js (the newest LTS release) with npm for `react-spa`. The project is a GitHub repository.

1. Install keyturn as a Claude Code plugin:

   ```sh
   claude plugin marketplace add optiflowic/keyturn
   claude plugin install keyturn@keyturn
   ```

2. Set up the project's repository once, as [`github/README.md`](github/README.md) says ("One-time setup"): the two workflows, the repository variables, branch protection where your plan has it, and a token for the agents.
3. Start Claude Code in the project's clone with that token and the recommended settings, as "Credentials" and "Permission settings" in [`adapters/claude/README.md`](adapters/claude/README.md) say.
4. Ask for your first delivery, in your own language, for example: `/keyturn:deliver A small task manager where each person sees only their own tasks.` keyturn asks which language you use, then writes the requirements for you to approve; the design that follows chooses the stack and its profile, for you to approve too.
5. When it stops to wait for you (approving the requirements, answering a decision card, accepting the delivery), give your answer and continue with `/keyturn:resume <task>`. It also stops near the usage limits, and continues the same way.

Contributors who change keyturn try it on a scratch repository as [`docs/trying-locally.md`](docs/trying-locally.md) says.

## localize

`localize` lets you read a repository's English documents in your own language, as local files. The translations are never committed. It works on any Git repository, including ones that do not use keyturn.

After installing the plugin, ask in the repository you want to read for a file, an issue, or a pull request in your language, for example: "Translate docs/design/concept.md into Japanese" or "Translate issue #9 into Japanese, with its comments." Issues and pull requests are fetched with `gh`; nothing is posted to GitHub.

Translations are written to `.keyturn/i18n/<lang>/`, at the same paths as the originals. When a document changes, only the changed sections are translated again. The full procedure is in [`skills/localize/SKILL.md`](skills/localize/SKILL.md).

## Supported tools

keyturn is not tied to one AI tool. Support comes in layers:

1. **Skills** (`skills/`) follow the [Agent Skills](https://agentskills.io) standard, so any tool that supports it can use them.
2. **`AGENTS.md`** is the instructions file, and many tools read it as it is.
3. **Plugin packaging**, which installs everything at once, is provided for Claude Code only today. Codex follows in a later phase, and other tools are added the same way as needed.
4. **Tool-specific parts**, such as subagents and safety hooks, are handled by a thin adapter per tool in `adapters/`. Only the Claude Code adapter exists today.

See [ADR 0005](docs/adr/0005-repository-root-as-plugin-root.md) for how one `skills/` folder serves every tool.

## Documentation

- [`docs/DESIGN.md`](docs/DESIGN.md): the index of the design (principles, architecture, and phases), one file per section in [`docs/design/`](docs/design/)
- [`docs/adr/`](docs/adr/): decisions about keyturn itself
- [`AGENTS.md`](AGENTS.md): instructions for AI agents working on this repository
- [`.github/SECURITY.md`](.github/SECURITY.md): how to report a vulnerability

## License

[MIT](LICENSE)
