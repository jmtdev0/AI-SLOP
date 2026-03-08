# PS1 Anthology — Behind the Scenes

## The Idea

A four-minute love letter to the PlayStation 1: fifty gameplay clips from twelve games, stitched together by forty-nine unique frame-by-frame transitions — every single one different. No templates, no presets, all rendered pixel-by-pixel with Python, numpy, and PIL.

The games: Final Fantasy VII, Spyro the Dragon, Tarzan, Toy Story, Digimon World, Harry Potter and the Philosopher's Stone, Kula World, Dragon Ball GT Final Bout, Crash Bash, The Smurfs, Rugrats: Search For Reptar, and Muppet RaceMania.

---

## Day 1 — The Prototype (07/03/2026)

Everything started with a 10-transition prototype. The pipeline was built from scratch: a Python orchestrator that downloads clips from YouTube longplays using yt-dlp, normalizes them to 1920x1080@30fps with FFmpeg (NVENC for speed), and then renders custom transitions frame by frame.

**First hurdle: yt-dlp.** The JS challenge mechanism needed updating — the 2026.03.03 release fixed it, but we also had to switch to `--downloader ffmpeg --downloader-args` for efficient section downloads instead of grabbing entire multi-hour longplays.

**Second hurdle: memory.** The `bitplane_reveal` transition tried to pre-cache eight arrays of 45 frames at 1080p — roughly 8.5 GB of int32 data. Crashed immediately. Fix: generate noise on demand per frame with deterministic random seeds. Same visual result, fraction of the memory.

**Third hurdle: NVENC crashes.** Some specific pixel content caused `0xC0000005` access violations during encoding. Solution: automatic fallback to libx264 when NVENC chokes. The lossless intermediate still works, just slower for those specific transitions.

The prototype rendered 10/10 custom transitions with both clips playing live throughout each effect — no frozen frames.

---

## Day 2 — 50 Transitions (08/03/2026)

Wrote forty more transition effects, organized into eight thematic families:

1. **Liquid/Fluid** — liquid drip, ripple pool, mercury blobs, ink diffusion
2. **Geometric Cuts** — diagonal shatter, venetian blinds, spiral cut, hexagonal tiles
3. **Glitch/Digital** — static tuning, corruption spread, interlace tear, VHS tracking, binary rain
4. **Shadow/Light** — shadow peel, light trace edges, spotlight sweep, negative flash, ember glow
5. **Mosaic/Tile** — pixelate, tile shuffle, mosaic grow, brick wall collapse, jigsaw assemble
6. **Warp/Distortion** — zoom blur through, barrel distort wipe, twist vortex, shockwave ring, page curl
7. **Particle/Point Cloud** — dust scatter, convergence points, firework burst, pixel magnet, constellation link
8. **Organic/Natural** — frost crystallize, vine growth, terrain morph, cell division, smoke reveal

Plus the original ten: pixel sort, polygon burst, datamosh blocks, color threshold wipe, scanline glitch, channel ripple, pixel rain, flip grid, bitplane reveal, and swarm dissolve.

Shared math helpers were extracted: `_smoothstep` for easing, `_polar_coords` for radial effects, `_remap` for distortion warping.

A subtle but important fix was made here: **segment overlap.** The assembler was including the full normalized clips as segments, but the transition already shows the last 1.5 seconds of clip A and the first 1.5 seconds of clip B. This caused clip B to visually "restart" after each transition. Fix: trim each segment to skip its first and last `TRANSITION_DURATION` seconds.

---

## Day 3 — Expansion and Shuffle (09/03/2026)

Three new games were added (The Smurfs, Rugrats, Muppet RaceMania), bringing the total to twelve. Clip distribution was rebalanced: FF7 and Spyro get five clips each, the other ten games get four each — fifty clips total.

All clips from the prototype phase were re-downloaded with proper timestamps. No more mystery clips.

