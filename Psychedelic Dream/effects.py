"""
Psychedelic Dream — Motor de efectos psicodélicos (filtros FFmpeg)
All geq-based effects removed due to FFmpeg crashes on Windows.
"""

import random


# ═══════════════════════════════════════════════════════════════════
# Efectos individuales (retornan strings de filtro FFmpeg)
# ═══════════════════════════════════════════════════════════════════

# ─── Color ────────────────────────────────────────────────────────

def hue_rotate():
    """Rotación continua de hue."""
    speed = random.uniform(0.3, 1.5)
    return f"hue=H=2*PI*t*{speed:.2f}"


def negate_color():
    """Inversión de colores."""
    return "negate"


def rgba_shift():
    """Aberración cromática (desplazamiento RGB)."""
    rh = random.randint(5, 20)
    bh = random.randint(-20, -5)
    return f"rgbashift=rh={rh}:bh={bh}"


def channel_swap():
    """Intercambiar canales de color."""
    swaps = [
        "colorchannelmixer=rr=0:rg=1:rb=0:gr=0:gg=0:gb=1:br=1:bg=0:bb=0",
        "colorchannelmixer=rr=0:rg=0:rb=1:gr=1:gg=0:gb=0:br=0:bg=1:bb=0",
        "colorchannelmixer=rr=0:rg=1:rb=0:gr=0:gg=0:gb=1:br=1:bg=0:bb=0",
    ]
    return random.choice(swaps)


def extreme_contrast():
    """Contraste extremo."""
    contrast = random.uniform(1.5, 3.0)
    saturation = random.uniform(1.5, 3.0)
    return f"eq=contrast={contrast:.2f}:saturation={saturation:.2f}"


def saturate_heavy():
    """Saturación extrema."""
    sat = random.uniform(2.0, 4.0)
    return f"eq=saturation={sat:.2f}"


def color_temperature():
    """Shift de temperatura de color (cálido/frío)."""
    # Warm: boost red, reduce blue. Cool: opposite.
    if random.random() < 0.5:
        return "colortemperature=temperature=8000"
    else:
        return "colortemperature=temperature=3000"


# ─── Glitch ───────────────────────────────────────────────────────

def rgbashift_glitch():
    """Glitch via desplazamiento RGB agresivo."""
    rh = random.randint(15, 50)
    rv = random.randint(-10, 10)
    bh = random.randint(-50, -15)
    bv = random.randint(-10, 10)
    return f"rgbashift=rh={rh}:rv={rv}:bh={bh}:bv={bv}"


def datamosh():
    """Efecto datamosh con tblend."""
    modes = ["difference", "grainextract", "phoenix", "softlight"]
    mode = random.choice(modes)
    return f"tblend=all_mode={mode}"


def lagfun_trails():
    """Trails/estelas con lagfun."""
    decay = random.uniform(0.93, 0.98)
    return f"lagfun=decay={decay:.2f}"


# ─── Interferencia ────────────────────────────────────────────────

def noise_overlay():
    """Ruido de TV."""
    strength = random.randint(20, 50)
    return f"noise=alls={strength}:allf=t+u"


def drawgrid_scanlines():
    """Simulated scanlines via drawgrid."""
    return "drawgrid=w=0:h=2:t=1:c=black@0.4"


def chromashift_interference():
    """Interferencia cromática con hue cycling + noise."""
    return "noise=alls=30:allf=t+u"


# ─── Distorsión geométrica ───────────────────────────────────────

def rotate_slow():
    """Rotación lenta continua."""
    speed = random.uniform(0.1, 0.5)
    return f"rotate={speed:.2f}*t:c=black:ow=1920:oh=1080"


def lens_distortion():
    """Distorsión de lente."""
    k1 = random.uniform(-0.6, -0.2)
    return f"lenscorrection=k1={k1:.2f}:k2=0"


def zoom_pulse():
    """Zoom with animated pan movement."""
    w, h = 1632, 918
    return (
        f"crop={w}:{h}:"
        f"(iw-{w})/2+(iw-{w})/2*sin(t*1.5):"
        f"(ih-{h})/2+(ih-{h})/2*cos(t*2),"
        f"scale=1920:1080"
    )


def mirror_h():
    """Espejo horizontal."""
    return "hflip"


def vflip_effect():
    """Espejo vertical."""
    return "vflip"


def scroll_effect():
    """Scroll horizontal animado."""
    speed = random.uniform(0.01, 0.05)
    return f"scroll=h={speed:.3f}"


# ─── Velocidad ────────────────────────────────────────────────────

def speed_up():
    """Acelerar 1.5x-2x."""
    factor = random.uniform(0.5, 0.67)
    return f"setpts={factor:.2f}*PTS"


def slow_motion():
    """Cámara lenta 0.5x-0.75x."""
    factor = random.uniform(1.33, 2.0)
    return f"setpts={factor:.2f}*PTS"


def reverse_clip():
    """Invertir el clip."""
    return "reverse"


# ═══════════════════════════════════════════════════════════════════
# Combos predefinidos (geq-free)
# ═══════════════════════════════════════════════════════════════════

EFFECT_COMBOS = [
    # Combo 1: Acid trip
    lambda: [hue_rotate(), extreme_contrast(), noise_overlay()],
    # Combo 2: Glitch nightmare
    lambda: [rgbashift_glitch(), datamosh(), noise_overlay()],
    # Combo 3: CRT retro
    lambda: [drawgrid_scanlines(), noise_overlay(), saturate_heavy()],
    # Combo 4: Dream trails
    lambda: [lagfun_trails(), color_temperature(), zoom_pulse()],
    # Combo 5: Negative space
    lambda: [negate_color(), rgba_shift(), extreme_contrast()],
    # Combo 6: Channel chaos
    lambda: [channel_swap(), rgbashift_glitch(), noise_overlay()],
    # Combo 7: Spinning void
    lambda: [rotate_slow(), negate_color(), lagfun_trails()],
    # Combo 8: Deep saturation
    lambda: [saturate_heavy(), zoom_pulse(), rgba_shift()],
    # Combo 9: Mirror glitch
    lambda: [mirror_h(), datamosh(), saturate_heavy()],
    # Combo 10: Lens warp
    lambda: [lens_distortion(), extreme_contrast(), noise_overlay()],
    # Combo 11: Strobe chaos
    lambda: [extreme_contrast(), negate_color(), drawgrid_scanlines()],
    # Combo 12: Slow dream
    lambda: [slow_motion(), lagfun_trails(), color_temperature()],
    # Combo 13: Fast glitch
    lambda: [speed_up(), rgbashift_glitch(), datamosh()],
    # Combo 14: Scroll madness
    lambda: [scroll_effect(), channel_swap(), saturate_heavy()],
    # Combo 15: Pure psychedelia
    lambda: [hue_rotate(), zoom_pulse(), datamosh(), rgba_shift()],
]


def get_random_combo():
    """Retorna un combo aleatorio de efectos como string de filtros FFmpeg."""
    combo_fn = random.choice(EFFECT_COMBOS)
    filters = combo_fn()
    return ",".join(filters)


def get_flash_filter(color="white"):
    """Genera filtro para un flash de color sólido usando drawbox."""
    colors = {
        "white": "white",
        "magenta": "0xFF00FF",
        "cyan": "0x00FFFF",
        "yellow": "yellow",
        "red": "red",
    }
    c = colors.get(color, "white")
    return f"drawbox=x=0:y=0:w=iw:h=ih:c={c}:t=fill"
