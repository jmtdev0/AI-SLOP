"""Compositing renderer for the full Melancholia composition."""

from __future__ import annotations

from functools import lru_cache
import math
from pathlib import Path

import cv2
import numpy as np

from config import (
    CENTER_HEIGHT,
    CIRCLE_BORDER,
    CIRCLE_CENTER_X,
    CIRCLE_CENTER_Y,
    CIRCLE_DIAMETER,
    CIRCLE_COLOR_SMOOTHING,
    CIRCLE_DRIFT_LEFT,
    CIRCLE_LOCAL_END,
    CIRCLE_LOCAL_START,
    FPS,
    HEIGHT,
    SILENT_VIDEO,
    STRIP_HEIGHT,
    TOP_STRIP_CROP,
    BOTTOM_STRIP_CROP,
    WIDTH,
)
from extractor import clip_path


def _ease(alpha: float) -> float:
    alpha = max(0.0, min(1.0, alpha))
    return alpha * alpha * (3.0 - 2.0 * alpha)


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


def _strip_frame(frame: np.ndarray, lane: str, crop_ratio: float | None = None) -> np.ndarray:
    scaled = _cover_resize(frame, WIDTH, CENTER_HEIGHT)
    max_offset = max(CENTER_HEIGHT - STRIP_HEIGHT, 0)
    crop_ratio = (TOP_STRIP_CROP if lane == "top" else BOTTOM_STRIP_CROP) if crop_ratio is None else crop_ratio
    start_y = int(round(max_offset * crop_ratio))
    start_y = max(0, min(start_y, max_offset))
    return scaled[start_y:start_y + STRIP_HEIGHT, :, :]


def _center_frame(frame: np.ndarray) -> np.ndarray:
    return cv2.resize(frame, (WIDTH, CENTER_HEIGHT), interpolation=cv2.INTER_CUBIC)


def _circle_frame(frame: np.ndarray) -> np.ndarray:
    return _cover_resize(frame, CIRCLE_DIAMETER, CIRCLE_DIAMETER)


class ClipPlayer:
    """Sequential frame accessor with monotonic progress."""

    def __init__(self, path: Path, lane: str, crop_ratio: float | None = None):
        self.cap = cv2.VideoCapture(str(path))
        if not self.cap.isOpened():
            raise RuntimeError(f"Cannot open clip: {path}")
        self.frame_count = max(int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT)), 1)
        self.lane = lane
        self.crop_ratio = crop_ratio
        self.current_index = -1
        self.current_frame = None

    def close(self) -> None:
        self.cap.release()

    def _prepare(self, frame: np.ndarray) -> np.ndarray:
        if self.lane == "center":
            return _center_frame(frame)
        if self.lane == "top":
            return _strip_frame(frame, "top", self.crop_ratio)
        if self.lane == "bottom":
            return _strip_frame(frame, "bottom", self.crop_ratio)
        if self.lane == "circle":
            return _circle_frame(frame)
        raise ValueError(f"Unknown lane: {self.lane}")

    def frame_at(self, progress: float) -> np.ndarray:
        progress = max(0.0, min(1.0, progress))
        target_index = min(int(progress * (self.frame_count - 1)), self.frame_count - 1)
        if target_index == self.current_index and self.current_frame is not None:
            return self.current_frame
        if target_index < self.current_index:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, target_index)
            self.current_index = target_index - 1
        while self.current_index < target_index:
            ok, frame = self.cap.read()
            if not ok:
                break
            self.current_index += 1
            self.current_frame = self._prepare(frame)
        if self.current_frame is None:
            raise RuntimeError("ClipPlayer failed to decode a frame")
        return self.current_frame


def _blit(target: np.ndarray, source: np.ndarray, x_offset: int) -> None:
    width = source.shape[1]
    start_x = max(x_offset, 0)
    end_x = min(x_offset + width, target.shape[1])
    if start_x >= end_x:
        return
    src_start = start_x - x_offset
    src_end = src_start + (end_x - start_x)
    target[:, start_x:end_x] = source[:, src_start:src_end]


def _compose_pair(out_frame: np.ndarray, in_frame: np.ndarray, progress: float) -> np.ndarray:
    lane_height, lane_width = out_frame.shape[0], out_frame.shape[1]
    canvas = np.zeros((lane_height, lane_width, 3), dtype=np.uint8)
    eased = _ease(progress)
    outgoing_x = int(round(-lane_width * eased))
    incoming_x = outgoing_x + lane_width
    _blit(canvas, out_frame, outgoing_x)
    _blit(canvas, in_frame, incoming_x)
    return canvas


def _lane_progress(lane: str, progress: float) -> float:
    """Return a deliberately desynchronized progress curve per lane."""
    progress = max(0.0, min(1.0, progress))
    if lane == "center":
        return progress
    if lane == "top":
        return max(0.0, min(1.0, progress * 1.14))
    if lane == "bottom":
        return max(0.0, min(1.0, (progress - 0.08) / 0.92))
    return progress


