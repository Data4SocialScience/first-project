"""One-prompt session around the existing ``vp`` commands.

The driver fills a brief, asks the person to accept the cap and their name, then
shells out to ``vp run`` / ``vp resume`` / ``vp approvals show`` / ``vp approve``.
It never writes a spend file before that acceptance. Approval 1 and Approval 2
still require a separate yes after the script or the preview is on screen.

The one exception, the owner's decision of 28 December: a test video. Its
owner profile says ``test_run: true``, the owner has approved one total amount
for test videos in advance (``vp spend test-budget``) or said "run the test" in
a lead's chat, which that command writes down as such, or the coordinator has
approved this one run under the owner's rule of 1 January, and then the session
asks nothing at all and passes ``--auto-approve``. Such a video is marked as a
test and can never be published. The pipeline and the shared spend record check
that again, so the flag by itself decides nothing.
"""

from __future__ import annotations

import html
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
from collections.abc import Mapping
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from itertools import takewhile
from pathlib import Path
from typing import Any, Protocol, TextIO

import yaml

from vp.going_on import resume_with_patience
from vp.ledger.shared import SMALLEST_PERSON_MINOR

_YES = frozenset({"yes", "y"})
_NO = frozenset({"", "no", "n", "stop"})
_SPEND_TTL = timedelta(hours=3)
_PLACEHOLDER_NAMES = frozenset(
    {"", "cli:auto", "auto", "wrapper", "driver", "session-driver", "the wrapper", "your name"}
)
_LANGUAGE = re.compile(r"\b(urdu|english)\b", re.IGNORECASE)
_DURATION = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:seconds|second|secs|sec|s)\b", re.IGNORECASE)
_FORMAT = re.compile(r"\b(shorts|long[\s_-]?form)\b", re.IGNORECASE)
_PROFILE = re.compile(r"\bprofile\s+([a-z0-9_]+)\b", re.IGNORECASE)
_ALLOWED_PROFILES = frozenset(
    {
        "offline_fake",
        "offline_lipsync_rehearsal",
        "openai_elevenlabs_pixabay",
        "ollama_cloud_elevenlabs_pixabay",
        "ollama_cloud_elevenlabs_pixabay_lipsync",
    }
)
_AUDIENCE = re.compile(r"\baudience\s+([^,.$]{1,60})", re.IGNORECASE)
_APPROVER = re.compile(r"\b(?:approver|i am)\s+([A-Za-z][\w.' -]{0,40})", re.IGNORECASE)
_PRESENTER = re.compile(r"\bpresenter\s+(off|footage|photo)\b", re.IGNORECASE)
_PRESENTER_CHOICES = frozenset({"off", "footage", "photo"})
# `_brief_yaml` cannot hand over the person's video or photo yet. Remove this refusal
# only together with the change that connects the presenter to this session.
_PRESENTER_NOT_CONNECTED = (
    "A presenter (footage or photo) is not connected to the one-prompt start yet. The video "
    "would be made without the person, so it was not started. Use presenter off, in the "
    "prompt or in the owner profile. If these words belong to the topic itself, start the "
    "prompt with: presenter off |"
)
_SCRIPT_STYLE = re.compile(r"\b(news|explainer|marketing)\b", re.IGNORECASE)
_SPEAKING_STYLE = re.compile(r"\b(teacher|friend)\b", re.IGNORECASE)
_DOLLARS = re.compile(r"\$(\d+(?:\.\d{1,2})?)")
_CENTS = re.compile(r"\b(\d+)\s*cents\b", re.IGNORECASE)
_JOB_ID = re.compile(r"Job ID:\s*(\S+)")
_GATE = re.compile(r"vp approve \S+ (approval[12])")
# The smallest job the presenter step can send: about twelve seconds of the
# person, which counts 75 cents. Presenter lead measured it with the real engine.
# Below this a run would pay for the script and the voice and then be refused at
# the person, so it is better not to start at all.
_PRESENTER_SMALLEST_JOB_MINOR = SMALLEST_PERSON_MINOR
_OWNER_MEDIA_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov"})
_MAX_OWNER_MEDIA_FILES = 40


class AnswerSource(Protocol):
    def ask(self, prompt: str) -> str:
        """Return the person's reply. Empty means they did not answer."""


class CommandRunner(Protocol):
    def __call__(self, argv: list[str], env: Mapping[str, str]) -> CommandResult:
        """Run one ``vp`` invocation. ``argv`` starts with the subcommand."""


@dataclass(frozen=True)
class CommandResult:
    returncode: int
    stdout: str
    stderr: str


@dataclass
class SessionResult:
    status: str
    message: str
    job_id: str = ""
    master_path: str = ""
    commands: list[list[str]] = field(default_factory=list)
    spend_path: str = ""
    correction: str = ""
    # For the page a person reads afterwards (`vp.going_on`): what the report warns of, and
    # everything `vp` printed when it stopped.
    warnings: list[str] = field(default_factory=list)
    stopped: str = ""


@dataclass
class _Resolved:
    topic: str
    language: str
    format: str
    duration_s: float
    stack_profile: str
    style: str
    script_style: str
    audience_region: str
    presenter: str
    cap_minor: int | None
    approver: str
    offline: bool = False
    # Who speaks, and with which settings: the owner profile's `lipsync` block.
    # Never from the sentence -- a presenter's name and a settings file are not
    # things to type into a topic line by accident.
    lipsync_settings: str = ""
    lipsync_presenter: str = ""
    # Of the run's cap, what the speaking person may use. The owner's own
    # figure: from the amount they approved for test videos, or typed by them
    # for a real one. Never worked out here.
    presenter_minor: int = 0
    # The owner's "run the test" when it came from the chat. Read from the spend
    # record only, never from the sentence or the settings file.
    chat_yes: Mapping[str, str] | None = None
    # The coordinator's approval instead, from the same record. Never both.
    coordinator_yes: Mapping[str, str] | None = None
    # A test video: it runs through without waiting at approval 1 and 2, against
    # the one total amount the owner approved beforehand. Never publishable.
    test_run: bool = False
    # How the voice speaks (teacher, friend): from the owner profile. Empty: the brief decides.
    speaking_style: str = ""
    # A 16:9 video can also be cut as a vertical version for Shorts and Reels.
    # Off unless the owner profile asks for it, so no run changes by itself.
    vertical_extra: bool = False
    # Only the gitignored owner profile can make this "owner"; never a prompt.
    approver_is_owner: bool = False
    sentence_overrides: tuple[str, ...] = ()
    offer_facts: tuple[str, ...] = ()
    cta: str = ""
    owner_stock_dir: str = ""
    owner_stock_rights_confirmed_by: str = ""
    owner_media_checked: bool = False


class ScriptedAnswers:
    """Replies in order. An exhausted list answers with an empty string."""

    def __init__(self, replies: list[str]) -> None:
        self._replies = list(replies)

    def ask(self, prompt: str) -> str:
        _ = prompt
        if not self._replies:
            return ""
        return self._replies.pop(0)


class InjectedAnswersError(RuntimeError):
    """Scripted answers must not launch the real vp process."""


class StdinAnswers:
    def ask(self, prompt: str) -> str:
        print(prompt, file=sys.stdout, flush=True)
        line = sys.stdin.readline()
        if not line:
            return ""
        return line.strip()


_PROGRESS_LINE = re.compile(
    r"^[A-Za-z][\w .'-]*(?: \([^)]*\))?: (?:started|finished|failed|cached)"
    r"(?: in \d+(?:\.\d+)?s)?(?: \([^)]+\))?(?: — .*)?$"
    r"|^[A-Za-z][\w .'-]*(?: \([^)]*\))?: still running, \d+s$"
)
_PAID_ENV = (
    "VP_M1_PROVIDER",
    "VP_M1_MODEL",
    "OPENAI_API_KEY",
    "ELEVENLABS_API_KEY",
    "PIXABAY_API_KEY",
    "OLLAMA_API_KEY",
    "GEMINI_API_KEY",
    # Asked for by the Script lead, for the OpenRouter route they are building
    # (PR 82). Dropping a key that is not there yet changes nothing.
    "OPENROUTER_API_KEY",
)


def _echo_progress(line: str) -> None:
    text = line.strip()
    if (
        _PROGRESS_LINE.match(text)
        or text.startswith("Text model:")
        or text.startswith(("note:", "error:", "query:", "query (re-check):", "claim:"))
    ):
        print(text, file=sys.stderr, flush=True)


def subprocess_runner(argv: list[str], env: Mapping[str, str]) -> CommandResult:
    """Shell out to ``vp`` and print each stage line as it arrives."""
    proc = subprocess.Popen(
        [sys.executable, "-m", "vp.cli", *argv],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=dict(env),
        bufsize=1,
    )
    stdout_parts: list[str] = []
    stderr_parts: list[str] = []

    def _pump(stream: TextIO | None, parts: list[str]) -> None:
        if stream is None:
            return
        for line in stream:
            parts.append(line)
            _echo_progress(line)

    threads = (
        threading.Thread(target=_pump, args=(proc.stdout, stdout_parts)),
        threading.Thread(target=_pump, args=(proc.stderr, stderr_parts)),
    )
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return CommandResult(proc.wait(), "".join(stdout_parts), "".join(stderr_parts))


def parse_dollars(text: str) -> int | None:
    """Turn a USD amount into integer cents. Returns None when it is not a clear amount."""
    cleaned = text.strip().lower().replace(",", "")
    if cleaned.startswith("$"):
        cleaned = cleaned[1:].strip()
    for suffix in ("usd", "dollars", "dollar"):
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)].strip()
    if not re.fullmatch(r"\d+(?:\.\d{1,2})?", cleaned):
        return None
    cents = int((Decimal(cleaned) * 100).quantize(Decimal("1")))
    if cents <= 0:
        return None
    return cents


def exact_yes(reply: str) -> bool:
    """An exact yes after trimming. A longer sentence is not a yes.

    A stray quote, backtick or full stop is a typo, not a correction: it must not
    turn a yes into text that the driver appends to the topic and reruns.
    """
    return _clean_reply(reply) in _YES


def _clean_reply(reply: str) -> str:
    return reply.strip().strip("`'\".,;:!?()[]{}").strip().lower()


def gate_accepted(reply: str, prompt: str) -> bool:
    """A warning on screen needs the word yes. A clean gate also accepts y."""
    if "WARNING" in prompt:
        return _clean_reply(reply) == "yes"
    return exact_yes(reply)


def gate_choice(reply: str) -> str:
    """One key at an approval gate: yes, no, or correct (which opens text entry)."""
    cleaned = _clean_reply(reply)
    if cleaned in _YES:
        return "yes"
    if cleaned in _NO:
        return "no"
    if cleaned in {"c", "correct", "correction"}:
        return "correct"
    return "other"


