"""
Closer Polygons — Central configuration
"""

from pathlib import Path

# ─── Tools ───────────────────────────────────────────────────────
FFMPEG = r"E:\Software\ffmpeg\bin\ffmpeg.exe"
FFPROBE = r"E:\Software\ffmpeg\bin\ffprobe.exe"
FFMPEG_DIR = r"E:\Software\ffmpeg\bin"
YTDLP = r"E:\Software\yt-dlp.exe"
NODE_PATH = r"E:/Software/Node/node.exe"

# ─── Directories ─────────────────────────────────────────────────
BASE_DIR = Path(r"E:\Vídeos\Actual\Actual Coding\AI SLOP\Closer Polygons")
SOURCE_DIR = BASE_DIR / "source"
IFRAMES_DIR = BASE_DIR / "iframes"
TEMP_DIR = BASE_DIR / "temp"
OUTPUT_DIR = BASE_DIR / "output"

ALL_DIRS = [SOURCE_DIR, IFRAMES_DIR, TEMP_DIR, OUTPUT_DIR]

# ─── Source video ────────────────────────────────────────────────
VIDEO_URL = "https://www.youtube.com/watch?v=xA-cPrP8yEM"
VIDEO_FILE = SOURCE_DIR / "closer_source.mp4"
AUDIO_FILE = SOURCE_DIR / "closer_audio.wav"

# ─── Video parameters ───────────────────────────────────────────
WIDTH = 3840
HEIGHT = 2160
FPS = 60

# ─── Output files ───────────────────────────────────────────────
OUTPUT_FILE = OUTPUT_DIR / "Closer_Polygons_v3.mp4"

# ─── Version presets ─────────────────────────────────────────────
PRESET = {
    "name": "Chaotic",
    "polygons_per_scene": (4, 5),
    "base_size": (150, 400),
    "pulse_intensity": 0.70,
    "drift_speed": 0.04,                # ~4% of screen per second
    "entrance_duration": 0.2,
    "colors_used": 4,
    "position_bias": "random",
    "seed": 44,
}

# ─── I-frame analysis ───────────────────────────────────────────
IFRAME_THUMB_WIDTH = 480
IFRAME_THUMB_HEIGHT = 270
KMEANS_COLORS = 4
