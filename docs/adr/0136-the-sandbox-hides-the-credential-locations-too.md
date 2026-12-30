# 0136. The sandbox also hides the credential locations the deny rules name, and `gh` reads an empty configuration

- Status: accepted
- Date: 2026-12-30
- Supersedes: in [0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md), from its Consequences for #119: hiding the locations with `sandbox.credentials.files` (they are hidden with `sandbox.filesystem.denyRead`)

## Context

[ADR 0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md) keeps the person's credentials from the agents at the tool call (deny rules on `Read` and `Edit` of the usual locations) and partly at the process (the environment). It left the rest for the sandbox: a program an agent starts can still open a credential file itself.

What Claude Code's sandbox does, from its documentation read on 2026-12-30, and what was tried on macOS:

- Since 2.1.341, it hides some locations from sandboxed commands by default (`sandbox.credentials.preset: "standard"`): `~/.ssh` (but `known_hosts`, `allowed_signers`, and public keys), `~/.aws`, `~/.config/gcloud`, `~/.azure`, `~/.okta`, `~/.vault-token`, Terraform's two credential files, `~/.gnupg`, and Claude Code's sign-in. It leaves readable, by design, "credentials for npm, the GitHub CLI, Git over HTTPS, Docker, and Kubernetes". Tried: `~/.ssh` was refused, `~/.config/gh` was read.
- `sandbox.filesystem.denyRead` blocks reads of more paths. `sandbox.credentials.files` takes a path with a mode: `deny` "blocks reads of the path inside the sandbox", and `mask` gives the command a placeholder that the sandbox's proxy replaces with the real value on outbound requests. For a file, the documentation describes `deny` as doing what `denyRead` does; `mask` is what `credentials.files` adds, and keyturn has no use for it, since the agents use their own token, not the person's.
- With `~/.config/gh` in `denyRead`, `gh` stopped before any request ("failed to read configuration"), even with `GH_TOKEN` set. With `GH_CONFIG_DIR` pointed at an empty folder, it worked.
- The list applies only to sandboxed commands: the Read tool and anything outside the sandbox still read them.

## Options considered

1. **The deny rules' list in `denyRead` too, with the default list kept on.** The same locations are hidden from the tool calls and from every sandboxed process.
2. **The sandbox's default list only.** Nothing to keep in step, but the GitHub CLI's login, Docker's, the registries', and Git's stay readable, which is how the maintainer's own `gh` login is in reach.
3. **The same list in `sandbox.credentials.files` with `deny`.** The documented effect is the same as option 1. It adds nothing that keyturn uses.

## Decision

Option 1, by the maintainer's decision.

- `adapters/claude/environment-settings.json` keeps `sandbox.credentials.preset` at its default (`"standard"`), and lists in `sandbox.filesystem.denyRead` every location under the home folder that the `Read` deny rules of `permission-settings.json` name ([ADR 0088](0088-credentials-kept-from-agents-and-the-processes-they-start.md)), so the two lists match. The deny rules stay, since the sandbox does not cover the file tools.
- `GH_CONFIG_DIR` is set, by the script that starts the session ([ADR 0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md)), to an empty folder it creates for that session outside the repository, so that `gh` works with the agents' token (`GH_TOKEN`) and never reads the person's login. `run_role.py` already gives its process an empty `gh` configuration folder ([ADR 0108](0108-reviews-and-back-translations-run-in-a-separate-process.md)).
- `check_settings.py` checks that each location of the deny rules is also in `denyRead`, and that the preset is not `"none"` ([ADR 0132](0132-agents-commands-run-in-the-tool-s-sandbox-in-strict-mode.md)).

## Reasons

- The deny rules name the locations already, and the sandbox is the only thing that keeps a program from opening them. One list for both keeps them from drifting apart.
- `credentials.files` with `deny` was documented to do the same for a file; keyturn needs no `mask`.
- An empty `gh` configuration is what `run_role.py` gives its processes already, and it was tried.

## Consequences

- ADR 0088's gap closes for every sandboxed command: a test, an SDK, or a script that opens a credential file deliberately is refused. Environment variables are not covered: what the session is started with still reaches its commands, as ADR 0088 says.
- A tool that fails when its user configuration cannot be read (as `gh` did) needs its configuration pointed at an empty one. The trials of the next pull request of #119 look for such tools among keyturn's steps and the two profiles' tools (for example, npm reads `~/.npmrc`).
- A location added to the deny rules later is added to `denyRead` in the same change; the check fails until it is.
