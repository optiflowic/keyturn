# Design: task manager

Based on requirements version 2.

## Summary

A Go API (`api/`) serves a JSON interface and the built React client (`web/`) from one program. Data is in one SQLite file. Every task query is filtered by the signed-in user's ID in the data access layer, so no handler can read another user's task by accident.

## Stack

- Stack profile: `go` for `api/`, `react-spa` for `web/`
- Runtime: Go 1.27.4 for `api/`, Node.js 26.13.1 for `web/`, confirmed from the official sources on 2026-11-23 (each published more than 7 days before, with signed release files)
- Runtime's support: `api/`: none in use, Go 1.27 supported until the release of Go 1.29; `web/`: none in use, Node.js 26 supported until 2029-04-30; looked up in the Go release policy and the Node.js release schedule on 2026-11-23
- Runtime's known vulnerabilities: `api/`: none in use, Go 1.27.4 none; `web/`: none in use, Node.js 26.13.1 none; looked up in the Go project's security announcements, the Node.js project's security releases, the Go vulnerability database, and the CVE records for Node.js on 2026-11-23
- Repository structure: one repository, with the API in `api/`, the web client in `web/`, and keyturn's documents in `keyturn/`, see [ADR 0001](adr/0001-one-repository-for-api-and-web-client.md)

## Structure

### HTTP server

- Serves: R-1, R-2, R-3, R-4, R-5, R-6, R-7, R-8, R-9, R-10
- Location: `api/cmd/server/`, `api/internal/http/`

Routes requests, serves the built web client, and applies the session middleware to every `/api/` route except `POST /api/signup` and `POST /api/signin`. Handlers only parse input and call the account and task services; they never query the database directly.

Every request and response body is JSON; an error is `{"error": "<message the page shows>"}`.

| Route | Request | Responses |
|---|---|---|
| `POST /api/signup` | `username`, `password` | `201`, signed in, session cookie set; `400` a password under 12 characters, or a username with `@`; `409` username taken |
| `POST /api/signin` | `username`, `password` | `200`, session cookie set; `401` wrong username or password; `429` with `retryAt`, while the account is blocked |
| `POST /api/signout` | none | `204`, session deleted and cookie cleared |
| `GET /api/tasks` | `?done=false` to leave out done tasks | `200` with the person's own tasks |
| `POST /api/tasks` | `title`, optional `dueDate` | `201` with the task; `400` an empty or too long title |
| `GET /api/tasks/{id}` | none | `200` with the task; `404` "Task not found" |
| `PATCH /api/tasks/{id}` | any of `title`, `dueDate`, `done` | `200` with the task; `400` as for `POST`; `404` "Task not found" |
| `DELETE /api/tasks/{id}` | none | `204`; `404` "Task not found" |

Every `/api/tasks` route answers `401` without a valid, unexpired session.

### Accounts and sessions

- Serves: R-1, R-2, R-8
- Location: `api/internal/account/`

Sign-up (username uniqueness, no `@` in a username, password length of at least 12), Argon2id hashing, sign-in with the failed-attempt counter and the 15-minute block, and server-side sessions (7 days, see [ADR 0003](adr/0003-password-sign-in-with-server-sessions.md)).

### Tasks

- Serves: R-3, R-4, R-5, R-6, R-7, R-9
- Location: `api/internal/task/`

Create, list (optionally without done tasks), update, and delete. Every function takes the user ID from the session as its first argument, and every SQL statement includes `WHERE user_id = ?`. A task that exists but belongs to someone else is reported as not found, the same as a missing task.

### Storage

- Serves: R-1, R-3, R-4, R-5, R-6
- Location: `api/internal/store/`

Opens the SQLite file, runs the schema migrations at start-up, and provides the queries used by the services. See [ADR 0002](adr/0002-sqlite-database.md).

### Web client

- Serves: R-1, R-2, R-3, R-4, R-5, R-6, R-8, R-9, R-10
- Location: `web/src/`

