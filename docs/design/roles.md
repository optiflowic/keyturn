# Roles

## Phase 1 roles

| Role | Skill | Input | Output |
|---|---|---|---|
| PM | spec | Client request | requirements.md (client), acceptance criteria |
| Architect | design | requirements.md, stack profile | Design document, decision records, threat model, design-summary.md (client) |
| Standards | conventions | Stack profile, design document | conventions.md, linter and formatter configs, custom rules |
| Developer | implement | requirements.md, design document, conventions | Deliverable, handoff notes |
| QA | qa | requirements.md (never the implementation) | Tests, detailed test report, screenshots as evidence |
| Security | security-review | Threat model, git diff, gate scan results | Security findings, triage of scan results |
| Reviewer | review | git diff, design document, conventions.md | Review findings |

The `deliver` pipeline runs these in order and ends by producing `test-report.md`, `acceptance-guide.md`, and `delivery-report.md` for the client, written in a context of their own from the committed records, with the gate's log of the final head ([ADR 0033](../adr/0033-delivery-documents-from-the-records.md), [ADR 0070](../adr/0070-client-test-report-and-acceptance-without-required-checks.md)).

Each role runs in a context of its own, and `deliver` checkpoints every step in the task state file. After each `implement` step, `deliver` runs the gate; when it passes, QA, the security role, and the reviewer all run before anything goes back. QA runs the gate on its own tests before it reports and fixes what fails in them, and its tests rely only on what is committed; when the gate fails on QA's tests anyway, the maintainer may decide that QA fixes them, which does not count as a round of rework ([ADR 0064](../adr/0064-qa-runs-the-gate-on-its-tests-and-fixes-them.md)). The gate marks a failure that is only in QA's folders (its check passes with them removed); when every failure of the gate after `implement` is marked, the work goes on with QA in the same round, without counting a round, and the developer only ever gets the failures that are not marked ([ADR 0065](../adr/0065-gate-marks-failures-only-in-qa-s-folders.md)), unless the maintainer decides otherwise after a failure in CI ([ADR 0091](../adr/0091-ci-gate-passes-before-the-acceptance.md)). A failing gate, a failing test, or a high or medium finding (except a medium finding of the reviewer that the client accepted on a decision card, [ADR 0042](../adr/0042-pm-merges-on-machine-checked-conditions.md)) sends the work back to the developer with every open finding (except a finding that a threat is rated too low, or a finding of the reviewer at a design answer, which are the architect's and stop the task for the maintainer, [ADR 0061](../adr/0061-answer-findings-stop-for-the-maintainer.md), and with a question QA asks for the design, which the architect answers first, [ADR 0060](../adr/0060-design-answers-for-qa-and-threat-ratings.md); a design answer the maintainer has withdrawn after the round's checks sends the work back too, [ADR 0062](../adr/0062-design-answers-withdrawn-by-the-maintainer-s-decision.md)), up to a rework limit (3 rounds by default, set in `keyturn/config.json`); low findings alone are listed in the delivery report ([ADR 0030](../adr/0030-deliver-rework-loop.md)). During the MVP, one task runs at a time (a new one also waits while a task branch is not merged, unless the person says to start anyway, [ADR 0034](../adr/0034-new-task-waits-for-unmerged-task-branches.md)), and its requirements, design, and conventions are fixed once `implement` starts: the design step waits until the client has answered everything it asked, and a later need to change them stops the task for the maintainer ([ADR 0031](../adr/0031-documents-fixed-once-implement-starts.md); a question from the developer or QA that only asks what they leave open is answered by the architect in a document of its own, without changing them, [ADR 0058](../adr/0058-design-answers-during-implement.md), and there, by the maintainer's decision, the architect also raises a threat's rating that the security role found too low, which sends no work back to the developer, [ADR 0060](../adr/0060-design-answers-for-qa-and-threat-ratings.md); before it starts, the maintainer may have them redone, and vouches for the result outside the branch ([ADR 0057](../adr/0057-documents-redone-before-implement-vouched-by-the-maintainer.md))).

