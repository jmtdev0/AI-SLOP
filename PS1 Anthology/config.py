"""
PS1 Anthology — Configuration
"""

from pathlib import Path

# ─────────────────────────────────────────────────────────────
# Tool paths
# ─────────────────────────────────────────────────────────────
FFMPEG_DIR  = r"E:\Software\ffmpeg\bin"
FFMPEG      = str(Path(FFMPEG_DIR) / "ffmpeg.exe")
FFPROBE     = str(Path(FFMPEG_DIR) / "ffprobe.exe")
YTDLP       = r"E:\Software\yt-dlp.exe"
NODE_PATH   = r"E:/Software/Node/node.exe"

# ─────────────────────────────────────────────────────────────
# Video format
# ─────────────────────────────────────────────────────────────
WIDTH  = 1920
HEIGHT = 1080
FPS    = 30

# ─────────────────────────────────────────────────────────────
# Clip & transition timing
# ─────────────────────────────────────────────────────────────
CLIP_DURATION_MIN   = 5.0   # seconds
CLIP_DURATION_MAX   = 8.0   # seconds
TRANSITION_DURATION = 1.5   # seconds
TRANSITION_FRAMES   = int(TRANSITION_DURATION * FPS)  # 45 frames

# ─────────────────────────────────────────────────────────────
# Prototype vs full video
# ─────────────────────────────────────────────────────────────
PROTOTYPE_MODE = False   # Set False to render the full 50-clip version

# ─────────────────────────────────────────────────────────────
# Music
# ─────────────────────────────────────────────────────────────
MUSIC_URL             = "https://www.youtube.com/watch?v=AcGRZqshsSU"
MUSIC_SEGMENT_SECONDS = 600  # 10 minutes

# ─────────────────────────────────────────────────────────────
# Games list
# clips_proto: clips used in the 10-transition prototype
# clips_full:  clips used in the final 50-clip video
# ─────────────────────────────────────────────────────────────
GAMES = [
    {
        "name":        "Final Fantasy VII",
        "search":      "Final Fantasy VII PS1 longplay",
        "slug":        "ff7",
        "clips_proto": 2,
        "clips_full":  5,
    },
    {
        "name":        "Spyro the Dragon",
        "search":      "Spyro the Dragon PS1 longplay",
        "slug":        "spyro",
        "clips_proto": 2,
        "clips_full":  5,
    },
    {
        "name":        "Tarzan",
        "search":      "Tarzan PS1 longplay",
        "slug":        "tarzan",
        "clips_proto": 1,
        "clips_full":  4,
    },
    {
        "name":        "Toy Story",
        "search":      "Toy Story PS1 longplay",
        "slug":        "toystory",
        "clips_proto": 1,
        "clips_full":  4,
    },
    {
        "name":        "Digimon World",
        "search":      "Digimon World PS1 longplay",
        "slug":        "digimon",
        "clips_proto": 1,
        "clips_full":  4,
    },
    {
        "name":        "Harry Potter",
        "search":      "Harry Potter Philosopher Stone PS1 longplay",
        "slug":        "hp",
        "clips_proto": 1,
        "clips_full":  4,
    },
    {
        "name":        "Kula World",
        "search":      "Kula World PS1 longplay",
        "slug":        "kula",
        "clips_proto": 1,
        "clips_full":  4,
    },
    {
        "name":        "Dragon Ball GT Final Bout",
        "search":      "Dragon Ball GT Final Bout PS1 longplay",
        "slug":        "dbgt",
        "clips_proto": 1,
        "clips_full":  4,
    },
    {
        "name":        "Crash Bash",
        "search":      "Crash Bash PS1 longplay",
        "slug":        "crashbash",
        "clips_proto": 1,
        "clips_full":  4,
    },
    {
        "name":        "The Smurfs",
        "search":      "The Smurfs PS1 longplay",
        "slug":        "smurfs",
        "clips_proto": 1,
        "clips_full":  4,
    },
    {
        "name":        "Rugrats: Search For Reptar",
        "search":      "Rugrats Search For Reptar PS1 longplay",
        "slug":        "rugrats",
        "clips_proto": 1,
        "clips_full":  4,
    },
    {
        "name":        "Muppet RaceMania",
        "search":      "Muppet RaceMania PS1 longplay",
        "slug":        "muppet",
        "clips_proto": 1,
        "clips_full":  4,
    },
]

# ─────────────────────────────────────────────────────────────
# Directories
# ─────────────────────────────────────────────────────────────
BASE_DIR         = Path(__file__).parent
MUSIC_DIR        = BASE_DIR / "music"
RAW_DIR          = BASE_DIR / "raw_clips"
NORM_DIR         = BASE_DIR / "normalized"
SEGMENTS_DIR     = BASE_DIR / "segments"
TRANSITIONS_DIR  = BASE_DIR / "transitions_out"
TEMP_DIR         = BASE_DIR / "temp"
OUTPUT_DIR       = BASE_DIR / "output"

ALL_DIRS = [
    MUSIC_DIR, RAW_DIR, NORM_DIR,
    SEGMENTS_DIR, TRANSITIONS_DIR, TEMP_DIR, OUTPUT_DIR,
]

if PROTOTYPE_MODE:
    OUTPUT_FILE = OUTPUT_DIR / "PS1_Anthology_proto_v1.mp4"
else:
    OUTPUT_FILE = OUTPUT_DIR / "PS1_Anthology_v1.mp4"
