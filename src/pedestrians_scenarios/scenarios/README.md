# PedSynth++ Dataset Generation (`scenarios generate`)

Ego-vehicle ("free drive, front camera") scenarios with labelled pedestrians, generated in
CARLA **0.9.13**. Implementation: `free_drive_front_cam_v2_revision.py`, CLI: `cli.py`.

> The section [Changes in `fix/generation-bugs`](#changes-in-fixgeneration-bugs) lists what was
> fixed relative to `crossing_labels_fixed` and what it means for data generated before.

## Quick start

```bash
python -m pedestrians_scenarios scenarios generate \
  --type free_drive_front_cam_v2_revision \
  --outputs_dir /outputs/dataset \
  --dataset_mode \
  --weather_conditions clear_noon \
  --videos_per_weather 50 \
  --crossing_ratio 0.6 --sudden_crossing_ratio 0.25 --jaywalking_ratio 0.25 \
  --enable_lidar --enable_dvs \
  --yes --host localhost --port 2000 --tm_port 8000
```

Every video picks a random town (`Town01`–`Town07` without `Town04`, plus `Town10HD`) unless
`--town` is given. `--towns` is accepted but ignored in dataset mode.

### Exit codes and crash recovery

CARLA servers do crash eventually. When the server stops answering after 3 consecutive failed
videos, the batch stops, still writes the combined annotations, and exits with **code 3**. If the
server dies mid-call, the CARLA C++ client may abort the Python process instead (this cannot be
caught from Python). In both cases a job script should restart CARLA and run a top-up:

```bash
# sketch of a top-up loop for one weather
while true; do
  have=$(find "$OUT/$WEATHER" -name clip_complete.json | wc -l)
  [ "$have" -ge "$TARGET" ] && break
  start_carla; sleep 30
  python -u -m pedestrians_scenarios scenarios generate ... \
      --weather_conditions "$WEATHER" --videos_per_weather $((TARGET - have)) --yes
  stop_carla
done
```

A clip is complete only when `clip_complete.json` exists in its directory. Clips without it were
interrupted and can be deleted.

## Main options

| Option | Default | Meaning |
|---|---|---|
| `--type` | (required) | `free_drive_front_cam_v2_revision` |
| `--outputs_dir` | (required) | Output root |
| `--dataset_mode` | off | Batch mode: weather → random town per video |
| `--weather_conditions` | all 12 | `clear_noon cloudy_noon heavy_rain_noon soft_rain_noon foggy_noon clear_sunset rainy_sunset night_clear night_rainy night_foggy wet_noon dawn` |
| `--videos_per_weather` | 1 | Videos per weather condition |
| `--duration` | 30 | Seconds per video (randomized ±20% unless `--seed`) |
| `--fps`, `--width`, `--height`, `--fov` | 30, 1280, 720, 90 | RGB camera (DVS and the segmentation camera use the same) |
| `--enable_lidar`, `--enable_dvs` | off | Extra sensors |
| `--seed`, `--town` | random | Reproducible ablation runs |
| `--yes` | off | Skip the confirmation prompt for > 50 videos |
| `--reload_every N` | 0 | `client.reload_world()` after every N videos (0 = never) |
| `--num_pedestrians`, `--num_other_vehicles` | random 8–12 / 5–10 | Actor counts |
| `--ego_slowdown_pct` | random 15–35 | Ego speed reduction vs. the speed limit (%) |
| `--crossing_ratio` | 0.5 | Layer 1: share of pedestrians spawned as potential crossers |
| `--sudden_crossing_ratio`, `--jaywalking_ratio` | 0.25, 0.25 | Layer 2: split of potential crossers; the rest are normal crossers |
| `--distracted_ped_ratio` | 0.5 | Share of non-crossers tagged `distracted` |
| `--layer1` … `--layer4` | 1 | Ablation switches (allocation / behaviour split / mid-road jaywalkers / groups) |
| `--no_occlusion_check` | off | Use the old geometric visibility (no occlusion) |
| `--min_visible_px` | 30 | Minimum pedestrian pixels seen by the camera to be labelled |
| `--min_visible_ratio` | 0.05 | …and minimum share of its projected 3D box covered by them |
| `--save_instance_segmentation` | off | Also save the instance-segmentation frames |

## Output structure

```
<outputs_dir>/
├── dataset_summary.json                    # last run only
├── ALL_WEATHER_combined_labels.{json,csv}  # all weather dirs on disk
└── <weather>/
    ├── <weather>_combined_labels.{json,csv}  # all complete clips of this weather on disk
    ├── <weather>_metadata.json
    ├── <weather>_summary.json                # last run only
    └── <Town>/<YYYYmmdd-HHMMSS>/             # one clip
        ├── 000000.png …                      # RGB frames
        ├── lidar/000000.bin …                # float32 x,y,z,intensity (if --enable_lidar)
        ├── dvs/000000.npz …                  # events x,y,t,pol (if --enable_dvs; empty if no events)
        ├── instance_segmentation/000000.png … # if --save_instance_segmentation
        ├── labels.{json,csv}
        ├── sensor_metadata.json
        ├── layer_summary.json
        ├── front_cam_<fps>fps.mp4            # only if ffmpeg is on PATH
        └── clip_complete.json                # written last = clip is complete
```

All per-frame files share one index: `000123.png`, `lidar/000123.bin`, `dvs/000123.npz` and
`frame_id == 123` in the labels are the same simulation tick.

## Label format

One entry per (frame, visible pedestrian):

| Field | Meaning |
|---|---|
| `video_id`, `frame_id`, `pedestrian_id` | `pedestrian_id` is unique within a clip |
| `bbox` | `[x_min, y_min, x_max, y_max]` of the projected (amodal) 3D box, padded |
| `bbox_visible` | Tight box around the pedestrian pixels actually seen by the camera (`null` in fallback mode) |
| `visible_px`, `visibility_ratio` | Visible pixel count and `visible_px / projected box area` (−1 in fallback mode) |
| `crossing` | 1 when the pedestrian is within the driving lane (lane half-width + 0.2 m) |
| `crossing_point` | First frame with `crossing == 1` for this pedestrian, else its first visible frame; constant per pedestrian |
| `behavior_type` | `normal`, `distracted`, `potential_crosser`, `mid_road_jaywalker` (crossers become `normal` after finishing) |
| `distance_to_ego` | metres |
| `visible` | always `true` (only visible pedestrians are written) |
| `skeleton_keypoints` | currently empty (`SKELETON_KEYPOINTS = []`) |

Combined files additionally have `weather_type`, `video_index`, `global_video_id` (= clip
`video_id`), and `video_id` rewritten to `<weather>_<NNN>` (unique per weather directory).

### How visibility is decided

An instance-segmentation camera (`sensor.camera.instance_segmentation`) is mounted with exactly
the RGB camera's pose, resolution and FOV, so its pixels line up 1:1 with the saved images.
Pedestrian pixels (semantic tag 4) are grouped by instance id. In 0.9.13 the instance id is
**not** the actor id, so each instance is assigned to the walker whose projected 3D box it
overlaps best, with IoU votes accumulated over the frames (same method as
`carla-datagen/datagen/labels.py`). A pedestrian is labelled in a frame only if
`visible_px >= --min_visible_px` and `visibility_ratio >= --min_visible_ratio`. Pedestrians
hidden behind buildings, vehicles, poles or other pedestrians therefore get no label. To filter
more strictly later, use `visible_px` / `visibility_ratio`.

If the segmentation camera cannot be created, or a frame is missing, the old geometric heuristic
is used (camera frustum + box size, no occlusion). It is logged, and `sensor_metadata.json`
records which method was used (`sensors.visibility.method`).

## Changes in `fix/generation-bugs`

Branch base: `crossing_labels_fixed`. The cluster jobs ran that branch; `main` does not register
the `scenarios` command at all.

### CARLA stability

| Problem | Fix |
|---|---|
| `client.reload_world()` ran after **every** video, on top of the `load_world()` each video already does for its random town. After ~22 videos the server segfaulted inside the reload (`Signal 11`), and the client aborted with `TimeoutException`. | Periodic reload is off by default (`--reload_every N` to enable). The reload itself now switches to async mode first and only destroys leftover actors. |
| After a video the world stayed in **synchronous mode** with nobody ticking. The actor snapshot went stale, so the reload tried to destroy actors already destroyed (`failed to destroy actor … not found`, `sensor wasn't listening` in the `.err` log), and the next map load ran against a frozen world. | Cleanup ticks once and restores async mode. |
| After a server crash, every remaining video waited for its own 120 s timeout. | Stop after 3 consecutive failures if the server is dead; exit code 3. |
| Debris props from emergency scenarios were never destroyed. | Tracked and destroyed in cleanup. |

### Labels and sensors (these affect data generated before the fix)

| Problem | Fix |
|---|---|
| `_capture_frame_labels` was called **twice per frame**, so every label was duplicated and `frames_visible` doubled. | Called once. |
| Sensor data was taken as "oldest item in the queue", not "item of this tick". One late or dropped message shifted RGB/LiDAR/DVS against the labels for the rest of the clip; LiDAR/DVS had a 0.1 s timeout. | Data is matched to the simulation frame number. |
| Visibility ignored occlusion (geometric check only), so pedestrians behind buildings or cars were labelled "visible". | Instance-segmentation based visibility (see above), plus new fields `bbox_visible`, `visible_px`, `visibility_ratio`. |
| `crossing_point` changed along a track (first visible frame before crossing, real value after), and the crossing statistics averaged the wrong value (always ~0.0). | Back-filled to one value per pedestrian; statistics fixed. |
| LiDAR rotated at 20 Hz with 30 FPS ticks, so each frame covered only 240°. | `rotation_frequency = fps` (full sweep per frame). |
| A frame without DVS events produced no file (DVS only sends when there are events). | An empty `.npz` is written so the indices stay aligned. |
| `world.get_map()` (an RPC that re-downloads and parses the OpenDRIVE map) was called per pedestrian per frame. | Map cached once per episode (large speed-up). |

### Pedestrian behaviour

| Problem | Fix |
|---|---|
| `mid_road_jaywalker` pedestrians were never driven: they stood in the lane (and the ego braked for them for the whole clip) until the "stuck" logic sent them walking along the road. | They now use the crossing controller. Their target is also on the side they face (before, it was behind them). |
| A crossing ended only if the point 8 m from the lane centre was a sidewalk; on wider roads the pedestrian walked on forever. | The target is the actual far-side sidewalk. A crossing ends when the target is reached or passed, with a 20 s timeout. |
| Group followers waited forever once their leader had finished crossing. | Leader finished or gone counts as ready. |
| A stopped vehicle within 3 m of the crossing path (often the ego braking for that very pedestrian) blocked the pedestrian, and both waited forever. | Stopped vehicles block only if they are physically in the path (< 1.5 m). |
| The ego braked for anyone within 8 m and 5 m laterally, including sidewalk walkers. | Lateral limit of 2 m for that rule. |
| A failed walker-controller spawn shifted all following controllers onto the wrong walkers. | Pairs kept aligned. |
| Jaywalker ids (`len(states)+1`) could collide with other pedestrian ids. | Shared id counter. |

### CLI and configuration

- In dataset mode only a few options were forwarded to the scenario. `--sudden_crossing_ratio`,
  `--jaywalking_ratio`, `--distracted_ped_ratio`, `--ego_slowdown_pct`, `--num_other_vehicles`,
  `--vehicle_id` and the `--ped_*` options were **silently ignored**: the Layer-2 split was
  hard-coded to 50/25/25 and the ego slowdown was always re-randomized. All of them are forwarded
  and used now. Defaults are unchanged: 25 % / 25 % and random 15–35 %.
- `Town10HD` was never selected (the list contained `Town10`, which does not exist).
- New flags: `--reload_every`, `--no_occlusion_check`, `--min_visible_px`,
  `--min_visible_ratio`, `--save_instance_segmentation`.
- `cli_revision.py` was a diverging copy of `cli.py` (no `--yes`). It now just re-exports `cli.py`.

### Combined annotations and top-up runs

- Per-weather and `ALL_WEATHER_*` files are rebuilt from **all complete clips on disk**. Before,
  they contained only the clips of the current process: a top-up run overwrote earlier clips,
  `video_id` values repeated (`clear_noon_000` in every run), a crash before the end of a weather
  meant no combined file at all, and a single-weather job overwrote `ALL_WEATHER_*` with that one
  weather.
- `clip_complete.json` marks finished clips.

### Other modules

- `datasets/generate.py`: the no-CARLA fallback raised `NameError` instead of the intended error.
- `datasets/generators/generator.py`: undefined name in a validation error message.
- `karma/renderers/source_videos_renderer.py`: a static method `overlay_labels` shadowed the
  property of the same name, so the `overlay_labels=False` option was ignored.

### Data generated before this branch

- Labels are duplicated. Deduplicate on `(video_id, frame_id, pedestrian_id)`.
- Labels may be offset from the images by one or more frames wherever a sensor message was
  late. This cannot be repaired afterwards.
- "Visible" includes occluded pedestrians.
- Jaywalker behaviour is unrealistic (standing in the lane), and the ego is often stopped for long
  stretches.

Regenerating the data is recommended.

### Known limitations (not changed)

- The ego brakes by `apply_control` on top of the Traffic Manager autopilot, which may override it
  on the next tick.
- `behavior_type` of a crosser switches to `normal` after the crossing.
- Several jobs writing to the same `outputs_dir` at once race on `ALL_WEATHER_*` and
  `dataset_summary.json`.
- `free_drive_front_cam_v2.py` (the pre-revision generator) is unused and was not updated.
- None of this has been run against a live CARLA server yet. Run a short job (e.g.
  `--videos_per_weather 2 --save_instance_segmentation`) before a large one and check
  `labels.csv` against the frames.
