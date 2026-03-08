"""
Closer Polygons — I-frame extraction and K-means color analysis
Builds a scene map: list of {start, end, colors} based on keyframe boundaries.
"""

import subprocess
import json
import numpy as np
from pathlib import Path

from config import (
    FFMPEG, FFPROBE, VIDEO_FILE, IFRAMES_DIR,
    IFRAME_THUMB_WIDTH, IFRAME_THUMB_HEIGHT, KMEANS_COLORS,
)

try:
    from sklearn.cluster import MiniBatchKMeans
    HAS_SKLEARN = True
except ImportError:
    HAS_SKLEARN = False
    print("  WARNING: scikit-learn not found. Will use average color fallback.")

try:
    from PIL import Image
except ImportError:
    import subprocess as sp
    sp.run(["pip", "install", "Pillow", "-q"])
    from PIL import Image


def extract_iframe_times(video_path):
    """
    Extract i-frame (keyframe) timestamps using ffprobe packet metadata.
    Returns a sorted list of float timestamps.
    """
    print("  Extracting i-frame timestamps...")
    r = subprocess.run(
        [FFPROBE,
         "-select_streams", "v:0",
         "-show_entries", "packet=pts_time,flags",
         "-of", "csv=print_section=0",
         "-v", "quiet",
         str(video_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {r.stderr[-500:]}")

    times = []
    for line in r.stdout.strip().split("\n"):
        line = line.strip()
        if not line:
            continue
        parts = line.split(",")
        if len(parts) >= 2 and "K" in parts[1]:
            try:
                t = float(parts[0])
                times.append(t)
            except (ValueError, IndexError):
                continue

    times.sort()
    print(f"  Found {len(times)} i-frames")
    return times


def extract_iframe_image(video_path, timestamp, output_path):
    """Extract a single frame at the given timestamp as a low-res PNG."""
    subprocess.run(
        [FFMPEG, "-y",
         "-ss", str(timestamp),
         "-i", str(video_path),
         "-frames:v", "1",
         "-vf", f"scale={IFRAME_THUMB_WIDTH}:{IFRAME_THUMB_HEIGHT}",
         "-q:v", "2",
         str(output_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )


def analyze_colors(image_path, n_colors=KMEANS_COLORS):
    """
    Extract dominant colors from an image using MiniBatchKMeans.
    Filters out near-black and near-white pixels before clustering.
    Returns list of (R, G, B) tuples sorted by cluster size (most dominant first).
    """
    img = Image.open(image_path).convert("RGB")
    pixels = np.array(img).reshape(-1, 3).astype(np.float64)

    # Filter out near-black (sum < 30) and near-white (sum > 720)
    brightness = pixels.sum(axis=1)
    mask = (brightness > 30) & (brightness < 720)
    filtered = pixels[mask]

    if len(filtered) < n_colors * 10:
        # Not enough colored pixels — use average
        avg = pixels.mean(axis=0).astype(int)
        return [tuple(avg)] * n_colors

    if not HAS_SKLEARN:
        # Fallback: return average color
        avg = filtered.mean(axis=0).astype(int)
        return [tuple(avg)] * n_colors

    kmeans = MiniBatchKMeans(n_clusters=n_colors, n_init=3, random_state=0)
    kmeans.fit(filtered)

    # Sort by cluster size (largest first)
    labels, counts = np.unique(kmeans.labels_, return_counts=True)
    order = np.argsort(-counts)
    centers = kmeans.cluster_centers_[order].astype(int)

    return [tuple(c) for c in centers]


def build_scene_map(video_path, duration):
    """
    Build scene map from i-frame analysis.

    Returns:
        list of dicts: [{"start": float, "end": float, "colors": [(R,G,B), ...]}, ...]
    """
    try:
        iframe_times = extract_iframe_times(video_path)
    except Exception as e:
        print(f"  WARNING: i-frame extraction failed ({e}), using synthetic scenes")
        iframe_times = list(np.arange(0, duration, 2.0))

    if not iframe_times:
        iframe_times = list(np.arange(0, duration, 2.0))

    # Deduplicate very close i-frames (within 0.5s)
    cleaned = [iframe_times[0]]
    for t in iframe_times[1:]:
        if t - cleaned[-1] > 0.5:
            cleaned.append(t)
    iframe_times = cleaned

    # Extract thumbnails and analyze colors
    print(f"  Extracting {len(iframe_times)} i-frame thumbnails...")
    scene_map = []
    for i, t in enumerate(iframe_times):
        thumb_path = IFRAMES_DIR / f"iframe_{i:04d}.png"
        if not thumb_path.exists():
            extract_iframe_image(video_path, t, thumb_path)

        try:
            colors = analyze_colors(thumb_path)
        except Exception as e:
            print(f"  WARNING: color analysis failed for frame {i} ({e})")
            colors = [(128, 128, 128)] * KMEANS_COLORS

        end_time = iframe_times[i + 1] if i + 1 < len(iframe_times) else duration
        scene_map.append({
            "start": float(t),
            "end": float(end_time),
            "colors": colors,
        })

    print(f"  Scene map: {len(scene_map)} scenes")
    return scene_map
