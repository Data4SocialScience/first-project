"""Where the places on the drawn map are. A name that is not here gets no map, never a guess."""

from __future__ import annotations

# English names, Urdu names: degrees east, degrees north. A country stands for its middle.
_TABLE = """
pakistan|پاکستان: 69.5 30.0
lahore|لاہور: 74.3 31.5
karachi|کراچی: 67.0 24.9
islamabad|اسلام آباد: 73.1 33.7
rawalpindi|راولپنڈی: 73.0 33.6
peshawar|پشاور: 71.5 34.0
quetta|کوئٹہ: 67.0 30.2
multan|ملتان: 71.5 30.2
faisalabad|فیصل آباد: 73.1 31.4
sialkot|سیالکوٹ: 74.5 32.5
gujranwala|گوجرانوالہ: 74.2 32.2
hyderabad|حیدرآباد: 68.4 25.4
gwadar|گوادر: 62.3 25.1
gilgit|گلگت: 74.3 35.9
skardu|سکردو,اسکردو: 75.6 35.3
swat|سوات: 72.4 34.8
murree|مری: 73.4 33.9
muzaffarabad|مظفرآباد: 73.5 34.4
punjab|پنجاب: 72.7 31.0
sindh|سندھ: 68.5 26.0
balochistan|بلوچستان: 65.5 28.5
kashmir|کشمیر: 75.0 34.0
india|بھارت,انڈیا,ہندوستان: 79.0 22.5
delhi,new delhi|دہلی,نئی دہلی,دلی: 77.2 28.6
mumbai|ممبئی: 72.9 19.1
bangladesh|بنگلہ دیش: 90.3 23.8
dhaka|ڈھاکہ: 90.4 23.8
afghanistan|افغانستان: 66.0 33.8
kabul|کابل: 69.2 34.5
iran|ایران: 53.7 32.4
tehran|تہران: 51.4 35.7
iraq|عراق: 43.7 33.2
baghdad|بغداد: 44.4 33.3
saudi arabia|سعودی عرب: 45.0 24.0
makkah,mecca|مکہ: 39.8 21.4
madinah,medina|مدینہ: 39.6 24.5
riyadh|ریاض: 46.7 24.7
jeddah|جدہ: 39.2 21.5
dubai|دبئی: 55.3 25.2
abu dhabi|ابوظہبی: 54.4 24.5
uae,united arab emirates|متحدہ عرب امارات,امارات: 54.3 24.0
qatar|قطر: 51.2 25.3
kuwait|کویت: 47.9 29.3
oman|عمان: 57.0 21.5
yemen|یمن: 47.5 15.8
syria|شام: 38.5 35.0
lebanon|لبنان: 35.9 33.9
israel|اسرائیل: 34.9 31.4
palestine|فلسطین: 35.2 31.9
gaza|غزہ: 34.4 31.5
jerusalem|یروشلم,بیت المقدس: 35.2 31.8
turkey,türkiye|ترکی,ترکیہ: 35.0 39.0
istanbul|استنبول: 29.0 41.0
ankara|انقرہ: 32.9 39.9
egypt|مصر: 30.0 26.5
cairo|قاہرہ: 31.2 30.0
libya|لیبیا: 17.2 26.3
morocco|مراکش: -6.3 32.0
algeria|الجزائر: 2.6 28.0
sudan|سوڈان: 30.0 15.5
ethiopia|ایتھوپیا: 39.6 8.6
somalia|صومالیہ: 45.9 5.5
kenya|کینیا: 37.9 0.5
nigeria|نائیجیریا: 8.1 9.6
south africa|جنوبی افریقہ: 24.7 -29.0
russia|روس: 60.0 58.0
moscow|ماسکو: 37.6 55.8
ukraine|یوکرین: 31.2 48.8
kyiv,kiev|کیف: 30.5 50.5
germany|جرمنی: 10.4 51.1
berlin|برلن: 13.4 52.5
france|فرانس: 2.5 46.6
paris|پیرس: 2.35 48.9
italy|اٹلی: 12.5 42.8
rome|روم: 12.5 41.9
spain|اسپین,سپین: -3.6 40.2
portugal|پرتگال: -8.0 39.6
greece|یونان: 22.5 39.3
poland|پولینڈ: 19.4 52.1
netherlands,holland|نیدرلینڈز,ہالینڈ: 5.6 52.2
belgium|بیلجیم: 4.6 50.6
switzerland|سوئٹزرلینڈ: 8.2 46.8
austria|آسٹریا: 14.1 47.6
sweden|سویڈن: 15.5 60.5
norway|ناروے: 9.0 61.0
denmark|ڈنمارک: 9.5 56.0
finland|فن لینڈ: 26.0 63.0
ireland|آئرلینڈ: -8.0 53.2
uk,united kingdom,britain,england|برطانیہ,انگلینڈ,انگلستان: -1.5 52.8
london|لندن: -0.1 51.5
america,usa,united states|امریکہ,امریکا: -98.0 39.5
new york|نیویارک: -74.0 40.7
washington|واشنگٹن: -77.0 38.9
chicago|شکاگو: -87.6 41.9
los angeles|لاس اینجلس: -118.2 34.1
san francisco|سان فرانسسکو: -122.4 37.8
texas|ٹیکساس: -99.3 31.4
california|کیلیفورنیا: -119.5 37.0
florida|فلوریڈا: -81.7 28.1
canada|کینیڈا: -106.0 56.0
toronto|ٹورنٹو: -79.4 43.7
mexico|میکسیکو: -102.5 23.9
brazil|برازیل: -53.0 -10.8
argentina|ارجنٹائن: -65.0 -35.0
chile|چلی: -71.0 -33.0
colombia|کولمبیا: -73.5 4.0
venezuela|وینزویلا: -66.0 7.1
cuba|کیوبا: -79.0 21.8
china|چین: 103.8 35.9
beijing|بیجنگ: 116.4 39.9
shanghai|شنگھائی: 121.5 31.2
hong kong|ہانگ کانگ: 114.2 22.3
taiwan|تائیوان: 121.0 23.7
japan|جاپان: 138.0 36.5
tokyo|ٹوکیو: 139.7 35.7
south korea|جنوبی کوریا: 127.8 36.3
north korea|شمالی کوریا: 127.0 40.2
indonesia|انڈونیشیا: 113.0 -1.0
malaysia|ملائیشیا: 102.0 4.0
singapore|سنگاپور: 103.8 1.35
thailand|تھائی لینڈ: 101.0 15.5
vietnam|ویتنام: 107.5 15.0
philippines|فلپائن: 122.9 12.5
sri lanka|سری لنکا: 80.7 7.7
nepal|نیپال: 84.0 28.2
myanmar|میانمار: 96.0 21.0
australia|آسٹریلیا: 134.0 -25.0
sydney|سڈنی: 151.2 -33.9
new zealand|نیوزی لینڈ: 172.5 -42.0
uzbekistan|ازبکستان: 64.0 41.5
kazakhstan|قازقستان: 67.0 48.0
azerbaijan|آذربائیجان: 47.7 40.3
"""

PLACES: dict[str, tuple[float, float]] = {}
for _row in _TABLE.strip().splitlines():
    _names, _, _spot = _row.partition(":")
    _east, _north = _spot.split()
    for _name in _names.replace("|", ",").split(","):
        PLACES[_name.strip()] = (float(_east), float(_north))


def spot_of(name: str) -> tuple[float, float] | None:
    return PLACES.get(" ".join(name.lower().split()).strip("،۔؟,.?!"))  # noqa: RUF001
