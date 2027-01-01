"""The daily cap and the kill switch count every session together (Batch A item 5).

Each one-prompt session has its own job database. Before 24 Dec 2026 the $75
daily cap and the kill switch only saw spend inside that database, so two
sessions never saw each other's spend.
"""

from __future__ import annotations

import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from vp.db.base import Base
from vp.db.models import Job
from vp.db.session import make_engine, session_scope
from vp.failures import FailureType, PipelineFailure
from vp.ids import new_id
from vp.ledger import shared
from vp.ledger.service import LedgerService
from vp.profiles.targets import load_targets_document, resolve_targets

ROOT = Path(__file__).resolve().parents[1]


def _targets():
    return resolve_targets(load_targets_document(ROOT / "config" / "targets.yaml"), fmt="long_form")


def _session_db(tmp_path: Path, name: str):
    """One session = its own job database, as the one-prompt driver makes."""
    engine = make_engine(f"sqlite:///{(tmp_path / f'{name}.db').as_posix()}")
    Base.metadata.create_all(engine)
    return engine


def _reserve(session, ledger: LedgerService, job: str, amount: int, provider: str = "openai"):
    entry = ledger.estimate(
        tenant_id="tenant_default",
        job_id=job,
        provider_id=provider,
        estimated_minor=amount,
        currency="USD",
        idempotency_key=new_id("idem"),
    )
    return ledger.reserve(entry.id)


def test_two_sessions_share_one_daily_cap_and_one_kill_switch(tmp_path: Path) -> None:
    a, b = _session_db(tmp_path, "session_a"), _session_db(tmp_path, "session_b")
    try:
        with session_scope(a) as sa, session_scope(b) as sb:
            sa.add(Job(id="job_a", tenant_id="tenant_default", format="long_form"))
            sb.add(Job(id="job_b", tenant_id="tenant_default", format="long_form"))
            sa.flush()
            sb.flush()
            la, lb = LedgerService(sa, _targets()), LedgerService(sb, _targets())
            _reserve(sa, la, "job_a", 250)  # $2.50 in session A
            # $2.51 in session B: each is under its $3.00 video cap, but the day
            # would reach $5.01 across both sessions, one cent more than its $5.00.
            with pytest.raises(PipelineFailure, match="global daily spend cap") as exc:
                _reserve(sb, lb, "job_b", 251)
            assert exc.value.failure_type is FailureType.BUDGET_BLOCKED
            # Session A is stopped too, by the same kill switch: nothing more is sent.
            assert la.kill_switch_enabled() and lb.kill_switch_enabled()
            small = _reserve(sa, la, "job_a", 1)
            with pytest.raises(PipelineFailure, match="kill switch"):
                la.submit(small.id)
    finally:
        a.dispose()
        b.dispose()
    # 250, not 251: the attempt the kill switch refused was never sent, so its
    # cent goes straight back to the day (tests/test_spend_release.py).
    assert shared.status(400, 300)["total_minor"] == 250


_RESERVE_ONE = r"""
import sys
from pathlib import Path
import vp.ledger.shared as shared
from vp.failures import PipelineFailure
shared.SPEND_DB_PATH = Path(sys.argv[1])
try:
    shared.reserve(entry_key=sys.argv[2], job_id=sys.argv[2], provider_id="openai",
                   amount_minor=60, daily_cap_minor=400)
    print("reserved")
except PipelineFailure as exc:
    print("refused")
"""


def test_eight_processes_at_once_cannot_pass_the_cap_together() -> None:
    procs = [
        subprocess.Popen(
            [sys.executable, "-c", _RESERVE_ONE, str(shared.SPEND_DB_PATH), f"job_{i}"],
            stdout=subprocess.PIPE,
            text=True,
        )
        for i in range(8)
    ]
    outcomes = [p.communicate(timeout=120)[0].strip() for p in procs]
    # 6 x 60 = 360 fits under 400; a 7th would make 420.
    assert outcomes.count("reserved") == 6, outcomes
    assert shared.status(400, 300)["total_minor"] == 360


