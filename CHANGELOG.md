# CHANGELOG

### 10/03/2026
* Fixed audio gaps during transitions: replaced silence stubs with crossfaded audio (fade-out of clip A's tail + fade-in of clip B's head)
* Added clip order persistence via clip_order.json with automatic cache invalidation when clip set changes
* Replaced all 5 FF7 clips with watermark-free source (zOeZc1ap0Yc)
* Replaced hp_00 and tarzan_03 (loading screens) with actual gameplay clips
* Rewrote channel_ripple transition: simpler chromatic aberration (50px max) + smoothstep crossfade
* Added global `_ensure_completion()` safety net for transitions + fixed 12 individual transitions for full last-frame coverage
* Fixed backwards color_threshold_wipe (mask was inverted, showing B→A instead of A→B)
* Implemented closing clip logic: ff7_04 (11:21:00) always placed last with no-consecutive-same-game guarantee
* Removed embedded black bars via automatic cropdetect for DBGT, FF7, and Spyro clips
* Created BTS.md documenting the full production journey
* Regenerated PS1_Anthology_v1.mp4 (258.0s / ~4:18, 50 clips, 12 games, 49 transitions, crossfaded audio)

### 09/03/2026
* Added 3 new games: The Smurfs, Rugrats: Search For Reptar, Muppet RaceMania (12 games total)
* Redistributed clips: FF7/Spyro 5 each, all others 4 each (50 total)
* Re-downloaded all prototype clips with proper source tracking (all 50 clips now have timestamps)
* Regenerated full video: PS1_Anthology_v1.mp4 (266.1s / ~4:26, 50 clips, 12 games, 49 transitions)
* Created SOURCES.md documenting all audiovisual sources (YouTube longplay URLs, timestamps, search queries)

### 08/03/2026
* Implemented 40 new transition effects (50 total) organized in 8 thematic groups: Liquid/Fluid, Geometric Cuts, Glitch/Digital, Shadow/Light, Mosaic/Tile, Warp/Distortion, Particle/Point Cloud, Organic/Natural
* Added shared helpers: _smoothstep, _polar_coords, _remap for warp/distortion transitions
* All 40 new transitions pass small-frame + full-resolution (1080p) render tests
* Fixed segment overlap: trimmed segments skip first/last TRANSITION_DURATION to avoid clip B "restarting" after transitions
* Added `Melancholia/PROCESS_STATUS.md` to track the strip-optimization workflow with resumable checkpoints, current metrics, and safe shutdown points

### 07/03/2026
* Started PS1 Anthology video project — prototype with 10 unique Python/numpy/PIL transitions
* Created full pipeline: config, utils, downloader, normalizer, transitions, assembler, build script
* Generated prototype: PS1_Anthology_proto_v1.mp4 (86.6s, 11 clips, 9/10 custom transitions + 1 cross-dissolve fallback)
* Fixed yt-dlp JS challenge updating to 2026.03.03; switched to --downloader ffmpeg --downloader-args for efficient section downloads
* Rewrote transitions to use live video sequences — both clips play during each effect (not static frames)
* Fixed bitplane_reveal: pre-caching 8×(45×1080×1920×3) int32 arrays caused ~8.5 GB allocation crash; switched to per-frame on-demand noise with deterministic seeds
* Added libx264 fallback in render_transition for NVENC 0xC0000005 crashes on specific pixel content
* Final prototype: 10/10 custom transitions fully rendered, both clips live throughout each
* Analyzed Melancholia prototype clip to pin down the target aesthetic: dark warm palette, slow fade-in, sparse cut structure, restrained loudness, and a steady ~117 BPM pulse
* Extracted one frame per second from the Melancholia prototype and generated a contact sheet to map its visual grammar: recurring blonde bride close-ups, dark interiors, water imagery, and a woods ending
* Built a first-minute Melancholia pipeline and rendered `Melancholia_first_minute_v1.mp4`: 5-layer composition, chronological film sampling, no source-clip reuse, continuous leftward strip motion, and intermittent circular inset over the first minute of `evening unfold`
* Re-rendered the Melancholia first minute with the prototype-style Kirsten Dunst opening shot, natural-speed clips, desynchronized lane motion, and low-volume center scene audio under `evening unfold`
* Reworked the Melancholia center-lane audio to use true scene-to-scene crossfades during the central handoffs, then regenerated both the main mix and the no-music variant
* Rebuilt the Melancholia center-audio bed as a sequential clip chain with preroll on incoming center clips, so scene audio can begin before the next central image appears and crossfade more naturally across block boundaries
* Restyled the Melancholia circular inset: the border now takes a dominant visible tone from the currently rendered scenes instead of plain white, and the circle mask was rebuilt with antialiased supersampling for a cleaner edge
* Smoothed the Melancholia circle-border color over time so it follows the visible palette with gentle transitions instead of abrupt frame-to-frame color jumps
* Repositioned the Melancholia circular inset to the exact center of the frame and added a very slight smooth leftward drift while it is visible
