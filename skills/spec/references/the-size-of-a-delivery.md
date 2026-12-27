# The size of a delivery

Part of the `spec` skill. Read it only when its `SKILL.md` or another of its references says ("Acceptance criteria" in step 4, and step 2 of `references/changing-requirements.md`). Steps, sections, rules, and inputs named here are those of `SKILL.md`, and paths are as `SKILL.md` gives them.

One delivery builds about ten acceptance criteria at most (ADR 0070 and ADR 0106 in keyturn's `docs/adr/`). Before you send a version (step 5), count the criteria it builds, as `deliver` counts them:

- **What it is compared with**: `keyturn/client/requirements.md` at the commit `deliver` calls `<base>`: `git merge-base <default> HEAD`, where `<default>` is the remote default branch that `git symbolic-ref --short refs/remotes/origin/HEAD` names. A task is merged only once the client accepts it, so that file holds the requirements of the last delivery the client accepted. A rerun in the same task compares with the same file.
- **A first delivery**: when there is no such file at that commit, count every criterion that is not removed.
- **No base**: when this skill runs on the default branch itself, or the base cannot be found (no `origin`, no default branch it names, or `git merge-base` fails), never guess one: count every criterion that is not removed, and say that no base was found.
- **What counts**: a criterion is an `### AC-<n>` heading under "Acceptance criteria", with its lines up to the next heading. Count one when it is not removed in the new version, and the file it is compared with has no `### AC-<n>` with its ID, has it removed, or has its heading or lines different (trailing spaces left out). So a retitle counts, and a renumbered ID counts as new. A requirement whose text changed without a criterion changing adds nothing, and a criterion removed in both is not counted.

When the count is more than ten, never merge criteria or lower a priority to get under it. Tell whoever runs this skill that the work should be split into smaller deliveries, with both counts in `deliver`'s words: `<n> acceptance criteria to deliver (<m> in all)`, `<m>` being every criterion that is not removed. This is advice: send the version as usual. Whoever runs this skill decides; inside `deliver`, its own size check, at `<base>`, decides.
