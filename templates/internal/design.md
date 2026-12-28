<!--
Template: design document (internal). Filled in by the architect, from requirements.md and the stack profile.

- Always written in English. Be as detailed as the next roles need, and no more.
- Scale the design to the project: a small tool gets a simple structure; a multi-user system gets the boundaries and security controls it needs.
- Every meaningful decision has an ADR in internal/adr/. This document states the result and links to the ADR; the reasoning stays in the ADR.
- Check the existing ADRs before deciding. Follow an accepted ADR instead of reconsidering it.
- Delete these comments, and every placeholder in <angle brackets>, when you fill in the template.
-->

# Design: <name of what is being built>

Based on requirements version <n>.

## Summary

<!-- About three lines: the overall shape of the design and the main choices. -->

<summary>

## Stack

<!--
The stack profile used, from profiles/. If no profile fits, write "No profile" and the stack:
the gate's coverage is then limited, and the delivery report must say so.
Name each profile and its folder exactly as in the form below (for example `go` for `api/`, `react-spa` for `web/`):
deliver writes the gate's `parts` in keyturn/config.json from this line, and stops when it cannot read it.
The runtime line names one exact version per part, never a lower bound (ADR 0054 in keyturn).
The runtime's known vulnerabilities are looked up in the provider's own security advisories and in a vulnerability database, never only in its list of releases, and its release line's support in the provider's own information; a line whose support ended is never "no known vulnerability" (ADR 0111 in keyturn).
-->

- Stack profile: <`profile` for `folder/`, one per part, separated by commas | `profile` alone, for the whole repository | No profile: the stack>
- Runtime: <runtime and exact version for `folder/`, one per part, separated by commas (for example Go 1.27.4 for `api/`, Node.js 26.13.1 for `web/`)>, confirmed from the official sources on <date>
- Runtime's support: <for each part: the release line of the version in use (or `none in use`) and of the version named above, each with the date its support ends or ended, or what ends it when the provider gives no date>; looked up in <the provider's release schedule or support policy, by name> on <date><; `not checked: <why>` if it could not be reached>
- Runtime's known vulnerabilities: <for each part: the version in use, as the default branch's design names it (or where it was read from, or `none in use`), and the version named above, each with `none`, each vulnerability and the release that fixes it (or `no fix yet`), or `not known: support ended on <date>`>; looked up in <the provider's security advisories and the vulnerability database you read, by name> on <date><; `not checked: <which place, and why>` for what could not be reached>
- Repository structure: <one repository | several repositories>, with <each folder and what it holds>, see <link to the ADR>

## Structure

<!--
One heading per part (module, package, service, or component): what it is responsible for and how it talks to the other parts.
"Serves" lists the requirements the part exists for. A part that serves no requirement should not exist.
Add a diagram only if it makes the structure easier to follow than the text.
-->

### <part name>

- Serves: R-<n>
- Location: `<path>`

<responsibility, and how it talks to the other parts>

## Data model

<!--
The data the deliverable stores or exchanges: each entity, its fields, and how entities relate.
Say who owns each record and who may read or change it (this is what the security role checks for data isolation).
Leave the section with "No stored data." when there is none.
-->

### <entity>

- Owner and access: <who owns a record, and who may read or change it>

| Field | Type | Notes |
|---|---|---|
| <field> | <type> | <notes> |

## Files it writes when it runs

<!--
Every file or folder the deliverable writes when it runs: a database (with the files its engine writes next to it), logs, uploads, caches (ADR 0081 in keyturn).
Build output and what the package manager installs are not listed here: the stack profile names them for the .gitignore.
- Default path: relative to the repository root, and the folder the part is started in when the path is relative.
  Either outside the repository, or a folder of its own at the top of the part's folder (for example `api/data/`), never a file alone in the part's folder.
  A folder inside the repository is never inside "Areas the work may change" or "QA's tests", directly or through a glob;
  the deliverable creates it when it is missing, and conventions adds it to the part's .gitignore, so running the deliverable leaves the working tree clean.
- How to change it: the option or environment variable a person uses to set another path.
Leave the section with "None." when the deliverable writes nothing when it runs.
-->

| What | Part | Default path | How to change it |
|---|---|---|---|
| <what is written, for example the SQLite database and its -wal and -shm files> | <part> | `<folder>/` | <for example the `-db` option> |

