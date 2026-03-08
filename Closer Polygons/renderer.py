"""
Closer Polygons — Pipe-through renderer
Decodes source video → draws polygons per frame → encodes output.
"""

import subprocess
import sys

from PIL import Image, ImageDraw

from config import FFMPEG, VIDEO_FILE, AUDIO_FILE, WIDTH, HEIGHT, FPS, OUTPUT_FILE
from polygon_engine import (
    compute_beat_envelope,
    generate_scene_polygons,
    compute_frame_state,
)


def render_version(version_key, preset, scene_map, music_data, duration):
    """
    Render one version of the video using pipe-through frame processing.

    Args:
        version_key: "v1", "v2", "v3"
        preset: dict from config.PRESETS
        scene_map: list of scene dicts with "start", "end", "colors"
        music_data: dict from music_analysis.analyze_music()
        duration: video duration in seconds
    """
    import random
    import numpy as np

    output_path = OUTPUT_FILE
    total_frames = int(duration * FPS)
    frame_size = WIDTH * HEIGHT * 3

    print(f"  Version: {preset['name']} ({version_key})")
    print(f"  Output: {output_path}")
    print(f"  Total frames: {total_frames}")

    # Pre-compute beat envelope
    beat_env = compute_beat_envelope(music_data["beat_times"], FPS, total_frames)
    energy_env = music_data["energy_envelope"]

    # Pre-generate polygons per scene
    rng = random.Random(preset["seed"])
    scene_polygons = []
    for scene in scene_map:
        polys = generate_scene_polygons(scene, preset, rng)
        scene_polygons.append((scene, polys))

    # Launch FFmpeg decoder: source → raw RGB frames on stdout
    decoder = subprocess.Popen(
        [FFMPEG,
         "-i", str(VIDEO_FILE),
         "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-v", "quiet",
         "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )

    # Launch FFmpeg encoder: raw RGB frames on stdin → HEVC output
    # IMPORTANT: stderr=DEVNULL to prevent pipe deadlock (FFmpeg progress fills buffer)
    encoder = subprocess.Popen(
        [FFMPEG, "-y",
         "-v", "warning",
         "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS),
         "-i", "pipe:0",
         "-i", str(AUDIO_FILE),
         "-c:v", "hevc_nvenc", "-preset", "p7", "-rc", "vbr", "-cq", "20",
         "-c:a", "aac", "-b:a", "192k",
         "-shortest",
         "-movflags", "+faststart",
         str(output_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    progress_interval = max(1, total_frames // 20)  # Report ~20 times

    for frame_idx in range(total_frames):
        raw = decoder.stdout.read(frame_size)
        if not raw or len(raw) < frame_size:
            print(f"  End of source at frame {frame_idx}")
            break

        try:
            img = Image.frombytes("RGB", (WIDTH, HEIGHT), raw)
            draw = ImageDraw.Draw(img)

            # Find active scene
            t = frame_idx / FPS
            for scene, polygons in scene_polygons:
                if scene["start"] <= t < scene["end"]:
                    for poly in polygons:
                        result = compute_frame_state(
                            poly, frame_idx, FPS, beat_env, energy_env, preset,
                            WIDTH, HEIGHT, scene["start"], scene["end"],
                        )
                        if result is not None:
                            verts, color = result
                            draw.polygon(verts, fill=color)
                    break

            encoder.stdin.write(img.tobytes())

        except Exception as e:
            # Fallback: write source frame unmodified
            print(f"  WARNING: Frame {frame_idx} error: {e}")
            try:
                encoder.stdin.write(raw)
            except Exception:
                break

        if (frame_idx + 1) % progress_interval == 0:
            pct = (frame_idx + 1) / total_frames * 100
            print(f"  Progress: {pct:.0f}% ({frame_idx + 1}/{total_frames} frames)")
            sys.stdout.flush()

    # Clean up
    try:
        decoder.stdout.close()
    except Exception:
        pass
    try:
        encoder.stdin.close()
    except Exception:
        pass
    decoder.wait()
    enc_rc = encoder.wait()

    if enc_rc != 0:
        print(f"  WARNING: Encoder exited with code {enc_rc}")

    print(f"  Render complete: {output_path.name}")
