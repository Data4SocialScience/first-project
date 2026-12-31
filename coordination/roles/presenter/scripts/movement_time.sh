# How long does the check of the longest recording take? Bash, from a temporary folder, on a free PC.
# A real recording of 212 s (180 s are used), clean 30: the slow case, most pictures have to be made.
E=E:/content-engine/work/avatar-engine
s=$(date +%s); PYTHONPATH=$E/src $E/.venv/Scripts/python.exe -m presenter_jobs check-video "${1:-E:/content-engine/videos_for_test/man_with glasses.mp4}" long 2>/dev/null | cut -c1-2000
echo "$(( $(date +%s)-s )) seconds"
