# SpatialView (EXP)

[中文](SpatialView.md) · [Component manual](USAGE.md#spatial-view) · [Public assets and licenses](../THIRD-PARTY.md#spatial-demo) · [Validation log](superpowers/plans/spatial-progress.md)

SpatialView embeds a native Qt 3D viewport in a QWidget application. It can combine point clouds, scans, trajectories, articulated meshes and Gaussian splats. For a static cloud, only the first example is required. The Demo indexes the public types, methods, signals and fields under **高级组件 → 图形与节点 → SpatialView 空间视图（EXP）→ 接口参考**. Search by English API name.

## Open the workbench

Run `uv run --locked main.py` at the repository root and search for `SpatialView`. Pick any scene in the [download and setup guide](DEMO-DATA.en.md#spatial). Save the stairs or robot ZIP in `data/spatial/` and museum models in `data/spatial/splats32k/`. Select the scene and click **重新读取** (Reload). The first paged map load creates a local cache. The Demo and tests work offline. Missing files leave the view empty. The library contains no sample files or dataset readers.

To reproduce the [README gallery](screenshots/gallery_dark.png), use the [pinned list of 225 models and batch download command](DEMO-DATA.en.md#gallery). Two distinct model IDs are enough to try **展墙** (Gallery) and **查看全部** (Show all).

| Mode | Try it | Interpretation |
| --- | --- | --- |
| Map | Switch between the fused map and individual scans. Expand the timeline, step between stations, introduce lag or interrupt the stream. | Stations come from the file. The Demo compresses time and interpolates motion between stations. |
| Digital twin | Select a model, follow it, inspect parts and sensors, preview a target and observe the response. | The Demo simulates joints, motion and acknowledgements locally. |
| Gaussian splats | Rotate one item and adjust opacity. Switch to 展墙, choose 查看全部 to see the complete wall, then select an item to focus it. | Reconstructed appearance has no reliable physical scale. Supply trusted geometry for measurement. |

## 1. Show a point cloud

```python
from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import CloudBlock, FrameMeta, SpatialScene

def make_view(parent, xyz, source, session):
    view = SpatialView(parent)
    meta = FrameMeta(source=source, session=session)
    view.activate_session(source, session)
    points = CloudBlock.from_xyz("points", xyz, revision=1)
    view.set_scene(SpatialScene(meta, revision=1, clouds=(points,)))
    view.set_config(point_size=2, color_mode="height", read_only=True)
    view.fit_scene()
    return view
```

Pass absolute N×3 coordinates in metres. Build immutable blocks on a worker for large inputs. Call QWidget methods on the GUI thread. In the direct `CloudBlock` constructor, `xyz` is local to `origin`. The `from_xyz` factory subtracts a double-precision origin before storing float32 coordinates. It removes invalid rows from all columns together. Use `source_id(row)` to find an original point. Optional columns include `intensity`, `rgb`, `ring`, `label`, `source_ids` and `time_offset_ns`. Use `source_offset` when rows have consecutive IDs.

- Coordinates are right-handed. On a vehicle, X points forward, Y left and Z up. Use radians, **xyzw** quaternions and column vectors. A transform maps its child frame into its parent. To change the fixed frame, call `reset_stream()` and `set_config(fixed_frame=...)` before starting another session.
- Point diameters range from 1 to 32 physical pixels. Choose `height`, `intensity`, `rgb` or `mono`. The theme provides a five-stop ramp. Pass three or five custom `colors`, or set increasing `height_range` and `intensity_range` pairs. Empty sequences reset the overrides.
- Use `set_layer_visible(name, visible)` to show or hide layers. With `set_depth_range((lo, hi))`, zero is the view centre and positive distances extend towards the viewer in metres. Pass `None` to clear clipping.
- Use `set_texts({"empty": "Waiting for points"})` for per-view text, or provide the `spatial.*` keys via UIKit's `set_translations`. Preserve format placeholders. The accessible description includes source status, selection, measurements and freshness changes.

## 2. Navigate and measure

| Input | Effect |
| --- | --- |
| Middle or left drag | Orbit around world Z and the camera right axis, including across the poles |
| Shift + middle or left drag, or right drag | Pan in logical pixels |
| Wheel, Ctrl + middle drag, two fingers | Zoom about the cursor or gesture centre. Two fingers also pan. |
| Middle click on geometry, middle click on empty space, C | Pin a world pivot or clear it |
| Left click, period, F, R | Select, focus, follow, reset |
| M, Esc | Measure, cancel the current gesture or leave a tool |
| Space, left and right arrows | Ask the host to toggle playback or step between actual samples |

Use `set_navigation(sensitivity=1, reverse_wheel=False)` with sensitivity 0, 1 or 2. Pass `"orbit"`, `"top"`, `"follow"` or an immutable `Camera` to `set_camera`. Use `set_follow_target("arm")` to track the world origin of a part and enter follow mode with `set_camera("follow")` or F. Call `set_follow_target()` to track the main pose again. An unknown ID returns `False` and preserves the current binding. A missing target holds the last trusted view until recovery. A new session clears the binding. The origin for `camera.project(point)` and `pick(x, y)` is the top left of the viewport in logical pixels. Do not multiply by the device pixel ratio.

Use `set_tool("select")` for selection. Handle `None` in `selection_changed`. An object list can call `select_object(object_id, focus=True)`. Choose `set_tool("measure")` for geometry or `set_tool("ground", plane_z=z)` for a horizontal plane. Nearly parallel rays cannot be used for ground picks. The `measurement_finished` signal provides both endpoints, spatial and horizontal distances and signed height change. Keep the source, session, sample time, revisions and original indices. Wait for leaf geometry before committing a coarse pick. Gaussian appearance alone cannot establish distances or collisions.

An anchor or completed measurement can survive an unrelated map update. The viewer checks the identity of the source block and the world transform of each endpoint. When the geometry still matches, `view.measurement` reflects the new revision. Results already emitted to the host remain unchanged. Pick again after replacing the source block, moving the measured triangle, closing a loop, losing synchronization or changing runtime mode.

## 3. Stream, update and replay

```python
from InstructionX_UIKit.spatial import FrameMeta, RuntimePolicy, SpatialFrame

def connect_stream(view, pose_limit_ns, scan_limit_ns):
    view.set_runtime_policy(RuntimePolicy(
        mode="live", synchronized=True,
        pose_age_ns=pose_limit_ns, scan_age_ns=scan_limit_ns,
    ))
    return view.open_inbox(capacity=128)

def publish(inbox, source, session, revision, sequence, now_ns,
            pose, pose_ns, scans, scan_ns):
    meta = FrameMeta(source=source, session=session, sequence=sequence)
    return inbox.publish(SpatialFrame(
        meta, now_ns, revision, pose=pose, pose_stamp_ns=pose_ns,
        scans=tuple(scans), scan_stamp_ns=scan_ns,
    ))
```

This example assumes source timestamps have been aligned to the local monotonic clock. Use integer nanoseconds for `*_ns`. The separate `FrameMeta.received_at` and `ttl_s` fields use seconds. When the clocks cannot be compared, use `synchronized=False`. Then `age_ns` is unavailable and `received_age_ns` and TTL can indicate time since receipt. Reusing a scan requires retaining its block and original sample timestamp. Pass an empty tuple for missing scans. Check `source_state_changed` and `source_states()` separately for pose and scan. The last trusted pose can remain visible while stale.

1. On the GUI thread, activate the same source, session, epoch and clock ID as the scene. Open an inbox and pass it to the producer. Call `publish` from the producer. The inbox retains the latest complete dynamic frame and orders map deltas and `SpatialEvent` messages in separate queues. Handle a false return explicitly, particularly for alarms and resynchronization. The GUI thread may call `set_frame` directly. A single queued notification wakes the viewer when the inbox fills. While hidden the viewer defers consumption until it becomes visible. When `received_at` is absent, each channel uses the first publication of its sample for expiry. Direct `set_frame` calls use local receipt time.
2. A `SceneDelta` needs the current `base_revision` and strictly newer revisions for replaced blocks. Use `apply_delta` for atomic updates and `loop_closure=True` at a loop closure. The next frame must reference the new scene revision. When the same update contains both, use `inbox.publish(frame, delta=change)` to prevent a gap between the map and its pose or scan. The pair must match in session, clock and revision. The frame time must be at least the map time. A rejected pair queues neither item. A full queue or a revision gap still requires resynchronization. The viewer consumes deltas in order and retains the latest complete frame. Pairing covers admission only. Scene and transform validation still runs on the GUI thread. Loss of synchronization cancels pending page requests and invalidates late deliveries. On `resync_requested`, provide an authoritative complete snapshot and reopen a closed inbox.
3. Supply `TransformSample` values covering the sample times. On a worker, deskew raw scans with `TransformTree.deskew` before they reach the widget. Missing links, extrapolation and excessive gaps are rejected. Use `Route` for paths, `trajectory()` for segmented history and `path_deviation()` for deviation from a plan. `RuntimePolicy.history` bounds the trail to the latest 4096 samples by default. A correction to the latest sample in the same segment replaces its coordinates in place. Outages and loop closures separate segments. Set `track=False` on a `SpatialFrame` to update the pose without adding a sample.
4. For replay choose `RuntimePolicy(mode="playback")`. Advance the clock explicitly with `set_frame(frame, now_ns=cursor_ns)` and `refresh_sources(cursor_ns)`. When seeking, changing sources or rolling back time, increment the epoch or start another session and supply its scene. Handle `previous`, `next` and `toggle` from `playback_requested`. The host owns files, the timeline, playback speed and buffering.

## 4. Assemble a digital twin and handle intents

A `MeshAsset` contains vertices, triangle indices and optional colours and normals. Reuse geometry from multiple `Entity` instances by `mesh_id`. Set `tracked=True` on a moving root. Child parts name their `parent` and can have a `Joint` or `Sensor`. Use radians for rotation and metres for translation. Each frame can specify either `joint_values` or `part_poses`. A pose in `part_poses` is absolute in the fixed frame. It overrides that part's parent transform and its children inherit it. A part pose alone leaves the main pose missing and cannot authorize an intent. The `parts` channel in `source_states()` uses the frame timestamp and `pose_age_ns`. During an outage, affected tracked parts keep their last trusted position and timestamp. Query `diagnostics()["missing_meshes"]` to identify placeholders.

The view starts read-only. For a simulation, set `mode="simulation"`, disable `read_only`, provide a valid fresh pose and call `authorize_intents(context, object_id, valid_until_ns=..., timeout_ns=...)`. The first time is an absolute monotonic deadline. The second is a duration per request. Use `set_tool("target")` or `preview_pose` to draft a target. Undo with Ctrl + Z and submit explicitly with Enter or `submit_intent()`. Live mode requires additional permission and a verifiable expiry. Playback disallows requests.

The `pose_requested` and `action_requested` signals only convey intent. The host must validate the grant, session, device generation, scene, object and deadline and enforce interlocks. Call `resolve_request` to report accepted, executed, rejected or conflict. Only a newer observed `snapshot` with matching `observed_request` and `observed_object` can confirm applied. Focus loss, revocation, expiry, stream loss, device reset or mode change can invalidate a request. Keep controllers, retries and watchdogs independent of GUI and GPU progress.

## 5. Page a large scene

```python
from InstructionX_UIKit.spatial import PagingPolicy, SceneIndex

def page(view, metadata, version, enqueue, cancel):
    view.blocks_requested.connect(enqueue)
    view.blocks_cancelled.connect(cancel)
    index = SceneIndex(tuple(metadata), version=version)
    view.set_scene_index(index, policy=PagingPolicy(error_px=2))
    view.fit_scene()

def deliver(view, request, block):
    pair = [(request, block)]
    if request.info.kind == "gaussian":
        return view.submit_gaussian_blocks(pair)
    return view.submit_cloud_blocks(pair)
```

- Describe each block with `BlockInfo`. Include world bounds, element count, kind, hierarchy, revision, error and bytes per element. A parent contains its children and provides coverage until they are ready. Use IDs distinct from the direct scene. Set `error_px=0` to request leaves. Mark priority regions with `set_hotspots`. The host chooses coarse representatives. Preserve original points on silhouettes, thin poles and stair corners, and map them with `source_ids`. Uniform decimation by file order can leave diagonal edges undersampled at the same point budget.
- The `enqueue` callback receives a batch. Read and verify files on a worker. Keep the original `BlockRequest` and invoke `deliver` on the GUI thread through a queued Qt signal. Changes in camera, viewport, clock, device or revision invalidate old requests. Report read failures with `fail_block` and use `retry_blocks()` after recovery. Cancel work on scene changes. Keep file I/O outside paint callbacks.
- Camera, layer and viewport changes queue a new page plan. With an index attached, check `diagnostics()["pages"]`. When `plan_pending` is true, wait for the queued or running plan before interpreting the visible counts, even if `pending` is zero. The latter counts outstanding read requests. Hiding the view suspends planning. Check again when the view becomes visible.
- For fast navigation, set `PagingPolicy(prefetch_bytes=48 << 20)`. This optional limit uses the remaining resident budget after visible pages and refinements, with a default of zero. Offscreen coarse roots and their dependencies load in index order and stay out of the draw list. Real-time mode stops prefetching under pressure. Compare `prefetch` and `prefetch_ready` in `diagnostics()["pages"]`. To keep coverage when jumping between regions, reserve space for the full coarse level and wait for warmup.
- Size `resident_bytes`, `dynamic_reserve`, `max_pending`, `upload_bytes` and `upload_ns` for the actual format. Allow separate headroom for temporary allocations. Quality is fixed by default. Only the explicit `quality="realtime"` policy lets `report_pressure` relax refinement away from hotspots. Pass `True` to raise the load level or `False` to lower it by one step, between 0 and 4. The viewport and accessibility description report nonzero levels. Under `diagnostics()["pages"]`, `pressure` is the current level and `degraded_ns` counts time at nonzero levels for this index session, including completed intervals after switching back to fixed quality. Actual detail depends on visible levels and hotspots.

## 6. Gaussian splats, devices and diagnostics

`GaussianBlock` takes local centres, three positive linear scales, xyzw quaternions, linear opacity and real spherical harmonic coefficients with shape N×C×3 where C is 1, 4, 9 or 16. The host converts any log scales, quaternion ordering and opacity encoding in its PLY files. For RGB data use `GaussianBlock.from_rgb`. Splat coordinates must already be in the fixed frame. Supply them in `SpatialScene.gaussians` or through paging.

Qt selects the desktop QRhi backend. The compute path bins into 16×16 physical pixel tiles, sorts by depth and composites against opaque geometry. Use `set_gaussian_policy` for tile record capacity, thresholds and opacity. Record demand can rise sharply on close-ups. Check overflow, invalid data and software fallback explicitly.

| Entry | What to inspect |
| --- | --- |
| `diagnostics()` | Active backend, device generation, DPR, failure reason, revision, rejected frames, queues and source states |
| `["pages"]` | Target, visible and resident elements, gaps, failures, exhaustion and evictions |
| `["gaussians"]` | `contribution_version` identifies the frame measured asynchronously. `tile_histogram` has 33 entries. Bucket 0 counts empty tiles. Bucket i counts list lengths from 2ⁱ⁻¹ through 2ⁱ−1. N source elements, R resident elements, V projected participants, K tile records, longest list, pixel contributions and overflow |
| `["last_submission"]` | Session, scene, camera and device revisions, physical size, sample times and quality. Hidden scans have no timestamp. Frozen poses keep the last trusted sample time. Optional `last_completed_gpu_ms` describes the [most recently completed GPU frame](https://doc.qt.io/qt-6/qrhicommandbuffer.html#lastCompletedGpuTime), which may precede this submission. |
| `frame_submitted` | Qt submission information. Display rate and age require a unique match to platform display events. |

Call `on_ui_deactivated()` and `on_ui_activated()` for custom page lifecycles. Normal hide and show events are handled automatically. Use `rebuild_surface()` after a device change if necessary. The software path supports reference images and fallback. Gaussian refresh rate is informational. Image quality, coverage, resource usage and interaction are checked separately. See the [validation log](superpowers/plans/spatial-progress.md) for measured coverage.
