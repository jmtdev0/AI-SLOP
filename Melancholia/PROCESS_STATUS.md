# Melancholia V2 Process Status

Last update: 08/03/2026

## Goal

Improve the top and bottom letterbox strips so they show clearer, more relevant visual information than the current random-like selection, while preserving the chronological feel of the film.

## Current State

Status: in progress

What is already done:
- Full-song v1 exists and is verified.
- A strip optimizer has been integrated into the Melancholia pipeline.
- The optimizer now evaluates strip candidates using focus, contrast, exposure, edge density, and human-presence heuristics.
- The renderer already supports per-clip strip crop ratios.
- The extractor now validates clip reuse using an extraction manifest, so changed source timings are not silently reused from stale files.

What is not finished yet:
- The v2 optimizer is still too aggressive in how far it moves some strip clips.
- A final v2 plan has not been frozen yet.
- There is no final v2 render yet.

## Latest Measured Result

Current optimizer report file:
- `Melancholia/temp/strip_optimization_report_v2.json`

Latest known summary:
- Average strip score before optimization: `0.5262`
- Average strip score after optimization: `1.4192`
- Net improvement: `+0.8930`
- Strip replacements currently performed: `68`

Interpretation:
- The optimizer is clearly improving readability.
- The current pass is probably over-moving strips in time.
- Next work is not to invent a new system, but to reduce temporal drift while keeping most of the score gain.

## Safe Checkpoints

### Checkpoint 0 — Baseline preserved
Status: done

Exit criteria:
- `Melancholia/output/Melancholia_evening_unfold_full_v1.mp4` exists.
- The current v1 output remains untouched as fallback.

Safe shutdown after this checkpoint:
- Yes.

### Checkpoint 1 — Optimizer integrated
Status: done

Exit criteria:
- Optimizer code exists.
- Renderer accepts `strip_crop_ratio` per strip clip.
- Extraction manifest logic exists.

Artifacts:
- `Melancholia/optimizer.py`
- `Melancholia/renderer.py`
- `Melancholia/extractor.py`

Safe shutdown after this checkpoint:
- Yes.

### Checkpoint 2 — Drift tuning pass stabilized
Status: in progress

Goal:
- Keep most of the strip score improvement.
- Reduce aggressive temporal relocations.

Target outcome:
- Keep `average_after` clearly above baseline.
- Reduce replacements to a more editorially acceptable range.

Completion criteria:
- A new optimizer pass is accepted as balanced.
- `Melancholia/temp/strip_optimization_report_v2.json` reflects that accepted pass.

Safe shutdown after this checkpoint:
- Yes, if the accepted report exists and this file is updated.

### Checkpoint 3 — Final v2 plan frozen
Status: pending

Goal:
- Save the accepted strip decisions into the v2 timeline plan.

Completion criteria:
- `Melancholia/temp/full_song_plan_v2.json` exists.
- The file contains final `source_start_s` and `strip_crop_ratio` values for the accepted strip clips.

Safe shutdown after this checkpoint:
- Yes.

### Checkpoint 4 — Source clip extraction synced with v2 plan
Status: pending

Goal:
- Ensure all extracted clips match the final v2 plan.

Completion criteria:
- `Melancholia/temp/extraction_manifest_v2.json` exists and matches the current plan.
- Any stale extractions have been replaced.

Safe shutdown after this checkpoint:
- Yes.

### Checkpoint 5 — Silent v2 composition rendered
Status: pending

Goal:
- Render the full silent v2 image sequence as a video file.

Completion criteria:
- `Melancholia/temp/melancholia_full_song_silent_v2.mp4` exists.
- File is non-empty and duration is approximately correct.

Safe shutdown after this checkpoint:
- Yes.

### Checkpoint 6 — Final v2 encode completed
Status: pending

Goal:
- Produce the final v2 output with audio.

Completion criteria:
- `Melancholia/output/Melancholia_evening_unfold_full_v2.mp4` exists.
- Duration matches the song within a small tolerance.

Safe shutdown after this checkpoint:
- Yes.

### Checkpoint 7 — Final review pass
Status: pending

Goal:
- Confirm the new strips are actually better, not just numerically better.

Review focus:
- Faces and readable human presence in strips.
- Avoid strips dominated by feet, walls, grass, floor, or pure texture.
- Avoid excessive chronology jumps that feel arbitrary.

Completion criteria:
- Manual review says v2 is preferable to v1.

Safe shutdown after this checkpoint:
- Yes.

## Resume Rules

If work stops unexpectedly, resume from the highest completed checkpoint.

Resume logic:
- If only Checkpoint 1 is complete: continue optimizer tuning.
- If Checkpoint 2 is complete: freeze the v2 plan.
- If Checkpoint 3 is complete: run extraction sync.
- If Checkpoint 4 is complete: run the silent render.
- If Checkpoint 5 is complete: run final encode.
- If Checkpoint 6 is complete: do visual review and decide whether v2 is approved.

## Current Bottleneck

The bottleneck is not full brute-force evaluation of every frame in the film.

The real bottleneck is:
- testing bounded candidate positions for each strip clip,
- scoring several crop positions per candidate,
- checking whether improvements are worth the chronology drift they introduce,
- then rerendering the full 1080p composition once the plan is frozen.

## Next Action

Immediate next step:
- Finish Checkpoint 2 by tuning the drift penalty until the strip improvements remain strong without so many aggressive clip relocations.

After that:
- Freeze `full_song_plan_v2.json`
- Sync clip extraction
- Render silent v2
- Encode final v2

## Update Protocol

Whenever a checkpoint is completed, update this file with:
- the new checkpoint status,
- any new artifact path created,
- any change in the estimated remaining time,
- any blocker discovered.