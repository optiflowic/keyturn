# Architecture

## Separate the "what" from the "who"

- **Skills (SKILL.md) = what a role does**: inputs, procedure, and outputs. Written to the Agent Skills open standard (agentskills.io) so they work across tools.
- **Subagents = who runs it**: a thin definition that runs a skill in its own context. This is the only part written per tool.
  - Claude Code: Markdown (agents/*.md)
  - Codex: TOML (.codex/agents/*.toml)
- On tools without subagents, run the skill in a separate process (e.g., `claude -p`, `codex exec`) to keep contexts separate. Some tools give a subagent the session's messages. On such a tool, the roles that judge on their own, and the back-translations, run in a separate process too ([ADR 0108](../adr/0108-reviews-and-back-translations-run-in-a-separate-process.md), [ADR 0123](../adr/0123-qa-runs-in-a-separate-process.md) for QA). The adapter starts the process with a script that fixes how it starts.

## Agent instruction files

- `AGENTS.md` is the only committed instructions file, in this repository and in every project keyturn works on.
- Tools that look for a different file name (e.g., `CLAUDE.md` for Claude Code) get a **local symbolic link** to `AGENTS.md`, created by each user for the agent they use and excluded from Git with `.git/info/exclude`. Committed files stay free of tool-specific names.
- Each adapter's setup step creates the link and the exclude entry for its tool, so users do not have to do it by hand.

## Gates

- Quality gates are not implemented as hooks (safety guardrails are; see [Guardrails](guardrails.md)). Plugin hooks are always active once the plugin is enabled, which would interfere with standalone use and manual work. The pipeline skill (`deliver`) calls `gates/gate.sh` explicitly, and so does CI.
- `gate.sh` is a plain CLI that does not depend on Claude Code or Codex.
- It reads the stack profile to decide which checks to run: the project's own, or one of keyturn's own profiles until #356, found by its name in `parts` and read with `parts` at the reference commit (the newest `conventions` commit of the range, or the base), never at the head ([ADR 0131](../adr/0131-the-gate-reads-a-project-s-own-profile-at-the-reference-commit.md), [ADR 0127](../adr/0127-every-project-gets-its-own-profile-and-conventions.md)). The checks that are the same for every stack stay in the gate, whatever profile a part has; each command of a project's profile starts with a command its `tools` names, never a file of the repository named by its path (a named tool given a project's script, such as a shell given a file, is left to the probe, #135; the gate also closes the gaps around that reading, as the proposed [ADR 0148](../adr/0148-the-gate-closes-the-gaps-around-reading-a-project-s-profile-at-the-reference-commit.md) says).
- It checks whether external tools are installed and explains how to install them if not.
- How it is called, what it returns, which checks it runs, and the profile format are in [ADR 0028](../adr/0028-gate-interface.md): it runs on a Git range (`--base`, `--head`), prints one line per check, and exits 0 when every check passed, 1 when one failed, and 2 when it could not run.
- Every check runs in the same minimal environment on every machine and in CI: only named variables are passed on, the home folder is empty, and the caches are keyturn's own ([ADR 0089](../adr/0089-gate-runs-every-check-in-the-same-minimal-environment.md)). The services a test needs come as the project's design says, never from what happens to run on the machine ([ADR 0090](../adr/0090-design-says-how-tests-get-their-services.md)).
