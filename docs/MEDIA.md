# Private run media

The complete media evidence for the first real runs is attached to the private GitHub Release [First real runs: media](https://github.com/Data4SocialScience/content-engine-video-pipeline/releases/tag/v0.1.0-first-real-video). Media is stored as Release assets so normal Git clones remain small. `MEDIA_INDEX.md` on the Release records every archive's byte size, SHA-256 hash and contents.

| Job | Status | Evidence |
|---|---|---|
| `job_dd84adada7a6` | failed/incomplete | early JSON artifacts |
| `job_ee8175271776` | failed | script/evidence artifacts |
| `job_e86205401f35` | failed | research/script artifacts |
| `job_b883fb8e3f87` | failed | stock, narration, alignment and approval evidence |
| `job_dd9129600cda` | rejected | stock, narration, alignment and QC-rejected preview |
| `job_cdf621876624` | rejected | stock, rejected preview and dense frame review |
| `job_ac61b1a9ff8d` | delivered | first 16:9 master, 9:16 video, captions and review evidence |
| `job_3789386cfff6` | failed | planning and Approval 1 evidence |
| `job_33fbbe4aff06` | failed | planning and Approval 1 evidence |
| `job_8414348dd4c7` | delivered | improved originals and `_fontfixed` masters, captions, stock, narration and review evidence |

Each archive expands to `<job_id>/` with `final/`, `preview/`, `narration/`, `stock/`, `review/`, `metadata/` and `manifest.json` as applicable. The manifest records original artifact IDs, media types, byte sizes, SHA-256 hashes, sources, adapters and stages. For `job_8414348dd4c7`, use the `_fontfixed` master and vertical files as the delivered versions; the originals remain for comparison.

Pixabay footage is included for this private development team under the Pixabay Content License. Do not redistribute the clips publicly as standalone files.
