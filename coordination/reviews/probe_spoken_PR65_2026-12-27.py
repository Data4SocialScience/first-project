import sys
sys.stdout.reconfigure(encoding="utf-8")
from vp.voice.spoken import prepare
EN=["It costs $30-40 billion a year.","Rs. 300-500 crore were lost.","About 5-10% of $1.2 billion.","In 2023 2,500 people came; 1950 people died.","He paid 2024 rupees.","He paid 1999 dollars.","It rose to $117.50 a barrel.","A $5bn deal by Dec. 21, 2025.","COVID-19 and F-16 jets, 24/7.","Oil at $1.05 and 0.5% growth.","It is -5°C at 7:30 pm.","The 2-1 win.","It has 1,00,000 users.","$2 trillion-plus package","a $50 note","1.5M views, 3x more","Call 0300-1234567.","From 1947 to 1971.","9.6 million barrels","£1m prize","5 km/h"]
UR=["قیمت ۵۰٪ بڑھ گئی۔","قیمت 50% بڑھ گئی۔","قیمت 117 ڈالر سے تجاوز کر گئی۔","$1.2 ارب کا معاہدہ","Rs. 30-40 ارب","$30-40 ارب","2025ء میں 14 اگست کو","صبح 2:30 بجے","۱۹۴۷ میں","1.5 کروڑ لوگ","9ویں جماعت","21ویں صدی","1 مئی","روزانہ 3.5 لاکھ بیرل","IMF نے $7bn دیے"]
for lang,rows in (("en",EN),("ur",UR)):
    for r in rows:
        t=prepare(r,lang); un=[x.caption for x in t if x.unsure]
        assert " ".join(x.caption for x in t)==" ".join(r.split())
        print(lang,"|",r,"=>"," ".join(x.spoken for x in t),("  UNSURE "+str(un)) if un else "")
