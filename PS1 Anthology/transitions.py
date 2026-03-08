"""
PS1 Anthology — 10 unique frame-by-frame transitions (Python / numpy / PIL).

Both clips play during the transition: seq_a contains the last N frames of clip A,
seq_b contains the first N frames of clip B. The effect blends seq_a[i] with seq_b[i]
at each timestep, so neither clip is frozen.

Each transition function signature:
    fn(seq_a: list[np.ndarray], seq_b: list[np.ndarray]) -> list[np.ndarray]
    - seq_a: N RGB frames (H, W, 3) uint8 — last N frames of clip A
    - seq_b: N RGB frames (H, W, 3) uint8 — first N frames of clip B
    - returns: list of N RGB frames

Helpers:
    load_boundary_sequences(clip_path) -> (first_seq, last_seq)
    render_transition(frames, out_path)
"""

import subprocess
import warnings
import numpy as np
from pathlib import Path
from PIL import Image, ImageDraw

warnings.filterwarnings("ignore", "invalid value encountered in divide")

from config import FFMPEG, WIDTH, HEIGHT, FPS, TRANSITION_FRAMES, TRANSITIONS_DIR
from utils import probe_duration


# ─────────────────────────────────────────────────────────────
# Frame I/O helpers
# ─────────────────────────────────────────────────────────────

def _extract_frame_sequence(video_path: Path, start_sec: float, n_frames: int) -> list:
    """
    Extract n_frames starting at start_sec from a video.
    Returns a list of (H, W, 3) uint8 numpy arrays.
    """
    cmd = [
        FFMPEG, "-y",
        "-ss", f"{start_sec:.3f}",
        "-i", str(video_path),
        "-frames:v", str(n_frames),
        "-f", "rawvideo",
        "-pix_fmt", "rgb24",
        "pipe:1",
    ]
    result = subprocess.run(cmd, capture_output=True)
    frame_size = HEIGHT * WIDTH * 3
    data = np.frombuffer(result.stdout, dtype=np.uint8)

    actual = len(data) // frame_size
    frames = []
    for i in range(actual):
        frames.append(data[i * frame_size:(i + 1) * frame_size].reshape(HEIGHT, WIDTH, 3).copy())

    # Pad to n_frames by repeating the last frame (or black if empty)
    filler = frames[-1].copy() if frames else np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
    while len(frames) < n_frames:
        frames.append(filler.copy())

    return frames[:n_frames]


def load_boundary_sequences(clip_path: Path) -> tuple:
    """
    Return (first_seq, last_seq): each a list of TRANSITION_FRAMES RGB arrays.
    first_seq = first TRANSITION_FRAMES frames of the clip.
    last_seq  = last  TRANSITION_FRAMES frames of the clip.
    """
    n = TRANSITION_FRAMES
    dur = probe_duration(clip_path)

    first_seq = _extract_frame_sequence(clip_path, 0.0, n)

    last_start = max(0.0, dur - n / FPS - 0.2)
    last_seq = _extract_frame_sequence(clip_path, last_start, n)

    return first_seq, last_seq


def _pipe_frames(cmd: list, frames: list) -> int:
    """Pipe frames to an ffmpeg command, return returncode."""
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    for frame in frames:
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    proc.wait()
    return proc.returncode


def render_transition(frames: list, out_path: Path):
    """Pipe a list of numpy RGB frames to FFmpeg → lossless h264_nvenc (libx264 fallback)."""
    base_args = [
        FFMPEG, "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{WIDTH}x{HEIGHT}",
        "-pix_fmt", "rgb24",
        "-r", str(FPS),
        "-i", "pipe:0",
        "-pix_fmt", "yuv420p",
    ]
    nvenc_cmd = base_args + ["-c:v", "h264_nvenc", "-preset", "p7", "-rc", "constqp", "-qp", "0", str(out_path)]
    rc = _pipe_frames(nvenc_cmd, frames)
    if rc != 0:
        # NVENC failed (e.g. 0xC0000005 on Windows) — retry with software encoder
        if out_path.exists():
            out_path.unlink()
        sw_cmd = base_args + ["-c:v", "libx264", "-preset", "fast", "-crf", "0", str(out_path)]
        rc = _pipe_frames(sw_cmd, frames)
    if rc != 0:
        raise RuntimeError(f"Transition render failed (rc={rc}): {out_path}")


# ─────────────────────────────────────────────────────────────
# Shared utility
# ─────────────────────────────────────────────────────────────

def _luminance(frame: np.ndarray) -> np.ndarray:
    """Return (H, W) float32 luminance array in [0, 255]."""
    r = frame[:, :, 0].astype(np.float32)
    g = frame[:, :, 1].astype(np.float32)
    b = frame[:, :, 2].astype(np.float32)
    return 0.299 * r + 0.587 * g + 0.114 * b


