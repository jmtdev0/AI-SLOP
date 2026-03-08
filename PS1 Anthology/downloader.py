"""
PS1 Anthology — Downloads: music segment + PS1 gameplay clips via yt-dlp
"""

import json
import random
import time
import subprocess
from pathlib import Path

from config import (
    FFMPEG, FFMPEG_DIR, YTDLP, NODE_PATH,
    MUSIC_URL, MUSIC_SEGMENT_SECONDS,
    MUSIC_DIR, RAW_DIR, BASE_DIR,
    GAMES, PROTOTYPE_MODE,
    CLIP_DURATION_MIN, CLIP_DURATION_MAX,
)
from utils import run

SOURCES_FILE = BASE_DIR / "sources.json"


def _load_sources() -> dict:
    if SOURCES_FILE.exists():
        return json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    return {"music": None, "clips": {}}


def _save_sources(data: dict):
    SOURCES_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


# ─────────────────────────────────────────────────────────────
# Music
# ─────────────────────────────────────────────────────────────

def _get_duration(url):
    """Return video duration in seconds via yt-dlp --print, or None on failure."""
    r = subprocess.run(
        [
            YTDLP,
            "--print", "%(duration)s",
            "--no-download",
            "--js-runtimes", f"node:{NODE_PATH}",
            url,
        ],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    try:
        return float(r.stdout.strip().split("\n")[0])
    except (ValueError, IndexError):
        return None


def download_music():
    """
    Download a random 10-minute section of the music URL using
    --downloader ffmpeg --downloader-args "ffmpeg_i:-ss X -to Y".
    Gets duration first, picks a random window, downloads only that section.
    """
    segment_path = MUSIC_DIR / "music_segment.mp3"
    if segment_path.exists():
        print(f"  Music segment already exists: {segment_path.name}")
        return segment_path

    print("  Getting music duration...")
    total_dur = _get_duration(MUSIC_URL)
    if total_dur and total_dur > MUSIC_SEGMENT_SECONDS + 120:
        start = random.uniform(60, total_dur - MUSIC_SEGMENT_SECONDS - 60)
    else:
        start = 60.0
    end = start + MUSIC_SEGMENT_SECONDS
    print(f"  Downloading music section {start:.0f}s–{end:.0f}s")

    run([
        YTDLP,
        "-f", "bestaudio[ext=m4a]/bestaudio/93/18/best",
        "--downloader", "ffmpeg",
        "--downloader-args", f"ffmpeg_i:-ss {start:.1f} -to {end:.1f}",
        "-x", "--audio-format", "mp3", "--audio-quality", "0",
        "--ffmpeg-location", FFMPEG_DIR,
        "--js-runtimes", f"node:{NODE_PATH}",
        "-o", str(segment_path),
        MUSIC_URL,
    ], desc="Downloading music section")

    sources = _load_sources()
    sources["music"] = {
        "url": MUSIC_URL,
        "start_sec": round(start, 1),
        "end_sec": round(end, 1),
    }
    _save_sources(sources)

    print(f"  Music segment ready: {segment_path.name}")
    return segment_path


# ─────────────────────────────────────────────────────────────
# Game clips
# ─────────────────────────────────────────────────────────────

def _get_video_info(search_query):
    """
    Search yt-dlp for the first result matching search_query.
    Returns (video_id, duration_seconds) or raises on failure.
    """
    r = subprocess.run(
        [
            YTDLP,
            "--default-search", "ytsearch1",
            "--print", "%(id)s %(duration)s",
            "--no-download",
            "--js-runtimes", f"node:{NODE_PATH}",
            search_query,
        ],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    line = r.stdout.strip().split("\n")[0]
    parts = line.split()
    if len(parts) < 2:
        raise ValueError(f"Unexpected yt-dlp output for query '{search_query}': {r.stdout!r}")
    video_id = parts[0]
    duration = float(parts[1])
    return video_id, duration


def _download_clip_section(video_id, start, end, dst_path):
    """
    Download a specific time window of a YouTube video using
    --downloader ffmpeg --downloader-args "ffmpeg_i:-ss X -to Y".
    Much faster than --download-sections for short clips from long videos.
    """
    url = f"https://www.youtube.com/watch?v={video_id}"
    run([
        YTDLP,
        "-f", "bestvideo[ext=mp4][height<=720]+bestaudio[ext=m4a]/bestvideo[height<=720]+bestaudio/best[height<=720]/best",
        "--downloader", "ffmpeg",
        "--downloader-args", f"ffmpeg_i:-ss {start:.1f} -to {end:.1f}",
        "--merge-output-format", "mp4",
        "--ffmpeg-location", FFMPEG_DIR,
        "--js-runtimes", f"node:{NODE_PATH}",
        "-o", str(dst_path),
        url,
    ], desc=f"Downloading {dst_path.name}")


def download_game_clips():
    """
    For each game, search for a PS1 longplay on YouTube and download
    random gameplay sections (one per clip slot).
    Random start is chosen between minute 2 and (end - 2 minutes).
    """
    downloaded = 0
    skipped    = 0

    for game in GAMES:
        n_clips = game["clips_proto"] if PROTOTYPE_MODE else game["clips_full"]
        slug    = game["slug"]

        # Check if all clips for this game already exist
        existing = list(RAW_DIR.glob(f"{slug}_*.mp4"))
        if len(existing) >= n_clips:
            print(f"  All {n_clips} clips for {game['name']} already exist.")
            skipped += n_clips
            continue

        print(f"\n  Searching longplay for: {game['name']}")
        try:
            video_id, total_dur = _get_video_info(game["search"])
            print(f"    Found video {video_id} ({total_dur:.0f}s = {total_dur/3600:.1f}h)")
        except Exception as e:
            print(f"  ERROR searching for {game['name']}: {e}")
            continue

        if total_dur < 300:
            print(f"  WARNING: video too short ({total_dur:.0f}s), skipping {game['name']}")
            continue

        safe_start_min = 120.0                     # skip first 2 min (intros/menus)
        safe_end_max   = total_dur - 120.0         # skip last 2 min

        for clip_idx in range(n_clips):
            dst = RAW_DIR / f"{slug}_{clip_idx:02d}.mp4"
            if dst.exists():
                print(f"  Already exists: {dst.name}")
                skipped += 1
                continue

            clip_len = random.uniform(CLIP_DURATION_MIN, CLIP_DURATION_MAX)
            max_start = safe_end_max - clip_len
            if max_start <= safe_start_min:
                print(f"  WARNING: no safe window for {game['name']}, using start")
                start = safe_start_min
            else:
                start = random.uniform(safe_start_min, max_start)
            end = start + clip_len

            try:
                _download_clip_section(video_id, start, end, dst)
                downloaded += 1
                sources = _load_sources()
                sources["clips"][dst.name] = {
                    "game": game["name"],
                    "video_id": video_id,
                    "url": f"https://www.youtube.com/watch?v={video_id}",
                    "start_sec": round(start, 1),
                    "end_sec": round(end, 1),
                    "search_query": game["search"],
                }
                _save_sources(sources)
                time.sleep(1)  # be polite
            except Exception as e:
                print(f"  ERROR downloading clip {dst.name}: {e}")
                if dst.exists():
                    dst.unlink()

    total = downloaded + skipped
    print(f"\n  Clips: {downloaded} downloaded, {skipped} skipped, {total} total")
    return total
