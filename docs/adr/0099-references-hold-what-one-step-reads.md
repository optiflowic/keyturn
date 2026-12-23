# 0099. A skill's `references/` may hold what only one step reads, also on every run

- Status: accepted
- Date: 2026-12-23
- Supersedes: [0071](0071-size-limits-for-agents-md-and-skills.md), only "put steps a role rarely takes in the skill's `references/`"

## Context

[ADR 0071](0071-size-limits-for-agents-md-and-skills.md) has a skill put "steps a role rarely takes" in its `references/`, named from `SKILL.md` with when to read each one. To bring `deliver` under 30,000 bytes, #208 also moved each step's entry (what `deliver` gives a role, and what it checks after it) to `references/step-<step>.md`. Every task reaches most steps, so these are not rare; but each is needed only while that step runs, and `deliver` runs as one long session, so loading all of them at the start costs the whole run's context for text that most of the run does not use.

## Options considered

1. **Keep only rare steps in `references/`**: `deliver` stays far over 30,000 bytes (about 87,000), and every run carries every step's entry from the start.
2. **Also allow what only one step reads, on every run, when `SKILL.md` points to it at that step**: `SKILL.md` keeps the order of the steps, the rules, and the stops; each step's details are read when the step starts. A missing file must stop the run, never be done from memory.
3. **Split `deliver` into several skills**: the roles' boundaries and the state file are built around one orchestrating skill, so this would change far more than size.

## Decision

Option 2. A skill may put in `references/` what only one step (or one section) reads, also when every run reads it, if `SKILL.md` names the file at that step, with when to read it. What the whole run needs (the rules, the order of the steps, the stops, and what the steps share) stays in `SKILL.md`. Every skill with `references/` stops and reports it when one of its files cannot be read ("When inputs are missing", or the skill's rules). The rest of ADR 0071 stands.

## Reasons

- Progressive disclosure, as the Agent Skills standard means it, is about when text is needed, not how often; a step entry is needed exactly when its step runs.
- A run that stops at the first steps (most stops are at the client's answers) never loads the later steps' entries.
- The stop on a missing file keeps the moved text binding: a role cannot skip it by not finding it.

## Consequences

- `deliver` is under 30,000 bytes and its interim limit is removed (#208).
- A step's rules may now sit in two files: a change to a step must check both its entry in `references/` and the rules in `SKILL.md`. The checklist's Skills section asks for each path and "above"/"below" in a `references/` file to lead to what it names.
- `AGENTS.md`, `docs/design/implementation-rules.md`, and `docs/design/repository-layout.md` say "rarely taken steps, or what only one step reads".