def _blend(a: np.ndarray, b: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """mask: (H, W) float32 in [0,1] where 1 = fully B."""
    m = mask[:, :, np.newaxis]
    return (a.astype(np.float32) * (1.0 - m) + b.astype(np.float32) * m).clip(0, 255).astype(np.uint8)


def _smoothstep(t: float) -> float:
    """Smooth ease-in-out: 0→1 with zero derivative at endpoints."""
    return t * t * (3.0 - 2.0 * t)


def _polar_coords(H: int, W: int, cx: float, cy: float):
    """Return (r, theta) arrays of shape (H, W) as float32."""
    y = np.arange(H, dtype=np.float32) - cy
    x = np.arange(W, dtype=np.float32) - cx
    xx, yy = np.meshgrid(x, y)
    r = np.sqrt(xx**2 + yy**2)
    theta = np.arctan2(yy, xx)
    return r, theta


def _remap(src: np.ndarray, map_x: np.ndarray, map_y: np.ndarray) -> np.ndarray:
    """Sample src at integer coords map_x, map_y with clipping."""
    H, W = src.shape[:2]
    mx = map_x.astype(np.int32).clip(0, W - 1)
    my = map_y.astype(np.int32).clip(0, H - 1)
    return src[my, mx]


# ═══════════════════════════════════════════════════════════════
# Transition 0: Pixel Sort by Luminosity
# Column sort order precomputed from first frame of seq_a.
# Each frame: left of sweep shows live B, right shows live A sorted.
# ═══════════════════════════════════════════════════════════════

def pixel_sort_luminosity(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)

    # Sort order computed once from the reference frame of A
    ref_lum = _luminance(seq_a[0])
    order   = np.argsort(ref_lum, axis=0)          # (H, W)
    col_idx = np.broadcast_to(np.arange(W)[np.newaxis, :], (H, W))

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        a, b = seq_a[i], seq_b[i]
        sorted_a = a[order, col_idx, :]
        cutoff = int(t * W)
        frame = sorted_a.copy()
        if cutoff > 0:
            frame[:, :cutoff, :] = b[:, :cutoff, :]
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 1: Polygon Burst
# Triangles burst outward. Each triangle shows live B pixels as it appears.
# ═══════════════════════════════════════════════════════════════

def polygon_burst(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(1)
    n_polys = 120

    polys = []
    for _ in range(n_polys):
        cx = rng.randint(0, W)
        cy = rng.randint(0, H)
        size = rng.randint(W // 10, W // 3)
        base_angle = rng.uniform(0, 2 * np.pi)
        angles = [base_angle + k * (2 * np.pi / 3) + rng.uniform(-0.4, 0.4) for k in range(3)]
        verts = [(int(cx + size * np.cos(a_)), int(cy + size * np.sin(a_))) for a_ in angles]
        appear_t = rng.uniform(0.0, 0.95)
        polys.append((verts, appear_t))
    polys.sort(key=lambda x: x[1])

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        a, b = seq_a[i], seq_b[i]
        mask_img = Image.new("L", (W, H), 0)
        draw = ImageDraw.Draw(mask_img)
        for verts, appear_t in polys:
            if appear_t <= t:
                draw.polygon(verts, fill=255)
        mask = np.array(mask_img).astype(np.float32) / 255.0
        frames.append(_blend(a, b, mask))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 2: Datamosh Blocks
# Macroblocks drift from live A, then snap to live B.
# ═══════════════════════════════════════════════════════════════

def datamosh_blocks(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    BLOCK = 32
    brows = (H + BLOCK - 1) // BLOCK
    bcols = (W + BLOCK - 1) // BLOCK

    rng = np.random.RandomState(2)
    flip_times = rng.uniform(0.1, 0.9, (brows, bcols))
    mv_x = rng.randint(-2, 3, (brows, bcols)) * BLOCK
    mv_y = rng.randint(-2, 3, (brows, bcols)) * BLOCK

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        a, b = seq_a[i], seq_b[i]
        frame = np.empty_like(a)
        for by in range(brows):
            for bx in range(bcols):
                y0 = by * BLOCK; x0 = bx * BLOCK
                y1 = min(y0 + BLOCK, H); x1 = min(x0 + BLOCK, W)
                bh = y1 - y0; bw = x1 - x0
                ft = flip_times[by, bx]
                if t >= ft:
                    frame[y0:y1, x0:x1] = b[y0:y1, x0:x1]
                else:
                    progress = t / ft
                    dx = int(mv_x[by, bx] * progress * 0.5)
                    dy = int(mv_y[by, bx] * progress * 0.5)
                    sy0 = int(np.clip(y0 + dy, 0, H - bh))
                    sx0 = int(np.clip(x0 + dx, 0, W - bw))
                    frame[y0:y1, x0:x1] = a[sy0:sy0 + bh, sx0:sx0 + bw]
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 3: Color Threshold Wipe
# Luminance map from A's reference frame; threshold sweeps over live A/B.
# ═══════════════════════════════════════════════════════════════

def color_threshold_wipe(seq_a: list, seq_b: list) -> list:
    # Precompute luminance reference from A's first frame
    lum = _luminance(seq_a[0])
    n = len(seq_a)
    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        mask = (lum < t * 255.0).astype(np.float32)
        frames.append(_blend(seq_a[i], seq_b[i], mask))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 4: Scanline Glitch
# Live A rows jitter horizontally; top-down reveal of live B.
# ═══════════════════════════════════════════════════════════════

def scanline_glitch(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    y_idx = np.arange(H)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        a, b = seq_a[i], seq_b[i]
        amplitude = int(80 * (1.0 - t ** 0.5))
        cutoff_y  = int(t * H)
        offsets   = (np.sin(y_idx * 0.04 + t * 20.0) * amplitude).astype(int)
        frame = np.empty_like(a)
        for y in range(H):
            frame[y] = np.roll(a[y], offsets[y], axis=0)
        if cutoff_y > 0:
            frame[:cutoff_y] = b[:cutoff_y]
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 5: Channel Ripple
# Live A channels separate (chromatic aberration), live B channels converge.
# ═══════════════════════════════════════════════════════════════

def channel_ripple(seq_a: list, seq_b: list) -> list:
    MAX_SHIFT = 50
    n = len(seq_a)
    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        a, b = seq_a[i], seq_b[i]
        # Bell curve: aberration peaks at t=0.5, zero at edges
        aberration = np.sin(t * np.pi)
        shift = int(MAX_SHIFT * aberration)
        # Crossfade source: smooth blend A -> B
        cross = _smoothstep(t)
        src = (a.astype(np.float32) * (1 - cross) +
               b.astype(np.float32) * cross).clip(0, 255).astype(np.uint8)
        # Apply chromatic aberration to the blended source
        frame = np.zeros_like(src)
        frame[:, :, 0] = np.roll(src[:, :, 0], shift, axis=1)
        frame[:, :, 1] = src[:, :, 1]  # green stays centered
        frame[:, :, 2] = np.roll(src[:, :, 2], -shift, axis=1)
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 6: Pixel Rain
# Column rain speeds from A reference. Live B revealed from top.
# ═══════════════════════════════════════════════════════════════

def pixel_rain(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    col_speed = _luminance(seq_a[0]).mean(axis=0) / 255.0   # (W,)
    y_idx = np.arange(H)[:, np.newaxis]

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        rain_level = (t * 1.3 * (0.4 + 0.6 * col_speed) * H).astype(int).clip(0, H)
        mask = (y_idx < rain_level[np.newaxis, :])
        mask3 = np.broadcast_to(mask[:, :, np.newaxis], (H, W, 3))
        frames.append(np.where(mask3, seq_b[i], seq_a[i]).astype(np.uint8))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 7: Flip Grid
# Grid cells flip like cards: live A squishes to nothing, live B unsquishes.
# ═══════════════════════════════════════════════════════════════

def _squish_cell(cell: np.ndarray, squish: float) -> np.ndarray:
    bh, bw = cell.shape[:2]
    new_w = max(1, int(bw * squish))
    cols = np.round(np.linspace(0, bw - 1, new_w)).astype(int)
    squished = cell[:, cols, :]
    out = np.zeros((bh, bw, 3), dtype=np.uint8)
    pad = (bw - new_w) // 2
    out[:, pad:pad + new_w, :] = squished
    return out


def flip_grid(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    COLS, ROWS = 20, 11
    cell_w = W // COLS
    cell_h = H // ROWS

    rng = np.random.RandomState(7)
    origin_col = rng.choice([0, COLS - 1])
    origin_row = rng.choice([0, ROWS - 1])
    max_d = np.sqrt((COLS - 1) ** 2 + (ROWS - 1) ** 2)

    flip_times = np.empty((ROWS, COLS))
    for row in range(ROWS):
        for col in range(COLS):
            dist = np.sqrt((col - origin_col) ** 2 + (row - origin_row) ** 2)
            flip_times[row, col] = dist / max_d * 0.65 + rng.uniform(0, 0.35)
    flip_times = flip_times.clip(0.01, 0.98)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        a, b = seq_a[i], seq_b[i]
        frame = np.empty_like(a)
        for row in range(ROWS):
            for col in range(COLS):
                y0 = row * cell_h; x0 = col * cell_w
                y1 = min(y0 + cell_h, H); x1 = min(x0 + cell_w, W)
                ft = flip_times[row, col]
                if t < ft:
                    squish = float(np.cos((t / ft) * (np.pi / 2)))
                    frame[y0:y1, x0:x1] = _squish_cell(a[y0:y1, x0:x1], squish)
                else:
                    after = (t - ft) / max(1.0 - ft, 1e-6)
                    squish = float(np.sin(after * (np.pi / 2)))
                    frame[y0:y1, x0:x1] = _squish_cell(b[y0:y1, x0:x1], squish)
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 8: Bit-Plane Reveal
# Bit planes of live A replaced by live B's, MSB first, with noise bursts.
# ═══════════════════════════════════════════════════════════════

def bitplane_reveal(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        a = seq_a[i].astype(np.int32)
        b = seq_b[i].astype(np.int32)
        result = np.zeros((H, W, 3), dtype=np.int32)

        for plane in range(7, -1, -1):
            plane_idx = 7 - plane
            t_start   = plane_idx / 8.0
            t_end     = (plane_idx + 1) / 8.0
            bit_mask  = 1 << plane

            if t >= t_end:
                result += b & bit_mask
            elif t >= t_start:
                phase = (t - t_start) / (1.0 / 8.0)
                if phase < 0.4:
                    # Per-frame deterministic noise — avoids pre-allocating ~8 GB
                    rng = np.random.RandomState(8 * 10000 + plane * 100 + i)
                    noise = rng.randint(0, 2, (H, W, 3), dtype=np.int32) * bit_mask
                    result += noise
                else:
                    result += b & bit_mask
            else:
                result += a & bit_mask

        frames.append(result.clip(0, 255).astype(np.uint8))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 9: Swarm Dissolve
# Multi-origin radial reveal with glow frontier. Live A and B throughout.
# ═══════════════════════════════════════════════════════════════

def swarm_dissolve(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(9)

    origins = [(rng.randint(W // 4, 3 * W // 4), rng.randint(H // 4, 3 * H // 4)) for _ in range(6)]
    yy, xx = np.mgrid[0:H, 0:W]
    min_dist = np.full((H, W), np.inf)
    for ox, oy in origins:
        min_dist = np.minimum(min_dist, np.sqrt((xx - ox) ** 2.0 + (yy - oy) ** 2.0))

    arrival_time = (min_dist / (min_dist.max() + 1e-6) * 0.65 + rng.uniform(0, 0.35, (H, W))).clip(0, 1).astype(np.float32)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        mask     = (arrival_time < t).astype(np.float32)
        frontier = (np.abs(arrival_time - t) < 0.03).astype(np.float32)
        a_glow   = (seq_a[i].astype(np.float32) + 60 * frontier[:, :, np.newaxis]).clip(0, 255).astype(np.uint8)
        frames.append(_blend(a_glow, seq_b[i], mask))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 10: Liquid Drip
# Columns of A melt downward like dripping paint, revealing B.
# ═══════════════════════════════════════════════════════════════

def liquid_drip(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(10)
    col_speed = 0.3 + rng.rand(W).astype(np.float32) * 0.7
    y_idx = np.arange(H, dtype=np.float32)[:, np.newaxis]

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        wobble = 15.0 * np.sin(np.arange(W, dtype=np.float32) * 0.03 + t * 8.0)
        front = (t * 1.3 * col_speed * H + wobble).clip(0, H).astype(np.float32)
        grad = ((front[np.newaxis, :] - y_idx) / 15.0).clip(0, 1)
        mask = grad.astype(np.float32)
        frames.append(_blend(seq_a[i], seq_b[i], mask))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 11: Ripple Pool
# Circular ripple expands from center distorting like a stone in water.
# ═══════════════════════════════════════════════════════════════

def ripple_pool(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    cx, cy = W / 2.0, H / 2.0
    r_field, _ = _polar_coords(H, W, cx, cy)
    max_r = np.sqrt(cx**2 + cy**2)
    y_base = np.arange(H, dtype=np.float32)[:, np.newaxis] * np.ones(W, dtype=np.float32)
    x_base = np.ones((H, 1), dtype=np.float32) * np.arange(W, dtype=np.float32)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        wave_r = t * max_r * 1.3
        dist = np.abs(r_field - wave_r)
        ring_mask = np.exp(-(dist**2) / (2 * 40.0**2))
        amp = 20.0 * (1.0 - t) * ring_mask
        dx = np.where(r_field > 0.1, (x_base - cx) / r_field * amp, 0.0)
        dy = np.where(r_field > 0.1, (y_base - cy) / r_field * amp, 0.0)
        reveal_mask = (r_field < wave_r - 30).astype(np.float32)
        a_warped = _remap(seq_a[i], x_base + dx, y_base + dy)
        b_warped = _remap(seq_b[i], x_base - dx * 0.5, y_base - dy * 0.5)
        frames.append(_blend(a_warped, b_warped, reveal_mask))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 12: Mercury Blobs
# Metallic blobs of B grow and merge across screen like liquid mercury.
# ═══════════════════════════════════════════════════════════════

def mercury_blobs(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(12)
    seeds = np.column_stack([rng.randint(100, W - 100, 10), rng.randint(80, H - 80, 10)])
    y_idx = np.arange(H, dtype=np.float32)[:, np.newaxis]
    x_idx = np.arange(W, dtype=np.float32)[np.newaxis, :]

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        blob_r = t * max(H, W) * 0.9
        min_dist = np.full((H, W), 1e9, dtype=np.float32)
        for sx, sy in seeds:
            d = np.sqrt((x_idx - sx)**2 + (y_idx - sy)**2)
            min_dist = np.minimum(min_dist, d)
        mask = (1.0 - (min_dist / max(blob_r, 1.0)).clip(0, 1))
        mask = (mask * 2.0).clip(0, 1)
        edge = ((min_dist > blob_r * 0.85) & (min_dist < blob_r * 1.0)).astype(np.float32)
        b_bright = (seq_b[i].astype(np.float32) + 40 * edge[:, :, np.newaxis]).clip(0, 255).astype(np.uint8)
        frames.append(_blend(seq_a[i], b_bright, mask))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 13: Wave Scroll
# A scrolls left with wavy distortion, B scrolls in from the right.
# ═══════════════════════════════════════════════════════════════

def wave_scroll(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    y_arr = np.arange(H, dtype=np.float32)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        shift = int(t * W)
        amp = int(40 * np.sin(t * np.pi))
        wobble = (amp * np.sin(y_arr * 0.04 + t * 6.0)).astype(np.int32)
        frame = np.zeros_like(seq_a[0])
        for row in range(H):
            s = shift + wobble[row]
            if s < W:
                remaining = W - s
                frame[row, :remaining] = seq_a[i][row, s:]
            bx = max(0, W - s)
            if bx < W:
                src_cols = min(W, s)
                frame[row, bx:] = seq_b[i][row, :src_cols]
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 14: Ink Diffusion
# Dark ink bleeds from A's darkest regions; saturated areas flip to B.
# ═══════════════════════════════════════════════════════════════

def ink_diffusion(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    lum0 = _luminance(seq_a[0])
    dark = 1.0 - lum0 / 255.0

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        spread = dark.copy()
        iters = int(t * 12)
        for _ in range(iters):
            padded = np.pad(spread, 1, mode='edge')
            spread = (padded[:-2, 1:-1] + padded[2:, 1:-1] +
                      padded[1:-1, :-2] + padded[1:-1, 2:] +
                      padded[1:-1, 1:-1]) / 5.0
        threshold = 1.0 - t
        mask = (spread > threshold).astype(np.float32)
        ink_edge = ((spread > threshold - 0.05) & (spread <= threshold)).astype(np.float32)
        a_dark = (seq_a[i].astype(np.float32) * (1.0 - 0.7 * ink_edge[:, :, np.newaxis])).clip(0, 255).astype(np.uint8)
        frames.append(_blend(a_dark, seq_b[i], mask))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 15: Diagonal Shatter
# Screen splits along random diagonal lines, shards slide apart revealing B.
# ═══════════════════════════════════════════════════════════════

def diagonal_shatter(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(15)
    n_lines = 7
    angles = rng.uniform(-np.pi / 3, np.pi / 3, n_lines)
    intercepts = rng.uniform(-0.3, 1.3, n_lines)
    y_norm = np.arange(H, dtype=np.float32)[:, np.newaxis] / H
    x_norm = np.arange(W, dtype=np.float32)[np.newaxis, :] / W

    region_id = np.zeros((H, W), dtype=np.int32)
    for k in range(n_lines):
        side = (np.cos(angles[k]) * x_norm + np.sin(angles[k]) * y_norm - intercepts[k]) > 0
        region_id += side.astype(np.int32) * (1 << k)

    directions = rng.choice([-1, 1], size=2**n_lines)
    y_base = np.arange(H, dtype=np.float32)[:, np.newaxis] * np.ones(W, dtype=np.float32)
    x_base = np.ones((H, 1), dtype=np.float32) * np.arange(W, dtype=np.float32)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        disp = t * 150.0
        dx = np.zeros((H, W), dtype=np.float32)
        dy = np.zeros((H, W), dtype=np.float32)
        for rid in np.unique(region_id):
            m = region_id == rid
            d = directions[rid % len(directions)]
            angle = angles[rid % n_lines]
            dx[m] = d * disp * np.cos(angle)
            dy[m] = d * disp * np.sin(angle)
        a_disp = _remap(seq_a[i], x_base + dx, y_base + dy)
        gap_mask = ((x_base + dx < 0) | (x_base + dx >= W) |
                    (y_base + dy < 0) | (y_base + dy >= H)).astype(np.float32)
        gap_mask = np.maximum(gap_mask, (t * 1.2 - 0.1) * np.ones_like(gap_mask)).clip(0, 1)
        frames.append(_blend(a_disp, seq_b[i], gap_mask))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 16: Venetian Blinds
# Horizontal slats rotate open top-to-bottom, revealing B.
# ═══════════════════════════════════════════════════════════════

def venetian_blinds(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    N_BANDS = 20
    band_h = H // N_BANDS
    delay = 0.6 / N_BANDS

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        frame = np.empty_like(seq_a[0])
        for k in range(N_BANDS):
            y0 = k * band_h
            y1 = min(y0 + band_h, H)
            bh = y1 - y0
            local_t = np.clip((t - k * delay) / max(1.0 - N_BANDS * delay, 0.3), 0.0, 1.0)
            local_t = _smoothstep(local_t)
            vis_h = max(1, int(bh * (1.0 - local_t)))
            if vis_h >= bh:
                frame[y0:y1] = seq_a[i][y0:y1]
            elif vis_h <= 0:
                frame[y0:y1] = seq_b[i][y0:y1]
            else:
                src_rows = np.linspace(0, bh - 1, vis_h).astype(int)
                pad_top = (bh - vis_h) // 2
                frame[y0:y0 + pad_top] = seq_b[i][y0:y0 + pad_top]
                frame[y0 + pad_top:y0 + pad_top + vis_h] = seq_a[i][y0 + src_rows]
                frame[y0 + pad_top + vis_h:y1] = seq_b[i][y0 + pad_top + vis_h:y1]
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 17: Spiral Cut
# Archimedean spiral sweeps outward; region behind sweep shows B.
# ═══════════════════════════════════════════════════════════════

def spiral_cut(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    cx, cy = W / 2.0, H / 2.0
    r_field, theta_field = _polar_coords(H, W, cx, cy)
    max_r = np.sqrt(cx**2 + cy**2)
    r_norm = r_field / max_r

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        spiral_angle = theta_field - 4.0 * np.pi * r_norm + t * 6.0 * np.pi
        phase = (spiral_angle / (2 * np.pi)) % 1.0
        mask = (phase < t).astype(np.float32)
        boundary = np.abs(phase - t) < 0.02
        mask = np.where(boundary, t, mask)
        frames.append(_blend(seq_a[i], seq_b[i], mask))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 18: Hexagonal Tiles
# Hex grid cells flip A→B in a wave from a random corner.
# ═══════════════════════════════════════════════════════════════

def hexagonal_tiles(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(18)
    hex_w, hex_h = 80, 70
    cols = W // hex_w + 2
    rows = H // hex_h + 2
    origin_col = rng.choice([0, cols - 1])
    origin_row = rng.choice([0, rows - 1])
    max_d = np.sqrt(cols**2 + rows**2)

    flip_t = np.empty((rows, cols), dtype=np.float32)
    for r in range(rows):
        for c in range(cols):
            d = np.sqrt((c - origin_col)**2 + (r - origin_row)**2) / max_d
            flip_t[r, c] = d * 0.7 + rng.uniform(0, 0.3)

    y_idx = np.arange(H)
    x_idx = np.arange(W)
    hex_row = y_idx[:, np.newaxis] // hex_h
    hex_col_base = x_idx[np.newaxis, :] // hex_w
    offset = (hex_row % 2) * (hex_w // 2)
    hex_col = ((x_idx[np.newaxis, :] - offset) // hex_w).clip(0, cols - 1)
    hex_row = hex_row.clip(0, rows - 1)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        cell_flip = flip_t[hex_row, hex_col]
        mask = (t > cell_flip).astype(np.float32)
        flipping = (np.abs(t - cell_flip) < 0.08).astype(np.float32)
        mask = np.where(flipping > 0, _smoothstep(((t - cell_flip) / 0.08 + 1.0) / 2.0).clip(0, 1), mask)
        frames.append(_blend(seq_a[i], seq_b[i], mask))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 19: Cross Zoom Slice
# Four quadrants slide outward to corners, revealing B in cross gap.
# ═══════════════════════════════════════════════════════════════

def cross_zoom_slice(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    hh, hw = H // 2, W // 2

    frames = []
    for i in range(n):
        t = _smoothstep(i / max(n - 1, 1))
        dx = int(t * hw)
        dy = int(t * hh)
        frame = seq_b[i].copy()
        if dx < hw and dy < hh:
            frame[:hh - dy, :hw - dx] = seq_a[i][dy:hh, dx:hw]
            frame[:hh - dy, hw + dx:] = seq_a[i][dy:hh, hw:W - dx]
            frame[hh + dy:, :hw - dx] = seq_a[i][hh:H - dy, dx:hw]
            frame[hh + dy:, hw + dx:] = seq_a[i][hh:H - dy, hw:W - dx]
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 20: Static Tuning
# TV static noise → channel change → tune into B.
# ═══════════════════════════════════════════════════════════════

def static_tuning(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(20)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        noise = rng.randint(0, 256, (H, W, 3), dtype=np.uint8)
        noise[::2, :, :] = (noise[::2, :, :].astype(np.int32) * 3 // 4).astype(np.uint8)
        if t < 0.45:
            factor = (t / 0.45) ** 1.5
            frame = ((1 - factor) * seq_a[i].astype(np.float32) +
                     factor * noise.astype(np.float32)).clip(0, 255).astype(np.uint8)
        elif t < 0.55:
            n_tear = 5
            frame = noise.copy()
            for _ in range(n_tear):
                row = rng.randint(0, H)
                band = min(20, H - row)
                shift = rng.randint(-80, 80)
                frame[row:row + band] = np.roll(frame[row:row + band], shift, axis=1)
        else:
            factor = min(1.0, ((t - 0.55) / 0.45) ** 0.7)
            frame = ((1 - factor) * noise.astype(np.float32) +
                     factor * seq_b[i].astype(np.float32)).clip(0, 255).astype(np.uint8)
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 21: Corruption Spread
# Data corruption blocks spread across A, then resolve into B.
# ═══════════════════════════════════════════════════════════════

def corruption_spread(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(21)
    bw, bh = 120, 120
    cols, rows = W // bw + 1, H // bh + 1
    trigger = rng.uniform(0.0, 0.45, (rows, cols))
    resolve = trigger + 0.5

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        frame = np.empty_like(seq_a[0])
        for r in range(rows):
            for c in range(cols):
                y0, y1 = r * bh, min((r + 1) * bh, H)
                x0, x1 = c * bw, min((c + 1) * bw, W)
                block_h, block_w = y1 - y0, x1 - x0
                if t < trigger[r, c]:
                    frame[y0:y1, x0:x1] = seq_a[i][y0:y1, x0:x1]
                elif t < resolve[r, c]:
                    blk = seq_a[i][y0:y1, x0:x1].reshape(-1, 3)
                    idx = rng.permutation(len(blk))
                    frame[y0:y1, x0:x1] = blk[idx].reshape(block_h, block_w, 3)
                else:
                    frame[y0:y1, x0:x1] = seq_b[i][y0:y1, x0:x1]
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 22: Interlace Tear
# Even/odd scanlines separate vertically, tearing apart to reveal B.
# ═══════════════════════════════════════════════════════════════

def interlace_tear(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)

    frames = []
    for i in range(n):
        t = _smoothstep(i / max(n - 1, 1))
        shift = int(t * H // 2)
        frame = seq_b[i].copy()
        for row in range(H):
            src_row_even = row - shift
            src_row_odd = row + shift
            if row % 2 == 0 and 0 <= src_row_even < H:
                frame[row] = seq_a[i][src_row_even]
                frame[row, :, 0] = np.minimum(255, frame[row, :, 0].astype(np.int32) + int(20 * t)).astype(np.uint8)
            elif row % 2 == 1 and 0 <= src_row_odd < H:
                frame[row] = seq_a[i][src_row_odd]
                frame[row, :, 2] = np.minimum(255, frame[row, :, 2].astype(np.int32) + int(20 * t)).astype(np.uint8)
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 23: VHS Tracking
# VHS tracking band scrolls through frame as wipe line.
# ═══════════════════════════════════════════════════════════════

def vhs_tracking(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(23)
    band_h = 80

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        wipe_y = int(t * (H + band_h * 2)) - band_h
        frame = np.empty_like(seq_a[0])
        for row in range(H):
            if row < wipe_y - band_h:
                frame[row] = seq_b[i][row]
            elif row < wipe_y + band_h:
                shift = rng.randint(-60, 60)
                base = seq_a[i][row] if row >= wipe_y else seq_b[i][row]
                frame[row] = np.roll(base, shift, axis=0)
                noise = rng.randint(0, 40, (W, 3), dtype=np.uint8)
                frame[row] = (frame[row].astype(np.int32) + noise).clip(0, 255).astype(np.uint8)
            else:
                frame[row] = seq_a[i][row]
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 24: Binary Rain
# Green Matrix-style columns fall revealing B underneath.
# ═══════════════════════════════════════════════════════════════

def binary_rain(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(24)
    col_speed = 0.5 + rng.rand(W).astype(np.float32) * 1.0
    tail_len = 30
    y_idx = np.arange(H, dtype=np.float32)[:, np.newaxis]

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        head = (t * 1.4 * col_speed * H).astype(np.float32)
        reveal_mask = (y_idx < (head - tail_len)[np.newaxis, :]).astype(np.float32)
        tail_mask = ((y_idx >= (head - tail_len)[np.newaxis, :]) &
                     (y_idx < head[np.newaxis, :])).astype(np.float32)
        tail_intensity = ((head[np.newaxis, :] - y_idx) / tail_len).clip(0, 1)
        green_overlay = np.zeros_like(seq_a[0], dtype=np.float32)
        green_overlay[:, :, 1] = tail_mask * tail_intensity * 200.0
        base = _blend(seq_a[i], seq_b[i], reveal_mask)
        frame = (base.astype(np.float32) + green_overlay).clip(0, 255).astype(np.uint8)
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 25: Shadow Peel
# Dark regions drift downward, bright areas reveal B first.
# ═══════════════════════════════════════════════════════════════

def shadow_peel(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    lum0 = _luminance(seq_a[0]) / 255.0
    y_base = np.arange(H, dtype=np.float32)[:, np.newaxis] * np.ones(W, dtype=np.float32)
    x_base = np.ones((H, 1), dtype=np.float32) * np.arange(W, dtype=np.float32)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        cross_t = (t * 1.5 * lum0).clip(0, 1)
        bg = _blend(seq_a[i], seq_b[i], cross_t)
        dark_mask = (lum0 < 0.5 - t * 0.3).astype(np.float32)
        dy = dark_mask * t * 120.0
        a_shifted = _remap(seq_a[i], x_base, y_base - dy)
        dark_vis = (dark_mask * (1.0 - t)).clip(0, 1)
        frame = _blend(bg, a_shifted, dark_vis)
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 26: Light Trace Edges
# Bright lines trace A's edges L→R; traced regions fill with B.
# ═══════════════════════════════════════════════════════════════

def light_trace_edges(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    ref = seq_a[0].astype(np.float32)
    dx = np.abs(ref[:, 1:, :] - ref[:, :-1, :]).mean(axis=2)
    dy = np.abs(ref[1:, :, :] - ref[:-1, :, :]).mean(axis=2)
    edge = np.zeros((H, W), dtype=np.float32)
    edge[:, 1:] += dx
    edge[1:, :] += dy
    edge = (edge / max(edge.max(), 1.0)).clip(0, 1)
    x_norm = np.arange(W, dtype=np.float32)[np.newaxis, :] / W

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        front = t * 1.3
        traced = ((x_norm < front) & (edge > 0.15)).astype(np.float32)
        reveal = (x_norm < front - 0.1).astype(np.float32)
        glow = traced * (1.0 - reveal) * (1.0 - t)
        mask = np.maximum(reveal, traced * t)
        base = _blend(seq_a[i], seq_b[i], mask)
        glow_add = np.zeros_like(base, dtype=np.float32)
        glow_add[:, :, 0] = glow * 180
        glow_add[:, :, 1] = glow * 220
        glow_add[:, :, 2] = glow * 255
        frame = (base.astype(np.float32) + glow_add).clip(0, 255).astype(np.uint8)
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 27: Spotlight Sweep
# Circular spotlight sweeps across, revealing B inside the beam.
# ═══════════════════════════════════════════════════════════════

def spotlight_sweep(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    x_idx = np.arange(W, dtype=np.float32)[np.newaxis, :]
    y_idx = np.arange(H, dtype=np.float32)[:, np.newaxis]
    radius = 250.0
    permanent = np.zeros((H, W), dtype=np.float32)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        cx = -0.2 * W + t * 1.4 * W
        cy = H / 2.0 + np.sin(t * np.pi) * 120.0
        dist = np.sqrt((x_idx - cx)**2 + (y_idx - cy)**2)
        spot = (1.0 - (dist / radius).clip(0, 1)) ** 2
        permanent = np.maximum(permanent, (spot > 0.3).astype(np.float32))
        mask = np.maximum(permanent, spot)
        # Boost mask toward full coverage in second half
        fill = np.float32(max(0.0, (t - 0.5) / 0.5) ** 2)
        mask = np.maximum(mask, fill)
        dark_a = (seq_a[i].astype(np.float32) * (0.25 + 0.75 * spot[:, :, np.newaxis])).clip(0, 255).astype(np.uint8)
        frames.append(_blend(dark_a, seq_b[i], mask.clip(0, 1)))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 28: Negative Flash
# Three color-inversion flashes, each revealing more of B.
# ═══════════════════════════════════════════════════════════════

def negative_flash(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    flash_times = [0.2, 0.45, 0.7]
    flash_dur = 3.0 / n

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        reveal_bands = 0
        in_flash = False
        for ft in flash_times:
            if t >= ft:
                reveal_bands += 1
            if abs(t - ft) < flash_dur:
                in_flash = True
        reveal_y = int((reveal_bands / 3.0) * H)
        mask = np.zeros((H, W), dtype=np.float32)
        mask[:reveal_y, :] = 1.0
        base = _blend(seq_a[i], seq_b[i], mask)
        if in_flash:
            base = (255 - base.astype(np.int32)).clip(0, 255).astype(np.uint8)
        frames.append(base)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 29: Ember Glow
# Bright pixels glow orange and float up; dark areas transition first.
# ═══════════════════════════════════════════════════════════════

def ember_glow(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    lum0 = _luminance(seq_a[0]) / 255.0
    ember_mask = (lum0 > 0.65).astype(np.float32)
    x_base = np.ones((H, 1), dtype=np.float32) * np.arange(W, dtype=np.float32)
    y_base = np.arange(H, dtype=np.float32)[:, np.newaxis] * np.ones(W, dtype=np.float32)
    rng = np.random.RandomState(29)
    wobble_phase = rng.uniform(0, 2 * np.pi, W).astype(np.float32)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        cross_t = (t * 1.5 * (1.0 - lum0) + max(0.0, (t - 0.5) / 0.5) * lum0 * 2.0).clip(0, 1)
        bg = _blend(seq_a[i], seq_b[i], cross_t)
        dy = ember_mask * t * 90.0
        dx_wobble = ember_mask * 8.0 * np.sin(wobble_phase[np.newaxis, :] + t * 6.0)
        embers = _remap(seq_a[i], x_base + dx_wobble, y_base - dy)
        orange = np.zeros_like(embers, dtype=np.float32)
        orange[:, :, 0] = 255; orange[:, :, 1] = 140; orange[:, :, 2] = 40
        ember_vis = ember_mask * (1.0 - t) ** 1.5
        ember_frame = (embers.astype(np.float32) * 0.5 + orange * 0.5).clip(0, 255).astype(np.uint8)
        m = ember_vis[:, :, np.newaxis]
        frame = (bg.astype(np.float32) * (1.0 - m) + ember_frame.astype(np.float32) * m).clip(0, 255).astype(np.uint8)
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 30: Pixelate Transition
# Both clips pixelate → cross-dissolve → de-pixelate into B.
# ═══════════════════════════════════════════════════════════════

def _pixelate(frame: np.ndarray, block: int) -> np.ndarray:
    H, W = frame.shape[:2]
    bh, bw = max(1, block), max(1, block)
    rh, rw = H // bh, W // bw
    if rh < 1 or rw < 1:
        return frame
    small = frame[:rh * bh, :rw * bw].reshape(rh, bh, rw, bw, 3).mean(axis=(1, 3)).astype(np.uint8)
    big = np.repeat(np.repeat(small, bh, axis=0), bw, axis=1)
    out = frame.copy()
    out[:big.shape[0], :big.shape[1]] = big
    return out


def pixelate_transition(seq_a: list, seq_b: list) -> list:
    n = len(seq_a)
    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        block = max(1, int(2 + 60 * np.sin(t * np.pi)))
        if t < 0.5:
            frames.append(_pixelate(seq_a[i], block))
        else:
            frames.append(_pixelate(seq_b[i], block))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 31: Tile Shuffle
# Grid tiles shuffle positions, swap A→B, shuffle back.
# ═══════════════════════════════════════════════════════════════

def tile_shuffle(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(31)
    COLS, ROWS = 12, 8
    tw, th = W // COLS, H // ROWS
    n_tiles = COLS * ROWS
    perm = rng.permutation(n_tiles)
    orig_pos = [(c * tw, r * th) for r in range(ROWS) for c in range(COLS)]
    shuf_pos = [orig_pos[perm[k]] for k in range(n_tiles)]

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        frame = np.zeros_like(seq_a[0])
        src = seq_a[i] if t < 0.5 else seq_b[i]
        if t < 0.5:
            p = _smoothstep(t * 2.0)
        else:
            p = _smoothstep(1.0 - (t - 0.5) * 2.0)
        for k in range(n_tiles):
            ox, oy = orig_pos[k]
            sx, sy = shuf_pos[k]
            cx = int(ox + (sx - ox) * p)
            cy = int(oy + (sy - oy) * p)
            cx = max(0, min(cx, W - tw))
            cy = max(0, min(cy, H - th))
            frame[cy:cy + th, cx:cx + tw] = src[oy:oy + th, ox:ox + tw]
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 32: Mosaic Grow
# Tiny tiles of B appear at random and grow until full coverage.
# ═══════════════════════════════════════════════════════════════

def mosaic_grow(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(32)
    n_seeds = 200
    sx = rng.randint(0, W, n_seeds)
    sy = rng.randint(0, H, n_seeds)
    triggers = rng.uniform(0.0, 0.7, n_seeds).astype(np.float32)
    max_size = 200
    growth = 600.0

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        mask = np.zeros((H, W), dtype=np.float32)
        for s in range(n_seeds):
            if t > triggers[s]:
                sz = int(min(max_size, (t - triggers[s]) * growth))
                if sz > 0:
                    x0 = max(0, sx[s] - sz // 2)
                    y0 = max(0, sy[s] - sz // 2)
                    x1 = min(W, sx[s] + sz // 2)
                    y1 = min(H, sy[s] + sz // 2)
                    mask[y0:y1, x0:x1] = 1.0
        frames.append(_blend(seq_a[i], seq_b[i], mask))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 33: Brick Wall Collapse
# Brick pattern where bricks fall with gravity, revealing B.
# ═══════════════════════════════════════════════════════════════

def brick_wall_collapse(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(33)
    bw, bh = 96, 54
    rows = H // bh + 1
    cols = W // bw + 1
    fall_start = np.zeros((rows, cols), dtype=np.float32)
    for r in range(rows):
        for c in range(cols):
            fall_start[r, c] = r / rows * 0.35 + rng.uniform(0, 0.15)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        frame = seq_b[i].copy()
        for r in range(rows):
            for c in range(cols):
                y0 = r * bh
                x0 = c * bw + (bw // 2 if r % 2 else 0)
                x0 = x0 % W
                y1 = min(y0 + bh, H)
                x1 = min(x0 + bw, W)
                if t < fall_start[r, c]:
                    frame[y0:y1, x0:x1] = seq_a[i][y0:y1, x0:x1]
                else:
                    dt = t - fall_start[r, c]
                    fall_y = int(2000 * dt * dt)
                    if fall_y < H - y0:
                        dy0 = y0 + fall_y
                        dy1 = min(dy0 + bh, H)
                        sh = dy1 - dy0
                        frame[dy0:dy1, x0:x1] = seq_a[i][y0:y0 + sh, x0:x1]
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 34: Jigsaw Assemble
# Pieces of B fly in from edges and lock into place.
# ═══════════════════════════════════════════════════════════════

def jigsaw_assemble(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(34)
    COLS, ROWS = 6, 5
    pw, ph = W // COLS, H // ROWS
    n_pieces = COLS * ROWS
    arrival = np.sort(rng.uniform(0.05, 0.85, n_pieces))
    edges = rng.choice(4, n_pieces)

    pieces = []
    for idx in range(n_pieces):
        r, c = idx // COLS, idx % COLS
        x0, y0 = c * pw, r * ph
        edge = edges[idx]
        if edge == 0: start_x, start_y = x0, -ph
        elif edge == 1: start_x, start_y = x0, H
        elif edge == 2: start_x, start_y = -pw, y0
        else: start_x, start_y = W, y0
        pieces.append((x0, y0, start_x, start_y, arrival[idx]))

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        frame = seq_a[i].copy()
        for x0, y0, sx, sy, arr in pieces:
            if t < arr:
                continue
            p = min(1.0, (t - arr) / 0.15)
            p = _smoothstep(p)
            cx = int(sx + (x0 - sx) * p)
            cy = int(sy + (y0 - sy) * p)
            src_x0 = max(0, -cx)
            src_y0 = max(0, -cy)
            dst_x0 = max(0, cx)
            dst_y0 = max(0, cy)
            dst_x1 = min(W, cx + pw)
            dst_y1 = min(H, cy + ph)
            w = dst_x1 - dst_x0
            h = dst_y1 - dst_y0
            if w > 0 and h > 0:
                frame[dst_y0:dst_y1, dst_x0:dst_x1] = seq_b[i][y0 + src_y0:y0 + src_y0 + h,
                                                                 x0 + src_x0:x0 + src_x0 + w]
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 35: Zoom Blur Through
# A zooms in with radial blur, passes through, B zooms out to normal.
# ═══════════════════════════════════════════════════════════════

def zoom_blur_through(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    cx, cy = W / 2.0, H / 2.0
    y_base = np.arange(H, dtype=np.float32)[:, np.newaxis] * np.ones(W, dtype=np.float32)
    x_base = np.ones((H, 1), dtype=np.float32) * np.arange(W, dtype=np.float32)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        if t < 0.5:
            scale = 1.0 + t * 3.0
            src = seq_a[i]
        else:
            scale = 4.0 - (t - 0.5) * 6.0
            scale = max(1.0, scale)
            src = seq_b[i]
        mx = cx + (x_base - cx) / scale
        my = cy + (y_base - cy) / scale
        frame = _remap(src, mx, my)
        if scale > 1.3:
            mx2 = cx + (x_base - cx) / (scale * 0.95)
            my2 = cy + (y_base - cy) / (scale * 0.95)
            frame2 = _remap(src, mx2, my2)
            frame = ((frame.astype(np.float32) + frame2.astype(np.float32)) / 2).astype(np.uint8)
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 36: Barrel Distort Wipe
# Vertical wipe with barrel distortion at the boundary.
# ═══════════════════════════════════════════════════════════════

def barrel_distort_wipe(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    y_base = np.arange(H, dtype=np.float32)[:, np.newaxis] * np.ones(W, dtype=np.float32)
    x_base = np.ones((H, 1), dtype=np.float32) * np.arange(W, dtype=np.float32)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        front = t * W
        band = 200.0
        cx_band = front
        cy_band = H / 2.0
        dx = x_base - cx_band
        dy = y_base - cy_band
        r = np.sqrt(dx**2 + dy**2)
        max_r = np.sqrt(band**2 + (H / 2)**2)
        r_norm = r / max(max_r, 1.0)
        k = 0.4 * np.exp(-((x_base - front) / band)**2)
        dist_factor = 1.0 + k * r_norm**2
        mx = cx_band + dx * dist_factor
        my = cy_band + dy * dist_factor
        in_band = np.abs(x_base - front) < band
        mx_final = np.where(in_band, mx, x_base)
        my_final = np.where(in_band, my, y_base)
        mask = (x_base < front).astype(np.float32)
        a_warp = _remap(seq_a[i], mx_final, my_final)
        b_warp = _remap(seq_b[i], mx_final, my_final)
        frames.append(_blend(a_warp, b_warp, mask))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 37: Twist Vortex
# Image twists around center like water down a drain.
# ═══════════════════════════════════════════════════════════════

def twist_vortex(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    cx, cy = W / 2.0, H / 2.0
    r_field, theta_field = _polar_coords(H, W, cx, cy)
    max_r = np.sqrt(cx**2 + cy**2)
    r_norm = (r_field / max_r).clip(0, 1)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        twist = np.sin(t * np.pi) * 3.0 * np.pi * (1.0 - r_norm)
        new_theta = theta_field + twist
        mx = cx + r_field * np.cos(new_theta)
        my = cy + r_field * np.sin(new_theta)
        src = seq_a[i] if t < 0.5 else seq_b[i]
        frames.append(_remap(src, mx, my))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 38: Shockwave Ring
# Shockwave ring expands from center, distorting pixels radially.
# ═══════════════════════════════════════════════════════════════

def shockwave_ring(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    cx, cy = W / 2.0, H / 2.0
    r_field, _ = _polar_coords(H, W, cx, cy)
    max_r = np.sqrt(cx**2 + cy**2) * 1.2
    y_base = np.arange(H, dtype=np.float32)[:, np.newaxis] * np.ones(W, dtype=np.float32)
    x_base = np.ones((H, 1), dtype=np.float32) * np.arange(W, dtype=np.float32)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        ring_r = t * max_r
        ring_dist = r_field - ring_r
        ring_w = 40.0
        disp = 25.0 * np.sin(ring_dist / ring_w * np.pi) * np.exp(-(ring_dist / ring_w)**2)
        dx = np.where(r_field > 0.1, (x_base - cx) / r_field * disp, 0.0)
        dy = np.where(r_field > 0.1, (y_base - cy) / r_field * disp, 0.0)
        brightness = 1.0 + 0.3 * np.exp(-(ring_dist**2) / (2 * 20.0**2))
        reveal = (r_field < ring_r - ring_w).astype(np.float32)
        a_w = _remap(seq_a[i], x_base + dx, y_base + dy)
        b_w = _remap(seq_b[i], x_base + dx, y_base + dy)
        base = _blend(a_w, b_w, reveal)
        frame = (base.astype(np.float32) * brightness[:, :, np.newaxis]).clip(0, 255).astype(np.uint8)
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 39: Page Curl
# Top-right corner curls inward like a turning page, showing B.
# ═══════════════════════════════════════════════════════════════

def page_curl(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    x_norm = np.arange(W, dtype=np.float32)[np.newaxis, :] / W
    y_norm = np.arange(H, dtype=np.float32)[:, np.newaxis] / H

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        threshold = (1.0 - t) * 2.0
        diag = x_norm + y_norm
        curled = (diag > threshold).astype(np.float32)
        near_edge = ((diag > threshold - 0.15) & (diag <= threshold)).astype(np.float32)
        shadow = ((diag > threshold) & (diag < threshold + 0.1)).astype(np.float32)
        darkened_b = (seq_b[i].astype(np.float32) * (1.0 - 0.3 * shadow[:, :, np.newaxis])).clip(0, 255).astype(np.uint8)
        darkened_a = (seq_a[i].astype(np.float32) * (1.0 - 0.15 * near_edge[:, :, np.newaxis])).clip(0, 255).astype(np.uint8)
        frames.append(_blend(darkened_a, darkened_b, curled))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 40: Dust Scatter
# A's pixels scatter outward like dust, revealing B underneath.
# ═══════════════════════════════════════════════════════════════

def dust_scatter(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(40)
    step = 4
    py, px = np.mgrid[0:H:step, 0:W:step]
    py = py.ravel().astype(np.float32)
    px = px.ravel().astype(np.float32)
    n_particles = len(py)
    cx, cy = W / 2.0, H / 2.0
    vx = (px - cx) / max(cx, 1.0) * 150.0 + rng.uniform(-30, 30, n_particles).astype(np.float32)
    vy = (py - cy) / max(cy, 1.0) * 150.0 + rng.uniform(-30, 30, n_particles).astype(np.float32)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        frame = seq_b[i].copy()
        alpha = max(0.0, 1.0 - t * 1.8)
        if alpha > 0:
            dx = (px + vx * t * t).astype(np.int32)
            dy = (py + vy * t * t).astype(np.int32)
            valid = (dx >= 0) & (dx < W) & (dy >= 0) & (dy < H)
            src_x = px[valid].astype(np.int32)
            src_y = py[valid].astype(np.int32)
            dst_x = dx[valid]
            dst_y = dy[valid]
            colors = seq_a[i][src_y, src_x]
            frame[dst_y, dst_x] = (frame[dst_y, dst_x].astype(np.float32) * (1 - alpha) +
                                    colors.astype(np.float32) * alpha).astype(np.uint8)
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 41: Convergence Points
# B pixels start scattered and converge to correct positions.
# ═══════════════════════════════════════════════════════════════

def convergence_points(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(41)
    step = 3
    py, px = np.mgrid[0:H:step, 0:W:step]
    py = py.ravel().astype(np.float32)
    px = px.ravel().astype(np.float32)
    n_pts = len(py)
    scatter_x = rng.uniform(0, W, n_pts).astype(np.float32)
    scatter_y = rng.uniform(0, H, n_pts).astype(np.float32)

    frames = []
    for i in range(n):
        t = _smoothstep(i / max(n - 1, 1))
        frame = _blend(seq_a[i], seq_b[i], np.full((H, W), t, dtype=np.float32))
        cx = (scatter_x * (1 - t) + px * t).astype(np.int32).clip(0, W - 1)
        cy = (scatter_y * (1 - t) + py * t).astype(np.int32).clip(0, H - 1)
        src_x = px.astype(np.int32)
        src_y = py.astype(np.int32)
        colors = seq_b[i][src_y, src_x]
        frame[cy, cx] = colors
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 42: Firework Burst
# Three sequential firework explosions reveal B in blast patterns.
# ═══════════════════════════════════════════════════════════════

def firework_burst(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(42)
    bursts = [(0.1, W * 0.3, H * 0.4), (0.35, W * 0.7, H * 0.3), (0.6, W * 0.5, H * 0.6)]
    reveal_mask = np.zeros((H, W), dtype=np.float32)
    y_idx = np.arange(H, dtype=np.float32)[:, np.newaxis]
    x_idx = np.arange(W, dtype=np.float32)[np.newaxis, :]

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        flash = np.zeros((H, W), dtype=np.float32)
        for bt, bx, by in bursts:
            if t >= bt:
                age = t - bt
                radius = age * 800.0
                dist = np.sqrt((x_idx - bx)**2 + (y_idx - by)**2)
                reveal_mask = np.maximum(reveal_mask, (dist < radius).astype(np.float32))
                if age < 0.08:
                    flash = np.maximum(flash, np.exp(-(dist**2) / (2 * (radius * 0.3 + 10)**2)) * (1 - age / 0.08))
        base = _blend(seq_a[i], seq_b[i], reveal_mask.clip(0, 1))
        frame = (base.astype(np.float32) + flash[:, :, np.newaxis] * 200).clip(0, 255).astype(np.uint8)
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 43: Pixel Magnet
# Magnetic attractor sweeps across, pulling A pixels toward it.
# ═══════════════════════════════════════════════════════════════

def pixel_magnet(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    y_base = np.arange(H, dtype=np.float32)[:, np.newaxis] * np.ones(W, dtype=np.float32)
    x_base = np.ones((H, 1), dtype=np.float32) * np.arange(W, dtype=np.float32)
    permanent = np.zeros((H, W), dtype=np.float32)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        ax = -0.1 * W + t * 1.2 * W
        ay = H / 2.0 + np.sin(t * 4 * np.pi) * 150.0
        dx = x_base - ax
        dy = y_base - ay
        dist = np.sqrt(dx**2 + dy**2)
        radius = 200.0
        strength = np.maximum(0, 1.0 - dist / radius) ** 2
        pull_x = -dx * strength * 0.7
        pull_y = -dy * strength * 0.7
        permanent = np.maximum(permanent, (dist < radius * 0.5).astype(np.float32))
        a_pull = _remap(seq_a[i], x_base + pull_x, y_base + pull_y)
        mask = permanent.clip(0, 1)
        frames.append(_blend(a_pull, seq_b[i], mask))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 44: Constellation Link
# Bright points connected by lines morph from A's to B's pattern.
# ═══════════════════════════════════════════════════════════════

def constellation_link(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(44)

    def _find_points(frame, n_pts=60):
        lum = _luminance(frame)
        bh, bw = max(1, H // 8), max(1, W // 8)
        pts = []
        for r in range(0, H - bh, bh):
            for c in range(0, W - bw, bw):
                block = lum[r:r + bh, c:c + bw]
                my, mx = np.unravel_index(block.argmax(), block.shape)
                pts.append((c + mx, r + my))
        rng.shuffle(pts)
        return pts[:n_pts]

    pts_a = _find_points(seq_a[0])
    pts_b = _find_points(seq_b[0])
    min_pts = min(len(pts_a), len(pts_b))
    pts_a, pts_b = pts_a[:min_pts], pts_b[:min_pts]

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        base = _blend(seq_a[i], seq_b[i], np.full((H, W), _smoothstep(t), dtype=np.float32))
        img = Image.fromarray(base)
        draw = ImageDraw.Draw(img)
        line_alpha = 1.0 - abs(t - 0.5) * 2.0
        if line_alpha > 0.05:
            pts_now = [(int(ax + (bx - ax) * t), int(ay + (by - ay) * t))
                       for (ax, ay), (bx, by) in zip(pts_a, pts_b)]
            brightness = int(200 * line_alpha)
            color = (brightness, brightness, min(255, brightness + 50))
            for j in range(len(pts_now) - 1):
                d = np.sqrt((pts_now[j][0] - pts_now[j + 1][0])**2 +
                            (pts_now[j][1] - pts_now[j + 1][1])**2)
                if d < 300:
                    draw.line([pts_now[j], pts_now[j + 1]], fill=color, width=1)
            for p in pts_now:
                draw.ellipse([p[0] - 3, p[1] - 3, p[0] + 3, p[1] + 3], fill=(255, 255, min(255, brightness + 80)))
        frames.append(np.array(img))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 45: Frost Crystallize
# Ice frost grows from edges inward, covering A white, then retreats revealing B.
# ═══════════════════════════════════════════════════════════════

def frost_crystallize(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    edge_dist = np.minimum(
        np.minimum(np.arange(H, dtype=np.float32)[:, np.newaxis],
                   (H - 1 - np.arange(H, dtype=np.float32))[:, np.newaxis]),
        np.minimum(np.arange(W, dtype=np.float32)[np.newaxis, :],
                   (W - 1 - np.arange(W, dtype=np.float32))[np.newaxis, :])
    )
    max_dist = edge_dist.max()

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        if t < 0.5:
            frost_front = t * 2.0 * max_dist
            src = seq_a[i]
        else:
            frost_front = (1.0 - t) * 2.0 * max_dist
            src = seq_b[i]
        frost_amount = (1.0 - (edge_dist / max(frost_front, 1.0)).clip(0, 1)).clip(0, 1)
        white = np.full_like(src, 230)
        frame = (src.astype(np.float32) * (1 - frost_amount[:, :, np.newaxis]) +
                 white.astype(np.float32) * frost_amount[:, :, np.newaxis]).clip(0, 255).astype(np.uint8)
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 46: Vine Growth
# Dark vine tendrils grow upward from bottom revealing B.
# ═══════════════════════════════════════════════════════════════

def vine_growth(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(46)

    n_vines = 35
    max_steps = 400
    vine_radius = 22
    branch_radius = 12

    # 2D arrival map: when each pixel first gets covered
    arrival = np.full((H, W), max_steps + 1, dtype=np.int32)

    for v in range(n_vines):
        x = rng.randint(10, W - 10)
        y = H - 1
        for step in range(max_steps):
            y0 = max(0, y - vine_radius)
            y1 = min(H, y + vine_radius)
            x0 = max(0, x - vine_radius)
            x1 = min(W, x + vine_radius)
            arrival[y0:y1, x0:x1] = np.minimum(arrival[y0:y1, x0:x1], step)
            y -= rng.randint(2, 6)
            x += rng.randint(-5, 6)
            x = max(5, min(W - 5, x))
            if y < 5:
                break
            # Branch frequently
            if step % 15 == 7 and rng.rand() > 0.25:
                bx, by = x, y
                for bs in range(rng.randint(20, 60)):
                    by -= rng.randint(0, 4)
                    bx += rng.choice([-3, -2, -1, 1, 2, 3])
                    bx = max(2, min(W - 2, bx))
                    if by < 2:
                        break
                    bx0 = max(0, bx - branch_radius)
                    bx1 = min(W, bx + branch_radius)
                    by0 = max(0, by - branch_radius)
                    by1 = min(H, by + branch_radius)
                    arrival[by0:by1, bx0:bx1] = np.minimum(
                        arrival[by0:by1, bx0:bx1], step + bs)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        step = int(t * max_steps)
        mask = (arrival <= step).astype(np.float32)
        base = _blend(seq_a[i], seq_b[i], mask)
        green_overlay = mask * 0.15
        base_f = base.astype(np.float32)
        base_f[:, :, 1] = np.minimum(255, base_f[:, :, 1] + green_overlay * 60)
        base_f[:, :, 0] = np.maximum(0, base_f[:, :, 0] - green_overlay * 20)
        frames.append(base_f.clip(0, 255).astype(np.uint8))
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 47: Terrain Morph
# Luminance as elevation; terrain morphs via vertical displacement.
# ═══════════════════════════════════════════════════════════════

def terrain_morph(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    elev_a = _luminance(seq_a[0]) / 255.0
    elev_b = _luminance(seq_b[0]) / 255.0
    x_base = np.ones((H, 1), dtype=np.float32) * np.arange(W, dtype=np.float32)
    y_base = np.arange(H, dtype=np.float32)[:, np.newaxis] * np.ones(W, dtype=np.float32)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        elev_t = elev_a * (1 - t) + elev_b * t
        dy = (elev_t - elev_a) * 80.0 * np.sin(t * np.pi)
        src_blend = _blend(seq_a[i], seq_b[i], np.full((H, W), t, dtype=np.float32))
        frame = _remap(src_blend, x_base, y_base + dy)
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 48: Cell Division
# Image splits into doubling cells; alternating cells show A/B.
# ═══════════════════════════════════════════════════════════════

def cell_division(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        divisions = max(1, int(1 + t * 7))
        cell_h = max(1, H // divisions)
        cell_w = max(1, W // divisions)
        y_cell = np.arange(H) // cell_h
        x_cell = np.arange(W) // cell_w
        checker = ((y_cell[:, np.newaxis] + x_cell[np.newaxis, :]) % 2).astype(np.float32)
        # Checker cells lead, non-checker cells follow with delay
        mask = checker * t + (1 - checker) * max(0.0, (t - 0.3) / 0.7)
        mask = mask.clip(0, 1)
        frame = _blend(seq_a[i], seq_b[i], mask)
        if cell_h > 2:
            borders_y = (np.arange(H) % cell_h == 0)
            borders_x = (np.arange(W) % cell_w == 0)
            frame[borders_y, :] = (frame[borders_y, :].astype(np.float32) * 0.5).astype(np.uint8)
            frame[:, borders_x] = (frame[:, borders_x].astype(np.float32) * 0.5).astype(np.uint8)
        frames.append(frame)
    return frames


# ═══════════════════════════════════════════════════════════════
# Transition 49: Smoke Reveal
# Semi-transparent smoke drifts left-to-right revealing B through it.
# ═══════════════════════════════════════════════════════════════

def smoke_reveal(seq_a: list, seq_b: list) -> list:
    H, W = seq_a[0].shape[:2]
    n = len(seq_a)
    rng = np.random.RandomState(49)
    phases = rng.uniform(0, 2 * np.pi, (4, 2)).astype(np.float32)
    scales = [80.0, 160.0, 320.0, 640.0]
    y_arr = np.arange(H, dtype=np.float32)[:, np.newaxis]
    x_arr = np.arange(W, dtype=np.float32)[np.newaxis, :]

    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        noise = np.zeros((H, W), dtype=np.float32)
        for k in range(4):
            amp = 1.0 / (k + 1)
            noise += amp * (np.sin(x_arr / scales[k] + phases[k, 0] + t * 3.0 * (k + 1)) *
                            np.sin(y_arr / scales[k] + phases[k, 1] + t * 1.5))
        noise = (noise - noise.min()) / max(noise.max() - noise.min(), 1e-6)
        mask = (noise * 2.5 * t + max(0.0, (t - 0.6) / 0.4) * 2.0).clip(0, 1)
        smoke_vis = ((noise > 0.3) & (noise < 0.65) & (mask < 0.9)).astype(np.float32) * 0.12 * (1 - t)
        base = _blend(seq_a[i], seq_b[i], mask)
        frame = (base.astype(np.float32) + smoke_vis[:, :, np.newaxis] * 180).clip(0, 255).astype(np.uint8)
        frames.append(frame)
    return frames


# ─────────────────────────────────────────────────────────────
# Ordered list — index matches transition slot in the video
# ─────────────────────────────────────────────────────────────

TRANSITIONS = [
    pixel_sort_luminosity,   # 0
    polygon_burst,           # 1
    datamosh_blocks,         # 2
    color_threshold_wipe,    # 3
    scanline_glitch,         # 4
    channel_ripple,          # 5
    pixel_rain,              # 6
    flip_grid,               # 7
    bitplane_reveal,         # 8
    swarm_dissolve,          # 9
    liquid_drip,             # 10
    ripple_pool,             # 11
    mercury_blobs,           # 12
    wave_scroll,             # 13
    ink_diffusion,           # 14
    diagonal_shatter,        # 15
    venetian_blinds,         # 16
    spiral_cut,              # 17
    hexagonal_tiles,         # 18
    cross_zoom_slice,        # 19
    static_tuning,           # 20
    corruption_spread,       # 21
    interlace_tear,          # 22
    vhs_tracking,            # 23
    binary_rain,             # 24
    shadow_peel,             # 25
    light_trace_edges,       # 26
    spotlight_sweep,         # 27
    negative_flash,          # 28
    ember_glow,              # 29
    pixelate_transition,     # 30
    tile_shuffle,            # 31
    mosaic_grow,             # 32
    brick_wall_collapse,     # 33
    jigsaw_assemble,         # 34
    zoom_blur_through,       # 35
    barrel_distort_wipe,     # 36
    twist_vortex,            # 37
    shockwave_ring,          # 38
    page_curl,               # 39
    dust_scatter,            # 40
    convergence_points,      # 41
    firework_burst,          # 42
    pixel_magnet,            # 43
    constellation_link,      # 44
    frost_crystallize,       # 45
    vine_growth,             # 46
    terrain_morph,           # 47
    cell_division,           # 48
    smoke_reveal,            # 49
]


def _ensure_completion(frames: list, seq_b: list, n_blend: int = 5):
    """
    Safety net: blend the last n_blend frames toward 100% clip B.
    Guarantees no remnants of clip A at the end of any transition.
    """
    total = len(frames)
    for j in range(n_blend):
        idx = total - n_blend + j
        if idx < 0:
            continue
        alpha = (j + 1) / n_blend  # 0.2, 0.4, 0.6, 0.8, 1.0
        f = frames[idx].astype(np.float32)
        b = seq_b[idx].astype(np.float32)
        frames[idx] = (f * (1 - alpha) + b * alpha).clip(0, 255).astype(np.uint8)


def _cross_dissolve(seq_a: list, seq_b: list) -> list:
    """Safe fallback: linear cross-dissolve between live sequences."""
    n = len(seq_a)
    frames = []
    for i in range(n):
        t = i / max(n - 1, 1)
        frame = (seq_a[i].astype(np.float32) * (1 - t) + seq_b[i].astype(np.float32) * t).clip(0, 255).astype(np.uint8)
        frames.append(frame)
    return frames


def build_all_transitions(clip_paths: list) -> list:
    """
    For each consecutive pair of clips, render one transition video.
    Both clips play during the transition (live sequences, not static frames).
    Falls back to cross-dissolve if a transition crashes.
    """
    print(f"  Extracting boundary sequences for {len(clip_paths)} clips...")
    boundary = []
    for path in clip_paths:
        first_seq, last_seq = load_boundary_sequences(path)
        boundary.append((first_seq, last_seq))

    transition_paths = []
    for idx in range(len(clip_paths) - 1):
        fn       = TRANSITIONS[idx % len(TRANSITIONS)]
        seq_a    = boundary[idx][1]        # last N frames of clip idx
        seq_b    = boundary[idx + 1][0]    # first N frames of clip idx+1
        out_path = TRANSITIONS_DIR / f"trans_{idx:03d}.mp4"

        if out_path.exists() and out_path.stat().st_size > 0:
            print(f"  Transition {idx} already rendered: {out_path.name}")
            transition_paths.append(out_path)
            continue

        if out_path.exists():
            out_path.unlink()

        print(f"  Rendering transition {idx}: {fn.__name__}...")
        try:
            frames = fn(seq_a, seq_b)
            _ensure_completion(frames, seq_b)
            render_transition(frames, out_path)
        except Exception as e:
            print(f"  WARNING: {fn.__name__} failed ({e}), retrying with cross-dissolve")
            if out_path.exists():
                out_path.unlink()
            frames = _cross_dissolve(seq_a, seq_b)
            render_transition(frames, out_path)

        transition_paths.append(out_path)

    return transition_paths
