# No profile fits

Part of the `design` skill. Read it only when its `SKILL.md` says (step 3, "No profile fits"). Steps, sections, rules, and inputs named here are those of `SKILL.md`, and paths are as `SKILL.md` gives them.

- **No profile fits** the stack chosen in step 3: keep it. Write `No profile: <stack>` in `design.md`.
  - The choice was made without regard to keyturn's profiles (ADR 0124 in keyturn's `docs/adr/`): do not change the stack, and do not give a reason in its ADR, because a profile exists, is planned, or is missing. What follows is a consequence the client is told, not a reason.
  - You cannot rely on a profile's structure, secure defaults, or patterns to avoid: take them from the stack's own documentation, and say so in the stack's ADR.
  - You cannot rely on the gate: in the threat model, verify every mitigation with a QA test for an acceptance criterion, or with what the security review checks, never with a gate check.
  - In the design summary, tell the client, in the stack decision's "What it means for you", that the automatic checks are limited for this stack and that the delivery report will say what was not checked.
