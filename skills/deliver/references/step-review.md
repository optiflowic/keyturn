# The `review` step

Part of the `deliver` skill. Read it only when its `SKILL.md` says (the `review` step, in step 3). Steps, sections, rules, and inputs named here are those of `SKILL.md`, and paths are as `SKILL.md` gives them (a path that starts with `../` is relative to the folder of `SKILL.md`).

- **Before it**: when the last line of "History" is a resume with `withdraw A-<n>, by the maintainer's decision` and no `answer` commit is listed after it, or the `review` row's "Notes" say `questions for design (withdraw A-<n>)` (step 5, "Answer findings"), run "Withdrawing an answer" (step 6) first.
- **Give it**: the same range, list of other roles' commits, and documents' commit, the newest commit listed as `answer` under "Commits" when it comes after the developer's head (the answers it reads are there, a withdrawal among them, ADR 0062), and, on a rerun, the commit of its earlier report: the newest commit listed as `review` under "Commits". Never an acceptance, a withdrawal, or a request of the maintainer from "History", nor what one says (`references/accepted-fails-and-requests.md`).
- **How**: in a separate process, never a subagent (ADR 0108): read `references/a-role-in-a-separate-process.md` and follow it.

After `qa`, `security-review`, and `review` are all done, go to step 5.
