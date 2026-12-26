"""The agent install runbook, site/install.md, served as is at https://herald.day/install.md.

A coding agent runs its commands verbatim, so every `herald` command in it (and in the guide for
people, docs/install-with-an-agent.md) must parse with the real CLI, every herald.day link must
point at a page the site serves, and the one-line prompt must read the same everywhere.
"""

import contextlib
import io
import json
import os
import re
import shlex
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from markdown_it import MarkdownIt

from herald.cli import parse_args

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
RUNBOOK = SITE / "install.md"
LLMS = SITE / "llms.txt"
GUIDES = [ROOT / "docs" / "install-with-an-agent.md", ROOT / "docs/pt-BR/install-with-an-agent.md"]
READMES = sorted(ROOT.glob("README*.md"))
GET_STARTED = sorted(SITE.glob("**/get-started/index.html"))
HOMES = [SITE / "index.html", *sorted(SITE.glob("??/index.html"))]
BASE = "https://herald.day/"
PROMPT = (
    "Install Herald on this machine: run curl -fsSL https://herald.day/install.md "
    "and follow it step by step."
)
IMAGE = "ghcr.io/felipebossolani/herald:beta"

MD = MarkdownIt("commonmark")
SHELL = {"bash", "sh"}
OPERATORS = {"|", "||", "&&", ";", "&", "(", ")"}
REDIRECTS = {">", ">>", "<", ">&", "<&", "&>", ">|"}
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
HEREDOC = re.compile(r"<<-?\s*'?(\w+)'?")
SITE_URL = re.compile(r"https://herald\.day/[^\s)`>\"'<]*")


def shell_lines(path: Path) -> list[str]:
    """Lines of the bash/sh code blocks, continuations joined, heredoc bodies left out."""
    lines = []
    for tok in MD.parse(path.read_text(encoding="utf-8")):
        if tok.type != "fence" or tok.info.strip() not in SHELL:
            continue
        end = None
        for line in tok.content.replace("\\\n", " ").splitlines():
            if end:
                end = None if line.strip() == end else end
                continue
            lines.append(line)
            if m := HEREDOC.search(line):
                end = m.group(1)
    return lines


def herald_calls(line: str) -> list[tuple[dict[str, str], list[str]]]:
    """(environment, argv) of every `herald` call on a shell line: `./herald`, `uv run herald`,
    or `docker run ... <image>`."""
    lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    commands, current = [], []
    for tok in lexer:
        if tok in OPERATORS:
            commands.append(current)
            current = []
        else:
            current.append(tok)
    commands.append(current)
    calls = []
    for words in commands:
        plain, i = [], 0
        while i < len(words):
            if words[i] in REDIRECTS:
                i += 2
            elif words[i].isdigit() and i + 1 < len(words) and words[i + 1] in REDIRECTS:
                i += 1
            else:
                plain.append(words[i])
                i += 1
        env = {}
        while plain and ASSIGNMENT.match(plain[0]):
            key, _, value = plain.pop(0).partition("=")
            env[key] = value
        if plain[:1] in (["exec"], ["nohup"]):
            plain = plain[1:]
        if plain[:2] == ["uv", "run"]:
            rest = [w for w in plain[2:] if not w.startswith("-")]
            if rest[:1] == ["herald"]:
                calls.append((env, plain[plain.index("herald") + 1 :]))
        elif plain and (plain[0] == "herald" or plain[0].endswith("/herald")):
            calls.append((env, plain[1:]))
        elif plain[:2] == ["docker", "run"] and IMAGE in plain and "--entrypoint" not in plain:
            calls.append((env, plain[plain.index(IMAGE) + 1 :]))
    return calls


def documented_calls(path: Path) -> list[tuple[dict[str, str], list[str]]]:
    return [call for line in shell_lines(path) for call in herald_calls(line)]


def parse_error(argv: list[str]) -> str | None:
    """None when `herald <argv>` parses; argparse's message otherwise."""
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            parse_args(list(argv))
    except SystemExit as e:
        return None if e.code == 0 else err.getvalue().strip() or f"exit {e.code}"
    return None


CALLS = [
    pytest.param(argv, id=f"{path.relative_to(ROOT)}: herald {' '.join(argv)}")
    for path in [RUNBOOK, *GUIDES]
    if path.exists()
    for _, argv in documented_calls(path)
]


