# 0146. Text a script shows on screen may also come in other languages, beside the English

- Status: accepted
- Date: 2026-12-31

## Context

`AGENTS.md` and `docs/design/language.md` say that everything committed to this repository is written in English. The start script (`adapters/claude/scripts/start_session.py`) asks the person questions before the session starts, such as whether to allow a host or a browser tool's version, and says why no browser server starts. The maintainer chose that it ask and say these in Japanese when the environment's language is Japanese, so the script holds a table of Japanese messages beside the English ones, written by hand. CodeRabbit pointed out, on #377, that the table breaks the English-only rule. The rule is also restated in `.coderabbit.yaml`, and ADR 0001 names it among its reasons; ADR 0001's decision (a public repository) does not change, and the `english_only` mode of ADR 0014 is about a project's documents, not this repository.

## Options considered

1. **Allow it: text a script shows on screen may also come in other languages, beside the English.** The person answers the questions in their own language. The English stays the text the script falls back to, so the code, its comments, and every other committed file stay in English.
2. **English only.** The person reads security questions in a language that may not be theirs, and local translations (`localize`) do not reach a script's prompts.

## Decision

Option 1, as the maintainer decided. A script may hold the text it shows on screen in other languages too, chosen by the environment's language, beside the English, which it falls back to. Everything else committed stays in English: the code and its comments, documents, tests' names, and commit messages. `AGENTS.md`, `docs/design/language.md`, and `.coderabbit.yaml` name the exception.

## Reasons

- The questions decide what the agents' sandbox opens. The person answers them more safely in their own language.
- The rule's aim, that anyone can read the repository, holds: each message is there in English too, next to the others.

## Consequences

- A script that shows text in another language keeps every message in English as well, under the same key.
- Reviews read such a table as the script's on-screen text, not as a translation of a document; translations are still never committed.
