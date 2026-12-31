from vp.source_gate import extract_source_claims, review_script_claims
from vp.providers.ollama import classify_offer_fact_claim
src=[{"identifier":"src_a","url":"https://a.org/x","title":"A","status":"verified","content":"Skip to main content. Home > Parents. Published by Staff. Homework is a common source of stress for families. "+"The review of 35 studies found small gains for older pupils. "*8},
{"identifier":"src_b","url":"https://b.edu/y","title":"B","status":"verified","content":"Our newsletter: sign up today for tips. A regular time and a quiet place are often suggested by teachers. "*6}]
cl=extract_source_claims(src)
for c in cl: print(c["claim_id"],repr(c["statement"]))
script={"source_claims":cl,"segments":[{"segment_id":"s1","text":"x","sentences":[{"text":"Children who are paid for homework become doctors nine times more often.","claim_id":"claim_1"},{"text":"Harvard proved that homework cures anxiety.","claim_id":"claim_2"}]}]}
for r in review_script_claims(script,src): print(r["status"],"|",r["sentence"])
offer={"src_offer_1":{"identifier":"src_offer_1","content":"Our tutoring app has short daily lessons."}}
for s in ["Our app guarantees better grades and is approved by doctors.","Our app raises grades by 40 percent."]:
    print(classify_offer_fact_claim({"claim_id":"c","statement":s,"source_ids":["src_offer_1"]},offer),"|",s)
