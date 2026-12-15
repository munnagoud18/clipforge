import logging
from pathlib import Path

import cv2

logger = logging.getLogger(__name__)


def _detect_face_center_x(frame_bgr, mp_detector, haar_detector) -> float | None:
    h, w, _ = frame_bgr.shape
    if w <= 0 or h <= 0:
        return None

    if mp_detector is not None:
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        res = mp_detector.process(rgb)
        if res.detections:
            # Pick largest / highest-confidence face
            best = max(
                res.detections,
                key=lambda d: d.location_data.relative_bounding_box.width * d.location_data.relative_bounding_box.height,
            )
            bbox = best.location_data.relative_bounding_box
            cx = float(bbox.xmin + bbox.width / 2.0)
            return max(0.0, min(1.0, cx))

    if haar_detector is not None:
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        faces = haar_detector.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=5, minSize=(40, 40))
        if len(faces) > 0:
            x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])
            return max(0.0, min(1.0, (x + fw / 2.0) / float(w)))

    return None


def compute_smooth_crop_x_expression(
    video_path: str | Path,
    start: float,
    end: float,
    src_width: int,
    src_height: int,
    crop_width: int,
    sample_fps: float = 1.0,
) -> str:
    """
    Track active speaker/face horizontally across [start, end] using MediaPipe (with OpenCV fallback)
    and return a smooth piecewise-linear FFmpeg `crop=x=...` expression.
    """
    max_x = max(0, src_width - crop_width)
    if max_x == 0:
        return "0"

    default_x = max_x // 2
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return str(default_x)

    mp_detector = None
    haar_detector = None
    try:
        import mediapipe as mp

        mp_detector = mp.solutions.face_detection.FaceDetection(model_selection=1, min_detection_confidence=0.5)
    except Exception as exc:
        logger.debug("MediaPipe unavailable, using OpenCV Haar cascade: %s", exc)
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        haar_detector = cv2.CascadeClassifier(cascade_path)

    duration = max(0.5, end - start)
    native_fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    if native_fps <= 0 or native_fps > 120:
        native_fps = 30.0
    stride = max(1, int(round(native_fps / min(sample_fps, 2.0))))
    total_frames = int(duration * native_fps)
    raw_points: list[tuple[float, float]] = []

    try:
        cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000.0)
        for frame_idx in range(total_frames + 1):
            if not cap.grab():
                break
            if frame_idx % stride != 0:
                continue
            ok, frame = cap.retrieve()
            if not ok:
                break
            t = frame_idx / native_fps
            cx = _detect_face_center_x(frame, mp_detector, haar_detector)
            if cx is not None:
                target_x = max(0.0, min(float(max_x), cx * src_width - crop_width / 2.0))
                raw_points.append((t, target_x))
    finally:
        cap.release()
        if mp_detector is not None:
            mp_detector.close()

    if not raw_points:
        return str(default_x)

    # Exponential moving average + deadband to prevent camera jitter
    smoothed: list[tuple[float, int]] = []
    ema_x = raw_points[0][1]
    alpha = 0.25
    for t_val, x_val in raw_points:
        if abs(x_val - ema_x) > crop_width * 0.05:
            ema_x = alpha * x_val + (1.0 - alpha) * ema_x
        smoothed.append((round(t_val, 2), int(round(ema_x))))

    # Downsample to ~1 keyframe per 1.5s so FFmpeg expression stays compact
    keyframes: list[tuple[float, int]] = [smoothed[0]]
    for t_val, x_val in smoothed[1:]:
        if (t_val - keyframes[-1][0]) >= 1.5 and abs(x_val - keyframes[-1][1]) >= 12:
            keyframes.append((t_val, x_val))

    if len(keyframes) == 1:
        return str(keyframes[0][1])

    # Build nested if(lt(t, t1), lerp, ...) expression
    expr = str(keyframes[-1][1])
    for i in range(len(keyframes) - 2, -1, -1):
        t0, x0 = keyframes[i]
        t1, x1 = keyframes[i + 1]
        dt = max(0.05, t1 - t0)
        lerp = f"({x0}+({x1}-{x0})*(t-{t0})/{dt:.2f})"
        expr = f"if(lt(t,{t1}),{lerp},{expr})"

    return expr
