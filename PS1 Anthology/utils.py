"""
PS1 Anthology — Shared utilities
"""

import subprocess
import sys
import json
import os
from pathlib import Path
from config import FFPROBE, ALL_DIRS

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def run(cmd, desc="", **kwargs):
    """Execute a shell command, print progress, raise on failure."""
    if desc:
        print(f"\n{'='*60}")
        print(f"  {desc}")
        print(f"{'='*60}")
    print(f"  CMD: {' '.join(str(c) for c in cmd)[:200]}...")
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        **kwargs,
    )
    if result.returncode != 0:
        print(f"  STDERR: {result.stderr[-2000:]}")
        raise RuntimeError(f"Command failed (rc={result.returncode}): {desc}")
    return result


def probe_duration(filepath):
    """Return duration in seconds of a media file."""
    fsize = os.path.getsize(str(filepath))
    if fsize == 0:
        raise ValueError(f"File is 0 bytes: {filepath}")
    r = subprocess.run(
        [FFPROBE, "-v", "quiet", "-print_format", "json",
         "-show_format", str(filepath)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    try:
        info = json.loads(r.stdout)
        return float(info["format"]["duration"])
    except (json.JSONDecodeError, KeyError) as e:
        raise ValueError(f"Cannot probe {filepath}: {e}")


def ensure_dirs():
    """Create all project directories."""
    for d in ALL_DIRS:
        d.mkdir(parents=True, exist_ok=True)
    print("  Directories created/verified.")
