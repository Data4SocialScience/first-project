"""Free checks before the owner's first real video. No paid call, no key printed.

Run from the pipeline working copy:  uv run python <this file> [--online]

Every check is free. The two network checks only read metadata: the list of
models the OpenRouter key may use, and the ElevenLabs voice's own page.
Nothing is generated, so nothing is billed. The spend record is only read, plus
the same harmless open-for-write probe `vp spend status` already makes.
"""

from __future__ import annotations

import importlib
import json
import os
import shutil
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

# Which keys a run needs is not written here: it is read from the stack profile's
# own `secret_refs`, so this file cannot drift from the profile. A line marked
# optional there is loaded when present and never required.
NEEDED_KEYS: tuple[str, ...] = ("OPENROUTER_API_KEY", "ELEVENLABS_API_KEY", "PIXABAY_API_KEY")


def profile_secrets(repo: Path, stack: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(required, optional) environment variables named by the stack profile."""
    path = repo / "config" / "profiles" / f"{stack}.yaml"
    required: list[str] = []
    optional: list[str] = []
    inside = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("secret_refs:"):
            inside = True
            continue
        if inside:
            if line and not line.startswith((" ", "\t")):
                break
            if ":" not in line:
                continue
            value = line.split(":", 1)[1]
            name = value.split("#", 1)[0].strip()
            if not name:
                continue
            if "optional" in value.lower():
                optional.append(name)
            else:
                required.append(name)
    return tuple(required), tuple(optional)
VOICE_ID = "EYuRJHRGEiUhUtCLc33A"
VOICE_MODEL = "eleven_v3"
# The most one 60-second video can take, from the code of main 3f9fd04.
OPENROUTER_CREDIT_NEEDED = 0.70  # every text call and every repeat of one, and the pictures
VOICE_CHARACTERS_NEEDED = 2208  # the longest script allowed (1,104), each part made twice
# Cents that must be left of the owner's amount: an ordinary pass (about 45), one
# voice part made again (about 17), and one round of extra fact checking (about 18).
# The picture check goes through OpenRouter since the owner's decision of 29 December and is
# booked for each question: about 19 questions for 60 seconds, some asked again.
PICTURES_MINOR = 30
AMOUNT_NEEDED_MINOR = 80 + PICTURES_MINOR
# The new way of writing: at most 14 questions and one search, each question a cent and at worst
# asked twice (about 38 with review, shots and titles), the voice 27, one long part of it again 16,
# the pictures 35 (with the check of the people, 5 more than before: 4 more were booked in the free
# rehearsal of 31 December). Counted from the prices in the program, for a writer at a cent a question.
NEW_SCRIPT = os.environ.get("VP_SCRIPT_STAGE", "") == "new"
if NEW_SCRIPT:
    AMOUNT_NEEDED_MINOR = 120
SMALLEST_PERSON_MINOR = 75  # about twelve seconds of a speaking person, the smallest job
CAPTION_FONT = "bundled/NotoNastaliqUrdu-VF.ttf"
TIMEOUT_S = 20

_bad: list[str] = []


def ok(name: str, detail: str) -> None:
    print(f"OK    {name}: {detail}")


def bad(name: str, detail: str) -> None:
    _bad.append(name)
    print(f"FAIL  {name}: {detail}")


def note(name: str, detail: str) -> None:
    print(f"NOTE  {name}: {detail}")


def check_keys(optional: tuple[str, ...] = ()) -> None:
    for name in NEEDED_KEYS:
        value = os.environ.get(name, "")
        if value.strip():
            ok(name, "found in this process (value not shown)")
        else:
            bad(name, "not set for this process")
    for name in optional:
        if os.environ.get(name, "").strip():
            ok(name, "found in this process (value not shown); optional")
        else:
            note(name, "not set; the profile marks it optional, so the run skips it")


def check_ffprobe() -> None:
    """The renderer and the technical check read every finished file with ffprobe.

    It is needed at the end of the run, long after the narration is paid for, so
    a missing ffprobe must stop the run before it starts and not after.
    """
    try:
        from vp.media.ffmpeg import ffprobe_bin

        exe = ffprobe_bin()
    except Exception as exc:  # noqa: BLE001
        bad("ffprobe", f"{exc}")
        return
    try:
        out = subprocess.run(
            [exe, "-version"], capture_output=True, text=True, timeout=TIMEOUT_S, check=False
        )
    except Exception as exc:  # noqa: BLE001
        bad("ffprobe", f"{exe} cannot be run: {exc}")
        return
    first = (out.stdout or out.stderr or "").splitlines()
    ok("ffprobe", first[0] if first else exe)


def check_face_finder() -> None:
    """Without it a video still gets finished, but faces are cut off or covered by text."""
    try:
        people = importlib.import_module("vp.media.people")
    except ModuleNotFoundError as exc:
        if exc.name in ("vp", "vp.media", "vp.media.people"):
            note("face finder", "this version has none")
        else:
            bad("face finder", f"{exc}; run: uv sync")
        return
    try:
        people.check_ready()
    except Exception as exc:  # noqa: BLE001
        bad("face finder", f"{exc}; run: uv sync")
        return
    ok("face finder", "ready")


def check_room_on_disk(out_root: str) -> None:
    """A 60-second video, its 9:16 cut and the proxy need room on the output drive."""
    place = Path(out_root)
    while not place.exists() and place != place.parent:
        place = place.parent
    try:
        free_gb = shutil.disk_usage(place).free / 1_000_000_000
    except OSError as exc:
        note("room on disk", f"{place} cannot be measured: {exc}")
        return
    if free_gb < 2.0:
        bad("room on disk", f"only {free_gb:.1f} GB free on {place}; a run needs about 2 GB")
        return
    ok("room on disk", f"{free_gb:.1f} GB free on {place}")


def check_browser() -> None:
    try:
        from vp.media.graphics import find_browser

        ok("browser", f"{find_browser().name} (the news captions are drawn in it)")
    except Exception as exc:  # noqa: BLE001 - any failure here is a FAIL line
        bad("browser", f"{exc}")


def check_ffmpeg() -> None:
    try:
        from vp.media.ffmpeg import ffmpeg_bin

        exe = ffmpeg_bin()
    except Exception as exc:  # noqa: BLE001
        bad("ffmpeg", f"{exc}")
        return
    try:
        proc = subprocess.run(
            [exe, "-version"], capture_output=True, text=True, timeout=30, check=False
        )
    except OSError as exc:
        bad("ffmpeg", f"{exe} will not start: {exc}")
        return
    if proc.returncode != 0:
        bad("ffmpeg", f"{exe} answered {proc.returncode}")
        return
    ok("ffmpeg", proc.stdout.splitlines()[0] if proc.stdout else exe)


def check_font(repo: Path) -> None:
    font = repo / "assets" / CAPTION_FONT
    if font.is_file():
        ok("urdu font", str(font.relative_to(repo)))
        return
    found = list(repo.rglob("NotoNastaliqUrdu-VF.ttf"))
    if found:
        ok("urdu font", str(found[0].relative_to(repo)))
    else:
        bad("urdu font", "NotoNastaliqUrdu-VF.ttf not found; Urdu captions cannot be drawn")


def check_spend_record() -> None:
    try:
        from vp.ledger import shared
    except Exception as exc:  # noqa: BLE001
        bad("spend record", f"cannot be read: {exc}")
        return
    place = shared.path()
    if not place.exists():
        bad("spend record", f"{place} does not exist. Only the owner makes it: vp spend init")
        return
    problem = shared.write_access_problem()
    if problem:
        bad("spend record", f"{place}: {problem}")
        return
    state = shared.status(400, 300)
    ok(
        "spend record",
        f"{place} writable; {state.get('period', 'today')} {state['total_minor']} cents of {state['cap_minor']}, "
        f"{state['left_minor']} left, kill switch {'ON' if state['kill_switch'] else 'off'}",
    )
    if state["kill_switch"]:
        bad("kill switch", f"on: {state['kill_reason']}. Nothing paid will be sent.")
    if state["left_minor"] < 100:
        bad("day's room", f"only {state['left_minor']} cents left of the shared limit")


def check_test_amount(needed_minor: int, person: bool = False) -> None:
    """The owner's one amount for test videos: there, in force, and enough left.

    Only the owner sets it, in their own terminal, and the name on the approvals
    is the name they type there. This check only reads; it never writes.
    """
    try:
        from vp.ledger import shared
    except Exception as exc:  # noqa: BLE001
        bad("approved amount", f"cannot be read: {exc}")
        return
    state = shared.test_budget()
    if state is None:
        bad(
            "approved amount",
            "no amount is approved for test videos. Only the owner approves it, in their "
            'own terminal: uv run --directory E:\\content-engine\\work\\platform vp spend test-budget --amount 1.20 --by "<your own name>"',
        )
        return
    amount = state["amount_minor"] / 100
    if state["expired"]:
        bad(
            "approved amount",
            f"the ${amount:.2f} approved by {state['approved_by']} ran out at "
            f"{state['expires_at']} (UTC). The owner approves it again to start a video.",
        )
        return
    left = int(state["left_minor"])
    if left < needed_minor:
        bad(
            "approved amount",
            f"only ${left / 100:.2f} is left of the ${amount:.2f} the owner approved, and "
            f"this video needs about ${needed_minor / 100:.2f}. Only they can approve more.",
        )
        return
    part = int(state.get("presenter_left_minor") or 0)
    if person and part < SMALLEST_PERSON_MINOR:
        bad(
            "approved amount",
            f"${part / 100:.2f} of it is left for the speaking person, and the shortest appearance "
            f"counts ${SMALLEST_PERSON_MINOR / 100:.2f}. Only the owner can approve more for them.",
        )
        return
    ok(
        "approved amount",
        f"${amount:.2f} approved by {state['approved_by']}, ${left / 100:.2f} left, "
        + (f"${part / 100:.2f} of it for the speaking person, " if person else "")
        + f"until {state['expires_at']} (UTC)",
    )


def check_profile_is_a_test_video(path: Path) -> None:
    """The run must be marked a test video, or it would wait for two approvals."""
    try:
        import yaml

        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001
        bad("profile", f"{path} cannot be read: {exc}")
        return
    if data.get("test_run") is not True:
        bad("profile", f"{path} does not say 'test_run: true', so the run would stop and wait")
        return
    ok(
        "profile",
        f"{path.name}: test video, {data.get('target_duration_s')}s "
        f"{data.get('language')} on {data.get('stack_profile')}, presenter {data.get('presenter')}",
    )


def _get(url: str, headers: dict[str, str]) -> tuple[int, bytes]:
    # A client name of our own: Pixabay answers 403 "error code: 1010" to the
    # default Python-urllib agent even when the key is perfectly good, which
    # looked exactly like a dead key until it was tested against a second agent.
    headers = {"User-Agent": "content-engine/1.0", **headers}
    request = urllib.request.Request(url, headers=headers, method="GET")  # noqa: S310
    context = ssl.create_default_context()
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S, context=context) as answer:  # noqa: S310
            return int(answer.status), answer.read(2_000_000)
    except urllib.error.HTTPError as exc:
        return int(exc.code), b""


def _post(url: str, headers: dict[str, str], body: dict[str, object]) -> int:
    headers = {
        "User-Agent": "content-engine/1.0",
        "Content-Type": "application/json",
        **headers,
    }
    request = urllib.request.Request(  # noqa: S310
        url, headers=headers, data=json.dumps(body).encode("utf-8"), method="POST"
    )
    context = ssl.create_default_context()
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S, context=context) as answer:  # noqa: S310
            return int(answer.status)
    except urllib.error.HTTPError as exc:
        return int(exc.code)


def check_openrouter_key() -> None:
    """The key itself, and the money left on the account.

    The model list below is public: it answers 200 to a wrong key too, so it
    says nothing about this one. These two addresses do read the key.
    """
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        return  # check_keys has said so
    try:
        status, body = _get("https://openrouter.ai/api/v1/key", {"Authorization": f"Bearer {key}"})
        if status != 200:
            bad("openrouter key", f"the key was refused ({status})")
            return
        key_left = (json.loads(body).get("data") or {}).get("limit_remaining")
        status, body = _get(
            "https://openrouter.ai/api/v1/credits", {"Authorization": f"Bearer {key}"}
        )
        data = json.loads(body).get("data") or {} if status == 200 else {}
        left = float(data["total_credits"]) - float(data["total_usage"])
        if key_left is not None:  # a key can have a limit of its own
            left = min(left, float(key_left))
    except (KeyError, TypeError, ValueError, AttributeError):
        bad("openrouter key", "accepted, but the credit left could not be read, so it is not proved")
        return
    except Exception as exc:  # noqa: BLE001
        bad("openrouter key", f"openrouter.ai cannot be reached: {exc}")
        return
    if left < OPENROUTER_CREDIT_NEEDED:
        bad(
            "openrouter key",
            f"accepted, but only ${left:.2f} credit is left; the text and the picture check can take "
            f"up to ${OPENROUTER_CREDIT_NEEDED:.2f}",
        )
        return
    ok("openrouter key", f"accepted; ${left:.2f} credit left")


def made_pictures_minor(repo: Path) -> int:
    """The most the AI-made pictures may cost, 0 while the profile does not order any."""
    try:
        import yaml

        profile = repo / "config" / "profiles" / "openai_elevenlabs_pixabay.yaml"
        bindings = yaml.safe_load(profile.read_text(encoding="utf-8"))["bindings"]
        if bindings["image_generation"]["adapter"] != "openrouter_pictures":
            return 0
        from vp.ledger.made_pictures import MOST_MINOR, MOST_ORDERS, reserve_minor

        model = str(bindings["image_generation"].get("model") or "")
        reserve_minor(model)
    except Exception as exc:  # noqa: BLE001
        bad("made pictures", f"their price or limit cannot be read: {exc}")
        return 0
    ok("made pictures", f"{model}, at most {MOST_ORDERS} orders and {MOST_MINOR} cents")
    return MOST_MINOR


def check_script_models(repo: Path) -> None:
    """The new way of writing needs a reader, a writer and a checker, the checker from another company."""
    check_openrouter_model(repo)
    if not NEW_SCRIPT:
        return
    try:
        import yaml
        from vp.ledger.estimate import openrouter_reserve_minor
        from vp.scripting.adapters import OPENROUTER_CHECKER, OPENROUTER_READER

        profile = repo / "config" / "profiles" / "openai_elevenlabs_pixabay.yaml"
        writer = str(yaml.safe_load(profile.read_text(encoding="utf-8")).get("text_model") or "")
    except Exception as exc:  # noqa: BLE001
        bad("new way of writing", f"its models cannot be read: {exc}")
        return
    if writer.split("/", 1)[0] == OPENROUTER_CHECKER.split("/", 1)[0]:
        bad("new way of writing", f"{writer} would check its own company's script")
        return
    dear = [m for m in (OPENROUTER_READER, writer, OPENROUTER_CHECKER)
            if openrouter_reserve_minor(model=m, input_chars=23_000, searches=0) > 1]
    if dear:
        bad("new way of writing", f"{', '.join(dear)} costs more than a cent a question; count the amount again")
        return
    for model in dict.fromkeys((OPENROUTER_READER, OPENROUTER_CHECKER)):
        if model != writer:
            check_openrouter_model(repo, model)
    ok("new way of writing", f"{writer} writes, {OPENROUTER_CHECKER} checks")


def check_openrouter_model(repo: Path, model: str = "") -> None:
    """The text model of the main profile: priced in the rate card, and on the account.

    Both halves matter. Without a price row the pipeline refuses the call rather
    than send one it cannot book (`UnknownPrice`), and without the account the
    first text call of the run would fail after the brief was accepted.
    """
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        bad("text model", "no OPENROUTER_API_KEY in this process")
        return
    try:
        import yaml

        profile = yaml.safe_load(
            (repo / "config" / "profiles" / "openai_elevenlabs_pixabay.yaml").read_text(
                encoding="utf-8"
            )
        )
        model = model or str(profile.get("text_model") or "").strip()
    except Exception as exc:  # noqa: BLE001
        bad("text model", f"the profile cannot be read: {exc}")
        return
    try:
        from vp.ledger.estimate import openrouter_rate, openrouter_reserve_minor

        rate = openrouter_rate(model)
        booked = openrouter_reserve_minor(model=model, input_chars=6000, searches=0)
    except Exception as exc:  # noqa: BLE001
        bad("text model", f"{model} has no price in the rate card: {exc}")
        return
    try:
        status, body = _get(
            f"https://openrouter.ai/api/v1/models/{model}/endpoints",
            {"Authorization": f"Bearer {key}"},
        )
    except Exception as exc:  # noqa: BLE001
        bad("text model", f"openrouter.ai cannot be reached: {exc}")
        return
    if status in (401, 403):
        bad("text model", f"the OpenRouter key was refused ({status})")
        return
    if status == 404:
        bad("text model", f"OpenRouter does not know {model}")
        return
    if status != 200:
        bad("text model", f"openrouter.ai answered {status}")
        return
    try:
        served = len((json.loads(body).get("data") or {}).get("endpoints") or [])
    except ValueError:
        served = 0
    ok(
        "text model",
        f"{model} is served ({served} endpoint(s)); rate card has it at "
        f"${rate['input_per_million']:.2f}/${rate['output_per_million']:.2f} a million "
        f"in/out, so one ordinary call books {booked} cent(s)",
    )


def check_from_merged_main(repo: Path) -> None:
    """The video must come from the merged main, not from whatever branch is checked out."""
    import subprocess

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()

    fetched = subprocess.run(
        ["git", "-C", str(repo), "fetch", "--quiet", "origin", "main"],
        capture_output=True,
        text=True,
        check=False,
    )
    if fetched.returncode != 0:
        bad("merged main", "GitHub cannot be asked for the newest main, so it is not proved")
        return
    head = git("rev-parse", "HEAD")
    main = git("rev-parse", "refs/remotes/origin/main")
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    dirty = git("status", "--porcelain")
    if not head or not main:
        bad("merged main", f"{repo} is not a git working copy with an origin/main")
        return
    if head != main:
        bad(
            "merged main",
            f"the working copy is on {branch} at {head[:7]}, not at origin/main {main[:7]}. "
            "Run: git -C "
            f"{repo} fetch origin && git -C {repo} checkout main && git -C {repo} pull",
        )
        return
    if dirty:
        bad(
            "merged main",
            f"{len(dirty.splitlines())} file(s) in {repo} differ from main. The video must "
            "come from the merged code, so commit them elsewhere or put them aside first.",
        )
        return
    ok("merged main", f"{branch} is exactly origin/main {head[:7]}, nothing changed locally")


def picture_model(profile: object) -> str:
    """The model that looks at the stock clips, as the stack profile names it. "" when it does not."""
    if not isinstance(profile, dict):
        return ""
    named = profile.get("picture_model")
    if not named:
        stock = (profile.get("bindings") or {}).get("stock_broll")
        named = stock.get("model") if isinstance(stock, dict) else ""
    return str(named or "").strip()


def may_look_at_pictures(body: bytes | str, model: str) -> tuple[bool, str]:
    """Does this key's own list of models hold `model`, and does it take pictures?"""
    try:
        rows = {str(m["id"]): m for m in json.loads(body)["data"]}
        row = rows.get(model)
        takes = list(row["architecture"]["input_modalities"]) if row else []
    except (KeyError, TypeError, ValueError):
        return False, "the key's list of models could not be read, so nothing is proved"
    if row is None:
        return False, f"this key may not use {model} (not among its {len(rows)} models)"
    if "image" not in takes:
        return False, f"{model} takes no pictures, only {', '.join(takes)}"
    return True, f"this key may use {model}, and it takes pictures"


def check_picture_model(repo: Path, stack: str) -> None:
    """The check of the stock clips runs after the script is paid, so it is proved before.

    On 29 December the third start of video 1 stopped there: the key was good and the model
    was on the public list, but the account could not pay. The list read here is the key's own.
    """
    name = "picture model"
    try:
        import yaml

        path = repo / "config" / "profiles" / f"{stack}.yaml"
        model = picture_model(yaml.safe_load(path.read_text(encoding="utf-8")))
    except Exception as exc:  # noqa: BLE001
        bad(name, f"the profile cannot be read: {exc}")
        return
    if not model or "OLLAMA_API_KEY" in NEEDED_KEYS:
        bad(name, f"{stack} still has the clips checked by Ollama, which we no longer use")
        return
    try:
        from vp.ledger.estimate import openrouter_rate

        rate = openrouter_rate(model)
    except Exception as exc:  # noqa: BLE001
        bad(name, f"{model} has no price in the rate card: {exc}")
        return
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    try:
        status, body = _get(
            "https://openrouter.ai/api/v1/models/user", {"Authorization": f"Bearer {key}"}
        )
    except Exception as exc:  # noqa: BLE001
        bad(name, f"openrouter.ai cannot be reached: {exc}")
        return
    if status != 200:
        bad(name, f"the key's list of models answered {status}; nothing is proved")
        return
    good, text = may_look_at_pictures(body, model)
    price = f"${rate['input_per_million']:.2f}/${rate['output_per_million']:.2f} a million in/out"
    (ok if good else bad)(name, f"{text}; {price}" if good else text)


def amount_to_continue(run: Path) -> int:
    """Cents a stopped job still needs, by the steps that have already made paid calls."""
    try:
        done = {
            str(row["stage"])
            for row in json.loads((run / "spend-stages.json").read_text(encoding="utf-8"))["stages"]
        }
    except (OSError, KeyError, TypeError, ValueError):
        return AMOUNT_NEEDED_MINOR  # not known, so as much as for a new one
    if "edit_planning" in done:
        return 5
    if "voice" in done:
        return 35
    if "stock" in done or "shot_planning" in done:
        return 35 + PICTURES_MINOR
    return AMOUNT_NEEDED_MINOR


def lips_still_to_pay(profile: Path, go_on: str) -> bool:
    """Does this video show a person whose lips are not yet paid? Not known counts as yes."""
    import yaml
    from person_of import person_of

    try:
        if person_of(profile) == "nobody":
            return False
        # The presenter step's own free check: the look, the permission, the licence, the engine.
        from vp.adapters.lipsync_person import Person

        data = yaml.safe_load(profile.read_text(encoding="utf-8"))
        person = Person.of({"lipsync": data["lipsync"], "test_run": True})
        person.check(str(data["presenter"]), VOICE_ID)
        ok("speaking person", f"{person.presenter.id}: permission, look, licence and engine are in order")
        if not go_on:
            return True
        [spend] = Path(go_on).glob("run_approvals/job_*.json")
        return not json.loads(spend.read_text(encoding="utf-8")).get("presenter_jobs")
    except Exception as exc:  # noqa: BLE001
        bad("speaking person", str(exc))
        return True


def profile_voice(repo: Path, stack: str) -> tuple[str, str]:
    """The voice and the model the stack profile really binds, so no other is tested."""
    try:
        import yaml

        doc = yaml.safe_load((repo / "config" / "profiles" / f"{stack}.yaml").read_text("utf-8"))
        voice = (doc.get("bindings") or {}).get("voice") or {}
        return str(voice.get("voice_id") or ""), str(voice.get("model") or "")
    except Exception:  # noqa: BLE001
        return "", ""


def check_listener() -> None:
    """Not needed to finish. Without it nobody hears a skipped or added word."""
    try:
        from vp.voice import listen

        found = listen.find()
    except Exception as exc:  # noqa: BLE001
        note("voice listener", f"could not be looked for: {exc}")
        return
    if found is None:
        note(
            "voice listener",
            "not installed. The run finishes, but only the sound of the voice is checked, "
            "not whether it said every word",
        )
    else:
        ok("voice listener", "installed")


def _elevenlabs(path: str, key: str) -> tuple[int, object]:
    status, body = _get(f"https://api.elevenlabs.io{path}", {"xi-api-key": key})
    try:
        return status, json.loads(body)
    except ValueError:
        return status, None


def check_voice() -> None:
    """Can this key speak with the profile's voice? Only a proved yes passes.

    The voice comes after the script is paid for, so an answer nobody foresaw
    stops the start too. Only reads are used; nothing is spoken and nothing is
    charged. One thing they cannot show: a restricted key that may read the
    account but may not make speech.
    """
    name = "elevenlabs voice"
    model = VOICE_MODEL
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not key:
        bad(name, "no key in this process")
        return
    try:
        plan_status, plan = _elevenlabs("/v1/user/subscription", key)
        voice_status, voice = _elevenlabs(f"/v1/voices/{VOICE_ID}", key)
        models_status, models = _elevenlabs("/v1/models", key)
    except Exception as exc:  # noqa: BLE001
        bad(name, f"api.elevenlabs.io cannot be reached: {exc}")
        return

    if 401 in (voice_status, plan_status) and voice_status != 200:
        bad(name, f"the key was refused ({voice_status})")
        return
    known_plan = plan_status == 200 and isinstance(plan, dict) and bool(plan.get("tier"))
    tier = str(plan["tier"]).lower() if known_plan else "unknown"
    if voice_status != 200 or not isinstance(voice, dict) or voice.get("voice_id") != VOICE_ID:
        bad(
            name,
            f"this account ({tier} plan) does not have the profile's voice {VOICE_ID} "
            f"(answer {voice_status}). The owner decides about the plan or the voice",
        )
        return

    label = f"{voice.get('name') or VOICE_ID} ({voice.get('category') or 'no category'})"
    # Speaks on every plan: ElevenLabs' own standard voices, and a voice made in
    # this account. Everything else counts as a library voice, which the free
    # plan may not use through the API (elevenlabs.io/pricing/api).
    category = str(voice.get("category") or "").lower()
    own = voice.get("is_owner") is True and category in ("cloned", "generated", "professional")
    if category != "premade" and not own:
        if not known_plan:
            bad(name, f"{label} is a library voice and the plan cannot be read ({plan_status})")
            return
        if tier == "free":
            bad(
                name,
                f"{label} is a library voice, and the free plan may not use those through "
                "the API. The owner decides about the plan or the voice",
            )
            return
    if known_plan:
        state = str(plan.get("status") or "").lower()
        if state not in ("active", "trialing", "free"):
            bad(name, f"the {tier} plan is not in use (status: {state or 'none'})")
            return

    offered = models if models_status == 200 and isinstance(models, list) else []
    if not any(
        isinstance(m, dict) and m.get("model_id") == model and m.get("can_do_text_to_speech")
        for m in offered
    ):
        bad(name, f"the model {model} is not offered to this key ({models_status})")
        return
    ok(name, f"{label} speaks with {model} on the {tier} plan")

    try:
        left = int(plan["character_limit"]) - int(plan["character_count"])
    except (KeyError, TypeError, ValueError):
        note("elevenlabs characters", "how many are left could not be read")
        return
    if left < VOICE_CHARACTERS_NEEDED and not plan.get("can_extend_character_limit"):
        bad("elevenlabs characters", f"{left} left; one video can need {VOICE_CHARACTERS_NEEDED}")
    else:
        ok("elevenlabs characters", f"{left} left")


def check_stock() -> None:
    """Pixabay takes its key in the query string; that is the provider's own design.

    The URL is never printed, on success or failure, because it carries the key.
    """
    key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not key:
        bad("pixabay", "no key in this process")
        return
    from urllib.parse import urlencode

    query = urlencode({"key": key, "q": "news", "per_page": 3, "safesearch": "true"})
    try:
        status, body = _get(f"https://pixabay.com/api/videos/?{query}", {})
    except Exception as exc:  # noqa: BLE001
        bad("pixabay", f"pixabay.com cannot be reached: {type(exc).__name__}")
        return
    if status == 200:
        try:
            hits = len(json.loads(body).get("hits", []))
        except ValueError:
            hits = 0
        if hits < 1:
            bad("pixabay", "a test search found no clips")
            return
        ok("pixabay", f"the key works; a test search found {hits} clips")
    elif status in (400, 401, 403):
        bad("pixabay", f"the key was refused ({status})")
    else:
        bad("pixabay", f"answered {status}, so it is not proved; try again")


def main(argv: list[str]) -> int:
    global NEEDED_KEYS
    online = "--online" in argv
    offline = "--offline" in argv  # a rehearsal: fixtures, no key, no paid call
    test_video = "--test-video" in argv
    repo = Path(os.environ.get("VP_REPO", "")) if os.environ.get("VP_REPO") else Path.cwd()
    profile = go_on = ""
    for arg in argv:
        if arg.startswith("--continue="):
            go_on = arg.split("=", 1)[1]
        if arg.startswith("--profile="):
            profile = arg.split("=", 1)[1]
    stack = ""
    optional: tuple[str, ...] = ()
    if profile:
        try:
            import yaml

            stack = str(
                (yaml.safe_load(Path(profile).read_text(encoding="utf-8")) or {}).get(
                    "stack_profile"
                )
                or ""
            )
        except Exception:  # noqa: BLE001
            stack = ""
        if stack:
            try:
                required, optional = profile_secrets(repo, stack)
                if required:
                    NEEDED_KEYS = required
            except OSError as exc:
                bad("stack profile", f"{stack} cannot be read: {exc}")
    print(f"Checks for the video. Repository: {repo}")
    if stack:
        print(f"Stack profile: {stack} (its own secret_refs say which keys are needed)")
    if stack:
        bound_voice, bound_model = profile_voice(repo, stack)
        if bound_voice and bound_model:
            globals()["VOICE_ID"] = bound_voice
            globals()["VOICE_MODEL"] = bound_model
        elif not offline:
            bad("elevenlabs voice", f"{stack} does not name both a voice and its model")
    if offline:
        note("keys", "none needed; the rehearsal runs on fixtures")
    else:
        check_keys(optional)
    check_browser()
    check_ffmpeg()
    check_ffprobe()
    check_face_finder()
    check_font(repo)
    check_room_on_disk(os.environ.get("VP_OUT_ROOT", "E:/content-engine/runs"))
    if not offline:
        check_from_merged_main(repo)
        check_spend_record()
        check_listener()
    if test_video:
        check_profile_is_a_test_video(Path(profile))
        lips = lips_still_to_pay(Path(profile), go_on)
        needed = amount_to_continue(Path(go_on)) if go_on else AMOUNT_NEEDED_MINOR
        needed += made_pictures_minor(repo)
        check_test_amount(needed + (SMALLEST_PERSON_MINOR if lips else 0), lips)
    if online:
        check_openrouter_key()
        check_script_models(repo)
        check_picture_model(repo, stack)
        check_voice()
        check_stock()
    else:
        note("network checks", "skipped; pass --online to read the model list and the voice")
    print()
    if _bad:
        print(f"STOP: {len(_bad)} check(s) failed: {', '.join(_bad)}")
        return 1
    print("All checks passed. Nothing was spent.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