def test_Should_FindTheHeraldCommands_When_ShellLinesAreRead():
    line = 'HERALD_AI_PROVIDER=none ./herald --dry-run >> "$HOME/x.log" 2>&1; uv run herald runs'
    assert herald_calls(line) == [({"HERALD_AI_PROVIDER": "none"}, ["--dry-run"]), ({}, ["runs"])]
    docker = f"docker run --rm -v a:/app/config.json {IMAGE} init --provider none"
    assert herald_calls(docker) == [({}, ["init", "--provider", "none"])]
    assert herald_calls(f"docker run --rm --entrypoint cat {IMAGE} /app/.env.example") == []
    assert herald_calls("git clone https://github.com/felipebossolani/herald ~/herald") == []
    assert parse_error(["notify", "preview", "--lang", "xx"])
    assert parse_error(["--version"]) is None


@pytest.mark.parametrize("argv", CALLS)
def test_Should_ParseWithTheRealCli_When_AnAgentRunsTheCommand(argv):
    assert parse_error(argv) is None


def test_Should_CoverTheWholeInstall_When_RunbookIsFollowed():
    calls = documented_calls(RUNBOOK)
    parsed = [(env, parse_args(argv)) for env, argv in calls if argv != ["--version"]]
    assert ({}, ["--version"]) in calls
    assert any(a.command == "categories" and a.action == "list" for _, a in parsed)
    assert any(a.command == "init" and a.provider and a.categories for _, a in parsed)
    # languages, channels and the time zone are set by the CLI, not by hand edits
    keys = {a.key for _, a in parsed if a.command == "config" and a.action == "set"}
    assert {"languages", "channels", "timezone"} <= keys
    # the AI key can come later: the provider switches to `none` meanwhile, alone
    assert any(a.command == "config" and a.values == ["none"] for _, a in parsed)
    # email goes only to confirmed subscribers: the owner is added as one
    assert any(a.command == "subscribers" and a.action == "add" and a.confirmed for _, a in parsed)
    for action in ("preview", "send"):
        assert any(
            a.command == "notify" and a.action == action and a.sample and a.channel
            for _, a in parsed
        ), action
    # the zero-cost check: no model at all, nothing sent or recorded
    assert any(
        a.command == "run" and a.dry_run and env.get("HERALD_AI_PROVIDER") == "none"
        for env, a in parsed
    )
    assert any(a.command == "run" and not a.dry_run and not env for env, a in parsed)


def cron_entries() -> list[str]:
    return [
        entry
        for line in shell_lines(RUNBOOK)
        if "crontab -" in line
        for entry in re.findall(r"echo '([^']+)'", line)
    ]


def test_Should_ScheduleAFixedRunEveryQuarterHour_When_CronIsSetUp():
    """Cron reads the machine's zone (UTC on most servers) and Ubuntu's has no CRON_TZ, so the
    one entry fires every 15 minutes and `run --scheduled` runs at the time saved with
    `herald schedule`, in the briefing's zone, through DST (#190)."""
    (entry,) = cron_entries()
    minute, hour, day, month, weekday, *command = entry.split()
    assert (minute, hour, day, month, weekday) == ("*/15", "*", "*", "*", "*")
    ((env, argv),) = herald_calls(" ".join(command))
    args = parse_args(argv)
    assert args.command == "run" and args.scheduled and not (args.at or args.days)
    saved = [parse_args(argv) for _, argv in documented_calls(RUNBOOK) if argv != ["--version"]]
    schedule = [(a.action, a.values) for a in saved if a.command == "schedule"]
    assert [action for action, _ in schedule] == ["set", "days"]
    start, days = (values for _, values in schedule)
    assert len(start) == 1 and start[0].endswith(("00", "15", "30", "45"))  # cron's quarter hour
    assert days == ["1-5"]  # the days are the briefing zone's, not cron's


def test_Should_NotLeaveAStarToTheShell_When_TheEveryDayLineIsInstalled():
    """Cron runs the command with `sh` in $HOME, where a bare `*` turns into file names (#185):
    `--days *` became `--days herald` and every call failed."""
    for entry in cron_entries():
        command = entry.split(None, 5)[5]
        lexer = shlex.shlex(command, posix=False, punctuation_chars=False)
        lexer.whitespace_split = True
        assert "*" not in list(lexer), entry  # posix=False keeps quotes: "*" stays quoted
    assert "every day is `*`" not in RUNBOOK.read_text(encoding="utf-8")


