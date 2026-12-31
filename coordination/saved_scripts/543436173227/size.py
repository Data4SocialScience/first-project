import sqlite3,sys
c=sqlite3.connect(sys.argv[1])
for (n,) in c.execute("select name from sqlite_master where type='table'"):
    print(n, c.execute(f"select count(*) from {n}").fetchone()[0], [r[1] for r in c.execute(f"pragma table_info({n})")])
