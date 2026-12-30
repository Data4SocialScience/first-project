"""The recogniser, run by the listener's own Python (see listen.py). Never import vp here.

One request per line: {"path": wav, "language": "ur" or "en"}. One answer per line.
It is not told the script: a recogniser that knows the text hears what it expects.
"""

from __future__ import annotations

import json
import os
import sys


def main() -> None:
    from faster_whisper import WhisperModel  # type: ignore[import-not-found]

    model = WhisperModel(
        sys.argv[1],
        device="cpu",
        compute_type="int8",
        cpu_threads=min(8, os.cpu_count() or 4),
        local_files_only=True,
    )
    for line in sys.stdin:
        try:
            request = json.loads(line)
            segments, _ = model.transcribe(
                request["path"],
                language=request["language"],
                beam_size=1,  # 5 took 1.6 times as long and understood no more
                temperature=[0.0, 0.2, 0.4],
                word_timestamps=True,
                condition_on_previous_text=False,
            )
            words: list[list[object]] = []
            for word in (w for segment in segments for w in segment.words or ()):
                if words and not word.word.startswith(" "):
                    last = words[-1]  # ".2" after "$1"
                    last[0], last[2] = f"{last[0]}{word.word}", float(word.end)
                else:
                    times = [float(word.start), float(word.end), float(word.probability)]
                    words.append([word.word.strip(), *times])
            answer: dict[str, object] = {"words": words}
        except Exception as exc:
            answer = {"error": f"{type(exc).__name__}: {exc}"}
        print(json.dumps(answer), flush=True)


if __name__ == "__main__":
    main()
