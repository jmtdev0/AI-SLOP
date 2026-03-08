"""
PS1 Anthology — Assembly pipeline.

Steps:
  1. Collect normalized clips in playback order.
  2. Strip video-only segments (no audio) for the visual concat.
  3. Build game audio track: segment audio + silence for transitions.
  4. Interleave segments + rendered transitions via concat demuxer.
  5. Mix game audio (15%) with music segment (100%) via amix.
  6. Final encode: hevc_nvenc + fade in/out, mux audio.
"""

from pathlib import Path
import json
import random
import subprocess

from config import (
    FFMPEG, FFMPEG_DIR,
    WIDTH, HEIGHT, FPS,
    TRANSITION_DURATION, TRANSITION_FRAMES,
    NORM_DIR, SEGMENTS_DIR, TRANSITIONS_DIR, TEMP_DIR, OUTPUT_DIR, OUTPUT_FILE,
    GAMES, PROTOTYPE_MODE,
)
from utils import run, probe_duration


# ─────────────────────────────────────────────────────────────
# Step 1: collect clips in shuffled order (no same-game consecutive)
# ─────────────────────────────────────────────────────────────

def _slug_from_path(p: Path) -> str:
    """Extract game slug from a clip filename like 'ff7_02.mp4' -> 'ff7'."""
    return p.stem.rsplit("_", 1)[0]


def _shuffle_no_consecutive(clips: list, max_attempts: int = 1000) -> list:
    """
    Shuffle clips so that no two consecutive clips share the same game slug.
    Uses repeated random shuffling with backtracking.
    """
    for _ in range(max_attempts):
        shuffled = clips[:]
        random.shuffle(shuffled)
        ok = True
        for i in range(1, len(shuffled)):
            if _slug_from_path(shuffled[i]) == _slug_from_path(shuffled[i - 1]):
                ok = False
                break
        if ok:
            return shuffled

    # Fallback: greedy interleave by game
    from collections import deque
    buckets = {}
    for c in clips:
        slug = _slug_from_path(c)
        buckets.setdefault(slug, []).append(c)
    for v in buckets.values():
        random.shuffle(v)
    queues = sorted(buckets.values(), key=len, reverse=True)
    queues = deque([deque(q) for q in queues])

    result = []
    last_slug = None
    while queues:
        placed = False
        for _ in range(len(queues)):
            q = queues[0]
            slug = _slug_from_path(q[0])
            if slug != last_slug:
                result.append(q.popleft())
                last_slug = slug
                if not q:
                    queues.popleft()
                else:
                    queues.rotate(-1)
                placed = True
                break
            queues.rotate(-1)
        if not placed:
            # Unavoidable consecutive — just take whatever is left
            q = queues[0]
            result.append(q.popleft())
            last_slug = _slug_from_path(result[-1])
            if not q:
                queues.popleft()

    return result


def _invalidate_caches():
    """Delete cached segments, transitions, and temp assembly files."""
    for d in [SEGMENTS_DIR, TRANSITIONS_DIR]:
        for f in d.glob("*.mp4"):
            f.unlink()
    for f in TEMP_DIR.glob("*"):
        f.unlink()
    print("  Cache invalidated (segments, transitions, temp).")


def collect_clip_paths() -> list:
    """
    Return shuffled list of normalized clip paths.
    No two consecutive clips are from the same game.
    Persists the order to clip_order.json; if clips change, caches are invalidated.
    """
    paths = []
    for game in GAMES:
        n = game["clips_proto"] if PROTOTYPE_MODE else game["clips_full"]
        slug = game["slug"]
        for idx in range(n):
            p = NORM_DIR / f"{slug}_{idx:02d}.mp4"
            if p.exists():
                paths.append(p)
            else:
                print(f"  WARNING: missing clip {p.name} — skipping")
    if not paths:
        raise FileNotFoundError(f"No normalized clips found in {NORM_DIR}")

    order_file = TEMP_DIR / "clip_order.json"
    TEMP_DIR.mkdir(parents=True, exist_ok=True)

    # Check if a saved order exists and is still valid
    if order_file.exists():
        saved = json.loads(order_file.read_text(encoding="utf-8"))
        saved_set = set(saved)
        current_set = {p.name for p in paths}
        if saved_set == current_set:
            # Reuse saved order
            ordered = [NORM_DIR / name for name in saved]
            games_in_order = [_slug_from_path(p) for p in ordered]
            print(f"  Reusing saved clip order ({len(ordered)} clips).")
            print(f"  Order: {' '.join(games_in_order)}")
            return ordered
        else:
            print("  Clip set changed — reshuffling and invalidating caches.")
            _invalidate_caches()

    # Shuffle and save — force closing clip to last position if configured
    closing_clip = "ff7_04.mp4"
    closing = None
    remaining = []
    for p in paths:
        if p.name == closing_clip:
            closing = p
        else:
            remaining.append(p)

    remaining = _shuffle_no_consecutive(remaining)

    if closing is not None:
        # Ensure no same-game consecutive at the join point
        if remaining and _slug_from_path(remaining[-1]) == _slug_from_path(closing):
            # Swap last clip with the nearest different-game clip
            for j in range(len(remaining) - 2, -1, -1):
                if _slug_from_path(remaining[j]) != _slug_from_path(closing):
                    remaining[-1], remaining[j] = remaining[j], remaining[-1]
                    break
        remaining.append(closing)

    paths = remaining
    order_file.write_text(
        json.dumps([p.name for p in paths], indent=2),
        encoding="utf-8",
    )

    games_in_order = [_slug_from_path(p) for p in paths]
    print(f"  Collected {len(paths)} clips, shuffled (no same-game consecutive).")
    print(f"  Order: {' '.join(games_in_order)}")
    return paths


