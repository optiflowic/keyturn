#!/usr/bin/env python3
"""Start a Claude Code session that runs keyturn, in the sandbox (ADR 0132). The same command starts a task and resumes one.

  GH_TOKEN=<the agents' token> python3 <path to the keyturn plugin>/adapters/claude/scripts/start_session.py [--ask-again] [-- <claude options>]

Run it in a terminal of your own, from the root of the project's repository. It:

- stops, with one line that says how to fix it, where the sandbox cannot run (a platform Claude Code's sandbox does not
  support, or Linux without bubblewrap and socat), where `claude` is missing or older than the sandbox settings need, where
  `GH_TOKEN` is not set (it never prints its value), and where a settings file would weaken the sandbox or a credential deny
  rule is missing (the same checks as check_settings.py, before the session starts);
- asks you, yes or no, about each host the project's profiles say their tools need, and about Docker's socket when the
  task's state file records your decision to open it (ADR 0133, ADR 0134); it keeps the answers in the project's sandbox
  file under ~/.keyturn/sandbox/, which no agent can write (ADR 0137), and asks only about what it has no answer for
  (`--ask-again` asks again about every host, the socket, and the browser tool, and shows your answer now);
- writes the session's settings file under ~/.keyturn/sessions/ from environment-settings.json, the approved hosts and
  socket, the gate's cache folder as this machine resolves it (ADR 0138), the project's profiles' cache variables set to
  the project's own folders under it (ADR 0141), an empty `gh` configuration folder (ADR 0136), and, on macOS, the system's certificate file
  for `gh` (ADR 0133);
- when a part's lock file names the browser tool of its profile (`browser_server` in profile.json), asks you about that
  version and hash, installs it outside the project, and starts the browser server in a sandbox of its own, giving the
  session its address (ADR 0135, browser_server.py); when none starts, it says why in one line, and the session starts
  without it;
- then runs `claude --settings <that file>`, with the options after `--` (for example `--plugin-dir <path>`), and the
  environment it was started with, `GH_TOKEN` included. With a browser server, claude runs as its child, and the server
  stops when claude exits or the script gets SIGTERM or SIGHUP. Killed with SIGKILL, the script leaves the server
  running, and the next start for the same project stops it.

Exit codes: claude's (without a browser server, it becomes `claude`); 2 when it stops before starting it.
"""

from __future__ import annotations

import argparse
import fcntl
import functools
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import browser_server  # noqa: E402
import environment_pins  # noqa: E402
import check_settings  # noqa: E402

