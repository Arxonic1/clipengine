"""Stage 6: Reframe horizontal video to vertical (9:16) with smart crop.

Strategy:
1. Sample frames at regular intervals
2. Detect ALL faces per frame using MediaPipe FaceLandmarker (Tasks API)
3. Track mouth/lip movement across frames to identify the active speaker
4. Crop to the speaker's position; fall back to center crop if detection fails
5. FFmpeg crop + scale to 1080x1920

All crop dimensions are rounded to even numbers (FFmpeg requirement).
"""

import logging
import subprocess
from pathlib import Path
from collections import defaultdict
from config import config

logger = logging.getLogger(__name__)

# Check MediaPipe availability (Tasks API — 0.10.x+)
_HAS_MEDIAPIPE = False
_HAS_FACE_LANDMARKER = False
try:
    import mediapipe as mp
    import cv2
    import numpy as np
    _HAS_MEDIAPIPE = True
    # Verify the Tasks API is available
    _fl_class = mp.tasks.vision.FaceLandmarker
    _HAS_FACE_LANDMARKER = True
except (ImportError, AttributeError):
    pass

# Path to the face landmarker model
MODEL_PATH = Path(__file__).parent.parent / "models" / "face_landmarker.task"

TARGET_WIDTH = 1080
TARGET_HEIGHT = 1920
SAMPLE_INTERVAL = 0.5  # Sample a frame every 0.5s for face detection


def _make_even(n: int) -> int:
    """Round to nearest even number (FFmpeg requires even dimensions)."""
    return n if n % 2 == 0 else n - 1


def _assign_face_to_slot(center_x: float, slots: dict[int, dict], slot_threshold: float = 0.12) -> int:
    """Assign a detected face to an existing spatial slot or create a new one.

    Slots group faces by approximate horizontal position so we can track
    the same person across frames even if the bbox shifts slightly.
    Returns the slot id.
    """
    for slot_id, slot in slots.items():
        if abs(slot["avg_cx"] - center_x) < slot_threshold:
            return slot_id
    # New slot
    new_id = max(slots.keys(), default=-1) + 1
    slots[new_id] = {"avg_cx": center_x, "count": 0, "lip_gaps": []}
    return new_id


