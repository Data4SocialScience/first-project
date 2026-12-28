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

| Heard | Result |
|---|---|
| About two words or more are skipped, and no time is left for them | Fault: one retake, then the run stops |
| About two words or more are added or repeated, and the recogniser is sure | Fault |
| Less than half of the text can be understood | Fault |
| A smaller difference, or words that were spoken but not recognised | Doubt: saved with its time under `listened`, no retake |

- Spelling is no difference: Arabic and Urdu letter forms, joined or separate words, figures or number words.
- It cannot judge a wrong vowel, a name it does not know, or whether the voice is pleasant.
- The limits come from made-up errors in one English and one Urdu text. **They are not measured on real recordings yet.**
- When the listener is missing or fails, the paid recording is kept and `listened` says `done: false` and why.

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
| `listened` | Whether every part was listened to, the lowest share of the text that was heard, and the doubts with their times |
