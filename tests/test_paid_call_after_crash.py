"""A paid call whose outcome is unknown is never sent again automatically.

Reproduces the double payment the 24 Dec engineering review found: a process
records a paid call as SUBMITTED, sends it and dies before the answer is saved.
A new process (a resume) must not send it again, because the provider may
already have charged for it. The operator settles it with `vp ledger settle`.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from vp.db.models import LedgerEntry
from vp.db.session import make_engine, session_scope

ROOT = Path(__file__).resolve().parents[1]
RUN_ID = "job_crash_test"
KEY = "job_crash_test:elevenlabs:chunk_1"

# One process = one attempt at the paid call. `mode` decides what the provider does:
#   crash  - the request reaches the provider, then the process dies (no answer saved)
#   reject - the provider refuses without charging (HTTP 402)
#   answer - the provider answers normally
_ATTEMPT = r"""
import json, os, sys
from pathlib import Path
import httpx
from vp.db.session import make_engine, session_scope
from vp.ledger.service import LedgerService
from vp.profiles.targets import ResolvedTargets
from vp.providers.http import ProviderHTTPClient
from vp.failures import PipelineFailure

db, sent_log, mode, run_id, key = sys.argv[1:6]
import vp.ledger.shared as shared_spend
shared_spend.SPEND_DB_PATH = Path(os.environ["VP_TEST_SPEND_DB"])  # the test's own record

def handler(request):
    with open(sent_log, "a", encoding="utf-8") as fh:
        fh.write("sent\n")
    if mode == "crash":
        os._exit(17)
    if mode == "reject":
        return httpx.Response(402, json={"error": "plan required"})
    return httpx.Response(200, json={"ok": True}, headers={"x-cost-minor": "40"})

engine = make_engine(db)
with session_scope(engine) as session:
    LedgerService(session, ResolvedTargets(), job_id=run_id)
    client = ProviderHTTPClient(
        allowed_hosts=("api.elevenlabs.io",),
        run_id=run_id,
        transport=httpx.MockTransport(handler),
    )
    try:
        client.request(
            "POST",
            "https://api.elevenlabs.io/v1/text-to-speech/x",
            json_body={"text": "a"},
            idempotency_key=key,
            estimated_minor=40,
            provider_id="elevenlabs",
        )
        print(json.dumps({"result": "sent_ok"}))
    except PipelineFailure as exc:
        print(json.dumps({"result": "refused", "type": str(exc.failure_type.value), "message": str(exc)}))
