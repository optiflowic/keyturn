# Interrupted outputs

Part of the `deliver` skill. Read it only when its `SKILL.md` says ("Interrupted outputs"). Steps, sections, rules, and inputs named here are those of `SKILL.md`, and paths are as `SKILL.md` gives them (a path that starts with `../` is relative to the folder of `SKILL.md`).

A role's step that stopped before its commit leaves its outputs uncommitted, and the role's skill then stops instead of overwriting them. Discard them and run the step again only when all of these hold:

- you started that step (for `conventions`, writing `parts` before it too) in this run of `deliver`, after the state file's last commit, and it ended without committing (for example, its context ended);
- the state file at `HEAD` names that step as the current step;
- every commit after the state file's last commit is that step's;
- every uncommitted path is one that step's skill writes (for example, `keyturn/internal/review.md` for `review`, or, for the `deliver` step, the test report, the acceptance guide, the delivery report, and the gate's log), or `keyturn/config.json` when the step is `conventions` (the `parts` edit `deliver` itself makes before it);

If any of these does not hold, stop and report every path to the maintainer: changes that come from before a resume, or from anyone else, are not yours to discard. (`resume` stops on uncommitted changes before it records a resume, so what a person chose to keep then is theirs.)

When they all hold, discard the outputs from both the index and the working tree: `git restore --source=HEAD --staged --worktree -- ':(literal)<path>'` for each one (a file or folder Git does not track is deleted, with `git clean -f -- ':(literal)<path>'`, one path per command: with a path, it removes the untracked files of a folder too, so never add `-d`, `-x`, or `-X`, ADR 0059). What a committed `.gitignore` ignores stays (for example, an install's `node_modules`): Git does not show it, and the gate never reads the working tree. Then run `git status --porcelain --untracked-files=normal` again, and repeat while it shows a folder: a folder that only a deleted, uncommitted `.gitignore` ignored (one the step wrote, or one a package ships) now shows as untracked; it came from that step too (for example, an install it ran), so delete it the same way.
