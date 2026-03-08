"""Build the full-song Melancholia composition."""

from config import (
    AUDIO_CLIP,
    CENTER_AUDIO_CLIP,
    CENTER_AUDIO_CROSSFADE_DURATION,
    CENTER_AUDIO_GAIN,
    FILM_FILE,
    FFMPEG,
    OUTPUT_FILE,
    PLAN_FILE,
    SILENT_VIDEO,
    SONG_AUDIO_GAIN,
    SONG_FILE,
)
from extractor import extract_audio_clip, extract_source_clips
from optimizer import optimize_strips
from planner import build_plan
from renderer import render_silent_video
from utils import ensure_dirs, probe_duration, run, write_json


def build_center_audio(plan: dict) -> None:
    """Build a low-volume scene-audio bed from the center lane clips."""
    center_sequence = []
    for block in plan["blocks"]:
        if block["kind"] == "composition":
            half_duration = block["duration_s"] / 2.0
            center_sequence.append((block["roles"]["center_out"], half_duration))
            center_sequence.append((block["roles"]["center_in"], half_duration))
        else:
            center_sequence.append((block["roles"]["center_only"], block["duration_s"]))

    minimum_slot = min(slot_duration for _, slot_duration in center_sequence)
    crossfade_duration = min(CENTER_AUDIO_CROSSFADE_DURATION, minimum_slot * 0.45)

    cmd = [FFMPEG, "-y"]
    for index, (clip, slot_duration) in enumerate(center_sequence):
        lead = 0.0 if index == 0 else crossfade_duration
        start_s = max(clip["source_start_s"] - lead, 0.0)
        duration_s = slot_duration + lead
        cmd.extend([
            "-ss",
            f"{start_s:.3f}",
            "-t",
            f"{duration_s:.3f}",
            "-i",
            str(FILM_FILE),
        ])

    filters = []
    prepared_labels = []
    for index, (_, slot_duration) in enumerate(center_sequence):
        lead = 0.0 if index == 0 else crossfade_duration
        duration_s = slot_duration + lead
        label = f"seg{index}"
        filters.append(
            f"[{index}:a]atrim=0:{duration_s:.3f},asetpts=PTS-STARTPTS,volume={CENTER_AUDIO_GAIN:.3f}[{label}]"
        )
        prepared_labels.append(label)

    if not prepared_labels:
        raise ValueError("Center audio sequence is empty")

    current_label = prepared_labels[0]
    for index, next_label in enumerate(prepared_labels[1:], start=1):
        mixed_label = f"xf{index}"
        filters.append(
            f"[{current_label}][{next_label}]acrossfade=d={crossfade_duration:.3f}:c1=tri:c2=tri[{mixed_label}]"
        )
        current_label = mixed_label

    filters.append(
        f"[{current_label}]atrim=0:{plan['render_duration_s']:.3f},asetpts=PTS-STARTPTS[aout]"
    )

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[aout]",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            str(CENTER_AUDIO_CLIP),
        ]
    )
    run(cmd, "Build center scene audio bed")


def final_encode() -> None:
    """Mux the rendered silent video with the extracted audio."""
    try:
        run(
            [
                FFMPEG,
                "-y",
                "-i",
                str(SILENT_VIDEO),
                "-i",
                str(AUDIO_CLIP),
                "-i",
                str(CENTER_AUDIO_CLIP),
                "-filter_complex",
                f"[1:a]volume={SONG_AUDIO_GAIN:.3f}[song];[2:a]volume=1.0[scene];[song][scene]amix=inputs=2:normalize=0[aout]",
                "-map",
                "0:v:0",
                "-map",
                "[aout]",
                "-c:v",
                "hevc_nvenc",
                "-rc",
                "vbr",
                "-cq",
                "20",
                "-c:a",
                "aac",
                "-b:a",
                "256k",
                "-shortest",
                str(OUTPUT_FILE),
            ],
            "Final encode (HEVC NVENC)",
        )
    except RuntimeError:
        run(
            [
                FFMPEG,
                "-y",
                "-i",
                str(SILENT_VIDEO),
                "-i",
                str(AUDIO_CLIP),
                "-i",
                str(CENTER_AUDIO_CLIP),
                "-filter_complex",
                f"[1:a]volume={SONG_AUDIO_GAIN:.3f}[song];[2:a]volume=1.0[scene];[song][scene]amix=inputs=2:normalize=0[aout]",
                "-map",
                "0:v:0",
                "-map",
                "[aout]",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "18",
                "-c:a",
                "aac",
                "-b:a",
                "256k",
                "-shortest",
                str(OUTPUT_FILE),
            ],
            "Final encode fallback (libx264)",
        )


def verify_output() -> None:
    duration = probe_duration(OUTPUT_FILE)
    target_duration = probe_duration(SONG_FILE)
    size_mb = OUTPUT_FILE.stat().st_size / (1024 * 1024)
    print(f"\n{'=' * 60}")
    print("  MELANCHOLIA FULL SONG READY")
    print(f"{'=' * 60}")
    print(f"  Output:   {OUTPUT_FILE.name}")
    print(f"  Duration: {duration:.2f}s")
    print(f"  Size:     {size_mb:.1f} MB")
    print(f"  Target:   {target_duration:.2f}s")
    print(f"{'=' * 60}\n")


def main() -> None:
    print(f"\n{'=' * 60}")
    print("  MELANCHOLIA - FULL SONG BUILDER")
    print(f"{'=' * 60}")

    print("\n[1/8] Preparing directories...")
    ensure_dirs()

    print("\n[2/8] Planning timeline and source usage...")
    film_duration = probe_duration(FILM_FILE)
    song_duration = probe_duration(SONG_FILE)
    plan = build_plan(film_duration, song_duration)
    print(f"  Film duration: {film_duration:.2f}s")
    print(f"  Song duration: {song_duration:.2f}s")
    print(f"  Film coverage before ending: {plan['film_coverage_end_s']:.2f}s")
    print(f"  Final impact clip: {plan['ending_start_s']:.2f}s -> {plan['film_target_end_s']:.2f}s")
    print(f"  Planned unique source clips: {len(plan['clips'])}")

    print("\n[3/8] Optimizing letterbox strips...")
    plan = optimize_strips(plan)
    write_json(PLAN_FILE, plan)

    print("\n[4/8] Extracting target audio...")
    extract_audio_clip(song_duration)

    print("\n[5/8] Extracting chronological source clips...")
    extract_source_clips(plan)

    print("\n[6/8] Building low-volume center scene audio...")
    build_center_audio(plan)

    print("\n[7/8] Rendering silent composition...")
    render_silent_video(plan)

    print("\n[8/8] Encoding final video...")
    final_encode()
    verify_output()


if __name__ == "__main__":
    main()