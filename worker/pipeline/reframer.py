"""Stage 6: Reframe horizontal video to vertical (9:16) with smart crop.

Strategy:
1. Sample frames at regular intervals
2. Detect ALL faces per frame using MediaPipe FaceMesh (preferred) or FaceDetection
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

try:
    import mediapipe as mp
    import cv2
    _HAS_MEDIAPIPE = True
except ImportError:
    _HAS_MEDIAPIPE = False

try:
    _HAS_FACEMESH = _HAS_MEDIAPIPE and hasattr(mp.solutions, "face_mesh")
except Exception:
    _HAS_FACEMESH = False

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
    slots[new_id] = {"avg_cx": center_x, "count": 0, "lip_gaps": [], "bbox_mouth_ys": []}
    return new_id


def _detect_face_positions(video_path: Path) -> list[dict]:
    """Sample frames, detect ALL faces, and identify the active speaker.

    Uses a tiered approach:
      1. FaceMesh — lip landmark distance (13↔14) variation to find the speaker.
      2. FaceDetection — lower-bbox movement as a speech proxy.
      3. Empty list → caller falls back to center crop.

    Returns list of {time, center_x} for the identified speaker only,
    where center_x is 0.0–1.0 relative to frame width.
    """
    if not _HAS_MEDIAPIPE:
        logger.info("MediaPipe or OpenCV not installed — using center crop")
        return []

    cap = None
    detector = None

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

        # ------------------------------------------------------------------
        # Tier 1: Try FaceMesh (gives lip landmarks for speech detection)
        # ------------------------------------------------------------------
        if _HAS_FACEMESH:
            positions = _detect_with_facemesh(cap, fps, duration)
            if positions:
                return positions
            # Reset capture for fallback
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)

        # ------------------------------------------------------------------
        # Tier 2: FaceDetection — track bbox mouth-area movement
        # ------------------------------------------------------------------
        positions = _detect_with_face_detection(cap, fps, duration)
        return positions

    except Exception as e:
        logger.warning(f"Face detection failed: {e}. Falling back to center crop.")
        return []

    finally:
        if cap is not None:
            cap.release()


def _detect_with_facemesh(cap, fps: float, duration: float) -> list[dict]:
    """Use MediaPipe FaceMesh to identify the speaker via lip movement.

    Key lip landmarks:
        13 — upper lip center
        14 — lower lip center
        61 — left mouth corner
       291 — right mouth corner

    The face whose lip-open distance (13↔14) varies the most is speaking.
    """
    face_mesh = None
    try:
        face_mesh = mp.solutions.face_mesh.FaceMesh(
            static_image_mode=False,
            max_num_faces=6,
            refine_landmarks=True,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )

        slots: dict[int, dict] = {}
        # per-slot, per-frame data:  slot_id -> list of {time, center_x}
        slot_positions: dict[int, list[dict]] = defaultdict(list)
        current_time = 0.0

        while current_time < duration:
            frame_num = int(current_time * fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
            ret, frame = cap.read()
            if not ret:
                break

            h, w, _ = frame.shape
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = face_mesh.process(rgb_frame)

            if results.multi_face_landmarks:
                for face_lm in results.multi_face_landmarks:
                    lms = face_lm.landmark
                    # Face center_x from nose tip (landmark 1) or average of bbox
                    center_x = lms[1].x
                    center_x = max(0.0, min(1.0, center_x))

                    # Lip gap — vertical distance between upper and lower lip
                    upper_lip_y = lms[13].y
                    lower_lip_y = lms[14].y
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
        logger.info(
            f"FaceMesh speaker detection: slot {best_slot} "
            f"(lip variance {best_variance:.6f}), "
            f"{len(positions)}/{total_samples} samples"
        )
        return positions

    except Exception as e:
        logger.warning(f"FaceMesh detection failed: {e}")
        return []

    finally:
        if face_mesh is not None:
            face_mesh.close()


def _detect_with_face_detection(cap, fps: float, duration: float) -> list[dict]:
    """Fallback: use MediaPipe FaceDetection, pick the face whose lower-bbox
    region (mouth area) moves the most across frames — a rough speech proxy.
    """
    face_detection = None
    try:
        mp_face = mp.solutions.face_detection
        face_detection = mp_face.FaceDetection(
            model_selection=1,  # Full-range model
            min_detection_confidence=0.5,
        )

        slots: dict[int, dict] = {}
        slot_positions: dict[int, list[dict]] = defaultdict(list)
        current_time = 0.0

        while current_time < duration:
            frame_num = int(current_time * fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
            ret, frame = cap.read()
            if not ret:
                break

            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = face_detection.process(rgb_frame)

            if results.detections:
                for det in results.detections:
                    bbox = det.location_data.relative_bounding_box
                    center_x = bbox.xmin + bbox.width / 2
                    center_x = max(0.0, min(1.0, center_x))

                    # Bottom of the bbox ≈ mouth area
                    mouth_y = bbox.ymin + bbox.height

                    slot_id = _assign_face_to_slot(center_x, slots)
                    slot = slots[slot_id]
                    slot["avg_cx"] = (slot["avg_cx"] * slot["count"] + center_x) / (slot["count"] + 1)
                    slot["count"] += 1
                    slot["bbox_mouth_ys"].append(mouth_y)

                    slot_positions[slot_id].append({"time": current_time, "center_x": center_x})

            current_time += SAMPLE_INTERVAL

        if not slots:
            return []

        # Pick the slot with the highest variance in mouth_y (= likely speaking)
        import statistics
        best_slot = None
        best_variance = -1.0
        for slot_id, slot in slots.items():
            if len(slot["bbox_mouth_ys"]) < 3:
                continue
            var = statistics.variance(slot["bbox_mouth_ys"])
            if var > best_variance:
                best_variance = var
                best_slot = slot_id

        if best_slot is None:
            # Not enough variance data — pick the most frequently seen face
            best_slot = max(slots, key=lambda sid: slots[sid]["count"])

        positions = slot_positions[best_slot]
        total_samples = max(1, int(duration / SAMPLE_INTERVAL))
        logger.info(
            f"FaceDetection speaker detection: slot {best_slot} "
            f"(mouth-y variance {best_variance:.6f}), "
            f"{len(positions)}/{total_samples} samples"
        )
        return positions

    except Exception as e:
        logger.warning(f"FaceDetection failed: {e}. Falling back to center crop.")
        return []

    finally:
        if face_detection is not None:
            face_detection.close()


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
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)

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
                subprocess.run(cmd, capture_output=True, text=True, timeout=300, check=True)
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
