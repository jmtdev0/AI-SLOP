"""Editorial optimizer for Melancholia letterbox strips."""

from __future__ import annotations

import ctypes
import math
from pathlib import Path
import shutil
import tempfile

import cv2
import numpy as np

from config import (
    BOTTOM_STRIP_CROP,
    CENTER_HEIGHT,
    FILM_FILE,
    HEIGHT,
    STRIP_CROP_CANDIDATES,
    STRIP_DRIFT_PENALTY,
    STRIP_HEIGHT,
    STRIP_MIN_SCORE,
    STRIP_REFINEMENT_SECONDS,
    STRIP_REPORT_FILE,
    STRIP_SAMPLE_COUNT,
    STRIP_SEARCH_POSITIONS,
    STRIP_SLOT_MARGIN,
    TOP_STRIP_CROP,
    WIDTH,
)
from utils import write_json


cv2.setNumThreads(0)


def _windows_safe_path(path: Path) -> str:
    if not hasattr(ctypes, "windll"):
        return str(path)
    buffer = ctypes.create_unicode_buffer(1024)
    length = ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, len(buffer))
    if length > 0:
        return buffer.value
    return str(path)


def _load_cascade(filename: str) -> cv2.CascadeClassifier | None:
    path = Path(cv2.data.haarcascades) / filename
    if not path.exists():
        return None
    temp_dir = Path(tempfile.gettempdir()) / "ai_slop_cascades"
    temp_dir.mkdir(parents=True, exist_ok=True)
    safe_path = temp_dir / filename
    if not safe_path.exists():
        shutil.copyfile(path, safe_path)
    cascade = cv2.CascadeClassifier(str(safe_path))
    return None if cascade.empty() else cascade


FACE_CASCADE = _load_cascade("haarcascade_frontalface_default.xml")
PROFILE_CASCADE = _load_cascade("haarcascade_profileface.xml")
UPPERBODY_CASCADE = _load_cascade("haarcascade_upperbody.xml")


