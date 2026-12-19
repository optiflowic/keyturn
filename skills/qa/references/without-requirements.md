# Testing the current behavior without approved requirements

Part of the `qa` skill. Read it only when its `SKILL.md` says ("When inputs are missing", no `requirements.md`, or no approval). Steps, sections, rules, and inputs named here are those of `SKILL.md`, and paths are as `SKILL.md` gives them.

Only when a person running this skill on its own wants tests anyway, test the current behavior instead:

- Ask which behavior to cover. Observe it only from outside (step 3), and write tests that check what the deliverable does now.
- In the report, write `Specification: none` and keep the warning note: the tests treat the current behavior as correct. Use one row per observed behavior, with a short name in place of the `AC-n` ID, and an empty "Covers" cell.
- If requirements exist but are not approved, the same applies, and "Summary" says which unapproved version the behaviors were taken from.
- This is the exception in "Roles are usable on their own" in keyturn's `docs/design/roles.md`: only a person using this skill on its own who declines `spec` may have tests without approved requirements, and `deliver` never takes in a report that says `Specification: none`. Running inside `deliver`, there is no such exception: stop and ask for approved requirements.
