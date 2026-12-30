# 0138. The gate checks out the base and the head in shared clones in a temporary folder, not in worktrees

- Status: accepted; that the gate runs only the clone and the checkout in a clone superseded by [0140](0140-the-rerun-without-qa-s-files-removes-them-with-git-rm-before-any-check.md) (the rerun's clone also runs `git rm`, before any check runs there)
- Date: 2026-12-30
- Supersedes: in [0028](0028-gate-interface.md), "Call": that the base and the head are each checked out in a temporary worktree (each is checked out in a shared clone in a temporary folder); in [0065](0065-gate-marks-failures-only-in-qa-s-folders.md), [0089](0089-gate-runs-every-check-in-the-same-minimal-environment.md), and [0126](0126-the-gate-stops-what-a-command-left-running-unless-a-profile-declares-a-daemon.md): that the trees the gate checks out are worktrees (they are shared clones; nothing else in them changes)

## Context

The gate checks out the base and the head of its range in temporary worktrees ([ADR 0028](0028-gate-interface.md)), so that only committed files count and the working tree stays as the developer left it. It checks the head again in another one, with QA's files removed ([ADR 0065](0065-gate-marks-failures-only-in-qa-s-folders.md)). `security-review` reads "How to run" at the head from a new worktree when the working tree differs.

`git worktree add` writes the worktree's record in the repository, under `.git/worktrees/`. Inside Claude Code's sandbox ([ADR 0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md)), tried on macOS, it failed: `could not create directory of '.git/worktrees/base': Operation not permitted`. The gate stopped with a setup error. Adding the folder to `sandbox.filesystem.allowWrite`, by its absolute path (with `/tmp` and with `/private/tmp`), as `./.git/worktrees`, or after creating it outside the sandbox, did not open it. Other writes in `.git/` worked: commits, branches, fetches, pushes, and a lock file in the Git folder (`run_role.py`'s).

What did work inside the sandbox, from the same repository: `git clone --shared --no-checkout <repository> <folder in $TMPDIR>` followed by `git checkout --detach <commit>` in the clone, and `git archive <commit>` unpacked with `tar`. A copy of the gate changed to check out the base and the head in shared clones passed every check of the `go` evaluation repository inside the sandbox, as the gate does outside it.

The gate's cache, `~/.cache/keyturn-gate/` ([ADR 0089](0089-gate-runs-every-check-in-the-same-minimal-environment.md), [ADR 0120](0120-the-gate-installs-each-scanner-from-a-pinned-checked-release.md)), is outside the folders the sandbox may write. Tried: a write there was refused, and allowed with `sandbox.filesystem.allowWrite: ["~/.cache/keyturn-gate"]`, while the rest of `~/.cache/` stayed refused.

## Options considered

1. **Shared clones in a temporary folder.** A clone is a repository of its own, so nothing is written in the project's `.git/`. `--shared` reads the project's objects in place, so nothing is copied. Each clone has its own `.git/config` and `.git/hooks`, which sandboxed commands can write, so the gate must not let them run anything.
2. **`git archive` unpacked into a temporary folder.** It writes nothing in the project's `.git/`, and leaves no Git data at all. But a tree with no `.git` is not what CI checks out, and tools that read Git (for example Go's version stamping) would behave differently there.
3. **The gate outside the sandbox (`excludedCommands`).** It runs the project's builds and tests, so nearly everything the agents write would run outside the sandbox.

## Decision

Option 1, by the maintainer's decision.

- **How the gate checks out.** For each tree it needs (the base, the head, and the head again without QA's files), the gate makes a shared clone of the project's repository, with no checkout, in its run's temporary folder, and checks out the commit detached. Where ADRs 0065, 0089, and 0126 say "worktree", it is now such a clone; nothing else in them changes.
- **Git in a clone only before its checks.** In a clone, the gate runs only the clone and the checkout, before any check runs there, with hooks turned off (`-c core.hooksPath=/dev/null`). Every other Git command it runs (listing a commit's files, reading a file at a commit) runs in the project's repository, whose `.git/config` and `.git/hooks` the sandbox keeps sandboxed commands from writing. So a check that writes to a clone's `.git/` (its hooks, or a setting that runs a program, such as `core.fsmonitor`) changes nothing the gate runs afterwards. Today the gate lists the head's files for the run without QA's files inside the head's tree, after its checks; that moves to the project's repository.
- **The project's repository is not changed.** The gate writes nothing in it: no worktree record, no ref, no configuration. Its tests check that the repository's refs, configuration, and Git folder are the same after a run as before it.
- **Nothing is left behind.** The clones are in the run's temporary folder, which is removed when the run ends, also on a setup error, Ctrl-C, SIGTERM, and SIGHUP. Only a SIGKILL leaves one, in `$TMPDIR`, where nothing refers to it. Its tests check that no clone is left after each of these.
- **The same results.** Before the change is merged, the gate is run with and without it on a repository of each profile (`go` and `react-spa`), and every check's line and count must be the same. The pull request records the runs.
- **The cache.** The script that starts the session ([ADR 0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md)) adds the gate's cache folder, as the machine resolves it (`~/.cache/keyturn-gate/`, or the folder under `XDG_CACHE_HOME`), to `sandbox.filesystem.allowWrite`, since a settings file cannot read a variable. It adds no other folder outside the working directory, and `check_settings.py` checks that the folder is the one the gate uses. What the checks write there is not trusted on a later run, as ADR 0120 says already: the scanner archives are checked on every run, and the packages by the profiles' own checks (ADR 0089).
- **`security-review`** reads "How to run" at the head with `git show <head>:<path>` when the working tree differs, instead of a new worktree, so it needs no checkout at all.

## Reasons

- It is the only option that was tried and worked inside the sandbox while keeping a real Git checkout, as CI has.
- Nothing in the project's `.git/` changes, which is stricter than worktrees were: a worktree's record stayed in the repository until the gate removed it.
- Turning hooks off, and running no Git command in a clone once a check has run there, keep a check from running code through Git in the gate's own process.

## Consequences

- `gates/gate.py`, its tests, and `security-review` change in the next pull request of #119, which bumps the plugin's version. `qa`'s and `implement`'s references that say the gate checks out in a "clean worktree" say "clean checkout".
- A shared clone depends on the project's objects. A `git gc` in the project during a run could remove an object a clone still needs only if it were unreachable, which a commit the gate is checking is not.
- The first run of a profile's setup in each clone is as slow as it was in a worktree.
