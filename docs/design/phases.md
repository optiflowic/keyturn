# Phases

keyturn is developed by using it. New-project mode is validated on real applications first (no throwaway sample apps), and existing-repository mode comes after that.

Stop at the end of each phase, and of each stage before the numbered phases, and report to the human whether the completion criteria are met.

## MVP

A minimum viable keyturn is built first, before the numbered phases are finished ([ADR 0025](../adr/0025-mvp-first.md)). It takes a request from requirements through design, implementation, tests, security review, code review, and a delivery report, on a real application, and the client decides from the requirements, the test report, the acceptance guide, and the delivery report. It takes these parts of the phases below:

- From phase 3: `deliver`, the Claude Code adapter's subagent definitions, and minimal permission settings that deny the plain forms of `git push` and of the destructive commands ([ADR 0036](../adr/0036-minimal-permission-rules.md), [ADR 0041](../adr/0041-agents-push-task-branches-and-open-pull-requests.md)). Not the sandbox or the translation subagent.
- From phase 4: a minimal gate and minimal `go` and `react-spa` profiles: build, tests, lint, no drop in the number of tests, protected paths, and new suppression comments. Not skipped tests, coverage, the evaluation baseline, or the eval suite.
- From phase 6: one run from request to delivery on a real application, including a stopped run finished with `resume`.
- From phase 7: delivery through a pull request on GitHub. Agents push the task branch and open the pull request, the review roles' findings are posted on it ([ADR 0045](../adr/0045-deliver-posts-the-review-reports-on-the-pull-request.md)), the gate runs in CI, and the PM merges when the gate passes, no high or medium finding is open, and the client's acceptance is recorded, with a workflow that detects, on any plan, a commit on the default branch that did not come from a task's pull request merged with those checks passing (it checks the records, not that the client really accepted), and branch protection requiring the same checks where the plan has it ([ADR 0041](../adr/0041-agents-push-task-branches-and-open-pull-requests.md), [ADR 0042](../adr/0042-pm-merges-on-machine-checked-conditions.md), [ADR 0048](../adr/0048-default-branch-guarded-in-three-layers.md)). Not issues, the Project board, labels, or a separate identity for agents. Other Git hosts are not in the MVP.

