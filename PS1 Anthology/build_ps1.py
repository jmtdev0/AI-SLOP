"""
PS1 Anthology — Main build script.

Usage:
    cd "PS1 Anthology"
    python build_ps1.py

Set PROTOTYPE_MODE = True in config.py for a quick 10-transition test (~1:20).
Set PROTOTYPE_MODE = False for the full 50-clip version.
"""

import time
from config import PROTOTYPE_MODE, OUTPUT_FILE
from utils import ensure_dirs
from downloader import download_music, download_game_clips
from normalizer import normalize_all_clips
from transitions import build_all_transitions
from assembler import (
    collect_clip_paths,
    extract_video_segments,
    build_game_audio,
    assemble_video,
    final_encode,
)


def main():
    t_start = time.time()
    mode = "PROTOTYPE" if PROTOTYPE_MODE else "FULL"
    print(f"\n{'#'*60}")
    print(f"  PS1 Anthology — {mode} mode")
    print(f"{'#'*60}\n")

    # 1. Directories
    print("[1/9] Creating directories...")
    ensure_dirs()

    # 2. Music
    print("\n[2/9] Downloading music segment...")
    music_path = download_music()

    # 3. Game clips
    print("\n[3/9] Downloading PS1 gameplay clips...")
    download_game_clips()

    # 4. Normalize
    print("\n[4/9] Normalizing clips to 1920x1080 @ 30fps...")
    normalize_all_clips()

    # 5. Collect ordered clip list
    print("\n[5/9] Collecting clip order...")
    clip_paths = collect_clip_paths()
    n_clips       = len(clip_paths)
    n_transitions = n_clips - 1
    print(f"  {n_clips} clips → {n_transitions} transitions")

    # 6. Render transitions
    print(f"\n[6/9] Rendering {n_transitions} transitions (Python/numpy/PIL)...")
    trans_paths = build_all_transitions(clip_paths)

    # 7. Extract video-only segments
    print("\n[7/9] Extracting video-only segments...")
    seg_paths = extract_video_segments(clip_paths)

    # 8. Build game audio track
    print("\n[8/9] Building game audio track...")
    game_audio = build_game_audio(clip_paths, n_transitions)

    # 9. Assemble video, then final encode
    print("\n[9/9] Assembling and encoding final video...")
    video_no_audio = assemble_video(seg_paths, trans_paths)
    output = final_encode(video_no_audio, game_audio, music_path)

    elapsed = time.time() - t_start
    print(f"\n{'='*60}")
    print(f"  DONE in {elapsed/60:.1f} min")
    print(f"  Output: {output}")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    main()
