"""Shared utilities for the Melancholia build pipeline."""

import json
import subprocess
import sys
from pathlib import Path

from config import ALL_DIRS, FFPROBE


if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def run(cmd, desc="", **kwargs):
    """Run a subprocess command and raise on failure."""
    if desc:
        print(f"\n{'=' * 60}")
        print(f"  {desc}")
        print(f"{'=' * 60}")
    print(f"  CMD: {' '.join(str(part) for part in cmd)[:220]}...")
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


def probe_duration(filepath: Path) -> float:
    """Return media duration in seconds."""
    if not filepath.exists():
        raise FileNotFoundError(filepath)
    if filepath.stat().st_size == 0:
        raise ValueError(f"File is 0 bytes: {filepath}")
    result = subprocess.run(
        [FFPROBE, "-v", "quiet", "-print_format", "json", "-show_format", str(filepath)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    info = json.loads(result.stdout)
    return float(info["format"]["duration"])


def ensure_dirs() -> None:
    """Create project directories if missing."""
    for directory in ALL_DIRS:
        directory.mkdir(parents=True, exist_ok=True)
    print("  Project directories ready.")


def write_json(path: Path, payload) -> None:
    """Write JSON using UTF-8 and stable formatting."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")