# The oldest Claude Code whose sandbox has every setting the session's file uses (sandbox.credentials, ADR 0136).
MIN_CLAUDE = (2, 1, 341)
CERT_FILE = "/etc/ssl/cert.pem"
# What the script says, in each language it speaks: English, and Japanese when the environment's language is Japanese.
# Add a language by adding its table, with every key of the English one. Written by hand: no translation tool or AI.
MESSAGES: dict[str, dict[str, str]] = {
    "en": {
        "host_question": "Let the agents' commands connect to {host}? The {profile} tools need it to download what the "
                         "project uses. If you say no, those downloads fail, and the task stops.",
        "docker_question": "If you say yes, the agents can control almost everything on this Mac, including the usage "
                           "records and this project's answers. Let the agents' commands use Docker ({socket})? Task "
                           "{task}'s tests need it to start containers. If you say no, the task stays stopped.",
        "open_host": " Anyone can make a place to store files there, so allowing it also opens a way for the agents to "
                     "send files out. You can decline it first, and allow it only when a download fails.",
        "declined_hosts": "you declined {hosts}: a download from one of them fails. To allow one, start again with "
                          "--ask-again, and answer y for it",
        "managed_unread": "a managed settings source cannot be read, so the sandbox's settings are not fully checked: "
                          "{sources}",
        "browser_question": "Start the browser server for QA's tests with {package} {version} (integrity {integrity}), "
                            "the version the {profile} part's lock file names? It is downloaded from the registry and "
                            "runs outside the agents' sandbox, in a sandbox of its own that keeps it from your files and "
                            "the internet; it can still reach services on this Mac itself, and anything on this Mac that "
                            "knows its address can drive it. If you say no, QA does not check the screens, and the task stops when it needs "
                            "them.",
        "browser_declined": "no browser server: you declined {package} {version} (to approve it, start again with "
                            "--ask-again)",
        "browser_versions": "no browser server: the parts' lock files name different versions ({versions}): make them "
                            "the same",
        "browser_linux": "no browser server: on Linux, the browsers' own sandbox is not tried yet (ADR 0135)",
        "browser_download": "no browser server: {url} could not be downloaded ({error})",
        "browser_hash": "no browser server: what {url} sent does not match the approved integrity hash",
        "browser_unpack": "no browser server: the package holds {name}, which is not a file or a folder",
        "browser_dependencies": "no browser server: {package} needs other packages, which the script does not install",
        "browser_runtime": "no browser server: {runtime} is not on PATH",
        "browser_runtime_folder": "no browser server: {runtime} is installed in {folder}, which would open your whole "
                                  "home folder to the server: install it in a folder of its own",
        "browser_failed": "no browser server: {error}",
        "browser_runtime_place": "no browser server: {runtime} is {program}, in a folder the agents' commands can write: "
                                 "put an installed one first on PATH",
        "browser_spec": "no browser server: the {profile} profile's browser_server field is wrong ({problems})",
        "browser_dry_run": "no browser server: the tool's dry run for {browser} failed or printed no address",
        "browser_source": "no browser server: {browser} would come from {address}, which the profile does not name",
        "browser_install": "no browser server: {browser} could not be downloaded",
        "browser_start": "no browser server: it did not start (see {log})",
        "browser_started": "the browser server runs {package} {version} ({browsers}); it stops when the session ends",
        "now_allowed": " (now: allowed)",
        "now_declined": " (now: declined)",
        "yes_no": "[y/n]",
        "no_terminal": "a question needs your answer, and this is not a terminal: run it in a terminal of your own ({question})",
        "no_answer": "no answer was given: start again, and answer y or n",
        "wsl1": "WSL 1 has no sandbox: move the distribution to WSL 2 (wsl --set-version <distribution> 2)",
        "linux_tools": "the sandbox needs {tools} on Linux: install them (for example, sudo apt-get install bubblewrap socat)",
        "no_sandbox_exec": "this macOS has no /usr/bin/sandbox-exec, which the sandbox uses",
        "platform": "Claude Code's sandbox does not run on {system}: use macOS, Linux, or WSL 2",
        "no_claude": "claude is not on PATH: install Claude Code",
        "claude_silent": "claude --version did not answer ({error}): check the Claude Code installation",
        "claude_no_version": "claude --version printed no version ({out}): check the Claude Code installation",
        "claude_old": "Claude Code {version} is too old for the sandbox's settings: update it to {minimum} or later (claude update)",
        "file_unreadable": "{error}: move the file away, and start again",
        "file_damaged": "{path} is damaged ({what}): move it away, and start again",
        "file_other": "{path} is for another repository ({other}): move it away, and start again",
        "docker_linux": "task {task} records your decision to let the agents use Docker, but on Linux keyturn cannot allow "
                        "it for now: Docker stays closed, and the task stays stopped (ADR 0142)",
        "docker_missing": "task {task} records your decision to let the agents use Docker, but Docker was not found: start "
                          "Docker (or set DOCKER_HOST to unix://<socket>), and start again",
        "no_environment": "{file} is missing: install the keyturn plugin again",
        "no_token": "GH_TOKEN is not set: start it as GH_TOKEN=<the agents' token> python3 ... (github/README.md, "
                    "One-time setup, step 5)",
        "settings": "the settings would weaken the sandbox, so the session does not start: {problems}",
        "cannot_check": "the settings cannot be checked: {error}",
        "settings_option": "--settings is the script's own: leave it out of the options after --",
        "started": "the sandbox's settings are in {path}",
        "pins_checking": "checking {what}...",
        "pins_header": "{count} item(s) from the project's profiles need your answer. Each is asked in turn; one with a "
                       "problem is shown, not asked.",
        "pins_archive": "[{number}/{count}] install {name} {version} (commands: {commands})",
        "pins_from": "  From: {hosts} (publisher: {publisher})",
        "pins_for_archive": "  For: part {profile}'s checks, and the agents' commands",
        "pins_host": "[{number}/{count}] connections to {host}",
        "pins_for_host": "  For: {purpose} (part {profile}'s tools)",
        "pins_result_ok": "  Result: no problem",
        "pins_result_partly": "  Result: not everything could be checked",
        "pins_result_problem": "  Result: problem. It cannot be approved now: start again later, or send the task back to "
                               "conventions",
        "pins_host_vouched": "  Result: no problem (an archive above comes from it)",
        "pins_host_name_only": "  Only the name can be checked: decide by what it is for",
        "pins_urls": "  URLs:",
        "pins_publisher_note": "  The publisher's name was looked up by an AI: if you do not recognize it, answer n",
        "pins_source_outside": "a URL is not under the publisher {publisher}",
        "pins_waiting_new": "published {days} day(s) ago ({date}), less than 7 days",
        "pins_waiting_ok": "published {date}, 7 days ago or more",
        "pins_waiting_unknown": "the release date could not be found",
        "pins_hash_wrong": "the contents do not match what the publisher publishes ({platforms})",
        "pins_hash_unreachable": "it could not be downloaded, so the contents were not checked ({platforms})",
        "pins_hash_none_published": "the publisher publishes no checksum: the contents were only compared with what was "
                                    "downloaded ({platforms})",
        "pins_platform_missing": "nothing is pinned for this machine ({platform})",
        "pins_question_archive": "Install it?",
        "pins_withdrawn": "  Approved earlier: that approval is taken back, and it is not installed or used in this session. "
                          "Answer it again once it passes.",
        "pins_kept_unchecked": "  Approved earlier: a check could not be done this time (for example, the network), so the approval "
                               "stays, and it is installed and used as before. Check it again later with --ask-again.",
        "pins_question_host": "Allow connections to it?",
        "pins_conflict": "the project's profiles pin the same command twice ({error}): the session does not start",
        "pin_installed": "{name} {version} is installed in {folder}",
        "pin_failed": "{name} {version} could not be installed ({error}): the checks that need it stop; start again to "
                      "try once more",
        "pins_reserved": "a pinned archive would replace a command keyturn runs, so the session does not start: {problems}",
    },
    "ja": {
        "host_question": "エージェントのコマンドが {host} に接続するのを許しますか？ 許すと、{profile} の道具が、プロジェクト"
                         "の使う部品をそこからダウンロードできます。断ると、そのダウンロードが失敗して、タスクが止まります。",
        "docker_question": "許すと、エージェントがこの Mac のほとんどすべてを操作できるようになります（使用量の記録や、この"
                           "プロジェクトの答えも含みます）。エージェントのコマンドが Docker（{socket}）を使うのを許しますか？ "
                           "タスク {task} のテストが、コンテナを動かすのに使います。断ると、タスクは止まったままです。",
        "open_host": " そこは誰でもファイルの置き場所を作れるので、許すと、エージェントがファイルを外へ送れる道にもなります。"
                     "まず断って、ダウンロードに失敗したときだけ許すこともできます。",
        "declined_hosts": "{hosts} は断ってあります。そこからのダウンロードは失敗します。許すには、--ask-again を付けて"
                          "始め直し、そのホストに y と答えてください",
        "managed_unread": "管理設定の置き場所のうち読めないものがあるので、サンドボックスの設定は確かめきれていません: "
                          "{sources}",
        "browser_question": "QA のテストのブラウザのサーバーを、{profile} の部分のロックファイルにある {package} {version}"
                            "（integrity {integrity}）で起動しますか？ レジストリからダウンロードし、エージェントの sandbox "
                            "の外で、あなたのファイルとインターネットに届かない専用の sandbox の中で動かします。ただし、この Mac の中の"
                            "サービスには届き、アドレスを知るこの Mac の中のものは、それを操作できます。断ると、QA は"
                            "画面を確かめず、画面の確認が要るところでタスクが止まります。",
        "browser_declined": "ブラウザのサーバーはありません。{package} {version} を断ってあります（認めるには、--ask-again "
                            "を付けて始め直してください）",
        "browser_versions": "ブラウザのサーバーはありません。部分ごとのロックファイルの版が違います（{versions}）。同じ版に"
                            "してください",
        "browser_linux": "ブラウザのサーバーはありません。Linux では、ブラウザ専用の sandbox をまだ試していません（ADR 0135）",
        "browser_download": "ブラウザのサーバーはありません。{url} をダウンロードできませんでした（{error}）",
        "browser_hash": "ブラウザのサーバーはありません。{url} から届いたものが、認めた integrity と合いません",
        "browser_unpack": "ブラウザのサーバーはありません。パッケージに、ファイルでもフォルダーでもない {name} があります",
        "browser_dependencies": "ブラウザのサーバーはありません。{package} はほかのパッケージを要しますが、このスクリプトは"
                                "それを入れません",
        "browser_runtime": "ブラウザのサーバーはありません。{runtime} が PATH にありません",
        "browser_runtime_folder": "ブラウザのサーバーはありません。{runtime} が {folder} に入っていて、ホームフォルダー全体を"
                                  "サーバーに開くことになります。専用のフォルダーに入れ直してください",
        "browser_failed": "ブラウザのサーバーはありません（詳しくは英語で）: {error}",
        "browser_runtime_place": "ブラウザのサーバーはありません。{runtime} が {program} で、エージェントのコマンドが書ける"
                                 "フォルダーにあります。入れたものを PATH の先頭にしてください",
        "browser_spec": "ブラウザのサーバーはありません。{profile} の profile の browser_server の欄が違います（{problems}）",
        "browser_dry_run": "ブラウザのサーバーはありません。{browser} の試しのダウンロード（dry run）が失敗したか、アドレス"
                           "を出しませんでした",
        "browser_source": "ブラウザのサーバーはありません。{browser} が、profile にない {address} から来ることになります",
        "browser_install": "ブラウザのサーバーはありません。{browser} をダウンロードできませんでした",
        "browser_start": "ブラウザのサーバーはありません。起動しませんでした（{log} を見てください）",
        "browser_started": "ブラウザのサーバーが {package} {version}（{browsers}）で動いています。セッションが終わると止まります",
        "now_allowed": "（今は許可）",
        "now_declined": "（今は不許可）",
        "yes_no": "[y/n]",
        "no_terminal": "答えの要る質問がありますが、ここは端末ではありません。自分の端末で動かしてください（{question}）",
        "no_answer": "答えがありませんでした。始め直して、y か n で答えてください",
        "wsl1": "WSL 1 では sandbox が動きません。WSL 2 に移してください（wsl --set-version <ディストリビューション> 2）",
        "linux_tools": "Linux の sandbox には {tools} が要ります。入れてください（例: sudo apt-get install bubblewrap socat）",
        "no_sandbox_exec": "この macOS には、sandbox が使う /usr/bin/sandbox-exec がありません",
        "platform": "{system} では Claude Code の sandbox が動きません。macOS、Linux、WSL 2 のどれかで動かしてください",
        "no_claude": "claude が PATH にありません。Claude Code を入れてください",
        "claude_silent": "claude --version が答えません（{error}）。Claude Code の入り方を確かめてください",
        "claude_no_version": "claude --version が版を出しません（{out}）。Claude Code の入り方を確かめてください",
        "claude_old": "Claude Code {version} は古く、sandbox の設定に足りません。{minimum} 以降にしてください（claude update）",
        "file_unreadable": "{error}。このファイルをよそに移してから、始め直してください",
        "file_damaged": "{path} が壊れています（{what}）。よそに移してから、始め直してください",
        "file_other": "{path} は別のリポジトリ（{other}）のものです。よそに移してから、始め直してください",
        "docker_linux": "タスク {task} には Docker を使わせる決定がありますが、Linux では今は許せません。Docker は閉じた"
                        "ままで、タスクは止まったままです（ADR 0142）",
        "docker_missing": "タスク {task} には Docker を使わせる決定がありますが、Docker が見つかりません。Docker を起動して"
                          "から（または DOCKER_HOST を unix://<ソケット> にしてから）、始め直してください",
        "no_environment": "{file} がありません。keyturn のプラグインを入れ直してください",
        "no_token": "GH_TOKEN がありません。GH_TOKEN=<エージェントのトークン> python3 ... のように始めてください"
                    "（github/README.md の One-time setup、手順 5）",
        "settings": "設定が sandbox を弱めるので、始めません（詳しくは英語で）: {problems}",
        "cannot_check": "設定を確かめられません（詳しくは英語で）: {error}",
        "settings_option": "--settings はこのスクリプトが付けます。-- の後のオプションから外してください",
        "started": "sandbox の設定は {path} にあります",
        "pins_checking": "{what} を確かめています…",
        "pins_header": "プロジェクトのプロファイルに、答えの要るものが {count} 件あります。1 件ずつ聞きます。問題のあるものは"
                       "見せるだけで、聞きません。",
        "pins_archive": "[{number}/{count}] {name} {version} を入れる（コマンド: {commands}）",
        "pins_from": "  入手元: {hosts}（発行元の名前: {publisher}）",
        "pins_for_archive": "  使い道: パート {profile} の検査と、エージェントのコマンド",
        "pins_host": "[{number}/{count}] {host} への接続",
        "pins_for_host": "  使い道: {purpose}（パート {profile} の道具）",
        "pins_result_ok": "  結果: 問題なし",
        "pins_result_partly": "  結果: 確かめきれなかったところがあります",
        "pins_result_problem": "  結果: 問題あり。今は認められません。時間をおいて始め直すか、タスクを conventions に戻して"
                               "ください",
        "pins_host_vouched": "  結果: 問題なし（上で入れるものの入手元です）",
        "pins_host_name_only": "  確かめられるのは名前だけです。何に使うかを見て決めてください",
        "pins_urls": "  URL:",
        "pins_publisher_note": "  発行元の名前は AI が調べたものです。心当たりがなければ n と答えてください",
        "pins_source_outside": "URL が、発行元 {publisher} の場所にありません",
        "pins_waiting_new": "公開から {days} 日です（{date}）。7 日たっていません",
        "pins_waiting_ok": "公開日は {date} です。7 日以上たっています",
        "pins_waiting_unknown": "公開日が分かりませんでした",
        "pins_hash_wrong": "中身が、発行元の出している値と合いません（{platforms}）",
        "pins_hash_unreachable": "ダウンロードできず、中身を確かめられませんでした（{platforms}）",
        "pins_hash_none_published": "発行元が値を出していないので、ダウンロードしたものと比べただけです（{platforms}）",
        "pins_platform_missing": "このマシン用（{platform}）の指定がありません",
        "pins_question_archive": "入れてよいですか？",
        "pins_withdrawn": "  前に許可したものですが、その許可を取り消しました。このセッションでは入れず、使いません。"
                          "問題がなくなったら、もう一度答えてください。",
        "pins_kept_unchecked": "  前に許可したものですが、今回は確かめられない項目がありました（回線の都合など）。許可はそのまま残し、"
                               "これまでどおり入れて使います。あとで --ask-again で確かめ直してください。",
        "pins_question_host": "接続を許しますか？",
        "pins_conflict": "プロジェクトのプロファイルが、同じコマンドを 2 回固定しています（詳しくは英語で: {error}）。始めません",
        "pin_installed": "{name} {version} を {folder} に入れました",
        "pin_failed": "{name} {version} を入れられませんでした（詳しくは英語で: {error}）。それを使う検査は止まります。"
                      "もう一度試すには、始め直してください",
        "pins_reserved": "固定した道具が、keyturn が使うコマンドを置き換えてしまうので、セッションを始めません。プロファイルの "
                         "environment.archives からその道具を environment.installed に移して人が入れるようにするか、"
                         "そのコマンドを含まない配布物を固定してください（詳しくは英語で: {problems}）",
    },
}


