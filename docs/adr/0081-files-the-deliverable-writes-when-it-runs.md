# 0081. The design names the files the deliverable writes when it runs, and running it leaves the working tree clean

- Status: accepted
- Date: 2026-12-01
- Supersedes: [0039](0039-conventions-writes-gitignore.md) in part (the entries `conventions` may write in a `.gitignore`)

## Context

In the end-to-end rehearsal of delivery-2 (#63), the server stored its data in a file whose default path was relative to the folder it started in (`-db tasks.db`, started in `api/`). Following the acceptance guide to try the deliverable left `api/tasks.db` untracked in the repository (#218). `resume` and `deliver` stop on any change in the working tree and ask what to do with it, so every time the client tried the deliverable, the next resume stopped until a person deleted the file, and a `git add -A` would have committed the client's data.

No role could fix it. `conventions` ignores only what the profile names and the project's build output, and "nothing else", because some tools skip the files Git ignores ([ADR 0039](0039-conventions-writes-gitignore.md)). The developer may not change a `.gitignore`. The design did not say where the files written at run time go, so nothing checked that the default was outside the repository or in an ignored folder. The acceptance guide is written from "How to run", which repeats the default. QA moved its own data out of the repository when "How to run" offered a way, so its run never showed the problem.

## Options considered

1. **The design names the files and where they go, `conventions` ignores them, and QA checks the working tree after its run**: the design lists every file or folder the deliverable writes when it runs, with a default either outside the repository or in a folder of its own inside the part's folder; `conventions` adds such a folder to the part's `.gitignore`; the developer uses the design's defaults in the code and in "How to run"; QA runs the deliverable as "How to run" says and checks that `git status --porcelain` shows nothing but its own work; the acceptance guide uses the same paths.
2. **The design requires a default outside the repository, with no `.gitignore` entry**: simpler, and "Ignore nothing else" stays as it is. But a temporary folder loses the client's data on a restart, a per-user data folder differs by operating system and is harder to find and to clean up, and nothing checks that the code follows it.
3. **Only QA checks the working tree**: catches the file, but no role can fix it once found, which is the problem of #218.

## Decision

Option 1:

- `design` names, in a section "Files it writes when it runs", every file or folder the deliverable writes when it runs (a database with the files its engine writes next to it, logs, uploads, caches), with its part, its default path, and how a person sets another path. The default is either outside the repository, or a folder of its own at the top of the part's folder (for example `api/data/`), which the deliverable creates when it is missing, and which is neither inside "Areas the work may change" nor inside "QA's tests". The section says "None." when the deliverable writes nothing.
- `conventions` adds each such folder inside the repository to the part's `.gitignore`, next to the profile's entries and the build output. These are the only other entries "Ignore nothing else" allows.
- The developer uses the design's defaults in the code, in "How to run", and in every document of theirs that says how to start the deliverable (such as the README), and, after following "How to run" in a fresh clone, checks that `git status --porcelain` there prints nothing.
- QA keeps the files the design names in a new folder outside the repository, so that each run starts with no data and never touches data someone left in the repository, and runs every other step as "How to run" says. After its run, every path `git status --porcelain` shows that a step or the deliverable left (not QA's own work, and not what its test tools write) is listed in the test report under "Working tree after the run", and then removed. A listed path sends the work back to the developer, as a failing criterion does.
- The acceptance guide uses the paths "How to run" gives, so following it, for its checks or for "Try it yourself", leaves the working tree clean.
- The profiles' `README.md` give an example: for `go`, a SQLite database in `data/`; for `react-spa`, nothing by default, since the pages keep their data in the browser.

## Reasons

- The design is where every other part of the deliverable's shape is decided, and the only role before `conventions` that knows what the deliverable writes. Naming the files there lets `conventions` ignore them without guessing, and lets QA tell a leftover from a named file.
- A folder of its own covers the files a database engine writes next to its main file (for SQLite, `-wal`, `-shm`, and `-journal`), which a single file entry would miss, and keeps the `.gitignore` entry from hiding anything else. Outside the areas and QA's folders, it never hides code or tests from the tools that skip ignored files.
- QA runs every step of "How to run" as the client does, so its check catches a file the design does not name, or a leftover of a build step, before the client sees it. The named files' defaults are checked where nothing is at stake: in the developer's fresh clone, and by the `.gitignore` `conventions` writes from the design. QA keeps the named files out of the repository, so that a rerun never sees an earlier run's data, or the client's.

## Consequences

- `templates/internal/design.md` gets the section "Files it writes when it runs"; the `design` skill fills it in and checks it.
- The `conventions` skill writes and checks the new `.gitignore` entries. A folder added later is a change to the conventions, as any new entry is ([ADR 0039](0039-conventions-writes-gitignore.md)).
- The `implement` skill uses the defaults and checks the working tree of its fresh clone. A file the design names no place for is a question for the architect; with `deliver`, the documents are fixed once `implement` starts ([ADR 0031](0031-documents-fixed-once-implement-starts.md)), so the task stops for the maintainer.
- The `qa` skill and `templates/internal/test-report.md` get the check and the section "Working tree after the run"; `deliver` sends the work back when it lists a path, and writes the acceptance guide with the paths of "How to run".
- A design written before this decision has no such section. When its deliverable leaves a file, QA's check catches it, and the task stops for the maintainer as above.
- A client who passes a path of their own inside the repository can still leave a file there; nothing in the documents suggests it.