# ─────────────────────────────────────────────────────────────
# Step 2: extract video-only segments
# ─────────────────────────────────────────────────────────────

def extract_video_segments(clip_paths: list) -> list:
    """
    Extract video-only segments with transition overlap trimmed.
    Each segment skips the first TRANSITION_DURATION seconds (shown in the
    incoming transition) and the last TRANSITION_DURATION seconds (shown in
    the outgoing transition), except for the first and last clips respectively.
    """
    n = len(clip_paths)
    seg_paths = []
    for i, src in enumerate(clip_paths):
        dst = SEGMENTS_DIR / f"seg_{i:03d}.mp4"
        if dst.exists():
            print(f"  Segment {i} already exists: {dst.name}")
            seg_paths.append(dst)
            continue

        dur = probe_duration(src)
        t_start = TRANSITION_DURATION if i > 0 else 0.0
        t_end   = dur - TRANSITION_DURATION if i < n - 1 else dur
        seg_dur = max(t_end - t_start, 0.1)

        run([
            FFMPEG, "-y",
            "-ss", f"{t_start:.3f}",
            "-i", str(src),
            "-t", f"{seg_dur:.3f}",
            "-c:v", "h264_nvenc", "-preset", "p7",
            "-rc", "constqp", "-qp", "0",
            "-an",
            str(dst),
        ], desc=f"Extracting video segment {i}: {src.name}")
        seg_paths.append(dst)
    print(f"  Video segments ready: {len(seg_paths)}")
    return seg_paths


# ─────────────────────────────────────────────────────────────
# Step 3: build game audio track
# ─────────────────────────────────────────────────────────────

def _make_crossfade(clip_a: Path, clip_b: Path, out_path: Path):
    """
    Create a crossfaded audio clip for the transition between clip_a and clip_b.
    Takes the last TRANSITION_DURATION of clip_a and the first TRANSITION_DURATION
    of clip_b, then crossfades them.
    """
    if out_path.exists():
        return

    dur_a = probe_duration(clip_a)
    td = TRANSITION_DURATION
    tail_start = max(0.0, dur_a - td)

    # Extract tail of A and head of B, crossfade them
    fc = (
        f"[0:a]afade=t=out:st=0:d={td}[a_out];"
        f"[1:a]afade=t=in:st=0:d={td}[b_in];"
        f"[a_out][b_in]amix=inputs=2:duration=first:dropout_transition=0[out]"
    )
    run([
        FFMPEG, "-y",
        "-ss", f"{tail_start:.3f}", "-t", f"{td:.3f}", "-i", str(clip_a),
        "-ss", "0", "-t", f"{td:.3f}", "-i", str(clip_b),
        "-filter_complex", fc,
        "-map", "[out]",
        "-c:a", "aac", "-b:a", "128k",
        str(out_path),
    ], desc=f"Crossfading audio: {out_path.name}")


