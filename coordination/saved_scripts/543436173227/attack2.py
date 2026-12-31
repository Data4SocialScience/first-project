import sys; sys.stdout.reconfigure(encoding="utf-8")
from vp.source_gate import *
from vp.source_gate import without_phone_numbers, links_in, promises_in
for t in ["Call +1000000000 rupees off","Call 0300-1234567, 50% off","Call 0300 1234567 9000 rupees","Dial 042 35761999 now","On 09-12-2026 we open","Save 0300 1234567%","Pay 1200000000 now","Call 020 7946 0958","Call (0300) 1234567","Call 92-300-1234567","2024-2025-2026"]:
    print(repr(t),"->",sorted(numbers_in(without_phone_numbers(t))))
for t in ["The U.S. economy at 5 p.m. today","He has a Ph.D. in it","It ended.Then it began","See https://www.Example.com/a?b=1.","node.js is used","Rs.500 only","shop\u2011x.com","fake\u200b-shop.com","e.g. this","Mail me@x.org!"]:
    print(repr(t),"->",sorted(links_in(t)))
for t in ["Free up your evenings","sugar-free tea","Try it for free","Feel free to ask","zero percent worry","Warranty included","We promise results","unproven","disapproved","A warrant was issued","گارنٹی","مُفت"]:
    print(repr(t),"->",sorted(promises_in(t)))