The work is delivered as a pull request: `deliver` pushes the task branch and opens it, `deliver` posts the security role's and the reviewer's committed findings on it as comment reviews (the reports stay the record; the roles themselves never push or post, [ADR 0045](../adr/0045-deliver-posts-the-review-reports-on-the-pull-request.md)), and the PM merges it once the client has accepted the delivery and the machine checks pass ([ADR 0041](../adr/0041-agents-push-task-branches-and-open-pull-requests.md), [ADR 0042](../adr/0042-pm-merges-on-machine-checked-conditions.md)).

## Architect

The architect turns requirements into a design that fits their size and nature.

- Chooses the tech stack (within the available profiles), structure, data model, and libraries, from the requirements' "Where it runs": never for an environment it does not allow, and the design summary says how the environment led to the choice ([ADR 0083](../adr/0083-requirements-say-where-it-runs.md)).
- Decides the repository's shape (how many repositories, and the folders) from the project's scale, its team, and how it runs, with no shape as the default ([ADR 0094](../adr/0094-design-decides-the-repository-s-shape.md)).
- Compares the stack, the folders, the versions, and the services with the workflow that runs the gate in CI. When they differ, the workflow follows the design: the task stops in the design step with the change for the maintainer to make ([ADR 0092](../adr/0092-design-compared-with-the-gate-s-workflow.md)).
- For each meaningful decision, lists the realistic alternatives, picks one, and records why.
- Weighs how easily the client's people can maintain each tool or approach after delivery against its fit: how widely it is used and whether it is modern, from current signals checked at the time with the date, its documentation, how easy it is to find people who know it, and its stability. Writing a standard feature by hand is one of the options compared, and keeping the dependencies few is not on its own a reason to avoid the standard choice. The weight comes from the request (who maintains the deliverable, for how long, and which tools that team knows), the same as fit when the request says nothing about who maintains it; the ADR records the weight, why, and the comparison with its sources, and the design summary tells the client what it assumed and when it chose a less known option, and why ([ADR 0073](../adr/0073-design-weighs-maintainability-after-delivery.md)). For each such decision, the design summary also shows the client, in plain words, the weight and how widely each compared option is used, whether the stack's current documentation still recommends it, and how easy it is to find people who know it, with the date checked ([ADR 0075](../adr/0075-design-summary-shows-the-maintainability-comparison.md)).
- Puts a decision the client asked to be consulted on (in the approved requirements, or in a decision card's answer or comment, about that decision or its subject: to decide it together, to hear the recommendation and its reasons, or a tool named as an example; one the approved requirements require, or say the client's team uses, is their choice, and one named or required only in a card's comment is asking) under "Must agree" in the design summary, whatever its kind, with the recommendation, the reasons, and the options, and says so when it does not take what the client named; "leave it to you" is not asking, and a card the client already answered is not asked again, nor read as the agreement ([ADR 0074](../adr/0074-decisions-the-client-asked-to-be-consulted-on-need-agreement.md)).
- Scales the design to the project: a small tool gets a simple structure; a larger or multi-user system gets the separation, boundaries, and security controls it needs.
- Writes a threat model covering how the deliverable could be attacked or misused.
- Decides how the look in the requirements' "Look" section is built: the styling method, the design-token file (one by default, or several when the project's scale calls for it) the code takes its spacing, type, colors, and component shapes from instead of literal values, and how each look criterion is met. It chooses the styling method among the realistic options for the stack, the profile's default among them, since any method that keeps the rule for how the pages use the tokens fits, with the client's agreement when it needs a runtime dependency. When the client left the look to keyturn, it takes the best practice at that time for the stack and records it in an ADR, with the alternatives ([ADR 0067](../adr/0067-design-decides-how-the-look-is-built.md), [ADR 0072](../adr/0072-profiles-fix-styling-principles-not-the-tool.md)).
- Once the developer's work has started, answers the developer's questions about what the design leaves open in `design-answers.md`, in its own words, as points the design left open, without copying the questions or changing the design, and only with an answer the developer can build within the areas the work may change and the conventions, their lint rules included ([ADR 0058](../adr/0058-design-answers-during-implement.md)). It answers QA's questions about how a test reaches the deliverable the same way, and, by the maintainer's decision, raises a threat's rating that the security role found too low, or gives the reason it stands, never lowering one; only the security role decides whether that closes its finding ([ADR 0060](../adr/0060-design-answers-for-qa-and-threat-ratings.md)). By the maintainer's decision only, it withdraws an earlier answer that cannot stand, with a new entry that keeps every earlier one, and may answer the gap again; the other roles read the withdrawn answer as void, and a raised rating is never withdrawn ([ADR 0062](../adr/0062-design-answers-withdrawn-by-the-maintainer-s-decision.md)).
- The reviewer checks the implementation against these decisions and against the readability rules.

