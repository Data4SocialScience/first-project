S=E:/content-engine/coordination/roles/voice/tools; L=E:/content-engine/models/listener; cd /e/content-engine/work/voice
/e/content-engine/archive/content-engine-stack/ffmpeg/bin/ffmpeg.exe -v error -y -t 8 -i $S/snd/art_0b73ccf89d0a.wav $S/ears/h8.wav
date +%T
printf '{"path": "%s", "language": "ur"}\n' $S/ears/h8.wav | PYTHONUTF8=1 HF_HUB_OFFLINE=1 $L/.venv/Scripts/python.exe -X faulthandler -P src/vp/voice/listen_worker.py $L/faster-whisper-large-v3 2>&1 | tail -n 25 | cut -c1-500; echo "exit ${PIPESTATUS[1]}"; date +%T