def interactive_terminal(stdin: TextIO, stdout: TextIO) -> bool:
    """A piped yes is not a person at the keyboard."""
    return bool(stdin.isatty() and stdout.isatty())


_TYPED_CAP = re.compile(r"^\$(\d+\.\d{2})$")


def _cap_limit_problem(cap_minor: int, fmt: str) -> str | None:
    """A typed cap cannot exceed what config/targets.yaml lets one video spend.

    The per-video cap is never above the daily cap, so this also keeps a typed
    cap under the daily one. Raising either is an edit to config/targets.yaml.
    """
    from vp.profiles.targets import load_targets_document, resolve_targets

    try:
        targets = resolve_targets(
            load_targets_document(Path(__file__).resolve().parents[2] / "config" / "targets.yaml"),
            fmt=fmt,
        )
    except (OSError, ValueError) as exc:
        return f"Spend limits cannot be read, so no paid run starts: {exc}"
    video_cap = targets.cost_cap_long_minor if fmt == "long_form" else targets.cost_cap_short_minor
    if cap_minor > video_cap:
        return (
            f"The cap ${cap_minor / 100:.2f} is above the ${video_cap / 100:.2f} one "
            f"{'long-form video' if fmt == 'long_form' else 'Short'} may spend "
            f"(daily cap ${targets.daily_spend_cap_minor / 100:.2f}). "
            "The run was not started. Only the owner can raise the limits, in config/targets.yaml."
        )
    return None


def _spend_today_problem(cap_minor: int, fmt: str) -> str | None:
    """Show today's spend across all sessions; stop when this run cannot fit in it."""
    from vp.failures import PipelineFailure
    from vp.ledger import shared
    from vp.profiles.targets import load_targets_document, resolve_targets

    targets = resolve_targets(
        load_targets_document(Path(__file__).resolve().parents[2] / "config" / "targets.yaml"),
        fmt=fmt,
    )
    print(
        shared.status_line(targets.daily_spend_cap_minor, targets.daily_spend_warn_minor),
        flush=True,
    )
    try:
        s = shared.status(targets.daily_spend_cap_minor, targets.daily_spend_warn_minor)
    except PipelineFailure as exc:
        return f"The run was not started: {exc}"
    if s["kill_switch"]:
        return (
            f"The run was not started: the kill switch is on ({s['kill_reason']}). "
            "See `vp spend status`."
        )
    if cap_minor > s["left_minor"] and s["sprint"]:
        return (
            f"The run was not started: the cap ${cap_minor / 100:.2f} is more than the "
            f"${s['left_minor'] / 100:.2f} left in {s['period']} (all sessions). "
            "Type a smaller cap, or the owner begins a new sprint."
        )
    if cap_minor > s["left_minor"]:
        return (
            f"The run was not started: the cap ${cap_minor / 100:.2f} is more than the "
            f"${s['left_minor'] / 100:.2f} left today (UTC day, all sessions). "
            "Type a smaller cap or wait for the next UTC day."
        )
    return None


def spend_authorized(reply: str, approver: str, cap_minor: int) -> bool:
    """The person must type the cap as $2.00. A name or yes does not authorize spend."""
    del approver
    match = _TYPED_CAP.fullmatch(reply.strip())
    if match is None:
        return False
    return parse_dollars(match.group(0)) == cap_minor


def valid_approver(name: str) -> bool:
    """A person's own name: not a placeholder, and not a role such as 'owner'."""
    from vp.approvals import approver_name_problem

    return name.strip().lower() not in _PLACEHOLDER_NAMES and not approver_name_problem(name)


def _real_runner(runner: CommandRunner | None) -> bool:
    return runner is None or runner is subprocess_runner


def _unrecognized_lead(lead: str) -> str:
    """Words left in the override section after every known override is removed."""
    cleaned = lead
    for pattern in (
        _LANGUAGE,
        _DURATION,
        _FORMAT,
        _PROFILE,
        _AUDIENCE,
        _APPROVER,
        _PRESENTER,
        _SCRIPT_STYLE,
        _SPEAKING_STYLE,
    ):
        cleaned = pattern.sub(" ", cleaned)
    cleaned = re.sub(r"[,.;:/]+", " ", cleaned)
    return " ".join(cleaned.split())


def load_owner_profile(path: Path) -> dict[str, object]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"owner profile {path} must be a YAML mapping")
    return data


def run_once(
    prompt: str,
    *,
    profile_path: Path,
    work_dir: Path,
    answers: AnswerSource,
    runner: CommandRunner | None = None,
    env: Mapping[str, str] | None = None,
    cap_minor: int | None = None,
    media_dir: Path | None = None,
) -> SessionResult:
    """Drive one session. Missing cap or a missing yes stops before the next paid step."""
    # The terminal rule is checked once the brief is read, because a test video
    # is asked nothing at all: the owner's yes for it is the amount they
    # approved in their own terminal with `vp spend test-budget`, and there is
    # no answer here for a pipe to fake. Everything else still needs a person.
    typed_here = isinstance(answers, StdinAnswers)
    media_path = Path(media_dir).resolve() if media_dir is not None else None
    if "artifacts" in work_dir.parts or "artifacts" in profile_path.parts:
        return SessionResult("failed", "Refusing to use a path inside artifacts/.")
    if media_path is not None and "artifacts" in media_path.parts:
        return SessionResult("failed", "Refusing to use a path inside artifacts/.")
    try:
        profile = load_owner_profile(profile_path)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        return SessionResult("failed", f"Owner profile cannot be read: {exc}")

    resolved, error = _resolve(prompt, profile)
    if resolved is None:
        return SessionResult("failed", error or "The prompt could not be read.")
    if cap_minor is not None:
        if cap_minor <= 0:
            return SessionResult("failed", "The cap must be a positive number of cents.")
        resolved.cap_minor = cap_minor
    rejected = _profile_problem(resolved.stack_profile)
    if rejected:
        return SessionResult("stopped", rejected)
    if _presenter_would_be_lost(resolved, prompt):
        return SessionResult("stopped", _PRESENTER_NOT_CONNECTED)
    if not isinstance(answers, StdinAnswers) and _real_runner(runner):
        if resolved.offline:
            raise InjectedAnswersError("Scripted answers cannot run the real vp command.")
        raise InjectedAnswersError(
            "Scripted answers cannot start a paid run with the real vp command."
        )

    unattended = resolved.test_run and not resolved.offline
    if typed_here and not unattended and not interactive_terminal(sys.stdin, sys.stdout):
        return SessionResult(
            "stopped",
            "This session only accepts answers typed in a terminal. A pipe is not a yes.",
        )

    if unattended:
        # The owner approved one total amount for test videos in advance. The
        # record says whether it is still good and how much is left; what is
        # left is this run's cap, so one test video can never spend more than
        # the owner allowed for all of them together.
        from vp.ledger import shared

        problem = shared.test_run_problem("")
        if problem:
            return SessionResult("need_cap", f"No test video was started: {problem}")
        budget = shared.test_budget()
        assert budget is not None  # test_run_problem would have said so
        resolved.cap_minor = min(resolved.cap_minor or budget["left_minor"], budget["left_minor"])
        resolved.approver = str(budget["approved_by"])
        resolved.chat_yes = budget["chat"]
        resolved.coordinator_yes = _message(budget["coordinator"])
        # What is LEFT of the owner's one figure for the speaking person, not
        # the figure itself: they approved it once, for all the test videos
        # together, so an earlier video's lips job lowers what this one may use.
        resolved.presenter_minor = int(budget.get("presenter_left_minor") or 0)
        if resolved.presenter != "off" and resolved.presenter_minor < _PRESENTER_SMALLEST_JOB_MINOR:
            # The presenter's step refuses to send without enough for its
            # smallest job, and only the owner may set or raise the figure.
            # Better to say so now than after the script and the voice are paid
            # for, which is what a few cents left would really mean.
            approved = int(budget.get("presenter_minor") or 0)
            how = "`vp spend test-budget --amount <dollars> --presenter <dollars>`"
            if not approved:
                who = "the coordinator" if resolved.coordinator_yes else "the owner"
                return SessionResult(
                    "need_cap",
                    f"No test video was started: the amount {who} approved says nothing "
                    f"about the speaking person. Only the owner sets it, with {how}.",
                )
            left = resolved.presenter_minor
            used = "all" if not left else f"${(approved - left) / 100:.2f}"
            return SessionResult(
                "need_cap",
                f"No test video was started: the earlier test videos have used {used} of "
                f"the ${approved / 100:.2f} the owner approved for the speaking person, "
                f"and ${left / 100:.2f} is too little for even the shortest appearance "
                f"(about ${_PRESENTER_SMALLEST_JOB_MINOR / 100:.2f}). Starting would pay "
                f"for the script and the voice and then stop at the person. Only the "
                f"owner can approve more, with {how}.",
            )

    if not resolved.offline and resolved.cap_minor is None:
        amount = parse_dollars(answers.ask("Spend cap in USD (for example 2.00)?"))
        if amount is None:
            return SessionResult(
                "need_cap",
                "No spend cap was given. The run was not started.",
            )
        resolved.cap_minor = amount

    if not resolved.offline and resolved.cap_minor is not None:
        limit_problem = _cap_limit_problem(resolved.cap_minor, resolved.format)
        if limit_problem:
            return SessionResult("stopped", limit_problem)
        spend_problem = _spend_today_problem(resolved.cap_minor, resolved.format)
        if spend_problem:
            return SessionResult("stopped", spend_problem)

    if not valid_approver(resolved.approver):
        name = answers.ask("Your name for the approval record?").strip()
        if not valid_approver(name):
            return SessionResult(
                "need_name",
                "No approver name was given. The run was not started.",
            )
        resolved.approver = name

    command_runner = runner or subprocess_runner
    base_env = dict(os.environ if env is None else env)
    calls: list[list[str]] = []
    topic = resolved.topic
    last = SessionResult("failed", "The session did not start.")
    archived_old_job = ""
    archived_report: Path | None = None

    def finish(result: SessionResult) -> SessionResult:
        if archived_report is not None:
            kept = f"Evidence report from job {archived_old_job} was kept at {archived_report}."
            result.message = f"{result.message}\n{kept}" if result.message else kept
        return result

    drop_used = False
    while True:
        for _attempt in range(2):
            last = _run_job(
                resolved,
                topic=topic,
                work_dir=work_dir,
                answers=answers,
                runner=command_runner,
                env=base_env,
                calls=calls,
                media_dir=media_path,
            )
            last.commands = list(calls)
            if not last.correction:
                break
            if _presenter_would_be_lost(resolved, last.correction):
                last.status, last.message = "stopped", _PRESENTER_NOT_CONNECTED
                last.correction = ""
                return finish(last)
            print(
                f"\n'{last.correction}' is not yes. It was added to the topic.\n"
                "The brief is shown again. Type no to stop.\n",
                file=sys.stderr,
                flush=True,
            )
            topic = f"{topic} {last.correction}".strip()
            last.correction = ""
        else:
            last.status = "stopped"
            last.message = "The corrected brief was not accepted. No further job was started."
            return finish(last)

        if last.status != "evidence_stopped" or drop_used:
            return finish(last)
        dropped = [claim for claim in _evidence_claims(work_dir) if _claim_statement(claim)]
        if not dropped:
            return finish(last)
        statements = [_claim_statement(claim) for claim in dropped]
        reply = answers.ask(
            f"Drop these {len(dropped)} claims and start a new job without them? "
            "Type yes to continue, anything else stops."
        )
        if reply.strip().lower() != "yes":
            return finish(last)
        old_job_id = last.job_id
        archived_path = work_dir / f"evidence-claims.{old_job_id}.json"
        decision_path = work_dir / f"evidence-drop.{old_job_id}.json"
        if archived_path.exists():
            last.status = "failed"
            last.message = (
                f"Refusing to overwrite existing evidence report archive {archived_path.name}."
            )
            return last
        if decision_path.exists():
            last.status = "failed"
            last.message = (
                f"Refusing to overwrite existing evidence decision record {decision_path.name}."
            )
            return last
        record = {
            "old_job_id": old_job_id,
            "dropped_claims": [
                {
                    "claim_id": claim.get("claim_id", ""),
                    "statement": claim.get("statement", ""),
                    "status": claim.get("status", ""),
                    "note": claim.get("note", ""),
                }
                for claim in dropped
            ],
            "decided_by": resolved.approver,
            "answer": reply,
            "created_at": _stamp(datetime.now(UTC)),
            "archived_report": archived_path.name,
        }
        try:
            (work_dir / "evidence-claims.json").rename(archived_path)
        except OSError as exc:
            last.status = "failed"
            last.message = f"The evidence report could not be archived: {exc}"
            return last
        try:
            with decision_path.open("x", encoding="utf-8") as handle:
                json.dump(record, handle, indent=2)
                handle.write("\n")
        except (FileExistsError, OSError) as exc:
            last.status = "failed"
            last.message = f"The evidence decision record could not be written: {exc}"
            return last
        drop_used = True
        archived_old_job = old_job_id
        archived_report = archived_path
        topic = f"{topic} Leave out these claims: {'; '.join(statements)}"


