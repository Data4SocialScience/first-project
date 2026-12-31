import sys
from pathlib import Path
from vp.ledger import shared
shared.SPEND_DB_PATH = Path(sys.argv[1]) / "not_there" / "spend.db"
try:
    print("no record on this computer ->", shared.is_test_run("job_x"))
except Exception as e:
    print("no record on this computer ->", type(e).__name__, str(e)[:160])
print("made one by itself:", shared.SPEND_DB_PATH.exists())
