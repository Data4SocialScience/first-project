## Scores: TBDub against LatentSync (added 27 December 2026)

The owner asked for this before the lips test. I opened every page below.

**Short conclusion: the test stays the same two models, with three small changes.** There is one outside measurement of both models, and it is mixed: LatentSync wins the automatic scores on real people, TBDub makes the pictures look more real on AI-made people and is more than 5 times faster. When people judge instead of computers, LatentSync does badly in both studies I found. Nobody has published a score in Urdu for either model. So only our own test, judged by the owner's eyes, can decide.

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

