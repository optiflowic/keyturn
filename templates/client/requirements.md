<!--
Template: requirements (client-facing). Filled in by the PM.

- Write for a client who does not read code: no code, no unexplained jargon.
- Write in the client's language, unless the project uses English-only mode.
- Keep every ID (R-n, AC-n) exactly as it is, in every language.
- Once a version is sent for approval, do not change this file, not even "Status" or "What you need to do".
  The approval is recorded in approvals.md by the file's SHA-256, so any edit makes it stale. A change starts a new version (see Changelog).
- Delete these comments, and every placeholder in <angle brackets>, when you fill in the template.
-->

# Requirements: <name of what is being built>

<!-- "Status" stops at "waiting for approval". Keep the sentence below it: the file is not changed after it is sent, so the client needs to know where the current state is. -->

Status: <draft | waiting for approval>

This status, and "What you need to do", describe this version as it was sent to you. Whether it is approved, and what to do now, is in [approvals.md](approvals.md).

## Summary

<!-- About three lines: what will be built, for whom, and how the client will know it works. -->

<summary>

## What you need to do

<!-- Only what the client must do or decide now. Leave the list empty, with "Nothing right now.", when there is nothing. -->

> [!IMPORTANT]
> - <for example: read R-1 to R-6 and AC-1 to AC-9, check the priority of each requirement, and approve them, or tell us what to change>
> - <with screens, while the look is not decided yet (the first version, or a later one that adds the look): answer decision card n about the look. If you choose another option than our recommendation, we send a new version with it, and this one is not approved as it is>
> - <when a card asks where it runs, or which browsers and devices must work: answer it, in the same way>

## Background

<!-- Why this is needed and who will use it. A few sentences. -->

<background>

## Requirements