def _detect_face_positions(video_path: Path) -> list[dict]:
    """Sample frames, detect ALL faces, and identify the active speaker.

    Uses MediaPipe FaceLandmarker (Tasks API) with lip landmark distance
    (landmarks 13 ↔ 14) variation to find the speaker.

    Returns list of {time, center_x} for the identified speaker only,
    where center_x is 0.0–1.0 relative to frame width.
    """
    if not _HAS_FACE_LANDMARKER or not MODEL_PATH.exists():
        if not _HAS_MEDIAPIPE:
            logger.info("MediaPipe or OpenCV not installed — using center crop")
        elif not MODEL_PATH.exists():
            logger.warning(f"Face landmarker model not found at {MODEL_PATH} — using center crop")
        else:
            logger.info("FaceLandmarker not available — using center crop")
        return []

    cap = None
    landmarker = None

    try:
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            logger.warning(f"Could not open video for face detection: {video_path.name}")
            return []

        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if total_frames <= 0 or fps <= 0:
            return []

        duration = total_frames / fps

        # Create FaceLandmarker
        opts = mp.tasks.vision.FaceLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(MODEL_PATH)),
            num_faces=6,
            output_face_blendshapes=False,
            output_facial_transformation_matrixes=False,
            min_face_detection_confidence=0.4,
            min_face_presence_confidence=0.4,
            min_tracking_confidence=0.4,
        )
        landmarker = mp.tasks.vision.FaceLandmarker.create_from_options(opts)

        slots: dict[int, dict] = {}
        slot_positions: dict[int, list[dict]] = defaultdict(list)
        current_time = 0.0

        while current_time < duration:
            frame_num = int(current_time * fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
            ret, frame = cap.read()
            if not ret:
                break

            # Convert BGR → RGB for MediaPipe
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)

            result = landmarker.detect(mp_image)

            if result.face_landmarks:
                for face_lm in result.face_landmarks:
                    # face_lm is a list of NormalizedLandmark objects
                    # Nose tip = landmark 1 for horizontal center
                    center_x = face_lm[1].x
                    center_x = max(0.0, min(1.0, center_x))

                    # Lip gap — vertical distance between upper and lower lip
                    # Landmark 13 = upper lip center, 14 = lower lip center
                    upper_lip_y = face_lm[13].y
                    lower_lip_y = face_lm[14].y
                    lip_gap = abs(lower_lip_y - upper_lip_y)

                    slot_id = _assign_face_to_slot(center_x, slots)
                    slot = slots[slot_id]
                    # Update running average of center_x
                    slot["avg_cx"] = (slot["avg_cx"] * slot["count"] + center_x) / (slot["count"] + 1)
                    slot["count"] += 1
                    slot["lip_gaps"].append(lip_gap)

                    slot_positions[slot_id].append({"time": current_time, "center_x": center_x})

            current_time += SAMPLE_INTERVAL

        if not slots:
            logger.info("No faces detected in video — using center crop")
            return []

        # Pick the slot with the highest lip-gap variance (= most speech)
        import statistics
        best_slot = None
        best_variance = -1.0
        for slot_id, slot in slots.items():
            if len(slot["lip_gaps"]) < 3:
                continue
            var = statistics.variance(slot["lip_gaps"])
            if var > best_variance:
                best_variance = var
                best_slot = slot_id

        if best_slot is None:
            # Not enough data — fall back to the most frequently detected face
            best_slot = max(slots, key=lambda sid: slots[sid]["count"])

        positions = slot_positions[best_slot]
        total_samples = max(1, int(duration / SAMPLE_INTERVAL))
        avg_cx = slots[best_slot]["avg_cx"]
        logger.info(
            f"Speaker detected: slot {best_slot} at x={avg_cx:.2f} "
            f"(lip variance {best_variance:.6f}), "
            f"{len(positions)}/{total_samples} samples, "
            f"{len(slots)} face(s) tracked"
        )
        return positions

    except Exception as e:
        logger.warning(f"Face detection failed: {e}. Falling back to center crop.")
        return []

    finally:
        if cap is not None:
            cap.release()
        if landmarker is not None:
            landmarker.close()


