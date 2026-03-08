"""
Closer Polygons — Music analysis with librosa
Produces beat times, per-frame energy envelope, and onset envelope.
"""

import numpy as np

try:
    import librosa
except ImportError:
    import subprocess
    print("Installing librosa...")
    subprocess.run(["pip", "install", "librosa", "-q"])
    import librosa

from config import AUDIO_FILE, FPS


def analyze_music():
    """
    Analyze the audio track and return beat/energy data.

    Returns:
        dict with keys:
            duration       - total duration in seconds
            tempo          - estimated BPM
            beat_times     - list of beat timestamps (seconds)
            onset_times    - list of onset timestamps (seconds)
            energy_envelope - numpy array, one RMS value per frame at FPS
            onset_envelope  - numpy array, one onset strength value per frame at FPS
    """
    print("  Loading audio for analysis...")
    y, sr = librosa.load(str(AUDIO_FILE), sr=22050)
    duration = librosa.get_duration(y=y, sr=sr)
    print(f"  Duration: {duration:.2f}s ({duration/60:.1f} min)")

    # Detect onsets
    print("  Detecting onsets...")
    onset_env = librosa.onset.onset_strength(y=y, sr=sr)
    onset_frames = librosa.onset.onset_detect(
        y=y, sr=sr, onset_envelope=onset_env, backtrack=False
    )
    onset_times = librosa.frames_to_time(onset_frames, sr=sr)

    # Detect beats
    print("  Detecting beats and tempo...")
    tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr)
    beat_times = librosa.frames_to_time(beat_frames, sr=sr)
    if hasattr(tempo, "__iter__"):
        tempo = float(tempo[0])
    print(f"  Estimated tempo: {tempo:.1f} BPM")
    print(f"  Beats detected: {len(beat_times)}")

    # Per-frame energy envelope (RMS interpolated to video FPS)
    print("  Computing per-frame energy envelope...")
    rms = librosa.feature.rms(y=y)[0]
    rms_times = librosa.frames_to_time(np.arange(len(rms)), sr=sr)
    total_frames = int(duration * FPS)
    frame_times = np.linspace(0, duration, total_frames)
    energy_envelope = np.interp(frame_times, rms_times, rms)
    # Normalize to [0, 1]
    e_max = energy_envelope.max()
    if e_max > 0:
        energy_envelope = energy_envelope / e_max

    # Per-frame onset envelope (interpolated to video FPS)
    print("  Computing per-frame onset envelope...")
    onset_str = librosa.onset.onset_strength(y=y, sr=sr)
    onset_str_times = librosa.frames_to_time(np.arange(len(onset_str)), sr=sr)
    onset_envelope = np.interp(frame_times, onset_str_times, onset_str)
    o_max = onset_envelope.max()
    if o_max > 0:
        onset_envelope = onset_envelope / o_max

    print(f"  Energy envelope: {total_frames} frames")

    return {
        "duration": float(duration),
        "tempo": float(tempo),
        "beat_times": beat_times.tolist(),
        "onset_times": onset_times.tolist(),
        "energy_envelope": energy_envelope,
        "onset_envelope": onset_envelope,
    }
