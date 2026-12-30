# 0080. The roles also read and search files through the tool's file operations

- Status: accepted; `security-review` reading "How to run" from a new worktree of the head superseded by [0138](0138-the-gate-checks-out-the-base-and-the-head-in-shared-clones.md) (it reads it at the head with `git show`, with no checkout)
- Date: 2026-11-30

## Context

[ADR 0059](0059-roles-write-through-file-operations-and-never-delete-recursively.md) gave every role that writes files or runs commands in a task the rule "Files through the file operations, and no recursive deletes": files are written and changed with the file operations of the tool the role runs in, never through the shell. It says nothing about reading a file.

In the end-to-end rehearsal of a look change (delivery-3, keyturn `239c528`), an agent read a repository file with `sed -n`, the command was denied, and the step stopped (#224). With no rule for reading, the agent picked a shell command, as it did for writing before ADR 0059. A shell command that reads a file is one more command the person's permission rules, or the tool's own checks, may refuse, and a refused command stops the step ("A script the tool refuses to run did not run" in `deliver`). The tool's file operations read and search files without that risk, and each read is visible to the tool's checks.

Some steps read a file in a way the rule must allow. The roles read files at a commit with `git show`. `qa` and `security-review` read only the "How to run" section of the handoff, so that they never see the developer's reasoning: `qa` gave `awk` as an example of how, and `security-review`, which reads it at the change's head, said nothing of how.

## Options considered

1. **Add reading and searching to ADR 0059's rule, in a new ADR**: the first sentence of the rule names reading and searching too, with examples of the shell commands it means, and says that the commands a skill or the conventions tell the role to run (keyturn's scripts, the gate, `git`, the part's tools) are not this. ADR 0059 stays accepted: nothing it decided is replaced.
2. **Supersede ADR 0059** with an ADR that restates its whole rule with reading added: the same result, but it repeats every part of ADR 0059 that does not change (scratch folders, deletes, bundled commands), and the reader has to compare the two to find what changed.
3. **Allow the reading commands in the recommended permission rules**: the rules are the person's, and other tools and settings can still refuse them; the role would still pick a shell command where a file operation does the job. It is also out of #224's scope.

## Decision

Option 1. In every role that has the rule (`spec`, `design`, `conventions`, `implement`, `qa`, `security-review`, `review`, `deliver`, `resume`), the rule's first sentences read, the same in each:

- Read, search, write, and change files with the file operations of the tool you run in, never through the shell (to read or search: `cat`, `head`, `tail`, `sed -n`, `awk`, `grep`, or `find` on the files; to write: the forms ADR 0059 names).
- The commands this skill or the conventions tell you to run, such as keyturn's scripts, the gate, `git`, and the part's tools (a formatter's write mode or the package manager), are not this.

The rest of ADR 0059's rule is unchanged, and the rule cites both ADRs.

To read one section of a file, a role searches the file for its headings and its code fences with the file operations, to learn their line numbers, and reads only the lines of that section, up to the next heading outside a code fence (a `## ` line in a code block, such as a shell comment, is not a heading). `qa` reads "How to run" this way instead of with `awk`, and `security-review` reads it this way from a checkout of the change's head: the one its manual check runs from; without one, the working tree when the handoff there is as at the head, or else a new worktree of the head in a new scratch folder.

`deliver`'s last step writes the client documents in a context of its own, which gets only what the step lists and no skill, and reads only one section of the handoff and of each profile's README. In the rehearsal it was that context that read a file with `sed -n` and stopped. The step gives it this rule in one item: read and search files as this ADR says, through the file operations, and one section by its headings' line numbers.

## Reasons

- Reading is the commonest file action a role takes, and the one the rule left open; the agent filled the gap with a shell command, as it did for writing.
- The exception keeps the commands a skill deliberately names, such as `git show` at a commit, so the rule does not contradict any step; reading one section through the file operations keeps `qa` and `security-review` from seeing the rest of the handoff without a shell command.
- Extending the rule in a new ADR keeps ADR 0059 as the record of the rest of the rule, and this ADR as the record of what was added and why.
- Saying it without naming a tool keeps the skills tool-neutral.

## Consequences

- The rule grows by about 160 bytes in each of the nine skills; each stays within its size limit ([ADR 0071](0071-size-limits-for-agents-md-and-skills.md)).
- `qa`'s step that reads "How to run" no longer names `awk`, and `security-review`'s says how to read it at the change's head.
- Agents can still read a file another way; as with ADR 0059, the rule leads the role to the file operations and does not enforce them.
- A step that needs a shell command to read a file names it in its skill, or the role uses the file operations.