Sign-up, sign-in, and task list pages. Task titles are rendered as React text, never as HTML. The pages are styled with CSS Modules and the tokens in `web/src/styles/tokens.css`, without a UI library, as "Look" below says (R-10). The client never decides access; it shows what the API returns.

Pages: `/signup`, `/signin`, `/tasks` (the list, from `GET /api/tasks`), and `/tasks/{id}` (one task, from `GET /api/tasks/{id}`). A page that gets `401` shows the sign-in page instead, at the same address. An error's message is shown on the page that made the request.

## Data model

### users

- Owner and access: each row is the user's own; only the account service reads it.

| Field | Type | Notes |
|---|---|---|
| id | integer | primary key |
| username | text | unique, compared in lower case, never contains `@` |
| password_hash | text | Argon2id, with its parameters and salt |
| failed_signins | integer | reset to 0 after a successful sign-in |
| blocked_until | timestamp | null unless blocked (R-8) |

### sessions

- Owner and access: belongs to one user; only the session middleware reads it.

| Field | Type | Notes |
|---|---|---|
| token_hash | text | SHA-256 of the random session token; the token itself is only in the cookie |
| user_id | integer | references users.id |
| expires_at | timestamp | 7 days after sign-in |

### tasks

- Owner and access: owned by `user_id`. Only that user may read, change, or delete it (R-7).

| Field | Type | Notes |
|---|---|---|
| id | integer | primary key |
| user_id | integer | references users.id; part of every query |
| title | text | 1 to 200 characters, stored as typed |
| due_date | date | optional |
| done | boolean | |

## Files it writes when it runs

| What | Part | Default path | How to change it |
|---|---|---|---|
| the SQLite database, `tasks.db`, and the `tasks.db-wal` and `tasks.db-shm` files SQLite writes next to it | Storage | `api/data/` (`data/tasks.db`, from `api/`, where the server is started; the server creates the folder when it is missing) | the `-db` option |

## Libraries and external services

