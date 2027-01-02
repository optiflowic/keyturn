# 0152. The workflow template's steps for keyturn's `go` and `react-spa` profiles move to its README, and the template calls only keyturn's environment step

- Status: proposed
- Date: 2027-01-02
- Supersedes: [0113](0113-golangci-lint-from-its-release-archive.md) (that its step lives in the workflow template), and [0150](0150-a-project-s-environment-is-pinned-in-its-profile-and-installed-the-same-way-locally-and-in-ci.md) in part ("the step stays" for keyturn's `go` profile, CI's `PATH` getting the pinned folders, and a folder CI's script names), once accepted, when their status lines name these parts

## Context

[ADR 0150](0150-a-project-s-environment-is-pinned-in-its-profile-and-installed-the-same-way-locally-and-in-ci.md) has CI set up a project's pinned environment through one keyturn script that the workflow template (`github/workflows/keyturn-gate.yml`) calls, and #133 asks for a template with no step for one language. The template still had three such steps, for keyturn's own profiles: Go from the part's `go.mod`, `golangci-lint` from its pinned release archive ([ADR 0113](0113-golangci-lint-from-its-release-archive.md)), and Node.js at a version the person sets. ADR 0150 says that the `golangci-lint` step stays for keyturn's `go` profile until #356, which removes keyturn's profiles; it does not say where. Projects that use those profiles have to keep working until then: a project's copy of the template is its own, and it changes only when a person changes it.

## Options considered

1. **Keep the three steps in the template until #356**, marked as being for keyturn's profiles: nothing moves, but the template keeps steps for one language, which #133 removes.
2. **Move them, as they are, to `github/README.md`**, in a section for the tools that no profile pins, which the person who copies the template adds for the profiles the project's `parts` names. The template calls only keyturn's environment step, and says where such steps go.
3. **Pin keyturn's own profiles' tools in `environment`** now: keyturn's profiles would then name archives, which ADR 0150 keeps for a project's own profile, and #356 removes them anyway.

## Decision

Option 2. The template has the step "Set up the pinned environment", which runs `gates/environment.sh` with the gate's arguments before the gate, and no step for one language. The steps for keyturn's `go` and `react-spa` profiles, unchanged, are in "Steps for tools the profiles do not pin" in `github/README.md`, with a tool a project's profile leaves to a person (`installed`), until #356. This replaces where ADR 0113's step lives (and ADR 0150's "the step stays"): in that README, not in the template.

## Reasons

- The template is what every new project copies, and it is language-free only if no step for one language is in it. The steps a project with keyturn's profiles needs do not change, so moving them to the README keeps those projects working: an existing copy is untouched, and a new one adds the same steps by hand, as it already set their versions by hand.
- The environment step installs nothing for a profile that pins nothing, so a project with keyturn's profiles runs it at no cost, and can move to pins later without another change to its workflow.

## Consequences

- A person who copies the template for a project with keyturn's profiles adds the steps from the README; the setup says so. `design` still compares the project's copy, which has them, with its stack ([ADR 0092](0092-design-compared-with-the-gate-s-workflow.md)).
- The README's steps, the `golangci-lint` pin among them, are moved as "Moving golangci-lint to another version" in `github/README.md` says, in that README or in a project's copy.
- The environment step takes about as long as the steps it replaces for a project that pins a runtime: measured in the pull request that adds it.
- The environment step does not put the pinned folders on the job's `PATH`, although ADR 0150 says CI's `PATH` gets them: the gate puts them first on its checks' `PATH` itself, and a pin an agent wrote could otherwise provide a command a later step runs, such as the `python3` that runs the gate, before the gate checks anything. A step a person adds after it finds the tools it installs, not the pins. This replaces that part of ADR 0150 for CI.
- In CI, too, the step installs into `~/.keyturn/environments/` of the runner's account, and the gate finds the folders there as it does on a machine, rather than in a folder CI's script names, as ADR 0150 says: this replaces that part of ADR 0150.
- A folder already there is used as it is, which is safe on GitHub's hosted runners, a new machine for each job. On a self-hosted runner, any earlier job's checks, which run the project's code as the runner's account, could plant a folder under a pin's SHA-256 (public in the profile) that a later job then uses unchecked, even a job of this same workflow: `github/README.md` says to use an ephemeral runner, a new one for each job, or to empty `~/.keyturn/environments/` before the step in every job.
- #356 removes the README's section with keyturn's profiles.
- Once accepted, the status lines of ADR 0113 and ADR 0150 name this part.