What the MVP runs without (the sandbox and the profiles' security checks) is listed in each delivery report under "What was not verified" ([Guardrails](guardrails.md) 4, [Stack Profiles](stack-profiles.md)).

- Done when: a real application runs from request to a merged pull request with `deliver`, a stopped run is finished with `resume` in a new session, and the client can decide from the client-facing documents without reading the code.

Everything else in the phases below is an enhancement after the MVP. The phases keep their numbers and order for it, and the three stages that follow this section come before the numbered phases ([ADR 0096](../adr/0096-three-stages-between-the-mvp-and-the-numbered-phases.md)).

## Stabilization after the MVP

The first stage after the MVP fixes what the MVP run found, before anything is built on top of it: the defects in the skills and scripts, the review points left for later until the MVP ([ADR 0026](../adr/0026-review-points-until-the-mvp.md)), the `SKILL.md` files that are still over their final size limit ([ADR 0071](../adr/0071-size-limits-for-agents-md-and-skills.md)), and the stops that cost the client or the maintainer more than they should.

- Done when: every issue in its milestone, including those added during the stage, is closed, each with a fix or with the reason it no longer applies, and every `SKILL.md` is within the final size limit.

## Security

The second stage closes the security gaps the MVP runs with. Checking the deliverable's security and its supply chain is part of what keyturn promises in every project, so these checks come before the way of working changes:

- The rest of the Claude Code adapter from phase 3: the recommended sandbox, the full permission settings, and the translation subagent (#119).
- All of phase 5: SAST, dependency scanning, and secret scanning in the profiles, run by the gate.

- Done when: every issue in its milestone is closed, all of phase 5 is built, a task runs from request to a merged pull request inside the sandbox, the gate catches the vulnerabilities planted in the evaluation requests (phase 5), and the delivery report no longer lists the missing sandbox and the missing security checks under "What was not verified".

## Working as a team

The third stage changes the unit of work from one large delivery to small tasks, the way a human team works:

- The approved requirements are split into tasks, each with its own branch and pull request, kept in a backlog, so that one open question does not stop the others.
- The tasks are built in sprints. A sprint ends with a sprint review, where the client sees what works and gives feedback. The client accepts a release (the merged tasks it covers), not each pull request.
- The project chooses its team at the start, with a designer when the look needs one, and the client approves the look before the screens are built.
- keyturn fixes only its promises, and the rest is chosen for each request. A stack is chosen on its fit, whether or not keyturn has a profile for it (ADR 0124); profiles made for each project, so that no stack goes without one, wait for phase 9.
- The deliverable comes with a guide for the people who maintain it.

This list is where the stage is going, not a rule yet. Until ADRs of this stage replace them, the accepted rules hold: the client accepts each task before its pull request is merged ([ADR 0042](../adr/0042-pm-merges-on-machine-checked-conditions.md), [ADR 0046](../adr/0046-acceptance-record-conditions-check-and-merge-script.md)), and tasks run one at a time ([ADR 0031](../adr/0031-documents-fixed-once-implement-starts.md), [ADR 0034](../adr/0034-new-task-waits-for-unmerged-task-branches.md)).

No role deploys the deliverable during this stage (that is phase 12, #220), so the work on the sprint review (#256) also decides how the client is shown what works without a deployment: for example, recordings or screenshots of the screens, together with a report of what was tested.

- Done when: every issue in its milestone is closed (what waits for phase 9 is first moved to an issue of that phase), and a real application is delivered in at least two sprints, with several tasks merged separately, a task going on while another waits for an answer, and the client giving feedback in each sprint review and accepting a release without reading the code.

## Numbered phases

1. **Foundation**: README, LICENSE (MIT), AGENTS.md, directory layout, and the `localize` skill
   - Done when: the first lines of the README explain the concept clearly, and `localize` can translate keyturn's own documents (and those of any existing repository) into the maintainer's language locally without committing anything.
2. **Document templates**: client-facing and internal templates
   - Done when: the templates can be filled in by hand for one evaluation request, and the client-facing ones make it obvious what the client needs to check.
3. **Phase 1 skills and the Claude Code adapter**: spec, design, conventions, implement, qa, security-review, review, deliver, resume, plus the recommended sandbox and permission settings
   - Done when: one request runs from request to delivery, and a run that is stopped in the middle can be finished with `resume` in a new session. The MVP covers this on a real application; the sandbox and the translation subagent are enhancements after it, built in [Security](#security).
4. **Gate and the first two stack profiles**: gate.sh with one frontend and one backend profile (tests, linters, and the guardrail checks)
   - Done when: a failing test sends work back to the developer, the loop stops at the limit, and a developer change that deletes a test or adds a suppression is rejected.
   - Also: record the first evaluation baseline and make the eval suite runnable with one command.
   - In the MVP: the gate, the two profiles, and the protected-path, test-count, and suppression checks. Skipped tests, coverage, the baseline, and the eval suite are enhancements after it.
5. **Security checks in the profiles**: add SAST, dependency scanning, and secret scanning. Built in [Security](#security), before the other numbered phases, and tracked in that stage's milestone
   - Done when: the vulnerabilities planted in the evaluation requests are caught by the gate.
6. **Validation on a real application**: validate new-project mode end to end on a real (not sample) application, using the first two stack profiles. Which application is used follows the maintainer's local plan (see [Maintainer Notes](maintainer-notes.md)).
   - Done when: the client can accept it using only the client-facing documents, without reading the code.
   - In the MVP: the first run, with the MVP gate and profiles and without the sandbox or the security checks of phase 5.
7. **GitHub integration**: issues, Project board, labels, Actions, PR-based delivery
   - Done when: a task moves from issue to merged PR with the client only approving requirements and doing the final check.
   - In the MVP: pushing the task branch, the pull request, the reviews on it, the gate in CI, and the PM's merge on machine-checked conditions. Issues, the Project board, labels, and a GitHub App for agents (so that the client's approval of the pull request can be a required review) are enhancements after it. Splitting a delivery into tasks and the backlog come earlier, in [Working as a team](#working-as-a-team).
8. **Client portal**: build it with keyturn, on top of the GitHub integration
   - Done when: the client can approve requirements, answer questions, and do acceptance checks from the portal alone.
9. **Project profiles and conventions**: every project gets its own stack profile and coding conventions, whatever its stack, researched from primary sources, recorded in its ADRs, and grown between tasks; keyturn's `go` and `react-spa` leave once profiles made this way catch as much ([ADR 0127](../adr/0127-every-project-gets-its-own-profile-and-conventions.md), [ADR 0128](../adr/0128-conventions-researched-from-primary-sources-and-grown.md), [ADR 0129](../adr/0129-what-a-project-s-adrs-record-about-its-profile-and-conventions.md))
   - Done when: the bypasses of the two profiles are a checklist that names no language (#353); the gate reads each project's own profile from a commit the developer cannot change, never from the head (#132); every project's environment and the tool for each check are chosen once and fixed (#133, #134); a request for a stack keyturn has no profile for runs to a delivery report with a profile drafted, probed, and approved for the project (#135); the conventions grow from the deliveries' findings and are researched again when needed (#357, #358); profiles made this way for Go and a React single-page app catch every bypass that the gate's tests for `go` and `react-spa`, and the checklist of #353, try (#354); and projects can move those two profiles into the project, after which they leave keyturn (#355, #356).
10. **Codex adapter**
    - Done when: the same evaluation requests run on Codex as on Claude Code.
11. **Existing-repository mode**: onboarding, then the first real issue on an existing repository
    - Done when: the delivery report and acceptance guide are good enough for the client to accept without reading the code.
12. Later: security and operations roles, including building the infrastructure and deploying, once an ADR decides how that changes [Delivery Scope](delivery-scope.md); DAST (OWASP ZAP); scheduled unattended runs
