# Facts for Script: searches, counting, clips that show AI

Visuals, 30 December 2026. Everything comes from saved answers; no search was made for it. The two picture sheets and the full list are in `facts-for-script\`.

## The counting
- Pixabay answers every search with up to 40 clips and fills the page with strangers when it has none. So the program counts the clips that carry **every** word of the search in their tags, without the ones marked as made by AI.
- Limit in the repair: at least **3** such clips, else the library "does not have it". The limit is my choice, not measured.
- A count says nothing about the picture. "robot" counts 18, but a toy, a drone, a lawn mower and a costume are among them. **Look at the preview before you build a sentence on a clip.**
- Two words count hard: "data center" 1, "server room" 5; "phone hands" 2, "smartphone app" 27. Try the common name.
- Code: `facts-for-script\count_clips.py`. All 214 saved searches with their counts: `facts-for-script\counts.json`.

## Counts (clips with every word, of those returned)
| Search | Count | | Search | Count |
|---|---|---|---|---|
| robot | 18 of 26 | | ai finance, ai healthcare, ai education, ai hiring, ai assistant, ai computer | 0 of 40 each |
| robotics | 12 of 26 | | machine learning | 0 of 40 |
| robotic arm | 3 | | artificial intelligence | 3 |
| programming code | 16 | | ai brain | 3 |
| software developer | 29 | | data center | 1 of 4 |
| smartphone app | 27 | | computer training, digital literacy | 0 |
| server room | 5 | | job interview | 1 |
| medical scan | 4 | | student tablet, online learning | 2 each |
| doctor patient | 35 | | students laptop | 11 |
| data analysis | 14 | | rural woman | 37 |
| digital network | 36 (graphics) | | farmer field | 31 |

"south asia ..." with 15 different second words: 0 of 40 fourteen times, once 1. "pakistan market" 2, "pakistan farmer" 1.

## Search words of the repair (AI topic, written by me by hand, not by the real editor model)
robot, robotic arm, programming code, server room, smartphone app, robotics, artificial intelligence, software developer. Symbols: ai brain, digital network.
The real editor model asked in the trial for: ai computer, ai healthcare, ai education, ai finance, machine learning and similar.

## Clips that show AI (I looked at every preview; my eye, not the owner's)
Address of a clip: `https://pixabay.com/videos/id-<number>/`

**Filmed, somebody uses an AI chat. The clearest ones, only 3:**
168485 (hands with a phone, "ChatGPT" on the screen), 170305 (phone, "Introducing ChatGPT", OpenAI name), 168312 (typing a question to the chat on a laptop).
All three show a product name. **Today's check turns them down for that.** Whether a name on a screen in use is allowed is the owner's open decision.

**Filmed, a robot:** 108604 (small robot with two "eyes", the best one), 105760 and 105759 (the same little robot car on white), 3372 (two orange robot arms sort parts; large maker's name KUKA, so the check turns it down too), 8197 (small robot car on a test floor), 676 (metal figure outdoors, dark), 88223 (machine in a factory; without words a stranger says "factory", not "AI").

**Graphics, not filmed (at most 3 of 18 shots may be drawn):** 203986 and 181803 (chip with "AI" on it), 360491 ("AI" in a network), 176794, 209409, 208682, 23132 (brains and heads), 100218, 42660 (digital head), 79581 (face recognition), 172170 (man with a tablet and digits).

**In the tags, but not in the picture. Do not use:** 385828 (a bridge at night), 141581 (a warehouse), 132047 (a pupil draws), 109643, 264389, 53375 (a giant figure), 183108, 27239.

## What follows from it, as a fact
In 214 searches the library showed 3 filmed clips of AI in use and about 6 usable robots. Good search words alone cannot carry a film of 18 shots about AI. Program code and server rooms exist in number, but whether they count as AI for the owner is open.
