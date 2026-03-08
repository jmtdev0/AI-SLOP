"""
Closer Polygons — Polygon generation and beat-synced animation
"""

import colorsys
import math
import random
from dataclasses import dataclass
from typing import List, Tuple

import numpy as np


@dataclass
class Polygon:
    shape: str              # "triangle", "square", "rectangle"
    cx: float               # normalized center x (0-1)
    cy: float               # normalized center y (0-1)
    base_size: float        # base size in pixels
    color: Tuple[int, ...]  # (R, G, B)
    rotation_offset: float  # fixed orientation in radians
    drift_dx: float         # horizontal drift speed (normalized/sec)
    drift_dy: float         # vertical drift speed (normalized/sec)
    pulse_phase: float      # offset so polygons don't pulse in sync
    entrance_time: float    # scene-relative time when polygon appears


SHAPES = ["triangle", "square", "rectangle"]


def tetradic_palette(base_rgb):
    """Compute 4 tetradic colors from a base RGB color."""
    r, g, b = [c / 255.0 for c in base_rgb]
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    # Boost saturation and value so polygons are vivid
    s = min(1.0, s * 1.3 + 0.2)
    v = min(1.0, v * 1.2 + 0.1)
    offsets = [0, 0.25, 0.5, 0.75]  # 0°, 90°, 180°, 270°
    colors = []
    for off in offsets:
        h2 = (h + off) % 1.0
        r2, g2, b2 = colorsys.hsv_to_rgb(h2, s, v)
        colors.append((int(r2 * 255), int(g2 * 255), int(b2 * 255)))
    return colors


def generate_scene_polygons(scene, preset, rng):
    """
    Create polygons for a scene based on the version preset.

    Args:
        scene: dict with "start", "end", "colors"
        preset: dict from config.PRESET
        rng: random.Random instance

    Returns:
        list of Polygon objects
    """
    min_poly, max_poly = preset["polygons_per_scene"]
    count = rng.randint(min_poly, max_poly)
    min_size, max_size = preset["base_size"]
    bias = preset["position_bias"]
    drift_speed = preset["drift_speed"]

    # Tetradic palette from the scene's most dominant color
    base_color = scene["colors"][0]
    available_colors = tetradic_palette(base_color)

    polygons = []
    for i in range(count):
        shape = rng.choice(SHAPES)
        size = rng.uniform(min_size, max_size)
        color = rng.choice(available_colors)

        if bias == "edges":
            cx = rng.choice([rng.uniform(0.02, 0.25), rng.uniform(0.75, 0.98)])
            cy = rng.choice([rng.uniform(0.02, 0.25), rng.uniform(0.75, 0.98)])
        else:
            cx = rng.uniform(0.05, 0.95)
            cy = rng.uniform(0.05, 0.95)

        rot_offset = rng.uniform(0, 2 * math.pi)

        # Drift: random direction, ensure minimum movement on each axis
        drift_dx = drift_speed * rng.uniform(-1, 1)
        drift_dy = drift_speed * rng.uniform(-1, 1)
        if abs(drift_dx) < drift_speed * 0.2:
            drift_dx = drift_speed * 0.3 * (1 if rng.random() > 0.5 else -1)
        if abs(drift_dy) < drift_speed * 0.2:
            drift_dy = drift_speed * 0.3 * (1 if rng.random() > 0.5 else -1)

        pulse_phase = rng.uniform(0, 2 * math.pi)

        # Stagger entrance times within the scene
        scene_dur = scene["end"] - scene["start"]
        entrance = rng.uniform(0, min(0.5, scene_dur * 0.2)) if i > 0 else 0.0

        polygons.append(Polygon(
            shape=shape,
            cx=cx,
            cy=cy,
            base_size=size,
            color=color,
            rotation_offset=rot_offset,
            drift_dx=drift_dx,
            drift_dy=drift_dy,
            pulse_phase=pulse_phase,
            entrance_time=entrance,
        ))

    return polygons


def compute_vertices(shape, cx_px, cy_px, size, rotation):
    """
    Compute polygon vertices given center (pixels), size, and rotation.

    Returns:
        list of (x, y) tuples
    """
    if shape == "triangle":
        angles = [rotation + i * (2 * math.pi / 3) for i in range(3)]
        return [(cx_px + size * math.cos(a), cy_px + size * math.sin(a))
                for a in angles]

    elif shape == "square":
        half = size * 0.7071  # size / sqrt(2) for inscribed square
        angles = [rotation + i * (math.pi / 2) + math.pi / 4 for i in range(4)]
        return [(cx_px + half * math.cos(a), cy_px + half * math.sin(a))
                for a in angles]

    elif shape == "rectangle":
        # 1.5:1 aspect ratio
        hw = size * 0.75
        hh = size * 0.5
        corners = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
        cos_r = math.cos(rotation)
        sin_r = math.sin(rotation)
        return [
            (cx_px + x * cos_r - y * sin_r, cy_px + x * sin_r + y * cos_r)
            for x, y in corners
        ]

    return []


def compute_beat_envelope(beat_times, fps, total_frames, decay=8.0):
    """
    Pre-compute a beat envelope: exponential decay from each beat.

    Args:
        beat_times: list of beat timestamps in seconds
        fps: frames per second
        total_frames: total number of frames
        decay: how fast the pulse decays (higher = faster)

    Returns:
        numpy array of shape (total_frames,), values in [0, 1]
    """
    envelope = np.zeros(total_frames, dtype=np.float32)
    beat_frames = [int(t * fps) for t in beat_times]

    for bf in beat_frames:
        if bf >= total_frames:
            continue
        # Exponential decay from this beat
        indices = np.arange(bf, min(bf + int(fps), total_frames))
        dt = (indices - bf) / fps
        envelope[indices] = np.maximum(envelope[indices], np.exp(-decay * dt))

    return envelope


def compute_frame_state(polygon, frame_idx, fps, beat_env, energy_env, preset,
                        width, height, scene_start, scene_end):
    """
    Compute the visual state of a polygon for a given frame.

    Returns:
        (vertices, color) or None if polygon shouldn't be visible
    """
    t = frame_idx / fps
    scene_t = t - scene_start  # time within scene

    # Check entrance animation
    entrance_dur = preset["entrance_duration"]
    if scene_t < polygon.entrance_time:
        return None

    # Scale factor for entrance animation
    if entrance_dur > 0 and scene_t < polygon.entrance_time + entrance_dur:
        progress = (scene_t - polygon.entrance_time) / entrance_dur
        entrance_scale = progress  # linear 0→1
    else:
        entrance_scale = 1.0

    # Beat pulse
    beat_val = beat_env[min(frame_idx, len(beat_env) - 1)]
    pulse = 1.0 + preset["pulse_intensity"] * beat_val

    # Final size
    size = polygon.base_size * pulse * entrance_scale

    # Rotation stays fixed at initial offset
    rotation = polygon.rotation_offset

    # Position drifts smoothly over time, wrapping at edges
    cx_norm = polygon.cx + polygon.drift_dx * scene_t
    cy_norm = polygon.cy + polygon.drift_dy * scene_t
    cx_norm = cx_norm % 1.0
    cy_norm = cy_norm % 1.0

    cx_px = cx_norm * width
    cy_px = cy_norm * height

    vertices = compute_vertices(polygon.shape, cx_px, cy_px, size, rotation)
    color = polygon.color

    return vertices, color
