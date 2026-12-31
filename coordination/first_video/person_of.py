# ruff: noqa
"""Who speaks in a video: prints "nobody", or the person and their settings file. Reads only.

    python person_of.py <profile.yaml or the brief.yaml of a run>
"""
import os, sys
from pathlib import Path
import yaml


def person_of(path):
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("no settings in it")
    from vp.pipeline import presenter_asked_for  # the program's own rule, so run this in a work copy

    if not presenter_asked_for(data):
        return "nobody"
    lips = data.get("lipsync")
    if not isinstance(lips, dict) or not lips.get("presenter") or not lips.get("settings"):
        raise ValueError("it shows a person, but does not say who (lipsync: settings, presenter)")
    return f"{lips['presenter']} from {os.path.normcase(os.path.abspath(str(lips['settings'])))}"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        print(person_of(sys.argv[1]))
    except Exception as exc:
        sys.exit(f"{sys.argv[1:]}: {exc}")