"""


def _setup(tmp_path: Path) -> tuple[str, Path, dict[str, str]]:
    from alembic import command
    from alembic.config import Config

    db = f"sqlite:///{(tmp_path / 'jobs.db').as_posix()}"
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", db)
    command.upgrade(cfg, "head")
    approvals = tmp_path / "run_approvals"
    approvals.mkdir()
    (approvals / f"{RUN_ID}.json").write_text(
        json.dumps(
            {
                "provider": "test",
                "max_budget_minor": 200,
                "currency": "USD",
                "approved_by": "test",
                "expires_at": "2099-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    from vp.ledger import shared

    env = dict(os.environ)
    env.update(
        VP_NETWORK_POLICY="allow_listed",
        VP_RUN_APPROVALS_DIR=str(approvals),
        VP_TEST_SPEND_DB=str(shared.SPEND_DB_PATH),
    )
    return db, tmp_path / "sent.log", env


def _attempt(
    db: str, sent: Path, env: dict[str, str], mode: str, key: str = KEY
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", _ATTEMPT, db, str(sent), mode, RUN_ID, key],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        cwd=str(sent.parent),
        timeout=120,
    )


def _sends(sent: Path) -> int:
    return len(sent.read_text(encoding="utf-8").splitlines()) if sent.exists() else 0


def _entries(db: str) -> list[tuple[str, str, int | None]]:
    engine = make_engine(db)
    try:
        with session_scope(engine) as session:
            rows = session.query(LedgerEntry).order_by(LedgerEntry.created_at).all()
            return [(r.id, r.state, r.settled_minor) for r in rows]
    finally:
        engine.dispose()


def _crash_once(tmp_path: Path) -> tuple[str, Path, dict[str, str]]:
    db, sent, env = _setup(tmp_path)
    crashed = _attempt(db, sent, env, "crash")
    assert crashed.returncode == 17, crashed.stderr
    assert _sends(sent) == 1
    assert [state for _, state, _ in _entries(db)] == ["SUBMITTED"]
    return db, sent, env


def test_a_resume_after_a_crash_does_not_send_the_paid_call_again(tmp_path: Path) -> None:
    db, sent, env = _crash_once(tmp_path)

    resumed = _attempt(db, sent, env, "answer")
    assert resumed.returncode == 0, resumed.stderr
    outcome = json.loads(resumed.stdout.strip().splitlines()[-1])
    assert outcome["result"] == "refused", outcome
    assert outcome["type"] == "UNKNOWN_OUTCOME"
    assert "vp ledger settle" in outcome["message"]
    assert _sends(sent) == 1, "the provider was asked to do (and charge for) the call twice"
    # The unknown call is now on record for the operator, and its reservation still counts.
    assert [state for _, state, _ in _entries(db)] == ["RECONCILING"]

    again = _attempt(db, sent, env, "answer")
    assert json.loads(again.stdout.strip().splitlines()[-1])["result"] == "refused"
    assert _sends(sent) == 1


def _cli(*args: str) -> object:
    from vp.cli import app

    return CliRunner().invoke(app, list(args), catch_exceptions=False)


def test_operator_lists_unknown_calls_and_settles_not_charged_then_one_new_attempt(
    tmp_path: Path,
) -> None:
    db, sent, env = _crash_once(tmp_path)
    _attempt(db, sent, env, "answer")  # refused, now RECONCILING
    entry_id = _entries(db)[0][0]

    listed = _cli("ledger", "unknown", RUN_ID, "--db-url", db)
    assert listed.exit_code == 0, listed.output
    assert entry_id in listed.output and "elevenlabs" in listed.output

    # A decision needs a name and evidence; nothing is assumed.
    missing = _cli("ledger", "settle", RUN_ID, entry_id, "--not-charged", "--db-url", db)
    assert missing.exit_code != 0
    assert [state for _, state, _ in _entries(db)] == ["RECONCILING"]

    settled = _cli(
        "ledger",
        "settle",
        RUN_ID,
        entry_id,
        "--not-charged",
        "--by",
        "Raza",
        "--evidence",
        "ElevenLabs history shows no request at 10:02",
        "--db-url",
        db,
    )
    assert settled.exit_code == 0, settled.output
    assert [state for _, state, _ in _entries(db)] == ["FAILED"]

    retried = _attempt(db, sent, env, "answer")
    assert json.loads(retried.stdout.strip().splitlines()[-1])["result"] == "sent_ok"
    assert _sends(sent) == 2
    states = [state for _, state, _ in _entries(db)]
    assert states == ["FAILED", "SETTLED"]


def test_operator_records_a_charge_and_the_call_is_not_paid_again_unless_asked(
    tmp_path: Path,
) -> None:
    db, sent, env = _crash_once(tmp_path)
    entry_id = _entries(db)[0][0]

    charged = _cli(
        "ledger",
        "settle",
        RUN_ID,
        entry_id,
        "--charged-cents",
        "40",
        "--by",
        "Raza",
        "--evidence",
        "invoice line 7",
        "--db-url",
        db,
    )
    assert charged.exit_code == 0, charged.output
    assert _entries(db)[0][1:] == ("SETTLED", 40)

    # The answer was lost, so the call cannot be reused; it is still not resent.
    blocked = _attempt(db, sent, env, "answer")
    outcome = json.loads(blocked.stdout.strip().splitlines()[-1])
    assert outcome["result"] == "refused", outcome
    assert "--pay-again" in outcome["message"]
    assert _sends(sent) == 1

    again = _cli(
        "ledger",
        "settle",
        RUN_ID,
        entry_id,
        "--pay-again",
        "--by",
        "Raza",
        "--evidence",
        "answer lost; paying for one new attempt",
        "--db-url",
        db,
    )
    assert again.exit_code == 0, again.output
    paid = _attempt(db, sent, env, "answer")
    assert json.loads(paid.stdout.strip().splitlines()[-1])["result"] == "sent_ok"
    assert _sends(sent) == 2
    # Both charges count against the caps.
    assert [(s, m) for _, s, m in _entries(db)] == [("SETTLED", 40), ("SETTLED", 40)]
    # And a third run reuses the saved answer instead of paying a third time.
    third = _attempt(db, sent, env, "answer")
    assert json.loads(third.stdout.strip().splitlines()[-1])["result"] == "sent_ok"
    assert _sends(sent) == 2


@pytest.mark.parametrize("flag", ["--charged-cents", "--not-charged"])
def test_settle_refuses_a_call_that_is_not_unknown(tmp_path: Path, flag: str) -> None:
    db, sent, env = _setup(tmp_path)
    _attempt(db, sent, env, "answer")
    entry_id = _entries(db)[0][0]
    args = ["ledger", "settle", RUN_ID, entry_id, flag]
    if flag == "--charged-cents":
        args.append("40")
    result = _cli(*args, "--by", "Raza", "--evidence", "x", "--db-url", db)
    assert result.exit_code != 0
    assert "not an unknown" in result.output
    assert _entries(db)[0][1] == "SETTLED"


def _result(proc: subprocess.CompletedProcess[str]) -> dict[str, str]:
    assert proc.stdout.strip(), proc.stderr
    return json.loads(proc.stdout.strip().splitlines()[-1])


def test_a_crashed_retry_of_a_long_key_is_found_and_not_sent_again(tmp_path: Path) -> None:
    # Stock keys can be longer than 65 characters (`openverse:` plus a full hash).
    long_key = "openverse:" + "ab12" * 16
    assert len(long_key) > 65
    db, sent, env = _setup(tmp_path)

    _result(_attempt(db, sent, env, "reject", long_key))  # HTTP 402: refused, not billed
    assert [s for _, s, _ in _entries(db)] == ["FAILED"]

    crashed = _attempt(db, sent, env, "crash", long_key)  # the retry dies in flight
    assert crashed.returncode == 17, crashed.stderr
    assert [s for _, s, _ in _entries(db)] == ["FAILED", "SUBMITTED"]
    assert _sends(sent) == 2

    resumed = _result(_attempt(db, sent, env, "answer", long_key))
    assert resumed["result"] == "refused", resumed
    assert resumed["type"] == "UNKNOWN_OUTCOME"
    assert _sends(sent) == 2, "the crashed retry was sent a second time"
    assert [s for _, s, _ in _entries(db)] == ["FAILED", "RECONCILING"]


def test_attempt_keys_fit_the_column_and_differ_for_different_calls() -> None:
    from vp.providers.http import attempt_stem

    a = "openverse:" + "0" * 63 + "1"
    b = "openverse:" + "0" * 63 + "2"
    assert attempt_stem(a) != attempt_stem(b)
    assert len(attempt_stem(a) + ":retry_99") <= 80
    assert attempt_stem("short:key") == "short:key"


def test_a_call_is_not_sent_when_its_submitted_record_cannot_be_saved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import httpx

    from vp.failures import PipelineFailure
    from vp.ledger.service import LedgerService
    from vp.profiles.targets import ResolvedTargets
    from vp.providers.http import ProviderHTTPClient

    db, _, env = _setup(tmp_path)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", env["VP_RUN_APPROVALS_DIR"])
    sends: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sends.append("sent")
        return httpx.Response(200, json={"ok": True}, headers={"x-cost-minor": "40"})

    engine = make_engine(db)
    try:
        with session_scope(engine) as session:
            LedgerService(session, ResolvedTargets(), job_id=RUN_ID)

            def disk_full() -> None:
                raise OSError("disk full")

            monkeypatch.setattr(session, "commit", disk_full)
            client = ProviderHTTPClient(
                allowed_hosts=("api.elevenlabs.io",),
                run_id=RUN_ID,
                transport=httpx.MockTransport(handler),
            )
            with pytest.raises(PipelineFailure, match="could not be saved"):
                client.request(
                    "POST",
                    "https://api.elevenlabs.io/v1/text-to-speech/x",
                    json_body={"text": "a"},
                    idempotency_key="job_crash_test:elevenlabs:save_fails",
                    estimated_minor=40,
                    provider_id="elevenlabs",
                )
            monkeypatch.undo()
    finally:
        engine.dispose()
    assert sends == []