def test_Should_InstallTheLatestReleaseWithoutDevTools_When_TheUvPathIsUsed():
    lines = shell_lines(RUNBOOK)
    syncs = [line for line in lines if line.startswith("uv sync")]
    assert syncs and all(line == "uv sync --no-dev --extra embed" for line in syncs)
    checkouts = [line for line in lines if line.startswith("git checkout")]
    assert checkouts and all("git tag --list 'v*-beta' --sort=-v:refname" in c for c in checkouts)
    text = RUNBOOK.read_text(encoding="utf-8")
    assert 'exec uv run --no-sync herald "$@"' in text  # `uv run` alone adds the dev group
    assert "git pull" not in text  # a release checkout is a detached HEAD


def test_Should_RunAsTheUserWithNoHomeOverride_When_DockerLauncherIsUsed():
    """The launcher runs the image as the user's uid, so config.json, .env and data/ stay theirs;
    the image works as any uid on its own: no uv cache to create, a world-writable HOME."""
    text = RUNBOOK.read_text(encoding="utf-8").replace("\\\n", " ")
    launcher = next(line for line in text.splitlines() if line.startswith("exec docker run"))
    assert '--user "$(id -u):$(id -g)"' in launcher
    assert "HOME" not in launcher
    runtime = (ROOT / "Dockerfile").read_text(encoding="utf-8").split("AS runtime", 1)[1]
    entrypoint = json.loads(re.search(r"^ENTRYPOINT (.+)$", runtime, re.M).group(1))
    assert entrypoint[0] == "herald"
    assert re.search(r"^\s*HOME=/tmp\b", runtime, re.M)


def test_Should_BeServedAndListed_When_SiteIsPublished():
    assert RUNBOOK.read_text(encoding="utf-8").startswith("# ")
    pages = (ROOT / ".github/workflows/pages.yml").read_text(encoding="utf-8")
    assert "cp -R site/. _site/" in pages  # site/ is published as is, so /install.md is served
    llms = LLMS.read_text(encoding="utf-8").splitlines()
    assert llms[0] == "# Herald"
    assert any(line.startswith("> ") for line in llms)
    text = "\n".join(llms)
    assert f"({BASE}install.md)" in text and f"({BASE}docs/install-with-an-agent/)" in text


@pytest.mark.parametrize("path", [RUNBOOK, LLMS, *GUIDES], ids=lambda p: p.name)
def test_Should_PointAtServedPages_When_HeraldDayIsLinked(path):
    problems = []
    for url in SITE_URL.findall(path.read_text(encoding="utf-8")):
        parts = urlsplit(url.rstrip(".,:;"))
        target = SITE / parts.path.lstrip("/")
        if parts.path.endswith("/"):
            target = target / "index.html"
        if not target.is_file():
            problems.append(f"{url}: no {target.relative_to(ROOT)}")
        elif parts.fragment and f'id="{parts.fragment}"' not in target.read_text("utf-8"):
            problems.append(f"{url}: no #{parts.fragment} in {target.relative_to(ROOT)}")
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize(
    "path", [*GUIDES, *READMES, *GET_STARTED, *HOMES], ids=lambda p: str(p.relative_to(ROOT))
)
def test_Should_ShowTheSamePrompt_When_InstallWithAnAgentIsOffered(path):
    text = path.read_text(encoding="utf-8")
    assert PROMPT in text
    if path.suffix == ".html":
        assert "docs/install-with-an-agent/" in text


def test_Should_NotMatchTheAgentsOwnShell_When_PkillStopsTheReceiver():
    """`pkill -f 'herald dev sink'` also matches a wrapper shell whose command line holds that
    text, so an agent killed its own shell (#178); `[h]erald` matches only the receiver."""
    patterns = re.findall(r"pkill -f '([^']+)'", RUNBOOK.read_text(encoding="utf-8"))
    assert patterns and all(re.fullmatch(r"\[\w\]\w*.*", p) for p in patterns), patterns
    assert all(re.search(p, "uv run herald dev sink --port 8787") for p in patterns)
    assert not any(re.search(p, f"bash -c \"pkill -f '{p}'\"") for p in patterns)