def _prominent_tone(*frames: np.ndarray) -> np.ndarray:
    """Estimate the dominant visible tone across the current composite layers."""
    collected = []
    for frame in frames:
        if frame is None or frame.size == 0:
            continue
        sample_width = 160
        sample_height = max(1, int(round(frame.shape[0] * sample_width / frame.shape[1])))
        small = cv2.resize(frame, (sample_width, sample_height), interpolation=cv2.INTER_AREA)
        pixels = small.reshape(-1, 3)
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV).reshape(-1, 3)

        keep = (hsv[:, 1] > 24) & (hsv[:, 2] > 28)
        if np.any(keep):
            pixels = pixels[keep]
            hsv = hsv[keep]

        bins = np.column_stack((hsv[:, 0] // 12, hsv[:, 1] // 32, hsv[:, 2] // 32))
        _, inverse = np.unique(bins, axis=0, return_inverse=True)
        weights = hsv[:, 1].astype(np.float32) + (hsv[:, 2].astype(np.float32) * 0.35)
        best_bin = int(np.argmax(np.bincount(inverse, weights=weights)))
        bucket = pixels[inverse == best_bin]
        if bucket.size:
            collected.append(bucket)

    if not collected:
        return np.array([235.0, 235.0, 235.0], dtype=np.float32)

    merged = np.concatenate(collected, axis=0)
    bgr = np.median(merged, axis=0).astype(np.uint8)
    hsv_color = cv2.cvtColor(np.uint8([[bgr]]), cv2.COLOR_BGR2HSV)[0, 0].astype(np.float32)
    hsv_color[1] = max(hsv_color[1], 64.0)
    hsv_color[2] = max(hsv_color[2], 120.0)
    lifted = cv2.cvtColor(np.uint8([[hsv_color.astype(np.uint8)]]), cv2.COLOR_HSV2BGR)[0, 0]
    return lifted.astype(np.float32)


@lru_cache(maxsize=1)
def _circle_masks() -> tuple[np.ndarray, np.ndarray]:
    supersample = 4
    hi_size = CIRCLE_DIAMETER * supersample
    center = (hi_size // 2, hi_size // 2)
    outer_radius = max((CIRCLE_DIAMETER // 2) * supersample - 2, 1)
    inner_radius = max((CIRCLE_DIAMETER // 2 - CIRCLE_BORDER) * supersample - 2, 1)

    outer = np.zeros((hi_size, hi_size), dtype=np.uint8)
    inner = np.zeros((hi_size, hi_size), dtype=np.uint8)
    cv2.circle(outer, center, outer_radius, 255, -1, lineType=cv2.LINE_AA)
    cv2.circle(inner, center, inner_radius, 255, -1, lineType=cv2.LINE_AA)

    content_hi = inner.astype(np.float32) / 255.0
    border_hi = np.clip(outer.astype(np.float32) - inner.astype(np.float32), 0.0, 255.0) / 255.0

    content = cv2.resize(content_hi, (CIRCLE_DIAMETER, CIRCLE_DIAMETER), interpolation=cv2.INTER_AREA)
    border = cv2.resize(border_hi, (CIRCLE_DIAMETER, CIRCLE_DIAMETER), interpolation=cv2.INTER_AREA)
    border = cv2.GaussianBlur(border, (0, 0), 0.85)
    content = np.clip(content, 0.0, 1.0)
    border = np.clip(border, 0.0, 1.0)
    return content, border


def _circle_position(local_time: float) -> tuple[int, int]:
    """Return the circle center with a subtle leftward drift while visible."""
    if CIRCLE_LOCAL_END <= CIRCLE_LOCAL_START:
        return CIRCLE_CENTER_X, CIRCLE_CENTER_Y
    progress = (local_time - CIRCLE_LOCAL_START) / (CIRCLE_LOCAL_END - CIRCLE_LOCAL_START)
    eased = _ease(progress)
    center_x = int(round(CIRCLE_CENTER_X - (CIRCLE_DRIFT_LEFT * eased)))
    return center_x, CIRCLE_CENTER_Y


def _overlay_circle(
    frame: np.ndarray,
    circle_frame: np.ndarray,
    border_color: np.ndarray,
    alpha: float,
    center_x: int,
    center_y: int,
) -> None:
    if alpha <= 0.0:
        return
    content_mask, border_mask = _circle_masks()
    x0 = center_x - (CIRCLE_DIAMETER // 2)
    y0 = center_y - (CIRCLE_DIAMETER // 2)
    x1 = x0 + CIRCLE_DIAMETER
    y1 = y0 + CIRCLE_DIAMETER
    roi = frame[y0:y1, x0:x1].astype(np.float32)
    circle = circle_frame.astype(np.float32)
    border_fill = np.full_like(circle, border_color, dtype=np.float32)

    content_alpha = content_mask[..., None] * alpha
    border_alpha = border_mask[..., None] * alpha

    roi = circle * content_alpha + roi * (1.0 - content_alpha)
    roi = border_fill * border_alpha + roi * (1.0 - border_alpha)
    frame[y0:y1, x0:x1] = np.clip(roi, 0.0, 255.0).astype(np.uint8)


def _circle_alpha(local_time: float) -> float:
    if local_time < CIRCLE_LOCAL_START or local_time > CIRCLE_LOCAL_END:
        return 0.0
    span = CIRCLE_LOCAL_END - CIRCLE_LOCAL_START
    progress = (local_time - CIRCLE_LOCAL_START) / span
    fade = 0.18
    if progress < fade:
        return progress / fade
    if progress > 1.0 - fade:
        return (1.0 - progress) / fade
    return 1.0


def render_silent_video(plan: dict) -> Path:
    """Render the composited full-song video as a silent file."""
    writer = cv2.VideoWriter(
        str(SILENT_VIDEO),
        cv2.VideoWriter_fourcc(*"mp4v"),
        FPS,
        (WIDTH, HEIGHT),
    )
    if not writer.isOpened():
        raise RuntimeError(f"Cannot open writer: {SILENT_VIDEO}")

    smoothed_border_color = None
    try:
        for block in plan["blocks"]:
            roles = block["roles"]
            if block["kind"] == "ending":
                players = {
                    "center_only": ClipPlayer(clip_path(roles["center_only"]["clip_id"]), "center"),
                }
            else:
                players = {
                    "top_out": ClipPlayer(clip_path(roles["top_out"]["clip_id"]), "top", roles["top_out"].get("strip_crop_ratio")),
                    "top_in": ClipPlayer(clip_path(roles["top_in"]["clip_id"]), "top", roles["top_in"].get("strip_crop_ratio")),
                    "center_out": ClipPlayer(clip_path(roles["center_out"]["clip_id"]), "center"),
                    "center_in": ClipPlayer(clip_path(roles["center_in"]["clip_id"]), "center"),
                    "bottom_out": ClipPlayer(clip_path(roles["bottom_out"]["clip_id"]), "bottom", roles["bottom_out"].get("strip_crop_ratio")),
                    "bottom_in": ClipPlayer(clip_path(roles["bottom_in"]["clip_id"]), "bottom", roles["bottom_in"].get("strip_crop_ratio")),
                }
                if "circle" in roles:
                    players["circle"] = ClipPlayer(clip_path(roles["circle"]["clip_id"]), "circle")

            block_frame_count = max(int(round(float(block["duration_s"]) * FPS)), 1)
            for frame_index in range(block_frame_count):
                local_time = frame_index / FPS
                progress = frame_index / max(block_frame_count - 1, 1)
                if block["kind"] == "ending":
                    top_layer = np.zeros((STRIP_HEIGHT, WIDTH, 3), dtype=np.uint8)
                    center_layer = players["center_only"].frame_at(progress)
                    bottom_layer = np.zeros((STRIP_HEIGHT, WIDTH, 3), dtype=np.uint8)
                else:
                    top_progress = _lane_progress("top", progress)
                    center_progress = _lane_progress("center", progress)
                    bottom_progress = _lane_progress("bottom", progress)

                    top_layer = _compose_pair(
                        players["top_out"].frame_at(top_progress),
                        players["top_in"].frame_at(top_progress),
                        top_progress,
                    )
                    center_layer = _compose_pair(
                        players["center_out"].frame_at(center_progress),
                        players["center_in"].frame_at(center_progress),
                        center_progress,
                    )
                    bottom_layer = _compose_pair(
                        players["bottom_out"].frame_at(bottom_progress),
                        players["bottom_in"].frame_at(bottom_progress),
                        bottom_progress,
                    )

                canvas = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
                canvas[:STRIP_HEIGHT, :, :] = top_layer
                canvas[STRIP_HEIGHT:STRIP_HEIGHT + CENTER_HEIGHT, :, :] = center_layer
                canvas[HEIGHT - STRIP_HEIGHT:, :, :] = bottom_layer

                if block["kind"] == "composition" and "circle" in players:
                    circle_alpha = _circle_alpha(local_time)
                    circle_span = CIRCLE_LOCAL_END - CIRCLE_LOCAL_START
                    if circle_alpha > 0.0 and circle_span > 0:
                        circle_progress = (local_time - CIRCLE_LOCAL_START) / circle_span
                        circle_frame = players["circle"].frame_at(circle_progress)
                        target_border_color = _prominent_tone(top_layer, center_layer, bottom_layer, circle_frame)
                        if smoothed_border_color is None:
                            smoothed_border_color = target_border_color.astype(np.float32)
                        else:
                            smoothed_border_color = (
                                smoothed_border_color * (1.0 - CIRCLE_COLOR_SMOOTHING)
                                + target_border_color.astype(np.float32) * CIRCLE_COLOR_SMOOTHING
                            )
                        circle_x, circle_y = _circle_position(local_time)
                        _overlay_circle(
                            canvas,
                            circle_frame,
                            smoothed_border_color,
                            circle_alpha,
                            circle_x,
                            circle_y,
                        )

                writer.write(canvas)

            for player in players.values():
                player.close()
    finally:
        writer.release()

    return SILENT_VIDEO