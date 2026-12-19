# 0090. The design says how the tests get the services they need, and no test relies on one that happens to run

- Status: accepted; the line `Provided by the workflow:`, the stop before `conventions`, and taking the maintainer's word superseded by [0092](0092-design-compared-with-the-gate-s-workflow.md)
- Date: 2026-12-19

## Context

In the run of #63, `qa` started a database emulator in a container for its own checks and left it running. Its tests connected to it, so the gate passed on that machine for every role after it, and would have failed in CI, which had no such service: each test waited 30 seconds, until the runner's limit of 10 minutes (#245). The design had chosen the emulator, but nothing said who starts it, for the tests or in CI.

The gate cannot find this: it can empty the environment ([ADR 0089](0089-gate-runs-every-check-in-the-same-minimal-environment.md)), but a port on the machine stays open to every process. And the gate's workflow cannot change while a task runs ([ADR 0031](0031-documents-fixed-once-implement-starts.md), [ADR 0042](0042-pm-merges-on-machine-checked-conditions.md)).

## Options considered

1. **The tests always start their services**, in containers. It works without a change to the workflow, but it fixes one way for every project, and needs a container tool everywhere.
2. **The workflow always provides them.** Simple tests, but the workflow is written before the design, and every developer has to start the same services by hand.
3. **The design decides for each project, within rules that hold for every way.**

## Decision

Option 3.

- The design has a section "Services the tests need": for each service, its version, who starts it, how a test reaches it, and what it needs in CI; or `None.` The way must be the same on a developer's machine and in CI, and a test finds the address by itself, since the gate passes no variable on.
- `qa` and `implement` follow it: a test never relies on a service that happens to run on the machine; it fails within seconds, with the reason, when it cannot start or reach one, and never skips; what the tests start is on a free port, and stopped when they end. A test that needs a service the design does not name is a question for the architect.
- `qa` stops what it started for its own run before it runs the gate.
- The section's line `Provided by the workflow:` names the services the workflow has to provide. When it names one, `deliver` stops for the maintainer before `conventions`, and goes on once they said that the workflow provides it (recorded by `resume`).
- That the tests really get their services in CI is checked by the gate in CI, before the client is asked ([ADR 0091](0091-ci-gate-passes-before-the-acceptance.md)).

#246 decides how the design is compared with the workflow (services, stack, folders, versions), and how the workflow can change for a task in progress.

## Reasons

- Which way fits depends on the project: its stack, what its CI runner has, and who works on it. What must hold does not.
- Saying it in the design puts the choice before the tests are written, where the client's agreement and the dependency checks already are.
- The stop before `conventions` costs one answer. Found in CI, the same gap costs the round.

## Consequences

- `templates/internal/design.md` and the worked example have the section; `design`, `qa`, `implement`, `deliver`, and `resume` follow it. A design from before has none, and is read as needing nothing from the workflow.
- Whether a test relies on a running service is checked by no script before CI. A service that also runs on the runner by chance would hide it.
- `deliver` takes the maintainer's word that the workflow provides a service, until #246.