def test_a_missing_record_refuses_spending(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(shared, "SPEND_DB_PATH", tmp_path / "nowhere" / "spend.db")
    with pytest.raises(PipelineFailure, match="unavailable \\(missing\\)") as exc:
        shared.reserve(
            entry_key="k", job_id="j", provider_id="openai", amount_minor=10, daily_cap_minor=400
        )
    assert "vp spend init" in str(exc.value)
    assert shared.kill_switch_enabled() is True  # unreadable counts as on
    # A free (zero) reservation is not spending and needs no record.
    assert (
        shared.reserve(
            entry_key="k0", job_id="j", provider_id="ollama", amount_minor=0, daily_cap_minor=400
        )
        == 0
    )


def test_a_locked_record_refuses_spending(monkeypatch) -> None:
    monkeypatch.setattr(shared, "_LOCK_WAIT_S", 0.2)
    holder = sqlite3.connect(shared.SPEND_DB_PATH, isolation_level=None)
    holder.execute("BEGIN EXCLUSIVE")
    try:
        with pytest.raises(PipelineFailure, match="locked or unwritable"):
            shared.reserve(
                entry_key="k",
                job_id="j",
                provider_id="openai",
                amount_minor=10,
                daily_cap_minor=400,
            )
    finally:
        holder.execute("ROLLBACK")
        holder.close()


def test_a_damaged_record_refuses_spending(monkeypatch, tmp_path: Path) -> None:
    bad = tmp_path / "spend.db"
    bad.write_bytes(b"not a database at all" * 100)
    monkeypatch.setattr(shared, "SPEND_DB_PATH", bad)
    with pytest.raises(PipelineFailure, match="unavailable"):
        shared.reserve(
            entry_key="k", job_id="j", provider_id="openai", amount_minor=10, daily_cap_minor=400
        )


def test_settled_and_refused_calls_update_the_shared_total(session) -> None:
    session.add(Job(id="job_s", tenant_id="tenant_default", format="long_form"))
    session.flush()
    ledger = LedgerService(session, _targets())
    paid = _reserve(session, ledger, "job_s", 100)
    ledger.submit(paid.id)
    ledger.settle(paid.id, actual_minor=37, evidence="usage")
    refused = _reserve(session, ledger, "job_s", 50)
    ledger.submit(refused.id)
    ledger.fail(refused.id, reason="HTTP 402, not billed")
    assert shared.status(400, 300)["total_minor"] == 37


def test_a_paid_call_without_a_job_ledger_still_counts(monkeypatch, tmp_path: Path) -> None:
    import json

    import httpx

    from vp.providers.http import ProviderHTTPClient

    approvals = tmp_path / "run_approvals"
    approvals.mkdir()
    (approvals / "run_noledger.json").write_text(
        json.dumps({"max_budget_minor": 300, "expires_at": "2099-01-01T00:00:00Z"}),
        encoding="utf-8",
    )
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals))
    LedgerService.clear_registry()
    client = ProviderHTTPClient(
        allowed_hosts=("api.example.com",),
        run_id="run_noledger",
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={}, headers={"x-cost-minor": "12"})
        ),
    )
    client.request("POST", "https://api.example.com/x", json_body={}, estimated_minor=20)
    assert shared.status(400, 300)["total_minor"] == 12
    shared.set_kill_switch(True, reason="owner pause", by="Raza")
    with pytest.raises(PipelineFailure, match="kill switch"):
        client.request("POST", "https://api.example.com/y", json_body={}, estimated_minor=20)


def _cli(*args: str):
    from vp.cli import app

    return CliRunner().invoke(app, list(args), catch_exceptions=False)


def test_owner_sees_and_resets_the_kill_switch() -> None:
    shared.set_kill_switch(True, reason="daily cap $4.00 reached", by="ledger")
    status = _cli("spend", "status")
    assert status.exit_code == 0
    assert "Day (UTC)" in status.output and "Kill switch:      ON" in status.output
    assert "daily cap $4.00 reached" in status.output

    refused = _cli("spend", "kill-switch", "off")
    assert refused.exit_code != 0  # needs a name and a reason
    assert shared.kill_switch_enabled()

    done = _cli("spend", "kill-switch", "off", "--by", "Raza", "--reason", "checked invoices")
    assert done.exit_code == 0, done.output
    assert not shared.kill_switch_enabled()
    assert "Kill switch:      off" in _cli("spend", "status").output


