# Bundled model — licence inventory

| File | What it is | Source | Licence | Licence evidence | Retrieved | SHA-256 |
|---|---|---|---|---|---|---|
| `face_detection_short_range.tflite` | BlazeFace short range: finds faces in a picture; it does not recognise anybody | Google MediaPipe, from the `mediapipe` Python package | Apache License 2.0 | `LICENSE-MediaPipe.txt` (bundled alongside, verbatim) | 2026-12-30 | `bbff11cebd1eb27a1e004cae0b0e63ec8c551cbf34a4451148b4908b8db3eca8` |

Used by `vp/media/people.py`. It runs on this computer:
no picture leaves it, nothing is paid, it recognises nobody and no data about a face is stored.

Source of the copy: `mediapipe/modules/face_detection/face_detection_short_range.tflite` in the
PyPI package `mediapipe` 0.10.21. The package itself is not used and not installed here.

# The packages that run it

| Package (exact version in `pyproject.toml`) | Licence | What it brings inside itself (Windows build) |
|---|---|---|
| `opencv-python-headless` 4.11.0.86 | OpenCV: Apache 2.0; the Python wrapper: MIT | `opencv_videoio_ffmpeg4110_64.dll`: FFmpeg, **LGPL 2.1 or later**, built without `--enable-gpl` and `--enable-nonfree`; in it libvpx, libaom and openh264 (all BSD). Inside `cv2.pyd`: Intel IPP (Intel's own free licence), protobuf and flatbuffers and other small libraries |
| `numpy` 1.26.4 | BSD 3-Clause | OpenBLAS and LAPACK (BSD); GCC runtime (GPL 3 **with the runtime exception**, which allows closed products) and libquadmath (LGPL 2.1 or later) in the OpenBLAS file |

The full texts lie in the installed packages: `cv2/LICENSE-3RD-PARTY.txt`,
`opencv_python_headless-*.dist-info/` and `numpy-*.dist-info/LICENSE.txt`. The builds for Linux and
macOS contain more libraries (OpenSSL and others, no Qt); look at that file again before using them.

What this means for a product we sell (a reading of the licences, not legal advice):
- **We run it on our own computers and sell videos or access:** nothing is handed out, so
  there is nothing to do. The licences put no condition on the videos.
- **We hand out a program to customers:** selling is allowed and our own code stays closed. Keep
  the licence texts with the program. For the LGPL parts also leave the files separate, so that
  the customer can replace them, do not forbid that in our terms, and say where the source is.
- **The FFmpeg file of OpenCV is not needed.** `vp/media/people.py` never opens a video with
  OpenCV and the file is not even loaded (checked 2026-12-30). An installer can leave it out,
  and with it the patent question of the H.264 encoder (openh264).
- This is separate from the `ffmpeg` program that makes our videos. That one has a licence of its
  own, which depends on the build that is installed, and must be looked at before a program is
  handed out.