def go_on(
    work_dir: Path,
    *,
    interrupted: bool = False,
    runner: CommandRunner | None = None,
    env: Mapping[str, str] | None = None,
) -> SessionResult:
    """Continue the one stopped test video in this folder: the same job, never a new one.

    The keys, the network policy and the folder of the spend file come from the environment, as
    for `vp resume`. Nothing is asked and nothing is approved here. "refused": nothing was touched.

    `interrupted`: the computer went down in the middle, and the caller has made sure that no
    program works on this job any more. A paid request that was on its way then is still not
    repeated; the ledger sees to that.
    """
    from vp.ledger import shared

    files = sorted((work_dir / "run_approvals").glob("job_*.json"))
    database = (work_dir / "jobs.db").resolve()
    if len(files) != 1 or not database.is_file():
        return SessionResult("refused", f"{work_dir} does not hold exactly one started video.")
    spend_path, job_id = files[0], files[0].stem
    if not shared.is_test_run(job_id):
        return SessionResult("refused", f"{job_id} is not a test video; only those go on here.")
    with closing(sqlite3.connect(database)) as conn, conn:
        row = conn.execute("SELECT state FROM jobs WHERE id = ?", (job_id,)).fetchone()
        state = str(row[0]) if row else ""
        if state in ("delivered_dry_run", "publishing_blocked"):
            return SessionResult(
                "refused", f"{job_id} is finished. There is nothing to go on with."
            )
        if state == "running":
            if not interrupted:
                return SessionResult(
                    "refused",
                    f"{job_id} is still being made, or the computer went down in the middle. When "
                    "no program works on it any more, go on with --interrupted.",
                )
            conn.execute(
                "UPDATE jobs SET state = 'failed' WHERE id = ? AND state = 'running'", (job_id,)
            )
    used_env, calls = dict(os.environ if env is None else env), []  # type: ignore[var-annotated]
    audit = _AuditLog(work_dir / "session.jsonl")
    run = runner or subprocess_runner
    where = ["--db-url", f"sqlite:///{database}", "--work-dir", str(work_dir)]

    def resume() -> CommandResult:
        argv = ["resume", job_id, *where, "--auto-approve"]
        return _vp(run, calls, argv, used_env, audit, allow_auto=True)

    ended = resume_with_patience(resume, may_go_on=lambda: not _authorization_status(spend_path)[1])
    report = _report(ended.stdout)
    master = _master_path(report)
    gate = _paused_gate(ended.stdout + ended.stderr)
    if ended.returncode != 0:
        status, message = _evidence_failure(work_dir, _failure_text(ended))
        message = _with_stage_spend(work_dir, message)
    elif report.get("status") == "completed" and master:
        status, message = "delivered", master
    elif gate:
        shown = _vp(run, calls, ["approvals", "show", job_id, gate, *where], used_env, audit)
        page = _write_gate_report(work_dir, gate, shown.stdout, str(report.get("language") or ""))
        status, message = "waits", _waits_for_a_person(job_id, gate, shown, page)
    else:
        errors = report.get("errors")
        said = " ".join(map(str, errors)) if isinstance(errors, list) else ""
        status, message = "failed", said or "It ended without a film and without a reason."
    result = _with_job(job_id, spend_path, status, message, master_path=master)
    result.commands, result.warnings, result.stopped = calls, _warnings(report), ended.stderr
    return result


# Both news styles use 2-6s shots, so narration length does not decide between
# them. task16_news adds gentle zooms (punch-in); task15_news has none.
_DEFAULT_MARKETING_STYLE = "task16_news"


def _visual_style(profile: Mapping[str, object], script_style: str) -> str:
    """Marketing runs use `marketing_style`, so the news style keeps its pacing."""
    if script_style == "marketing":
        return _text(profile.get("marketing_style"), _DEFAULT_MARKETING_STYLE)
    return _text(profile.get("style"), "fast_explainer")


def _resolve(prompt: str, profile: Mapping[str, object]) -> tuple[_Resolved | None, str]:
    text = " ".join(prompt.split())
    if not text:
        return None, "The prompt is empty."
    # Overrides are only the words before " | ". The topic itself never sets the cap.
    if " | " in text:
        lead, topic = text.split(" | ", 1)
        lead = lead.strip()
        topic = " ".join(topic.split())
        leftover = _unrecognized_lead(lead)
        if leftover:
            return None, (
                f"The words before | are not a recognized override: {leftover}. "
                "Put the topic after |. No job was started."
            )
    else:
        lead, topic = "", text

    noted: list[str] = []
    language = _text(profile.get("language"), "ur")
    language_match = _LANGUAGE.search(lead)
    if language_match:
        word = language_match.group(1).lower()
        language = "ur" if word == "urdu" else "en"
        noted.append(f"language {language}")

    fmt = _text(profile.get("format"), "long_form")
    format_match = _FORMAT.search(lead)
    if format_match:
        fmt = "shorts" if format_match.group(1).lower().startswith("short") else "long_form"
        noted.append(f"format {fmt}")

    lipsync = profile.get("lipsync")
    lipsync_settings = _text(lipsync.get("settings"), "") if isinstance(lipsync, dict) else ""
    lipsync_presenter = _text(lipsync.get("presenter"), "") if isinstance(lipsync, dict) else ""

    # A test video, the owner's decision of 28 Dec: one sentence in, finished
    # file out, nobody in between. Only the owner profile can ask for it, and the
    # shared spend record still refuses it without an amount approved in advance.
    test_run = _as_bool(profile.get("test_run"))

    # A vertical cut beside the 16:9 film, for Shorts and Reels. Only the owner
    # profile asks for it -- "vertical_version: true", or "render_short: true",
    # the name the brief itself uses -- and only a 16:9 film can have one, since
    # a shorts run is vertical already.
    vertical_extra = fmt == "long_form" and (
        _as_bool(profile.get("vertical_version")) or _as_bool(profile.get("render_short"))
    )

    duration = _float(profile.get("target_duration_s"), 90.0)
    duration_match = _DURATION.search(lead)
    if duration_match:
        duration = float(duration_match.group(1))
        noted.append(f"length {duration:g}s")

    offline = (
        _as_bool(profile.get("offline"))
        or _text(profile.get("stack_profile"), "") == "offline_fake"
    )
    stack = _text(profile.get("stack_profile"), "")
    profile_match = _PROFILE.search(lead)
    if profile_match:
        stack = profile_match.group(1)
        noted.append(f"profile {stack}")
    if not stack:
        return None, "The owner profile has no stack_profile."

    audience = _text(profile.get("audience_region"), "")
    audience_match = _AUDIENCE.search(lead)
    if audience_match:
        audience = audience_match.group(1).strip()
        noted.append(f"audience {audience}")

    approver = _text(profile.get("approver"), "")
    presenter = _presenter_choice(profile.get("presenter"))
    presenter_match = _PRESENTER.search(lead)
    if presenter_match:
        presenter = presenter_match.group(1).lower()
        noted.append(f"presenter {presenter}")
    if presenter not in _PRESENTER_CHOICES:
        return None, "presenter must be off, footage, or photo."
    approver_match = _APPROVER.search(lead)
    if approver_match:
        approver = approver_match.group(1).strip()
        noted.append(f"approver {approver}")

    script_style = _text(profile.get("script_style"), "")
    style_words = [match.group(1).lower() for match in _SCRIPT_STYLE.finditer(lead)]
    if len(set(style_words)) > 1:
        return None, (
            "The words before | name more than one script style. "
            "Use news, explainer, or marketing. No job was started."
        )
    if style_words:
        script_style = style_words[0]
        noted.append(f"script style {script_style}")

    speaking_style = _text(profile.get("speaking_style"), "")
    speaking = {match.group(1).lower() for match in _SPEAKING_STYLE.finditer(lead)}
    if len(speaking) > 1:
        return None, (
            "The words before | name both teacher and friend. Use one. No job was started."
        )
    if speaking:
        speaking_style = speaking.pop()
        noted.append(f"speaking style {speaking_style}")

    cap = _optional_int(profile.get("max_budget_minor"))
    if cap is not None and cap <= 0:
        return None, "max_budget_minor in the owner profile must be a positive number of cents."

    topic, offer_facts, cta = _offer_pieces(topic)
    topic = topic.strip(" ,;:-")
    if not topic:
        return None, "The prompt has no topic after the overrides."
    if script_style == "marketing" and not offer_facts:
        return None, (
            "Marketing needs the offer after the topic, separated by ||, "
            "and a cta: line. No job was started."
        )
    if script_style == "marketing" and not cta:
        return None, "Marketing needs a cta: line after the offer facts. No job was started."
    if offer_facts and script_style != "marketing":
        return None, "Offer facts belong on a marketing sentence. No job was started."
    if topic.startswith("<") and topic.endswith(">"):
        return None, (
            "The topic is still a placeholder in angle brackets. "
            "Put the headline itself after |. No job was started."
        )

    return (
        _Resolved(
            topic=topic,
            language=language,
            format=fmt,
            duration_s=duration,
            stack_profile=stack,
            style=_visual_style(profile, script_style),
            script_style=script_style,
            speaking_style=speaking_style,
            audience_region=audience,
            presenter=presenter,
            cap_minor=cap,
            approver=approver,
            approver_is_owner=_text(profile.get("approver_role"), "") == "owner",
            offline=offline,
            test_run=test_run,
            lipsync_settings=lipsync_settings,
            lipsync_presenter=lipsync_presenter,
            vertical_extra=vertical_extra,
            sentence_overrides=tuple(noted),
            offer_facts=offer_facts,
            cta=cta,
        ),
        "",
    )


