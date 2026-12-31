from vp.session_driver import parse_dollars
for t in ("0","0.00","$0","1.50","2"): print(repr(t), "->", parse_dollars(t))
