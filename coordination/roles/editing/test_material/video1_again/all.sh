#!/bin/bash
# all.sh <out folder>: plan video 1 again from its saved clips, make both films, and put old and new side by side.
# Start it from the working copy through pc_turn.py. No provider is called.
set -e
A=E:/content-engine/coordination/roles/editing/test_material/video1_again; P=.venv/Scripts/python.exe
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
mkdir -p "$1"; $P $A/again.py "$1" plan | tee "$1/plan.log"
if grep -q "edit check FAIL" "$1/plan.log"; then echo "plan refused, nothing rendered"; exit 1; fi
$P $A/again.py "$1" wide master
$P $A/again.py "$1" tall master
bash $A/side_by_side.sh "$1" wide_master.mp4 tall_master.mp4