| Name | Version | Kind | Purpose | Serves | New | Check |
|---|---|---|---|---|---|---|
| `modernc.org/sqlite` | pinned in `api/go.mod` | runtime | SQLite driver without C code | R-1, R-3 to R-6 | yes | exists, maintained, no OSV entries for this version (checked 2026-11-08), BSD-3-Clause; works with Go 1.27.4 (checked 2026-11-23); supply chain: the project's own module path, published more than 7 days before, no change of owners, in the Go checksum database (checked 2026-11-23) |
| `golang.org/x/crypto` | pinned in `api/go.mod` | runtime | Argon2id password hashing (`argon2` package only) | R-1, R-2 | yes | exists, maintained by the Go team, BSD-3-Clause; one OSV entry for this version (GO-0000-0001, checked 2026-11-08), in the `openpgp` package, which the app does not import; `govulncheck` must keep reporting it as not called; works with Go 1.27.4 (checked 2026-11-23); supply chain: the project's own module path, published more than 7 days before, no change of owners, in the Go checksum database (checked 2026-11-23) |
| `react`, `react-dom` | pinned in `web/package.json` | runtime | web client | R-1 to R-10 | yes | exist, maintained, no OSV entries for this version (checked 2026-11-08), MIT; works with Node.js 26.13.1 and with the other dependencies (`engines` and peer dependencies, checked 2026-11-23); supply chain: the project's own name, published more than 7 days before, no change of publishers, no install scripts, npm provenance attestation (checked 2026-11-23) |
| `vite` | pinned in `web/package.json` | runtime | builds the web client that is delivered | R-1 to R-10 | yes | exists, maintained, no OSV entries for this version (checked 2026-11-08), MIT; works with Node.js 26.13.1 and with the other dependencies (`engines` and peer dependencies, checked 2026-11-23); supply chain: the project's own name, published more than 7 days before, no change of publishers, no install scripts, npm provenance attestation (checked 2026-11-23) |
| `eslint` | pinned in `web/package.json` | profile tool (`react-spa`) | lints the web client | R-1 to R-10 | yes | exists, maintained, no OSV entries for this version (checked 2026-11-08), MIT; works with Node.js 26.13.1 and with the other dependencies (`engines` and peer dependencies, checked 2026-11-23); supply chain: the project's own name, published more than 7 days before, no change of publishers, no install scripts, npm provenance attestation (checked 2026-11-23) |
| `vitest` | pinned in `web/package.json` | profile tool (`react-spa`) | the web client's unit tests and QA's tests of the pages | R-1 to R-10 | yes | exists, maintained, no OSV entries for this version (checked 2026-11-08), MIT; works with Node.js 26.13.1 and with the other dependencies (`engines` and peer dependencies, checked 2026-11-23); supply chain: the project's own name, published more than 7 days before, no change of publishers, no install scripts, npm provenance attestation (checked 2026-11-23) |
| `jsdom`, `@testing-library/react`, `@testing-library/dom` | pinned in `web/package.json` | profile tool (`react-spa`) | QA's tests show the pages in a simulated browser and use them as a person would | R-1 to R-10 | yes | exist, maintained, no OSV entries for this version (checked 2026-11-08), MIT; works with Node.js 26.13.1 and with the other dependencies (`engines` and peer dependencies, checked 2026-11-23); supply chain: the project's own name, published more than 7 days before, no change of publishers, no install scripts, npm provenance attestation (checked 2026-11-23) |
| `@playwright/test` (with `playwright` and `playwright-core`) | pinned in `web/package.json` | profile tool (`react-spa`) | QA's E2E tests, the profile's E2E tool ([ADR 0069 in keyturn](../../../../../../docs/adr/0069-qa-checks-the-screens-end-to-end-in-a-browser.md)): opens the pages in Chromium at the checked widths, measures them, and takes the screenshots for the client | R-10 | yes | exists, maintained, no OSV entries for this version (checked 2026-11-26), Apache-2.0; works with Node.js 26.13.1 and with the other dependencies (`engines`, checked 2026-11-26); supply chain: the project's own names, published more than 7 days before, no change of publishers (a new release workflow of the same repository, as the [`react-spa` profile](../../../../../../profiles/react-spa/README.md) records), no install scripts, npm provenance attestation (checked 2026-11-26); the browser it downloads for QA, and how QA checks where it comes from, as that profile says |
| `@eslint/js`, `typescript-eslint` | pinned in `web/package.json` | profile tool (`react-spa`) | ESLint's recommended rules and its rules for TypeScript | R-1 to R-10 | yes | exist, maintained, no OSV entries for this version (checked 2026-11-08), MIT; works with Node.js 26.13.1 and with the other dependencies (`engines` and peer dependencies, checked 2026-11-23); supply chain: the project's own name, published more than 7 days before, no change of publishers, no install scripts, npm provenance attestation (checked 2026-11-23) |
| `typescript` | pinned in `web/package.json` | profile tool (`react-spa`) | type checks the web client's code; a peer dependency of `typescript-eslint` | R-1 to R-10 | yes | exists, maintained, no OSV entries for this version (checked 2026-11-08), Apache-2.0; 6.0, the newest release `typescript-eslint` supports (its peer dependency asks for below 6.1, checked 2026-11-23), not the newest stable 7.0, as the [`react-spa` profile](../../../../../../profiles/react-spa/README.md) says; works with Node.js 26.13.1; supply chain: the project's own name, published more than 7 days before, no change of publishers, no install scripts, npm provenance attestation (checked 2026-11-23) |
| `prettier` | pinned in `web/package.json` | profile tool (`react-spa`) | formats the web client's code | R-1 to R-10 | yes | exists, maintained, no OSV entries for this version (checked 2026-11-08), MIT; works with Node.js 26.13.1 and with the other dependencies (`engines` and peer dependencies, checked 2026-11-23); supply chain: the project's own name, published more than 7 days before, no change of publishers, no install scripts, npm provenance attestation (checked 2026-11-23) |
| `golangci-lint` | pinned in `api/go.mod` (`tool` directive) | profile tool (`go`) | lints the API's code | R-1 to R-10 | yes | exists, maintained, no OSV entries for this version (checked 2026-11-08), GPL-3.0, used only as a tool, never linked into the app; works with Go 1.27.4 (checked 2026-11-23); supply chain: the project's own module path, published more than 7 days before, no change of owners, in the Go checksum database (checked 2026-11-23) |

