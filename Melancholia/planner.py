"""Timeline and source allocation planner for Melancholia."""

from config import (
    CIRCLE_CLIP_DURATION,
    CIRCLE_LOCAL_END,
    CIRCLE_LOCAL_START,
    FINAL_IMPACT_DURATION,
    FINAL_IMPACT_END,
    FIRST_CENTER_PROTOTYPE_START,
    REGULAR_BLOCK_DURATION,
)


MANUAL_STARTS = {
    (0, "center_out"): FIRST_CENTER_PROTOTYPE_START,
}


def _show_circle(block_index: int, block_duration: float) -> bool:
    """Return True when a composition block should show the circular inset."""
    return block_index % 2 == 1 and block_duration >= (CIRCLE_LOCAL_END + 0.25)


def _role_specs(block_index: int, block_duration: float) -> list:
    specs = [
        {"role": "top_out", "source_duration": block_duration},
        {"role": "center_out", "source_duration": block_duration},
        {"role": "bottom_out", "source_duration": block_duration},
    ]
    if _show_circle(block_index, block_duration):
        specs.append({"role": "circle", "source_duration": CIRCLE_CLIP_DURATION})
    specs.extend(
        [
            {"role": "top_in", "source_duration": block_duration},
            {"role": "center_in", "source_duration": block_duration},
            {"role": "bottom_in", "source_duration": block_duration},
        ]
    )
    return specs


def build_plan(film_duration: float, song_duration: float) -> dict:
    """Build the full-song source and timeline plan."""
    target_film_end = min(FINAL_IMPACT_END, film_duration)
    ending_start = max(target_film_end - FINAL_IMPACT_DURATION, 0.0)
    main_duration = max(song_duration - FINAL_IMPACT_DURATION, 0.0)

    block_durations = []
    remaining = main_duration
    while remaining > 0.0001:
        duration = min(REGULAR_BLOCK_DURATION, remaining)
        block_durations.append(duration)
        remaining -= duration

    blocks = []
    pending = []
    timeline_cursor = 0.0
    for block_index, block_duration in enumerate(block_durations):
        block_start = timeline_cursor
        block_end = block_start + block_duration
        for spec in _role_specs(block_index, block_duration):
            pending.append(
                {
                    "block_index": block_index,
                    "role": spec["role"],
                    "source_duration": spec["source_duration"],
                    "render_start_s": block_start,
                    "render_end_s": block_end,
                }
            )
        blocks.append(
            {
                "block_index": block_index,
                "kind": "composition",
                "start_s": round(block_start, 3),
                "end_s": round(block_end, 3),
                "duration_s": round(block_duration, 3),
            }
        )
        timeline_cursor = block_end

    total_source_duration = sum(item["source_duration"] for item in pending)
    coverage_end = ending_start
    gap_count = max(len(pending) - 1, 1)
    gap = max((coverage_end - total_source_duration) / gap_count, 0.5)

    cursor = 0.0
    clips = []
    clip_counter = 1
    for item in pending:
        default_start = cursor
        start_s = MANUAL_STARTS.get((item["block_index"], item["role"]), default_start)
        end_s = min(start_s + item["source_duration"], coverage_end)
        actual_duration = end_s - start_s
        clip_id = f"clip_{clip_counter:03d}_{item['role']}"
        clips.append(
            {
                "clip_id": clip_id,
                "block_index": item["block_index"],
                "role": item["role"],
                "source_start_s": round(start_s, 3),
                "source_end_s": round(end_s, 3),
                "source_duration_s": round(actual_duration, 3),
                "render_start_s": round(item["render_start_s"], 3),
                "render_end_s": round(item["render_end_s"], 3),
                "render_duration_s": round(item["render_end_s"] - item["render_start_s"], 3),
                "path": f"extracted/{clip_id}.mp4",
            }
        )
        clip_counter += 1
        cursor = default_start + item["source_duration"] + gap

    ending_block_index = len(blocks)
    final_clip_id = f"clip_{clip_counter:03d}_center_final"
    clips.append(
        {
            "clip_id": final_clip_id,
            "block_index": ending_block_index,
            "role": "center_only",
            "source_start_s": round(ending_start, 3),
            "source_end_s": round(target_film_end, 3),
            "source_duration_s": round(FINAL_IMPACT_DURATION, 3),
            "render_start_s": round(main_duration, 3),
            "render_end_s": round(song_duration, 3),
            "render_duration_s": round(FINAL_IMPACT_DURATION, 3),
            "path": f"extracted/{final_clip_id}.mp4",
        }
    )

    blocks.append(
        {
            "block_index": ending_block_index,
            "kind": "ending",
            "start_s": round(main_duration, 3),
            "end_s": round(song_duration, 3),
            "duration_s": round(FINAL_IMPACT_DURATION, 3),
        }
    )

    circle_blocks = []
    for block in blocks:
        roles = {
            clip["role"]: clip
            for clip in clips
            if clip["block_index"] == block["block_index"]
        }
        block["roles"] = roles
        if block["kind"] == "composition" and "circle" in roles:
            block["circle_window_s"] = [round(CIRCLE_LOCAL_START, 3), round(CIRCLE_LOCAL_END, 3)]
            circle_blocks.append(block["block_index"])

    return {
        "render_duration_s": round(song_duration, 3),
        "song_duration_s": round(song_duration, 3),
        "film_duration_s": round(film_duration, 3),
        "film_target_end_s": round(target_film_end, 3),
        "film_coverage_end_s": round(coverage_end, 3),
        "ending_start_s": round(ending_start, 3),
        "allocation_gap_s": round(gap, 3),
        "circle_blocks": circle_blocks,
        "blocks": blocks,
        "clips": clips,
    }