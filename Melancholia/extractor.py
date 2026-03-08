"""Source extraction helpers for Melancholia."""

import json
import subprocess
from pathlib import Path

from config import AUDIO_CLIP, EXTRACTED_DIR, EXTRACTION_MANIFEST, FFMPEG, FFPROBE, FILM_FILE, FPS, SONG_FILE
from utils import probe_duration, run, write_json


def _has_audio_stream(path: Path) -> bool:
    """Return True if the media file contains at least one audio stream."""
    result = subprocess.run(
        [
            FFPROBE,
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_streams",
            "-select_streams",
            "a",
            str(path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    info = json.loads(result.stdout or "{}")
    return bool(info.get("streams"))


def extract_audio_clip(duration_s: float) -> Path:
    """Extract the target song audio for the requested render duration."""
    run(
        [
            FFMPEG,
            "-y",
            "-ss",
            "0",
            "-t",
            f"{duration_s:.3f}",
            "-i",
            str(SONG_FILE),
            "-vn",
            "-c:a",
            "aac",
            "-b:a",
            "256k",
            str(AUDIO_CLIP),
        ],
        "Extract song audio",
    )
    return AUDIO_CLIP


def extract_source_clips(plan: dict) -> None:
    """Extract every clip referenced by the plan."""
    if EXTRACTION_MANIFEST.exists():
        manifest = json.loads(EXTRACTION_MANIFEST.read_text(encoding="utf-8"))
    else:
        manifest = {}

    for clip in plan["clips"]:
        target = EXTRACTED_DIR / f"{clip['clip_id']}.mp4"
        needs_audio = clip["role"].startswith("center")
        signature = {
            "source_start_s": round(float(clip["source_start_s"]), 3),
            "source_end_s": round(float(clip["source_end_s"]), 3),
            "source_duration_s": round(float(clip["source_duration_s"]), 3),
            "needs_audio": needs_audio,
        }
        if target.exists() and target.stat().st_size > 0:
            audio_ok = (not needs_audio) or _has_audio_stream(target)
            duration_ok = abs(probe_duration(target) - clip["source_duration_s"]) < 0.25
            manifest_ok = manifest.get(target.name) == signature
            if audio_ok and duration_ok and manifest_ok:
                print(f"  Reusing extracted clip: {target.name}")
                continue
        run(
            [
                FFMPEG,
                "-y",
                "-ss",
                f"{clip['source_start_s']:.3f}",
                "-i",
                str(FILM_FILE),
                "-t",
                f"{clip['source_duration_s']:.3f}",
                "-vf",
                f"fps={FPS}",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "18",
                *( [] if needs_audio else ["-an"] ),
                *( ["-c:a", "aac", "-b:a", "128k"] if needs_audio else [] ),
                "-pix_fmt",
                "yuv420p",
                str(target),
            ],
            f"Extract {clip['clip_id']}",
        )
        manifest[target.name] = signature

    write_json(EXTRACTION_MANIFEST, manifest)


def clip_path(clip_id: str) -> Path:
    """Return the extracted clip path for a clip identifier."""
    return EXTRACTED_DIR / f"{clip_id}.mp4"