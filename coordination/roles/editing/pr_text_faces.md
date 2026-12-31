**What changes for the viewer**
- Text on screen (list, number, opening, chapter) no longer stands on a face. It takes the best free place, smaller if needed. With no free place it is left out, and the timeline's notes say which one.
- The upright video shows the part of each wide clip with the important people, not always the middle. If captions would lie on a face, the picture is up to 1.25x closer, which lifts the face.
- A jump closer goes to the people.
- Smaller repairs seen on the way: the dark ground behind a text no longer dims a face beside it; the dots of Urdu letters are no longer cut off in lists and chapters.

**How**
- `vp/media/people.py` finds faces with a small free model (BlazeFace, Apache 2.0) through OpenCV, on this computer. It recognises nobody and stores nothing about a face. Any part can use it.
- `vp/framing.py` chooses the part of the clip (`crop_fit.rect`, now really used by the renderer) and the place of the text (`GraphicSpec.place`, `size`).
- If the package or model is missing or broken, the video is made as before and the edit check warns (`people_in_view`). The same check says in how many clips no face was found.

**New packages, exact versions:** `opencv-python-headless` 4.11.0.86 and `numpy` 1.26.4. `config/models/ASSETS.md` lists source, checksum, licences, and what the FFmpeg file inside OpenCV means for a product we sell. **After the merge everybody runs `uv sync` once.**

**Not solved:** a clip without a face (a device, hands) still shows its middle in the upright video.

**A title or number can be left out.** On a close-up in the upright video there is often no free place. In my test film with one text of every kind added, 3 of 7 added texts were left out upright, and 1 of 7 in wide. The film's own list was placed in both.

**Time:** for test video 1 (58 s), measured alone on the PC: 4 s more in wide, 35 s more upright. After reading pictures three at a time: 23 s upright, with another program running.

**Checked**
- `test_people_stay_in_view.py`: 51 passed. Neighbour tests: 94 passed (edit, repairs, portrait split, shorts, every style, long films planned, pipeline) and 45 passed (text on screen, golden edit, r3_02, r3_03, films in parts). The group of 45 ran before the last commit, which only changes the choice of the crop.
- Test video 1 made again as a preview, wide and upright, and looked at in stills. The full test suite was not run.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
