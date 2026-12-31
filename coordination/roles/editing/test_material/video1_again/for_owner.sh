#!/bin/bash
# for_owner.sh <folder made by old_captions.py>: both films, old beside repaired, and phone copies. No provider is called.
set -e
A=E:/content-engine/coordination/roles/editing/test_material/video1_again
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
.venv/Scripts/python.exe $A/again.py "$1" wide master
.venv/Scripts/python.exe $A/again.py "$1" tall master
sed "s/text='NEW'/text='REPAIRED'/; s/video1_old_new_/video1_old_repaired_/g" $A/side_by_side.sh > "$1/side.sh"
bash "$1/side.sh" "$1" wide_master.mp4 tall_master.mp4
