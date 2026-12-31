"""Not committed. Platform's look at the day's limit with four questions at once."""
import time
from functools import partial
import httpx, pytest
from test_picture_questions import JOB, _reply, desk  # noqa: F401
from vp.failures import PipelineFailure
from vp.ledger import shared
from vp.providers.http import configured_daily_cap_minor
from vp.visuals import picture_questions
from vp.visuals.ahead import Ahead


# 3 cents left is the trial of 10:00. The others: hardly anything left, a little more, and
# five times the same, because threads do not always meet in the same order.
@pytest.mark.parametrize("again", range(5))
@pytest.mark.parametrize("left", [1, 2, 3, 6])
@pytest.mark.parametrize("at_once", [1, 4])
def test_day(desk, at_once, left, again):  # noqa: F811
    assert "ProgramData" not in str(shared.path())
    cap = configured_daily_cap_minor()
    shared.reserve(entry_key="other", job_id="another", provider_id="x", amount_minor=cap - left, daily_cap_minor=cap)
    sent = []
    desk.ctx.extra["http_transport"] = httpx.MockTransport(lambda r: (sent.append(1), time.sleep(0.1), _reply("yes", usage={"cost": 0.0025}))[2])
    ready, ahead = {}, Ahead(at_once)
    def ask(n): ready[n] = desk.ask(f"question {n}")[1]
    may = picture_questions.affordable(JOB)
    ahead.fetch([partial(ask, n) for n in range(8)][:may], 4)
    early, stop = len(ready), ""
    for n in range(8):
        try: ready.get(n) or ask(n)
        except PipelineFailure as exc: stop = exc.message[:90]; break
    print("\nLEFT", left, "AT ONCE", at_once, "| affordable", may, "| early", early, "| answered", len(ready), "of 8, sent", len(sent), "| kill switch", shared.kill_switch_enabled(), "|", stop)
