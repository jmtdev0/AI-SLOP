"""Melancholia full-song builder configuration."""

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent

FFMPEG = Path("E:/Software/ffmpeg/bin/ffmpeg.exe")
FFPROBE = Path("E:/Software/ffmpeg/bin/ffprobe.exe")

FILM_FILE = Path("E:/V\u00eddeos/Torrent/Melancholia (2011)/Melancholia.720p.BrRip.x264.YIFY.mp4")
SONG_FILE = Path("C:/Users/jmart/Music/Varios/FIFTY GRAND - evening unfold.mp3")

WIDTH = 1920
HEIGHT = 1080
FPS = 30

CENTER_HEIGHT = 816
STRIP_HEIGHT = (HEIGHT - CENTER_HEIGHT) // 2

REGULAR_BLOCK_DURATION = 10.0
FINAL_IMPACT_DURATION = 10.0
FINAL_IMPACT_END = 7423.0

# The circle appears intermittently, not throughout the whole composition.
CIRCLE_LOCAL_START = 2.6
CIRCLE_LOCAL_END = 6.1

SOURCE_CLIP_DURATION = REGULAR_BLOCK_DURATION
CIRCLE_CLIP_DURATION = CIRCLE_LOCAL_END - CIRCLE_LOCAL_START

# Match the first central shot to the prototype's Kirsten Dunst introduction.
FIRST_CENTER_PROTOTYPE_START = 34.0

CIRCLE_DIAMETER = 520
CIRCLE_RADIUS = CIRCLE_DIAMETER // 2
CIRCLE_CENTER_X = WIDTH // 2
CIRCLE_CENTER_Y = HEIGHT // 2
CIRCLE_BORDER = 8
CIRCLE_COLOR_SMOOTHING = 0.08
CIRCLE_DRIFT_LEFT = 48

TOP_STRIP_CROP = 0.12
BOTTOM_STRIP_CROP = 0.88

STRIP_SAMPLE_COUNT = 4
STRIP_SEARCH_POSITIONS = 5
STRIP_SLOT_MARGIN = 0.6
STRIP_MIN_SCORE = 1.55
STRIP_REFINEMENT_SECONDS = 6.0
STRIP_DRIFT_PENALTY = 0.004
STRIP_CROP_CANDIDATES = [0.0, 0.08, 0.16, 0.26, 0.38, 0.5, 0.62, 0.74, 0.84, 0.92, 1.0]

SONG_AUDIO_GAIN = 1.0
CENTER_AUDIO_GAIN = 0.12
CENTER_AUDIO_CROSSFADE_DURATION = 1.4

SILENT_VIDEO = BASE_DIR / "temp" / "melancholia_full_song_silent_v2.mp4"
AUDIO_CLIP = BASE_DIR / "music" / "evening_unfold_full_song_v2.m4a"
CENTER_AUDIO_CLIP = BASE_DIR / "temp" / "melancholia_center_audio_full_v2.m4a"
PLAN_FILE = BASE_DIR / "temp" / "full_song_plan_v2.json"
STRIP_REPORT_FILE = BASE_DIR / "temp" / "strip_optimization_report_v2.json"
EXTRACTION_MANIFEST = BASE_DIR / "temp" / "extraction_manifest_v2.json"
OUTPUT_FILE = BASE_DIR / "output" / "Melancholia_evening_unfold_full_v2.mp4"

EXTRACTED_DIR = BASE_DIR / "extracted"
MUSIC_DIR = BASE_DIR / "music"
OUTPUT_DIR = BASE_DIR / "output"
TEMP_DIR = BASE_DIR / "temp"

ALL_DIRS = [
    EXTRACTED_DIR,
    MUSIC_DIR,
    OUTPUT_DIR,
    TEMP_DIR,
]