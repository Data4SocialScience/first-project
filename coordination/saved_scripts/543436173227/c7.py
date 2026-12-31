from pathlib import Path
p=Path("docs/M1_BRIEF_RESEARCH_SCRIPT.md"); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
i=s.index("## New script stage (not connected yet)"); j=s.index("## Offline proof",i)
s=s[:i]+'''## New script stage (switched off)

`src/vp/scripting/` will replace the script stage above (owner decision, 27 Dec 2026). It runs only when the
operator sets `VP_SCRIPT_STAGE=new`. Unset or `old` keeps the stage above. A brief cannot switch it on, and a
supplied recording always takes its own path.

It needs `VP_M1_PROVIDER=openai` or `gemini` and the keys of **both**: one company writes, the other checks.
`VP_M1_MODEL` must be unset, because it names one model for every company.

1. `script_stage_plan`: audience, promise and 3 to 8 research questions from the client's full request. The normal
   research stage searches for exactly these questions.
2. `script_stage`: fact cards with exact quotes (a card whose quote is not on the page is dropped), three openings,
   the whole script as speech, a check of title, opening text and every sentence by the other company, at most two
   repair rounds, and a read-aloud edit that is undone if anything in it fails the check.
3. `script_stage_evidence`: no model. Every exact sentence needs its own verdict, and every quote must be on the saved
   page. Anything else stops the run.
4. The editorial review and approval 1 stay as they are.

At most 13 model calls and one search, plus one repeat for each reply that is not JSON.

Too long: the least important sentences go. Too little material: the video gets shorter. Approval 1 shows this before
the voice is paid. The voice may then be up to 15% shorter than the script promises, and never more than 15% longer than
what was asked. Fewer than two independent sources still stops a news or explainer job. Up to 5 minutes.

The checked opening text goes to the editor as a graphic on the first scene (at most 6 words in English, 5 in Urdu).
Without Chrome or Edge it is left out, with a warning. Numbers, lists and chapter labels are not sent yet.

Tests use saved pages and replies written by hand. No real model has run it yet.

`strict_checks: false` relaxes only length checks. A sentence the fact check refused always stops the run.

'''+s[j:]
p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
p=Path("ENVIRONMENT.md"); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
a="- **FFprobe Binary**"; assert s.count(a)==1
s=s.replace(a,"- **Script stage**: `VP_SCRIPT_STAGE` unset or `old` keeps the current stage; `new` uses `src/vp/scripting/` (see `docs/M1_BRIEF_RESEARCH_SCRIPT.md`)\n"+a)
p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
