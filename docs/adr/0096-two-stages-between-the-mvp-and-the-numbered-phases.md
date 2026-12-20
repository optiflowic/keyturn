# 0096. Two stages come between the MVP and the numbered phases: stabilization, then working as a team

- Status: accepted
- Date: 2026-12-20
- Supersedes: [0025](0025-mvp-first.md), only that what is left after the MVP is built in the order of the numbered phases

## Context

[ADR 0025](0025-mvp-first.md) builds the MVP first and leaves everything else to the numbered phases, in their order. The MVP run on a real application (#63) then found two kinds of work that belong to no single phase:

- defects and frictions in what the MVP already does, and the review points left for later ([ADR 0026](0026-review-points-until-the-mvp.md));
- a limit of the way of working itself: one delivery is one task, one branch, and one acceptance. Most of the friction of the run came from the size of that unit (#256).

Their issues had no milestone, so nothing said when they are done, or whether they come before the sandbox, the security checks, or the client portal.

## Options considered

1. **Put each issue in the numbered phase closest to it.** No new stage, but the defects would be spread over several phases and wait for the ones before them, and the way of working would be split over several phases.
2. **Add new numbered phases.** The order is plain, but it renumbers the phases, which the ADRs and the design refer to by number, or numbers them out of order.
3. **Add two stages without numbers between the MVP and the numbered phases.** The numbers stay correct, and the order is still written in one place. The cost is a second kind of unit next to the phases.

## Decision

Option 3. After the MVP come, in this order, "Stabilization after the MVP" and "Working as a team", and then what is left of the numbered phases, in their order. Each stage is a milestone, as a phase is. [Phases](../design/phases.md) says what each stage holds and when it is done.

- Splitting a delivery into small issues (#171) and the backlog (#201) move from phase 7 to "Working as a team", since the rest of that stage builds on them.
- Building the infrastructure and deploying (#220) is not in that stage: it belongs to the operations roles of phase 12, and needs an ADR of its own on how it changes [Delivery Scope](../design/delivery-scope.md).

## Reasons

- Defects found by a real run cost every later run, and work built on top of them makes them harder to fix.
- The unit of work decides what the state file, the gate's range, the merge conditions, and the acceptance look like. The client portal and the other tools' adapters build on those, so changing the unit after them would mean building them twice.
- Deploying needs a decision about production credentials, which [Delivery Scope](../design/delivery-scope.md) keeps out of keyturn today. Working in sprints does not need it, as long as the client can be shown what works in another way.

## Consequences

- The sandbox (phase 3) and the security checks (phase 5) come after both stages. Until then they stay known gaps, which each delivery report lists, and the runs stay on the maintainer's own repositories, as ADR 0025 says.
- Proposing a stack that has no profile (a part of #214) needs a profile drafted for the project (#135, phase 9), so that part waits for phase 9, and the stage does not wait for it.
- The sprint review (#256) has to decide how the client sees what works while nothing is deployed for them.
