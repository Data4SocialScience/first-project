p='roles/TURNS_AND_BUDGET.md'; s=open(p,encoding='utf-8').read()
def r(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a); s=s.replace(a,b)
r("- A real person's face or voice: signed permission first.\n",
"""- **Test phase (owner, decision 19, 28 Dec):** the owner's "run the test" in a lead's chat is the only yes needed. The lead starts at once: no signed paper, no second yes, no separate go from the coordinator, no approval file from the owner. The lead writes the approval record itself, with the owner's words and the date, and never calls it signed. If something is missing, the lead asks the owner for everything in one message.
- **Unchanged:** $4.00 a day, $3.00 a video, $10.00 for all tests, the amounts below, the shared spend record. Nothing from a test is published. Real videos and everything for clients: both approvals and the signed permission are back when the owner says production starts.
- Look before a paid test: no full test of the coordinator and no other paid run may be going (note in `reviews/LOG.md`).
""")
r("scores looked up; written permission of the person shown; Hugging Face login","\"run the test\" from the owner")
r("the lips result; a person with written permission","the lips result; a photo and a head-movement video; \"run the test\" from the owner")
r("- **Costs money, never without the coordinator's go and the owner's yes for that amount:** every job","- **Costs money, only after the owner's \"run the test\" and within the amounts above:** every job")
r("make it public or upload a real person's picture, video or voice without that person's written permission.","or make it public. In production a real person's picture, video or voice needs that person's written permission; private tests: decision 19.")
r("The owner approves one total amount for them first.","The owner's \"run the test\" starts them (decision 19), within the spending limits.")
open(p,'w',encoding='utf-8',newline='').write(s)
