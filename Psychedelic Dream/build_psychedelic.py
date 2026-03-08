"""
Psychedelic Dream — Main build script
Orchestrates the full pipeline: download, normalize, analyze, effect, assemble.
"""

import sys
import json
import subprocess
from pathlib import Path

from config import FFPROBE, MUSIC_FILE, OUTPUT_FILE
from utils import ensure_dirs, probe_duration
from downloader import (
    download_music, download_kairi_clips,
    download_pexels_clips, download_youtube_clips,
)
from normalizer import normalize_all_clips
from music_analysis import analyze_music
from effects import get_random_combo
from text_overlay import generate_ass_subtitles
from assembler import (
    plan_segments, create_psychedelic_segments,
    assemble_with_transitions, apply_overlays_and_grading, final_mux,
)


def verify():
    """Verify the final video."""
    r = subprocess.run(
        [FFPROBE, "-v", "quiet", "-print_format", "json",
         "-show_format", "-show_streams", str(OUTPUT_FILE)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    info = json.loads(r.stdout)

    fmt = info["format"]
    duration = float(fmt["duration"])
    size_mb = int(fmt["size"]) / (1024 * 1024)

    print(f"\n{'='*60}")
    print(f"  FINAL VIDEO VERIFICATION")
    print(f"{'='*60}")
    print(f"  File:       {OUTPUT_FILE.name}")
    print(f"  Duration:   {duration:.2f}s ({duration/60:.1f} min)")
    print(f"  Size:       {size_mb:.1f} MB")

    for s in info.get("streams", []):
        if s["codec_type"] == "video":
            print(f"  Video:      {s['codec_name']} {s['width']}x{s['height']} "
                  f"{s.get('r_frame_rate', '?')} fps")
        elif s["codec_type"] == "audio":
            print(f"  Audio:      {s['codec_name']} {s.get('bit_rate', '?')} bps")

    print(f"{'='*60}")
    print(f"  Video generated successfully!")
    print(f"{'='*60}\n")


def main():
    print("\n" + "=" * 60)
    print("  PSYCHEDELIC DREAM — Video Builder")
    print("=" * 60)

    steps = [
        ("Step 1/13: Create directories", ensure_dirs),
    ]

    # Run step 1 first
    for label, func in steps:
        print(f"\n>>> {label}")
        func()
        print(f"  OK: {label}")

    # Step 2: Download music
    print(f"\n>>> Step 2/13: Download music")
    download_music()
    music_duration = probe_duration(MUSIC_FILE)
    print(f"  Music duration: {music_duration:.2f}s ({music_duration/60:.1f} min)")
    print(f"  OK: Step 2/13")

    # Steps 3-5: Downloads (sequential because of API rate limits)
    download_steps = [
        ("Step 3/13: Copy Kairi clips", download_kairi_clips),
        ("Step 4/13: Download Pexels clips", download_pexels_clips),
        ("Step 5/13: Download YouTube clips", download_youtube_clips),
    ]
    for label, func in download_steps:
        print(f"\n>>> {label}")
        try:
            func()
            print(f"  OK: {label}")
        except Exception as e:
            print(f"  WARNING: {label} — {e}")
            print(f"  Continuing with available clips...")

    # Step 6: Normalize
    print(f"\n>>> Step 6/13: Normalize all clips")
    normalize_all_clips()
    print(f"  OK: Step 6/13")

    # Step 7: Analyze music
    print(f"\n>>> Step 7/13: Analyze music")
    analysis = analyze_music()
    beat_times = analysis["beat_times"]
    tempo = analysis["tempo"]
    print(f"  Tempo: {tempo:.1f} BPM, Beats: {len(beat_times)}")
    print(f"  OK: Step 7/13")

    # Step 8: Plan segments
    print(f"\n>>> Step 8/13: Plan segments")
    segments = plan_segments(beat_times, music_duration)
    print(f"  OK: Step 8/13")

    # Step 9: Create psychedelic segments
    print(f"\n>>> Step 9/13: Create psychedelic segments")
    create_psychedelic_segments(segments)
    print(f"  OK: Step 9/13")

    # Step 10: Assemble with transitions
    print(f"\n>>> Step 10/13: Assemble with transitions")
    assemble_with_transitions()
    print(f"  OK: Step 10/13")

    # Step 11: Generate ASS subtitles
    print(f"\n>>> Step 11/13: Generate ASS subtitles")
    generate_ass_subtitles(beat_times, music_duration)
    print(f"  OK: Step 11/13")

    # Step 12: Apply overlays and grading
    print(f"\n>>> Step 12/13: Apply overlays and grading")
    apply_overlays_and_grading()
    print(f"  OK: Step 12/13")

    # Step 13: Final mux
    print(f"\n>>> Step 13/13: Final mux with music")
    final_mux(music_duration)
    print(f"  OK: Step 13/13")

    # Verification
    print(f"\n>>> Verification")
    verify()

    print("\n  Psychedelic Dream complete!")
    print(f"  Output: {OUTPUT_FILE}\n")


if __name__ == "__main__":
    main()
