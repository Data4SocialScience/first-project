import sys; sys.stdout.reconfigure(encoding="utf-8")
from vp.source_gate import *
from vp.source_gate import _plain
from vp.providers.ollama import extract_atomic_claims, split_sentence_into_clauses, drop_unsupported_clauses
src=[{"content":"Sales rose to 1,200,000 units — “a record”, said the CEO. Homework never cures anxiety. Price: 5.30 dollars; ۱۲۳ روپے. Rs 1,20,000."}]
for q in ["a record said the CEO","Homework cures anxiety","Homework ... cures anxiety","Sales rose to 1200000 units","sales rose","never cures anxiety"," ","record” said the ceo"]:
    print("quote",repr(q),quote_is_in_source(q,src))
for t in ["1,200,000","۱۲۳","1.50","09","2024, 2025","5.30","1,20,000","24/7","-5%","COVID-19","½","١٢٫٥","10,12,15"]:
    print("num",t,numbers_in(t))
def pieces(**k): return [(p["text"],p["listed"]) for p in spoken_pieces(k)]
print(pieces(text="A true one. A false one.",sentences=[{"sentence":"A true one"}]))
print(pieces(text="A true one and more.",sentences=[{"sentence":"A true one"}]))
print(pieces(text="",sentences=[{"sentence":"X y z"}]), pieces(text="",sentences=[]), pieces(text="!!!"))
print(pieces(text="پہلا جملہ۔ دوسرا جملہ۔",sentences=[{"text":"پہلا جملہ۔"}]))
print(pieces(text="Yes. No.",sentences=({"sentence":"Yes. No."},)))
print(split_sentence_into_clauses("Our app is safe, and doctors approve"), split_sentence_into_clauses("However, prices fell by five percent, but wages rose by ten percent."))
# flow: refused sentence stripped from text, sentences list left behind
segs=[{"segment_id":"s","text":"True thing is here. Harvard proved it.","claim_id":"claim_1","sentences":[{"sentence":"True thing is here.","claim_id":"claim_1"},{"sentence":"Harvard proved it.","claim_id":"claim_1"}]}]
out=drop_unsupported_clauses(segs,[{"statement":"Harvard proved it.","sentence":"Harvard proved it."}]); print(out[0]["text"],pieces(**out[0]))
print(review_script_claims({"source_claims":[{"claim_id":"claim_1"}],"segments":out},[]))