def build_game_audio(clip_paths: list, n_transitions: int) -> Path:
    """
    Build a single AAC audio track:
      seg_audio_0, xfade_0, seg_audio_1, xfade_1, ..., seg_audio_N
    Each xfade crossfades the tail audio of clip[i] with the head audio of clip[i+1].
    Returns path to the concatenated audio file.
    """
    out_path = TEMP_DIR / "game_audio.aac"
    if out_path.exists():
        print(f"  Game audio already exists: {out_path.name}")
        return out_path

    n = len(clip_paths)

    # Extract segment audio (trimmed middle, same as video segments)
    audio_clips = []
    for i, src in enumerate(clip_paths):
        dst = TEMP_DIR / f"audio_{i:03d}.aac"
        if not dst.exists():
            dur = probe_duration(src)
            t_start = TRANSITION_DURATION if i > 0 else 0.0
            t_end   = dur - TRANSITION_DURATION if i < n - 1 else dur
            seg_dur = max(t_end - t_start, 0.1)
            run([
                FFMPEG, "-y",
                "-ss", f"{t_start:.3f}",
                "-i", str(src),
                "-t", f"{seg_dur:.3f}",
                "-vn",
                "-c:a", "aac", "-b:a", "128k",
                str(dst),
            ], desc=f"Extracting audio {i}: {src.name}")
        audio_clips.append(dst)

    # Build crossfade audio for each transition
    xfade_clips = []
    for i in range(n_transitions):
        dst = TEMP_DIR / f"xfade_{i:03d}.aac"
        _make_crossfade(clip_paths[i], clip_paths[i + 1], dst)
        xfade_clips.append(dst)

    # Build concat list: audio0, xfade0, audio1, xfade1, …, audioN
    concat_list = TEMP_DIR / "audio_concat.txt"
    with open(concat_list, "w", encoding="utf-8") as f:
        for i, clip_audio in enumerate(audio_clips):
            f.write(f"file '{clip_audio.as_posix()}'\n")
            if i < n_transitions:
                f.write(f"file '{xfade_clips[i].as_posix()}'\n")

    run([
        FFMPEG, "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_list),
        "-c:a", "aac", "-b:a", "128k",
        str(out_path),
    ], desc="Concatenating game audio track")

    print(f"  Game audio ready: {out_path.name}")
    return out_path


# ─────────────────────────────────────────────────────────────
# Step 4: assemble video (segments + transitions, no audio)
# ─────────────────────────────────────────────────────────────

def assemble_video(seg_paths: list, trans_paths: list) -> Path:
    """
    Interleave segment videos and transition videos via concat demuxer.
    Returns path to the assembled video (no audio).
    """
    out_path = TEMP_DIR / "video_no_audio.mp4"
    if out_path.exists():
        print(f"  Assembled video already exists: {out_path.name}")
        return out_path

    if len(trans_paths) != len(seg_paths) - 1:
        raise ValueError(
            f"Expected {len(seg_paths)-1} transitions, got {len(trans_paths)}"
        )

    concat_list = TEMP_DIR / "video_concat.txt"
    with open(concat_list, "w", encoding="utf-8") as f:
        for i, seg in enumerate(seg_paths):
            f.write(f"file '{seg.as_posix()}'\n")
            if i < len(trans_paths):
                f.write(f"file '{trans_paths[i].as_posix()}'\n")

    run([
        FFMPEG, "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_list),
        "-c", "copy",
        str(out_path),
    ], desc="Assembling video (segments + transitions)")

    print(f"  Video assembled: {out_path.name}")
    return out_path


# ─────────────────────────────────────────────────────────────
# Step 5+6: final encode with audio mix
# ─────────────────────────────────────────────────────────────

def final_encode(video_path: Path, game_audio_path: Path, music_path: Path) -> Path:
    """
    Mix game audio (15% volume) with music (100%), apply fade in/out,
    encode to hevc_nvenc. Returns path to the final output file.
    """
    out_path = OUTPUT_FILE
    out_path.parent.mkdir(parents=True, exist_ok=True)

    total_dur = probe_duration(video_path)
    fade_out_start = max(0.0, total_dur - 2.5)

    # Build filter_complex as a string (kept short — no filter_complex file needed here)
    fc = (
        "[1:a]volume=0.15[game];"
        "[2:a]volume=1.0[music];"
        "[game][music]amix=inputs=2:duration=first:dropout_transition=2[amixed];"
        f"[amixed]afade=t=in:st=0:d=1,afade=t=out:st={fade_out_start:.2f}:d=2[audio];"
        f"[0:v]fade=t=in:st=0:d=1,fade=t=out:st={fade_out_start:.2f}:d=2[video]"
    )

    run([
        FFMPEG, "-y",
        "-i", str(video_path),       # [0:v]
        "-i", str(game_audio_path),  # [1:a]
        "-i", str(music_path),       # [2:a]
        "-filter_complex", fc,
        "-map", "[video]",
        "-map", "[audio]",
        "-c:v", "hevc_nvenc",
        "-rc", "vbr", "-cq", "20",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        str(out_path),
    ], desc="Final encode: HEVC + audio mix")

    print(f"\n  Output: {out_path}")
    print(f"  Duration: {total_dur:.1f}s")
    return out_path