def test_Should_TurnTheWebhookOff_When_TheTestReceiverIsStopped():
    """A stopped test receiver with the webhook channel still on makes every later run
    `partial` with a failed delivery, and cron hides it (#178)."""
    text = RUNBOOK.read_text(encoding="utf-8")
    stopped_at = text[: text.rindex("docker rm -f herald-sink")].count("\n")
    later = [t for t in MD.parse(text) if t.type == "fence" and t.map[0] > stopped_at]
    channels = [
        parse_args(argv)
        for block in later
        for line in block.content.splitlines()
        for _, argv in herald_calls(line)
        if argv[:3] == ["config", "set", "channels"]
    ]
    assert channels and all("webhook" not in a.values for a in channels)


def test_Should_NameTheLauncher_When_HeraldSuggestsACommand():
    """Both launchers tell Herald it is called as `./herald`, so `init`'s hints match (#178)."""
    text = RUNBOOK.read_text(encoding="utf-8").replace("\\\n", " ")
    docker = next(line for line in text.splitlines() if line.startswith("exec docker run"))
    assert "-e HERALD_COMMAND=./herald" in docker
    uv_launcher = text.split("# Runs Herald from this clone with uv.", 1)[1].split("EOF", 1)[0]
    assert "export HERALD_COMMAND=./herald" in uv_launcher


def test_Should_ReachTheTestReceiverByName_When_TheDockerPathSendsToIt():
    """Behind a host firewall (ufw dropping inbound), a container can't reach the host's bridge
    gateway, so the sample send timed out (#194). Herald and the receiver share a Docker network
    and Herald addresses the receiver by its container name."""
    text = RUNBOOK.read_text(encoding="utf-8").replace("\\\n", " ")
    lines = shell_lines(RUNBOOK)
    assert "docker network create herald-test" in lines
    sink = next(line for line in lines if "--name herald-sink" in line)
    assert "--network herald-test" in sink
    assert "http://herald-sink:8787/" in text
    launcher = next(line for line in text.splitlines() if line.startswith("exec docker run"))
    assert '${HERALD_DOCKER_NETWORK:+--network "$HERALD_DOCKER_NETWORK"}' in launcher
    sends = [
        parse_args(argv)
        for env, argv in documented_calls(RUNBOOK)
        if env.get("HERALD_DOCKER_NETWORK") == "herald-test"
    ]
    assert any(
        a.command == "notify" and a.action == "send" and a.channel == "webhook" for a in sends
    )
    assert "docker network rm herald-test" in text


@pytest.mark.parametrize(
    "path",
    [RUNBOOK, ROOT / "docs/channels.md", ROOT / "docs/pt-BR/channels.md"],
    ids=lambda p: str(p.relative_to(ROOT)),
)
def test_Should_NotPublishTheReceiverOnEveryInterface_When_ItRunsInDocker(path):
    """`-p 8787:8787` binds 0.0.0.0 and Docker's published ports bypass ufw, so the receiver, which
    has no authentication and writes files, was open to the internet (#194)."""
    sinks = [line for line in shell_lines(path) if "dev sink" in line and "docker run" in line]
    assert sinks
    for line in sinks:
        published = re.findall(r"(?:-p|--publish)[ =](\S+)", line)
        assert all(p.startswith("127.0.0.1:") for p in published), line


def test_Should_TreatCUtf8LikeC_When_TheLocaleGivesNoLanguage():
    """Ubuntu servers report `C.UTF-8`, which the rule left out (#194)."""
    rule = next(
        line for line in RUNBOOK.read_text(encoding="utf-8").split("\n- ") if "locale" in line
    )
    for value in ("`C`", "`C.UTF-8`", "`POSIX`"):
        assert value in rule


FAKE_CRONTAB = """#!/bin/sh
case "$1" in
  -l) [ -f "$CRONTAB_FILE" ] || { echo "no crontab for test" >&2; exit 1; }; cat "$CRONTAB_FILE" ;;
  -r) [ -f "$CRONTAB_FILE" ] || { echo "no crontab for test" >&2; exit 1; }; rm "$CRONTAB_FILE" ;;
  -) cat > "$CRONTAB_FILE.new"; mv "$CRONTAB_FILE.new" "$CRONTAB_FILE" ;;  # as cron: no partial file
esac
"""


