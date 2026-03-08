"""
Psychedelic Dream — Ensamblaje multi-paso
"""

import random
from pathlib import Path

from config import (
    FFMPEG, FFPROBE, WIDTH, HEIGHT, FPS,
    NORM_DIR, SEGMENTS_DIR, TEMP_DIR, OUTPUT_DIR,
    MUSIC_FILE, OUTPUT_FILE, XFADE_TRANSITIONS, BASE_DIR,
)
from utils import run, probe_duration
from effects import get_random_combo, get_flash_filter
from text_overlay import ASS_FILE


# ═══════════════════════════════════════════════════════════════════
# Planificar segmentos
# ═══════════════════════════════════════════════════════════════════

def plan_segments(beat_times, duration):
    """
    Planifica ~40-50 segmentos de 3-10s basados en beats.

    Returns:
        list of dicts: {start, duration, clip_file, effects, is_flash}
    """
    clips = sorted(NORM_DIR.glob("*.mp4"))
    if not clips:
        raise FileNotFoundError(f"No hay clips normalizados en {NORM_DIR}")
    print(f"  Clips disponibles: {len(clips)}")

    segments = []
    t = 0.0
    beat_set = set()

    # Identificar beats "fuertes" para flashes (cada ~8 beats)
    for i, bt in enumerate(beat_times):
        if i % 8 == 4:
            beat_set.add(i)

    seg_idx = 0
    while t < duration - 0.5:
        # Decidir duración del segmento basada en beats
        remaining = duration - t
        seg_dur = random.uniform(3.0, 10.0)
        seg_dur = min(seg_dur, remaining)

        if seg_dur < 0.5:
            break

        # Insertar flash en beats clave
        is_flash = False
        for i, bt in enumerate(beat_times):
            if i in beat_set and abs(bt - t) < 0.5:
                # Flash de 0.1s
                flash_color = random.choice(["white", "magenta", "cyan", "yellow"])
                segments.append({
                    "start": t,
                    "duration": 0.1,
                    "clip_file": None,
                    "effects": get_flash_filter(flash_color),
                    "is_flash": True,
                    "flash_color": flash_color,
                })
                t += 0.1
                seg_idx += 1
                is_flash = True
                beat_set.discard(i)
                break

        if is_flash:
            continue

        # Segmento normal
        clip = random.choice(clips)
        clip_dur = probe_duration(clip)
        # Trim aleatorio dentro del clip
        max_start = max(0, clip_dur - seg_dur)
        trim_start = random.uniform(0, max_start) if max_start > 0 else 0

        effects = get_random_combo()

        segments.append({
            "start": t,
            "duration": seg_dur,
            "clip_file": str(clip),
            "effects": effects,
            "is_flash": False,
            "trim_start": trim_start,
        })

        t += seg_dur
        seg_idx += 1

    print(f"  Segmentos planificados: {len(segments)}")
    print(f"  Duración total planificada: {t:.2f}s (objetivo: {duration:.2f}s)")
    return segments


# ═══════════════════════════════════════════════════════════════════
# Paso 1: Crear segmentos individuales con efectos
# ═══════════════════════════════════════════════════════════════════

def _render_segment(input_arg, vf_str, duration, out_path, desc, use_lavfi=False):
    """Render a single segment. Returns True on success."""
    filter_file = TEMP_DIR / f"filter_{out_path.stem}.txt"
    filter_file.write_text(vf_str, encoding="utf-8")

    cmd = [FFMPEG, "-y"]
    if use_lavfi:
        cmd += ["-f", "lavfi", "-i", input_arg]
    else:
        cmd += ["-i", input_arg]
    cmd += [
        "-filter_script:v", str(filter_file),
        "-t", f"{duration:.4f}",
        "-an",
        "-c:v", "h264_nvenc",
        "-preset", "p7",
        "-rc", "constqp", "-qp", "0",
        "-pix_fmt", "yuv420p",
        str(out_path),
    ]
    run(cmd, desc=desc)


def create_psychedelic_segments(segments):
    """Renderiza cada segmento con sus efectos. Retries with safe fallback."""
    created = 0
    for i, seg in enumerate(segments):
        out = SEGMENTS_DIR / f"seg_{i:04d}.mp4"
        if out.exists():
            print(f"  Ya existe: {out.name}")
            continue

        try:
            if seg["is_flash"]:
                lavfi_input = (
                    f"color=c=black:s={WIDTH}x{HEIGHT}:r={FPS}:"
                    f"d={seg['duration']:.4f}"
                )
                _render_segment(
                    lavfi_input, seg["effects"], seg["duration"], out,
                    f"Flash {i:04d} ({seg.get('flash_color', 'white')})",
                    use_lavfi=True,
                )
            else:
                trim_start = seg.get("trim_start", 0)
                trim_end = trim_start + seg["duration"]
                vf = (
                    f"trim=start={trim_start:.4f}:end={trim_end:.4f},"
                    f"setpts=PTS-STARTPTS,{seg['effects']}"
                )
                _render_segment(
                    seg["clip_file"], vf, seg["duration"], out,
                    f"Segmento {i:04d} ({seg['duration']:.1f}s)",
                )
        except RuntimeError as e:
            print(f"  WARNING: Segment {i:04d} failed: {e}")
            print(f"  Retrying with safe fallback effect...")
            # Remove broken output
            if out.exists():
                out.unlink()
            # Fallback: just trim + hue rotate (guaranteed safe)
            if seg["is_flash"]:
                lavfi_input = (
                    f"color=c=white:s={WIDTH}x{HEIGHT}:r={FPS}:"
                    f"d={seg['duration']:.4f}"
                )
                _render_segment(
                    lavfi_input, "null", seg["duration"], out,
                    f"Flash {i:04d} (fallback)", use_lavfi=True,
                )
            else:
                trim_start = seg.get("trim_start", 0)
                trim_end = trim_start + seg["duration"]
                safe_vf = (
                    f"trim=start={trim_start:.4f}:end={trim_end:.4f},"
                    f"setpts=PTS-STARTPTS,eq=saturation=1.8:contrast=1.2"
                )
                _render_segment(
                    seg["clip_file"], safe_vf, seg["duration"], out,
                    f"Segmento {i:04d} (fallback)",
                )

        created += 1

    print(f"  Segmentos creados: {created}")


