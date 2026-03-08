# AI SLOP — Project Instructions

## Channel Identity

**AI SLOP** — AI, art, and feelings holding hands.

A YouTube channel where artificial intelligence and human creativity collaborate. The parodic name is intentional. Each video is a unique experiment — there is no rigid format, no template, no formula. Creative freedom above all.

## Project Structure

```
AI SLOP/
├── README.md          ← Channel logbook (update after every video)
├── CLAUDE.md          ← This file
├── Psychedelic Dream/  ← Video #1
│   ├── build_psychedelic.py
│   ├── config.py
│   └── ...
└── <Next Video>/       ← Each video gets its own subfolder
    ├── build_<name>.py
    ├── config.py
    └── ...
```

Each video lives in its own subfolder with its own build script and config. No shared code between videos unless explicitly extracted. Every video is self-contained.

## Javier's Tooling Environment

- **FFmpeg**: `E:\Software\ffmpeg\bin\` (7.1+, NVENC-capable)
- **FFprobe**: same directory as FFmpeg
- **yt-dlp**: `E:\Software\yt-dlp.exe`
- **Node.js**: `E:/Software/Node/node.exe` (needed for yt-dlp `--js-runtimes`)
- **GPU**: NVIDIA (use NVENC encoders: `h264_nvenc`, `hevc_nvenc`)
- **Python**: system Python with librosa, requests, etc.

## FFmpeg Best Practices (Windows)

Lessons learned the hard way. Follow these strictly:

### Use these encoding patterns
- **Lossless intermediate**: `h264_nvenc -preset p7 -rc constqp -qp 0`
- **Final encode**: `hevc_nvenc -rc vbr -cq 20`
- **Normalization**: `scale=W:H:force_original_aspect_ratio=decrease,pad=W:H:(ow-iw)/2:(oh-ih)/2:black`

### Avoid these — they crash on Windows
- **`geq` filter**: Causes segfaults (0xC0000005). Use `rgbashift`, `drawgrid`, `drawbox`, `scroll` as alternatives.
- **`-/vf <file>`**: Causes access violations. Use `-filter_script:v <file>` instead for single-input chains.
- **`xfade` transition chains**: Long chains crash. Prefer `concat demuxer` for reliability, or limit chains to 2-3 transitions max.
- **`crop` with `t` in width/height**: `out_w`/`out_h` are init-only. Use animated `x`/`y` with fixed dimensions instead.
- **`lenscorrection` k1/k2**: Valid range is [-1, 1], not arbitrary values.

### Safe patterns
- `-/filter_complex <file>` works fine for multi-input graphs
- `-filter_script:v <file>` for single-input filter chains
- `concat demuxer` (`-f concat -safe 0`) for joining segments
- ASS subtitle path in filters: `\\:` for drive letter colon, `/` for slashes
- Always clean up intermediate files before re-running — stale 0-byte files break ffprobe

### Resilience
- Always add segment-level fallback: if an effect combo crashes, retry with a safe filter (e.g., `hue=H=2*PI*t*0.5,eq=saturation=2.0`)
- Delete broken output files in except blocks
- Probe duration with error handling — never assume ffprobe succeeds

## Language Rules

- **Code**: Always in English (variable names, comments, docstrings)
- **Video content**: Multilingual — whatever serves the creative vision
- **This README and CLAUDE.md**: English

## Creative Philosophy

- No two videos need to look alike
- Embrace chaos, glitches, and accidents — they often produce the best results
- Beat synchronization makes everything feel intentional
- Simpler technical solutions often produce better creative results (concat > xfade)
- Lossless intermediates are worth the disk space — they preserve freedom

## Workflow

1. Plan the video concept and gather sources
2. Build the Python orchestration pipeline in the video's subfolder
3. Iterate: render, review, adjust effects/timing
4. Final encode and verify
5. Update `README.md` with a new catalog entry documenting the video
