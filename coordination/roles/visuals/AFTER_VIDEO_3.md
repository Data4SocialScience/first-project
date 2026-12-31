# For after test video 3 (Visuals)

Nothing here stops or spoils the video.

1. Orders for made pictures outside the opening do not know what the neighbouring found pictures show, so a repetition is possible there.
2. Upright cut by `keep`: my half is in main, Editing builds the other. 23 of the 34 marked parts are wider than the upright cut.
3. Several answers have not been measured with real questions: the look for faults with `wrong_use`, `keep_from`/`keep_to`, the repaired form of `words_visible`, the new wording for counting films. Look at what video 3 brings.
4. The new question is strict: 8 of 14 good pictures got a yes. Measure again with the answers of video 3.
5. Dollars in found pictures: the owner may want rupees or no notes at all. Ask only if they appear in video 3.
6. A video that goes on after a stop: when the new answer leaves a shot out completely, its paid made picture does not come back (`fix/paid-pictures-come-back` repairs all other cases). The coordinator agreed to leave it for after the video.
7. **The same library film under two numbers.** It really exists. Measured on 1 January 2027 with 457 saved previews of our own searches (104,196 pairs, 16 x 9 grey picture, likeness 0 to 1):
   - Same film, two makers: Pixabay 215751 and 273927 (man at a laptop in a dark office; likeness 1.0). Both came in the same searches ("computer", "students computer").
   - Same filming, several makers: 12794, 3174, 232538 (hands on a white keyboard; 0.85 to 0.92). 155596 and 1635 (man at a river; 0.84).
   - Our rule `same_filming` (pixabay.py) needs the same maker, like tags and near numbers, so it misses all of these. No code compares the pictures.
   - The first wrong pair (two different things on white) has 0.82. So 0.88 would be a safe limit on this material; the sample is small and mostly about computers and offices.
   - Repair: where the clips are compared, their previews are there already. A clip whose preview is 0.88 or more like one that is taken counts as "the same place again": it goes behind all others, as `same_filming` does now. No clip is forbidden, nothing more is paid. The same comparison once for all chosen neighbours before the voice.
   - No repeated number and no such pair stopped test videos 1 and 2 (18 pictures each).
   - Script of the count: `reports\same_film_twice_count.py` (it reads saved previews from the scratch folder of the Visuals session).
   - **Built before the video after all** (coordinator, 1 January, 02:40: a point may go in if it is tested when Script is ready): branch `feat/real-people-and-twins`.
8. **Attention beyond the opening** (owner's goal, 1 January 2027). Among found clips that fit equally well, the choice looks only at the subject and the viewers' region, never at which one holds the eye (action, nearness, a face). One more small answer in the comparison could put them in order. First see in video 3 where the pictures become dull.
