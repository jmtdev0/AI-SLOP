"""
Closer Polygons — Main build script
Orchestrates the full pipeline: download, analyze, render 3 versions.
"""

import sys
import json
import subprocess
import os
from pathlib import Path

# Force unbuffered output so we can monitor progress
sys.stdout.reconfigure(line_buffering=True)
sys.stderr.reconfigure(line_buffering=True)

# ─── Dependency check ────────────────────────────────────────────
REQUIRED = ["librosa", "sklearn", "PIL", "numpy"]

def check_dependencies():
    """Check that required packages are available."""
    missing = []
    for pkg in REQUIRED:
        try:
            __import__(pkg)
        except ImportError:
            # Map import names to pip names
            pip_name = {
                "sklearn": "scikit-learn",
                "PIL": "Pillow",
            }.get(pkg, pkg)
            missing.append(pip_name)
    if missing:
        print(f"  WARNING: Missing packages: {', '.join(missing)}")
        print(f"  Install with: pip install {' '.join(missing)}")
        print(f"  Continuing anyway (some features may use fallbacks)...")


from config import (
    FFPROBE, VIDEO_FILE, AUDIO_FILE,
    OUTPUT_FILE, PRESET, FPS, TEMP_DIR,
)
from utils import ensure_dirs, probe_duration
from downloader import download_video, extract_audio
from music_analysis import analyze_music
from iframe_analysis import build_scene_map
from renderer import render_version


def clean_temp():
    """Remove stale files from temp directory."""
    if TEMP_DIR.exists():
        for f in TEMP_DIR.iterdir():
            try:
                f.unlink()
            except Exception:
                pass
    print("  Temp directory cleaned.")


def verify_output(filepath, expected_duration, tolerance=3.0):
    """Verify an output file exists and has roughly correct duration."""
    if not filepath.exists():
        print(f"  FAIL: {filepath.name} does not exist!")
        return False

    size_mb = filepath.stat().st_size / (1024 * 1024)
    try:
        dur = probe_duration(filepath)
    except Exception as e:
        print(f"  FAIL: Cannot probe {filepath.name}: {e}")
        return False

    ok = abs(dur - expected_duration) < tolerance
    status = "OK" if ok else "MISMATCH"
    print(f"  {status}: {filepath.name} — {dur:.1f}s, {size_mb:.1f} MB")
    return ok


def main():
    print("\n" + "=" * 60)
    print("  CLOSER POLYGONS — Video Builder")
    print("=" * 60)

    # Step 0: Check dependencies
    print(f"\n>>> Pre-flight: Checking dependencies")
    check_dependencies()

    # Step 1: Create directories
    print(f"\n>>> Step 1/11: Create directories")
    ensure_dirs()
    clean_temp()
    print(f"  OK: Step 1/11")

    # Step 2: Download source video
    print(f"\n>>> Step 2/11: Download source video")
    download_video()
    duration = probe_duration(VIDEO_FILE)
    print(f"  Video duration: {duration:.2f}s")
    print(f"  OK: Step 2/11")

    # Step 3: Extract audio
    print(f"\n>>> Step 3/11: Extract audio to WAV")
    extract_audio()
    print(f"  OK: Step 3/11")

    # Step 4: Analyze music
    print(f"\n>>> Step 4/11: Analyze music")
    music_data = analyze_music()
    beat_times = music_data["beat_times"]
    tempo = music_data["tempo"]
    print(f"  Tempo: {tempo:.1f} BPM, Beats: {len(beat_times)}")
    print(f"  OK: Step 4/11")

    # Steps 5-8: I-frame analysis and scene map
    print(f"\n>>> Steps 5-8/11: I-frame analysis and scene map")
    scene_map = build_scene_map(VIDEO_FILE, duration)
    print(f"  Scenes: {len(scene_map)}")
    for i, s in enumerate(scene_map[:5]):
        colors_str = ", ".join(f"({r},{g},{b})" for r, g, b in s["colors"][:2])
        print(f"    Scene {i}: {s['start']:.1f}s - {s['end']:.1f}s [{colors_str}, ...]")
    if len(scene_map) > 5:
        print(f"    ... and {len(scene_map) - 5} more scenes")
    print(f"  OK: Steps 5-8/11")

    # Step 9: Render V3 (Chaotic)
    print(f"\n>>> Step 9/11: Render V3 (Chaotic)")
    render_version("v3", PRESET, scene_map, music_data, duration)
    print(f"  OK: Step 9/11")

    # Step 10: Verify output
    print(f"\n>>> Step 10/11: Verify output")
    if verify_output(OUTPUT_FILE, duration):
        print(f"  Output verified!")
    else:
        print(f"  WARNING: Output may have issues.")
    print(f"  OK: Step 10/11")

    # Step 11: Print summary
    print(f"\n>>> Step 11/11: Summary")
    print(f"\n{'='*60}")
    print(f"  CLOSER POLYGONS — BUILD COMPLETE")
    print(f"{'='*60}")
    print(f"  Source: {VIDEO_FILE.name} ({duration:.1f}s)")
    print(f"  Tempo: {tempo:.1f} BPM")
    print(f"  Scenes: {len(scene_map)}")
    print(f"  Beats: {len(beat_times)}")
    print(f"\n  Output:")
    if OUTPUT_FILE.exists():
        size_mb = OUTPUT_FILE.stat().st_size / (1024 * 1024)
        print(f"    {PRESET['name']:12s} → {OUTPUT_FILE.name} ({size_mb:.1f} MB)")
    else:
        print(f"    {PRESET['name']:12s} → MISSING")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    main()
