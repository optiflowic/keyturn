# 0128. A project's profile and conventions are researched from primary sources, and grown between tasks

- Status: accepted
- Date: 2026-12-30

## Context

Once every project gets its own profile and conventions ([ADR 0127](0127-every-project-gets-its-own-profile-and-conventions.md)), what they say is only as good as how they were written. Today, `conventions` starts from the profile's defaults, or, with no profile, from fixed numbers (a complexity of 10, functions of 60 lines, nesting of 4), and cites nothing. A model's memory of a stack's best practice is often a release or two behind, and cannot be checked later.

Conventions also need to change over a project's life: the stack's versions move, and the deliveries find mistakes that a rule could have prevented. But the developer must not be able to weaken the rules it is judged by ("Guardrails" 1), and they are fixed once `implement` starts ([ADR 0031](0031-documents-fixed-once-implement-starts.md)).

A client or their team may already have conventions, and they may conflict with what keyturn needs to call the work verified.

## Options considered

1. **Write them once, from what the model knows.** Cheapest, but unchecked, uncited, and stale as the stack moves.
2. **Research them from sources, once, when the profile is made.** Checkable when written, but never updated: a project that runs for years keeps the practice of its first delivery.
3. **Research them from primary sources, with sources and dates, and research again when the versions change or the research is old; grow them from what the deliveries find.** More research over the project's life, but each rule can be traced, and the rules follow the stack and the project.

## Decision

Option 3, by the maintainer's decision (#130).

- **Primary sources.** A rule comes from a primary source: the official documentation, release notes, and repository (README, CHANGELOG, the description of its settings) of the stack or tool; a standard's specification (for example an RFC, or a W3C or ECMA specification); or the official security advisories. Only where those say nothing may a widely used public convention (for example, a large organization's published style guide) be used, marked as not official. A blog, a question-and-answer site, a model's answer, or memory is never a source. Each rule gives its source and the date it was read.
- **Tool rules first.** What a tool can check becomes a tool rule that runs in the gate. Only what no tool can check goes into `conventions.md` as a checklist for the reviewer.
- **Research again.** At the start of a delivery, the profile and conventions are researched again when the major or minor version of the runtime, a framework, or a tool of the checks changed since the research (a patch version does not count), or when the research is older than 180 days. The age is a setting in `keyturn/config.json`, 180 by default (#358).
- **Grown from findings.** The review's findings, QA's results, and the client's findings that are likely to happen again are kept as candidates. The next delivery's `conventions` takes each (as a tool rule when a tool can check it) or declines it with the reason. A rule no longer needed is removed the same way (#357).
- **Only before `implement`.** They change only before a task's `implement` starts (ADR 0031; a redo before it, as ADR 0057 says, included). A change that loosens a rule needs an ADR and the maintainer's decision.
- **Existing conventions.** A client's or team's existing conventions come before what keyturn researched. In an existing project, they are read from the repository (its config files, its contributing guide). In a new project, they are used when the request or the client's answers give them; keyturn does not ask for them.
- **When they conflict with keyturn's guarantees.** "Guardrails", the gate's base, and the security scans come first. A conflict is recorded in the project's ADR, and the client is told in the next document they read after it is found (for example, the design summary), not left for the delivery report. keyturn does not wait for an answer.

## Reasons

- A rule with a primary source and a date can be checked again, and research again keeps the rules at the versions the project uses.
- 180 days is a chosen default: often enough that a project which keeps its versions for long is still checked twice a year, rarely enough that most deliveries need no research. A project can change it.
- Major and minor versions are where practice changes; counting patches would research again for every bug fix.
- Growing from findings turns a mistake found once into a rule, without the developer ever changing a rule it is judged by.
- Putting keyturn's guarantees first keeps "verified" meaning the same thing for every project; telling the client without asking keeps the number of questions down ("Client attention budget" in `docs/design/documents.md`).

## Consequences

- None of this runs yet. Today, `conventions` starts from keyturn's profile and cites nothing. #135 writes the research into `conventions`, #357 the candidates, and #358 the research again, the setting, and the version check.
- Research costs usage at the start of a project, and again when it is old. Most deliveries need none.
- How each choice is recorded is [ADR 0129](0129-what-a-project-s-adrs-record-about-its-profile-and-conventions.md).
