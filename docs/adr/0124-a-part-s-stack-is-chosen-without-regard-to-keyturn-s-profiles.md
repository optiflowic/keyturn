# 0124. A part's stack is chosen without regard to whether keyturn has a profile for it

- Status: accepted
- Date: 2026-12-28

## Context

`design` chooses each part's stack in its step 3. When no profile fits, `references/no-profile.md` told the architect to choose the stack anyway, but also: "Among stacks that fit the requirements about equally well, prefer one with a planned profile". It also listed the profiles keyturn plans, and asked for `No profile: <stack> (would use <profile name>)` in `design.md`.

In a real delivery, the lack of a profile weighed on the choice of the server's language. The maintainer decided that keyturn treats no language or framework specially, and that whether a profile exists is never a reason to choose a stack (#130, #352). Every project gets its own profile later (#135); until then, a stack without one is checked less by the gate, and the reports say so.

## Options considered

1. **Keep the preference for a tie only.** It changes nothing when one stack fits better. But "about equally well" is the architect's judgment, so the preference can still tip a choice, as it did.
2. **Remove the preference, and keep what a stack without a profile means as a consequence the client is told.** The stack is chosen from the requirements, the scale, and maintainability alone. The gate still checks less without a profile, and the design summary and the delivery report still say so.
3. **Also stop the gate from using a profile when one fits.** It would treat every stack the same today, but it would remove checks that work, before project profiles exist to replace them.

## Decision

Option 2, by the maintainer's decision. Whether keyturn has a profile for a stack, or plans one, is not weighed in choosing it, and the stack's ADR never gives it as a reason. Once the stack is chosen, a profile that fits it is used. Without one, `design.md` says `No profile: <stack>`, and what that means for the checks is told to the client as before.

## Reasons

- The stack follows the request, not keyturn's coverage, which is the policy of #130 and #214.
- The checks a profile gives are kept where it fits, so nothing that works today is lost (option 3).
- What the client is told about a stack without a profile does not change, so no gap is hidden.

## Consequences

- `skills/design/SKILL.md` step 3 and `references/no-profile.md` drop the preference and the list of planned profiles.
- A project may now choose, on fit, a stack the gate checks less. The design summary and the delivery report say so, as before, and #135 removes the gap.
- The planned profiles in `docs/design/stack-profiles.md` are keyturn's roadmap, not a reason for a choice. #131 rewrites that section for project profiles.
