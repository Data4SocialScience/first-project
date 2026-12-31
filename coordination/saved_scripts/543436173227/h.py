from pathlib import Path
p=Path("E:/content-engine/coordination/roles/script/HANDOVER.md"); s=p.read_text(encoding="utf-8")
a=s.index("- **28 December, 04:08 UTC:"); b=s.index("\n",a)
new=("- **28 December, evening: the paid script test is ready and waits for the owner's \"run the test\" in the Script session (decision 19). Nothing was spent.** "
"The old approval file has expired; after the owner's words the Script lead writes a new one with exactly those words and the date. Main is `ba26a4e`. "
"[#100](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/100) lets the comparison plan Urdu at 13.5 characters a second; it changes no program code. "
"The OpenRouter credit of $0.81 is enough: about 60 calls, each booked as a whole cent or more, so 95 booked cents are at most about 65 cents of credit (calculated). "
"An earlier start was blocked by the app's auto mode; if that happens again, tell the owner and do not go another way.")
p.write_text(s[:a]+new+s[b:],encoding="utf-8",newline="\n")
