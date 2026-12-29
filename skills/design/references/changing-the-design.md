# Changing the design

Part of the `design` skill. Read it only when its `SKILL.md` says ("Changing the design"). Steps, sections, rules, and inputs named here are those of `SKILL.md`, and paths are as `SKILL.md` gives them.

When the requirements change (a new approved version), when a step is rerun, or when an answer changes a decision:

- Read the existing documents first. A rerun keeps what is already committed and finishes what is missing.
- Update "Based on requirements version <n>" in every output, and the parts, areas, and coverage the change affects.
- Never change or reuse a T-n, ADR, or card number. A changed decision that was accepted gets a new ADR that supersedes it, and replaces its entry in the design summary, with "Agreement" back to waiting if it needs agreement.
- A rewritten summary gets its status from step 7, never keeping `agreed` or `sent for information on <date>`; an unchanged decision keeps "Agreement: agreed", and a rerun that changes nothing leaves the status (ADR 0076).
- A changed misuse case, or a changed requirement a threat comes from, means the threat is checked again. A risk the client accepted no longer holds when its threat, its severity, or its requirement changes, and needs a new card.
- When `keyturn/internal/design-answers.md` exists, write what its answers added into the design and the threat model as `references/answers-from-an-earlier-task.md` says.
- Check the runtime again, as `references/the-runtime.md` says, also when nothing else about it changes: the version in use is kept unless its release line's support has ended or it has a known vulnerability. A move to a fix within the same release line changes only the runtime's lines (and the workflow's comparison): no ADR, and the summary and its status stay as they are.
- Compare with the gate's workflow again, as `references/repository-and-workflow.md` says. When that is all that changes, commit it alone: the summary and its status stay as they are. Given the maintainer's decision to change the design instead of the workflow, follow "The maintainer's decision to change the design instead" there first: the choices it changes are changed decisions, as this list says.
- What the change makes again follows the same references as a first run: a new, changed, or not yet checked dependency, `references/dependencies.md`; a changed choice of a tool or an approach, `references/maintainability.md`; a new or changed threat, mitigation, or accepted risk, `references/threat-model.md`.
- Then check and send as in steps 6 and 7. Walk every criterion again when the requirements, a state, a route, or a mitigation changed, and add the section "Walk through the criteria" to a design from before it.
