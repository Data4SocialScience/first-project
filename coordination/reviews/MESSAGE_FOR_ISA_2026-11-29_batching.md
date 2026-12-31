Hi Isa, next task: cut avatar cost by batching GPU jobs.

*Format rule:* each video is made in the format chosen in the brief (`format: long_form` = 16:9, `shorts` = 9:16). Only render the chosen format. Never render both unless the brief asks for both.

*Problem:* every 45 s segment is its own HF Job, and each one spends ~1.5 min loading the model first. Short segments and long narrations pay that start-up again and again.

*Task:*
- One Job loads the model once and renders all avatar segments of a video, staying inside the 35-min timeout.
- Keep all the safety rules: frozen settings, one identity per segment, hash checks, one-submit/resume.
- If a Job fails midway, keep the finished segments and re-render only the missing ones. Never pay twice.
- Record cost per avatar-minute for each video.

*Proof:* fake-engine tests (batch + failure midway), green CI, and one real run comparing before and after (Job IDs, GPU seconds, cost per minute, same quality). Log both runs in `docs/HF_GPU_JOB_LOG.md`.

Engine PR first, then pipeline PR.
