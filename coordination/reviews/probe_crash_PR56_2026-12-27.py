import sqlite3
from datetime import datetime, timedelta, UTC
from tests.test_spend_release import ledger, _reserved  # noqa
from vp.ledger import shared
def test_crash_then_next_day(ledger):
    e = _reserved(ledger)
    shared.mark_submitted(e.id, daily_cap_minor=400)   # crash here: job database still says RESERVED
    y = (datetime.now(UTC)-timedelta(days=1)).date().isoformat()
    with sqlite3.connect(shared.path()) as c: c.execute("UPDATE spend SET day=?", (y,))
    shared.reserve(entry_key="o", job_id="j", provider_id="openai", amount_minor=390, daily_cap_minor=400)
    try: ledger.submit(e.id); r="SENT"
    except Exception as x: r="refused "+str(x)[:80]
    print("CRASH", r, "local", e.state, "today", shared.status(400,300)["total_minor"])
