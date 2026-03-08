"""
Psychedelic Dream — Descargas (música, clips Kairi, Pexels, YouTube)
"""

import shutil
import time
import requests
from pathlib import Path

from config import (
    FFMPEG_DIR, YTDLP, NODE_PATH,
    MUSIC_URL, MUSIC_FILE,
    KAIRI_NORM_DIR, RAW_KAIRI, RAW_PEXELS, RAW_YOUTUBE,
    PEXELS_API_KEY, CONCEPTS,
)
from utils import run


# ═══════════════════════════════════════════════════════════════════
# Música
# ═══════════════════════════════════════════════════════════════════
def download_music():
    """Descarga la música de YouTube."""
    if MUSIC_FILE.exists():
        print(f"  Música ya existe: {MUSIC_FILE}")
        return
    run([
        YTDLP,
        "-f", "bestaudio",
        "-x", "--audio-format", "mp3", "--audio-quality", "0",
        "--ffmpeg-location", FFMPEG_DIR,
        "--js-runtimes", f"node:{NODE_PATH}",
        "-o", str(MUSIC_FILE),
        MUSIC_URL,
    ], desc="Descargando música psicodélica")


# ═══════════════════════════════════════════════════════════════════
# Clips Kairi (copiar desde proyecto anterior)
# ═══════════════════════════════════════════════════════════════════
def download_kairi_clips():
    """Copia los 10 clips normalizados del proyecto Kairi."""
    clips = sorted(KAIRI_NORM_DIR.glob("*.mp4"))
    if not clips:
        raise FileNotFoundError(f"No se encontraron clips en {KAIRI_NORM_DIR}")

    copied = 0
    for src in clips:
        dst = RAW_KAIRI / src.name
        if dst.exists():
            print(f"  Ya existe: {dst.name}")
            continue
        print(f"  Copiando: {src.name}")
        shutil.copy2(src, dst)
        copied += 1

    print(f"  {copied} clips Kairi copiados ({len(clips)} total)")


# ═══════════════════════════════════════════════════════════════════
# Pexels
# ═══════════════════════════════════════════════════════════════════
def _pexels_search(query, per_page=5):
    """Busca videos en Pexels y retorna la lista."""
    headers = {"Authorization": PEXELS_API_KEY}
    params = {"query": query, "per_page": per_page}
    resp = requests.get(
        "https://api.pexels.com/videos/search",
        headers=headers, params=params, timeout=30,
    )
    resp.raise_for_status()
    return resp.json().get("videos", [])


def _pexels_best_link(video):
    """Obtiene el link de mayor calidad de un video Pexels."""
    files = video.get("video_files", [])
    files_sorted = sorted(files, key=lambda x: x.get("height", 0), reverse=True)
    for f in files_sorted:
        if f.get("link"):
            return f["link"], f.get("width", 0), f.get("height", 0)
    return None, 0, 0


def _download_file(url, filepath):
    """Descarga un archivo desde URL."""
    resp = requests.get(url, timeout=120, stream=True)
    resp.raise_for_status()
    with open(filepath, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192):
            f.write(chunk)


def download_pexels_clips(count_per_concept=2):
    """Descarga clips de Pexels (2 por concepto = 10 total)."""
    total = 0
    for concept_name, concept_data in CONCEPTS.items():
        downloaded_for_concept = 0
        for query in concept_data["pexels_queries"]:
            if downloaded_for_concept >= count_per_concept:
                break
            try:
                videos = _pexels_search(query, per_page=5)
                for v in videos:
                    if downloaded_for_concept >= count_per_concept:
                        break
                    vid_id = v["id"]
                    fname = f"pexels_{concept_name}_{vid_id}.mp4"
                    dst = RAW_PEXELS / fname
                    if dst.exists():
                        print(f"  Ya existe: {fname}")
                        downloaded_for_concept += 1
                        total += 1
                        continue
                    url, w, h = _pexels_best_link(v)
                    if url:
                        print(f"  Descargando Pexels: {fname} ({w}x{h})")
                        _download_file(url, dst)
                        downloaded_for_concept += 1
                        total += 1
                time.sleep(0.5)
            except Exception as e:
                print(f"  Error Pexels ({query}): {e}")

    print(f"  Total clips Pexels: {total}")


# ═══════════════════════════════════════════════════════════════════
# YouTube (clips cortos por concepto)
# ═══════════════════════════════════════════════════════════════════
def download_youtube_clips(count_per_concept=1):
    """Descarga 1 clip de YouTube por concepto (primeros 30s)."""
    total = 0
    for concept_name, concept_data in CONCEPTS.items():
        fname = f"yt_{concept_name}.mp4"
        dst = RAW_YOUTUBE / fname
        if dst.exists():
            print(f"  Ya existe: {fname}")
            total += 1
            continue

        query = concept_data["youtube_query"]
        try:
            # Buscar el primer resultado de YouTube
            search_result = run([
                YTDLP,
                "--default-search", "ytsearch1",
                "--get-id",
                "--js-runtimes", f"node:{NODE_PATH}",
                query,
            ], desc=f"Buscando en YouTube: {query}")

            video_id = search_result.stdout.strip()
            if not video_id:
                print(f"  No se encontró video para: {query}")
                continue

            url = f"https://www.youtube.com/watch?v={video_id}"
            run([
                YTDLP,
                "-f", "bestvideo[height>=720]+bestaudio/bestvideo+bestaudio/best",
                "--merge-output-format", "mp4",
                "--download-sections", "*0-30",
                "--ffmpeg-location", FFMPEG_DIR,
                "--js-runtimes", f"node:{NODE_PATH}",
                "-o", str(dst),
                url,
            ], desc=f"Descargando YouTube: {concept_name}")
            total += 1
            time.sleep(1)
        except Exception as e:
            print(f"  Error YouTube ({concept_name}): {e}")

    print(f"  Total clips YouTube: {total}")
