"""P0 remediation test suite (F01, F02, F03).

Working rule 1: Failing test first.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import httpx
import pytest

from vp.failures import FailureType, PipelineFailure
from vp.ledger.service import LedgerService
from vp.profiles.targets import ResolvedTargets
from vp.providers.http import ProviderHTTPClient, run_approval

REPO_ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# F01: Renderer package committed and .gitignore integrity
# ---------------------------------------------------------------------------


def test_f01_gitignore_does_not_ignore_media_package() -> None:
    """src/vp/media and its files must NOT be ignored by .gitignore."""
    media_file = REPO_ROOT / "src" / "vp" / "media" / "ffmpeg.py"
    res = subprocess.run(
        ["git", "check-ignore", "-v", str(media_file)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    # If git check-ignore matches, returncode is 0. It MUST NOT match (returncode 1).
    assert res.returncode == 1, (
        f"src/vp/media/ffmpeg.py is still ignored by .gitignore:\n{res.stdout}"
    )


def test_f01_media_package_tracked_in_git() -> None:
    """src/vp/media files must be tracked in the git index."""
    res = subprocess.run(
        ["git", "ls-files", "src/vp/media"],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    tracked_files = [line.strip() for line in res.stdout.strip().splitlines() if line.strip()]
    expected = {
        "src/vp/media/__init__.py",
        "src/vp/media/captions.py",
        "src/vp/media/ffmpeg.py",
        "src/vp/media/interchange.py",
        "src/vp/media/renderer.py",
    }
    assert expected.issubset(set(tracked_files)), (
        f"Missing files in git index: {expected - set(tracked_files)}"
    )


# ---------------------------------------------------------------------------
# F02: Spend control in paid-call path (run_id required, kill switch, budget)
# ---------------------------------------------------------------------------


def test_f02_missing_run_id_refused_under_allow_listed(monkeypatch: pytest.MonkeyPatch) -> None:
    """When network policy is allow_listed, missing run_id must be strictly refused."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    client = ProviderHTTPClient(
        allowed_hosts=("example.api.local",),
        run_id=None,
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"ok": True})),
    )
    with pytest.raises(PipelineFailure) as exc_info:
        client.request("POST", "https://example.api.local/v1/paid", json_body={"test": 1})
    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert "run_id is required" in exc_info.value.message


def test_f02_kill_switch_blocks_paid_call(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """When kill switch is enabled, paid calls must be blocked before sending."""
    from sqlalchemy.orm import Session

    from vp.db.models import Base
    from vp.db.session import make_engine

    engine = make_engine(f"sqlite:///{(tmp_path / 'ks.db').as_posix()}")
    Base.metadata.create_all(engine)
    session = Session(engine)

    targets = ResolvedTargets(
        cost_cap_short_minor=500,
        cost_cap_long_minor=1500,
        daily_spend_cap_minor=7500,
        currency="USD",
    )
    ledger = LedgerService(session, targets)
    ledger.set_kill_switch(True, reason="emergency test")
    session.commit()

    # Set up valid approval outside artifacts
    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")

    approval_file = approvals_dir / "run_ks.json"
    approval_file.write_text(
        json.dumps(
            {
                "provider": "example",
                "max_budget_minor": 1000,
                "currency": "USD",
                "purpose": "ks test",
                "approved_by": "owner",
                "expires_at": "2099-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )

    transport_saw: list[str] = []
    transport = httpx.MockTransport(
        lambda r: transport_saw.append(str(r.url)) or httpx.Response(200, json={})
    )

    client = ProviderHTTPClient(
        allowed_hosts=("example.api.local",),
        run_id="run_ks",
        transport=transport,
        ledger=ledger,
    )

    with pytest.raises(PipelineFailure) as exc_info:
        client.request("POST", "https://example.api.local/v1/paid", json_body={"i": 1})

    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert "kill switch active" in exc_info.value.message
    assert transport_saw == [], "No HTTP call should have been made to transport"


def test_f02_budget_amount_enforced(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Calls exceeding approval max_budget_minor must be blocked."""
    from sqlalchemy.orm import Session

    from vp.db.models import Base
    from vp.db.session import make_engine

    engine = make_engine(f"sqlite:///{(tmp_path / 'budget.db').as_posix()}")
    Base.metadata.create_all(engine)
    session = Session(engine)

    targets = ResolvedTargets(
        cost_cap_short_minor=500,
        cost_cap_long_minor=1500,
        daily_spend_cap_minor=7500,
        currency="USD",
    )
    ledger = LedgerService(session, targets)

    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")

    # Approval budget is only 1 minor unit ($0.01)
    approval_file = approvals_dir / "run_budget1.json"
    approval_file.write_text(
        json.dumps(
            {
                "provider": "example",
                "max_budget_minor": 1,
                "currency": "USD",
                "purpose": "budget test",
                "approved_by": "owner",
                "expires_at": "2099-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )

    transport_saw: list[str] = []
    transport = httpx.MockTransport(
        lambda r: (
            transport_saw.append(str(r.url))
            or httpx.Response(200, json={"ok": True}, headers={"x-cost-minor": "1"})
        )
    )

    client = ProviderHTTPClient(
        allowed_hosts=("example.api.local",),
        run_id="run_budget1",
        transport=transport,
        ledger=ledger,
    )

    # First call uses 1 minor unit
    call1 = client.request("POST", "https://example.api.local/v1/paid", json_body={"i": 1})
    assert call1.status == 200
    assert len(transport_saw) == 1

    # Second call should exceed 1 minor unit and be blocked
    with pytest.raises(PipelineFailure) as exc_info:
        client.request("POST", "https://example.api.local/v1/paid", json_body={"i": 2})

    assert exc_info.value.failure_type == FailureType.BUDGET_BLOCKED
    assert "budget" in exc_info.value.message.lower()
    assert len(transport_saw) == 1, "Transport should not see the blocked second call"


# ---------------------------------------------------------------------------
# F03: No self-written approvals and approval location outside artifacts/
# ---------------------------------------------------------------------------


def test_f03_no_standing_approvals_in_repo() -> None:
    """Neither artifacts/run_approvals nor run_approvals nor any working tree location
    may contain standing approval records (§4.2, NF03)."""
    checked_dirs = [
        REPO_ROOT / "artifacts" / "run_approvals",
        REPO_ROOT / "run_approvals",
    ]
    for d in checked_dirs:
        if d.exists():
            found = list(d.glob("*.json"))
            assert found == [], f"Found lingering standing approval files in {d}: {found}"


def test_f03_run_approval_rejects_artifacts_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """run_approval must never accept an approval file from inside artifacts/."""
    # Place a fake file inside artifacts/run_approvals
    fake_dir = tmp_path / "artifacts" / "run_approvals"
    fake_dir.mkdir(parents=True, exist_ok=True)
    fake_file = fake_dir / "eval_illegal.json"
    fake_file.write_text(
        json.dumps(
            {
                "provider": "test",
                "max_budget_minor": 100,
                "currency": "USD",
                "purpose": "illegal inside artifacts",
                "approved_by": "owner",
                "expires_at": "2099-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("VP_RUN_APPROVALS_DIR", raising=False)
    # When run_approvals is queried, any file under artifacts/ must NOT be treated as a valid owner approval
    rec = run_approval("eval_illegal")
    assert rec is None, "Approval records inside artifacts/ must be rejected"
