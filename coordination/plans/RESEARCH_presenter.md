# Research: speaking presenter (lip-sync and talking photo)

Presenter lead, 26 December 2026; scores added 27 December. Nothing was installed, run or paid for. I opened every link in the tables: model pages, licence files, code or official price pages. "Seen in the code" means I read the source file.

## What I recommend using
1. **TBDub (two-step "Student")** as the new first choice for lips. It must first beat our LatentSync in one paid test on Urdu.
2. **LatentSync 1.6 with a legal face finder** as the proven fallback.
3. **MediaPipe Face Landmarker** instead of InsightFace, everywhere.
4. **LivePortrait, run by ourselves, without InsightFace**, to bring a photo to life once per presenter. **LongCat-Video-Avatar 1.6** is the challenger for that same step.
5. **SyncNet** as an automatic warning light for bad lips, not as the judge.

## Lips on existing video

| Name and link | What it does best | What we can take from it | Licence, and is it allowed in a paid product? | Still maintained? | Use it / learn from it / skip |
|---|---|---|---|---|---|
| [TBDub code](https://github.com/TaoLiveAIGC/TBDub), [weights](https://huggingface.co/TaoLiveAIGC/TBDub), [paper](https://arxiv.org/html/2609.06144v1) (Alibaba Taobao) | Fast: two steps instead of 20. Made for production, including AI-made source video, hands before the mouth and head turns. Parts overlap and pass their motion on, so joins are part of the design (seen in the code) | The whole lip step. Also its face-box smoothing | Code and weights Apache 2.0: allowed. Uses MediaPipe, not InsightFace (seen in the code). Helper models: Wan2.2 VAE and HuBERT-large, both tagged Apache 2.0 | Yes, V1.1 on 12 Sep 2026. Small community (66 stars) | **Use, after our own Urdu test** |
| [LatentSync 1.6](https://github.com/bytedance/LatentSync), [weights](https://huggingface.co/ByteDance/LatentSync-1.6) | Proven by us: the owner scored 8 and 8.5 on real footage with Urdu speech | Keep as fallback | Code Apache 2.0. Weights OpenRAIL++: commercial use allowed, with a list of forbidden uses that we must pass on to clients. **Its face finder is InsightFace: not allowed** | No, last change June 2025 | **Use as fallback, with the face finder replaced** |
| [X-Dub](https://github.com/KlingAIResearch/X-Dub) (Kling) | The base of TBDub | Nothing beyond TBDub | Apache 2.0 | Yes, Aug 2026 | Skip. Its authors report flicker, identity drift and about 2% broken frames |
| [MuseTalk 1.5](https://github.com/TMElyralab/MuseTalk) | Very fast | - | Code and weights MIT, but the authors say commercial use of the weights still has to be confirmed with the owner of one training set | Yes, Dec 2026 | Skip. Face only 256 px. Our score of 2/10 came from broken public copies, so it is not a fair verdict |
| [InfiniteTalk](https://github.com/MeiGen-AI/InfiniteTalk) | Re-creates head and body motion for the speech, any length | - | Apache 2.0 | Yes, May 2026 | Skip: re-draws the whole person, heavy, and its authors mention colour shift after 1 minute |
| [Wav2Lip](https://github.com/Rudrabha/Wav2Lip) | Old standard | - | Its README allows only research, academic and personal use | No, June 2025 | Skip |
| [LibreDub](https://github.com/HectorRguez/libredub) | Complete dubbing chain with TBDub, with measured times | How to run TBDub with less memory. Its timing (2 min 20 s of video: 10.5 min of lip work on one RTX 5090, with a slower setting than ours) | MIT code | Yes, but new (3 stars) | Learn from it |
| [TaoMate-FVSR](https://github.com/TaoLiveAIGC/TaoMate-FVSR) | Sharpens faces using the speech | Later idea for soft faces | Code Apache 2.0, but needs other models (GPEN, DWPose) whose terms I did not check | Yes, Dec 2026 | Skip for now |

### How strong is the proof for TBDub?
From its own paper, 38 clips, same GPU for speed:

| | Lips (people, 0 to 5) | Looks (people) | Same person (people) | Automatic lip score | Speed |
|---|---|---|---|---|---|
| TBDub two-step | **3.85** | **3.80** | 3.72 | 7.16 | **7.13 frames/s** |
| LatentSync | 1.91 | 1.87 | 2.23 | **7.76** | 1.31 frames/s |

- In favour: 5.4 times faster, much better in the eyes of people, no InsightFace.
- **Against: these are the makers' own numbers, with only three raters.** LatentSync wins the automatic scores in the same paper. The paper gives LatentSync far less than our owner did.
- **Nobody has shown Urdu, Hindi or Arabic.** The examples I found named are English, Chinese, Japanese, Korean and Russian. TBDub listens through an English speech model; LatentSync through a multilingual one. This is the main unknown.
- The result can be no sharper than the client's video. The face is redrawn at 512 x 512, as in LatentSync.

## Scores: TBDub against LatentSync (added 27 December 2026)

The owner asked for this before the lips test. I opened every page below.

**Short conclusion: the test stays the same two models, with three small changes.** There is one outside measurement of both models, and it is mixed: on real people LatentSync wins most of the automatic scores, TBDub makes the pictures look more real on AI-made people and is more than 5 times faster. When people judge instead of computers, LatentSync does badly in both studies I found. Nobody has published a score in Urdu for either model. So only our own test, judged by the owner's eyes, can decide.

### Measured by someone, with numbers

| Who measured, and how | TBDub | LatentSync | What it tells us |
|---|---|---|---|
| **Makers of a third model**, [LiveSync paper](https://arxiv.org/html/2610.23558v1), Oct 2026, table 1. Real talking faces (HDTF), all models run by them. Not TBDub's makers, but they want their own model to win | Lip timing 7.08 (Sync-C, higher is better), 8.41 (Sync-D, lower is better); picture error FID 14.96 (lower is better); same-person 0.50 | Lip timing **6.81 and 7.78** (one each way); FID **8.04**; same-person **0.60** | Timing about equal. LatentSync changes the picture less |
| Same paper, 100 AI-made videos | Timing 3.94 and 9.92; FID **14.69**; same-person 0.52 | Timing **5.92 and 8.04**; FID 20.49; same-person **0.56** | LatentSync times better; TBDub looks more natural overall |
| Same paper, speed (Wav2Lip = 1) | **48** | 265 | TBDub is 5.5 times faster. The makers' paper said the same |
| **TBDub's makers**, [paper](https://arxiv.org/html/2609.06144v1), 38 clips, 3 people judging, 1 to 5 | Lips **3.85** | Lips 1.91 | Very large gap, but only 3 judges. An [outside review](https://pith.science/paper/2609.06144) calls 3 judges far too few (20 to 30 is normal) |
| Same paper, automatic scores | Timing 7.16; FID 9.10 | Timing **7.76**; FID **3.70** | LatentSync wins the automatic scores here too |

**Why the computer scores and the people disagree.** The [RGOR paper](https://arxiv.org/html/2609.38019) (Sep 2026) had 19 people compare 8 systems, among them LatentSync 1.6, sync.so, Kling and HeyGen. TBDub was not among them. LatentSync led the pixel scores and still got few votes, because it draws a smooth, average mouth. Votes followed the sharpness of teeth and lips. **So we must not choose the winner with automatic scores.**

### Developers who use or tuned these models

| Who | What they did | Result | Use for us |
|---|---|---|---|
| [RGOR team](https://arxiv.org/html/2609.38019) | Tuned LatentSync 1.6 so that it uses other recordings of the same person for teeth and lips. Final training was short: 1,750 steps on four RTX 5090 cards | Chosen most often on all four questions by the 19 judges, also above HeyGen and Kling. Timing score fell from 5.12 to 4.24 | **The owner is right: tuning can help a lot.** I found no code or weights to download, so we would have to build it |
| [LatentSync's maker](https://github.com/bytedance/LatentSync/issues/3) | Advice for a new language | About 20 hours of video, and skip the first training stage | A later project, not for this test |
| [Developer with 25 hours of Hindi](https://github.com/bytedance/LatentSync/issues/247), the language closest to Urdu | Tuned for 360,000 steps | Blurry lips, sometimes deformed. No answer that solved it | Tuning for a language can also make it worse |
| [ReopenAI](https://huggingface.co/ReopenAI/LatentSync_FT) | LatentSync tuned on 3,000 hours | No scores, no licence, only 256 pixels | Not usable |
| [Single person case](https://arxiv.org/html/2612.11119) | LatentSync 1.6 tuned on one person | Only speed was measured: 154 s of video in 672 s on an H100 | Confirms our LatentSync cost estimate |
| [FastDub](https://github.com/arczhi/FastDub) | Faster TBDub, same weights | 40 s of video in 3.4 instead of 5.8 minutes on an L20. Their own claim | Possible later saving |
| [Backblaze sample](https://github.com/backblaze-b2-samples/ai-video-dubbing-voice-clone-lip-sync/blob/main/docs/verification.md) | Runs TBDub in a product demo | 10 s clip in 104 s on an A40, 27.6 GB of GPU memory | Confirms the memory we need |
| [Xeon translation project](https://github.com/VPC-DevAdmin/xeon-video-translation/pull/89) | English to Gujarati with TBDub | **The pasted square came back about 4% darker and showed as a box around the head.** They now paste only mouth and jaw | We must check for this box, and do the same if we see it |
| [ComfyUI version](https://github.com/hiroki-abe-58/ComfyUI-TBDub) | TBDub on Windows | Works; nothing above about 10 s was tried | Long videos are unproven outside the makers |

### What changes in the test
1. **The owner's eyes decide, not a timing score.** The automatic scores are only written down beside it. The owner is also asked about sharp teeth and lips.
2. **An extra check for a darker box around the head** in the TBDub result.
3. **Tuning is not part of this $3.00 test.** If the best model scores 6 or 7, tuning on our presenters is the first thing to consider, before looking for another model.

### Little or nothing found
- No score in Urdu for either model. No independent human comparison of the two.
- No user reports on forums about TBDub. It is three and a half months old and has 66 stars.
- LiveSync itself is faster than both, but I found no code or weights to download.

## Photo to moving person

| Name and link | What it does best | What we can take from it | Licence, and is it allowed in a paid product? | Still maintained? | Use it / learn from it / skip |
|---|---|---|---|---|---|
| [LivePortrait](https://github.com/KlingAIResearch/LivePortrait) | Moves head, eyes and face from a "driving" video; keeps the person and the background | The photo step, run in our own private job | MIT. Its licence file says InsightFace must be replaced for commercial use | Yes, June 2026 | **Use** |
| [ComfyUI-LivePortraitKJ](https://github.com/kijai/ComfyUI-LivePortraitKJ), [FasterLivePortrait](https://github.com/warmshao/FasterLivePortrait) | Working versions with MediaPipe instead of InsightFace | Proof that the swap works, and how | FasterLivePortrait MIT; I did not check the first one's licence | Not checked | Learn from them |
| [LongCat-Video-Avatar 1.6](https://huggingface.co/meituan-longcat/LongCat-Video-Avatar-1.6), [code](https://github.com/meituan-longcat/LongCat-Video) (Meituan) | Natural head, shoulders and body; long video; 480p and 720p | Challenger for making the moving base clip | MIT. The package also holds a voice separator that we do not need and should leave out | Yes, 15 Nov 2026 | **Test once** |
| [SoulX-FlashHead](https://huggingface.co/Soul-AILab/SoulX-FlashHead-1_3B) | Nearly real time on one RTX 5090 | Later, if the licence is cleared | Code Apache 2.0, but the weights say "other" and there is no licence file | Yes, Dec 2026 | Skip until the makers answer |
| [EchoMimicV3](https://github.com/antgroup/echomimic_v3), [StableAvatar](https://github.com/Francis-Rings/StableAvatar), [Wan2.2-S2V](https://huggingface.co/Wan-AI/Wan2.2-S2V-14B) | Photo and speech to video | - | Apache 2.0, MIT, Apache 2.0 | Partly | Skip: no sign that they beat LongCat 1.6, and more tests cost money |

**Our own proof for LivePortrait** (`archive\avatar_screen\research\SCORES.md`): photo, then LivePortrait, then LatentSync 1.6 got a mean of 8.9/10 from the owner (motion 10, same person 10, lips 8). The later 20.7-second demo got 7.5 because lips were blurred or turned white. So the movement was good; the lip step was the weak part.

**Speed of LongCat 1.6:** [one user's report](https://hackernoon.com/how-we-got-longcat-to-generate-talking-avatars-locally-in-just-three-sampling-steps) says 12.5 minutes for a 15-second 720p clip on one RTX 5090 with the standard recipe, under 5 minutes with their changes. Too slow for every video, fine once per presenter.

## Finding the face, and checking the result

| Name and link | What it does best | What we can take from it | Licence, and is it allowed in a paid product? | Still maintained? | Use it / learn from it / skip |
|---|---|---|---|---|---|
| [InsightFace](https://github.com/deepinsight/insightface) `buffalo_l` | What we use today | - | **Models only for non-commercial research.** A paid licence can be requested by email; no price is published | Yes | **Remove** |
| [MediaPipe Face Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker) (Google) | 478 face points, runs on a normal processor | Face finder for both lip models, upload checks and framing | Code Apache 2.0. [Google's model card](https://storage.googleapis.com/mediapipe-assets/Model%20Card%20MediaPipe%20Face%20Mesh%20V2.pdf) for the face points says Apache 2.0. The download is a bundle; a [public question](https://discuss.ai.google.dev/t/mediapipe-face-landmarker-license-coverage-and-third-party-hosting-clarification/197824) whether that covers every part had no answer from Google when I read it | Yes, daily | **Use** |
| [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) (OpenCV) | Small face detector, 5 points | Spare if MediaPipe's bundle is a legal problem | MIT | Yes | Spare |
| [SyncNet](https://github.com/joonson/syncnet_python) | Measures whether lips and sound match, and the time shift | Automatic warning, and measuring the shift that is "not measured" today | MIT code; terms of the model file not stated separately | Yes, Apr 2026 | **Use as a warning only.** The TBDub paper also warns that such scores differ from what people see |

## Ready-made services (official price pages, 26 December)

| Service | Price | Per minute |
|---|---|---|
| [LatentSync on fal.ai](https://fal.ai/models/fal-ai/latentsync) | $0.20 up to 40 s, then $0.005/s | about $0.30 |
| [VEED lipsync on fal.ai](https://fal.ai/models/veed/lipsync) | $0.40/min | $0.40 |
| [Kling lip-sync on fal.ai](https://fal.ai/models/fal-ai/kling-video/lipsync/audio-to-video) | $0.014/s, steps of 5 s | $0.84 |
| [sync.so lipsync-2 on fal.ai](https://fal.ai/models/fal-ai/sync-lipsync/v2) | $3/min | $3.00 |
| [Kling avatar v2 standard on fal.ai](https://fal.ai/models/fal-ai/kling-video/ai-avatar/v2/standard) (photo) | $0.0562/s | $3.37 |
| [LongCat 1.5 on WaveSpeed](https://www.wavespeed.ai/docs/docs-api/wavespeed-ai/longcat-avatar-1.5) (photo) | $0.40 per 5 s at 720p | $4.80 |
| [InfiniteTalk on fal.ai](https://fal.ai/models/fal-ai/infinitalk) (photo) | $0.20/s | $12.00 |

- **Lips are cheap to buy. A talking photo made new for every video is not:** every photo service I checked is far above $1.00 per minute. That is why the plan animates the photo once and then only pays for lips.
- A service means the client's face goes to another company, and I did not check which face finder those services use. So they are a spare, not the plan.
- HeyGen: I only found second-hand prices ($1 to $4 per minute), so it is not in the table.

**GPU rent:** [Hugging Face Jobs](https://huggingface.co/docs/hub/jobs-pricing): A100 80 GB $2.50/h, L40S 48 GB $1.80/h, RTX PRO 6000 $2.75/h. [RunPod](https://www.runpod.io/pricing): L40S $1.09/h, A100 from $2.19/h. We stay with Hugging Face: private storage and "never pay twice" recovery already work there. RunPod is a later saving.

## What the best products do that we should copy
- The client **sets up a presenter once** (upload, consent, check) and then reuses it in every video.
- The heavy work happens at that moment. Each new video only needs new lips.
- Unsuitable uploads are refused at once, with a plain reason and a tip.

I know this pattern from general knowledge of such products; I did not test their sign-up flows.
