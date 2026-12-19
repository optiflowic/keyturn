# 0094. The design decides the repository's shape from the project's scale, its team, and how it runs, and a design for several repositories stops the task

- Status: accepted
- Date: 2026-12-20

## Context

The architect already decides between one repository and several ([Repository Structure](../design/repository-structure.md)). In practice the folders were settled earlier: the gate's workflow names them before the design exists, and keyturn's templates and profiles show `api/` and `web/` (#246). Nothing said what the choice is made from, or that those folders are only examples.

`deliver` runs one task in one repository, with one state file, one branch, and one pull request. It cannot build a design for several.

## Options considered

1. **A default shape** that a design leaves with a reason. Quick, but it fixes a layout for projects keyturn has not seen.
2. **The design compares the realistic shapes each time, and records why.**

For several repositories: forbid them in the design, or let the design choose them and stop.

## Decision

Option 2, and the design may choose several repositories.

- The shape is the number of repositories and the folders in each. `design` chooses it from the project's scale, its team, and how it runs (what is deployed together, and where), and records in an ADR how each led to it, and the shapes not chosen.
- No shape, and no tool that manages one, is a default. The workflow follows the shape ([ADR 0092](0092-design-compared-with-the-gate-s-workflow.md)).
- When a design inside `deliver` needs several repositories, the task stops in the `design` step, before anything goes to the client. The maintainer decides whether it is designed for one repository, which the ADR then records with what it costs, or whether the task is set aside.

## Reasons

- The three things it is chosen from are the ones that make a shape cheap or expensive to live with, and the client's documents already hold them.
- Forbidding several repositories would hide that the project needs them. Stopping shows it to the person who can decide, before the client agrees to something that cannot be built.

## Consequences

- `design` and the design template name the folders and what each holds.
- Each part stays one folder with one stack profile, since that is what the gate checks ([ADR 0028](0028-gate-interface.md)).
- Running a task over several repositories stays planned.