def _offer_pieces(topic: str) -> tuple[str, tuple[str, ...], str]:
    """Split `topic || fact || cta: line` into the brief fields."""
    if " || " not in topic:
        return topic, (), ""
    parts = [part.strip(" ,;:-") for part in topic.split(" || ")]
    parts = [part for part in parts if part]
    if not parts:
        return "", (), ""
    facts: list[str] = []
    cta = ""
    for part in parts[1:]:
        if part.lower().startswith("cta:"):
            cta = part.split(":", 1)[1].strip()
        else:
            facts.append(part)
    return parts[0], tuple(facts), cta


def _run_job(
    resolved: _Resolved,
    *,
    topic: str,
    work_dir: Path,
    answers: AnswerSource,
    runner: CommandRunner,
    env: dict[str, str],
    calls: list[list[str]],
    media_dir: Path | None = None,
) -> SessionResult:
    cap = resolved.cap_minor
    started_at = time.monotonic()
    audit = _AuditLog(work_dir / "session.jsonl")
    audit.event(
        "start",
        {
            "tty": isinstance(answers, StdinAnswers),
            "env_keys": sorted(env),
            "overrides": list(resolved.sentence_overrides),
        },
    )
    answers = _LoggingAnswers(answers, audit)
    entry = _entrypoint(resolved.stack_profile)
    # A test video is asked nothing and waits at no approval. `run_once` has
    # already checked with the spend record that the owner's amount allows it.
    unattended = resolved.test_run and not resolved.offline
    if resolved.offline:
        # Fixtures only. Strip paid keys so a parent shell cannot spend them.
        env["VP_NETWORK_POLICY"] = "deny"
        for key in _PAID_ENV:
            env.pop(key, None)
        entry = "offline"
    elif entry == "rehearse" and env.get("VP_NETWORK_POLICY") != "deny":
        return SessionResult(
            "failed",
            "Offline rehearsal requires VP_NETWORK_POLICY=deny. No job was started.",
        )
    elif entry == "run":
        if cap is None:
            return SessionResult("need_cap", "No spend cap was given. The run was not started.")
        # A real profile calls the text model, ElevenLabs, and Pixabay. The process default is deny.
        env["VP_NETWORK_POLICY"] = "allow_listed"
        if resolved.presenter != "off" and _presenter_is_connected(resolved):
            # A face and a voice may leave this computer only for a run that
            # really makes the speaking person, and only with the permission
            # the presenter step checks in their own folder.
            env["VP_ALLOW_OWNER_MEDIA_EGRESS"] = "1"
        # The registered profile names the text provider. This session does not pick one itself.
        text_provider, text_model = _profile_text(resolved.stack_profile)
        if text_provider:
            env["VP_M1_PROVIDER"] = text_provider
        if text_model:
            env["VP_M1_MODEL"] = text_model
    if media_dir is not None and not resolved.owner_media_checked:
        resolved.owner_media_checked = True
        owner_files = _owner_media_files(media_dir)
        if not owner_files:
            print(
                f"No supported media files found in {media_dir}. Continuing without owner media.",
                file=sys.stdout,
                flush=True,
            )
        else:
            print(
                f"Your media: {len(owner_files)} files from {media_dir}",
                file=sys.stdout,
                flush=True,
            )
            rights = answers.ask(
                "Do you own these files or have the right to use them commercially? Type yes."
            )
            if not exact_yes(rights):
                return SessionResult(
                    "stopped",
                    "The owner media rights were not confirmed. No job was started.",
                )
            resolved.owner_stock_dir = str(media_dir)
            resolved.owner_stock_rights_confirmed_by = resolved.approver
    shown_brief = _confirm_text(
        resolved,
        topic,
        cap,
        env.get("VP_NETWORK_POLICY", "deny"),
        env.get("VP_M1_PROVIDER", ""),
        env.get("VP_M1_MODEL", ""),
    )
    confirmed_with = ""
    if unattended:
        # Nothing is asked. The brief is still printed, so what ran is on the
        # screen and in the log, and the amount the owner approved is named as
        # what authorizes it.
        assert cap is not None
        print(shown_brief, file=sys.stdout, flush=True)
        print(
            f"Test video: no questions. It runs on the ${cap / 100:.2f} left of the amount "
            f"{resolved.approver} approved for test videos. It is marked as a test and can "
            "never be published.",
            file=sys.stdout,
            flush=True,
        )
        confirmed_with = _confirmed_with(resolved.chat_yes, resolved.coordinator_yes)
    else:
        confirm = answers.ask(shown_brief)
        if not exact_yes(confirm):
            return SessionResult("stopped", "The brief was not accepted. No job was started.")
        if entry == "run":
            assert cap is not None
            typed = answers.ask(
                _spend_prompt(
                    resolved,
                    cap,
                    env.get("VP_M1_PROVIDER", ""),
                    env.get("VP_M1_MODEL", ""),
                )
            )
            if not spend_authorized(typed, resolved.approver, cap):
                return SessionResult(
                    "stopped",
                    "The spend was not authorized. No job was started.",
                )
            confirmed_with = "cap"
            if resolved.presenter != "off" and _presenter_is_connected(resolved):
                # A real video that will really make the speaking person: their
                # part of the cap is the owner's figure too, so it is asked for
                # here, beside the cap itself, and never worked out from the
                # rate card. A rehearsal makes the lips on this computer and
                # pays nobody, so it is never asked.
                share = parse_dollars(
                    answers.ask(
                        "Of that cap, how much may the speaking person use? "
                        f"Type a USD amount, at most ${cap / 100:.2f}. "
                        "A 60-second video needs about $1.20, a 150-second one "
                        "about $1.50; too small a figure is refused only after the "
                        "voice is paid for, because only then are the seconds known."
                    )
                )
                if share is None or share <= 0 or share > cap:
                    return SessionResult(
                        "need_cap",
                        "The speaking person's part of the cap was not given as a clear "
                        "amount inside the cap. No job was started.",
                    )
                if share < _PRESENTER_SMALLEST_JOB_MINOR:
                    return SessionResult(
                        "need_cap",
                        f"${share / 100:.2f} is too little for even the shortest "
                        f"appearance (about ${_PRESENTER_SMALLEST_JOB_MINOR / 100:.2f}): "
                        "the run would pay for the script and the voice and then stop at "
                        "the person. No job was started.",
                    )
                resolved.presenter_minor = share

    work_dir.mkdir(parents=True, exist_ok=True)
    print(f"Work folder: {work_dir.resolve()}", file=sys.stderr, flush=True)
    approvals = work_dir / "run_approvals"
    if not resolved.offline:
        approvals.mkdir(parents=True, exist_ok=True)
        if "artifacts" in approvals.parts:
            return SessionResult("failed", "Refusing to write a spend file inside artifacts/.")
        env["VP_RUN_APPROVALS_DIR"] = str(approvals)
    db_url = "sqlite:///" + str((work_dir / "jobs.db").resolve())
    brief_path = work_dir / "brief.yaml"
    brief_path.write_text(_brief_yaml(resolved, topic), encoding="utf-8")

    if resolved.offline:
        create_argv = [
            "demo",
            "offline-e2e",
            "--topic",
            topic,
            "--language",
            resolved.language,
            "--format",
            resolved.format,
            "--duration",
            str(int(resolved.duration_s)),
            "--style",
            resolved.style,
            "--db-url",
            db_url,
            "--work-dir",
            str(work_dir),
        ]
        if resolved.format != "shorts":
            create_argv.append("--no-shorts")
    else:
        create_argv = [
            "run" if entry == "run" else "rehearse",
            str(brief_path),
            "--db-url",
            db_url,
            "--work-dir",
            str(work_dir),
        ]
        # Never --auto-approve here, also not for a test video: with it `vp run`
        # goes straight on to the first paid call, before this session knows the
        # job's id and can write its spend file. `vp resume` below carries it.
    created = _vp(runner, calls, create_argv, env, audit)
    if created.returncode != 0:
        return SessionResult("failed", _with_stage_spend(work_dir, _failure_text(created)))
    job_match = _JOB_ID.search(created.stdout)
    if job_match is None:
        return SessionResult("failed", "vp did not report a job id. No spend file was written.")
    job_id = job_match.group(1)
    if entry != "run":
        spend_path = work_dir / "offline.txt"
    else:
        assert cap is not None
        spend_path = _write_spend_file(
            approvals / f"{job_id}.json",
            provider=resolved.stack_profile,
            cap_minor=cap,
            purpose=f"Video run: {topic[:50]}",
            approved_by=resolved.approver,
            text_provider=env.get("VP_M1_PROVIDER", ""),
            text_model=env.get("VP_M1_MODEL", ""),
            confirmed_with=confirmed_with,
            chat=resolved.chat_yes,
            coordinator=resolved.coordinator_yes,
            presenter_minor=min(resolved.presenter_minor, cap),
            expires_at=_test_budget_expiry() if unattended else "",
        )

    needs_presenter = _needs_presenter(resolved)
    retry_edit = False
    picture_retries = 0
    while True:
        spend_note, spend_error = _authorization_status(spend_path)
        if spend_error:
            return _with_job(
                job_id, spend_path, "stopped", _with_stage_spend(work_dir, spend_error)
            )
        resume_argv = ["resume", job_id, "--db-url", db_url, "--work-dir", str(work_dir)]
        if unattended:
            resume_argv.append("--auto-approve")
        if retry_edit:
            resume_argv.append("--retry-edit")
            retry_edit = False

        def resume(argv: list[str] = resume_argv) -> CommandResult:
            return _vp(runner, calls, argv, env, audit, allow_auto=unattended)

        if unattended:
            # Nobody is there to start it again after a busy minute of a service.
            resumed = resume_with_patience(
                resume, may_go_on=lambda: not _authorization_status(spend_path)[1]
            )
        else:
            resumed = resume()
        if resumed.returncode != 0:
            status, message = _evidence_failure(work_dir, _failure_text(resumed))
            failed = _with_job(job_id, spend_path, status, _with_stage_spend(work_dir, message))
            failed.stopped = resumed.stderr
            return failed
        combined = resumed.stdout + resumed.stderr
        if "CAPACITY_UNAVAILABLE" in combined:
            return _with_job(
                job_id,
                spend_path,
                "capacity_unavailable",
                _with_stage_spend(
                    work_dir,
                    "No GPU was free. This attempt stops. A second paid job was not submitted.",
                ),
            )
        report = _report(resumed.stdout)
        master = _master_path(report)
        if report.get("status") == "completed" and master:
            closing = _closing(
                resolved,
                job_id,
                master,
                work_dir,
                cap,
                time.monotonic() - started_at,
            )
            done = _with_job(job_id, spend_path, "delivered", closing, master_path=master)
            done.warnings = _warnings(report)
            return done
        gate = _paused_gate(combined)
        if gate is None:
            return _with_job(
                job_id,
                spend_path,
                "failed",
                "The pipeline stopped without a gate or a master file.",
            )
        shown = _vp(
            runner,
            calls,
            ["approvals", "show", job_id, gate, "--db-url", db_url, "--work-dir", str(work_dir)],
            env,
            audit,
        )
        report_path = _write_gate_report(work_dir, gate, shown.stdout, resolved.language)
        if unattended:
            # Nobody sits at the keyboard, and a key pressed here would count under the name on
            # the owner's amount. So the session ends, and the decision is taken outside of it.
            return _with_job(
                job_id, spend_path, "waits", _waits_for_a_person(job_id, gate, shown, report_path)
            )
        summary = _gate_summary(
            gate, job_id, shown.stdout, report_path, resolved, cap, spend_note, work_dir
        )
        reply = answers.ask(summary)
        lowered = _clean_reply(reply)
        if gate == "approval2" and "change the pictures" in lowered:
            picture_retries += 1
            if picture_retries > 3:
                return _with_job(
                    job_id,
                    spend_path,
                    "stopped",
                    "The picture change was not accepted again.",
                )
            retry_edit = True
            continue
        if not gate_accepted(reply, summary):
            if "WARNING" in summary and lowered == "y":
                return _with_job(
                    job_id,
                    spend_path,
                    "stopped",
                    "A warning is on screen. Type the word yes to accept it. "
                    "The pipeline was not continued.",
                )
            if gate == "approval1" and gate_choice(reply) == "correct":
                correction = answers.ask("What should change?").strip()
                if correction:
                    result = _with_job(
                        job_id,
                        spend_path,
                        "stopped",
                        "Approval 1 was not granted. A new brief can be confirmed next.",
                    )
                    result.correction = correction
                    return result
            return _with_job(
                job_id,
                spend_path,
                "stopped",
                f"{gate} was not accepted. The pipeline was not continued.",
            )
        if runner is subprocess_runner:
            print(
                _approval_line(gate, resolved.approver, shown.stdout)
                + (
                    " as the OWNER"
                    if resolved.approver_is_owner
                    else " as a DEVELOPER TEST (this job can never be published)"
                ),
                file=sys.stdout,
                flush=True,
            )
        approve_argv = [
            "approve",
            job_id,
            gate,
            "--by",
            resolved.approver,
            "--db-url",
            db_url,
            "--notes",
            "accepted in this session",
        ]
        if resolved.approver_is_owner:
            approve_argv.append("--as-owner")
        seen = _seen_hash(shown.stdout)
        if seen:
            approve_argv.extend(["--seen-hash", seen])
        approved = _vp(runner, calls, approve_argv, env)
        if approved.returncode != 0:
            return _with_job(job_id, spend_path, "failed", _failure_text(approved))
        if gate == "approval1" and needs_presenter:
            accepted = answers.ask(
                "Accept the presenter still for this job before any face render? yes/no"
            )
            if not exact_yes(accepted):
                return _with_job(
                    job_id,
                    spend_path,
                    "need_presenter",
                    "The presenter was not accepted. The face render was not started.",
                )


