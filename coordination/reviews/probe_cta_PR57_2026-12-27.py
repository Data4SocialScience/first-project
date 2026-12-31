import pytest
from tests.test_fact_check_reads_sources import _review, OFFER_SOURCES
@pytest.mark.parametrize("text",["Get 50% off today.","Call now and save 9000 rupees.","Order today, 100% cure guaranteed.","Visit fake-shop.com today."])
@pytest.mark.parametrize("kind",["cta","body"])
@pytest.mark.parametrize("src",[[],["src_offer_2"]])
def test_cta(tmp_path,monkeypatch,text,kind,src):
    got,sent=_review(tmp_path,monkeypatch,[{"segment_id":"s9","kind":kind,"text":text,"source_ids":src,"sentences":[{"text":text,"source_ids":src,"is_opinion":True}]}],lambda i,t:{"status":"opinion","source_ids":[],"quote":""},sources=OFFER_SOURCES,claim_ids=False,allow_search=False)
    print("CTA",kind,src,got,"asked" if sent else "not asked")
