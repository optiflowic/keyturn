# Worked example: task manager

Every keyturn template, filled in by hand for [the task manager request](../request.md), as the roles would fill them in. Later skills and evaluations can compare their output with it. The client's request asks for sign-up with an email address; the PM proposed usernames instead, so that the app keeps no email address and whether a username is taken can be public (requirements version 2).

- Nothing was built. The commits, test names, results, findings, and tool versions are illustrative: they show what each document should contain, not the result of a real run.
- Versions and vulnerability IDs are made up or left out. Versions of real libraries and tools are not written down, because they go out of date; the documents say where the version is pinned instead (for example, `api/go.mod` or `web/package.json`). Vulnerability IDs, such as `GO-0000-0001`, are made up, so they cannot be mistaken for real advisories.
- Each ADR that chooses a tool or an approach has a "Maintainability after delivery" section ([ADR 0073](../../../../docs/adr/0073-design-weighs-maintainability-after-delivery.md)). Its numbers (stars, downloads, release dates) and its quotes from documentation are real, checked on 2026-11-28, the date each one gives: the sections were added to the example after the ADRs' own date, to show the template's section, so the dates are later than the design's. The request does not say who maintains the app, so every decision gives maintainability the same weight as fit, and [ADR 0002](keyturn/internal/adr/0002-sqlite-database.md) shows a less known choice, which the [design summary](keyturn/client/design-summary.md) tells the client about.
- The example is public, so everything is in English, including the client-facing documents: its [`keyturn/config.json`](keyturn/config.json) sets English-only mode, with Japanese as the client's language. The client read the requirements in a local Japanese translation made with `localize`; the translation itself is not committed.
- The example assumes that the `go` and `react-spa` stack profiles already exist (they come in phase 4), so the development tools they name (golangci-lint, ESLint with its TypeScript rules, Prettier, Vitest, jsdom, Testing Library, and Playwright) are approved by the profile and listed in the design summary for information only ([ADR 0015](../../../../docs/adr/0015-dependency-kinds.md)). Until the profiles exist, those tools would need the client's agreement.
- The folders mirror a project that uses keyturn: `keyturn/client/` for the client, `keyturn/internal/` for the roles.
- The PM asked about the look of the screens on [decision card 3](keyturn/client/decision-card-3.md), sent with requirements version 1, and the client left it to keyturn ([ADR 0066](../../../../docs/adr/0066-requirements-ask-about-the-look-once.md)). In a project, that card would be card 1, since it comes before the architect's cards; it is numbered 3 here only because it was added to the example after cards 1 and 2, which other documents link to.
- The requirements' "Where it runs" section ([ADR 0083](../../../../docs/adr/0083-requirements-say-where-it-runs.md)) proposes the environment from the request ("I will run it myself on a small server"), so approving the requirements confirmed it, and no card asked about it; the design summary says how it led to one program with its data in one file. The request does not say on which devices the app is used, so the PM asked about the browsers and devices on [decision card 4](keyturn/client/decision-card-4.md), sent with version 1 ([ADR 0084](../../../../docs/adr/0084-requirements-name-the-browsers-and-devices.md)). The client chose another option than the recommendation (Chrome on a computer, and pages that fit a phone's screen), so version 1 was not approved, and version 2 wrote the answer in. QA checked Chrome with Chromium, and the phone at the design's widths, so nothing is left to the client. Card 4 would be card 2 in a project; it is numbered 4 for the same reason as card 3.
- The PM sent [decision card 5](keyturn/client/decision-card-5.md), about how the development tools are chosen, with requirements version 1, since the repository had no code yet, and the client left it to keyturn; `keyturn/config.json` records it as `"environment": "keyturn"` ([ADR 0153](../../../../docs/adr/0153-the-card-about-the-development-tools-and-how-conventions-pins-them.md)). The parts use keyturn's own `go` and `react-spa` profiles, which pin nothing, so `conventions` pinned no environment, and the delivery report has no line about pinned tools. For the same reason, the tool for each check is the one those profiles name, not chosen and compared in a project ADR ([ADR 0154](../../../../docs/adr/0154-the-tool-for-each-check-is-chosen-recorded-probed-and-fixed-per-project.md)): with a project's own profile, `conventions` would record each tool, its sources, and its supply-chain check in the profile's ADR, protect every configuration file each tool reads, and list each tool as not yet probed under "What this profile does not check" until keyturn #135.
- It shows the project at the end of delivery 1. The work was split into two deliveries so that each covers no more than about ten acceptance criteria ([ADR 0070](../../../../docs/adr/0070-client-test-report-and-acceptance-without-required-checks.md)): delivery 1 covers R-1 to R-4, R-7, R-8, and R-10 (ten criteria); delivery 2 (not shown) covers R-5, R-6, and R-9. QA checked every criterion of delivery 1 by using the pages in a browser, and the client's [test report](keyturn/client/test-report.md) shows how, with screenshots, so the acceptance guide asks the client no check. R-10, the look of the pages, is checked in every delivery that ships pages, on the pages it ships, with the screenshots under the test report's "The screens" ([ADR 0069](../../../../docs/adr/0069-qa-checks-the-screens-end-to-end-in-a-browser.md)).
- The screenshots in [`keyturn/client/evidence/delivery-1/`](keyturn/client/evidence/delivery-1/) are real, but nothing of the application was built: they were taken with Playwright, as QA's tests would take them, of a small static copy of the pages, in the states the tests reach, written with the design's tokens. That copy is not part of the example.