Not listed, as they are not dependencies ([ADR 0015 in keyturn](../../../../../../docs/adr/0015-dependency-kinds.md)): the Go and Node.js toolchains, covered by approving the stack, and the gate's scanners (`gosec`, `govulncheck`, Semgrep, gitleaks), which the gate installs outside the project.

No external services.

## Look

- Look baseline: standard, from the requirements' "Look"
- UI library: none
- Styling method: CSS Modules, with the tokens as CSS custom properties, see [ADR 0005](adr/0005-css-modules-and-one-token-file.md)
- Token file: `web/src/styles/tokens.css`
- Checked widths: phone 360 px, desktop 1280 px; breakpoint: 600 px

### Tokens

| Token | Value | Used for |
|---|---|---|
| `--space-1` | `4px` | between a label and its field |
| `--space-2` | `8px` | between buttons in a row, and inside a task's row |
| `--space-3` | `16px` | between fields, the page's side padding, a button's side padding |
| `--space-4` | `24px` | between the sections of a page |
| `--font-family` | `system-ui, sans-serif` | all text |
| `--font-size-small` | `0.875rem` | error messages and a task's due date |
| `--font-size-body` | `1rem` | labels, fields, buttons, task titles |
| `--font-size-heading` | `1.5rem` | the page's heading |
| `--line-height` | `1.5` | all text |
| `--font-weight-heading` | `600` | the page's heading |
| `--color-text` | `#1f2328` | text |
| `--color-text-muted` | `#59636e` | a task's due date, and a task that is done |
| `--color-background` | `#ffffff` | the page, fields |
| `--color-border` | `#d1d9e0` | fields, buttons that are not the main one, a task's row |
| `--color-primary` | `#0969da` | the main button of a form (sign up, sign in, add) |
| `--color-on-primary` | `#ffffff` | text on the main button |
| `--color-error` | `#d1242f` | error messages, and the border of a field with an error |
| `--color-focus` | `#0969da` | the focus outline |
| `--control-height` | `44px` | every field and button |
| `--radius` | `6px` | fields and buttons |
| `--border-width` | `1px` | fields, buttons, a task's row |
| `--focus-outline` | `2px solid var(--color-focus)` | every control that can be focused |
| `--focus-offset` | `2px` | the gap between a control and its focus outline |
| `--page-max-width` | `40rem` | the width of a page's content on a computer |

### How the look's criteria are met

| Criterion | How |
|---|---|
| AC-10 | every field's label is above it, in one column, with `--space-1` between them and `--space-3` between one field and the next; each label is a `<label>` tied to its field |
| AC-11 | every button is `--control-height` high, with `--space-3` padding on each side and `--radius` corners; a task's buttons sit in one row with `--space-2` between them, after the title, which takes the rest of the width and wraps, so a button never covers it |
| AC-12 | each page's content is at most `--page-max-width` wide, with `--space-3` padding on each side; no element has a fixed width wider than 360 px; long words in a task's title wrap; below the 600 px breakpoint a task's buttons move under its title |
| AC-13 | every link, field, and button has `outline: var(--focus-outline)` with `outline-offset: var(--focus-offset)` on `:focus-visible`; no rule removes the outline |

## Walk through the criteria

