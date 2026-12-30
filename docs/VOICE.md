# Voice

What happens between the approved script and the finished narration. The rules in `src/vp/voice/` do not depend on a speech company; `src/vp/providers/elevenlabs.py` uses them.

## 1. What is said (`numbers.py`, `spoken.py`)

A speech engine guesses how to read "$1.2 billion" or "12 December". Fixed rules write out everything that has one certain reading:

| Script | Voice (English) | Voice (Urdu) |
|---|---|---|
| `$1.2 billion` / `$1.2 ارب` | one point two billion dollars | ایک اعشاریہ دو ارب ڈالر |
| `Rs. 313` | three hundred and thirteen rupees | تین سو تیرہ روپے |
| `Rs. 300-500 crore` / `Rs. 300-500 کروڑ` | three hundred to five hundred crore rupees | تین سو سے پانچ سو کروڑ روپے |
| `25%`, `25٪`, `25 %` | twenty-five percent | پچیس فیصد |
| `14 August 1947` / `14 اگست 1947` | the fourteenth of August nineteen forty-seven | چودہ اگست انیس سو سینتالیس |
| `5:30pm` / `5:30 بجے` | five thirty PM | ساڑھے پانچ بجے |

- Urdu number words follow the Unicode CLDR list for `ur`. English uses the British form ("one hundred and five").
- **An amount is one unit:** currency, number or range, scale word, unit or percent sign. All of it is spoken, or all of it stays as written ("$2 trillion-plus", "$30 to 40 billion"), never one half.
- "2024 rupees" and "around 1950 people" are counts, "in 1950 people left" is a year. "2022 floods" could be either and stays as written; "the 2022 floods" is a year.
- **What has two readings is left as written and reported**, never guessed: a score `3-1`, `24/7`, a phone number, `F-16`. The list is in the word-time file under `numbers_read_as_written`.
- **Captions keep the script's own words.** The word times also keep "$1.2", because a number card looks for that figure.
- Not covered: names, and Urdu words with two readings.

## 2. Parts (`parts.py`)

At most 40 seconds each, by the configured speaking speed with 5% margin, and always whole sentences. Only a sentence that is longer than 40 seconds is cut, at a comma. As few parts as possible; a cut at the end of a segment is preferred.

## 3. Clear faults, and one retake (`sound.py`)

A part is made **once more, never more than once**, when it is silent, cut off, distorted, has a silence of more than 2.5 s, or lasts less than half or more than twice the expected time. If the second take is faulty too, the run stops and names the part and the fault. The limits are far outside three real narrations, which show no fault.

A retake is a new paid call with its own key and its own budget check.

The price booked for a call counts the spoken text, which is what the provider bills. The forecast before a run (`ledger/estimate.py`) counts neither text: it is the target length times 16 characters. On three real scripts the spoken text is at most 1.1% longer than the script. A text full of figures can be about twice as long.

## 4. Listening (`listen.py`)

A speech recogniser writes down what it hears in each part, and fixed rules set that beside the words that were sent. It is not told the script, because it would then hear what it expects.

**It only names places to check by ear.** It never orders a new recording, never stops or changes a video, and costs nothing. It listens after the recordings are chosen, and any failure of it is only noted.

| Heard | Place |
|---|---|
| Two words or more are missing, and no time is left for them | Sure: words may be missing |
| Two words or more are too many, and the recogniser is sure | Sure: words may be too many |
| One word has 0.6 s more sound than its letters need, pauses taken out. The recogniser writes a passage that is said twice only once | Sure: words may be said twice, near that word |
| Less than half of the text can be understood | Sure: hardly to be understood |
| Less than that: a short gap, a few letters more, 0.4 s too much sound, words of another length | Less sure |
| A word of about the same length: a name or word that is only spelled differently | Left out |

The approval page for the finished preview and the final result (`qc.voice`) show at most five places with their time, the surest first. All of them stand in the word-time file.

**Measured on 30 December 2026** with four older recordings in Urdu, one by Amjid and Amjid's trial (11 good parts, 79 clips with one planted mistake; 27 of them heard with an earlier, slower setting):

| | A place is named | Of these sure |
|---|---|---|
| Good parts | 1 of 11 | 0 |
| 5 words said twice | 12 of 12 | 12 |
| 4 words missing | 7 of 7 | 7 |
| 3 words missing | 12 of 12 | 8 |
| 3 words said twice | 24 of 25 | 16 |
| 2 words missing | 9 of 9 | 1 |
| 2 words said twice | 8 of 14 | 0 |

- The rule that leaves spelling out was made on these same clips, so other recordings can give more places that are nothing. As a judge that orders new recordings the listener failed two tests with marks fixed beforehand; that is why it only informs.
- It takes 2 to 3 seconds for each second of speech on a free PC, and about 20 seconds to start.
- It cannot judge a wrong vowel, a name it does not know, or whether the voice is pleasant. English is not measured.
- When it is missing or fails, `listened` says `done: false` and why, and the report asks the person to listen.

It runs as a separate program without our keys and needs no network. Install it once per computer with `scripts/get_voice_listener.py`. The voice step takes the nearest `models/listener` folder above the repository; `VP_VOICE_LISTENER` names another folder or `off`. Tests always run with `off`.

## 5. Joining

Real recordings end with their last word, so two parts would run together. The join gets silence until there are 0.45 s from speech to speech (the longer pauses in real narrations are about 0.3 to 0.7 s). Parts that differ by more than 1 dB from the middle part are brought to its loudness, by at most 4 dB. The final loudness stays with the edit.

## 6. Never paid twice

The key of a call holds the exact words, the voice, the model and the take, not the place in the script. After a restart every part is reused. After a change in one sentence, every part whose words stayed the same is reused. A whole script that was sent before parts existed is found under its old key: it is reused, and with an unknown outcome it is not sent again in parts.

## 7. The word-time file

| Field | Holds |
|---|---|
| `word_timings` | The script's words with start and end |
| `sentences` | Text, segment id, start and end of every sentence. Missing when the provider did not return one time for each word; the captions then show the spoken words |
| `pauses` | Real pauses of 0.12 s or more, measured in the sound |
| `parts` | Start and end of every part |
| `retakes` | Which part was made again, and why |
| `listened` | Whether every part was listened to, the lowest share of the text that was heard, and the places to check by ear with their times, the surest first |