## Libraries and external services

<!--
Every direct dependency and external service the work adds or relies on: what the project's manifest names itself (for Go, the `require` entries in go.mod without an `// indirect` comment), including the peer dependencies a direct dependency requires.
Indirect dependencies are not listed: the lock file fixes them and is always committed (for example package-lock.json for npm; for Go, go.mod, whose `// indirect` entries fix them, with go.sum for their checksums), and the gate's dependency scan checks them (ADR 0018 in keyturn). Until the gate has a dependency scan, nothing checks them, and the delivery report lists them under "What was not verified".
"Kind" says what each dependency is (see ADR 0015 in keyturn):
- runtime: a library or tool that is part of the deliverable or builds it (for example React, or Vite). Never a profile tool, even if the stack profile recommends it.
- profile tool: a development tool the stack profile names, that only checks, formats, or tests the code and is not part of the deliverable (for example a linter or a test tool).
- other tool: a development tool no stack profile names. While no profile exists, every development tool is an other tool.
Do not list the language toolchain and standard library (covered by approving the stack) or the gate's scanners (installed by the gate, never added to the project).
- A new runtime dependency, a new other tool, or a new external service always needs the client's approval before it is used, under "Must agree" in design-summary.md.
- A new profile tool is approved by the stack profile, and is listed in design-summary.md for information only.
- Every new dependency, of every kind, is checked for existence, maintenance status, known vulnerabilities, license, whether it works with the runtime version and the other dependencies, and its supply chain (a look-alike name, the release date against the waiting period, a recent change of publishers, install scripts, provenance), and the result is recorded in "Check" (ADR 0054 in keyturn).
- "New" is "no" only for a dependency the project already has. A runtime library the stack profile suggests is still new the first time the project adds it, and needs the approval and the check.
Leave the section with "None." when there are none.
-->

| Name | Version | Kind | Purpose | Serves | New | Check |
|---|---|---|---|---|---|---|
| <name> | <version> | <runtime \| profile tool \| other tool> | <what it is used for> | R-<n> | <yes \| no> | <result of the dependency check, or "existing"> |

## Look

<!--
Required. How the screens are built to meet the requirements' "Look" section (ADR 0067 in keyturn).
- Without screens (the requirements say "Look baseline: none (no screens)"): write "None (no screens)." and nothing else.
- Requirements approved before their "Look" section existed: write "None: the requirements have no "Look" section." and nothing else
  (the question is under "Open questions").
- Look baseline and UI library: exactly as the requirements' "Look" says. A UI library is also listed under "Libraries and external services",
  with its kind and check; for "chosen by the architect", the one you chose.
