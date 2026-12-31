"""My own eye on small preview pictures (Visuals lead, 30 December 2026); no model, not the owner."""
import json
robots="88223 3372 108604 8197 105760 676 53375 2791670 4904915 7925618".split()
chat="168485 170305 168312".split()
code="4733 120 1021 371021 136268 1625 110273 215189 171 924920 136264".split()
servers="377885 377880 377882 377884 377883 14907 14900".split()
graphics="100218 79581 176794 172170 172156 23132 209409 203986".split()
S={}
def give(shot,score,ids):
    for i in ids.split() if isinstance(ids,str) else ids: S.setdefault(f'scene_{shot}',{})[i]=score
give(1,7,'88223 3372 108604 148867'); give(1,5,'8197 53375 110924')
give(2,8,'4122'); give(2,7,'143381')
give(3,7,'108604 8197 105760'); give(3,4,'88223 3372 215470')
give(4,8,'371022'); give(4,7,'371019'); give(4,2,'40818')
give(5,7,'88223 144016 143379'); give(5,3,'3372 141581 2791670 4904915 7925618')
give(7,7,'272519 110924'); give(7,6,'219130 42489 124042'); give(7,3,'34617 141672 4737')
give(8,8,'168485 170305'); give(8,7,'169446 154835'); give(8,6,'47743 3172 90'); give(8,3,'42408 64594 119817')
give(9,7,'371021 136268 215189 136264 1625'); give(9,6,'4733 120 1021 1657'); give(9,3,'41263 52823')
give(11,7,'131457 155596'); give(11,3,'118595')
give(12,4,'5241968'); give(13,7,'4733 120 171 110273 308076 1625'); give(13,6,'308077 14912 148596'); give(13,3,'40353 349089 201625')
give(14,7,'377880 377885 377882 377884 377883 14907'); give(14,3,'1191 924920 2137340')
give(15,5,'2340'); give(16,7,'676 88223 108604 105760'); give(16,5,'41820 3372 8197 3132'); give(16,2,'53375 88777')
give(17,6,'849820'); give(17,4,'27091 40353 142528 49813'); give(18,7,'49808 49816'); give(18,6,'49814 168485 4099432'); give(18,3,'100218 79581 49813 1822458 1807543')
# These sentences speak about AI itself (1-6, 16-18) or about algorithms and data (13-15).
for n in (1,2,3,4,5,6,16,17,18):
    for i in "88223 108604 105760 676 4904915 168485 170305 168312".split(): S.setdefault(f"scene_{n}",{}).setdefault(i,7 if i!="676" else 6)
for n in (13,14,15):
    for i in "4733 120 171 1625 377880 377885 14907 371021".split(): S.setdefault(f"scene_{n}",{}).setdefault(i,7)
# Second look, 30 December 13:58: the 93 clips that nobody had judged (previews on two sheets). Nearly all are
# servers, code, gyms and clip art, offered for sentences about offices, women and villages: 2 unless named here.
for n in (16,17,18): give(n,7,"105759")
give(10,5,"593296"); give(12,5,"593296"); give(10,4,"174004"); give(12,4,"38081"); give(4,4,"171 110273 14912 377885")
give(8,6,"197 107425"); give(8,5,"65404 184220"); give(7,5,"65404"); give(9,6,"42305 31392"); give(17,5,"8197 268230"); give(17,4,"41820 120"); give(18,4,"120 8197 136268")
for shot,clips in json.load(open("looked_at_2.json")).items():
    for i in clips: S.setdefault(shot,{}).setdefault(i,2)
import sys
strict=robots+chat+graphics; wide=strict+code+servers
json.dump({"scores":S,"sees":{c:1 for c in (strict if 'strict' in sys.argv else wide)},"wide":wide,"strict":strict,"drawn":graphics+"14912 36503 3605115 2658318".split(),"names":["168485","170305","168312","3372"]},open('by_hand.json','w'))
