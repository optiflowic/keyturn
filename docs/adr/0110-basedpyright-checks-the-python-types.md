# 0110. basedpyright checks the Python code's types in development, against Python 3.9, with a baseline

- Status: accepted; the baseline (`.basedpyright/baseline.json`, and the checks that it is up to date and does not grow) superseded by [0117](0117-the-type-check-has-no-baseline.md)
- Date: 2026-12-26

## Context

keyturn's scripts are Python 3.9 or later, with the standard library only ([ADR 0006](0006-localize-helper-script.md)). The maintainer asked for a type check, chosen by comparing the tools, and used only while developing: no script a skill runs may depend on it (#314). It runs in keyturn's own CI ([ADR 0109](0109-keyturn-s-own-ci.md)).

Five checkers were tried on the repository's 28 Python files (before this change added two), on Python 3.14, with Python 3.9 as the target, run from the repository's root with no configuration:

| Tool | Version | Target 3.9 | Findings | Time |
| --- | --- | --- | ---: | ---: |
| mypy | 2.5.0 | refused: "Python 3.9 is not supported (must be 3.10 or higher)" | none (did not run) | - |
| pyright | 1.1.414 | yes | 125 | 2.3 s |
| pyrefly | 1.5.3 | warns that its stubs start at 3.10 | 2 | 0.8 s |
| ty | 1.5.0 | yes | 286 | 0.6 s |
| basedpyright (a fork of pyright) | 1.40.3 (1.40.2 is pinned) | yes | 125, the same as pyright | 1.9 s |

- **Pyright's 125 findings.** One is an import of `gates/conditions.py` from `github/scripts/`, which the configuration below resolves, leaving 124. Most of the others are inference that untyped code cannot satisfy:
  - attributes a test sets in `setUpClass`;
  - a dict literal whose values are first `None`.
  
  Some are real: `.group()` on a match that may be `None`, in `skills/spec/scripts/approval.py` and others.
- **ty** reports the same kinds of findings, and more often.
- **pyrefly** checks little of untyped code.
- **Pyright's PyPI package** downloads the npm package the first time it runs, so pinning it by hash leaves that download unpinned.
- **basedpyright's wheel** bundles Node through a pinned dependency (`nodejs-wheel-binaries`), and it can keep a baseline of the findings that are already there.

## Options considered

1. **basedpyright, in pyright's `standard` mode, against Python 3.9, with a baseline of today's 124 findings.** A new finding fails CI, but for the one case below (a finding swapped for another of the same rule in the same file, with the baseline rewritten), and the old ones are fixed in a later pull request. It is installed from PyPI with `--require-hashes`.
2. **pyright, with every finding fixed in this change.** The same checks, but 125 fixes, many in scripts the skills run, inside the pull request that adds CI. Its install is not pinned by hash.
3. **ty.** The fastest, but with twice the findings on this code, and the newest of the tools.
4. **mypy 1.x**, the last versions that accept a 3.9 target. It would be pinned to a line that gets no more releases.

## Decision

Option 1. `pyrightconfig.json`, at the root because a baseline covers only files under it, checks `scripts/`, `gates/`, `github/`, `adapters/`, and `skills/`:

- against Python 3.9, in `standard` mode;
- each folder of scripts as its own root, so that a script's import of the one next to it resolves, and `gates/` too for `github/scripts/`.

`.basedpyright/baseline.json` holds the findings that were there when this ADR was made. The tool comes from `scripts/ci/requirements-typecheck.txt`, pinned by hash and installed from wheels only (`--only-binary :all:`). Its release is at least 7 days old, as `docs/design/guardrails.md` asks of a dependency: 1.40.2, on the same pyright (1.1.414) as 1.40.3, which was 3 days old. Nothing a skill runs imports or needs it.

The baseline may shrink, never grow. In CI, the `type check` job fails when:

- the run rewrote the baseline, because findings in it are gone, and the rewrite was not committed;
- the baseline holds, for any file and rule, more findings than the base commit's (`scripts/check_baseline.py`). `basedpyright --writebaseline` would add new findings; they are fixed instead.

The second check counts findings per file and rule, so it misses one case: a change that fixes a finding and adds another of the same rule in the same file, then rewrites the baseline with `--writebaseline`. The count does not change, and the new finding is let through. The maintainer sees it in the diff of `.basedpyright/baseline.json`, which ADR 0109 names among the files a change to is read by hand, and #316 ends the case by clearing the baseline.

## Reasons

- It targets Python 3.9, which the scripts promise, and the tools that do not (mypy 2.x, pyrefly) would check against a newer standard library than the one the scripts must run on.
- The baseline lets CI start at once without changing 124 places in scripts the skills run, in a pull request about CI. New code is held to the check from the first day.
- Pinning by hash with pip covers the whole install, Node included, as ADR 0109 requires of every tool CI installs.

## Consequences

- Run it with `pip install --require-hashes -r scripts/ci/requirements-typecheck.txt`, then `basedpyright` from the root. AGENTS.md says so.
- A change that fixes a finding of the baseline commits the baseline `basedpyright` then rewrites, in the same change; CI fails otherwise. #316 clears the baseline, fixing the real defects among its findings first.
- Annotations a script adds must still run on Python 3.9: `from __future__ import annotations`, as the scripts already have, and no syntax newer than 3.9 outside annotations. CI's Python 3.9 run catches what the type check does not.