def _cover_resize(frame: np.ndarray, width: int, height: int) -> np.ndarray:
    source_h, source_w = frame.shape[:2]
    scale = max(width / source_w, height / source_h)
    resized = cv2.resize(
        frame,
        (int(math.ceil(source_w * scale)), int(math.ceil(source_h * scale))),
        interpolation=cv2.INTER_CUBIC,
    )
    start_x = max((resized.shape[1] - width) // 2, 0)
    start_y = max((resized.shape[0] - height) // 2, 0)
    return resized[start_y:start_y + height, start_x:start_x + width]


def _strip_frame(frame: np.ndarray, crop_ratio: float) -> np.ndarray:
    scaled = _cover_resize(frame, WIDTH, CENTER_HEIGHT)
    max_offset = max(CENTER_HEIGHT - STRIP_HEIGHT, 0)
    start_y = int(round(max_offset * max(0.0, min(1.0, crop_ratio))))
    start_y = max(0, min(start_y, max_offset))
    return scaled[start_y:start_y + STRIP_HEIGHT, :, :]


def _peak(value: float, center: float, radius: float) -> float:
    if radius <= 0.0:
        return 0.0
    return max(0.0, 1.0 - abs(value - center) / radius)


def _human_presence_score(gray: np.ndarray) -> float:
    enlarged = cv2.resize(gray, (960, 360), interpolation=cv2.INTER_CUBIC)
    equalized = cv2.equalizeHist(enlarged)
    area = float(equalized.shape[0] * equalized.shape[1])
    score = 0.0

    detectors = [
        (FACE_CASCADE, 1.0, (36, 36), 2.9),
        (PROFILE_CASCADE, 1.0, (36, 36), 2.4),
        (UPPERBODY_CASCADE, 0.7, (48, 48), 1.9),
    ]
    for cascade, detector_weight, min_size, weight in detectors:
        if cascade is None:
            continue
        found = cascade.detectMultiScale(
            equalized,
            scaleFactor=1.08,
            minNeighbors=4,
            minSize=min_size,
        )
        if len(found) == 0:
            continue
        candidates = sorted(found, key=lambda box: box[2] * box[3], reverse=True)[:2]
        for (_, _, box_w, box_h) in candidates:
            area_ratio = (box_w * box_h) / area
            score += min(math.sqrt(max(area_ratio, 0.0)) * weight * detector_weight, weight)

    return min(score, 4.2)


def _frame_score(strip: np.ndarray) -> dict:
    gray = cv2.cvtColor(strip, cv2.COLOR_BGR2GRAY)
    edge_ratio = float(np.mean(cv2.Canny(gray, 60, 160) > 0))
    focus = min(float(cv2.Laplacian(gray, cv2.CV_32F).var()) / 420.0, 1.4)
    contrast = min(float(np.std(gray)) / 62.0, 1.2)
    exposure = _peak(float(np.mean(gray)) / 255.0, 0.42, 0.34)
    edge_score = _peak(edge_ratio, 0.09, 0.08)
    human = _human_presence_score(gray)
    total = human * 1.15 + focus * 0.9 + contrast * 0.55 + exposure * 0.35 + edge_score * 0.65
    return {
        "score": round(float(total), 4),
        "human": round(float(human), 4),
        "focus": round(float(focus), 4),
        "contrast": round(float(contrast), 4),
        "exposure": round(float(exposure), 4),
        "edge": round(float(edge_score), 4),
    }


class FilmSampler:
    def __init__(self, path: Path):
        self.cap = cv2.VideoCapture(str(path))
        if not self.cap.isOpened():
            raise RuntimeError(f"Cannot open film for strip optimization: {path}")

    def close(self) -> None:
        self.cap.release()

    def frame_at(self, time_s: float) -> np.ndarray | None:
        self.cap.set(cv2.CAP_PROP_POS_MSEC, max(time_s, 0.0) * 1000.0)
        ok, frame = self.cap.read()
        return frame if ok else None


def _sample_offsets(duration_s: float) -> list[float]:
    if STRIP_SAMPLE_COUNT <= 1:
        return [duration_s * 0.5]
    usable_start = min(1.0, duration_s * 0.15)
    usable_end = max(duration_s - 1.0, duration_s * 0.85)
    if usable_end <= usable_start:
        return [duration_s * 0.5]
    return list(np.linspace(usable_start, usable_end, STRIP_SAMPLE_COUNT))


def _evaluate_candidate(
    sampler: FilmSampler,
    start_s: float,
    duration_s: float,
    crop_ratio: float,
) -> dict | None:
    sample_scores = []
    metrics = []
    for offset in _sample_offsets(duration_s):
        frame = sampler.frame_at(start_s + offset)
        if frame is None:
            continue
        strip = _strip_frame(frame, crop_ratio)
        info = _frame_score(strip)
        sample_scores.append(info["score"])
        metrics.append(info)

    if not sample_scores:
        return None

    best_half = sorted(sample_scores, reverse=True)[: max(1, math.ceil(len(sample_scores) * 0.6))]
    aggregate = float(np.mean(best_half))
    return {
        "score": aggregate,
        "crop_ratio": round(float(crop_ratio), 4),
        "metrics": metrics,
    }


def _selection_value(candidate: dict, candidate_start: float, original_start: float) -> float:
    drift = abs(candidate_start - original_start)
    return float(candidate["score"]) - (drift * STRIP_DRIFT_PENALTY)


def _candidate_starts(slot_start: float, slot_end: float, current_start: float) -> list[float]:
    if slot_end <= slot_start:
        return [current_start]
    starts = [current_start]
    starts.extend(np.linspace(slot_start, slot_end, STRIP_SEARCH_POSITIONS).tolist())
    unique = sorted({round(value, 3) for value in starts})
    return unique


def _refine_crops(best_crop: float) -> list[float]:
    refined = [best_crop]
    for delta in (-0.12, -0.06, 0.06, 0.12):
        refined.append(max(0.0, min(1.0, best_crop + delta)))
    refined.extend(STRIP_CROP_CANDIDATES)
    return sorted({round(value, 4) for value in refined})


def _score_clip_at_current_start(sampler: FilmSampler, clip: dict, default_crop: float) -> tuple[float, dict]:
    baseline = _evaluate_candidate(sampler, clip["source_start_s"], clip["source_duration_s"], default_crop)
    best = baseline
    for crop_ratio in STRIP_CROP_CANDIDATES:
        candidate = _evaluate_candidate(sampler, clip["source_start_s"], clip["source_duration_s"], crop_ratio)
        if candidate is not None and (best is None or candidate["score"] > best["score"]):
            best = candidate
    if best is None:
        raise RuntimeError(f"No usable frames found for {clip['clip_id']}")
    baseline_score = 0.0 if baseline is None else baseline["score"]
    return baseline_score, best


def optimize_strips(plan: dict) -> dict:
    sampler = FilmSampler(FILM_FILE)
    report_items = []

    try:
        coarse_results = []
        for index, clip in enumerate(plan["clips"]):
            role = clip["role"]
            if not (role.startswith("top") or role.startswith("bottom")):
                continue
            default_crop = TOP_STRIP_CROP if role.startswith("top") else BOTTOM_STRIP_CROP
            baseline_score, best_same_start = _score_clip_at_current_start(sampler, clip, default_crop)
            coarse_results.append((clip, index, baseline_score, best_same_start))

        threshold_pool = [result[3]["score"] for result in coarse_results]
        threshold = max(STRIP_MIN_SCORE, float(np.percentile(threshold_pool, 35))) if threshold_pool else STRIP_MIN_SCORE
        replacement_count = 0

        for clip, index, baseline_score, best_same_start in coarse_results:
            original_start = float(clip["source_start_s"])
            previous_end = 0.0
            next_start = plan["film_coverage_end_s"]
            if index > 0:
                previous_end = float(plan["clips"][index - 1]["source_end_s"])
            if index + 1 < len(plan["clips"]):
                next_start = float(plan["clips"][index + 1]["source_start_s"])

            duration_s = float(clip["source_duration_s"])
            slot_start = max(previous_end + STRIP_SLOT_MARGIN, 0.0)
            slot_end = max(slot_start, next_start - duration_s - STRIP_SLOT_MARGIN)

            chosen = {
                "start_s": float(clip["source_start_s"]),
                "crop_ratio": float(best_same_start["crop_ratio"]),
                "score": float(best_same_start["score"]),
                "selection_value": _selection_value(best_same_start, float(clip["source_start_s"]), original_start),
                "phase": "crop-only",
            }

            if chosen["score"] < threshold and slot_end > slot_start:
                for candidate_start in _candidate_starts(slot_start, slot_end, float(clip["source_start_s"])):
                    for crop_ratio in STRIP_CROP_CANDIDATES:
                        candidate = _evaluate_candidate(sampler, candidate_start, duration_s, crop_ratio)
                        if candidate is None:
                            continue
                        selection_value = _selection_value(candidate, candidate_start, original_start)
                        if selection_value > chosen["selection_value"]:
                            chosen = {
                                "start_s": float(candidate_start),
                                "crop_ratio": float(candidate["crop_ratio"]),
                                "score": float(candidate["score"]),
                                "selection_value": selection_value,
                                "phase": "replacement",
                            }

            if slot_end > slot_start:
                local_start = max(slot_start, chosen["start_s"] - STRIP_REFINEMENT_SECONDS)
                local_end = min(slot_end, chosen["start_s"] + STRIP_REFINEMENT_SECONDS)
                for candidate_start in _candidate_starts(local_start, local_end, chosen["start_s"]):
                    for crop_ratio in _refine_crops(chosen["crop_ratio"]):
                        candidate = _evaluate_candidate(sampler, candidate_start, duration_s, crop_ratio)
                        if candidate is None:
                            continue
                        selection_value = _selection_value(candidate, candidate_start, original_start)
                        if selection_value > chosen["selection_value"]:
                            chosen = {
                                "start_s": float(candidate_start),
                                "crop_ratio": float(candidate["crop_ratio"]),
                                "score": float(candidate["score"]),
                                "selection_value": selection_value,
                                "phase": "refined",
                            }

            clip["source_start_s"] = round(chosen["start_s"], 3)
            clip["source_end_s"] = round(chosen["start_s"] + duration_s, 3)
            clip["strip_crop_ratio"] = round(chosen["crop_ratio"], 4)
            clip["strip_score_before"] = round(float(baseline_score), 4)
            clip["strip_score_after"] = round(float(chosen["score"]), 4)
            if abs(chosen["start_s"] - original_start) > 0.01:
                replacement_count += 1

            report_items.append(
                {
                    "clip_id": clip["clip_id"],
                    "role": clip["role"],
                    "before_start_s": round(original_start, 3),
                    "after_start_s": round(float(chosen["start_s"]), 3),
                    "before_score": round(float(baseline_score), 4),
                    "after_score": round(float(chosen["score"]), 4),
                    "crop_ratio": round(float(chosen["crop_ratio"]), 4),
                    "phase": chosen["phase"],
                }
            )

        average_before = float(np.mean([item["before_score"] for item in report_items])) if report_items else 0.0
        average_after = float(np.mean([item["after_score"] for item in report_items])) if report_items else 0.0
        write_json(
            STRIP_REPORT_FILE,
            {
                "threshold": round(threshold, 4),
                "average_before": round(average_before, 4),
                "average_after": round(average_after, 4),
                "improvement": round(average_after - average_before, 4),
                "replacements": replacement_count,
                "clips": report_items,
            },
        )
        print(f"  Strip optimization threshold: {threshold:.3f}")
        print(f"  Strip score average: {average_before:.3f} -> {average_after:.3f}")
        print(f"  Strip replacements attempted: {replacement_count}")
        return plan
    finally:
        sampler.close()