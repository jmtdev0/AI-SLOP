"""
Closer Polygons — Download source video and extract audio
"""

from config import (
    FFMPEG, FFMPEG_DIR, YTDLP, NODE_PATH,
    VIDEO_URL, VIDEO_FILE, AUDIO_FILE,
)
from utils import run


def download_video():
    """Download the source video from YouTube at best quality."""
    if VIDEO_FILE.exists():
        print(f"  Video already exists: {VIDEO_FILE}")
        return
    run([
        YTDLP,
        "-f", "bestvideo+bestaudio",
        "--merge-output-format", "mp4",
        "--ffmpeg-location", FFMPEG_DIR,
        "--js-runtimes", f"node:{NODE_PATH}",
        "-o", str(VIDEO_FILE),
        VIDEO_URL,
    ], desc="Downloading INDI - Closer (4K)")


def extract_audio():
    """Extract audio to WAV for librosa analysis."""
    if AUDIO_FILE.exists():
        print(f"  Audio already exists: {AUDIO_FILE}")
        return
    run([
        FFMPEG, "-y",
        "-i", str(VIDEO_FILE),
        "-vn", "-acodec", "pcm_s16le",
        "-ar", "22050", "-ac", "1",
        str(AUDIO_FILE),
    ], desc="Extracting audio to WAV")