def language() -> str:
    """The language of the environment, as POSIX orders its variables: LC_ALL, then LC_MESSAGES, then LANG."""
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(name, "")
        if value:
            code = value.split(".", 1)[0].split("_", 1)[0].lower()
            return code if code in MESSAGES else "en"
    return "en"


def say(key: str, **values: object) -> str:
    return MESSAGES[language()][key].format(**values)


class Stop(Exception):
    """The session cannot start: one line that says what to do."""


def platform_problem() -> str | None:
    """Why Claude Code's sandbox cannot run here, as a line that says how to fix it, or None."""
    system = platform.system()
    if system == "Darwin":
        return None if Path("/usr/bin/sandbox-exec").exists() else say("no_sandbox_exec")
    if system == "Linux":
        try:
            version = Path("/proc/version").read_text(encoding="utf-8", errors="replace")
        except OSError:
            version = ""
        if "Microsoft" in version and "microsoft-standard" not in version.lower():
            return say("wsl1")
        missing = [tool for tool in ("bwrap", "socat") if shutil.which(tool) is None]
        if missing:
            return say("linux_tools", tools=" & ".join(missing))
        return None
    return say("platform", system=system or "?")


def claude_problem() -> str | None:
    if shutil.which("claude") is None:
        return say("no_claude")
    try:
        out = subprocess.run(["claude", "--version"], capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired) as error:
        return say("claude_silent", error=error)
    found = re.search(r"(\d+)\.(\d+)\.(\d+)", out)
    if found is None:
        return say("claude_no_version", out=repr(out.strip()[:80]))
    version = tuple(int(part) for part in found.groups())
    if version < MIN_CLAUDE:
        return say("claude_old", version=".".join(map(str, version)), minimum=".".join(map(str, MIN_CLAUDE)))
    return None