**The duplication bug.** After adding new games, the video appeared to show some clips multiple times. Investigation revealed a caching problem: the `transitions_out/` directory still contained transitions from the old 9-game sequential order, but the new 12-game build shuffled the clips differently. Old transition X (showing the boundary between old-clip-5 and old-clip-6) was being reused as new transition X (which should show the boundary between completely different clips).

**The fix: cache invalidation.** A `clip_order.json` file now persists the shuffled order. On each build, if the set of clips hasn't changed, the same order is reused (so transitions remain valid). If clips change, all caches are automatically invalidated — segments, transitions, and temp files are deleted before rebuilding.

**Shuffle algorithm.** The clips are randomized with a constraint: no two consecutive clips can be from the same game. Implementation: random shuffle with retry, plus a greedy fallback that swaps adjacent same-game clips with the nearest different-game clip.

---

## The Audio Gap Problem (10/03/2026)

The user requested a no-music version to inspect the audio. The waveform revealed a clear pattern: **silence gaps during every transition.** The pipeline had been inserting 1.5-second silence stubs between segment audio clips — creating 49 noticeable dead spots in the soundtrack.

**The fix: audio crossfades.** Each transition's audio is now a blend of clip A's tail (fading out) and clip B's head (fading in), using FFmpeg's `afade` + `amix` filters. The concat list interleaves segment audio with crossfade audio clips instead of silence.

---

## Killing the Black Bars (08/03/2026, continued)

### Phase 1: Pillarbox removal

PS1 games were 4:3. The original normalizer padded clips with black bars to fill the 16:9 frame. The user's feedback was clear: the black bars had to go.

**The solution: blurred background fill.** A technique common in YouTube videos — the original 4:3 gameplay is centered at full resolution, while a zoomed-in, heavily blurred version of the same frame fills the 16:9 background behind it. The FFmpeg filter chain:

1. `split` the input into two copies
2. Copy 1: `scale` to fill 1920x1080 (cropping overflow), then `gblur=sigma=40` — this is the background
3. Copy 2: `scale` to fit within 1920x1080 (preserving aspect ratio) — this is the foreground
4. `overlay` foreground centered on background

Aspect ratio detection is automatic: clips with a ratio close enough to 16:9 skip the blur treatment and get a simple scale.

**Affected games (not 16:9):** Crash Bash (640x480), Rugrats (512x480), Smurfs (768x480), Digimon (876x720), Harry Potter, Kula World, Tarzan, Toy Story (all 960x720) — 32 of 50 clips.

### Phase 2: Embedded black bars

Some clips *were* technically 16:9 (1280x720) but had black bars baked into the pixels themselves — the longplay uploader had already pillarboxed the 4:3 gameplay within the 16:9 frame.

**Affected games:** Dragon Ball GT (~870x716 content in 1280x720), Final Fantasy VII (~940x700 in 1280x720), Spyro (~960x674 in 1280x720).

**The fix: automatic cropdetect.** The normalizer now runs FFmpeg's `cropdetect` filter on the first 60 frames of every raw clip. If the detected content area is significantly smaller than the video dimensions, it crops first, then applies the blur background treatment. The pipeline handles everything automatically — it doesn't matter if a longplay has embedded bars or not.

After this change, only Muppet RaceMania fills the 16:9 frame natively. Every other game gets the blur background treatment.

---

## Transition Completion (08/03/2026, continued)

The user spotted that some transitions didn't fully complete — remnants of clip A were still visible at the end. The vine growth transition was the most obvious: eight thin vines (6px radius) could never cover a 1920px-wide frame.

### The audit

All 50 transitions were systematically audited for last-frame coverage. Twelve were flagged as potentially incomplete:

| # | Transition | Issue |
|---|-----------|-------|
| 12 | mercury_blobs | Blob radius too small for distant pixels |
| 20 | static_tuning | Blend factor could exceed 1.0 |
| 27 | spotlight_sweep | Dark corners never reached by spotlight |
| 29 | ember_glow | Bright areas of A never fully transitioned |
| 30 | pixelate_transition | Last frame was pixelated, not clean B |
| 33 | brick_wall_collapse | Gravity too weak, bricks barely fell in time |
| 46 | vine_growth | Eight thin vines couldn't cover 1920px |
| 48 | cell_division | Checkerboard left 50% as A at t=1.0 |
| 49 | smoke_reveal | Noise-based mask left partial blends |

### The fixes

**Global safety net.** A `_ensure_completion()` function now runs after every transition. It blends the last 5 frames progressively toward 100% clip B (20% -> 40% -> 60% -> 80% -> 100%). This catches any edge cases without being visible if the transition already completes properly.

**Individual fixes:**
- **vine_growth**: Rewritten with 35 vines (was 8), 22px radius (was 6), more frequent branching, faster growth. Uses a 2D arrival-time map instead of a 3D boolean mask for efficiency.
- **brick_wall_collapse**: Gravity increased 4x (2000 vs 500), fall starts earlier (0.35 vs 0.6 timing).
- **cell_division**: Non-checker cells now follow checker cells with a staggered delay, converging to full B.
- **smoke_reveal**: Mask ramps aggressively in the last 40% of time.
- **ember_glow**: Bright areas now transition to B in the second half.
- **spotlight_sweep**: Progressive fill added to the second half.
- **mercury_blobs**: Blob radius increased 50% (0.9x vs 0.6x screen size).
- **static_tuning**: Factor clamped to max 1.0.
- **pixelate_transition**: Block size allowed to reach 1 (no pixelation) at end.

---

## Polish Pass (10/03/2026)

### Source swap: Final Fantasy VII

The original FF7 longplay had a visible watermark. All five FF7 clips were re-downloaded from a clean source (`zOeZc1ap0Yc`), with new timestamps chosen for variety. The closing clip — a scene starting at 11:21:00 — was specifically selected to end the video on a memorable note.

### Clip replacements

Two clips showed loading screens instead of gameplay: `hp_00.mp4` (Harry Potter) and `tarzan_03.mp4` (Tarzan). Both were replaced with clips from actual gameplay sections — HP at 0:45:10 and Tarzan at 1:05:20.

### Closing clip logic

The assembler now forces `ff7_04` (the 11:21:00 clip) as the video's final clip. It's extracted from the shuffle pool, the remaining clips are shuffled normally, and then it's appended — with a check to avoid same-game consecutive at the join point.

### Channel ripple rewrite

The original `channel_ripple` transition was too chaotic — 180px max shift with ghost blending created visual noise at the midpoint. The rewrite uses a cleaner approach: 50px max shift with a bell-curve chromatic aberration (peaks at t=0.5) and a smooth crossfade underneath.

---

## The Pipeline

The final build system runs nine steps:

1. **Ensure directories** — create raw_clips/, normalized/, segments/, transitions_out/, temp/, output/
2. **Download clips** — yt-dlp grabs 5-8 second sections from YouTube longplays
3. **Normalize** — cropdetect + blur background fill + 1920x1080@30fps lossless encoding
4. **Collect & shuffle** — randomize order with no-consecutive-same-game constraint, persist in clip_order.json
5. **Render transitions** — 49 unique frame-by-frame effects with completion guarantee
6. **Extract segments** — trim clips to exclude transition overlap regions
7. **Build game audio** — extract audio from segments + render crossfade clips for transitions
8. **Assemble video** — concat demuxer joins segments and transitions into a lossless intermediate
9. **Final encode** — HEVC (hevc_nvenc, CQ 20) with game audio + background music mixed

Total build time for the full 50-clip video: ~14 minutes on an NVIDIA GPU.

---

## Numbers

- **12** PS1 games
- **50** gameplay clips (5-8 seconds each)
- **49** unique transitions (no two alike)
- **~1,900** lines of transition code
- **258.0** seconds final runtime (~4:18)
- **8** full rebuilds to reach the final version
- **0** black bars in the final video