| Criterion | Starts from | What is done | Answer | Decided from |
|---|---|---|---|---|
| AC-1, after signing in | no account with the username | `POST /api/signup` adds a `users` row and a `sessions` row; `POST /api/signout` deletes the `sessions` row; `POST /api/signin` adds a new one; the page `/tasks` calls `GET /api/tasks` | `200` with an empty list; the person sees their task list | `sessions.token_hash`: the new row matches the cookie, and `sessions.expires_at` is 7 days ahead |
| AC-1, after signing out | signed in, one `sessions` row | `POST /api/signout` deletes the row and clears the cookie; opening the page `/tasks` calls `GET /api/tasks` | `401`; the sign-in page is shown at `/tasks` | `sessions.token_hash`: no row, and no cookie |
| AC-2 | no account with the username | `POST /api/signup` with an 11-character password; nothing is stored | `400`; the sign-up page says the password must be at least 12 characters long | none: the answer depends only on the password sent, not on anything stored |
| AC-3 | signed in, no tasks | `POST /api/tasks` with the title `<b>Buy milk</b>` and a due date adds a `tasks` row; `/tasks` calls `GET /api/tasks` | `200` with the task; the list shows the title as typed, as text, and the due date | `tasks.title` as typed and `tasks.due_date`, where `tasks.user_id` is the session's |
| AC-4, the list | the first account has a task; signed out, then signed in as a second account, so `sessions.user_id` is the second's | `/tasks` calls `GET /api/tasks` | `200` with the second account's tasks only; the first account's task is not shown | `tasks.user_id`: the first account's, not the session's |
| AC-4, the copied link | as above | the page `/tasks/{id}` calls `GET /api/tasks/{id}` | `404`; the page shows "Task not found" | `tasks.user_id`: the row exists, with another user's ID, and is answered as a missing one |
| AC-5 | signed in, one task with `tasks.done` false | `PATCH /api/tasks/{id}` sets `title`, and again sets `done`; reloading `/tasks` calls `GET /api/tasks` | `200`; the list shows the new title and the task as done | `tasks.title`: the new one; `tasks.done`: true |
| AC-6 | signed in, one task | `DELETE /api/tasks/{id}` deletes the `tasks` row; reloading `/tasks` calls `GET /api/tasks` | `200` without the task; the list does not show it | `tasks`: no row with that ID |
| AC-7 | an account with `users.failed_signins` 0, signed out | `POST /api/signin` with a wrong password five times: the count reaches 5, and `blocked_until` is set to 15 minutes later; `POST /api/signin` with the right password | `429` with `retryAt`; no session is made, and the page says when to try again | `users.blocked_until`: 15 minutes after the fifth attempt, still ahead |
| AC-8, hidden | signed in, one task with `tasks.done` true | choosing to hide done tasks on `/tasks` calls `GET /api/tasks?done=false` | `200` without the task; it disappears from the list | `tasks.done`: true |
| AC-8, shown again | as above, done tasks hidden | choosing to show them calls `GET /api/tasks` | `200` with the task; it is back in the list, as done | `tasks.done`: true, not filtered |
| AC-9 | no account with the username | `POST /api/signup` with `me@example.com`; nothing is stored | `400`; the sign-up page says a username cannot contain `@` | none: the answer depends only on the username sent, not on anything stored |

### What ends or takes away a state

| What ends it | Comes from | What is left of the record | The next answer | Criteria it touches |
|---|---|---|---|---|
| `POST /api/signout` | R-2, [ADR 0003](adr/0003-password-sign-in-with-server-sessions.md) | nothing: the `sessions` row is deleted | `GET /api/tasks`: `401`; the sign-in page | AC-1, which asks for that page; AC-4 and AC-7, which sign in again or try to |
| 7 days after sign-in | T-2, [ADR 0003](adr/0003-password-sign-in-with-server-sessions.md) | a `sessions` row whose `expires_at` has passed, never accepted | `GET /api/tasks`: `401`; the sign-in page | none: no criterion lasts 7 days |
| The fifth wrong password in a row | R-8, T-3 | the `users` row, with `blocked_until` set; open sessions stay | `POST /api/signin`: `429` with `retryAt`; a signed-in person's requests still get `200` | AC-7 |
| `POST /api/signin` with the right password, when not blocked | R-8 | the `users` row, with `failed_signins` back to 0 | the next wrong password: `401`, counted as the first | AC-7, whose five wrong passwords come in a row, with no sign-in between them |
| 15 minutes after the fifth wrong password | R-8 | the `users` row, with `blocked_until` passed | `POST /api/signin` with the right password: `200` | AC-7, whose message names that time |
| `DELETE /api/tasks/{id}` | R-6 | nothing: the `tasks` row is deleted | `GET /api/tasks/{id}`: `404` "Task not found"; `GET /api/tasks`: `200` without it | AC-6 |

