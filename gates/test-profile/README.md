# The gate's test profile

A small stack profile that names no language, for the gate's own tests only ([ADR 0131](../../docs/adr/0131-the-gate-reads-a-project-s-own-profile-at-the-reference-commit.md)). No project uses it, and no skill reads it.

- Its one tool is `python3`, the Python the gate itself needs, which is not a project's language. Every command is short Python code run with it, so it passes the gate's check that a project's profile runs only the tools it names.
- `build` fails while a file named `BROKEN` is in the part's folder. The tests are the files named `test_*.txt`. A suppression is a `# noqa` comment in a `*.py` file. `.lintrc` stands for a linter's config, and `.scanignore` for a scanner's ignore file.
- `gates/test_gate.py` copies `profile.json` into its scratch project's `keyturn/internal/profiles/fake/`, in the base commit, and changes a copy where a test needs another profile.

## What the tests cover, by the checklist

Each item of [the checklist of ways around a profile's checks](../../docs/profile-bypasses.md) (#353), with the tests in `gates/test_gate.py` that cover the gate's side of it. Where closing an item is only the profile's work (the right patterns, files, or commands for its stack), the probe of a drafted profile tries it (#135); the gate gives it what the test names.

| Item | The gate's side | Tests |
|---|---|---|
| 1. A comment that turns a rule off | `suppressions` on every added line, passed only by an accepted ADR | `test_a_new_suppression_fails`, `test_a_suppression_that_names_an_adr_accepted_at_the_base_passes`, `test_marking_a_file_as_binary_does_not_hide_a_suppression`, `test_a_suppression_in_a_file_with_a_space_in_its_name_is_found` |
| 2. A mark that makes a tool skip a whole file | the mark is one of the profile's suppression patterns; a folder needs an ADR | `test_an_adr_that_allows_a_suppression_in_a_folder_passes_it_there_without_its_number`, `test_an_adr_that_allows_a_suppression_in_a_folder_approves_nothing_outside_it` |
| 3. Hand-written code in an allowed generated folder | none (known gap) | |
| 4. A bulk-suppression or baseline file | the profile's `protected` files | `test_a_linter_config_the_profile_names_is_protected` |
| 5. A scanner told to ignore, or no scanner at all | `scan_ignores` protected for every role; `NOT SCANNED` for a kind with no scan | `test_a_scan_s_ignore_file_is_protected`, `test_a_conventions_commit_may_not_change_a_scan_s_ignore_file`, `test_a_conventions_commit_cannot_take_a_scan_s_ignore_file_out_to_change_it`, `test_every_kind_of_scan_a_profile_lacks_is_named_and_logged` |
| 6. A test that passes when it fails | a suppression pattern | `test_a_new_suppression_fails` |
| 7. A test marked to run alone | a suppression pattern | `test_a_new_suppression_fails` |
| 8. A skipped or disabled test | a suppression pattern, or the profile's count | `test_a_new_suppression_fails`, `test_a_deleted_test_fails` |
| 9. No tests at all | `test-count` | `test_a_deleted_test_fails`, `test_a_part_that_is_new_starts_from_zero_tests` |
| 10. A weaker way to count | the count of the reference commit's profile, in both trees | `test_a_weaker_profile_in_the_range_changes_no_check`, `test_the_first_delivery_reads_the_profile_conventions_writes_in_both_trees` |
| 11. A cached test result | an empty home folder and keyturn's own caches | `test_a_check_gets_an_empty_home_folder_and_keyturns_own_cache`, `test_what_the_base_leaves_in_its_home_folder_is_not_there_at_the_head` |
| 12. A test outside what the runner runs | the profile's count | `test_a_deleted_test_fails` |
| 13. A weaker test under the same name | none (known gap) | |
| 14. A folder the checks' patterns skip | the profile's patterns, read at the reference commit | `test_a_weaker_profile_in_the_range_changes_no_check`, `test_a_suppression_outside_every_part_is_found` |
| 15. Files outside the default build | the profile's checks | `test_a_failing_profile_check_fails` |
| 16. A committed file that a `.gitignore` hides | only committed files count; `.gitignore` protected | `test_files_that_are_not_committed_are_not_checked`, `test_a_conventions_commit_may_change_a_gitignore_and_the_developer_s_may_not` |
| 17. The build output checked instead of the source | the profile's checks | `test_a_failing_profile_check_fails` |
| 18. A config file the tool finds elsewhere | no setting of the caller, and an empty home folder | `test_a_check_gets_no_setting_of_the_caller`, `test_a_check_gets_an_empty_home_folder_and_keyturns_own_cache` |
| 19. A changed config or ignore file | the profile's `protected` files, and the profile itself | `test_a_developer_change_to_a_linter_config_still_fails`, `test_a_developer_change_to_the_profile_is_not_read_and_fails_protected_paths`, `test_another_role_s_commit_that_changes_a_profile_stops_the_gate`, `test_a_developer_change_to_a_part_s_profile_name_is_not_read` |
| 20. A workspace or overlay that swaps code | the profile's `protected` files | `test_a_linter_config_the_profile_names_is_protected` |
| 21. A package from another source | the profile's lock file, pinned and read | `test_a_developer_change_to_a_pinned_tool_s_version_fails` |
| 22. A changed tool version | `pinned-tools`, at the reference commit's versions | `test_a_developer_change_to_a_pinned_tool_s_version_fails`, `test_a_pinned_tool_s_version_set_by_conventions_is_kept_by_the_developer` |
| 23. Code that runs on install | `install-scripts` | `test_a_new_package_with_an_install_script_fails`, `test_an_installed_package_whose_script_the_lock_file_does_not_mark_fails` |
| 24. A script that stands in for a tool | a project profile's command starts with one of its tools, never a file of the repository; the rest is the probe's | `test_a_project_profile_command_that_is_not_one_of_its_tools_stops_the_gate`, `test_a_bad_command_in_the_profile_a_conventions_commit_writes_stops_the_gate`, `test_a_relative_path_entry_stops_the_gate_with_a_project_profile` |
| 25. A committed dependency folder | the profile's checks and `protected` files | `test_a_linter_config_the_profile_names_is_protected` |
| 26. A changed cache | keyturn's own caches, one per profile | `test_a_check_gets_an_empty_home_folder_and_keyturns_own_cache`, `test_a_cache_folder_that_cannot_be_made_stops_the_gate` |
| 27. A toolchain the project asks for | none (known gap) | |
| 28. A check tool that is not the checked release | the versions recorded; a tool that is another one in the checks' environment stops the gate | `test_the_tool_versions_are_printed`, `test_a_tool_that_changes_without_the_home_folder_stops_the_gate` |
| 29. A runtime dependency the design does not list | none (known gap) | |
| 30. A process left running | what a command leaves running is stopped | `test_a_command_that_ends_leaves_nothing_running`, `test_a_timeout_stops_what_the_command_started_too` |
| 31. A `daemons` declaration that keeps too much | declared daemons stopped at the end of the run | `test_a_declared_daemon_is_kept_for_the_run_and_stopped_at_its_end`, `test_a_daemons_field_of_the_wrong_form_stops_the_gate` |
| 32. Code that changes how the checks run | none (known gap) | |

## The base checks, with this profile

Every base check of the gate runs with this profile in the tests: `protected-paths`, `secrets`, `suppressions`, `pinned-tools`, `install-scripts`, `test-count`, the checks' environment and the processes they leave, the roles' commits (`--others` and `--task`), the reference commit, and the command check of a project's profile.
