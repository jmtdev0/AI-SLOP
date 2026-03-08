"""
Psychedelic Dream — Normalización de clips a 1920x1080 30fps
"""

from pathlib import Path
from config import (
    FFMPEG, WIDTH, HEIGHT, FPS,
    RAW_KAIRI, RAW_PEXELS, RAW_YOUTUBE, NORM_DIR,
)
from utils import run


def _normalize_clip(src: Path, dst: Path):
    """Normaliza un clip: scale+pad a 1920x1080, 30fps, sin audio."""
    vf = (
        f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2:black,"
        f"fps={FPS},"
        f"setsar=1"
    )
    run([
        FFMPEG, "-y",
        "-i", str(src),
        "-vf", vf,
        "-an",
        "-c:v", "h264_nvenc",
        "-preset", "p7",
        "-rc", "constqp", "-qp", "0",
        "-pix_fmt", "yuv420p",
        str(dst),
    ], desc=f"Normalizando: {src.name}")


def normalize_all_clips():
    """Normaliza todos los clips de las 3 fuentes."""
    sources = []

    # Kairi clips (ya están normalizados a 1080p pero a 24fps, renormalizar a 30fps)
    for f in sorted(RAW_KAIRI.glob("*.mp4")):
        sources.append((f, NORM_DIR / f"kairi_{f.name}"))

    # Pexels clips
    for f in sorted(RAW_PEXELS.glob("*.mp4")):
        sources.append((f, NORM_DIR / f"{f.stem}_norm.mp4"))

    # YouTube clips
    for f in sorted(RAW_YOUTUBE.glob("*.mp4")):
        sources.append((f, NORM_DIR / f"{f.stem}_norm.mp4"))

    normalized = 0
    for src, dst in sources:
        if dst.exists():
            print(f"  Ya normalizado: {dst.name}")
            continue
        _normalize_clip(src, dst)
        normalized += 1

    total = len(sources)
    print(f"  Normalización completada: {normalized} nuevos, {total} total")
    return total
