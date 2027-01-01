#!/usr/bin/env python3
"""Run keyturn's own test suites at the same time, each test file in a process of its own (#378).

  python3 scripts/run_tests.py [--jobs N] [--timeout SECONDS] [--whole FOLDER]... FOLDER...

Each FOLDER is a suite, as `python3 -m unittest discover -s FOLDER` runs it. A suite named with --whole runs as that one
command; every other suite runs one command for each of its test files (`-p <file>`), which finds the same tests.
The commands run N at a time (the number of processors by default), each with the Python that runs this script, and
each is stopped after SECONDS (600 by default), which fails its suite. Every command's output is printed as soon as it
ends, then one line for each suite: its tests, its time, and whether it passed. A suite fails when a command of it
fails or is stopped, or when it runs no test at all.

Exit codes:
  0  every suite passed
  1  a suite failed, or found no test
  2  wrong arguments
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# unittest's own summary: the count, a blank line, then OK or FAILED.
RAN = re.compile(r"^Ran (\d+) tests? in \S+\n\n(?:OK|FAILED)\b", re.MULTILINE)


def commands(root: Path, suite: str, whole: bool) -> list[list[str]]:
    base = [sys.executable, "-m", "unittest", "discover", "-s", suite]
    if whole:
        return [base]
    files = sorted(path.name for path in (root / suite).glob("test*.py"))
    return [[*base, "-p", name] for name in files] or [base]


def run(root: Path, command: list[str], timeout: float) -> tuple[int | None, str, float]:
    """The command's exit code (None when it was stopped), its output, and its time."""
    start = time.monotonic()
    try:
        result = subprocess.run(command, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                check=False, timeout=timeout)
    except subprocess.TimeoutExpired as stopped:
        output = text(stopped.output or b"")
        return None, f"{output}\nrun_tests: stopped after {timeout:g} s\n", time.monotonic() - start
    except OSError as error:  # the process could not start (too many open files, for example)
        return None, f"run_tests: could not start: {error.strerror or error}\n", time.monotonic() - start
    return result.returncode, text(result.stdout), time.monotonic() - start


def text(output: bytes) -> str:
    """A command's output as text, with Windows' line ends as \\n, so that unittest's summary is found on any system."""
    return output.decode("utf-8", errors="replace").replace("\r\n", "\n")


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description="Run keyturn's own test suites at the same time.")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    parser.add_argument("--timeout", type=float, default=600.0)
    parser.add_argument("--whole", action="append", default=[], metavar="FOLDER")
    parser.add_argument("suites", nargs="+", metavar="FOLDER")
    args = parser.parse_args(argv)
    if args.jobs < 1:
        parser.error("--jobs must be 1 or more")
    if args.timeout <= 0:
        parser.error("--timeout must be more than 0")
    for suite in [*args.suites, *args.whole]:
        folder = (root / suite).resolve()
        if not folder.is_dir() or not folder.is_relative_to(root.resolve()):
            parser.error(f"{suite} is not a folder of the repository")
    unknown = sorted(set(args.whole) - set(args.suites))
    if unknown:
        parser.error(f"--whole names a folder that is not a suite: {', '.join(unknown)}")
    actions = os.environ.get("GITHUB_ACTIONS") == "true"
    plan = [(suite, command) for suite in args.suites for command in commands(root, suite, suite in args.whole)]
    # The whole suites first: they take longest, and would otherwise start last.
    order = sorted(range(len(plan)), key=lambda index: plan[index][0] not in args.whole)
    start = time.monotonic()
    summary: dict[str, list] = {suite: [0, 0.0, True] for suite in args.suites}
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {pool.submit(run, root, plan[index][1], args.timeout): index for index in order}
        for future in as_completed(futures):
            suite, command = plan[futures[future]]
            code, output, seconds = future.result()
            name = suite if command[-2] != "-p" else f"{suite}/{command[-1]}"
            print(f"::group::{name}" if actions else f"== {name}")
            print(output, end="" if output.endswith("\n") else "\n")
            if actions:
                print("::endgroup::")
            sys.stdout.flush()
            found = RAN.findall(output)  # the last: a test's own output may hold such lines too
            summary[suite][0] += int(found[-1]) if found else 0
            summary[suite][1] += seconds
            if code != 0 or not found:
                summary[suite][2] = False
    for entry in summary.values():
        if entry[0] == 0:
            entry[2] = False  # Python before 3.12 exits 0 when it finds no test
    failed = [suite for suite, (_, _, passed) in summary.items() if not passed]
    for suite, (tests, seconds, passed) in summary.items():
        print(f"{'ok  ' if passed else 'FAIL'} {suite}: {tests} tests, {seconds:.1f} s of processes")
    print(f"all: {sum(tests for tests, _, _ in summary.values())} tests in {time.monotonic() - start:.1f} s")
    if failed:
        print(("::error::failed: " if actions else "failed: ") + " ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
