"""
Psychedelic Dream — ASS subtitle generator (KH1 intro style)
Golden serif text, horizontal, safely positioned within frame.
"""

import random
from config import (
    POEMS, FONTS_LATIN, FONT_JAPANESE,
    TEXT_COLOR_PRIMARY, TEXT_OUTLINE_COLOR,
    WIDTH, HEIGHT, BASE_DIR,
)

ASS_FILE = BASE_DIR / "text_overlays.ass"

# Safe zone for text anchor (\an5 = center alignment)
SAFE_X_MIN, SAFE_X_MAX = 300, 1620
SAFE_Y_MIN, SAFE_Y_MAX = 200, 880

# Font sizes
LATIN_SIZE = 48
JAPANESE_SIZE = 52


def _is_japanese(text):
    """Detect if text contains Japanese characters."""
    return any(0x3000 <= ord(c) <= 0x9FFF or 0xFF00 <= ord(c) <= 0xFFEF for c in text)


def _format_ass_time(seconds):
    """Convert seconds to ASS time format (H:MM:SS.CC)."""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    cs = int((s - int(s)) * 100)
    return f"{h}:{m:02d}:{int(s):02d}.{cs:02d}"


def generate_ass_subtitles(beat_times, duration):
    """
    Generate .ass file with poems distributed on beats.
    KH1 intro style: golden serif, horizontal, safe margins.
    """
    # Select beats to place text (every 3-8 seconds)
    text_times = []
    last_time = -5.0
    for bt in beat_times:
        gap = random.uniform(3.0, 8.0)
        if bt - last_time >= gap and bt < duration - 3.0:
            text_times.append(bt)
            last_time = bt

    # Single golden style for Latin text
    latin_font = FONTS_LATIN[0]
    styles = []

    styles.append(
        f"Style: GoldLatin,{latin_font},{LATIN_SIZE},"
        f"{TEXT_COLOR_PRIMARY},&H000000FF,"
        f"{TEXT_OUTLINE_COLOR},&H80000000,"
        f"-1,0,0,0,100,100,0,0,1,2,1,5,0,0,0,1"
    )

    # Single golden style for Japanese text
    styles.append(
        f"Style: GoldJP,{FONT_JAPANESE},{JAPANESE_SIZE},"
        f"{TEXT_COLOR_PRIMARY},&H000000FF,"
        f"{TEXT_OUTLINE_COLOR},&H80000000,"
        f"-1,0,0,0,100,100,0,0,1,2,1,5,0,0,0,1"
    )

    # Generate events
    events = []
    poem_cycle = list(POEMS)
    random.shuffle(poem_cycle)
    poem_idx = 0

    for t in text_times:
        text = poem_cycle[poem_idx % len(poem_cycle)]
        poem_idx += 1

        # Timing
        start = _format_ass_time(t)
        dur = random.uniform(2.0, 4.0)
        end = _format_ass_time(t + dur)

        # Safe random position (center-aligned, so text extends equally from anchor)
        x = random.randint(SAFE_X_MIN, SAFE_X_MAX)
        y = random.randint(SAFE_Y_MIN, SAFE_Y_MAX)

        # Fade in/out
        fade_in = random.randint(300, 600)
        fade_out = random.randint(300, 600)

        # Select style
        style = "GoldJP" if _is_japanese(text) else "GoldLatin"

        # Override: center-aligned (\an5), positioned, horizontal (no rotation), faded
        override = f"{{\\an5\\pos({x},{y})\\fad({fade_in},{fade_out})}}"

        events.append(
            f"Dialogue: 0,{start},{end},{style},,0,0,0,,{override}{text}"
        )

    # Write ASS file
    ass_content = f"""[Script Info]
Title: Psychedelic Dream Overlays
ScriptType: v4.00+
WrapStyle: 0
PlayResX: {WIDTH}
PlayResY: {HEIGHT}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{chr(10).join(styles)}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
{chr(10).join(events)}
"""

    ASS_FILE.write_text(ass_content, encoding="utf-8-sig")
    print(f"  ASS file generated: {ASS_FILE}")
    print(f"  Total text overlays: {len(events)} across {len(text_times)} selected beats")
    return ASS_FILE
