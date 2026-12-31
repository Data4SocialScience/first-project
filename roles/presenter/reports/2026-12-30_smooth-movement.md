# Report: smooth movement (L13), 30 December 2026

**Done:** engine pull request 8 (https://github.com/Data4SocialScience/talking-avatar-engine/pull/8), not merged. No money spent, nothing uploaded.

**What was wrong:** a recording with 30 pictures a second got a small jump five times a second, and repeated pictures passed silently.

**What happens now:** repeated pictures are taken out and named. If about 25 real pictures a second are left, each is shown once. A clean 30 keeps its speed; the missing moments are made from the nearest real picture. A standing picture or fewer than 20 real pictures a second stops the set-up with a plain sentence.

**Proof on real recordings:** man, first 20 s: 49 repeats before, 0 now. Studio woman, 10 s: 5 regular jumps a second before, none now. 75 presenter tests and 16 policy tests passed.

**Not tested:** a real phone file, a real 50 or 60 recording, upright video, HDR, more than 34 s, new lips on such a clip, the rest of the engine's tests. Nobody has watched the clips at full speed; old and new lie in `work\avatar-engine\private\movement-check`.

**Limits:** thin things right beside a fast hand can bend a little. Slow on a busy PC (33 s took 8.4 minutes).

**The pipeline needs afterwards:** the new engine number `19adc1c41bd96a9ba121cb5cd3c3aa839da4cf96` in `config/presenter_engine.json`, and more time than 30 minutes for `check-video` and `check-movement`. The Presenter lead makes both after the merge.

**Found on the way:** the movement clip prepared for the photo test has the old jumps. It must be cut again from the original before that test.

**Questions for the owner:** none.

## Added at 03:33
Three faults were found on the owner's recordings and by the coordinator, and repaired in pull request 8 (now `94db67e`): a calm person could be stopped, repeats in calm moments were missed, a camera hanging until the end was not noticed. New engine number: `d1a05ab4290c661297bd34e7ca93fa084b49106c`; it replaces the one above and stands in pipeline pull request 112. 78 presenter tests, 16 policy tests and 103 pipeline tests passed. A 180 s recording takes 12.5 minutes on a free PC. Pull request 8 is merged.
