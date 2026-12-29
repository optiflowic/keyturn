# 0127. keyturn treats no stack specially: every project gets its own profile and conventions

- Status: accepted
- Date: 2026-12-30
- Supersedes: [0003](0003-first-stack-profiles.md), as keyturn's plan for its profiles: `go` and `react-spa` are no longer the first of a set that keyturn keeps and grows. They stay in keyturn, unchanged, only until the profiles made per project catch as much (below).

## Context

A stack profile says what "verified" means for one stack: what the gate runs, how the tests are counted, what a suppression looks like, which config files are protected, and what cannot be checked. keyturn has two, `go` and `react-spa` ([ADR 0003](0003-first-stack-profiles.md)), and planned to add more, one at a time. A part whose stack has no profile cannot be built yet: `deliver` stops before `conventions` and waits for the maintainer (#118).

In a real delivery, the lack of a profile weighed on the choice of the server's language. [ADR 0124](0124-a-part-s-stack-is-chosen-without-regard-to-keyturn-s-profiles.md) removed that from `design`, but the cause remains: a list of profiles kept in keyturn makes some stacks easier than others, and every new stack waits for keyturn to add its profile. What a stack needs also changes with each release of its tools, faster than keyturn's own profiles can follow.

What constrains the answer:

- The gate's guarantees must be the same whatever the stack: the checks that are the same for every stack ("Guardrails" 1) stay in keyturn.
- What the profile holds judges the developer, so the developer must not be able to change it ("Guardrails" 1, [ADR 0031](0031-documents-fixed-once-implement-starts.md)).
- The two profiles hold countermeasures found in real runs. Nothing they catch may be lost when they go.

## Options considered

1. **Keep profiles in keyturn, and add one per stack.** It is what keyturn does today. Each profile is reviewed in keyturn's own pull requests. But a stack waits for its profile, the stacks that have one are easier to choose, and keyturn holds content per language that it must keep current.
2. **Keep the two profiles as defaults, and have a project draft its own only for other stacks.** New stacks no longer wait, but `go` and `react-spa` stay special: two ways to make a profile, one of them in keyturn.
3. **Every project gets its own profile and conventions, whatever its stack.** keyturn holds the checks that are the same for every stack, and the way to research, write, and grow a project's profile and conventions, but no content per language. The two profiles leave once profiles made this way catch as much.

## Decision

Option 3, by the maintainer's decision (#130).

- **Three layers of "verified".** The principles (fixed, in keyturn). The checks that are the same for every stack, the gate's base (fixed, in keyturn). What each stack needs: the project's profile.
- **No stack is special.** Once this is built, keyturn names no language or framework as its own. Whether a profile exists is never a reason to choose a stack (ADR 0124). A name may appear as an example.
- **Where a project keeps them.** Each part's profile is in `keyturn/internal/profiles/<name>/`, a `profile.json` that the gate reads and a `README.md` that the roles read, as keyturn's `profiles/<name>/` are today; `parts` in `keyturn/config.json` names it. The conventions stay in `keyturn/internal/conventions.md`, and the tools' config files where the tools read them. All are protected paths, once #132 builds it. How the gate reads the profile, and which parts of [ADR 0028](0028-gate-interface.md) that replaces, is #132's ADR.
- **How they are made.** `conventions` researches and writes them, and grows them in later deliveries ([ADR 0128](0128-conventions-researched-from-primary-sources-and-grown.md)), and records its choices in the project's ADRs ([ADR 0129](0129-what-a-project-s-adrs-record-about-its-profile-and-conventions.md)). A context that did not write the profile probes it for the ways around its checks, with a checklist that names no language (#353, #135).
- **The environment and the tools** are chosen once per project, with the client on one card ("Leave it to keyturn (recommended)" or "Choose myself"), and fixed once `implement` starts (#133, #134).
- **The scanners' pins** in a project's profile are approved by the maintainer, and the client is informed. How, and how the gate installs them, is ADR 0120, rewritten for this policy in #339.
- **`go` and `react-spa`** stay in keyturn, unchanged, until profiles made the new way for the same stacks catch every bypass they catch (#354), and projects that use them can move them into the project (#355). Then they leave keyturn (#356).

## Reasons

- Once it is built, no stack waits for keyturn, and none is easier to choose because keyturn already has its profile.
- Each project's profile follows the versions it uses, researched when it is made and again when they change, instead of a profile in keyturn that all projects share and that lags behind.
- The guarantees that matter most do not depend on the profile: they are the gate's base, the same for every stack.
- Option 2 would keep two ways of making a profile, and the same pull toward the two stacks that ADR 0124 removed from the choice.

## Consequences

- None of this runs yet. Today, keyturn's `go` and `react-spa` are the only profiles, `conventions` starts from them, and a part with no profile stops the task (#118). The work is built in phase 9, in this order: the checklist of bypasses (#353), the gate's base and a project's profile (#132), the environment (#133), the tool for each check (#134), drafting and probing a profile (#135), candidates from findings (#357), and research again (#358); then #354, #355, and #356.
- A profile is no longer reviewed in keyturn's pull requests. What stands in for that review: the sources and dates in the project's ADRs, the probe by a context that did not write it, the maintainer's approval of the scanners' pins, and the client informed of the known gaps.
- Each project carries its own profile, and pays the research when the profile is made and again when it is old.
- ADRs that assume keyturn's two profiles (for example 0040, 0069, 0072, 0113) are superseded in those parts when the profiles leave (#356), not now.
