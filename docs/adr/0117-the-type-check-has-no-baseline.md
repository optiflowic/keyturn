# 0117. The type check has no baseline: every finding fails

- Status: accepted
- Date: 2026-12-28
- Supersedes: in [0110](0110-basedpyright-checks-the-python-types.md), the baseline (`.basedpyright/baseline.json`) and the two checks of it in CI (that it is up to date, and that it does not grow, `scripts/check_baseline.py`); in [0109](0109-keyturn-s-own-ci.md), `.basedpyright/baseline.json` and `scripts/check_baseline.py` among the files a change to is read by hand, since they no longer exist, and its sentence that a baseline that grew or was rewritten fails the type check

## Context

[ADR 0110](0110-basedpyright-checks-the-python-types.md) put the type check into keyturn's own CI with a baseline of the 124 findings that were already in the code, so that only new ones failed. A baseline lets a finding through when it is added together with the fix of another of the same rule in the same file (ADR 0110 names the case), and it has two checks of its own in CI. #316 fixes the 124 findings, so the baseline holds nothing.

Of the 124, 54 were in scripts and 70 in tests. Each one in a script was checked for whether the input could really make the value `None`: none could. The script's own checks already rule it out before that line (an `is_number` or a `parser.error` before it, `stdin=PIPE`, which always opens the pipe, a pattern matched on the line before, a status that the report's read already refused, or a run that `run_state` names "failed" only when there is one). So each is fixed so that the checker sees what the code already ensures: a narrowed value, a declared type, or, where the checker cannot follow the code, a check of its own that the code never reaches. The 70 in tests were attributes a test class takes from another one's `setUp`, and dict literals with values of several types.

## Options considered

1. **Keep an empty baseline.** Nothing to change in CI, but its checks stay, and `basedpyright --writebaseline` can fill it again without anyone deciding to.
2. **Remove the baseline and its checks; fail when a baseline comes back.** Every finding fails CI, as a test does. One small step checks that the file is not there.
3. **Remove the baseline and its checks, with no check that it stays gone.** The simplest, but a committed baseline would be read by basedpyright and let its findings through.

## Decision

Option 2.

- `.basedpyright/baseline.json` and `scripts/check_baseline.py` (with its test) are removed. The `type check` job runs `basedpyright` with `pyrightconfig.json` alone, and fails on any finding.
- A step of the same job fails when `.basedpyright/baseline.json` exists.
- A finding is fixed in the code: with a check that ends the script with a clear message where the input can really be wrong (none of the 124 could), or with an annotation (a `TypeGuard`, a declared attribute, a `cast` with the reason on its line) where it cannot. `typing_extensions` is imported only under `TYPE_CHECKING`, so nothing a skill runs needs it (ADR 0006).
- `pyrightconfig.json`, the tool and its pin, Python 3.9 as the target, and `standard` mode stay as ADR 0110 decided.

## Reasons

- With no baseline, a new finding is never let through, the case ADR 0110 left open is gone, and CI has two checks fewer.
- The step that refuses a baseline costs a second, and keeps `--writebaseline` from undoing this quietly, at the default path or at one `pyrightconfig.json` names (`baselineFile`).
- Fixing the findings where the input can be wrong turns a traceback into a message, as `docs/pre-pr-checklist.md` asks of the scripts.

## Consequences

- `AGENTS.md`'s "Before opening a pull request" asks that `basedpyright` find nothing, and `docs/trying-locally.md` says how to try the step.
- A pull request that adds Python must leave the type check clean; there is no way to put a finding aside.
