"""Start one paid presenter job of the new engine, at most once, and count it.

The new engine (`presenter_jobs` in talking-avatar-engine) does the work and has
its own never-send-twice record. This file adds the pipeline's rules around it:
the pinned engine, the network and owner-media switches, the owner's approval
file for exactly this job and amount, the kill switch, and the shared record of
today's spend. The proven LatentSync route (`lipsync_avatar`) does not use it.

The highest possible cost is counted before the job is sent. It keeps counting
until a person writes down what the provider's billing page shows.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from vp.adapters.lipsync_preparation import package_python_executable
from vp.approvals import approver_name_problem
from vp.failures import FailureType, PipelineFailure
from vp.ledger import shared
from vp.providers.http import (
    allow_owner_media_egress,
    configured_daily_cap_minor,
    consume_run_approval,
    network_policy,
    paid_expiry_error,
    run_approval,
)
from vp.providers.secrets import redact_text

PIN_FILE = Path(__file__).resolve().parents[3] / "config" / "presenter_engine.json"
FETCH_SECONDS = 3 * 3600  # a busy PC is no reason to call finished work unknown
PROVIDER = "huggingface_jobs"
PRIVATE_TESTS = ("lips-test", "photo-test")  # clips made outside `vp run`, never a video

# Runs in the engine's Python. The engine sends only under this lock, and `submit` refuses
# without uploads.json until `prepare` has run again. So even an engine process left over
# from a stopped `start` cannot send any more. The lock is held until our side is done.
_CLOSE_THE_WAY = """
import json, os, sys
from lipsync.records import Store
from presenter_jobs.hub import HuggingFace

state, identity, account, bucket, flavor = sys.argv[1:]
try:
    store = Store(state, identity)
    with store.lock():
        names = ("invoked.json", "job.json", "finished.json", "settled.json")
        marks, found = [n for n in names if (store.root / n).exists()], []
        if not marks:
            hub = HuggingFace(account, bucket)
            hub.check(flavor)
            found = hub.find(identity)
        ready = store.root / "uploads.json"
        if not marks and not found and ready.exists():
            os.replace(ready, store.root / "uploads.withdrawn.json")
        print(json.dumps({"ok": True, "marks": marks, "found": found}), flush=True)
        sys.stdin.read()
except Exception as exc:
    print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}), flush=True)
