# 0084. The requirements of a deliverable with screens always name the browsers and devices that must work, and what QA cannot check

- Status: accepted
- Date: 2026-12-03
- Supersedes: in [0082](0082-qa-checks-every-named-browser-the-tool-runs.md), where the named browsers are written: also in the requirements' "Where it runs" section

## Context

[ADR 0082](0082-qa-checks-every-named-browser-the-tool-runs.md) has QA check the screens in every browser the requirements name that the E2E tool can run, and leave to the client, as checks of the acceptance guide, the browsers and devices it cannot run (for example, a real phone). It also gives rules for wording that names no browser ("a phone" means the design's checked widths), and the profile's default browser when the requirements name none. But nothing made `spec` decide the browsers with the client: "Easily missed questions" in `skills/spec/SKILL.md` lists them, and a request that does not mention them got requirements that do not either. The client then learned which browsers were checked, and which they had to check by hand, only at the acceptance (#225).

What constrains the answer:

- The browsers and devices that must work decide what QA checks and what the client checks by hand at acceptance, so they belong to what the client approves, with the requirements.
- The client's attention is limited: a reasonable proposal is approved with the requirements, and a separate question is asked only when no reasonable proposal exists ("Client attention budget" in `docs/design/documents.md`).
- Which browsers the E2E tool runs, and what each stands for, is the stack profile's, which the design chooses after the requirements ([ADR 0082](0082-qa-checks-every-named-browser-the-tool-runs.md)). What no tool runs is known before: a real phone or tablet, and an emulated device, which is a window size, not the device.

## Options considered

1. **Keep the fallback rules only.** Requirements that name no browser are checked in the profile's default one; the client learns at acceptance what was not checked.
2. **Always ask on a card.** Every project with screens gets one more question, also when the request already says who uses it and on what.
3. **Always in the requirements: a recommendation approved with them when the request allows inferring it, otherwise one card with a recommendation; and what QA cannot check said with them.**

## Decision

Option 3.

- The "Where it runs" section of the requirements ([ADR 0083](0083-requirements-say-where-it-runs.md)) has, for a deliverable with screens, three more fields, in every version:
  - **Browsers and devices**: those that must work, by name or by the system or device they run on (for example, "the current Chrome and Safari on a computer, and Safari on an iPhone"), with the current version unless the client needs an older one. A deliverable without screens writes `none (no screens)`.
  - **What our tests cannot check**: which of them QA cannot check (for example, a real phone, or a system QA does not run on), and what it means for the client: that they check it by hand at acceptance, with one check per browser or device, or that nothing is left to them.
  - **Browsers decided on**: as "Decided on" for the environment.
- `spec` decides them with the client when the requirements are written, never reads them in later. When the request says who uses the deliverable and on what (for example, staff on the office's computers, customers on their phones), `spec` writes them as a recommendation, and approving the requirements confirms it. When it does not, `spec` asks once, on one decision card with a recommendation, sent with the requirements, handled as the card about the look's ([ADR 0066](0066-requirements-ask-about-the-look-once.md)). The recommendation comes from who uses the deliverable and for what: the browsers and devices those people use, as few as cover them. "Leave it to you" takes it.
- What QA cannot check is written from what no tool runs on QA's side: any browser on a real phone or tablet, and a named operating system (for example, Windows), which QA checks only when it happens to run on it. Which browser stands for which is the profile's, decided with the design ([ADR 0082](0082-qa-checks-every-named-browser-the-tool-runs.md)): the requirements say that the browsers on a computer are checked with browsers of the same engine, not the branded ones, and the client's test report names what stood for each.
- `design` compares the named browsers and devices with what the E2E tool it chooses runs, once it chooses it. A named browser the tool cannot run, which the requirements do not already leave to the client, is a decision the client must agree to in the design summary, not information: they approved the requirements expecting QA to check it. Its options are another tool, or that the client checks it by hand at acceptance. The design summary also says, for information, what stands for each named browser.
- The browsers named in that section are named browsers in the sense of [ADR 0082](0082-qa-checks-every-named-browser-the-tool-runs.md), as those named in a requirement, a criterion, or "Look". The rules for wording that names no browser stay only as the fallback for requirements written before this field existed.
- A later version keeps the confirmed answer and asks nothing new; a change is a change to the requirements. Requirements written before the field existed get it with their next version.

## Reasons

- The client approves, before anything is built, what is checked and what is left to them, so the acceptance brings no surprise.
- Requests that say who uses the deliverable and on what are common, and cost the client nothing more than approving the requirements; a card is asked only when the requirements would otherwise guess.
- A recommendation from the users and the purpose keeps the list short, so QA's run and the client's checks stay small.
- Option 1 leaves the decision to the profile, which the client never approved; option 2 asks also when the request already answers.

## Consequences

- `skills/spec/SKILL.md` writes the fields in every version of a deliverable with screens and proposes them or asks once; `templates/client/requirements.md` has them, with their comment.
- `skills/qa/SKILL.md` reads the named browsers also from "Where it runs". `skills/design/SKILL.md` compares them with the E2E tool it chooses.
- The worked example in `evals/requests/task-manager/example/` asks on a card, and the client's answer names Chrome on a computer; its reports name it.
- Not checked: whether the client's answer covers everyone who will use the deliverable; their approval settles it.