# ═══════════════════════════════════════════════════════════════════
# Paso 2: Concatenar con transiciones (jerárquico)
# ═══════════════════════════════════════════════════════════════════

def assemble_with_transitions():
    """
    Concatena todos los segmentos usando concat demuxer (hard cuts).
    Reliable and fast — no xfade filter graph needed.
    """
    seg_files = sorted(SEGMENTS_DIR.glob("seg_*.mp4"))
    if not seg_files:
        raise FileNotFoundError("No hay segmentos para ensamblar")

    seg_durs = [probe_duration(f) for f in seg_files]
    print(f"  Total segmentos: {len(seg_files)}")
    print(f"  Duración total bruta: {sum(seg_durs):.2f}s")

    # Create concat list file
    concat_list = TEMP_DIR / "concat_list.txt"
    lines = []
    for f in seg_files:
        # Escape single quotes in path for concat demuxer
        safe_path = str(f).replace("'", "'\\''")
        lines.append(f"file '{safe_path}'")
    concat_list.write_text("\n".join(lines), encoding="utf-8")

    assembled_out = TEMP_DIR / "assembled.mp4"

    # Concat demuxer: stream copy (fast, no re-encode)
    run([
        FFMPEG, "-y",
        "-f", "concat", "-safe", "0",
        "-i", str(concat_list),
        "-c", "copy",
        str(assembled_out),
    ], desc="Concatenando segmentos (concat demuxer)")

    dur = probe_duration(assembled_out)
    print(f"  Video ensamblado: {dur:.2f}s")
    return assembled_out


# ═══════════════════════════════════════════════════════════════════
# Paso 3: Aplicar texto + color grading global
# ═══════════════════════════════════════════════════════════════════

def apply_overlays_and_grading():
    """Aplica subtítulos ASS y grading global."""
    src = TEMP_DIR / "assembled.mp4"
    dst = TEMP_DIR / "graded.mp4"

    if dst.exists():
        print(f"  Ya existe: {dst.name}")
        return dst

    # Filtro: ASS subtitles + saturation boost + vignette
    ass_path = str(ASS_FILE).replace("\\", "/").replace(":", "\\:")
    vf = (
        f"ass='{ass_path}',"
        f"eq=saturation=1.3:contrast=1.1,"
        f"vignette=PI/4+PI/4*sin(2*PI*t/8)"
    )

    filter_file = TEMP_DIR / "grading_filter.txt"
    filter_file.write_text(vf, encoding="utf-8")

    run([
        FFMPEG, "-y",
        "-i", str(src),
        "-filter_script:v", str(filter_file),
        "-an",
        "-c:v", "h264_nvenc",
        "-preset", "p7",
        "-rc", "constqp", "-qp", "0",
        "-pix_fmt", "yuv420p",
        str(dst),
    ], desc="Aplicando subtítulos ASS y color grading")

    return dst


# ═══════════════════════════════════════════════════════════════════
# Paso 4: Mux final con música
# ═══════════════════════════════════════════════════════════════════

def final_mux(music_duration):
    """Combina video gradeado con música, con fades."""
    src_video = TEMP_DIR / "graded.mp4"
    dst = OUTPUT_FILE

    if dst.exists():
        print(f"  Ya existe: {dst.name}")
        return dst

    fade_in = 2.0
    fade_out = 3.0
    fade_out_start = music_duration - fade_out

    # Filter graph: video fade + audio fade
    fg = (
        f"[0:v]fade=t=in:st=0:d={fade_in},"
        f"fade=t=out:st={fade_out_start:.4f}:d={fade_out}[vout];\n"
        f"[1:a]afade=t=in:st=0:d={fade_in},"
        f"afade=t=out:st={fade_out_start:.4f}:d={fade_out}[aout]"
    )

    fg_path = TEMP_DIR / "final_fg.txt"
    fg_path.write_text(fg, encoding="utf-8")

    run([
        FFMPEG, "-y",
        "-i", str(src_video),
        "-i", str(MUSIC_FILE),
        "-/filter_complex", str(fg_path),
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "hevc_nvenc",
        "-preset", "p7",
        "-rc", "vbr",
        "-cq", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-t", f"{music_duration:.4f}",
        "-movflags", "+faststart",
        str(dst),
    ], desc="Mux final: video + música + fades")

    return dst
