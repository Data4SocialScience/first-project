"""Find the presenter's face with MediaPipe (Apache-2.0); InsightFace is not used.

The same file runs on this PC for the free check before upload and inside the
GPU job, where it stands in for InsightFace in LatentSync and LivePortrait.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

# MediaPipe mesh points, "left" = left side of the picture, outer to inner.
LEFT_BROW = (70, 63, 105, 66, 107)
RIGHT_BROW = (336, 296, 334, 293, 300)
LEFT_EYE = (33, 159, 133, 145)
RIGHT_EYE = (362, 386, 263, 374)
MOUTH_CORNERS = (61, 291)
LOWER_BRIDGE, NOSE_TIP, LEFT_WING, RIGHT_WING = 195, 4, 129, 358
# Face outline below the brows, ear to chin to ear.
JAW = (127, 234, 93, 132, 58, 172, 136, 150, 149, 176, 148, 152,
       377, 400, 378, 379, 365, 397, 288, 361, 323, 454, 356)


@dataclass(frozen=True)
class Face:
    points: np.ndarray  # (478, 2) pixels
    box: tuple[float, float, float, float]
    score: float
    others: int  # other faces of at least a quarter of this face's area


class FaceFinder:
    """One face per picture: the largest. Pictures are RGB arrays."""

    def __init__(self, model_path, min_score=0.5):
        import mediapipe as mp
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision

        self._mp = mp
        self._detector = mp.solutions.face_detection.FaceDetection(
            model_selection=1, min_detection_confidence=min_score)
        # Bytes, not a path: MediaPipe on Windows cannot open every path.
        options = python.BaseOptions(
            model_asset_buffer=Path(model_path).read_bytes(),
            delegate=python.BaseOptions.Delegate.CPU)
        self._landmarks = vision.FaceLandmarker.create_from_options(
            vision.FaceLandmarkerOptions(base_options=options, num_faces=1))

    def close(self):
        self._detector.close()
        self._landmarks.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def find(self, rgb) -> Face | None:
        import cv2

        height, width = rgb.shape[:2]
        found = []
        for item in self._detector.process(rgb).detections or []:
            box = item.location_data.relative_bounding_box
            found.append((box.width * width * box.height * height, box, float(item.score[0])))
        if not found:
            return None
        found.sort(key=lambda row: row[0], reverse=True)
        area, box, score = found[0]
        side = max(box.width * width, box.height * height) * 1.5
        if side <= 0:
            return None
        x = (box.xmin + box.width / 2) * width - side / 2
        y = (box.ymin + box.height / 2) * height - side / 2
        to_picture = np.array([[side / 256, 0, x], [0, side / 256, y]], dtype=np.float32)
        crop = cv2.warpAffine(rgb, to_picture, (256, 256),
                              flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                              borderMode=cv2.BORDER_REPLICATE)
        marks = self._landmarks.detect(
            self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=crop)).face_landmarks
        if not marks:
            return None
        local = np.array([(p.x * 256, p.y * 256, 1) for p in marks[0]], dtype=np.float32)
        points = local @ to_picture.T
        low, high = points.min(axis=0), points.max(axis=0)
        others = sum(1 for row in found[1:] if row[0] >= area / 4)
        return Face(points, (*map(float, low), *map(float, high)), score, others)


def as_106(points):
    """Put MediaPipe points in the 106 slots the two models read.

    LatentSync aligns on brows and nose; LivePortrait on eyes and mouth corners
    and on how far the points reach. All other slots hold the outline, so the
    reach (brows to chin, ear to ear) is right too.
    """
    out = np.empty((106, 2), dtype=np.float32)
    out[:] = points[list(JAW)][np.arange(106) % len(JAW)]
    for slot, mark in zip((43, 48, 49, 51, 50), LEFT_BROW, strict=True):
        out[slot] = points[mark]
    for slot, mark in zip((101, 102, 103, 104, 105), RIGHT_BROW, strict=True):
        out[slot] = points[mark]
    for slot, mark in zip((35, 40, 39, 33), LEFT_EYE, strict=True):
        out[slot] = points[mark]
    for slot, mark in zip((89, 94, 93, 87), RIGHT_EYE, strict=True):
        out[slot] = points[mark]
    out[52], out[61] = points[MOUTH_CORNERS[0]], points[MOUTH_CORNERS[1]]
    out[74], out[86] = points[LOWER_BRIDGE], points[NOSE_TIP]
    out[77], out[83] = points[LEFT_WING], points[RIGHT_WING]
    return out


class LatentSyncFaceDetector:
    """Same call as LatentSync's own detector: picture -> (box, 106 points)."""

    MAX_GAP = 10  # frames (0.4 s) a face may be missed before the job stops

    def __init__(self, model_path):
        self._finder = FaceFinder(model_path)
        self._last, self._gap = None, 0

    def __call__(self, frame, threshold=0.5):
        face = self._finder.find(np.ascontiguousarray(frame))
        if face is None:
            self._gap += 1
            if self._last is None or self._gap > self.MAX_GAP:
                return None, None
            return self._last
        height, width = frame.shape[:2]
        x1, y1, x2, y2 = face.box
        box = (max(0, int(x1)), max(0, int(y1)), min(width, int(x2)), min(height, int(y2)))
        self._last, self._gap = (box, as_106(face.points)), 0
        return self._last


class _PortraitFace:
    def __init__(self, face):
        self.bbox = np.array(face.box, dtype=np.float32)
        self.landmark_2d_106 = as_106(face.points)


class LivePortraitFaceAnalysis:
    """Same calls as LivePortrait's FaceAnalysisDIY; pictures arrive as BGR."""

    model_path = None  # set by the job before LivePortrait is loaded

    def __init__(self, **_):
        self._finder = FaceFinder(self.model_path)

    def prepare(self, **_):
        pass

    def warmup(self):
        pass

    def get(self, img_bgr, **_):
        face = self._finder.find(np.ascontiguousarray(img_bgr[..., ::-1]))
        return [_PortraitFace(face)] if face else []
