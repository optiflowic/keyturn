# 0153. The card about the development tools, the `environment` setting, and how `conventions` pins the environment around the one stop

- Status: proposed
- Date: 2027-01-02

## Context

#133 asks the client once per project how the environment is chosen, on one card, and asks nothing in an existing project. [ADR 0150](0150-a-project-s-environment-is-pinned-in-its-profile-and-installed-the-same-way-locally-and-in-ci.md) decides how a project's profile pins the environment, how the start script checks and installs the pins, and that `conventions` commits twice in a first delivery, around one stop; it leaves the card, the setting, and the report's wording to this pull request. The client does not read code (`templates/client/decision-card.md`): the card cannot ask about hashes, sources, or versions, which only the maintainer's screen shows.

## Options considered

1. **Where the card's answer lives.** In `requirements.md`, as a section the approval confirms, like the look and where it runs: the requirements' approval would then wait for a question about how the work is built, not what is built. Or in the project's configuration, `keyturn/config.json`, which every role reads through `project-config`, with the card sent beside the first version of the requirements and answered on its own.
2. **What the card asks.** The runtime, the package manager, and the version manager, each as a question: a client who does not read code cannot answer them. Or two options: "leave it to us (recommended)" and "choose myself", where the client names, in their words, what they want (for example, a rule of their company, or what the people who will keep it up know), and leaves the rest blank.
3. **An existing project.** Asked the same way, or not asked: what the repository already uses is kept.
4. **How `conventions` runs around the stop.** In one run that waits for the maintainer in the middle (a role's run cannot wait), or in two runs: the first commits the pins and installs nothing, `deliver` stops, and after the maintainer approves and the session starts again, the second installs and commits the rest.

## Decision

- **The card** is sent by `spec` with the first version of the requirements of a project that has no code yet (the default branch has no tracked file outside `keyturn/`, `.github/`, and top-level files such as `README`, `LICENSE`, `.gitignore`, and `.gitattributes`). It is a decision card of its own, in the client's words: what the development tools are (what the program runs on, and what gathers the parts it is built from), with two options, **leave it to us (recommended)** and **choose myself**; "choose myself" asks the client to write what they want in the comment, and says that what they leave out is chosen by keyturn. It does not block the requirements' approval; it blocks `conventions`. It never mentions a hash, a source, a version, or a host.
- **The setting.** `spec` records the answer in the card and in `keyturn/config.json` as `environment`: `"keyturn"`, or the client's choices, `{"runtime", "package_manager", "version_file"}`, one or more, each in English, one line. In a project that already has code, `spec` sends no card and writes `"project"`. A project whose requirements came before this decision has no setting: before `conventions`, `deliver` writes `"project"` when the repository has code, since nothing was asked, and otherwise has `spec` send the card and waits for the answer. A card answered but not recorded is recorded by `spec` then. `deliver` finds the card by its fixed line `- Related: environment (keyturn/config.json)`. `conventions`, in its second run, is run again at once only once for each stop, so the two runs cannot loop. A card sent and not answered stops `deliver` before `conventions`, waiting for the client.
- **`design`** treats a runtime or package manager the client named as a constraint on "Stack", as it treats "Where it runs": a stack that cannot use it is reported, not chosen around it.
- **`conventions`**, for a part whose profile is the project's own, reads the setting: with `keyturn`, it chooses the runtime, the package manager, and the version file's form from current primary sources, at the newest stable releases past the waiting period ([ADR 0054](0054-newest-stable-versions-checked-against-the-runtime.md)); with the client's choices, it takes them and chooses only the rest; with `project`, it pins what the repository already uses. It records each choice, with its sources and dates and the page that names the publisher, in the project's ADR ([ADR 0129](0129-what-a-project-s-adrs-record-about-its-profile-and-conventions.md)). A part with one of keyturn's own profiles pins nothing, until #356.
- **Two runs around the stop.** When the part's project profile does not yet pin what the design names, the first run writes `environment` and `hosts` in the profile, with the ADR, commits them, installs nothing, writes no tool configuration, and ends, saying the pins wait for the maintainer. `deliver` keeps the step in progress and stops as ADR 0150 says, unless the adapter's check already prints `environment: ready`. After the maintainer starts the session again and resumes, `deliver` runs `conventions` again: with the pins installed and first on `PATH`, it checks that each pinned command runs from its installed folder, installs the packages, and commits the lock file, the tool configurations, and `conventions.md`. Both commits are `conventions`', so the gate reads the profile at the second.
- **The delivery report** names under "What was not verified", in plain words, each tool the project's profile leaves to a person (only its version is checked, not where it came from or its contents), and each pin or host the maintainer approved without every check passing, with the result; the adapter's settings check prints them, from the project's sandbox file, as lines that `deliver` reads.

## Reasons

- A card the client can answer in a minute, without technical knowledge, is the only kind that gives a real answer; a technical choice the client does not care about is better left to keyturn, with the reasons recorded.
- Keeping the answer out of the requirements keeps their approval about what is built, and the configuration is where every role already reads the project's settings.
- Two runs fit how roles run: a role's run ends, and `deliver` holds the stop and the resume, as it does for every other stop.

## Consequences

- `project-config` has the `environment` setting and its check, a setting added to those of [ADR 0014](0014-project-configuration-in-json.md), optional like `parts`; `spec`, `design`, `conventions`, and `deliver` read or write it; the adapter's settings check prints the report's lines.
- An existing project is never asked; a project whose requirements were approved before this change gets `project` and is not asked either.
- The worked example gets the card and the setting.
- What the client wrote on "choose myself" is in their words; `conventions` may find that it does not name one release (for example, "the version my team uses"), and then asks the client through the usual decision card instead of guessing.
