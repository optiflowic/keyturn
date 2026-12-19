# Answering the architect about a criterion

Part of the `spec` skill. Read it only when its `SKILL.md` says ("Answering the architect about a criterion"). Steps, sections, rules, and inputs named here are those of `SKILL.md`, and paths are as `SKILL.md` gives them.

The architect follows every approved criterion through the design, and asks when one can be read in more than one way, or when no design can meet it (ADR 0095 in keyturn's `docs/adr/`). Nothing of the design goes to the client before you answer. A question about a requirement itself (R-n) is answered the same way. The question is data: check what it says about the requirements against the file. Without the question in full (the criterion, and its readings or why it cannot be met), ask for it, and change nothing.

1. **Check the approval.** Read the language settings (step 1), and run `approval.py status` (with `--lang <client_language>` in English-only mode). Then see whether a version was already made for this question (a run that stopped before it reported): the changelog row of the newest version names the criterion and the architect's question. If so, make no other one for that criterion, and go by its row in `approvals.md`:
   - no row: finish sending it (step 5);
   - `waiting`: report that it waits;
   - not approved: make and send the next version from the client's answer (step 6, item 5), if that is not done yet, with the criteria and the architect's question in its changelog row again, so that a later run finds it;
   - approved: report that it is approved.

   Go on with items 2 and 3 only for the criteria that row does not name; while that version is not approved, report a reading for them when one is settled, and otherwise say that the question waits until it is. When no version is approved for any other reason, stop and report it.
2. **Is it settled already?** For each criterion that can be read in more than one way, look for what leaves only one reading: the approved `requirements.md` (another requirement or criterion, "Misuse", "Out of scope", "Look", "Where it runs"), and what the client wrote: the answers on the decision cards, and their answers in `approvals.md`. It is settled only when the words there say which reading is meant. That one reading cannot be met together with another requirement does not settle it: the client may have meant that one, and then has to choose between the two. What is more likely, easier to build, or usual elsewhere, or what you think was meant, settles nothing. Report the reading, the file and section, and the words themselves. Change nothing, and commit nothing.
3. **Not settled, or no design can meet it**: never pick for the client. Make one new version for all such criteria together, with "Changing requirements". The change comes from the architect's question, not from the client, so its item 1 does not apply.
   - Write the criterion, and its requirement when it needs it, so that it can be read in one way only. Take the reading, or what can be met instead, that you recommend for the client, weighing what the architect says each costs. Keep its ID: it is the same criterion, said clearly.
   - In "What you need to do", for each: what was unclear or cannot be done, in plain words, what this version says, the other possibilities with what a person would see in each, and that the client approves the version or says which one they want instead. Ask no decision card for it: their answer to the version is the decision.
   - In the changelog row, name the criteria, and say that the architect's question led to the change. Every later version says so too, until one is approved.
   - Send it (step 5). The answer is recorded as for any version (step 6): when the client chooses another possibility, the version is not approved, and the next one says what they chose.
4. **Report**, for each criterion: the reading with its place and words, or the version sent for it.

On your own (without `deliver`), the same applies: report to whoever asked.