def _smooth_positions(positions: list[dict]) -> float:
    """Calculate a single smoothed center_x from the speaker's face positions.

    For MVP we use one static crop position per clip (not dynamic tracking).
    Uses a trimmed mean (drop top/bottom 10%) to reduce outlier influence
    from frames where the face bbox jittered or detection was noisy.
    """
    if not positions:
        return 0.5

    xs = sorted(p["center_x"] for p in positions)
    n = len(xs)
    if n < 5:
        # Too few samples to trim — plain average
        return sum(xs) / n

    # Trim 10% from each end
    trim = max(1, n // 10)
    trimmed = xs[trim : n - trim]
    return sum(trimmed) / len(trimmed)


def _build_crop_filter(
    source_width: int,
    source_height: int,
    face_center_x: float | None,
) -> str:
    """Build the FFmpeg filter string for cropping and scaling to 9:16.

    Returns the complete -vf filter string.
    """
    target_ratio = 9 / 16
    source_ratio = source_width / source_height if source_height > 0 else 1.0

    if source_width <= 0 or source_height <= 0:
        # Metadata missing — just scale to target
        return f"scale={TARGET_WIDTH}:{TARGET_HEIGHT}:force_original_aspect_ratio=decrease,pad={TARGET_WIDTH}:{TARGET_HEIGHT}:(ow-iw)/2:(oh-ih)/2:black"

    if source_ratio <= target_ratio:
        # Source is already vertical or square-ish — scale and pad
        return f"scale={TARGET_WIDTH}:{TARGET_HEIGHT}:force_original_aspect_ratio=decrease,pad={TARGET_WIDTH}:{TARGET_HEIGHT}:(ow-iw)/2:(oh-ih)/2:black"

    # Source is horizontal — crop width
    crop_height = _make_even(source_height)
    crop_width = _make_even(int(crop_height * target_ratio))

    # Ensure crop doesn't exceed source
    crop_width = min(crop_width, _make_even(source_width))

    if face_center_x is not None:
        # Position crop around the detected face
        center_px = int(face_center_x * source_width)
        x_offset = center_px - crop_width // 2
    else:
        # Center crop
        x_offset = (source_width - crop_width) // 2

    # Clamp x_offset to valid range
    x_offset = max(0, min(x_offset, source_width - crop_width))

    return f"crop={crop_width}:{crop_height}:{x_offset}:0,scale={TARGET_WIDTH}:{TARGET_HEIGHT}"


def reframe_clip(
    clip_path: Path,
    output_path: Path,
    source_width: int,
    source_height: int,
) -> Path:
    """Reframe a single clip to 9:16 vertical format.

    Uses face detection for smart crop, falls back to center crop.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Detect face positions for smart crop
    face_center_x = None
    target_ratio = 9 / 16
    source_ratio = source_width / source_height if source_height > 0 else 1.0

    if source_ratio > target_ratio:
        # Only run face detection if we actually need to crop horizontally
        positions = _detect_face_positions(clip_path)
        if positions:
            face_center_x = _smooth_positions(positions)
            logger.info(f"Smart crop center: {face_center_x:.2f}")
        else:
            logger.info(f"No speaker found — center crop for {clip_path.name}")

    crop_filter = _build_crop_filter(source_width, source_height, face_center_x)

    cmd = [
        config.FFMPEG_PATH,
        "-i", str(clip_path),
        "-vf", crop_filter,
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "+faststart",
        "-y",
        str(output_path),
    ]

    logger.info(f"Reframing {clip_path.name} → {output_path.name}")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=900)

    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg reframe failed: {result.stderr[-500:]}")

    if not output_path.exists() or output_path.stat().st_size < 1024:
        raise RuntimeError(f"Reframe produced invalid output: {output_path}")

    return output_path


def reframe_all_clips(
    raw_clips: list[Path],
    work_dir: Path,
    source_width: int,
    source_height: int,
) -> list[Path]:
    """Reframe all raw clips to vertical format.

    Returns list of paths to reframed clips.
    If a clip fails to reframe, falls back to center crop.
    """
    reframed = []
    for i, clip_path in enumerate(raw_clips):
        output = work_dir / "clips" / f"clip-{i + 1}-vertical.mp4"
        try:
            path = reframe_clip(clip_path, output, source_width, source_height)
            reframed.append(path)
        except Exception as e:
            logger.error(f"Reframe failed for clip {i + 1}: {e}")
            # Fallback: try center crop only (no face detection)
            try:
                crop_filter = _build_crop_filter(source_width, source_height, None)
                cmd = [
                    config.FFMPEG_PATH,
                    "-i", str(clip_path),
                    "-vf", crop_filter,
                    "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                    "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "128k",
                    "-movflags", "+faststart", "-y",
                    str(output),
                ]
                subprocess.run(cmd, capture_output=True, text=True, timeout=900, check=True)
                reframed.append(output)
                logger.info(f"Clip {i + 1}: center crop fallback succeeded")
            except Exception as e2:
                logger.error(f"Center crop fallback also failed for clip {i + 1}: {e2}")
                # Last resort: just copy the raw clip (horizontal, but at least it exists)
                import shutil
                shutil.copy2(clip_path, output)
                reframed.append(output)
                logger.warning(f"Clip {i + 1}: using raw horizontal clip as last resort")

    logger.info(f"Reframed {len(reframed)} clips to {TARGET_WIDTH}x{TARGET_HEIGHT}")
    return reframed