<!--
One heading per requirement: what the deliverable does, in one or two sentences.
- Number in order (R-1, R-2, ...). An ID is never changed or reused.
- Give each requirement a priority: Must or Nice to have. You only propose it; the client decides it when approving. Keep "Must" for what the deliverable is useless without.
  Never lower the priority of a needed requirement, or merge acceptance criteria, to make a delivery smaller. A delivery builds about ten acceptance criteria at most (on a change, those added or changed since the last accepted delivery): when it needs more, split the work into deliveries instead (ADR 0070 and ADR 0106 in keyturn's `docs/adr/`).
- To remove a requirement, keep it, add "(removed)" to its heading, and replace the text with when and why it was removed.
-->

### R-1: <short title>

Priority: <Must | Nice to have>

<what the deliverable does>

## Acceptance criteria

<!--
One heading per check that decides whether a requirement is met.
- Each criterion covers at least one requirement, and every requirement that is not removed is covered by at least one criterion that is not removed.
- The expected result must be something a person can observe, not "works correctly".
- Numbering follows the same rules as requirements.
- To remove a criterion, keep it, add "(removed)" to its heading, keep the Covers line, and replace the other lines with when and why it was removed. A removed criterion no longer counts as covering its requirements.
-->

### AC-1: <short title>

- Covers: R-1
- When: <what the user does, or the situation>
- Expected result: <what the user sees or what happens>

## Misuse

<!--
How the deliverable could be misused or attacked, and the requirement that prevents it.
Think about other users, people who are not signed in, and wrong or harmful input.
Every entry names at least one requirement. If none prevents it, add a requirement.
If the deliverable can act on systems or data that are not the user's own (for example, a vulnerability scanner),
it must only act on targets the user is authorized to use, checked before it acts (for example, by verifying domain ownership).
Add this as a requirement.
-->

- <how it could be misused>: prevented by R-<n>

## Look

<!--
Required. How the screens should look, so that they are judged by criteria the client agreed to, not only by whether they work.
- A deliverable without screens: write "Look baseline: none (no screens)", one sentence saying it has no screens, and nothing else in this section.
- A deliverable with screens: the PM asks the client once, on one decision card with a recommendation, sent with the first version whose look is not decided yet (the first version, or a later one that adds screens or this section, as the `spec` skill's "Look" says):
  how far the look is worked out, and whether a UI library is used, and which one. Until the card is answered, the fields
  give the recommended answer, as a proposal. "Leave it to you" is a valid answer: the recommendation is taken.
- Look baseline: "standard" (a tidy minimum) or "worked out" (worked out further).
- UI library: "none", the name of the one the client chose, or "chosen by the architect" (the client wants one and leaves which to us:
  the architect chooses it for the stack, and the client agrees to it with the design). A UI library is a direct dependency:
  the architect checks it as any other.
- Decided on: the decision card, and, once it is answered, what the client chose or that they left it to us.
- The look's criteria are requirements (Must) and acceptance criteria in their sections above, like any other. Name them here.
  They always include the tidy minimum, each as something a person sees: each label sits next to or above its input, with
  space between them; buttons with the same role have the same size and line up; no horizontal scroll at phone width;
  a control you move to with the keyboard is visibly marked. "worked out", or a UI library, adds what it brings
  (for example, the same colors, type sizes, and spacing on every page), also as criteria a person can check.
- Every delivery that ships screens checks the look's criteria on the screens it ships. The look's requirements are part of
  every such delivery, never put off to a later one.
-->

- Look baseline: <standard | worked out | none (no screens)>
- UI library: <none | name | chosen by the architect>
- Decided on: <decision card n: what you chose, or that you left it to us | our proposal; decision card n decides it>
- Requirements: <R-n>, with <AC-n to AC-n>

## Where it runs

<!--
Required, in every version, whether or not the request mentions it: where the deliverable will run, so that it is designed for an
environment the client confirmed (keyturn's ADR 0083), and, with screens, the browsers and devices that must work (ADR 0084).
- The PM proposes the most likely answer from the request: approving these requirements confirms it. When the request gives nothing
  to propose from, or a wrong guess would change the structure a lot, the PM asks once, on one decision card with a recommendation,
  sent with this version; the fields then give the recommendation, as a proposal. "Leave it to you" is a valid answer.
- Where: sorted by who looks after the server's system and its updates, not by where it stands: "only on your own computer",
  "on a server you manage" (you or your people look after it: your own hardware, or a server you rent, such as a virtual server),
  "on managed cloud services" (the provider looks after the servers, and you use its services), or "other: <what it runs on>"
  for anything else (for example, a device of its own, or phones as an app), with who looks after it in "Operated by".
- Provider: who you rent the server from, or the managed cloud provider, and whether you already use it (an account, services,
  people who know it); "not decided" (you leave it to the architect, and agree to it with the design); or "none (your own hardware)".
- Operated by: who runs it after delivery: you or your own people, another company, or nobody (for example, a tool you run by hand).
- Constraints: your internal rules, where data may be kept (a country or region, an approved provider), and anything else
  the environment must meet, or "none you told us".
- Decided on: where these four come from: your request, which approving this version confirms; the decision card and what you chose
  or that you left it to us; or "our proposal; decision card n decides it".
- Browsers and devices: with screens, those that must work, by name or by the system or device they run on, the current version
  unless you need an older one. Without screens: "none (no screens)", and no line after it.
- What our tests cannot check: which of those our tester cannot use (any browser on a real phone or tablet, an operating system
  named), and what it means for you: a check you do by hand at acceptance, one per browser or device. Say also that browsers on a
  computer are checked with browsers of the same engine, not the branded ones. "Nothing" when nothing is left to you.
- Browsers decided on: as "Decided on", for the browsers and devices.
- Deploying is not part of the work: you, or whoever you choose, do it. A change to this section later is a change to the requirements.
-->

- Where: <only on your own computer | on a server you manage | on managed cloud services | other: what it runs on>
- Provider: <provider, and whether you already use it | not decided | none (your own hardware)>
- Operated by: <you or your own people | another company | nobody: you run it by hand>
- Constraints: <what the environment must meet | none you told us>
- Decided on: <your request: what it says, confirmed by approving this version | decision card n: what you chose, or that you left it to us | our proposal; decision card n decides it>
- Browsers and devices: <for example: the current Chrome and Safari on a computer, and Safari on an iPhone | none (no screens)>
- What our tests cannot check: <which of them, and what it means for you | nothing>
- Browsers decided on: <your request: what it says, confirmed by approving this version | decision card n: what you chose, or that you left it to us | our proposal; decision card n decides it>

## Out of scope

<!-- What this work will not do, so there is no surprise at delivery. -->

- <what is not included>

## Changelog

<!--
One row per version sent for approval. Version 1 is the first one.
Add the row before sending the version for approval: the client approves the file as it is, with this row in it.
-->

| Version | Date | Change |
|---|---|---|
| 1 | <YYYY-MM-DD> | First version |