def test_init_creates_the_record_once(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(shared, "SPEND_DB_PATH", tmp_path / "home" / ".vp" / "spend.db")
    assert _cli("spend", "init").exit_code != 0  # needs the owner's name
    first = _cli("spend", "init", "--by", "Raza")
    assert first.exit_code == 0 and "Created" in first.output
    again = _cli("spend", "init", "--by", "Raza")
    assert "Already present" in again.output


def test_the_status_line_says_what_is_left_and_which_day() -> None:
    shared.reserve(
        entry_key="k", job_id="j", provider_id="openai", amount_minor=62, daily_cap_minor=400
    )
    line = shared.status_line(400, 300)
    assert "UTC day" in line and "all sessions" in line
    assert "$0.62 of $4.00, $3.38 left" in line


_EXPECTED_PLACE = {
    "win32": Path("C:/ProgramData/content-engine/spend.db"),
    "darwin": Path("/Library/Application Support/content-engine/spend.db"),
}


def _place_for_this_system() -> Path:
    return _EXPECTED_PLACE.get(sys.platform, Path("/var/lib/content-engine/spend.db"))


def test_the_record_is_one_place_for_the_whole_computer() -> None:
    """One record per computer, not one per account (evaluator finding 4)."""
    place = shared.fixed_record_path()
    assert place == _place_for_this_system()
    # Nothing in it names an account, so two Windows users cannot get $4.00 each.
    assert Path.home().name.lower() not in str(place).lower()


_PRINT_PLACE = "import vp.ledger.shared as s; print(s.SPEND_DB_PATH)"


def test_the_record_location_is_not_taken_from_the_environment(tmp_path: Path) -> None:
    """The place does not move when every variable it could follow is moved.

    Before 27 Dec 2026 this was `Path.home() / ".vp" / "spend.db"`, and
    `Path.home()` reads `USERPROFILE` on Windows, so the record followed it: a
    second `vp spend init` elsewhere gave a fresh $4.00 and a fresh kill switch
    on the same day. The old test set `VP_SPEND_DB`, which the code never read,
    and compared the implementation with itself, so it could not fail.

    A child process is used because the place is worked out when the module is
    first imported.
    """
    import os

    elsewhere = tmp_path / "fakehome"
    elsewhere.mkdir()
    env = dict(os.environ)
    for name in (
        "USERPROFILE",
        "HOME",
        "HOMEDRIVE",
        "HOMEPATH",
        "APPDATA",
        "LOCALAPPDATA",
        "PROGRAMDATA",
        "ALLUSERSPROFILE",
        "VP_SPEND_DB",
    ):
        env[name] = str(elsewhere)
    done = subprocess.run(
        [sys.executable, "-c", _PRINT_PLACE],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
        check=True,
    )
    printed = Path(done.stdout.strip())
    assert printed == _place_for_this_system(), done.stdout
    assert str(elsewhere) not in str(printed)


def test_nothing_is_spent_when_the_record_cannot_be_written(shared_spend_record: Path) -> None:
    """A record this account cannot write refuses spending and says what to do."""
    import stat

    shared_spend_record.chmod(stat.S_IREAD)
    try:
        assert shared.write_access_problem()
        with pytest.raises(PipelineFailure, match="locked or unwritable") as exc:
            shared.reserve(
                entry_key="k",
                job_id="j",
                provider_id="openai",
                amount_minor=60,
                daily_cap_minor=400,
            )
        assert exc.value.failure_type is FailureType.BUDGET_BLOCKED
        if sys.platform == "win32":
            assert "icacls" in str(exc.value)
    finally:
        shared_spend_record.chmod(stat.S_IWRITE | stat.S_IREAD)


def test_a_session_stops_when_its_cap_does_not_fit_what_is_left(capsys) -> None:
    from vp.session_driver import _spend_today_problem

    shared.reserve(
        entry_key="k", job_id="j", provider_id="openai", amount_minor=400, daily_cap_minor=500
    )
    problem = _spend_today_problem(200, "long_form")
    assert problem and "$1.00 left today" in problem
    assert "Spend today (UTC day" in capsys.readouterr().out
    assert _spend_today_problem(100, "long_form") is None
