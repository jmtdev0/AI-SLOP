"""
PS1 Anthology — Normalize all raw clips to 1920x1080 @ 30fps (video + audio).

Auto-detects and crops embedded black bars, then applies blurred background
fill for clips that don't natively fill 16:9.
"""

from pathlib import Path
import subprocess, json, re

from config import FFMPEG, FFPROBE, WIDTH, HEIGHT, FPS, RAW_DIR, NORM_DIR
from utils import run


def _probe_dimensions(src: Path) -> tuple:
    """Return (width, height) of the video stream."""
    r = subprocess.run(
        [FFPROBE, "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "json", str(src)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    info = json.loads(r.stdout)
    s = info["streams"][0]
    return int(s["width"]), int(s["height"])


def _detect_crop(src: Path) -> tuple:
    """
    Run cropdetect on the first 60 frames to find embedded black bars.
    Returns (crop_w, crop_h, crop_x, crop_y) of the content area.
    Falls back to full frame if detection fails.
    """
    w_orig, h_orig = _probe_dimensions(src)
    r = subprocess.run(
        [FFMPEG, "-i", str(src), "-vframes", "60",
         "-vf", "cropdetect=24:2:0", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    # Find all crop= values and take the most common one
    crops = re.findall(r'crop=(\d+):(\d+):(\d+):(\d+)', r.stderr)
    if not crops:
        return w_orig, h_orig, 0, 0

    # Use the last detected crop (most stable)
    cw, ch, cx, cy = [int(x) for x in crops[-1]]
    # Sanity check: content should be at least 50% of original
    if cw < w_orig * 0.5 or ch < h_orig * 0.5:
        return w_orig, h_orig, 0, 0
    return cw, ch, cx, cy


def _needs_blur_bg(w: int, h: int) -> bool:
    """Check if dimensions need blurred background (not 16:9)."""
    return abs(w / h - 16 / 9) > 0.05


def _normalize_clip(src: Path, dst: Path):
    """
    Normalize a clip to 1920x1080 @ 30fps with lossless h264_nvenc + AAC audio.
    1. Detect and crop embedded black bars
    2. Apply blurred background fill if content isn't 16:9
    """
    w_orig, h_orig = _probe_dimensions(src)
    crop_w, crop_h, crop_x, crop_y = _detect_crop(src)

    has_bars = (crop_w < w_orig - 10) or (crop_h < h_orig - 10)
    content_w = crop_w if has_bars else w_orig
    content_h = crop_h if has_bars else h_orig

    if not has_bars and not _needs_blur_bg(content_w, content_h):
        # Native 16:9 with no embedded bars — simple scale
        vf = f"scale={WIDTH}:{HEIGHT},fps={FPS},setsar=1"
        run([
            FFMPEG, "-y",
            "-i", str(src),
            "-vf", vf,
            "-c:v", "h264_nvenc",
            "-preset", "p7",
            "-rc", "constqp", "-qp", "0",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k",
            "-ac", "2", "-ar", "44100",
            str(dst),
        ], desc=f"Normalizing (16:9 native): {src.name}")
    else:
        # Need blur background — optionally crop embedded bars first
        crop_filter = f"crop={crop_w}:{crop_h}:{crop_x}:{crop_y}," if has_bars else ""
        tag = "crop+blur" if has_bars else "blur bg"

        fc = (
            f"[0:v]{crop_filter}split=2[raw1][raw2];"
            f"[raw1]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
            f"crop={WIDTH}:{HEIGHT},gblur=sigma=40[bg];"
            f"[raw2]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2,"
            f"fps={FPS},setsar=1"
        )
        run([
            FFMPEG, "-y",
            "-i", str(src),
            "-filter_complex", fc,
            "-c:v", "h264_nvenc",
            "-preset", "p7",
            "-rc", "constqp", "-qp", "0",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k",
            "-ac", "2", "-ar", "44100",
            str(dst),
        ], desc=f"Normalizing ({tag}): {src.name}")


def normalize_all_clips():
    """Normalize every .mp4 in raw_clips/ into normalized/."""
    sources = sorted(RAW_DIR.glob("*.mp4"))
    if not sources:
        raise FileNotFoundError(f"No raw clips found in {RAW_DIR}")

    normalized = 0
    for src in sources:
        dst = NORM_DIR / src.name
        if dst.exists():
            print(f"  Already normalized: {dst.name}")
            continue
        _normalize_clip(src, dst)
        normalized += 1

    total = len(sources)
    print(f"  Normalization complete: {normalized} new, {total} total")
    return total