## Documents

| Document | Template | Filled in by |
|---|---|---|
| [`keyturn/config.json`](keyturn/config.json) | written by `project-config` (no template); `parts`, the stack profile of `api/` and `web/`, added with the design (ADR 0028 in keyturn's `docs/adr/`) | PM, with the client; the architect for `parts` |
| [`keyturn/client/requirements.md`](keyturn/client/requirements.md) | `templates/client/requirements.md` | PM |
| [`keyturn/client/approvals.md`](keyturn/client/approvals.md) | `templates/client/approvals.md` | PM |
| [`keyturn/client/decision-card-1.md`](keyturn/client/decision-card-1.md) | `templates/client/decision-card.md` | Architect |
| [`keyturn/client/decision-card-2.md`](keyturn/client/decision-card-2.md) | `templates/client/decision-card.md` | Architect |
| [`keyturn/client/decision-card-3.md`](keyturn/client/decision-card-3.md) | `templates/client/decision-card.md` | PM |
| [`keyturn/client/decision-card-4.md`](keyturn/client/decision-card-4.md) | `templates/client/decision-card.md` | PM |
| [`keyturn/client/decision-card-5.md`](keyturn/client/decision-card-5.md) | `templates/client/decision-card.md` | PM |
| [`keyturn/client/design-summary.md`](keyturn/client/design-summary.md) | `templates/client/design-summary.md` | Architect |
| [`keyturn/client/test-report.md`](keyturn/client/test-report.md) | `templates/client/test-report.md` | PM |
| [`keyturn/client/acceptance-guide.md`](keyturn/client/acceptance-guide.md) | `templates/client/acceptance-guide.md` | PM |
| [`keyturn/client/delivery-report.md`](keyturn/client/delivery-report.md) | `templates/client/delivery-report.md` | PM |
| [`keyturn/internal/design.md`](keyturn/internal/design.md) | `templates/internal/design.md` | Architect |
| [`keyturn/internal/threat-model.md`](keyturn/internal/threat-model.md) | `templates/internal/threat-model.md` | Architect |
| [`keyturn/internal/adr/`](keyturn/internal/adr/) | `templates/internal/adr.md` | Architect |
| [`keyturn/internal/conventions.md`](keyturn/internal/conventions.md) | `templates/internal/conventions.md` | Standards |
| [`keyturn/internal/handoff.md`](keyturn/internal/handoff.md) | `templates/internal/handoff.md` | Developer |
| [`keyturn/internal/test-report.md`](keyturn/internal/test-report.md) | `templates/internal/test-report.md` | QA |
| [`keyturn/internal/review.md`](keyturn/internal/review.md) | `templates/internal/review.md` | Reviewer |
| [`keyturn/internal/security-review.md`](keyturn/internal/security-review.md) | `templates/internal/review.md` | Security |
| [`keyturn/internal/state/delivery-1.md`](keyturn/internal/state/delivery-1.md) | `templates/internal/state.md` | `deliver` |

## Checking the approval record

[`approvals.md`](keyturn/client/approvals.md) has one row per version sent to the client (version 1, not approved for the answer on decision card 4, and version 2); the current row is version 2's. Each row records two hashes, taken when that version was sent: the SHA-256 of `requirements.md` (also the `sha256` on the first line of the Japanese translation), and the SHA-256 of the translation file the client read. The translation is kept only locally, so only the first one can be checked from this repository. To check that the approval is still current, from the repository root:

```sh
shasum -a 256 evals/requests/task-manager/example/keyturn/client/requirements.md
```

If the result differs from the version 2 row in `approvals.md`, the requirements changed after the approval, and the approval is stale.

The repository's `.gitattributes` makes Git write these documents with LF in every checkout, whatever `core.autocrlf` says, so the hash is the same on every platform, as it must be in a real project ([ADR 0012](../../../../docs/adr/0012-stable-approval-hashes.md)). In the project, the PM would keep the Japanese translation the client approved next to the current translation, as `.keyturn/i18n/ja/keyturn/client/requirements.v2.approved.md`, so that its link to `approvals.md` still opens the current status.