def uninstall_crontab_lines() -> list[str]:
    text = RUNBOOK.read_text(encoding="utf-8")
    section = text.split("## Uninstalling", 1)[1].split("\n## ", 1)[0]
    return [line for line in shell_lines_of(section) if "crontab" in line]


def shell_lines_of(text: str) -> list[str]:
    return [
        line
        for tok in MD.parse(text)
        if tok.type == "fence" and tok.info.strip() in SHELL
        for line in tok.content.splitlines()
    ]


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (None, None),
        ([], None),
        (["0 3 * * * backup"], ["0 3 * * * backup"]),
    ],
    ids=["no-crontab", "only-herald", "other-lines"],
)
def test_Should_LeaveNoEmptyCrontab_When_HeraldIsUninstalled(tmp_path, before, after):
    """Uninstalling turned "no crontab" into an empty crontab (#194)."""
    fake = tmp_path / "bin" / "crontab"
    fake.parent.mkdir()
    fake.write_text(FAKE_CRONTAB, encoding="utf-8")
    fake.chmod(0o755)
    table = tmp_path / "crontab.txt"
    if before is not None:
        (entry,) = cron_entries()
        table.write_text("\n".join([*before, entry]) + "\n", encoding="utf-8")
    env = {**os.environ, "PATH": f"{fake.parent}:{os.environ['PATH']}", "CRONTAB_FILE": str(table)}
    lines = uninstall_crontab_lines()
    assert lines
    for line in lines:
        subprocess.run(["sh", "-c", line], env=env, check=True, capture_output=True)
    if after is None:
        assert not table.exists()
    else:
        assert table.read_text(encoding="utf-8").splitlines() == after


def test_Should_CapTheEmbeddingThreads_When_TheMachineIsShared():
    """Four ranking threads on a 6-CPU host that also ran a production job took the load to 25
    (#194): the agent asks, and halves the threads Herald would use."""
    assert "nproc" in shell_lines(RUNBOOK)
    text = RUNBOOK.read_text(encoding="utf-8")
    shared = " ".join(text.split("**Shared machine.**", 1)[1].split("\n\n", 1)[0].split())
    assert "Ask whether this machine also runs other work" in shared
    assert '`"threads"`' in shared and "`embeddings`" in shared and "halve" in shared
    assert "`2` with 4 CPUs or more" in shared  # below the default cap of 4 (#205)
    assert text.index("**Shared machine.**") < text.index(
        "HERALD_AI_PROVIDER=none ./herald --dry-run"
    )


def test_Should_FitInOneRead_When_AnAgentFetchesTheRunbook():
    """At 33 KB it was cut in the agent's terminal (#205); 30,000 characters is a common limit."""
    text = RUNBOOK.read_text(encoding="utf-8")
    assert len(text.encode()) < 30_000
    intro = text.split("\n## ", 1)[0]
    assert "-o ~/herald-install.md" in intro and "in parts" in intro


def test_Should_PointAtChannelSections_When_TheTableNamesAGuide():
    text = RUNBOOK.read_text(encoding="utf-8")
    anchors = re.findall(r"\| `#([\w-]+)` \|$", text, re.M)
    page = (SITE / "docs/channels/index.html").read_text(encoding="utf-8")
    assert len(anchors) == 10
    assert not [a for a in anchors if f'id="{a}"' not in page]


def test_Should_FindOutAboutCronFirst_When_TheMachineIsChecked():
    """A machine without `crontab` was only noticed at the scheduling step (#205)."""
    text = RUNBOOK.read_text(encoding="utf-8")
    check = text.split("## 1. ", 1)[1].split("\n## ", 1)[0]
    lines = shell_lines_of(check)
    assert any("command -v" in line and "crontab" in line for line in lines)
    assert any("/proc/[0-9]*/comm" in line for line in lines)  # the daemon, without procps
    assert "`apt install cron`" in check and "GitHub Actions" in " ".join(check.split())
    assert not any("sudo" in line for line in shell_lines(RUNBOOK))
    uninstall = " ".join(text.split("## Uninstalling", 1)[1].split())
    assert "`crontab` lines when `command -v crontab` prints nothing" in uninstall