def _vp(
    runner: CommandRunner,
    calls: list[list[str]],
    argv: list[str],
    env: Mapping[str, str],
    audit: _AuditLog | None = None,
    *,
    allow_auto: bool = False,
) -> CommandResult:
    # Only a test video may carry --auto-approve, and only the two calls that
    # start and continue such a run pass `allow_auto`. Every other call in this
    # file still refuses it outright, and the pipeline refuses it again for any
    # job that is not written into the spend record as a test video.
    if "--auto-approve" in argv and not allow_auto:
        raise RuntimeError("session driver refuses --auto-approve")
    calls.append(list(argv))
    if runner is subprocess_runner:
        note = {
            "run": "Creating the job",
            "rehearse": "Creating the rehearsal",
            "demo": "Creating the offline job. No API calls.",
        }.get(argv[0], "")
        if note:
            print(note, file=sys.stderr, flush=True)
    result = runner(argv, env)
    if audit is not None:
        audit.event(
            "command",
            {"argv": argv, "exit_code": result.returncode, "env_keys": sorted(env)},
        )
    return result


def _test_budget_expiry() -> str:
    """When the owner's approved amount for test videos runs out, as a stamp."""
    from vp.ledger import shared

    state = shared.test_budget()
    if state is None:
        return ""
    try:
        when = datetime.fromisoformat(str(state["expires_at"]))
    except ValueError:
        return ""
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return _stamp(when)


def _message(yes: Mapping[str, Any] | None) -> dict[str, str] | None:
    """What was written, when, and who wrote it down: what a spend file keeps of an approval."""
    return {key: yes[key] for key in ("words", "said_at", "recorded_by")} if yes else None


def _confirmed_with(chat: object, coordinator: object) -> str:
    """How the amount was given: typed by the owner, from the chat, or by the coordinator."""
    if coordinator:
        return "test-budget-coordinator"
    return "test-budget-chat" if chat else "test-budget"


