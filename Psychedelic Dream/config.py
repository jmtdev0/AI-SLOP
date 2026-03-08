"""
Psychedelic Dream — Configuración central
"""

from pathlib import Path

# ─── Herramientas ────────────────────────────────────────────────
FFMPEG = r"E:\Software\ffmpeg\bin\ffmpeg.exe"
FFPROBE = r"E:\Software\ffmpeg\bin\ffprobe.exe"
FFMPEG_DIR = r"E:\Software\ffmpeg\bin"
YTDLP = r"E:\Software\yt-dlp.exe"
NODE_PATH = r"E:/Software/Node/node.exe"

# ─── Directorios ─────────────────────────────────────────────────
BASE_DIR = Path(r"E:\Vídeos\Actual\Actual Coding\AI SLOP\Psychedelic Dream")
MUSIC_DIR = BASE_DIR / "music"
RAW_DIR = BASE_DIR / "raw_clips"
RAW_KAIRI = RAW_DIR / "kairi"
RAW_PEXELS = RAW_DIR / "pexels"
RAW_YOUTUBE = RAW_DIR / "youtube"
NORM_DIR = BASE_DIR / "normalized"
SEGMENTS_DIR = BASE_DIR / "segments"
TEMP_DIR = BASE_DIR / "temp"
OUTPUT_DIR = BASE_DIR / "output"

ALL_DIRS = [
    MUSIC_DIR, RAW_KAIRI, RAW_PEXELS, RAW_YOUTUBE,
    NORM_DIR, SEGMENTS_DIR, TEMP_DIR, OUTPUT_DIR,
]

# ─── Fuente de clips Kairi ───────────────────────────────────────
KAIRI_NORM_DIR = Path(r"E:\Vídeos\Actual\Actual Coding\Noble tarea Kairi\normalized")

# ─── Música ──────────────────────────────────────────────────────
MUSIC_URL = "https://www.youtube.com/watch?v=yeeEUvYBWLE"
MUSIC_FILE = MUSIC_DIR / "psychedelic_music.mp3"

# ─── Pexels API ──────────────────────────────────────────────────
PEXELS_API_KEY = "6iEg4hLkoQNotj3kTr5RIR5QWTXQlrFVj7hWQ5hIjCn5mNaqIPu0smkf"

# ─── Conceptos y queries de búsqueda ─────────────────────────────
CONCEPTS = {
    "jellyfish": {
        "pexels_queries": ["jellyfish", "deep ocean", "bioluminescence"],
        "youtube_query": "jellyfish aquarium dark background footage",
    },
    "space": {
        "pexels_queries": ["nebula", "galaxy", "outer space"],
        "youtube_query": "nebula galaxy space 4k",
    },
    "kaleidoscope": {
        "pexels_queries": ["kaleidoscope", "fractal", "abstract eye"],
        "youtube_query": "kaleidoscope fractal visuals",
    },
    "clocks": {
        "pexels_queries": ["clock timelapse", "hourglass"],
        "youtube_query": "clock timelapse hourglass",
    },
    "fire": {
        "pexels_queries": ["fire flames", "lava", "campfire"],
        "youtube_query": "fire flames lava 4k",
    },
}

# ─── Poesía multilingüe ─────────────────────────────────────────
POEMS = [
    # Español
    "El tiempo se disuelve en espirales",
    "Soy el eco de un sueño olvidado",
    "Las estrellas sangran luz antigua",
    "Navego entre fragmentos de realidad",
    "El silencio tiene forma de laberinto",
    # Inglés
    "We are the dreamers of dreams",
    "Reality melts like clockwork",
    "The universe breathes in color",
    "Time is a spiral, not a line",
    "Consciousness expands beyond the veil",
    # Japonés
    "夢の中で時間が溶ける",
    "星が色を呼吸する",
    "現実は幻想の鏡",
    "意識は宇宙の波",
    "光と闇の間で踊る",
    # Latín
    "Tempus fugit in aeternum",
    "Per aspera ad astra",
    "Omnia mutantur, nihil interit",
    "In somnis veritas latet",
    "Lux in tenebris lucet",
]

# ─── Fuentes para subtítulos ─────────────────────────────────────
FONTS_LATIN = ["Times New Roman"]
FONT_JAPANESE = "Yu Mincho"

# ─── Parámetros de video ─────────────────────────────────────────
WIDTH = 1920
HEIGHT = 1080
FPS = 30

# ─── KH1 intro style — golden amber tones (BGR hex for ASS) ──────
TEXT_COLOR_PRIMARY = "&H0040B0D8"      # Warm gold (RGB 216, 176, 64)
TEXT_OUTLINE_COLOR = "&H00102030"       # Dark brown outline

# ─── Transiciones xfade disponibles ──────────────────────────────
XFADE_TRANSITIONS = [
    "fade", "dissolve", "pixelize", "radial", "hblur",
    "wipetl", "wipetr", "wipebl", "wipebr",
    "slideup", "slidedown", "slideleft", "slideright",
]

# ─── Salida final ────────────────────────────────────────────────
OUTPUT_FILE = OUTPUT_DIR / "Psychedelic_Dream.mp4"
