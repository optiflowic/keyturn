# No profile fits

Part of the `design` skill. Read it only when its `SKILL.md` says (step 3, "No profile fits"). Steps, sections, rules, and inputs named here are those of `SKILL.md`, and paths are as `SKILL.md` gives them.

- **No profile fits**: choose the stack anyway. Planned profiles, so that coverage arrives later: `go` and `react-spa` first, then Next.js, React Router v7+, Python, Rust, a Neovim plugin (Lua), and a Rust command-line tool. Write `No profile: <stack> (would use <profile name>)` in `design.md`, or `(no planned profile)`.
  - Fit, weighed with maintainability after delivery (step 4), comes first. Among stacks that fit the requirements about equally well, prefer one with a planned profile; never choose a stack that fits worse only because it has one.
  - You cannot rely on a profile's structure, secure defaults, or patterns to avoid: take them from the stack's own documentation, and say so in the stack's ADR.
  - You cannot rely on the gate: in the threat model, verify every mitigation with a QA test for an acceptance criterion, or with what the security review checks, never with a gate check.
  - In the design summary, tell the client, in the stack decision's "What it means for you", that the automatic checks are limited for this stack and that the delivery report will say what was not checked.