## Areas the work may change

| Path | What changes | Serves |
|---|---|---|
| `api/cmd/server/**` | the program's entry point | R-1 to R-10 |
| `api/internal/http/**` | routes, handlers, session middleware | R-1 to R-10 |
| `api/internal/account/**` | accounts, passwords, sessions, sign-in limits | R-1, R-2, R-8 |
| `api/internal/task/**` | task operations | R-3 to R-7, R-9 |
| `api/internal/store/**` | schema, migrations, queries | R-1, R-3 to R-6 |
| `api/go.mod`, `api/go.sum` | the two approved Go dependencies only | R-1 to R-6 |
| `web/src/**`, `web/index.html` | pages, components, their CSS Modules, and the token file `web/src/styles/tokens.css` | R-1 to R-6, R-8 to R-10 |
| `web/package.json`, `web/package-lock.json` | the runtime npm dependencies listed above only (approved in ADR 0004); the `react-spa` profile's development tools are installed by `conventions`, and their versions never change here | R-1 to R-10 |
| `web/vite.config.ts` | the development server's proxy to the API only (added in delivery 1, see the delivery report) | R-1 to R-10 |

## QA's tests

| Path | What is tested there |
|---|---|
| `api/qa/**` | the API, through its HTTP interface only |
| `web/qa/**` | the pages, rendered in `jsdom` through the components the web client exports, with the API's answers stubbed; and, in `web/qa/e2e/`, the look of the pages in Chromium, through the running deliverable (R-10) |

## Services the tests need

None.

## The gate's workflow

- Compared with: blob `5d0f3c1e9a7b42688f1c0d2e4b6a8c9d7e5f3a1b` on the default branch, on 2026-11-23
- Change needed: none

| What | This design | The workflow |
|---|---|---|
| Stack | Go and `golangci-lint` v2 for `api/`, Node.js for `web/` | the same |
| Folders | `api/`, `web/` | reads `api/go.mod`; names no other folder |
| Versions | Go 1.27.4, Node.js 26.13.1 | Go from `api/go.mod`, which gets 1.27.4; Node.js 26.13.1 |
| Services | none | none |

## Requirements coverage

| Requirement | Parts |
|---|---|
| R-1 | Accounts and sessions, Storage, HTTP server, Web client |
| R-2 | Accounts and sessions, HTTP server, Web client |
| R-3 | Tasks, Storage, Web client |
| R-4 | Tasks, Storage, Web client |
| R-5 | Tasks, Storage, Web client |
| R-6 | Tasks, Storage, Web client |
| R-7 | Tasks, HTTP server |
| R-8 | Accounts and sessions, Web client |
| R-9 | Tasks, Web client |
| R-10 | Web client |

## Decisions

- [ADR 0001](adr/0001-one-repository-for-api-and-web-client.md): one repository with `api/` and `web/`
- [ADR 0002](adr/0002-sqlite-database.md): SQLite through `modernc.org/sqlite`
- [ADR 0003](adr/0003-password-sign-in-with-server-sessions.md): server-side sessions and Argon2id
- [ADR 0004](adr/0004-react-and-vite-for-the-web-client.md): React and Vite for the web client
- [ADR 0005](adr/0005-css-modules-and-one-token-file.md): CSS Modules and one token file for the look of the pages

## Open questions

None.
