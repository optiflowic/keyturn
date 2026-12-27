# The size of a delivery

Part of the `spec` skill. Read it only when its `SKILL.md` says ("Acceptance criteria", in step 4). Steps, sections, rules, and inputs named here are those of `SKILL.md`, and paths are as `SKILL.md` gives them.

One delivery builds about ten acceptance criteria at most (ADR 0070 and ADR 0106 in keyturn's `docs/adr/`). Count the criteria this delivery builds, as `deliver` counts them:

- **What it is compared with**: `keyturn/client/requirements.md` on the default branch, which holds the requirements of the last delivery the client accepted: a task is merged only once the client accepts it. When this skill runs on a task branch, read it where the branch left the default branch (`git merge-base` of the two), so a rerun in the same task compares with the same file. When the default branch has no such file, this is a first delivery: count every criterion that is not removed.
- **What counts**: a criterion is an `### AC-<n>` heading under "Acceptance criteria", with its lines up to the next heading. Count one when it is not removed in the new version, and the file it is compared with has no `### AC-<n>` with its ID, has it removed, or has its heading or lines different (trailing spaces left out). So a retitle counts, and a renumbered ID counts as new. A requirement whose text changed without a criterion changing adds nothing, and a criterion removed in both is not counted.

When the count is more than about ten, never merge criteria or lower a priority to get under it. Tell whoever runs this skill that the work should be split into smaller deliveries, and give both counts: the criteria to deliver, and all the criteria that are not removed.
