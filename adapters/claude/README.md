# Claude Code adapter

The parts of keyturn that only Claude Code uses. Everything shared (skills, templates) stays outside `adapters/`.

## Subagents

`deliver` runs every role in a context of its own ("Separate the 'what' from the 'who'" in [`docs/design/architecture.md`](../../docs/design/architecture.md#separate-the-what-from-the-who)). In Claude Code, each is a subagent defined in [`agents/`](agents/) and listed in [`plugin.json`](../../.claude-plugin/plugin.json). With the plugin enabled, they appear as `keyturn:<name>`:

| Subagent | Runs | Model |
|---|---|---|
| `pm` | the `spec` skill | `opus` |
| `architect` | the `design` skill | `opus` |
| `standards` | the `conventions` skill | `sonnet` |
| `developer` | the `implement` skill | `sonnet` |
| `qa` | the `qa` skill | `sonnet` |
| `security` | the `security-review` skill | `opus` |
| `reviewer` | the `review` skill | `opus` |
| `pm-delivery` | the last step of `deliver`: the client's test report, the acceptance guide, and the delivery report | `opus` |

Each one preloads its skill (as `keyturn:<skill>`; a bare name can load another skill or command of the same name) and gets only `Read`, `Grep`, `Glob`, `Edit`, `Write`, and `Bash`; `pm` and `architect` also get `Skill` (for the `localize` and `project-config` skills) and `Agent` (for the `localize` skill's translations). No web tool and no MCP tools (the shell can still reach the network). The subagent `pm` or `architect` starts for a translation is not one of these, so it may have every tool of the session until the translation subagent exists (#119). Why, and what that does not limit, is in [ADR 0035](../../docs/adr/0035-subagent-tools-and-models.md).

- `deliver` does not name them: it starts each role in a context of its own, and Claude Code picks the subagent by its description, which names the step of `deliver` it is for. Start them as subagents, not as the main session with `claude --agent`: started that way, the skill is not preloaded.
- To run a role on another model, pass the model when the subagent is started; the definitions set the defaults.
- Claude Code ignores `hooks`, `mcpServers`, and `permissionMode` in a plugin's subagents. The plugin's hooks (the usage limits) and your permission rules still apply inside them.

## Permission settings

During the MVP, agents run without a sandbox ("4. The environment limits the damage" in [`docs/design/guardrails.md`](../../docs/design/guardrails.md#4-the-environment-limits-the-damage)). [`permission-settings.json`](permission-settings.json) holds the recommended rules: they allow keyturn's three GitHub scripts by their full path, deny edits to the plugin's folder, and deny `git push` as it is usually written, and the plain forms of commands that discard work for good (a recursive `rm`, `find ... -delete`, `git reset --hard`, `git clean` of more than a named path, `git checkout .`, `git restore .`, deleting branches and refs, `filter-branch` and `filter-repo`, dropping stashes), `sudo`, `gh repo delete`, and the `gh pr` commands that change a pull request (`merge`, `create`, `edit`, `ready`, `close`, `review`, `comment`, `reopen`, `update-branch`, `lock`), so that a closed pull request is never reopened outside the script either, `gh api`, `gh issue comment`, `gh alias set`, and `gh auth`, which could do the same and post on the pull request around the script that posts the reviews (`gh auth` also switches the account or hands out its token), and `gh variable`, `gh secret`, `gh workflow`, and `gh run`, which could vouch for a commit, or turn off or delete the detecting workflow's runs, with a token that has those permissions ([ADR 0048](../../docs/adr/0048-default-branch-guarded-in-three-layers.md)). Agents run with the agents' token alone, set as `GH_TOKEN` when the session starts, which has none of those permissions (`github/README.md`, "One-time setup"). The rules stop the plain commands; they match a command's text, so they cannot close every way around the scripts. The merge conditions are decided by the committed reports and CI, though, so a post made around the script does not change the merge decision ([ADR 0036](../../docs/adr/0036-minimal-permission-rules.md), [ADR 0041](../../docs/adr/0041-agents-push-task-branches-and-open-pull-requests.md), [ADR 0042](../../docs/adr/0042-pm-merges-on-machine-checked-conditions.md), [ADR 0044](../../docs/adr/0044-task-branch-and-pull-request-kept-in-step-with-origin.md), [ADR 0045](../../docs/adr/0045-deliver-posts-the-review-reports-on-the-pull-request.md)).

- Add its `permissions.allow` and `permissions.deny` lists to `.claude/settings.local.json` in each project keyturn works on (not committed), or to your user settings (`~/.claude/settings.json`) to cover every project. If the file already has these lists, add these to them. Replace only `<path to the keyturn plugin>`, in every rule, with the absolute path of the folder the plugin is loaded from, starting with `/`, and keep the `/` before it in the `Edit` and `Write` rules (the folder you give `--plugin-dir`, or the installed copy under `~/.claude/plugins/`), without a trailing `/`: the rules then read, for example, `Bash(python3 /Users/me/keyturn/github/scripts/task_branch.py *)` and `Edit(//Users/me/keyturn/**)` (a path rule that starts with `//` is absolute; one with a single `/` is relative to the settings file). Take the path as the session reports it rather than typing it (ask a session started with the plugin for the base directory of the `deliver` skill, and drop `/skills/deliver`), so that a symbolic link (on macOS, `/tmp` is `/private/tmp`) does not make the two differ. Write the path in full, with no `*` in it (a `~` or a variable does not match the command `deliver` writes, and neither does a path with a space in it), and change it when the folder changes: an update of an installed plugin moves its copy. Deny rules apply in every permission mode, auto mode included, and inside subagents. Rules in your user settings deny edits to the plugin's folder in every session, so keep them in the project's settings if you work on keyturn's own files there. A project must not lie inside the plugin's folder: the `Edit` and `Write` rules would deny every edit in it. To try keyturn on a scratch repository under your working copy's `.keyturn/`, load the plugin from a checkout outside it (for example, `git worktree add ../keyturn-plugin <commit>`), and fill that checkout's path into the rules.
- `deliver` pushes the task branch and opens its pull request only through keyturn's script, `github/scripts/task_branch.py`, which pushes only `task/<task>`, never with force ([ADR 0041](../../docs/adr/0041-agents-push-task-branches-and-open-pull-requests.md)); posts the reviews only through `github/scripts/post_findings.py` ([ADR 0045](../../docs/adr/0045-deliver-posts-the-review-reports-on-the-pull-request.md)); and merges it only through `github/scripts/merge.py`, after the client's acceptance and when the merge conditions hold ([ADR 0046](../../docs/adr/0046-acceptance-record-conditions-check-and-merge-script.md)); the deny rules keep the plain commands from being a second way.
- The `allow` rules let those three scripts run without a prompt, and without auto mode's classifier, which otherwise denies them as an outward-facing action (#155). Each names one script by its full path, and `deliver` runs each as a command of its own, so that the rule matches it. An allowed script is only as safe as the script, so the `deny` rules on `Edit` and `Write` under the plugin's folder keep the file tools from changing it; Claude Code applies them to the targets of redirections and of the file commands it recognizes (such as `sed` and `tee`) too. A shell command that writes there another way (`cp`, `mv`, `python3 -c ...`, a script the agent writes) is not stopped by a rule: it matches no `allow` rule, so auto mode's classifier judges it, and in the other modes you are asked. If a script is changed that way anyway, what it then does to the default branch is detected by the detecting workflow, which runs keyturn at the commit you fixed in the workflows, not your plugin's folder, and refused by branch protection where the plan has it ([ADR 0048](../../docs/adr/0048-default-branch-guarded-in-three-layers.md), [ADR 0052](../../docs/adr/0052-permission-rules-allow-the-github-scripts.md)).
- The rules match the command as written, and list the usual forms only. A command written another way (`/usr/bin/git push`, `git -C . push`, `rm -rv`, `git clean -f -d`, `bash -c '...'`), a script that does the same, or a deletion through the file tools is not stopped: they are a guardrail, not a sandbox. Protect the default branch on the Git host (branch protection) so that a push to it is refused for certain.

## Usage limits

keyturn must not use up a subscription's usage windows ("Subscription usage limits" in [`docs/design/guardrails.md`](../../docs/design/guardrails.md#subscription-usage-limits)). Claude Code gives a status line command the plan's usage, as `rate_limits.five_hour` and `rate_limits.seven_day` (`used_percentage`, and `resets_at` in epoch seconds), on Pro and Max plans once the session has had an API response.

[`scripts/usage.py`](scripts/usage.py) (Python 3.9 or later, standard library only) works from that:

| Command | Where it runs | What it does |
|---|---|---|
| `usage.py statusline` | the status line | Records both windows in `~/.keyturn/usage.json` (one file per user: the windows belong to the account, not to a project) and prints them, for example `5-hour 42%  7-day 13%`. A window the input leaves out (for example, before the session's first API response) keeps its last value until a newer one replaces it, so a high value is never erased; past its reset, `check` treats it as a window that has reset, and every command treats its value as unknown. |
| `usage.py check` | before each new step (the `deliver` skill runs it) | Soft stop. Exits 0 when every window the plan has is below `--soft` (default 80), or released. Exits 1, with a `stop:` line per reason, when a window is at or above it, or when a value is unknown: nothing recorded, a window missing, a recording older than 15 minutes (`--max-age-minutes`), or a window past its reset with no newer value. A stop for usage says when it can continue. A window past its reset has a stop line of a fixed form, `stop: <5-hour or 7-day> window: reset at <time>, no newer value yet; check again after a response`, and while one has, a window recorded too long ago gets `stop: <window> window: last recorded at <time>, more than <n> minutes ago; check again after a response`: `deliver` recognizes the ending `check again after a response`, and when every line has it, runs the check again, up to three times, each after a response ([ADR 0085](../../docs/adr/0085-usage-check-run-again-after-a-reset.md)). When no `stop:` line is a window over its limit, `deliver` stops the task waiting for the maintainer; otherwise it is a usage-limit stop ([ADR 0063](../../docs/adr/0063-unreadable-usage-waits-for-the-maintainer.md)). |
| `usage.py hook` | every tool call, as a PreToolUse hook | Hard stop. Denies the call when a recorded window is at or above `--hard` (default 90), has not reset yet, and is not released, even if the recording is old (usage only grows until the reset). A missing value never blocks a tool call; `check` stops at the next step boundary instead. Also denies a tool call that tries to release a stop (below). |
| `usage.py release` | run by a person, in a terminal of their own ([ADR 0023](../../docs/adr/0023-releasing-usage-stops.md)) | Lifts the stop of each recorded window that is at or above `--soft` (or `--hard`, if that is lower) now (also one the plan leaves out, since the hook still stops on it), until that window's reset time: the soft stop, and the hard stop too when the window is at or above `--hard`. A window released at the soft stop stops again at the hard stop, and can be released again there. The next window (a new reset time) stops again at the same limits. A window whose value is unknown cannot be released. Exits 1 when there is nothing to release, or on a setup or unexpected error, as `check` does. |

Both limits apply to the 5-hour and the 7-day window (for a plan without one, see "Plans without a 5-hour window"). To change them, set `KEYTURN_SOFT_LIMIT` and `KEYTURN_HARD_LIMIT` (percentages) in the environment Claude Code starts in, or pass `--soft` to `check` and `--hard` to `hook`. The installed hook in `hooks/hooks.json` passes no `--hard`, so it uses `KEYTURN_HARD_LIMIT`, or 90 without it: set the variable rather than editing the file.

### Releasing a stop

A stop is released by a person ([ADR 0023](../../docs/adr/0023-releasing-usage-stops.md)): it is there so that an agent does not use up the plan's usage on its own. Run `python3 <path to the keyturn plugin>/adapters/claude/scripts/usage.py release` in a terminal of your own, with the same `KEYTURN_USAGE_FILE`, `KEYTURN_SOFT_LIMIT`, and `KEYTURN_HARD_LIMIT` as the session, if you set them: with other limits, the release may lift the soft stop only while the session's hook still stops at its hard limit. The release is kept next to the usage file, in `usage-release.json`, and ends by itself at the window's reset. To end it sooner, delete that file. A release of the hard stop lifts every stop for that window until its reset, so the window can then be used up.

The hook denies an agent's tool call that runs `usage.py release` (with or without options before `release`, or with `release` in quotes), or that names `usage-release.json` in a command or a file path. It catches the plain ways to try, not every one (for example, a script the agent writes first that does the same, `release` in a shell variable, a made-up recording written to the usage file, or deleting the usage file, after which nothing blocks until the status line writes it again; or `check` run with lower limits or with `KEYTURN_PLAN_WINDOWS` set in front of it): it is a guardrail, not a sandbox. A command that has `usage.py`, then options, then the word `release` is denied even when it does not run the script (for example, `grep 'usage.py release' README.md`).

### Plans without a 5-hour window

Claude Code sends a window only when the plan has it, and only after the session's first API response, so a missing window cannot tell "not sent yet" from "this plan has none". `check` treats a missing window as unknown and stops, unless you say which windows your plan has: set `KEYTURN_PLAN_WINDOWS` to the windows it has, separated by commas (`five_hour`, `seven_day`; default both), in the environment Claude Code starts in, and for `check` and `release`. For example, on a plan with only a weekly limit, `KEYTURN_PLAN_WINDOWS=seven_day` ([ADR 0024](../../docs/adr/0024-windows-a-plan-has-are-a-setting.md)). A missing value of a window left out does not stop `check`; a value that is recorded still counts, so a window the setting leaves out by mistake still stops when Claude Code sends it at or above the limit. A window listed there stops `check` until its value arrives. A value that is empty, or that names anything other than `five_hour` and `seven_day` (in lowercase), is a setup error and stops `check`. The hook still denies on any window recorded at or above the hard limit.

The status line can also send `spend_limit` (behind a Claude apps gateway with spend limits). It is not a subscription window, and `usage.py` neither records nor checks it.

A value in the file that is missing, out of range, or of the wrong type counts as unknown. A setup error (a limit that is not a percentage, or a `KEYTURN_USAGE_FILE` that is not an absolute path) fails closed: `check` stops, and the hook blocks every tool call with the error until it is fixed. Any other unexpected error makes `check` stop and lets the hook allow the call, as for a missing value.

### Setting it up

- The hook is part of the plugin ([`hooks/hooks.json`](../../hooks/hooks.json)), so it is on whenever the plugin is enabled, also inside subagents.
- A plugin cannot set the status line, so add it to your user settings (`~/.claude/settings.json`), as in [`statusline-settings.json`](statusline-settings.json), with the path of the plugin's folder (your working copy, when you load it with `claude --plugin-dir .`). If you already have a status line, call `usage.py statusline` from it with the same input on stdin, and print its line with yours.
- The file can also be moved with `KEYTURN_USAGE_FILE`, an absolute path, set the same way for the status line, the hook, and `check` (in the environment Claude Code starts in).

### After a reset, and unattended runs

A trial around two real resets (#222) showed what Claude Code sends then. From the reset on, the status line gets `rate_limits` without the window that reset (the other window is still there), until the session's next model response; the first response after the reset brought the window back, with its new reset time. With `refreshInterval` in the status line's settings, the status line also ran about every minute while the session was idle, but not while the computer slept. So right after a reset, `check` stops with `reset at <time>, no newer value yet`, and, if the computer slept meanwhile, the other window's recording may be out of date too; `deliver` runs the check again after a response, which brings both ([ADR 0085](../../docs/adr/0085-usage-check-run-again-after-a-reset.md)).

This alone does not restart a task that has stopped. A task that `deliver` stopped at the usage limit before the reset stays stopped until a person starts `resume` after the reset, unless the person asked for an unattended run in a session that stays open: then it waits for the reset in that session and goes on by itself ("Unattended runs" below, [ADR 0086](../../docs/adr/0086-unattended-run-waits-for-a-usage-reset.md)). The reruns apply whenever `deliver` runs the usage check after the reset (on a resume, or before a step in a run that is still going).

For a check after the reset to pass without the maintainer:

- Run it in an interactive session, whose status line runs, not headless (`claude -p`).
- Keep the computer awake while the session waits. On macOS, run `caffeinate -i` on its own in a separate terminal window, and leave it running; do not put it in front of a script or a command (`caffeinate -i <command>`), since it ends when that command ends. In the trial, `caffeinate` ended with the script it ran, the Mac slept, and the recording went out of date.
- Keep the computer on power, with the lid open: a closed lid sleeps despite `caffeinate -i`.

### Unattended runs

To run a task unattended (for example, overnight), so that a task stopped at the soft limit waits for the reset in its session and then goes on by itself ([ADR 0086](../../docs/adr/0086-unattended-run-waits-for-a-usage-reset.md)):

1. Run it in an interactive session that stays open, not headless (`claude -p`) and not as a scheduled run. In a local interactive session, a background command has no time limit; in an unattended run such as `claude -p`, it gets at most 2 hours by default, less than a 5-hour window.
2. Start the session with `CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP=1`, so that Claude Code does not stop an idle background command, such as the wait, under memory pressure:

   ```sh
   cd <the project's repository>
   CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP=1 claude
   ```

   Add `--plugin-dir <path>` when you load the plugin from a working copy, and set any other variable the run needs (such as `KEYTURN_PLAN_WINDOWS`) in the same way.
3. Set up the status line ("Setting it up"), and follow the list above, so that the check after the reset passes without the maintainer: it needs a response that brings the new values, and a status line that records them.
4. Keep the computer on power, with the lid open, and awake while the session waits ("Waiting for a usage reset").
5. Ask for it in the conversation when you start the task with `deliver`, or resume it with `resume`: for example, "run it unattended: wait for the usage resets in this session and go on". The skill records the request on the task's History line; a task waits only when its newest start or resume recorded it, so ask again when you resume the task in a new session. If the task already stopped at the usage limit without it, ask when you resume it, before the reset: `resume` then waits for the reset and records the request after the wait ([ADR 0087](../../docs/adr/0087-unattended-request-after-a-usage-limit-stop.md)). A request counts only with the start or resume it comes with: one made while the task runs is not kept, so ask again after the stop.
6. Use a permission mode in which the task's commands, the wait among them, run without asking (auto mode, or allow rules of your own that cover them). A permission prompt left open holds the run there until you answer it: the task neither waits nor goes on.
7. Leave the session alone while it runs or waits: do not exit it, run `/clear`, or let the computer sleep. You may stop a wait; the task then stays stopped, and goes on with `resume` as usual.

A task does not wait for a reset more than 6 hours away (a 7-day window), at the hard stop (the hook denies every tool call, the wait too, and is not exempted for it), or at any stop that is not a usage-limit stop: it stops and tells you, as in an attended run.

### Waiting for a usage reset

How Claude Code waits, for `deliver` ("Waiting for a usage reset" in [`skills/deliver/references/waiting-for-a-usage-reset.md`](../../skills/deliver/references/waiting-for-a-usage-reset.md)): one wait that uses no model responses, until 5 minutes past the recorded reset.

On macOS, run this command alone with the Bash tool as a background command (`run_in_background: true`), with `<time>` the time in `Can continue: after <time>` (UTC, `YYYY-MM-DDTHH:MMZ`), then end your response and wait for Claude Code's notice that the command completed:

```sh
t=$(( $(date -u -j -f '%Y-%m-%dT%H:%MZ%S' '<time>00' +%s) + 300 )); caffeinate -i -w $$ >/dev/null 2>&1 & while [ "$(date +%s)" -lt "$t" ]; do sleep 60; done; echo "waited until $(date -u '+%Y-%m-%dT%H:%MZ')"
```

It compares the clock once a minute instead of sleeping for the whole wait, so that a time the computer slept does not make it end late; it prints nothing until it ends, and it ends at 5 minutes past `<time>`, with the line `waited until <YYYY-MM-DDTHH:MMZ>`, the time it ended, which the reference's step 3 checks. On any other system, this adapter does not say how to wait yet, so a task stopped at the soft limit stops as in an attended run.

What the overnight trial in #240 showed, on macOS, in a session started as "Unattended runs" says, on power with the lid open:

- A background command that used no model responses ran for 5 hours 10 minutes with the session idle, logged every minute with no gap, and ended at its target.
- About a second after it ended, Claude Code's notice woke the idle session, and the model answered. The 5-hour window was at 90% then, and that short response went through. A notice with the window used up was not tried; a wait ends after the reset, so the window has reset by then.
- `caffeinate -i -w $$` kept the Mac awake while the command ran and ended with it, and the Mac went to idle sleep 5 seconds later.

What ends the wait before its time: you stopping it, exiting the session or running `/clear`, or Claude Code stopping an idle background command under memory pressure when the session was started without `CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP=1`. A headless run (`claude -p`) also gives a background command at most 2 hours. A wait stopped this way ends without its `waited until` line, and the task stays stopped as committed ("The wait", step 3, in the reference). If the computer sleeps anyway (a closed lid), the wait does not end early: it ends at its first look at the clock after the computer wakes, later than planned.

Keep `caffeinate -i` running on its own in a separate terminal window all night, as "After a reset, and unattended runs" says, and do not rely on the `caffeinate` in the wait: that one is a backup for the hours of the wait. After the wait the task goes on, and Claude Code's own `caffeinate` (it runs `caffeinate -i -t 300` while it works) should keep the Mac awake then, but the trial did not try it, and the Mac slept 5 seconds after the wait's `caffeinate` ended.

### What is not known yet

- Headless runs (`claude -p`) and subagents may not run the status line. Then no recording is fresh, and `check` stops every new step: run the pipeline in an interactive session until a usage source exists for those runs.
- Without a subscription (an API key), Claude Code gives no `rate_limits`, so `check` stops every new step. The limits are for subscription plans; there is no way to turn `check` off yet: `KEYTURN_PLAN_WINDOWS` must name at least one window, and a named window stops `check` until its value arrives.
- The hook runs `python3`. If it is not on the `PATH`, Claude Code treats the failed hook as a non-blocking error, and the hard stop is off without a warning.
- Codex needs its own usage source (phase 10).
