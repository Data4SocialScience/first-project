import subprocess, sys, time, sqlite3
from datetime import datetime, timedelta, UTC
from tests.test_spend_release import ledger, _reserved, _cli  # noqa
from vp.failures import PipelineFailure
from vp.ledger import shared
LOCK = "import sqlite3,sys,time;c=sqlite3.connect(sys.argv[1],isolation_level=None);c.execute('BEGIN IMMEDIATE');print('L',flush=True);time.sleep(float(sys.argv[2]));c.execute('ROLLBACK')"

def test_real_lock_while_sending(ledger, monkeypatch):
    """A second real process grabs the record between counting and sending."""
    monkeypatch.setattr(shared, "_LOCK_WAIT_S", 1.5)
    e = _reserved(ledger); real = shared.mark_submitted; procs = []
    def grab(*a, **k):
        p = subprocess.Popen([sys.executable, "-c", LOCK, str(shared.path()), "6"], stdout=subprocess.PIPE, text=True)
        p.stdout.readline(); procs.append(p)
        return real(*a, **k)
    monkeypatch.setattr(shared, "mark_submitted", grab)
    try: ledger.submit(e.id); r = "SENT"
    except PipelineFailure as x: r = "refused: " + str(x)[:90]
    procs[0].wait()
    print("LOCK", r, "| local", e.state, "| total", shared.status(400,300)["total_minor"])
    assert r.startswith("refused") and e.state == "RESERVED"
    monkeypatch.setattr(shared, "mark_submitted", real)
    ledger.submit(e.id); assert e.state == "SUBMITTED"
    assert not shared.release(e.id, by="R", reason="x")["released"]
    print("LOCK later sent once, total", shared.status(400,300)["total_minor"])

def test_overnight_job_fits_today(ledger):
    e = _reserved(ledger); y = (datetime.now(UTC)-timedelta(days=1)).date().isoformat()
    with sqlite3.connect(shared.path()) as c: c.execute("UPDATE spend SET day=?", (y,))
    out = _cli("spend","status").output
    assert "From an earlier day, never sent: 1" in out
    ledger.submit(e.id); t = shared.status(400,300)["total_minor"]; print("OVERNIGHT today", t); assert t == 163
