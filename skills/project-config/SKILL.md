---
name: project-config
description: Create or check keyturn's project configuration, keyturn/config.json, which holds the client's language, whether the project uses English-only mode, which stack profile the gate uses for each folder (parts), how many times deliver may send work back to the developer (rework_limit), and how the development tools are chosen (environment). Use when a keyturn project is being set up, when another keyturn role needs a setting, or when someone asks to see or change the project's language settings. Stops and reports when the file is missing or invalid, instead of guessing a value.
---

# project-config

Create and check the project configuration, `keyturn/config.json`, so that every role reads the same settings and none guesses them. See ADR 0014 in keyturn's `docs/adr/`.

## Rules

- **Never guess a setting.** If the configuration is missing or invalid, stop and report what is wrong. Do not fall back to a default, and do not infer a value from the conversation without asking.
- **Ask the client, then write.** The settings are the client's choices. Ask for them in plain words, and write only what they said.
- **Change the file only on request.** Create it when a project is set up, or change it when the client asks. Two settings have their own writers. `parts` follows the approved design's stack: `deliver` adds or changes it from the design's stack before its `conventions` step, and outside `deliver` a person asks for it. `environment` keeps the client's answer on the card about the development tools, which `spec` writes when it records the answer; in a project that already has code, where nothing is asked, `spec`, or `deliver` for requirements from before the card, writes `project` (ADR 0153 in keyturn's `docs/adr/`). Every other use is read-only.

## Settings

| Setting | Value | Meaning |
|---|---|---|
| `client_language` | a language code, such as `ja`, `de`, `pt-BR` | The language the client reads and writes. |
| `english_only` | `true` or `false` | `true`: everything committed or posted is in English, and the client reads it through `localize`. `false`: client-facing documents are written in `client_language`. |
| `parts` (optional) | a list of `{"path": "<folder>", "profile": "<stack profile>"}`, such as `[{"path": "api", "profile": "go"}]` | Which stack profile the gate uses for each folder of the project (ADR 0028 in keyturn's `docs/adr/`). A folder belongs to one part only; `"."` is the whole repository. It follows the approved design's stack; the gate stops until it is set. |
| `rework_limit` (optional) | a whole number from 0 to 10, such as `3` | How many times `deliver` may send a task's work back to the developer before it stops and asks (ADR 0030 in keyturn's `docs/adr/`). Without it, the limit is 3. |
| `environment` (optional) | `"keyturn"`, `"project"`, or `{"runtime": "...", "package_manager": "...", "version_file": "..."}` with one or more of the three | How the project's runtime, package manager, and version file are chosen (ADR 0153): `keyturn`, left to keyturn, from current primary sources; `project`, kept as the existing project has them; or what the client chose, in their words, each one line of at most 200 characters, with what they left out chosen by keyturn. `deliver` stops before `conventions` without it. |

There are no other settings yet. A setting is added, with the script and its tests, by the skill that first needs it. `init` writes only the two required settings; `parts`, `rework_limit`, and `environment` are added by editing the file (step 3).

## Inputs

- For creating: the client's language, and whether the project uses English-only mode (for example, a public open-source project whose published content should all be in English).
- For checking or reading: nothing; the file is always `keyturn/config.json` at the repository root.

## Outputs

- `keyturn/config.json`, committed with the other keyturn documents.
- For a check: `ok`, or one line per problem.

## Procedure

The helper script `scripts/project_config.py` (in this skill's folder) does all reading and checking. It needs Python 3.9 or later and Git, and uses only the standard library. Run it from inside the target repository. Below, `project_config.py` means the script's full path.

1. **Check first.** Run `project_config.py check`.
   - `ok`: the configuration can be used. Read a setting with `project_config.py get <setting>`, which checks the file again first.
   - Problems (exit code 1): stop, show the client or the role that asked every line the script printed, and fix the cause before going on. A missing file is created with step 2; any other problem is fixed in step 3.
2. **Create it when the project is set up.** Ask the client which language they read and write, and whether everything published must be in English. Then run `project_config.py init --client-language <code> --english-only` (or `--no-english-only`). The script refuses to overwrite an existing file. Run `check`, and commit the file.
3. **Change it only when the client asks** (or, for `parts`, when `deliver` writes it from the design, and for `environment`, when `spec` or `deliver` writes it as ADR 0153 says). Edit `keyturn/config.json` (keep it a JSON object with only the settings above), run `check` until it prints `ok`, and commit it. A change of `client_language` or `english_only` changes the language of client-facing documents from then on; tell the client which documents will be written in the new language.

## Notes

- The check always gives the same result for the same file: it lists missing settings, invalid values, and unknown settings, in a fixed order. An unknown setting is an error, so a typo in a setting's name is caught instead of being ignored.
- Scripts and hooks that read the configuration either call `project_config.py get`, or run `project_config.py check` and then parse the JSON themselves.
