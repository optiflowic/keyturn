# 0082. QA checks the screens in every browser the requirements name that the E2E tool can run, and a criterion with a browser left is partly tested

- Status: accepted; where the named browsers are written superseded by [0084](0084-requirements-name-the-browsers-and-devices.md): also in the requirements' "Where it runs" section
- Date: 2026-12-01
- Supersedes: in [0069](0069-qa-checks-the-screens-end-to-end-in-a-browser.md), that QA uses one browser engine unless the design names more: it uses every browser the requirements name that the tool can run, and the profile's default one only when they name none of those; how many screenshots it takes (one set per browser for the look); and that a browser that cannot be installed, downloaded, or started leaves its criteria `not tested`, when another browser ran (they are `partly tested`); in [0070](0070-client-test-report-and-acceptance-without-required-checks.md), one check of the acceptance guide per criterion, or per criteria the same steps check: a browser or device left is one check for all the criteria it leaves; and that the maintainer's one decision to go on without QA's check of the screens holds for the rest of the task

## Context

In the end-to-end rehearsal of a look change (#225), the requirements named several browsers, QA checked in one, and marked a Must criterion `pass`. The client's test report then said that a criterion passed in browsers nobody had checked. [ADR 0069](0069-qa-checks-the-screens-end-to-end-in-a-browser.md) had QA use one engine unless the design named more, and nothing said what a result means when the requirements name browsers QA did not use. [ADR 0070](0070-client-test-report-and-acceptance-without-required-checks.md) gives the client a check for what QA could not check, but only for a criterion marked `partly tested` or `not tested`.

What constrains the answer:

- The client approves the requirements, so the browsers named there are part of what they were promised. The E2E tool is a profile's or a design's choice; a rule cannot name it.
- An E2E tool rarely drives the browser a person installs. It drives builds of its own, from the same engine. No tool runs a real phone on QA's machine, and an emulated device is a window size and a name, not the device.
- Every downloaded browser is executable code from outside the registry, so each needs the profile's check of where it comes from.

## Options considered

1. **Every named browser the tool can run, the rest to the client.** Costs a run and a download per browser; each result then says what it covers.
2. **One browser, and everything else to the client.** Cheap, but the client does checks the team could run.
3. **Every named browser, with the E2E tool's browser counted as the branded one whatever it is.** The report would claim what was not run.
4. **Only a branded browser counts.** Honest, but with such tools nearly every criterion that names a browser would be a check for the client.

## Decision

Option 1.

**Which browsers.** The named browsers are those `requirements.md` says must work, by name or by the system or device they run on (for example "Firefox", "Safari on an iPhone"), in a requirement, a criterion, or the look, and not those it puts out of scope. They apply to every criterion done on the screens and every look criterion, unless the text limits them to some; which browser is the default, or the first, is decided per criterion. A class of browsers ("all major browsers") or a system alone is named too: the profile says what stands for it, and without that it is left. A named operating system, alone ("Windows") or with a browser ("Chrome on Windows"), is checked only when QA runs on it: on another system nobody ran what the requirements name, so it is left. Words such as "a phone" or "a computer", with no browser, system, or device named, mean the design's checked widths, not a device.

QA checks each of those criteria in every named browser the tool can run. The tool can run a named browser when the profile (or the tool's ADR) says that a browser the tool drives stands for it: the same engine, on a kind of system the profile names, at a version the requirements allow. QA never decides it itself, and an emulated device never stands for the device. When no browser is named for a criterion, or none the tool can run, QA uses the profile's default one. Named browsers that the same browser of the tool stands for run once.

**The result.** `pass` needs the whole criterion to pass in every named browser. A failure in any browser is `fail`, with the browser named. When everything passed in the browsers that ran but a named one is left (a real device, a browser the tool does not support, a system QA does not run on, a version it does not have), the criterion is `partly tested`, never `pass`. "Untested areas" names the browser, system, or device, why it was not run, and the criteria and their requirements' priorities. It goes to the client as a check of the acceptance guide, one check per browser, system, or device, whose steps cover all its criteria.

A named browser the tool can run but that could not be downloaded or started is a missing test environment ([ADR 0070](0070-client-test-report-and-acceptance-without-required-checks.md)): `deliver` stops for the maintainer, and it goes to the client only by their decision, which names the browsers it covers; another browser missing later stops the task again. A real browser's own default behavior (for example, which controls the Tab key reaches) is not a failure of the deliverable: QA reaches the controls with the keys the profile gives for that browser, and says so.

**Evidence.** The test report has a "Browsers" section: for each named browser, what QA ran for it, with its version, or why it is left. Look criteria are measured, photographed, and judged in each browser; a criterion done on the screens is checked in each, with the screenshots of its expected result from the first one only. The client's test report says, in words the client understands, what stood for each named browser: that it was checked in a browser with the same engine, naming the engine and version, and not in the named browser itself. An engine's name alone does not tell the client what was checked. It also names the browsers left.

**The download.** The stack profile lists each browser its tool runs, what each stands for, and how QA gets it, with its supply-chain check. QA downloads only the ones the task needs.

## Reasons

- A result then means what the requirements say: nobody reads `pass` as a claim about a browser that was not run, and the client checks only what no tool on the team's side can.
- The same engine finds most differences between browsers, and the report names what stood in, so the client can judge. Counting only branded browsers would send them checks the engines already answer.
- One check per browser left keeps the guide short: the client opens each page once on the device, instead of repeating the steps per criterion.

## Consequences

- `skills/qa/SKILL.md`, `templates/internal/test-report.md`, `templates/client/test-report.md`, and `templates/client/acceptance-guide.md` follow; `skills/design/SKILL.md` has the ADR of a tool the design chose say the same as a profile. `skills/deliver/SKILL.md` and `skills/resume/SKILL.md` tie the maintainer's decision to the browsers it names.
- `profiles/react-spa/README.md` names three browsers instead of one, and what each does not cover.
- A run takes longer and the evidence folder is larger, by one set of look screenshots per named browser.
- Not checked: what differs between the tool's build and the branded browser (patches, media formats, settings); an engine's behavior on another operating system, when the requirements name none; and whether the named browsers are the ones the client meant, which the approval of the requirements settles. The check is not repeated in the gate or CI.
