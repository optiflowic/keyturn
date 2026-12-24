#!/bin/sh
# keyturn's merge conditions for a task's pull request: the review reports and the client's acceptance.
# The logic is in conditions.py next to this file; see ADR 0046 and `conditions.sh --help`.
command -v python3 >/dev/null 2>&1 || { echo "setup error: python3 not found" >&2; exit 2; }
exec python3 "$(dirname "$0")/conditions.py" "$@"
