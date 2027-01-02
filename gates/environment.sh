#!/bin/sh
# keyturn's CI step for a project's pinned environment: installs the archives its profiles pin, before the gate runs.
# The logic is in environment.py next to this file; see ADR 0150 and `environment.sh --help`.
command -v python3 >/dev/null 2>&1 || { echo "setup error: python3 not found" >&2; exit 2; }
exec python3 "$(dirname "$0")/environment.py" "$@"
