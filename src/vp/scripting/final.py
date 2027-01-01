"""The Script lead calls a ready script final, for exactly the text and marks it holds now.

    uv run python -m vp.scripting.final <file>                     shows the marks, changes nothing
    uv run python -m vp.scripting.final <file> --by "Script lead"  saves the "final" in the file

A test video then goes on at approval 1 when its marks are about the sound only. It is written down
as the Script lead's, never as the owner's. A changed text needs a new final.

A program of its own and no `vp` command: outside this folder only the pipeline knows the new way of
writing (`test_only_the_pipeline_and_the_registration_know_the_new_stage`).
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from vp.failures import PipelineFailure
from vp.scripting.ready import LEAD, beyond_style, final_in, say_final


def main(argv: Sequence[str] | None = None) -> int:
    """0: a test video does not stop for this text at approval 1. 4: it waits for a person."""
    ask = argparse.ArgumentParser(prog="python -m vp.scripting.final")
    ask.add_argument("file", type=Path, help="the ready script (VP_READY_SCRIPT)")
    ask.add_argument("--by", default="", help=f"only '{LEAD}'; without it nothing is written")
    given = ask.parse_args(argv)
    try:
        if given.by:
            say_final(given.file, given.by)
        script, final = final_in(given.file)
    except PipelineFailure as exc:
        print(f"NOTHING WAS WRITTEN: {exc.message}")
        return 1
    marks = script.get("for_readers") or []
    others = beyond_style(script)
    for mark in marks:
        kind = "A PERSON DECIDES" if mark in others else "style only"
        print(f"  - [{kind}] {mark.get('text', '')}\n    Why: {mark.get('reason', '')}")
    if not marks:
        print("No sentence is marked: a test video does not wait at approval 1.")
    if final is None:
        print("NOT FINAL: nobody has called this text final.")
    elif final.problem:
        print(f"THE FINAL DOES NOT COUNT for approval 1: {final.problem}")
    else:
        print(f"FINAL: the {LEAD} called exactly this text final at {final.at}.")
    return 0 if not marks or (final is not None and not final.problem) else 4


if __name__ == "__main__":
    raise SystemExit(main())
