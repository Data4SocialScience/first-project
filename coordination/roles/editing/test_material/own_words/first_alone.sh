#!/bin/bash
# first.sh <log> <command...>: once Presenter's paid lips job no longer waits, start with priority (coordinator's yes, 30 Dec, repair only)
L=$1; shift; T="uv run --no-project python E:/content-engine/coordination/tools/pc_turn.py"
while $T --who | grep "^waits" | grep -qi latentsync; do sleep 15; done
PC_TURN_FIRST=1 $T editing --alone -- "$@" > $L 2>&1
