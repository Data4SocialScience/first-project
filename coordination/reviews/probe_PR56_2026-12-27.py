import sqlite3, threading
from datetime import datetime, timedelta, UTC
import pytest
from typer.testing import CliRunner
from tests.test_spend_release import ledger, _reserved, _cli  # noqa
from vp.failures import PipelineFailure
from vp.ledger import shared

def total(): return shared.status(400,300)["total_minor"]

def test_p1_sent_though_record_not_updated(ledger, monkeypatch, capsys):
    e=_reserved(ledger)
    real=shared._connect; n={"c":0}
    def flaky(*a,**k):
        n["c"]+=1
        # kill check(1), count again(2) succeed; the SUBMITTED update(3) hits a lock
        if n["c"]==3: raise sqlite3.OperationalError("database is locked")
        return real(*a,**k)
    monkeypatch.setattr(shared,"_connect",flaky)
    refused=False
    try: ledger.submit(e.id)
    except PipelineFailure as x: refused=True; print("REFUSED",x)
    monkeypatch.setattr(shared,"_connect",real)
    print("P1 local",e.state,"refused",refused,"calls",n["c"])
    print(_cli("spend","status").output[-420:])
    r=_cli("spend","release",e.id,"--by","Raza","--reason","listed as never sent")
    print("P1 release exit",r.exit_code,r.output[:120],"total",total())

def test_p2_reserved_yesterday_sent_today(ledger):
    e=_reserved(ledger)
    y=(datetime.now(UTC)-timedelta(days=1)).date().isoformat()
    with sqlite3.connect(shared.path()) as c: c.execute("UPDATE spend SET day=?",(y,))
    shared.reserve(entry_key="o",job_id="j2",provider_id="openai",amount_minor=390,daily_cap_minor=400)
    try: ledger.submit(e.id); out=e.state
    except PipelineFailure as x: out="refused "+str(x)[:60]
    print("P2",out,"today's total",total(),"-> really sent today",390+163 if e.state=="SUBMITTED" else 390)

def test_p3_refused_then_status_and_resume_twice(ledger):
    e=_reserved(ledger)
    for i in range(3):
        shared.set_kill_switch(True,reason="s",by="R")
        with pytest.raises(PipelineFailure): ledger.submit(e.id)
        print("P3 refused",i,total())
        shared.set_kill_switch(False,reason="s",by="R")
    ledger.submit(e.id); print("P3 sent",total())
    ledger.settle(e.id,actual_minor=150,evidence="x"); print("P3 settled",total())
    print("P3 release settled",shared.release(e.id,by="R",reason="x")["released"],total())

def test_p4_parallel_release_and_reserve(ledger):
    shared.reserve(entry_key="s",job_id="j",provider_id="p",amount_minor=300,daily_cap_minor=400)
    bad=[];
    def rel():
        for _ in range(15): shared.release("s",by="R",reason="x")
    def res(k):
        for _ in range(15):
            try: shared.reserve(entry_key=k,job_id="j",provider_id="p",amount_minor=300,daily_cap_minor=400)
            except PipelineFailure: pass
            t=total()
            if t>400: bad.append(t)
    ts=[threading.Thread(target=rel)]+[threading.Thread(target=res,args=(k,)) for k in("s","t")]
    [t.start() for t in ts];[t.join() for t in ts]; print("P4 over cap",bad,"total",total())

def test_p5_no_record(ledger, monkeypatch, tmp_path):
    e=_reserved(ledger); monkeypatch.setattr(shared,"SPEND_DB_PATH",tmp_path/"none"/"x.db")
    with pytest.raises(PipelineFailure) as x: ledger.submit(e.id)
    print("P5",str(x.value)[:80],e.state)
