# ruff: noqa
"""Free: a whole video with the REAL prepared person, from the sentence to the finished files. Not committed.

Platform's rehearsal (first_video/rehearsal_video1.py: real start program, made-up services, separate spend
record) with the speaking person's own profile. The real engine checks the permission, cuts the clip and the
voice and works out the highest cost. Only the paid job is a stand-in: it gives the cut clips back with the old
lips. So it shows framing, cuts, colours, captions and cost, not the new lips.

Start in work\\presenter, through the waiting line, with --alone (see scripts/README.md).
"""
import json, os, re, shutil, sys
from datetime import date
from pathlib import Path

HERE = Path("E:/content-engine/work/avatar-engine/private/speaking-video")
WHO = os.environ.get("VP_PERSON", "zeeshan")
source = Path("E:/content-engine/coordination/first_video/rehearsal_video1.py").read_text(encoding="utf-8")


def change(old, new):
    global source
    assert source.count(old) == 1, ("Platform's rehearsal has changed", source.count(old), old[:80])
    source = source.replace(old, new)


# One amount and one pass: a video with a person keeps the limit it started with.
change('credit = {"until_subject_look": True,', 'credit = {"until_subject_look": False,')
change('shared.approve_test_budget(amount_minor=120, by="Test Person")',
       'shared.approve_test_budget(amount_minor=210, by="Test Person", presenter_minor=100)')
start, end = source.index("    # 1. From the sentence to"), source.index("    with session_scope(make_engine(")
source = source[:start] + '''    code = once.main(["the impact of AI on society", "--profile", str(PROFILE), "--work-dir", str(job)])
    job_id = next((job / "run_approvals").glob("job_*.json")).stem
    was = turn("whole video with the person", code, 0, 210)
    assert code == 0
    if NEW_WAY:  # Platform's own check of the new way of writing
        assert [k for k, _ in new_way.asked] == new_way.CALLS, new_way.asked
        bad = new_way.problems(job / "objects"); assert not bad, bad
''' + source[end:]
change("    films = sorted((p.name, p.stat().st_size)", "    look_at_the_person(job, plans)\n    films = sorted((p.name, p.stat().st_size)")
exec(compile(source, "rehearsal_video1 with a person", "exec"))

from vp.adapters import lipsync_person
from vp.adapters.lipsync_jobs import Engine
from vp.adapters.lipsync_presenters import Presenter

ALLOWED = {"check-video", "cut", "plan", "consent"}  # free, on this PC; everything else would use the network
sent = []


class NothingLeaves(Engine):
    def run(self, *args, timeout=1800):
        command = str(args[0])
        if command in ALLOWED:
            answer = super().run(*args, timeout=timeout)
            print("ENGINE", command, {k: v for k, v in answer.items() if k in ("ok", "error", "highest_cost_cents", "minutes")}, file=sys.__stdout__, flush=True)
            return answer
        made = json.loads(Path(args[1]).read_text(encoding="utf-8"))
        folder = Path(args[args.index("--state") + 1]) / made["identity"]
        if command == "submit" and not (folder / "invoked.json").exists():
            (folder / "invoked.json").write_text("{}"); sent.append(made["identity"])
        if command == "status": return {"ok": True, "state": "COMPLETED"}
        if command == "fetch":
            items = json.loads(Path(args[1]).with_name("items.json").read_text(encoding="utf-8"))["items"]
            return {"ok": True, "missing": [], "done": [{"id": i["id"], "video": i["video"], "frames": i["frames"]} for i in items]}
        assert command in ("prepare", "submit"), command
        return {"ok": True, "job_id": "b" * 24}

    def way_closed(self, *args): raise AssertionError("this would look at Hugging Face")


planned = []  # the scenes that the shot plan gave to the person


