"""
Psychedelic Dream — Análisis musical con librosa
"""

import numpy as np

try:
    import librosa
except ImportError:
    import subprocess
    print("Instalando librosa...")
    subprocess.run(["pip", "install", "librosa", "-q"])
    import librosa

from config import MUSIC_FILE


def analyze_music():
    """
    Analiza la música y retorna datos para sincronizar el video.

    Returns:
        dict con keys:
            duration   - duración total en segundos
            tempo      - BPM estimado
            beat_times - array de tiempos de beats
            onset_times - array de tiempos de onsets
            energy_changes - tiempos de cambios significativos de energía
    """
    print("  Cargando audio para análisis...")
    y, sr = librosa.load(str(MUSIC_FILE))
    duration = librosa.get_duration(y=y, sr=sr)
    print(f"  Duración: {duration:.2f}s ({duration/60:.1f} min)")

    # Detectar onsets
    print("  Detectando onsets...")
    onset_env = librosa.onset.onset_strength(y=y, sr=sr)
    onset_frames = librosa.onset.onset_detect(
        y=y, sr=sr, onset_envelope=onset_env, backtrack=False
    )
    onset_times = librosa.frames_to_time(onset_frames, sr=sr)

    # Detectar beats
    print("  Detectando beats y tempo...")
    tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr)
    beat_times = librosa.frames_to_time(beat_frames, sr=sr)
    if hasattr(tempo, "__iter__"):
        tempo = float(tempo[0])
    print(f"  Tempo estimado: {tempo:.1f} BPM")
    print(f"  Beats detectados: {len(beat_times)}")

    # Cambios de energía significativos
    print("  Analizando cambios de energía...")
    rms = librosa.feature.rms(y=y)[0]
    rms_diff = np.diff(rms)
    threshold = np.std(rms_diff) * 1.5
    significant = np.where(np.abs(rms_diff) > threshold)[0]
    change_times = librosa.frames_to_time(significant, sr=sr)

    # Filtrar: al menos 8s entre cambios
    energy_changes = [0.0]
    for t in change_times:
        if t - energy_changes[-1] > 8:
            energy_changes.append(round(float(t), 2))

    print(f"  Cambios de energía: {len(energy_changes)} puntos")

    return {
        "duration": float(duration),
        "tempo": float(tempo),
        "beat_times": beat_times.tolist(),
        "onset_times": onset_times.tolist(),
        "energy_changes": energy_changes,
    }
