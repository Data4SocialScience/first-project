"""Waiting line for heavy programs on this PC: two places, shared by all sessions.

uv run --no-project python E:/content-engine/coordination/tools/pc_turn.py <who> [--alone] -- <program and its arguments>
uv run --no-project python E:/content-engine/coordination/tools/pc_turn.py --who      (who runs, who waits)

It waits for a free place, runs the program, and gives the place back, also after a crash (Windows
frees the lock when the process ends). First come, first served: each waiting program holds a ticket in
pc_turn/line, and nobody takes a place while an older ticket is alive. --alone waits for both places: renders and measurements.
PC_TURN_FIRST=1 in the environment goes to the front of the line: only after a yes from the coordinator.
"""
import msvcrt, os, shutil, subprocess, sys, time
from pathlib import Path

HOME = Path(os.environ.get("PC_TURN_DIR") or Path(__file__).parent / "pc_turn")
PLACES = 2


def take(n):
    handle = open(HOME / f"place{n}.lock", "a+b")
    try:
        handle.seek(1000)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        return handle
    except OSError:
        handle.close()
        return None


def note(n, text):
    (HOME / f"place{n}.txt").write_text(text, encoding="utf-8")


def ticket(text):
    """My place in the line: a file named after the time, locked as long as I wait."""
    line = HOME / "line"
    line.mkdir(exist_ok=True)
    now = time.time_ns() // (10 if os.environ.get("PC_TURN_FIRST") == "1" else 1)  # smaller = earlier
    path = line / f"{now:020d}_{os.getpid()}.ticket"
    handle = open(path, "a+b")
    handle.write(text.encode("utf-8")[:400])
    handle.flush()
    while not lock_ticket(handle):  # another one is just looking whether it is alive
        time.sleep(0.05)
    return path, handle


def lock_ticket(handle):
    try:
        handle.seek(1_000_000)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        return True
    except OSError:
        return False


def alive(path):
    """False when its program is gone; then the ticket is thrown away."""
    try:
        with open(path, "r+b") as handle:
            if not lock_ticket(handle):
                return True
            handle.seek(1_000_000)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        path.unlink()
        return False
    except FileNotFoundError:
        return False
    except OSError:  # just being made
        return True


def waiting():
    return [path for path in sorted((HOME / "line").glob("*.ticket")) if alive(path)]


def show():
    for n in range(PLACES):
        held = take(n)
        file = HOME / f"place{n}.txt"
        print(f"place {n + 1}:", "free" if held else file.read_text(encoding="utf-8") if file.exists() else "taken")
        if held:
            held.close()
    for n, path in enumerate(waiting(), 1):
        try:
            print(f"waits {n}:", path.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            pass


def main(args):
    HOME.mkdir(exist_ok=True)
    if args == ["--who"]:
        return show()
    if "--" not in args or not args[: args.index("--")] or not args[args.index("--") + 1 :]:
        sys.exit(__doc__)
    cut = args.index("--")
    who, alone, program = args[0], "--alone" in args[:cut], args[cut + 1 :]
    found = shutil.which(program[0])  # also a path from this folder, such as .venv/Scripts/python.exe
    if not found:
        sys.exit(f"not found: {program[0]}")
    program[0] = os.path.abspath(found)
    held, told = {}, False
    mine, open_ticket = ticket(f"{who}{' (alone)' if alone else ''}, since {time.strftime('%H:%M')}: {' '.join(program)[:120]}")
    while True:
        # Who already holds a place goes on to the second one: waiting for someone who came to the
        # front meanwhile, and who needs this very place, would block both for ever.
        if not held and any(path.name < mine.name for path in waiting()):
            ready = False
        elif alone:  # always in the same order, so two of them cannot block each other
            while len(held) < PLACES and (got := take(len(held))):
                held[len(held)] = got
                note(len(held) - 1, f"{who} (alone), since {time.strftime('%H:%M')}")
            ready = len(held) == PLACES
        else:
            for n in range(PLACES):
                if got := take(n):
                    held[n] = got
                    note(n, f"{who}, since {time.strftime('%H:%M')}: {' '.join(program)[:120]}")
                    break
            ready = bool(held)
        if ready:
            break
        if not told:
            print(f"{time.strftime('%H:%M:%S')} waiting for a place on the PC", flush=True)
            told = True
        time.sleep(3)
    open_ticket.close()
    mine.unlink(missing_ok=True)
    print(f"{time.strftime('%H:%M:%S')} started", flush=True)
    try:
        return subprocess.call(program)
    finally:
        for handle in held.values():
            handle.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