def project_key(root: Path) -> str:
    return check_settings.project_key(root)


def keyturn_folder() -> Path:
    return Path.home() / ".keyturn"


def read_sandbox_file(path: Path, root: Path) -> dict:
    try:
        data = check_settings.read_json(path) or {}
    except check_settings.CannotCheck as error:
        raise Stop(say("file_unreadable", error=error)) from None
    if not isinstance(data.get("hosts", {}), dict):
        raise Stop(say("file_damaged", path=path, what="hosts"))
    if not isinstance(data.get("environment", {}), dict) or not all(
            isinstance(data.get("environment", {}).get(key, []), list) for key in ("approved", "declined")):
        raise Stop(say("file_damaged", path=path, what="environment"))
    if not isinstance(data.get("docker_socket", {}), dict):
        data.pop("docker_socket")  # asked again, if the task records the decision
    if data and data.get("repository") != str(root.resolve()):
        raise Stop(say("file_other", path=path, other=data.get("repository")))
    data["repository"] = str(root.resolve())
    hosts = data.setdefault("hosts", {})
    for key in ("approved", "declined"):
        if not isinstance(hosts.setdefault(key, []), list):
            raise Stop(say("file_damaged", path=path, what=f"hosts.{key}"))
    return data


def write_private(path: Path, data: dict) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".new")
    if temp.exists():
        temp.unlink()
    descriptor = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    temp.replace(path)