"""


def _name_problem(name: Any) -> str:
    return approver_name_problem(str(name)) if str(name).strip() else "a person's name is needed"


class Engine:
    """The presenter engine as a separate program; one line of JSON per command."""

    def __init__(self, root: Path | str, python: str) -> None:
        self.root = Path(root).resolve()
        self.python = package_python_executable(python)

    def check(self) -> None:
        """Only the reviewed engine code may send a paid job."""
        trees = json.loads(PIN_FILE.read_text(encoding="utf-8"))["trees"]
        try:
            for folder, expected in trees.items():
                found = self._git("rev-parse", f"HEAD:{folder}")
                if found != expected or self._git("status", "--porcelain", "--", folder):
                    raise PipelineFailure(
                        FailureType.NOT_SUPPORTED,
                        f"presenter engine: {folder} is not the pinned, unchanged version",
                        {"expected": expected, "found": found},
                    )
            where = subprocess.run(
                [self.python, "-c", "import presenter_jobs; print(presenter_jobs.__file__)"],
                cwd=self.root,
                capture_output=True,
                text=True,
                timeout=60,
                check=True,
            ).stdout.strip()
        except (OSError, subprocess.SubprocessError) as exc:
            raise PipelineFailure(
                FailureType.NOT_SUPPORTED, "cannot check the presenter engine"
            ) from exc
        if self.root / "src" / "presenter_jobs" not in Path(where).resolve().parents:
            raise PipelineFailure(
                FailureType.NOT_SUPPORTED, "Python loads the presenter engine from another folder"
            )

    def _git(self, *args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(self.root), *args],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        ).stdout.strip()

    @staticmethod
    def _env() -> dict[str, str]:
        """The engine uses the stored Hugging Face login; it gets no keys."""
        return {
            key: value
            for key, value in os.environ.items()
            if not key.upper().endswith(("_KEY", "_TOKEN", "_SECRET", "_PASSWORD"))
        }

    @contextmanager
    def way_closed(self, *args: str | Path) -> Iterator[dict[str, Any]]:
        """Look for a trace of the job; while this is open the engine cannot send it."""
        with subprocess.Popen(
            [self.python, "-c", _CLOSE_THE_WAY, *map(str, args)],
            cwd=self.root,
            env=self._env(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
        ) as engine:  # leaving closes its input, and that ends it and frees the lock
            assert engine.stdout is not None
            try:
                answer = json.loads(engine.stdout.readline())
            except ValueError:
                answer = None
            if not isinstance(answer, dict) or not {"marks", "found"} <= answer.keys():
                error = answer.get("error") if isinstance(answer, dict) else "no answer"
                raise PipelineFailure(
                    FailureType.UNKNOWN_OUTCOME,
                    f"cannot see whether the job was sent: {redact_text(str(error))}. "
                    "Nothing is changed; the amount stays counted.",
                )
            yield answer

    def run(self, *args: str | Path, timeout: float = 1800) -> dict[str, Any]:
        """The engine's answer. No readable answer counts as an unknown outcome."""
        try:
            done = subprocess.run(
                [self.python, "-m", "presenter_jobs", *map(str, args)],
                cwd=self.root,
                env=self._env(),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
            answer = json.loads(done.stdout.strip().splitlines()[-1])
            if isinstance(answer, dict) and isinstance(answer.get("ok"), bool):
                return answer
            problem = "answer not understood"
        except (OSError, subprocess.SubprocessError, ValueError, IndexError) as exc:
            problem = type(exc).__name__
        return {"ok": False, "unknown_outcome": True, "error": f"no answer: {problem}"}

    def need(self, *args: str | Path, timeout: float = 1800) -> dict[str, Any]:
        answer = self.run(*args, timeout=timeout)
        if not answer["ok"]:
            kind = (
                FailureType.UNKNOWN_OUTCOME
                if answer.get("unknown_outcome")
                else FailureType.POLICY_BLOCKED
            )
            raise PipelineFailure(
                kind, f"presenter engine, {args[0]}: {redact_text(str(answer.get('error')))}"
            )
        return answer


class PaidPresenterJob:
    def __init__(
        self,
        engine: Engine,
        plan: Path | str,
        *,
        account: str,
        bucket: str,
        state: Path | str,
        consents: list[str],
        purpose: str,
    ) -> None:
        self.engine, self.plan = engine, Path(plan).resolve()
        self.account, self.bucket, self.state = account, bucket, Path(state).resolve()
        self.where: list[str | Path] = [
            "--account",
            account,
            "--bucket",
            bucket,
            "--state",
            self.state,
        ]
        self.purpose = purpose
        self.allowed: list[str | Path] = ["--purpose", purpose]
        for path in consents:
            self.allowed += ["--consent", Path(path).resolve()]
        self.identity = str(json.loads(self.plan.read_text(encoding="utf-8"))["identity"])
        self.approval_id = f"presenter_{self.identity[:24]}"
        self.key = f"presenter:{self.identity}"
        self.folder = self.state / self.identity
        # A job of a whole video is counted under that video's ledger entry.
        counted = self.folder / "counted_as.json"
        self.entry_key = json.loads(counted.read_text())["key"] if counted.exists() else self.key

    def _ask(self, command: str, *more: str | Path, timeout: float = 1800) -> dict[str, Any]:
        return self.engine.need(command, self.plan, *self.where, *more, timeout=timeout)

    def check(self) -> dict[str, Any]:
        """Free, nothing leaves this PC: engine, permission, and what the owner must approve."""
        self.engine.check()
        facts = self._ask("consent", *self.allowed)
        return {
            "highest_cost_cents": facts["highest_cost_cents"],
            "approval_file": f"{self.approval_id}.json",
            "approval_needed": {
                "provider": PROVIDER,
                "currency": "USD",
                "max_budget_minor": facts["highest_cost_cents"],
                "maximum_paid_jobs": 1,
                "package_identity": self.identity,
            },
        }

    def start(self) -> dict[str, Any]:
        """Send the job once. Safe to call again: a sent job is only looked up."""
        if self._sent():
            return self._look()
        if self._settled():
            raise PipelineFailure(FailureType.POLICY_BLOCKED, "this job was already closed")
        needed = self.check()
        if network_policy() != "allow_listed":
            raise PipelineFailure(FailureType.POLICY_BLOCKED, "network policy forbids paid jobs")
        if not allow_owner_media_egress():
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED, "sending a face or voice away is switched off"
            )
        approval = self._approval(needed)
        self._no_kill_switch()
        amount, cap = int(needed["highest_cost_cents"]), configured_daily_cap_minor()
        today = shared.status(cap, cap)
        if not self._counted(today) and amount > today["left_minor"]:
            # Say so before the upload, and without stopping everyone else's work.
            raise PipelineFailure(
                FailureType.BUDGET_BLOCKED,
                f"{today['period']} has {today['left_minor']} cents left; this job needs {amount}",
            )
        permit = self.folder / "pipeline_permit.json"
        permit.parent.mkdir(parents=True, exist_ok=True)
        permit.write_text(
            json.dumps(
                {
                    "identity": self.identity,
                    "max_cents": approval["max_budget_minor"],
                    "jobs": 1,
                    "approved_by": approval["approved_by"],
                    "chat_yes": approval.get("chat_yes"),
                }
            ),
            encoding="utf-8",
        )
        self._ask("prepare", *self.allowed, "--permit", permit)

        # From here on the money counts, whatever happens next.
        self._count(amount, cap)
        consume_run_approval(self.approval_id, by_run_id=self.approval_id)
        if not (run_approval(self.approval_id) or {}).get("consumed"):
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED, "the approval could not be marked used"
            )
        self._no_kill_switch()
        # Fails loudly: then nothing is sent. Without the engine's mark nothing has left
        # this PC, so the money counts (and must fit) on the day it is really sent.
        shared.mark_submitted(self.entry_key, daily_cap_minor=cap, sending_now=not self._sent())
        answer = self.engine.run("submit", self.plan, *self.where)
        if answer["ok"]:
            return {"job_id": answer["job_id"], "highest_cost_cents": amount}
        if not self._sent():
            # Nothing left this PC, so the row must read "never sent" again. Only
            # `not_sent` can write that, and it fails loudly if it cannot: a row
            # still saying sent keeps counting, and `release` refuses it.
            shared.not_sent(
                self.entry_key, reason=f"engine refused: {redact_text(str(answer.get('error')))}"
            )
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                f"not sent: {redact_text(str(answer.get('error')))}. The amount stays counted. "
                f"Start it again, or give it back: `vp spend release {self.entry_key}`.",
            )
        shared.update(self.entry_key, "RECONCILING")
        raise PipelineFailure(
            FailureType.UNKNOWN_OUTCOME,
            f"the job may be running: {redact_text(str(answer.get('error')))}. It is not sent "
            "again. Look at the Hugging Face jobs and billing pages.",
        )

    def _approval(self, needed: dict[str, Any]) -> dict[str, Any]:
        """The owner's approval for exactly this job, or a refusal."""
        approval = run_approval(self.approval_id)
        if approval is None or any(
            approval.get(k) != v or type(approval.get(k)) is not type(v)
            for k, v in needed["approval_needed"].items()
        ):
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                f"the owner's approval for exactly this job is missing: {needed}",
            )
        if problem := paid_expiry_error(approval) or _name_problem(approval["approved_by"]):
            raise PipelineFailure(FailureType.POLICY_BLOCKED, problem)
        by_chat = approval["approved_by"] == shared.CHAT_YES_APPROVER
        if by_chat and (problem := self._chat_yes_problem(approval)):
            raise PipelineFailure(FailureType.POLICY_BLOCKED, problem)
        return approval

    def _chat_yes_problem(self, approval: dict[str, Any]) -> str:
        """A private test needs no name, but the owner's sentence, its amount and its time.

        One sentence can cover several jobs, never more than its amount for all together.
        """
        if self.purpose not in PRIVATE_TESTS:
            return "only a private test starts on the owner's words in the chat"
        yes = approval.get("chat_yes")
        fields = ("words", "said_at", "recorded_by")
        if not isinstance(yes, dict) or not all(str(yes.get(k) or "").strip() for k in fields):
            return f"a yes from the chat needs chat_yes: {{{', '.join(fields)}, amount_minor}}"
        words, amount = " ".join(str(yes["words"]).split()), yes.get("amount_minor")
        if shared.CHAT_YES_WORDS not in words.lower():
            return f'the owner\'s words must be given as written, with "{shared.CHAT_YES_WORDS}"'
        figures = [round(float(n) * 100) for n in re.findall(r"\$\s?(\d+(?:\.\d+)?)", words)]
        if type(amount) is not int or figures != [amount]:
            return "exactly one amount must stand in the owner's words, and it is amount_minor"
        try:
            shared._chat_time(str(yes["said_at"]), datetime.now(UTC))
        except ValueError as exc:
            return str(exc)
        used = 0
        for path in self.state.glob("*/pipeline_permit.json"):
            permit = json.loads(path.read_text(encoding="utf-8"))
            if permit["identity"] != self.identity and permit.get("chat_yes") == yes:
                used += int(permit["max_cents"])
        if used + int(approval["max_budget_minor"]) > amount:
            return f"the owner's {amount} cents do not cover this job; {used} are used already"
        return ""

    def _counted(self, today: dict[str, Any]) -> bool:
        return any(row["entry_key"] == self.entry_key for row in today["reserved_unsent"])

    def _count(self, amount: int, cap: int) -> None:
        shared.reserve(
            entry_key=self.entry_key,
            job_id=self.approval_id,
            provider_id=PROVIDER,
            amount_minor=amount,
            daily_cap_minor=cap,
        )

    def not_sent(self) -> dict[str, Any]:
        """Free. After a stop just before sending, the spend record says sent for a job that
        never left. Correct that, so `vp spend release` can give the money back."""
        if not (self.folder / "pipeline_permit.json").exists():
            raise PipelineFailure(
                FailureType.USER_INPUT, f"this job was never started from {self.state}"
            )
        self.engine.check()
        flavor = json.loads(self.plan.read_text(encoding="utf-8"))["limits"]["flavor"]
        with self.engine.way_closed(
            self.state, self.identity, self.account, self.bucket, flavor
        ) as seen:
            if seen["marks"] or seen["found"]:
                raise PipelineFailure(
                    FailureType.UNKNOWN_OUTCOME,
                    "the job was sent or may have been sent, so the amount stays counted. "
                    f"Seen here: {seen['marks']}, at Hugging Face: {seen['found']}. "
                    "Look at the Hugging Face jobs and billing pages.",
                )
            shared.not_sent(
                self.entry_key, reason="no mark of the engine and no such job at Hugging Face"
            )
        return {
            "sent": False,
            "give_back": f"vp spend release {self.entry_key} --by NAME --reason WHY",
        }

    def _sent(self) -> bool:
        """The engine writes this mark before it sends and removes it only if nothing left."""
        return (self.folder / "invoked.json").exists()

    def _look(self) -> dict[str, Any]:
        answer = self.engine.need("submit", self.plan, *self.where)  # only looks: mark exists
        return {"job_id": answer["job_id"], "recovered": True}

    def _settled(self) -> bool:
        return (self.folder / "settled.json").exists()

    def _no_kill_switch(self) -> None:
        if shared.kill_switch_enabled():
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "kill switch on, or the shared spend record is missing (`vp spend status`)",
            )

    def status(self) -> dict[str, Any]:
        return self._ask("status")

    def fetch(self) -> dict[str, Any]:
        self._ask("status")  # writes down that the job ended
        # Also takes the lower face out of every clip, on this PC; again only what is missing.
        return self._ask("fetch", timeout=FETCH_SECONDS)

    def settle(self, *, charged_cents: int, by: str, evidence: str) -> dict[str, Any]:
        """Replace the highest cost by what the billing page shows."""
        if self.entry_key != self.key:
            raise PipelineFailure(
                FailureType.USER_INPUT,
                f"this job belongs to a video: `vp ledger settle JOB {self.entry_key} ...`",
            )
        if problem := _name_problem(by):
            raise PipelineFailure(FailureType.USER_INPUT, problem)
        if charged_cents < 0 or not evidence.strip():
            raise PipelineFailure(FailureType.USER_INPUT, "give the amount and what you saw")
        if self._settled() or not self._sent():
            raise PipelineFailure(
                FailureType.USER_INPUT,
                f"no open amount: settled, or never sent (`vp spend release {self.key}`)",
            )
        if not (self.folder / "finished.json").exists():
            raise PipelineFailure(
                FailureType.UNKNOWN_OUTCOME, "the job has not certainly ended; ask for `status`"
            )
        record = {
            "charged_cents": charged_cents,
            "by": by,
            "evidence": evidence,
            "at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        with (self.folder / "settled.json").open("x", encoding="utf-8") as out:
            json.dump(record, out)
        shared.update(self.key, "SETTLED", charged_cents)
        return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m vp.adapters.lipsync_jobs")
    parser.add_argument(
        "command", choices=("check", "start", "status", "fetch", "settle", "not-sent")
    )
    parser.add_argument("plan")
    parser.add_argument(
        "--config", required=True, help="engine folder, its Python, account, bucket, state"
    )
    parser.add_argument("--consent", action="append", default=[])
    parser.add_argument("--purpose", default="")
    parser.add_argument("--charged-cents", type=int, default=-1)
    parser.add_argument("--by", default="")
    parser.add_argument("--evidence", default="")
    a = parser.parse_args(argv)
    config = json.loads(Path(a.config).read_text(encoding="utf-8"))
    job = PaidPresenterJob(
        Engine(config["engine"], config["python"]),
        a.plan,
        account=config["account"],
        bucket=config["bucket"],
        state=config["state"],
        consents=a.consent,
        purpose=a.purpose,
    )
    try:
        if a.command == "settle":
            answer = job.settle(charged_cents=a.charged_cents, by=a.by, evidence=a.evidence)
        else:
            answer = getattr(job, a.command.replace("-", "_"))()
    except PipelineFailure as exc:
        print(f"STOPPED ({exc.failure_type.value}): {exc}", file=sys.stderr)
        return 1
    print(json.dumps(answer, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
