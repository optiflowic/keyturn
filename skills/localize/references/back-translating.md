# Starting a back-translation

Part of the `localize` skill. Read it only when its `SKILL.md` says (a back-translation, in "Writing into English", item 4). Paths that start with `../../` are relative to the folder of `SKILL.md`.

A back-translation runs in a separate process, given only the English and the glossary (ADR 0108). The English is in `.keyturn/i18n/inbound/<lang>/<name>.english.md`, which you wrote just before, exactly as under `## English`.

- **In Claude Code**, from the repository's root, run `python3 <path>/adapters/claude/scripts/run_role.py back-translation --english .keyturn/i18n/inbound/<lang>/<name>.english.md`, with `<path>` the plugin's root (`../../` from the folder of `SKILL.md`, resolved and written out in full, with no `..`, `~`, or variable), as a command of its own, so that the person's permission rule allows it. Give the command a time limit of 10 minutes (the Bash tool's `timeout` of `600000`): the script stops the process itself at 9. The script gives the process that file and `.keyturn/i18n/glossary/<lang>.md`, and nothing else, with no tools, and prints the back-translation on stdout. Exit 0: that is the back-translation. Any other exit, or the tool refusing it, is a failure: the reason is on its last line that starts with `run_role:`.
- **On another tool**, use its adapter's launcher if it has one. Otherwise start a separate process of that tool, given only that file's text and the glossary, with no tools if the tool allows it. If it cannot start one, that is a failure too.