- Styling method: any method that keeps the rule at the end of this comment (ADR 0072 in keyturn), chosen among the realistic options
  for the stack (the stack profile's README names its default and the others it knows). A method that needs a package is a dependency
  like any other. It has an ADR, with the realistic options. When the client left the look to keyturn, the ADR records the best practice at that time
  for the stack, checked in its current documentation, with the date (also when the requirements' "Decided on" names a card answered that way).
- Token file: where every token is defined, once, inside "Areas the work may change", in the form the styling method gives: one file,
  or several when the project's scale calls for it (for example, one per theme), all named here. Its values are the design's own,
  or a built-in scale the method or UI library ships, adopted as it is, as the styling method's ADR says.
  With a UI library, the library's theme takes the values the tokens decide from it; the rest of its default theme stays as it is.
- Checked widths: the phone and desktop widths at which the look's criteria are met; the developer builds for them and QA checks at them.
  Name the breakpoints too, if the layout changes at a width: the code may repeat them as literals, only where the token file's form
  cannot be used (for example, in media queries).
- Tokens: every token, in four groups: spacing steps; type (families, sizes, line heights, weights); colors (text, background, borders,
  the focused control, and what the baseline adds); component shapes (control height, radius, borders, the focus outline).
  The developer writes the token file with exactly these tokens and values.
- How the look's criteria are met: one row per acceptance criterion of the look, with the tokens and the rule that meet it.
- The code uses the tokens for every spacing, type size, color, radius, control height, border width, and shadow; literal values
  of those kinds appear only in the token file, in whatever form the method writes styles (style sheets, class names that carry
  a value, style objects, inline style attributes); 0, auto, inherit, and percentages are not such values, and a value the code
  writes that this table does not list is one, also when it comes from the method's built-in scale (a UI library's default theme,
  which the code does not write, is not). A token the code needs and this table lacks is a question for the design, not a value the developer picks; once implement has started,
  a design answer may add it, on the scale the tokens already have (ADR 0068 in keyturn).
-->

- Look baseline: <standard | worked out>, from the requirements' "Look"
- UI library: <none | name and version, see "Libraries and external services">
- Styling method: <the method, in a few words>, see <link to the ADR>
- Token file: `<path>`<, and the other paths, if the tokens are split over several files>
- Checked widths: phone <n> px, desktop <n> px<; breakpoint: <n> px, if any>

### Tokens

| Token | Value | Used for |
|---|---|---|
| `<name>` | <value> | <what it is used for> |

### How the look's criteria are met

| Criterion | How |
|---|---|
| AC-<n> | <the tokens and the rule that meet it> |

## Walk through the criteria

<!--
Required. Every acceptance criterion that is not removed, followed through this design from its start to its result (ADR 0095 in keyturn), written after the threat model.
- First table: one row per outcome a criterion names. The look's criteria are not repeated: their rows are in "Look".
  - Starts from: the state before, with the records that make it so.
  - What is done: each step as its route (method and path), its page (path, and the request it makes), or its command, as "Structure" gives them, and what it changes in the records.
  - Answer: the status and the result of the last step (for a command, the exit code and the output), and what the person sees; without a request, "no request:" and what the page shows.
  - Decided from: the record the answer is chosen by, as entity and field of "Data model" (or the cookie, page state, or file), with its value at that moment; "none: <why>" only when the answer is the same whatever the state.
- "What ends or takes away a state": everything that deletes, ends, revokes, blocks, or replaces something a later answer depends on, the threat model's mitigations included, with the criteria it touches. "None: <why>" instead of the table when nothing does.
- "How a criterion is read": only for a criterion that could be read in more than one way and that the approved text, or the client's answer, settles: the reading, with the place and its words. Delete the heading otherwise.
A record that is not there is a value too ("sessions: no row"). While a criterion waits for spec, its row gives the answer of the design now, and "does not fit: see Open questions".
An empty cell, or one that only says it was checked, is not a result. A row whose answer is not the one its criterion names is a conflict: it is solved, in the design or through spec, before anything goes to the client.
-->

| Criterion | Starts from | What is done | Answer | Decided from |
|---|---|---|---|---|
| AC-<n> | <state and records> | <`METHOD /path`, page, or command, and what it changes> | <status, result, and what the person sees> | <entity.field and its value, or none: why> |

### What ends or takes away a state

| What ends it | Comes from | What is left of the record | The next answer | Criteria it touches |
|---|---|---|---|---|
| <`METHOD /path`, a time, or another event> | <R-n, T-n, or an ADR> | <what is left> | <`METHOD /path` or page, status, and result> | <AC-n, or none: why> |

### How a criterion is read

- AC-<n>: <the reading>, from <file and section>: "<the words that settle it>"

## Areas the work may change

<!--
The files and folders the developer may change, as paths or glob patterns relative to the repository root, one per row.
The gate compares the changed files with this list and flags anything outside it (phase 4). A change outside these areas needs an updated design first.
Never list the protected paths here: gate scripts, stack profiles, the CI jobs that run the gates, linter configs, conventions, and tests written by QA (the folders in "QA's tests").
-->

| Path | What changes | Serves |
|---|---|---|
| `<path or glob>` | <what changes there> | R-<n> |

## QA's tests

<!--
The folders where QA writes its tests, as glob patterns relative to the repository root, one per row. See ADR 0017 in keyturn's docs/adr/.
- Each is a folder of its own, outside every path in "Areas the work may change": the developer may not change QA's tests, and the gate checks this by path alone (phase 4).
  Never list one of these folders, or a path inside it, under "Areas the work may change".
- Use the folder name the stack profile sets. Without a profile, name a folder that the stack's test runner finds.
- The developer's own unit tests are not listed here: they stay next to the code, inside the developer's areas.
-->

| Path | What is tested there |
|---|---|
| `<folder>/**` | <for example, the API through HTTP, or the pages in a browser> |

## Services the tests need

<!--
Every service a test needs running next to the code: a database, an emulator, a queue (ADR 0090 in keyturn). Not the deliverable itself.
Choose the way that fits the project; it must be the same on a developer's machine and in CI. A test never relies on something that happens to run on the machine.
- Version: the image with its digest, or the program's version.
- Who starts it: the tests (then: on a free port, stopped when they end), or the gate's workflow in CI (then say also how a developer starts the same one).
- How a test reaches it: the address the tests find by themselves, or a fixed one in the tests. Never an environment variable set outside the tests: the gate passes none on (ADR 0089).
- Where its setup lives: every file QA's tests rely on to get the service (a compose file, a start script, the helper that waits for it, its data). What only QA's tests use: under a path of "QA's tests" above, which only `qa` writes, or the gate's workflow when it starts the service. What the developer's own tests use too: in a protected path, the gate's workflow, which starts it and which only the maintainer changes; how a developer, or QA, starts the same one on a machine is then a command written here (the image with its digest), or a file under QA's tests, never a file in the developer's areas. It matches "Who starts it". Every place named is under a path of "QA's tests" or is the gate's workflow (nothing else is protected), and what it starts reads nothing from the developer's areas (such as their migrations, schema, or seed data, also in a change proposed for the workflow): the developer could otherwise change the service QA's tests check against (ADR 0119 in keyturn). When the developer's tests need the service too and the workflow does not start it, that is a difference in "The gate's workflow" below (`Change needed: yes`), which stops for the maintainer.
Leave the section with "None." when no test needs a service.
-->

| Service | Version | Who starts it | How a test reaches it | Where its setup lives | What it needs in CI |
|---|---|---|---|---|---|
| <service> | <version> | <the tests, or the workflow> | <address> | <a path under QA's tests, or the gate's workflow> | <for example, Docker on the runner> |

## The gate's workflow

<!--
How this design compares with the project's .github/workflows/keyturn-gate.yml, which runs the gate in CI and which only the maintainer can change (ADR 0092 in keyturn). deliver reads the first two lines.
- Compared with: the file as the default branch on origin has it, by its blob (`git rev-parse <default branch>:.github/workflows/keyturn-gate.yml`). Without the file, "nothing: the default branch has no such workflow".
- Change needed: "none" only when every row agrees.
- Maintainer's decision: only after the maintainer decided that the design changes instead of the workflow (ADR 0102 in keyturn): the time of its resume line, and whether design followed it, or why not. Delete the line otherwise.
- "The change": only when one is needed: a diff ready to apply, and which decision needs each part of it. Never a change to what makes the workflow a check. Delete the heading otherwise.
- Changed for this task: only after the workflow itself changed in this task, after this section said a change was needed: what the part of the pushed change that closes a differing row does (from the diff between the old and new blobs), in plain words, and for which decisions; a later change adds "; <what>, for <decisions>". Kept on every later run of this task; what the default branch already has is an earlier task's and is removed. Delete the line otherwise.
-->

- Compared with: <blob `full hash` on the default branch, on YYYY-MM-DD | nothing: why>
- Change needed: <none | yes | not known>
- Maintainer's decision of <YYYY-MM-DDTHH:MMZ>: <followed | not followed: why>
- Changed for this task: <what the change did, in one line>, for <the decisions that needed it>

| What | This design | The workflow |
|---|---|---|
| Stack | <the tools each part's profile needs> | <what it sets up; "the same", or the difference> |
| Folders | <the parts' folders> | <the paths it names> |
| Versions | <the runtimes' versions> | <the versions it sets, or the file it reads them from> |
| Services | <the services it must provide, and what the tests need in CI, or none> | <what it provides> |

### The change

<the diff, and one line per part of it: the decision that needs it>

## Requirements coverage

<!-- One row per requirement that is not removed, so a requirement change shows which parts are affected. -->

| Requirement | Parts |
|---|---|
| R-<n> | <part names> |

## Decisions

<!-- The ADRs this design depends on. -->

- <link to the ADR>: <one line on what it decides>

## Open questions

<!--
Questions the design could not settle. A question for the client becomes a decision card. A criterion that does not fit the design is a question for spec, and nothing is sent to the client while it is here.
Leave the section with "None." when there are none.
-->

- <question>: <who answers it, and what waits for the answer>