def count_before_the_lips(monkeypatch):
    """The edit may drop medium shots when the voice is short. More than one lost appearance stops the run."""
    choose, seconds = lipsync_person.show_the_person, lipsync_person.appearances_in

    def chosen(scenes):
        out = choose(scenes)
        planned[:] = [s["scene_id"] for s in out if s.get("visual_source") == "avatar"]
        return out

    def shown(edit_plan, voice_s):
        rows = seconds(edit_plan, voice_s)
        left = [s["scene_id"] for s in edit_plan["scenes"] if s["source_policy"]["primary"] == "avatar"]
        print("APPEARANCES planned", len(planned), "in the edit", len(rows), "lost", [s for s in planned if s not in left], file=sys.__stdout__, flush=True)  # vp swallows the normal way out
        assert planned and len(planned) - len(rows) <= 1, f"stopped before the lips: {len(planned)} appearances planned, {len(rows)} in the edit"
        return rows

    monkeypatch.setattr(lipsync_person, "show_the_person", chosen)
    monkeypatch.setattr(lipsync_person, "appearances_in", shown)


def places(plan):
    """(from, to) of every scene that shows the person; a scene lasts until the next one starts."""
    clips = sorted(plan["video_clips"], key=lambda c: c["timeline_start_s"])
    ends = [c["timeline_start_s"] for c in clips[1:]] + [plan["duration_s"]]
    return [(round(c["timeline_start_s"], 2), round(e, 2)) for c, e in zip(clips, ends) if "avatar" in json.dumps(c).lower()]


def look_at_the_person(job, plans):
    kept = os.environ.get("VP_KEEP_IN")
    if kept: shutil.copytree(job / "outputs", kept, dirs_exist_ok=True)  # first, so that nothing below can lose the films
    for plan in plans:
        shown = places(plan)
        print("PERSON", plan["aspect_ratio"], len(shown), "places,", round(sum(b - a for a, b in shown), 1), "s of", plan["duration_s"], shown)
        assert shown, "the person is not in the film"
    print("LIPS JOBS", len(sent)); assert len(sent) == 1


@pytest.fixture(autouse=True)
def the_person(tmp_path, monkeypatch):
    """A copy of the prepared person; only this copy is 'looked at' and 'allowed', by a test name."""
    global PROFILE
    settings = json.loads((HERE / "settings.json").read_text(encoding="utf-8"))
    settings |= {"library": str(tmp_path / "people"), "state": str(tmp_path / "lips")}
    settings["model_licence"]["checked_by"] = "Test Person"
    shutil.copytree(HERE / "people" / WHO, tmp_path / "people" / WHO)
    (tmp_path / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    person = Presenter(settings["library"], WHO); record = person.read()
    person.approve(by="Test Person", seen_sha256=record["base"]["base_sha256"])
    word = {"schema": "presenter-owner-word-1", "person": "a copy for the rehearsal", "status": "OWNER_SAID_YES", "person_agreed": True, "signed_paper": False,
            "owner_said": "made up for a free rehearsal", "said_by": "Test Person", "said_on": date.today().isoformat(), "said_where": "rehearsal",
            "purposes": ["test-video"], "covers_new_videos": True, "voice_ids": ["vH5LP38dcYJ3CIbC2rKX"], "recorded_by": "rehearsal",
            "provider": "huggingface_jobs:" + settings["account"], "files": [{"kind": "face", "sha256": record["source_sha256"]}]}
    folder = tmp_path / "people" / WHO / "consents"; shutil.rmtree(folder, ignore_errors=True); folder.mkdir()
    (folder / "word.json").write_text(json.dumps(word), encoding="utf-8")
    profile = (HERE / "profile.yaml").read_text(encoding="utf-8")
    profile = re.sub(r"(?m)^  settings:.*$", lambda _: "  settings: " + (tmp_path / "settings.json").as_posix(), profile)
    profile = re.sub(r"(?m)^  presenter:.*$", "  presenter: " + WHO, profile)
    PROFILE = tmp_path / "profile.yaml"; PROFILE.write_text(profile, encoding="utf-8")
    count_before_the_lips(monkeypatch)
    monkeypatch.setattr(lipsync_person, "Engine", NothingLeaves)
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    for name in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN"): monkeypatch.delenv(name, raising=False)