def _write_spend_file(
    path: Path,
    *,
    provider: str,
    cap_minor: int,
    purpose: str,
    approved_by: str,
    text_provider: str,
    text_model: str,
    confirmed_with: str,
    presenter_minor: int = 0,
    expires_at: str = "",
    chat: Mapping[str, str] | None = None,
    coordinator: Mapping[str, str] | None = None,
) -> Path:
    """The run's own spend file. `expires_at` overrides the usual three hours.

    A test video gets the expiry of the amount the owner approved, because the
    presenter's step can start an hour or more into a run and must not be
    refused by a clock that has nothing to do with the money.
    """
    if not valid_approver(approved_by):
        raise RuntimeError("refusing to write a spend file without the person's name")
    if presenter_minor > cap_minor:
        raise RuntimeError("the speaking person's part cannot be more than the whole cap")
    now = datetime.now(UTC)
    payload = {
        "provider": provider,
        "max_budget_minor": cap_minor,
        "currency": "USD",
        "purpose": purpose,
        "approved_by": approved_by,
        "text_provider": text_provider,
        "text_model": text_model,
        "confirmed_with": confirmed_with,
        # A yes from the chat and one of the coordinator were not typed in a terminal.
        "tty": chat is None and coordinator is None,
        "created_at": _stamp(now),
        "expires_at": expires_at or _stamp(now + _SPEND_TTL),
        "consumed": False,
    }
    if chat is not None:
        payload["owner_message"] = dict(chat)
    if coordinator is not None:
        payload["coordinator_message"] = dict(coordinator)
    if presenter_minor:
        # The presenter step refuses to send without this figure (see
        # docs/PRESENTER_JOBS.md, "Inside vp run").
        payload["presenter_max_minor"] = presenter_minor
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def renew_test_spend_file(folder: Path, job_id: str) -> str:
    """Let a stopped test video go on with an amount the owner approved after its start.

    The spend file keeps the limit and the end time of the moment the job began, so a
    stopped job could never use a later yes. This reads that yes from the shared spend
    record, which only the approval command writes, and never adds anything of its own:
    what the job has spent stays counted, the new limit is that plus what is left of the
    amount, and the earlier limits are kept in the file. The record itself still refuses
    every call beyond the owner's total, the video's own limit and the day's.

    Returns a line for the screen, or "" when nothing was changed: no newer amount, not
    a test video, a finished file, or a file this code cannot read for certain.
    """
    from vp.ledger import shared

    path = folder / f"{job_id}.json"
    budget = shared.test_budget()
    if budget is None or shared.test_run_problem(job_id):
        return ""
    if not path.is_file() or not shared.is_test_run(job_id):
        return ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        known = _moment(data.get("amount_approved_at") or data["created_at"])
        approved, until = _moment(budget["approved_at"]), _moment(budget["expires_at"])
        spent, limit = data.get("spent_minor", 0), data["max_budget_minor"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return ""
    if type(spent) is not int or type(limit) is not int or spent < 0:
        return ""
    if approved <= known or data.get("finished", False) or data.get("consumed_by_run") != job_id:
        return ""
    if not str(data.get("confirmed_with", "")).startswith("test-budget"):
        return ""
    person: dict[str, int] = {}
    if data.get("presenter_max_minor"):
        # The person's part is a figure of its own, so the newer yes has to name one too.
        # What this video has counted for the person stays counted, like the rest. When the
        # lips are paid already, a yes without a person's part lets the rest go on, no more.
        jobs = data.get("presenter_jobs") or {}
        if not isinstance(jobs, dict) or any(type(v) is not int or v <= 0 for v in jobs.values()):
            return ""
        left = min(budget["presenter_left_minor"], budget["left_minor"])
        if not jobs and not left:
            return (
                "A newer amount for test videos is approved, but it has nothing for the speaking "
                "person of this video. It goes on with the limit it started with."
            )
        person = {"presenter_max_minor": sum(jobs.values()) + left}
    chat, coordinator = budget["chat"], _message(budget["coordinator"])
    fields = ["max_budget_minor", "approved_by", "confirmed_with", "created_at", "expires_at"]
    fields += ["amount_approved_at", "owner_message", "coordinator_message", "presenter_max_minor"]
    data.setdefault("earlier_limits", []).append({k: data[k] for k in fields if k in data})
    data.pop("owner_message", None)
    data.pop("coordinator_message", None)
    data |= {
        "max_budget_minor": spent + budget["left_minor"],
        "approved_by": budget["approved_by"],
        "confirmed_with": _confirmed_with(chat, coordinator),
        "tty": chat is None and coordinator is None,
        "expires_at": _stamp(until),
        "amount_approved_at": _stamp(approved),
        **person,
    }
    if chat:
        data["owner_message"] = dict(chat)
    if coordinator:
        data["coordinator_message"] = coordinator
    new = path.with_suffix(".new")
    new.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    new.replace(path)  # whole or not at all: a half-written limit would stop the job for good
    return (
        f"A newer amount for test videos is approved by {budget['approved_by']}. This video has "
        f"used ${spent / 100:.2f} and may now use up to ${data['max_budget_minor'] / 100:.2f} in all."
    )


def _moment(text: object) -> datetime:
    when = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def _brief_yaml(resolved: _Resolved, topic: str) -> str:
    data: dict[str, object] = {
        "topic": topic,
        "language": resolved.language,
        "format": resolved.format,
        "target_duration_s": resolved.duration_s,
        "profile": "offline_fake" if resolved.offline else resolved.stack_profile,
        "style": resolved.style,
        "presenter": resolved.presenter,
        "strict_checks": True,
    }
    if resolved.presenter != "off" and resolved.lipsync_settings and resolved.lipsync_presenter:
        # What `vp run` needs to make the speaking person: the settings file and
        # whose face and voice it is. The permission for that person is checked
        # by the presenter step itself, from their own folder.
        data["lipsync"] = {
            "settings": resolved.lipsync_settings,
            "presenter": resolved.lipsync_presenter,
        }
    if resolved.test_run:
        # The pipeline writes the job into the shared spend record against the
        # owner's approved amount and runs it through. The refusing is done
        # there and by the record, never by this file.
        data["test_run"] = True
    if resolved.format == "long_form":
        data["render_short"] = resolved.vertical_extra
    if resolved.script_style:
        data["script_style"] = resolved.script_style
    if resolved.speaking_style:  # the brief knows the styles and refuses another word
        data["speaking_style"] = resolved.speaking_style
    if resolved.audience_region:
        data["audience_region"] = resolved.audience_region
    if resolved.offer_facts:
        data["offer_facts"] = list(resolved.offer_facts)
    if resolved.cta:
        data["cta"] = resolved.cta
    if resolved.owner_stock_dir:
        data["owner_stock_dir"] = resolved.owner_stock_dir
    if resolved.owner_stock_rights_confirmed_by:
        data["owner_stock_rights_confirmed_by"] = resolved.owner_stock_rights_confirmed_by
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def _owner_media_files(media_dir: Path) -> list[Path]:
    try:
        files = [
            path
            for path in media_dir.iterdir()
            if path.is_file() and path.suffix.lower() in _OWNER_MEDIA_EXTENSIONS
        ]
    except OSError:
        return []
    files.sort(key=lambda path: (path.name.lower(), path.name))
    return files[:_MAX_OWNER_MEDIA_FILES]


def _offer_lines(resolved: _Resolved) -> str:
    if not resolved.offer_facts and not resolved.cta:
        return ""
    lines = [f"Offer: {fact}" for fact in resolved.offer_facts]
    if resolved.cta:
        lines.append(f"Call to action: {resolved.cta}")
    return "\n".join(lines) + "\n"


def _vertical_line(resolved: _Resolved) -> str:
    """What the person is told about the vertical cut, before they accept."""
    if resolved.format != "long_form":
        return ""
    if resolved.vertical_extra:
        return "Vertical extra: yes, a 9:16 cut as well\n"
    return "Vertical extra: off\n"


def _confirm_text(
    resolved: _Resolved,
    topic: str,
    cap: int | None,
    network: str,
    text_provider: str,
    text_model: str,
) -> str:
    if resolved.offline:
        mode = "Mode: offline fixtures (no API calls)\nProfile: offline_fake\nSpend: none\n"
    else:
        assert cap is not None
        dollars = f"{cap / 100:.2f}"
        model_line = ""
        if text_provider and text_model:
            model_line = f"Text model: {text_provider} ({text_model})\n"
        mode = f"Profile: {resolved.stack_profile}\n{model_line}Cap: ${dollars} ({cap} cents)\n"
    paid = not resolved.offline and _entrypoint(resolved.stack_profile) == "run"
    if not paid or _presenter_is_connected(resolved):
        choices = "off, footage, or photo"
    else:
        choices = "off (this profile cannot make a speaking person)"
    return (
        f"Topic: {topic}\n"
        f"Language: {resolved.language}\n"
        f"Format: {resolved.format}\n"
        f"Length: {resolved.duration_s:g}s\n"
        f"{_vertical_line(resolved)}"
        f"Script style: {resolved.script_style or 'unset'}\n"
        f"Speaking style: {resolved.speaking_style or 'unset'}\n"
        f"Visual style: {resolved.style}\n"
        f"{_offer_lines(resolved)}"
        f"{mode}"
        f"Presenter: {resolved.presenter}\n"
        f"Options: {choices}\n"
        f"From your sentence: {', '.join(resolved.sentence_overrides) or 'none'}\n"
        f"Network: {network}\n"
        f"Approver: {resolved.approver}\n"
        "Start this run? yes/no"
    )


def _spend_prompt(resolved: _Resolved, cap: int, text_provider: str, text_model: str) -> str:
    voice, stock = _media_sources(resolved.stack_profile)
    model = f"{text_provider} ({text_model})" if text_provider and text_model else "not set"
    return (
        "Authorize this spend. This is separate from accepting the brief.\n"
        f"Amount: ${cap / 100:.2f} USD\n"
        f"Approver: {resolved.approver}\n"
        f"Text: {model}\n"
        f"Voice: {voice}\n"
        f"Stock: {stock}\n"
        "Expires: 3 hours after this authorization\n"
        f"From your sentence: {', '.join(resolved.sentence_overrides) or 'none'}\n"
        f"Type the cap as ${cap / 100:.2f}. A name or yes does not authorize."
    )


def _profile_document(stack_profile: str) -> dict[str, object]:
    path = Path(__file__).resolve().parents[2] / "config" / "profiles" / f"{stack_profile}.yaml"
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError:
        return {}
    return data if isinstance(data, dict) else {}


def _profile_problem(stack_profile: str) -> str:
    if stack_profile not in _ALLOWED_PROFILES:
        return f"Profile {stack_profile} is not on the one-prompt allowlist. No job was started."
    document = _profile_document(stack_profile)
    bindings = document.get("bindings")
    publishing = bindings.get("publishing") if isinstance(bindings, dict) else None
    adapter = str(publishing.get("adapter") or "") if isinstance(publishing, dict) else ""
    if adapter != "dry_run_publisher":
        return "This path only accepts a dry-run publisher. No job was started."
    return ""


def _profile_text(stack_profile: str) -> tuple[str, str]:
    data = _profile_document(stack_profile)
    return str(data.get("text_provider") or "").strip(), str(data.get("text_model") or "").strip()


def _media_sources(stack_profile: str) -> tuple[str, str]:
    path = Path(__file__).resolve().parents[2] / "config" / "profiles" / f"{stack_profile}.yaml"
    voice, stock = "unspecified voice", "unspecified stock"
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError:
        return voice, stock
    bindings = data.get("bindings") if isinstance(data, dict) else None
    if not isinstance(bindings, dict):
        return voice, stock
    voice_adapter = str((bindings.get("voice") or {}).get("adapter") or "")
    stock_adapter = str((bindings.get("stock_broll") or {}).get("adapter") or "")
    voices = {"elevenlabs_voice": "ElevenLabs", "fake_voice": "local fixture voice"}
    stocks = {"pixabay_stock": "Pixabay", "fake_stock": "local fixture stock"}
    return voices.get(voice_adapter, voice_adapter or voice), stocks.get(
        stock_adapter, stock_adapter or stock
    )


def _authorization_status(path: Path) -> tuple[str, str]:
    """Return a minutes-left note, or an error that stops the next stage."""
    if not path.is_file() or path.suffix != ".json":
        return "", ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "", "The spend file cannot be read. No further stage was started."
    if not isinstance(data, dict):
        return "", "The spend file cannot be read. No further stage was started."
    raw = str(data.get("expires_at") or "")
    try:
        expires = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return "", "The spend file has no usable expiry. No further stage was started."
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=UTC)
    left = expires - datetime.now(UTC)
    if left.total_seconds() <= 0:
        return "", "The spend authorization expired. No further stage was started."
    if left < timedelta(minutes=20):
        return "", (
            "The spend authorization has under 20 minutes left. No further stage was started."
        )
    minutes = max(1, int(left.total_seconds() // 60))
    return f"Spend authorization has {minutes} minutes left.", ""


def _with_stage_spend(work_dir: Path, message: str) -> str:
    """Append per-stage cents, including calls from a stage that then failed."""
    path = work_dir / "spend-stages.json"
    if not path.is_file():
        return message
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return message
    if not isinstance(data, dict):
        return message
    lines = [message, "Spend by stage:"]
    stages = data.get("stages")
    if isinstance(stages, list):
        for row in stages:
            if not isinstance(row, dict):
                continue
            lines.append(f"{row.get('stage')}: {row.get('calls')} calls, {row.get('minor')} cents")
    if data.get("total_minor") is not None:
        lines.append(f"Job total: {data['total_minor']} cents")
    return "\n".join(lines)


def _claim_statement(claim: Mapping[str, object]) -> str:
    return str(claim.get("statement") or claim.get("claim_id") or "").strip()


def _evidence_claims(work_dir: Path) -> list[dict[str, object]]:
    path = work_dir / "evidence-claims.json"
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    claims = data.get("claims") if isinstance(data, dict) else None
    if not isinstance(claims, list):
        return []
    return [claim for claim in claims if isinstance(claim, dict)]


def _evidence_failure(work_dir: Path, message: str) -> tuple[str, str]:
    path = work_dir / "evidence-claims.json"
    if not path.is_file() and "EVIDENCE_UNVERIFIED" not in message:
        return "failed", message
    lines = [message]
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
        claims = data.get("claims") if isinstance(data, dict) else None
        if isinstance(claims, list):
            for claim in claims:
                if not isinstance(claim, dict):
                    continue
                statement = str(claim.get("statement") or claim.get("claim_id") or "").strip()
                note = str(claim.get("note") or "").strip()
                if statement and note:
                    lines.append(f"{statement} — {note}")
                elif statement:
                    lines.append(statement)
    return "evidence_stopped", "\n".join(lines)


class _AuditLog:
    def __init__(self, path: Path) -> None:
        self.path = path

    def event(self, kind: str, fields: Mapping[str, object]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        row = {"at": _stamp(datetime.now(UTC)), "event": kind, **dict(fields)}
        payload = (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8")
        descriptor = os.open(self.path, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
        try:
            os.chmod(self.path, 0o600)
            view = memoryview(payload)
            while view:
                written = os.write(descriptor, view)
                view = view[written:]
        finally:
            os.close(descriptor)


class _LoggingAnswers:
    def __init__(self, inner: AnswerSource, audit: _AuditLog) -> None:
        self._inner = inner
        self._audit = audit

    def ask(self, prompt: str) -> str:
        self._audit.event("prompt", {"text": prompt})
        reply = self._inner.ask(prompt)
        self._audit.event("reply", {"text": reply})
        return reply


def _write_gate_report(work_dir: Path, gate: str, shown: str, language: str) -> Path:
    work_dir.mkdir(parents=True, exist_ok=True)
    path = work_dir / f"{gate}.md"
    path.write_text(shown, encoding="utf-8")
    direction = "rtl" if language == "ur" else "ltr"
    html_path = work_dir / f"{gate}.html"
    html_path.write_text(
        '<!DOCTYPE html><html><head><meta charset="utf-8"></head>'
        f'<body dir="{direction}"><pre>{html.escape(shown)}</pre></body></html>\n',
        encoding="utf-8",
    )
    return path


def _line_value(shown: str, label: str) -> str:
    match = re.search(rf"^{re.escape(label)}:\s*(.+)$", shown, re.M)
    return match.group(1).strip() if match else ""


def _seen_hash(shown: str) -> str:
    match = re.search(r"^Bundle hash:\s*([0-9a-fA-F]{64})\s*$", shown, re.M)
    return match.group(1) if match else ""


def _approval_line(gate: str, approver: str, shown: str) -> str:
    if gate == "approval1":
        match = re.search(r"Reviewed Script SHA256:\s*([0-9a-fA-F]+)", shown)
        digest = f" (script sha {match.group(1)[:8]}…)" if match else ""
        return f"Recording Approval 1 by {approver}{digest} for the script and shots"
    bits: list[str] = []
    proxy = _line_value(shown, "Proxy SHA256")
    timeline = _line_value(shown, "Timeline hash")
    if proxy:
        bits.append(f"proxy sha {proxy[:8]}…")
    if timeline:
        bits.append(f"timeline {timeline[:8]}…")
    digest = f" ({', '.join(bits)})" if bits else ""
    return f"Recording Approval 2 by {approver}{digest} for the preview"


def _closing(
    resolved: _Resolved,
    job_id: str,
    master: str,
    work_dir: Path,
    cap: int | None,
    elapsed_s: float,
) -> str:
    minutes, seconds = divmod(int(elapsed_s), 60)
    clock = f"{minutes}m {seconds}s" if minutes else f"{seconds}s"
    if resolved.offline:
        headline = f"DONE (OFFLINE REHEARSAL, placeholder content) in {clock}"
        spend = "spend    $0.00 of $0.00 cap"
    else:
        headline = f"DONE in {clock}"
        amount = f"${(cap or 0) / 100:.2f}"
        spend = f"spend    {amount} cap, see the spend file before treating this as settled"
    return "\n".join(
        [
            headline,
            f"  job      {job_id}",
            f"  master   {master}",
            "  publish  dry run, nothing posted",
            f"  {spend}",
            f"  log      {work_dir / 'session.jsonl'}",
        ]
    )


def _job_spend(work_dir: Path | None, job_id: str) -> tuple[int, int] | None:
    """Settled and reserved cents for one job, read from its own database."""
    if work_dir is None:
        return None
    path = work_dir / "jobs.db"
    if not path.is_file():
        return None
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            row = conn.execute(
                "select coalesce(sum(settled_minor), 0), coalesce(sum(reserved_minor), 0) "
                "from ledger_entries where job_id = ?",
                (job_id,),
            ).fetchone()
        finally:
            conn.close()
    except sqlite3.Error:
        return None
    if not row:
        return None
    return int(row[0]), int(row[1])


def _stage_spend_line(work_dir: Path | None, job_id: str, cap: int | None) -> str | None:
    spend = _job_spend(work_dir, job_id)
    if spend is None:
        return None
    settled, reserved = spend
    line = f"settled {settled}¢, reserved {reserved}¢"
    if cap is not None:
        line += f" of ${cap / 100:.2f} cap"
    return line


def _approval1_shot_scenes(work_dir: Path | None, job_id: str) -> list[dict[str, Any]]:
    if work_dir is None:
        return []
    path = work_dir / "objects" / "checkpoints" / f"{job_id}.json"
    try:
        checkpoint = json.loads(path.read_text(encoding="utf-8"))
        bundle = checkpoint.get("approval1_bundle") or {}
        ref = bundle.get("shots_ref") or checkpoint.get("shots_ref") or {}
        key = str(ref.get("object_key") or "") if isinstance(ref, dict) else ""
        if not key:
            return []
        from vp.storage import FilesystemObjectStore

        raw = FilesystemObjectStore(work_dir / "objects").get(key)
        payload = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError, TypeError, AttributeError):
        return []
    scenes = payload.get("scenes") if isinstance(payload, dict) else None
    return [scene for scene in scenes or [] if isinstance(scene, dict)]


def _approval1_repeat_lines(scenes: list[dict[str, Any]]) -> list[str]:
    """Warn when one main subject owns more than 40% of the planned beats."""
    beats: list[tuple[str, list[str]]] = []
    seen: set[str] = set()
    for scene in scenes:
        subject = " ".join(str(scene.get("main_subject") or "").split())
        if not subject:
            continue
        beat_id = str(scene.get("beat_id") or scene.get("scene_id") or f"scene_{len(beats) + 1}")
        if beat_id in seen:
            continue
        seen.add(beat_id)
        segments = [
            str(segment)
            for segment in scene.get("script_segment_ids") or []
            if str(segment).strip()
        ]
        beats.append((subject, segments))
    if not beats:
        return []
    by_subject: dict[str, list[tuple[str, list[str]]]] = {}
    display: dict[str, str] = {}
    for subject, segments in beats:
        key = subject.casefold()
        display.setdefault(key, subject)
        by_subject.setdefault(key, []).append((subject, segments))
    lines: list[str] = []
    for key, entries in sorted(by_subject.items(), key=lambda item: -len(item[1])):
        if len(entries) * 5 <= len(beats) * 2:
            continue
        labels: list[str] = []
        for _subject, segments in entries:
            if segments and segments[0] not in labels:
                labels.append(segments[0])
        suffix = f" ({', '.join(labels)})" if labels else ""
        lines.append(
            f'  WARNING  repeat: "{display[key]}" on {len(entries)} of {len(beats)} lines{suffix}'
        )
    return lines


def _gate_summary(
    gate: str,
    job_id: str,
    shown: str,
    report_path: Path,
    resolved: _Resolved,
    cap: int | None,
    spend_note: str,
    work_dir: Path | None = None,
) -> str:
    if gate == "approval1":
        segments = len(re.findall(r"^\[\d+\] Segment ID:", shown, re.M))
        spoken = re.search(r"Estimated Spoken Duration:\s+([0-9.]+)s", shown)
        delta = re.search(r"Against target \d+s: ([+-][0-9.]+)s \(([+-]\d+)%\)", shown)
        timing = f"{segments} segments"
        if spoken:
            timing += f" · ~{spoken.group(1)}s spoken"
        if delta:
            timing += f" ({delta.group(1)}s, {delta.group(2)}%)"
        claims = re.search(r"Claim Summary: (.+)", shown)
        claim_line = claims.group(1) if claims else "not shown"
        if "NO SOURCE" in shown:
            claim_line += " WARNING"
        sources = re.findall(r"\| Source: ([A-Za-z0-9_]+)", shown)
        counts: dict[str, int] = {}
        for source in sources:
            counts[source] = counts.get(source, 0) + 1
        shot_bits = " · ".join(f"{count} {name}" for name, count in counts.items()) or "none"
        shot_line = f"{len(sources)} ({shot_bits})" if sources else "none"
        if resolved.presenter == "off" and counts.get("avatar"):
            shot_line += " WARNING presenter is off"
        dollars = (
            "$0.00 of $0.00 cap"
            if resolved.offline or cap is None
            else f"est. see report · cap ${cap / 100:.2f}"
        )
        if not resolved.offline and gate == "approval1":
            ledger_line = _stage_spend_line(work_dir, job_id, cap)
            if ledger_line:
                dollars = ledger_line
        title = f"\nAPPROVAL 1 · {job_id} · script and shots"
        question = "Approve the script and shots? [y]es / [n]o / [c]orrect"
        body = [
            title,
            f"  Script   {timing}",
            f"  Claims   {claim_line}",
            *_approval1_review_lines(shown),
            f"  Shots    {shot_line}",
            *_approval1_repeat_lines(_approval1_shot_scenes(work_dir, job_id)),
            f"  Cost     {dollars}",
            f"  Full report: {report_path}",
        ]
    else:
        proxy = _line_value(shown, "Proxy Video Path") or "not recorded"
        sha = _line_value(shown, "Proxy SHA256")
        duration = _line_value(shown, "Proxy duration s")
        extras: list[str] = []
        if duration:
            extras.append(f"{duration}s")
        if sha:
            extras.append(f"sha {sha[:8]}…")
        if extras:
            proxy += f"  ({', '.join(extras)})"
        qc_rows = re.findall(
            r"^(Proxy QC|Edit QC|Policy QC): \w+ \((\d+)/(\d+)\)",
            shown,
            re.M,
        )
        qc_text = " · ".join(
            f"{name.split()[0].lower()} {got}/{total}" for name, got, total in qc_rows
        )
        if qc_rows and all(got == total for _name, got, total in qc_rows):
            qc_text += " passed"
        distinct = _line_value(shown, "Distinct Clips Count")
        matched = re.search(r"Scenes Matching Own Query Count:\s*(\d+)/(\d+)", shown)
        licences = re.findall(r"^  Licence:\s+(.+)$", shown, re.M)
        clip_bits: list[str] = []
        if distinct and matched:
            clip_bits.append(f"{distinct} downloaded for {matched.group(2)} scenes")
        elif distinct:
            clip_bits.append(f"{distinct} clips")
        if licences:
            fixtures = sum(1 for item in licences if "fixture" in item.lower())
            clip_bits.append(f"{licences[0]} ({fixtures} fixture)")
        title = f"\nAPPROVAL 2 · {job_id} · preview"
        question = "Approve the preview? yes, or say 'change the pictures'"
        body = [title, f"  Watch    {proxy}"]
        if qc_text:
            body.append(f"  QC       {qc_text}")
        if clip_bits:
            body.append(f"  Clips    {' · '.join(clip_bits)}")
        if matched and int(matched.group(2)):
            matched_n = int(matched.group(1))
            total_n = int(matched.group(2))
            if matched_n / total_n < 0.5:
                needs = (total_n + 1) // 2
                body.append(
                    f"  WARNING  only {matched_n} of {total_n} stock scenes match their "
                    f"own query (threshold 50%, needs {needs})"
                )
        labels = {
            "visual_shot_sizes": "shot size",
            "no_visual_jump_cuts": "repeat",
            "subtle_motion": "motion",
        }
        for name, detail in re.findall(
            r"^\s*- (visual_shot_sizes|no_visual_jump_cuts|subtle_motion): warning — (.+)$",
            shown,
            re.M,
        ):
            label = labels[name]
            parts = [part.strip() for part in detail.split(";") if part.strip()]
            body.append(f"  WARNING  {label}: {parts[0]}")
            body.extend(f"           {part}" for part in parts[1:])
        body.append(f"  Report   {report_path}")
    if spend_note.strip():
        body.append(spend_note.strip())
    if any("WARNING" in line for line in body):
        question += " A warning is on screen, so type the word yes."
    body.append(question)
    return "\n".join(body)


def _waits_for_a_person(job_id: str, gate: str, shown: CommandResult, report_path: Path) -> str:
    """Why a test video stands still, and how it goes on. No question."""
    rows = shown.stdout.splitlines()
    start = next((n for n, row in enumerate(rows) if "THESE LINES SOUND WRITTEN" in row), len(rows))
    marked = list(takewhile(lambda row: row.startswith(("  - ", "    Why: ")), rows[start + 1 :]))
    why = ["These sentences still sound written, not spoken:", *marked] if marked else []
    return "\n".join(
        [
            f"This test video waits at {gate} for a person. Nothing more is paid until then.",
            *why,
            f"Everything to look at: {report_path}",
            f"To go on: vp approve {job_id} {gate} --by <your name>, then vp resume {job_id}. "
            "What is paid is not paid again.",
        ]
    )


def _approval1_review_lines(shown: str) -> list[str]:
    """Hook text, plus unsupported and single-source claims already printed by vp."""
    rows = shown.splitlines()
    hook = ""
    for index, line in enumerate(rows):
        if re.search(r"\|\s*Kind:\s*hook\b", line, re.IGNORECASE):
            if index + 1 < len(rows):
                hook = rows[index + 1].strip()
            break
    flagged: list[str] = []
    from_brief: list[str] = []
    mode = ""
    statement = ""
    for line in rows:
        stripped = line.strip()
        if stripped.startswith("Single-source factual claims:"):
            mode = "single"
            continue
        if "UNSUPPORTED CLAIMS" in line:
            mode = "unsupported"
            continue
        if stripped.startswith("---") or (stripped.startswith("***") and "UNSUPPORTED" not in line):
            mode = ""
        if mode in {"single", "unsupported"}:
            if stripped.startswith("- ["):
                flagged.append(stripped[2:].strip())
                continue
            if stripped.startswith("Failure Reason:"):
                continue
            if stripped:
                mode = ""
        if stripped.startswith("Statement:"):
            statement = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("Status:"):
            status = stripped.split(":", 1)[1].strip()
            if (
                statement
                and (status == "NO SOURCE" or status.lower() == "unsupported")
                and not any(statement in item for item in flagged)
            ):
                flagged.append(f"{statement} ({status})")
            elif statement and status == "FROM BRIEF" and statement not in from_brief:
                from_brief.append(statement)
    lines = [f"  Hook     {hook or 'not shown'}"]
    if flagged:
        lines.append(f"  Flagged  {flagged[0]}")
        lines.extend(f"           {item}" for item in flagged[1:])
    else:
        lines.append("  Flagged  none on screen")
    if from_brief:
        # Not a warning: these rest on the offer facts you typed. Check that
        # the wording does not claim more than the brief says.
        lines.append(f"  Brief    {from_brief[0]}")
        lines.extend(f"           {item}" for item in from_brief[1:])
    return lines


def _stamp(when: datetime) -> str:
    return when.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _gate_prompt(gate: str, shown: str, spend_note: str = "") -> str:
    if gate == "approval1":
        question = "Approve the script and shots? [y]es / [n]o / [c]orrect"
    else:
        question = "Approve the preview? yes, or say 'change the pictures'"
    body = shown.strip()
    parts = [part for part in (body, spend_note.strip(), question) if part]
    return "\n\n".join(parts)


def _needs_presenter(resolved: _Resolved) -> bool:
    if resolved.presenter in {"photo", "footage"}:
        return True
    if resolved.offline:
        return False
    document = _profile_document(resolved.stack_profile)
    not_used = document.get("not_used") or []
    if isinstance(not_used, list) and "avatar" in not_used:
        return False
    bindings = document.get("bindings")
    avatar = bindings.get("avatar") if isinstance(bindings, dict) else None
    adapter = str(avatar.get("adapter") or "") if isinstance(avatar, dict) else ""
    return adapter == "lipsync_avatar"


def _master_path(report: Mapping[str, object]) -> str:
    outputs = report.get("outputs")
    if not isinstance(outputs, dict):
        return ""
    master = outputs.get("master")
    return master if isinstance(master, str) else ""


def _presenter_is_connected(resolved: _Resolved) -> bool:
    """Can this run really make the speaking person, or would it be lost?

    Three things must agree, and all three come from the owner profile and the
    registered stack profile, never from a sentence: who the presenter is, the
    settings file for their lips, and a stack profile that actually binds the
    presenter step. Anything less and the video would be made without the
    person, which is why `_PRESENTER_NOT_CONNECTED` exists.
    """
    if not (resolved.lipsync_settings and resolved.lipsync_presenter):
        return False
    document = _profile_document(resolved.stack_profile)
    not_used = document.get("not_used") or []
    if isinstance(not_used, list) and "avatar" in not_used:
        return False
    bindings = document.get("bindings")
    avatar = bindings.get("avatar") if isinstance(bindings, dict) else None
    adapter = str(avatar.get("adapter") or "") if isinstance(avatar, dict) else ""
    return adapter == "presenter_person"


def _presenter_would_be_lost(resolved: _Resolved, words: str) -> bool:
    """True when a person is asked for in a paid run, which cannot show one yet.

    Outside the words before " | " a presenter request is read as topic text and
    ignored, so it counts here too, unless the prompt says `presenter off` there.
    """
    if resolved.offline or _entrypoint(resolved.stack_profile) != "run":
        return False
    if resolved.presenter != "off":
        return not _presenter_is_connected(resolved)
    if "presenter off" in resolved.sentence_overrides:
        return False
    return any(match.group(1).lower() != "off" for match in _PRESENTER.finditer(words))


def _entrypoint(stack_profile: str) -> str:
    if stack_profile == "offline_lipsync_rehearsal":
        return "rehearse"
    return "run"


def _warnings(report: Mapping[str, object]) -> list[str]:
    found = report.get("warnings")
    return [str(line) for line in found] if isinstance(found, list) else []


def _paused_gate(text: str) -> str | None:
    if "PIPELINE PAUSED" not in text and "waiting_approval" not in text:
        return None
    match = _GATE.search(text)
    if match:
        return match.group(1)
    if "approval1" in text and "approval2" not in text:
        return "approval1"
    if "approval2" in text:
        return "approval2"
    return None


def _report(stdout: str) -> dict[str, object]:
    decoder = json.JSONDecoder()
    index = 0
    found: dict[str, object] = {}
    while True:
        start = stdout.find("{", index)
        if start < 0:
            return found
        try:
            obj, end = decoder.raw_decode(stdout[start:])
        except json.JSONDecodeError:
            index = start + 1
            continue
        if isinstance(obj, dict) and "status" in obj:
            found = obj
        index = start + end


def _failure_text(result: CommandResult) -> str:
    lines = (result.stderr or result.stdout).splitlines()
    errors = [line.strip()[6:].strip() for line in lines if line.strip().startswith("error:")]
    if errors:
        return "\n".join(errors)
    for index, line in enumerate(lines):
        if line.startswith("Stopped: "):
            # vp's readable failure block: message, then indented Type/detail/log lines.
            block = [line[len("Stopped: ") :].strip()]
            for follow in lines[index + 1 :]:
                if not follow.startswith("  "):
                    break
                block.append(follow.strip())
            return "\n".join(block)
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped.startswith("PipelineFailure:"):
            continue
        block = [stripped.split(":", 1)[1].strip()]
        for follow in lines[index + 1 : index + 12]:
            text = follow.strip()
            if not text or text.startswith(("│", "╭", "╰", "Traceback", "File ", "raise ")):
                if text.startswith("Traceback"):
                    break
                continue
            if _PROGRESS_LINE.match(text) or text.startswith(("error:", "note:")):
                break
            block.append(text.lstrip("- ").strip())
        return "\n".join(block)
    detail = (result.stderr or result.stdout).strip()
    if not detail:
        return f"vp exited {result.returncode}"
    return detail


def _with_job(
    job_id: str,
    spend_path: Path,
    status: str,
    message: str,
    *,
    master_path: str = "",
) -> SessionResult:
    return SessionResult(
        status=status,
        message=message if status != "delivered" else master_path,
        job_id=job_id,
        master_path=master_path,
        spend_path=str(spend_path),
    )


def _presenter_choice(value: object) -> str:
    """YAML reads an unquoted off as False. The brief needs the word off."""
    if value is False:
        return "off"
    if value is True:
        return "on"
    return _text(value, "off").lower()


def _as_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return False


def _text(value: object, default: str) -> str:
    if value is None:
        return default
    text = str(value).strip()
    return text or default


def _float(value: object, default: float) -> float:
    if isinstance(value, int | float) and not isinstance(value, bool):
        return float(value)
    return default


def _optional_int(value: object) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _cut(text: str, span: tuple[int, int]) -> str:
    return text[: span[0]] + " " + text[span[1] :]