def docker_socket() -> str | None:
    """The local socket Docker's client uses, or None."""
    host = os.environ.get("DOCKER_HOST", "")
    if not host and shutil.which("docker"):
        try:
            host = subprocess.run(["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"],
                                  capture_output=True, text=True, timeout=30).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            host = ""
    return host[len("unix://"):] if host.startswith("unix:///") else None


def ask(question: str) -> bool:
    if not sys.stdin.isatty():
        raise Stop(say("no_terminal", question=question))
    while True:
        try:
            answer = input(f"{question} {say('yes_no')} ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            raise Stop(say("no_answer")) from None
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False


def approve(sandbox: dict, root: Path, ask_again: bool,
            save: Callable[[list[Callable[[dict], None]]], object] | None = None) -> None:
    """Ask what is not answered yet, and set the answers in sandbox. save, when given, saves each answer as soon as it is
    given, so that the latest answer wins when another session of the project answers the same question meanwhile."""

    def record(change: Callable[[dict], None]) -> None:
        change(sandbox)
        if save is not None:
            save([change])

    reserved = environment_pins.reserved_problems(root)  # before anything is asked: it cannot be used (ADR 0155)
    if reserved:
        raise Stop(say("pins_reserved", problems="; ".join(reserved)))
    hosts = sandbox["hosts"]
    marked = check_settings.open_hosts(root)
    listed = environment_pins.project_host_names(root)  # asked in the list below, with its checks (ADR 0150)
    for host, profile in check_settings.profile_hosts(root):
        if host in listed:
            continue
        now = "approved" if host in hosts["approved"] else "declined" if host in hosts["declined"] else None
        if now and not ask_again:
            continue
        note = say("now_allowed") if now == "approved" else say("now_declined") if now else ""
        extra = say("open_host") if host in marked else ""
        yes = ask(say("host_question", host=host, profile=profile) + extra + note)
        record(functools.partial(set_host, host=host, yes=yes))
    if environment_pins.pinned_items(root) or listed:
        try:
            environment_pins.review(root, check_settings.project_key(root), sandbox, ask_again, ask, record,
                                    lambda line: print(line, file=sys.stderr), say)
        except ValueError as error:
            raise Stop(say("pins_conflict", error=error)) from None
        except environment_pins.DamagedAnswers as error:
            raise Stop(say("file_damaged", path=keyturn_folder() / "sandbox", what=error)) from None
    task = check_settings.current_task(root)
    if task is None or not check_settings.socket_approved(root, task):
        # An answer for another task, or one whose decision is gone, opens nothing (ADR 0134).
        record(lambda data: data.pop("docker_socket", None))
        return
    if platform.system() != "Darwin":
        record(lambda data: data.pop("docker_socket", None))
        print(f"start_session: {say('docker_linux', task=task)}", file=sys.stderr)
        return
    socket = docker_socket()
    if socket is None:
        raise Stop(say("docker_missing", task=task))
    current = sandbox.get("docker_socket") or {}
    known = current.get("path") == socket and current.get("task") == task and isinstance(current.get("approved"), bool)
    if known and not ask_again:
        return
    note = (say("now_allowed") if current["approved"] else say("now_declined")) if known else ""
    answer = {"path": socket, "task": task, "approved": ask(say("docker_question", socket=socket, task=task) + note)}
    record(lambda data: data.__setitem__("docker_socket", dict(answer)))


def set_host(sandbox: dict, host: str, yes: bool) -> None:
    hosts = sandbox["hosts"]
    for key in ("approved", "declined"):
        hosts[key] = [name for name in hosts[key] if name != host]
    hosts["approved" if yes else "declined"].append(host)


def session_settings(sandbox: dict, settings_path: Path, caches: dict[str, str] | None = None, key: str = "") -> dict:
    data = check_settings.read_json(check_settings.ENVIRONMENT)
    if data is None:
        raise Stop(say("no_environment", file=check_settings.ENVIRONMENT))
    env = data.setdefault("env", {})
    if check_settings.uses_bedrock():
        env = data["env"] = {name: value for name, value in env.items() if not name.startswith("AWS_")}
    if platform.system() == "Darwin":
        env["SSL_CERT_FILE"] = CERT_FILE
    env["GH_CONFIG_DIR"] = tempfile.mkdtemp(prefix="keyturn-gh-")
    env[check_settings.SESSION_VARIABLE] = str(settings_path)
    box = data.setdefault("sandbox", {})
    network = box.setdefault("network", {})
    network["allowedDomains"] = list(network.get("allowedDomains", [])) + [
        host for host in sandbox["hosts"]["approved"] if host not in network.get("allowedDomains", [])]
    socket = sandbox.get("docker_socket") or {}
    if socket.get("approved"):
        network["allowUnixSockets"] = [socket["path"]]
        env["DOCKER_HOST"] = f"unix://{socket['path']}"  # Docker's own context file is hidden (ADR 0136)
    cache = check_settings.gate_cache_folder()
    cache.mkdir(parents=True, exist_ok=True)
    cache = cache.resolve()  # the sandbox matches the path as the system resolves it (on macOS, /tmp is /private/tmp)
    box.setdefault("filesystem", {})["allowWrite"] = [str(cache)]
    for variable, folder in (caches or {}).items():
        if variable in env or variable == "HOME":
            continue  # a profile never changes what the session itself sets
        # Apart from the gate's own folders, which the gate's checks use (ADR 0141).
        # One folder for each project, so that no project's session uses what another project's agents wrote (ADR 0141).
        folder_path = check_settings.session_cache(cache, key, folder)
        folder_path.mkdir(parents=True, exist_ok=True)
        env[variable] = str(folder_path)
    return data


def prepare(root: Path, ask_again: bool) -> tuple[Path, dict, Path, dict, str]:
    for problem in (platform_problem(), claude_problem()):
        if problem:
            raise Stop(problem)
    if not os.environ.get("GH_TOKEN"):
        raise Stop(say("no_token"))
    key = project_key(root)
    sandbox_path = keyturn_folder() / "sandbox" / f"{key}.json"
    sandbox = read_sandbox_file(sandbox_path, root)
    approve(sandbox, root, ask_again, lambda changes: save_answers(sandbox_path, root, changes))
    sandbox = save_answers(sandbox_path, root, [])  # the answers as saved, another session's included
    settings_path = keyturn_folder() / "sessions" / f"{key}.{os.getpid()}.settings.json"  # one per session
    settings = session_settings(sandbox, settings_path, check_settings.profile_caches(root), key)
    problems = [f"deny rule {rule} is missing from permissions.deny of your user or project settings"
                for rule in check_settings.missing_rules(root, Path.home())]
    problems += check_settings.static_problems(root, Path.home(), settings, settings_path)
    if problems:
        raise Stop(say("settings", problems="; ".join(problems)))
    return settings_path, settings, sandbox_path, sandbox, key


def install_pins(root: Path, sandbox: dict) -> list[str]:
    """Install each approved archive for this machine that is not installed yet, outside the sandbox (ADR 0150), and
    return the commands folders for the front of the session's PATH. A failure is said, and the session still starts:
    the gate then stops on the missing tool, and deliver on check_settings.py's `environment: pending` line."""
    platform_id = environment_pins.platform_name()
    approved = set(check_settings.list_at(sandbox, ("environment", "approved")))
    project = check_settings.project_key(root)
    reserved = environment_pins.reserved_problems(root)  # before anything is installed or put on PATH (ADR 0155)
    if reserved:
        raise Stop(say("pins_reserved", problems="; ".join(reserved)))
    for _, item in environment_pins.pinned_items(root):
        if environment_pins.item_key(project, item) not in approved or platform_id not in item["platforms"]:
            continue
        try:
            folder, new = environment_pins.install(item, platform_id, environment_pins.Fetcher())
        except (OSError, environment_pins.pinned_environment.UnpackError) as error:
            notice(say("pin_failed", name=item["name"], version=item["version"], error=error))
            continue
        if new:
            notice(say("pin_installed", name=item["name"], version=item["version"], folder=folder))
        reserved = environment_pins.pinned_environment.reserved_files_problems(
            f"{item['name']} {item['version']}", Path(folder) / item["platforms"][platform_id]["folder"])
        if reserved:  # what the folder holds, whatever the profile's `commands` say
            raise Stop(say("pins_reserved", problems="; ".join(reserved)))
    return environment_pins.session_path(root, platform_id, approved, project)


def notice(line: str) -> None:
    print(f"start_session: {line}", file=sys.stderr)


def save_answers(sandbox_path: Path, root: Path, changes: list[Callable[[dict], None]]) -> dict:
    """Make this session's changes on the project's sandbox file, under a lock, read again first: another session of the
    project may have written its own answers since this one read the file. Every write of the file goes through here.
    Returns the file as saved."""
    lock_path = sandbox_path.with_name(sandbox_path.name + ".lock")
    try:
        lock_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with os.fdopen(os.open(lock_path, os.O_WRONLY | os.O_CREAT, 0o600), "w", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            os.fchmod(lock.fileno(), 0o600)  # a lock file an earlier version made keeps its mode otherwise
            fresh = read_sandbox_file(sandbox_path, root)
            for change in changes:
                change(fresh)
            write_private(sandbox_path, fresh)
    except OSError as error:
        raise Stop(say("file_unreadable", error=error)) from None
    return fresh


def save_answer(sandbox_path: Path, root: Path, name: str, value: object) -> None:
    save_answers(sandbox_path, root, [lambda data: data.__setitem__(name, value)])


def start_browsers(root: Path, key: str, sandbox: dict, settings: dict, ask_again: bool,
                   started: list | None = None) -> browser_server.Server | None:
    """The browser server, when a part's lock file names a browser tool and the maintainer approves it (ADR 0135)."""
    deny_read = [str(path) for path in check_settings.list_at(settings, ("sandbox", "filesystem", "denyRead"))]
    writable = [Path(str(path)) for path in check_settings.list_at(settings, ("sandbox", "filesystem", "allowWrite"))]
    writable += [Path(os.environ["TMPDIR"])] if os.environ.get("TMPDIR") else []
    writable += [check_settings.expand(path, Path.home(), root) for path in check_settings.TOOL_WRITABLE]
    sandbox_path = keyturn_folder() / "sandbox" / f"{key}.json"
    server = browser_server.prepare(root, keyturn_folder(), key, sandbox, ask_again, ask, say, deny_read, notice,
                                    writable, started,
                                    lambda answer: save_answer(sandbox_path, root, "browser_tool", answer))
    if server is not None:
        settings.setdefault("env", {}).update(server.env)
    return server


def run_claude(command: list[str], server: browser_server.Server | None) -> int:
    """Run claude. With no browser server, the script becomes claude. With one, claude runs as a child, and the server is
    stopped when claude exits, or when the script gets SIGTERM or SIGHUP (passed on to claude first). A SIGKILL of the
    script leaves the server running, until the next start of a session for the project stops it (ADR 0135)."""
    if server is None:
        os.execvp(command[0], command)
        return 2  # never reached
    # The terminal sends Ctrl-C and Ctrl-\ to claude too, which handles them: the script only waits. A handler, not
    # SIG_IGN, so that claude does not inherit an ignored signal.
    for number in (signal.SIGINT, signal.SIGQUIT):
        signal.signal(number, lambda *_: None)
    started: list[subprocess.Popen] = []
    received: list[int] = []

    def pass_on(number: int, _frame: object) -> None:
        if started:
            started[0].send_signal(number)
        else:
            received.append(number)  # before claude started: passed on once it has

    for number in (signal.SIGTERM, signal.SIGHUP):  # before claude starts, so that no signal leaves the server running
        signal.signal(number, pass_on)
    try:
        started.append(subprocess.Popen(command))
        for number in received:
            started[0].send_signal(number)
        code = started[0].wait()
    finally:
        server.stop()
    return code if code >= 0 else 128 - code


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Start a keyturn session in the sandbox (ADR 0132).")
    parser.add_argument("--ask-again", action="store_true", help="ask again about every host, the socket, and the browser tool, showing the answer now")
    parser.add_argument("claude_options", nargs="*", help="options for claude, after --")
    args = parser.parse_args(argv)
    if any(option == "--settings" or option.startswith("--settings=") for option in args.claude_options):
        print(f"start_session: {say('settings_option')}", file=sys.stderr)
        return 2
    try:
        root = check_settings.project_root()
        _, unread, _ = check_settings.managed_settings(Path.home())  # said before a stop too: it may be the cause
        if unread:
            notice(say("managed_unread", sources="; ".join(unread)))
        settings_path, settings, sandbox_path, sandbox, key = prepare(root, args.ask_again)
        declined = check_settings.declined_hosts(root, Path.home())
        if declined:
            notice(say("declined_hosts", hosts=", ".join(declined)))
        # A signal from here until claude starts stops the server (start() cleans up on any exception while it starts, and
        # the handler once prepare has registered it) and the script.
        started: list[browser_server.Server] = []

        def stop_and_exit(received: int, _frame: object) -> None:
            for running in started:
                running.stop()
            sys.exit(128 + received)

        for number in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(number, stop_and_exit)
        folders = install_pins(root, sandbox)
        if folders:  # first on PATH for claude and the agents' commands (ADR 0150)
            os.environ["PATH"] = os.pathsep.join([*folders, os.environ.get("PATH", "")])
            # In the session's settings too: Claude Code runs each command with the settings' env over what it inherited,
            # whatever a shell startup file (a version manager's) puts first.
            settings.setdefault("env", {})["PATH"] = os.environ["PATH"]
        server = start_browsers(root, key, sandbox, settings, args.ask_again, started)
        try:
            write_private(settings_path, settings)
        except BaseException:
            if server is not None:
                server.stop()
            raise
    except Stop as error:
        notice(str(error))
        return 2
    except check_settings.CannotCheck as error:
        notice(say("cannot_check", error=error))
        return 2
    notice(say("started", path=settings_path))
    return run_claude(["claude", "--settings", str(settings_path), *args.claude_options], server)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