## Who checks what

Quality and security checks are split between mechanical gates and separate roles, each in its own context:

| Check | Done by |
|---|---|
| Tests pass, lint, formatting, complexity limits | Gate (mechanical) |
| Known vulnerability patterns (SAST), vulnerable dependencies (SCA), leaked secrets | Gate (mechanical) |
| Behavior matches the requirements | QA |
| The screens, end to end in a real browser, with the E2E tool the stack profile or the design names, and screenshots as evidence for the client: every criterion done on the screens, and the look's criteria at the design's checked widths, in every browser the requirements name that the tool can run, the rest left `partly tested` for the client ([ADR 0082](../adr/0082-qa-checks-every-named-browser-the-tool-runs.md)) | QA ([ADR 0069](../adr/0069-qa-checks-the-screens-end-to-end-in-a-browser.md), [ADR 0070](../adr/0070-client-test-report-and-acceptance-without-required-checks.md)) |
| Security issues tools cannot find (authorization logic, data isolation between users, business-logic abuse), and whether the threat model's mitigations are implemented | Security |
| Design fit, readability, conventions | Reviewer |

The developer fixes what any of them report; none of them fix the code themselves.

## Security

The security role reviews the deliverable from an attacker's point of view, in a context separate from the developer and the reviewer.

- Checks the change against the architect's threat model: every listed threat must have a mitigation that is actually implemented.
- The only exception is a risk the client accepted. The client may accept the risk of a low threat, or of the part of a threat that its mitigation does not cover, on a decision card that also offers mitigating it. The security role confirms that the threat is low. A threat that could let someone get in, get more rights, or read, change, or delete data they should not, or that comes through a dependency or an external service, is never accepted. Learning whether an account exists counts as reading data, except for an identifier the approved requirements make public on purpose, such as a unique username; a private identifier, such as an email address, is never covered ([ADR 0016](../adr/0016-account-existence-is-data.md)). Every accepted risk is listed under "Remaining risks" in each delivery report. See [ADR 0010](../adr/0010-accepting-the-risk-of-a-low-threat.md).
- Looks for what scanners usually miss: missing authorization checks, one user reaching another user's data, insecure handling of tokens and sessions, and abuse of business logic.
- Triages scan results from the gate. A finding can only be marked as a false positive by the security role, with a recorded reason; the developer cannot dismiss findings.
- Reports findings with a severity. High-severity findings block delivery like a failing gate. A security finding of medium or high severity is never accepted, not even on a decision card; only a medium finding of the reviewer (design fit, readability, conventions) may be ([ADR 0042](../adr/0042-pm-merges-on-machine-checked-conditions.md)).

## Standards

The standards role defines the coding conventions for a project and makes them checkable.

- Starts from the stack profile's defaults and adapts them to the project's design and size.
- **Anything that can be checked mechanically becomes a tool rule**: formatter, linter settings, complexity and function-length limits, dependency boundaries between modules, and custom static-analysis rules (e.g., Semgrep) for project-specific patterns. These run in the gate.
- Only what cannot be checked mechanically (naming quality, whether a comment explains why, whether the structure matches the design) goes into `conventions.md` as a checklist for the reviewer.
- Conventions change only through a recorded decision. The developer cannot change them.

## Requirements must cover misuse

The PM and the architect must consider how a deliverable could be misused, not only how it should be used. This matters especially for security tools: a vulnerability scanner must only scan targets the user is authorized to test (e.g., by verifying domain ownership), and this must appear in the requirements.

## Requirements must cover the look

A client who does not read code judges a deliverable by its screens, so the requirements always say how the screens should look. The requirements have a required "Look" section: its baseline (`standard`, a tidy minimum, or `worked out`), the UI library (`none`, its name, or `chosen by the architect`), and the decision card that decided them; a deliverable without screens says so there. The look's criteria are ordinary requirements and acceptance criteria, and always include the tidy minimum (for example, labels next to or above their inputs with space between them, buttons with the same role the same size and lined up, no horizontal scroll at phone width, a visibly marked focused control). Every delivery that ships screens checks them on the screens it ships, never in a later delivery: QA measures them end to end in a real browser at the design's checked widths, judges the rest from screenshots, and commits the screenshots, which the acceptance guide shows the client ([ADR 0069](../adr/0069-qa-checks-the-screens-end-to-end-in-a-browser.md)).

When the deliverable has screens, the PM asks the client once, on one decision card with a recommendation sent with the first version of the requirements, how far the look is worked out and whether a UI library is used, and which one. "Leave it to you" is a valid answer: keyturn takes the best practice at that time, and the card records that the client left it to keyturn. A UI library is a direct dependency, checked by the architect as any other ([Guardrails](guardrails.md) 3). See [ADR 0066](../adr/0066-requirements-ask-about-the-look-once.md).

## Requirements must say where it runs

What the client has to run, keep, and pay for depends on where the deliverable runs, so the requirements always say it, whether or not the request does. They have a required "Where it runs" section: where, sorted by who looks after the server's system and updates (only on the client's own computer, on a server the client manages, their own or rented, on managed cloud services, or something else it runs on, such as a device of its own), the provider and whether the client already uses it, who operates it after delivery, the constraints (internal rules, where data may be kept), and what decided it. The PM proposes the most likely answer from the request, which approving the requirements confirms; when the request gives nothing to propose from, or a wrong guess would change the structure a lot, the PM asks once, on one decision card with a recommendation, sent with the requirements, as for the look. Until it is confirmed, nothing is designed. The architect chooses the structure from it ([Architect](#architect)). It decides what is designed, not who deploys it ([Delivery Scope](delivery-scope.md)). See [ADR 0083](../adr/0083-requirements-say-where-it-runs.md).

With screens, the same section names the browsers and devices that must work, decided with the client when the requirements are written: a recommendation from who uses the deliverable and for what, approved with the requirements when the request allows inferring it, otherwise one card with a recommendation. It also tells the client which of them QA cannot check (for example, a real phone) and what that means for them at acceptance. Once the architect chooses the E2E tool, it compares the named browsers with what the tool runs: one it cannot run that the requirements do not already leave to the client needs the client's agreement in the design summary, since they approved the requirements expecting QA to check it. QA checks the screens in the browsers it names ([ADR 0082](../adr/0082-qa-checks-every-named-browser-the-tool-runs.md), [ADR 0084](../adr/0084-requirements-name-the-browsers-and-devices.md)).

## Later roles

- Onboarder: reads an existing repository and documents it (existing-repository mode)
- Operations: dependency vulnerability monitoring after release, opening fix issues

## Roles are usable on their own

Each role works as part of the full pipeline and on its own (e.g., the human writes the code by hand and only asks for a review, a design, or a security check).

- Roles depend on **artifacts** (documents, git diff, repository), not on each other.
- Each skill defines what to do when its input documents are missing (e.g., review compares against the design document if one exists, otherwise reviews the diff only).
- When QA runs without a specification, the report must state that the tests treat the current behavior as correct.
- A role may work from input that is not approved (for example, requirements the client has not approved, or a request given in another form) only when a person uses it on its own and declines to have requirements written and approved with `spec`. Its outputs then say that they are not based on approved requirements. `deliver` never takes in an output that says so: inside `deliver`, every role works only from approved input.
