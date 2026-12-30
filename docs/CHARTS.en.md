# Working with charts

[中文](CHARTS.md) · [UIKit manual](USAGE.md) · [Browse the atlas](#atlas-index)

Start with **038 Range band** to compare measurements with an expected interval. To read a profile across a surface, try the **science** workbench. Each atlas entry lets you play a sequence, inspect its input, and copy a runnable Python program.

| [Atlas in light mode](screenshots/chart_atlas_light.png) | [Surface in dark mode](screenshots/chart_surface_dark.png) |
| --- | --- |
| ![Browse charts by use case](screenshots/chart_atlas_light.png) | ![Surface with view navigator](screenshots/chart_surface_dark.png) |

## Find an example

Follow the [setup instructions](../README.en.md) for Python 3.14 and the pinned PySide6 6.12.0. Run these commands from the repository root. Use `--no-sync` with an environment you have already installed.

```shell
uv run --no-sync main.py
uv run --no-sync python -m demo.chart_lab atlas --entry 038
uv run --no-sync python -m demo.chart_lab atlas --entry surface3D --dark
uv run --no-sync python -m demo.chart_lab science
```

Open **高级组件 → ChartWidget** in the Demo. The left pane lists 120 entries in 12 categories. Select a name to work with the chart on the right. You can search by number, Chinese title, English key, or option. For example, type `line showSymbol` and press Enter to jump to the marker controls.

### Try the line chart

1. Choose **062 Line**. The dashed blue line shows the plan. The measured values start as a solid green line. The screenshot above also uses endpoint markers, smoothing, a gradient fill, and threshold colors. The first row under the chart controls the selected chart. The second row contains playback, style presets, and PNG export.
2. Under **实测线** (measurements), set **标记** (markers) to **仅首尾** (endpoints). These labels track source indices 0 and 96. Switch to **全部测点** to change the shape and size of every marker, or choose **仅末值** to label the last value. The **折线** menu in the playback row lets you switch directly between examples, including a smooth curve and a stepped line.
3. Open **特性** (features) and search for `showSymbol`, `lineStyle.width`, or `markArea`. Select **调节此项** to jump to a control. Choosing a gradient also enables the area fill. Check **只看已修改** to review your changes and reset one or all of them.
4. Hide the plan by clicking the legend. To select a range, choose **刷选 → 淡化框外** and drag across the plot. Use **配置** for the setup code, **脚本** for a runnable program, and **数据** to inspect the input. The script includes the current styles, playback position, and selection. After a partial update, it generates a full frame at the current time without replaying the patch history.
5. **显示选项** (display) shows the settings that apply to the chart. Depending on the example, you can toggle tooltips, compare values at the same position, hide the legend, or turn off axes and grid lines. For 3D charts, the axis box and ticks have separate controls.
6. Choose **独立窗口** to open a second copy with its own controls. The 30 Hz and 60 Hz choices set the target data update rate. Use **单步**, **局部修订**, and **重连** to step forward, apply a patch, and reconnect.

### Compare views and explore large datasets

- Hover over the pie chart to match each sector to its workshop, color, and consumption. Click a data item in the correlation matrix, heatmap, 3D surface, 3D bar chart, or 3D waterfall to see the corresponding scatter plot, time comparison, profile, overhead heatmap, or spectrum.
- **参数示例** keeps the original 27 examples and links each one to its chart. Under **性能演示**, choose **巨量数据与实时流** for large arrays and live data or **16 图同屏** for a grid of charts. Try **500 万** (five million points), switch to the 128-point window, and select **自动** for markers. The full input stays in memory while you inspect a smaller range.
- Open **工作台** for the five linked examples below. You can also replace `science` in the last command with any key in the table.

| Workbench | Try this |
| --- | --- |
| `monitor` | Click a latency bin and compare its samples with the reference band. |
| `engineering` | Move the cursor over the waveform to read a spectrum at that instant. |
| `business` | Select a Gantt bar to inspect dates and project progress. |
| `finance` | Zoom the price chart and read volume in the same trading session. |
| `science` | Rotate the surface, move the section, and read the response along the path. |

## Your first chart

Run this program as written. To try the remaining snippets, insert them in order just before `sys.exit(app.exec())`. Call `show()` for a separate window or add the widget to an existing application and layout. The Demo and the examples below supply the sample data.

```python
import sys
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit.charts import ChartWidget

app = QApplication.instance() or QApplication(sys.argv)
ThemeManager.instance().apply(app)
chart = ChartWidget()
chart.set_option({
    "animation": False,
    "chartStyle": {"preset": "monitor"},
    "tooltip": {"trigger": "axis"},
    "xAxis": {"type": "value", "min": 0, "max": 3},
    "yAxis": {"type": "value", "min": 0, "max": 12},
    "series": [
        {"name": "Band", "type": "rangeArea", "frameGroup": "run",
         "data": [[0, 3, 7], [1, 4, 9], [2, 3, 8], [3, 5, 11]]},
        {"name": "Sample", "type": "line", "frameGroup": "run",
         "data": [[0, 5], [1, 7], [2, 6], [3, 8]]},
    ],
})
chart.resize(920, 480)
chart.show()
sys.exit(app.exec())
```

Call `ChartWidget.validate_option(option)` to check the schema and extensions before mounting. Each series also validates its data on load. Omitting `schema_version` selects version 1. Use `set_option` to replace a chart. `update_option` merges configuration and replaces the entire `series` list if present. To change one line, use `chart.update_series("Sample", {"lineStyle": {"width": 3}})`. Give each series a unique name or use its index. Supply the full configuration to change a type, name, or coordinate system.

### Style, readings, and localization

- Omit `chartStyle` to retain the original appearance. Choose `analysis`, `monitor`, or `report` for `chartStyle.preset` and `semantic` or `distinct` for `chartStyle.palette`. Use `itemStyle`, `lineStyle`, and `areaStyle` on individual series. Where supported, provide styles for `emphasis`, `select`, and `blur`. Visibility and selection have separate setters, `set_series_visible` and `set_series_selected`.
- Supply localized `title.text`, series names, categories, units, table headers, and navigator labels. When names change, update references to them as well. A `time` axis takes Unix milliseconds. `timeZone` defaults to `UTC` and `timeFormat` uses Qt syntax. A `log` axis requires positive values.
- Use `item_at(pos)` for screen coordinates and `probe(x, y, series=...)` for a field reading. Use `dataIndex` to find the original sample. Enable `keyboardNavigation` for arrow keys, Home, and End on supported charts. Read `focused_item()` and connect to `item_clicked`, `selection_changed`, `cursor_changed`, and `view_range_changed` as needed.

## Update data

### Keep related series together

Both series share a `frameGroup`. Replace the whole frame, then change the last row. The half-open interval `[start, end)` includes the start and excludes the end. Keep the same number of rows. The last sample should now read 10, with bounds of 4 and 11.

```python
from time import monotonic_ns

ok = chart.submit_frame(
    {"Band": [[0, 4, 8], [1, 3, 9], [2, 2, 7], [3, 4, 10]],
     "Sample": [[0, 6], [1, 8], [2, 4], [3, 9]]},
    sequence=1, timestamp_ns=monotonic_ns(),
)
assert ok
ok = chart.patch_frame(
    {"Band": {"start": 3, "end": 4, "rows": [[3, 4, 11]]},
     "Sample": {"start": 3, "end": 4, "rows": [[3, 10]]}},
    base_revision=1, revision=2, sequence=2, timestamp_ns=monotonic_ns(),
)
assert ok
print(chart.data_status())
```

| Term | Meaning |
| --- | --- |
| `generation` | One source session. Reconnecting isolates late work and retains the last complete picture until new data arrives. |
| `sequence` | Producer batch number. Appends must be consecutive. Full snapshots can skip numbers. |
| `timestamp_ns` | Sample time on the same monotonic clock as the consumer, used to measure age. |
| `revision` | Published data version. `base_revision` must match. For a group you can supply a dictionary of revisions by name. |
| `frameGroup` | Include all source series in each affected group. Layers using `fieldRef` follow the source. The host coordinates presentation across separate windows. |

A return value of `False` means the change did not apply. Check `reason` and `revisions` in `data_status()`. Malformed data or dimensions can raise `ValueError` or `TypeError`. For one series use `set_series_data`, `append_series_data`, or `patch_series_data`. A numeric field patch can be `{"blocks": [{"field": "values", "start": [0, 0], "values": [[1.0]]}]}`. The start follows array dimension order. Prefer a full frame when topology changes. Existing line streams can continue using `set_stream_data`.

**If one revision arrives in pieces**, collect them in the host and submit the set together. When the layout is known in advance, add `"blockLayout": [{"field": "values", "start": [0, 0], "shape": [1, 1]}]` alongside `blocks`, with one entry per block. The field defaults to `values`. List mask blocks separately under `mask`. Blocks may arrive in any order and must be disjoint within each field. A synchronous call with missing blocks returns `False` with reason `incomplete-blocks`. Retry the complete set against the same base revision. A channel requests resynchronization on an incomplete packet. Wrong shapes, duplicates, or undeclared blocks fail validation. If you omit the layout, the supplied blocks still define one complete revision.

The `patch_data()` methods on `field_slice()` and `linked_charts()` accept the same block layout. A missing block leaves both panels on the previous data. Check `data_status()` on the affected chart. After a source change, `revision` and `sourceGeneration` in `section()` identify the profile you can still read. Start the new source with a full `set_data()` call.

### Shared columns and worker threads

Use `dataset` for shared columns and `encode` to map columns to axes. Both lines here share one time column.

```python
trend = ChartWidget()
trend.set_option({
    "dataset": {"source": {"t": [0, 1, 2, 3], "a": [5, 6, 7, 8], "b": [4, 5, 6, 7]}},
    "xAxis": {"type": "value"}, "yAxis": {"type": "value"},
    "series": [
        {"name": "A", "type": "line", "encode": {"x": "t", "y": "a"}},
        {"name": "B", "type": "line", "encode": {"x": "t", "y": "b"}},
    ],
})
```

Create the channel on the GUI thread. The producer only calls `post`. All QWidget operations stay on the GUI thread. This appends two rows to A and leaves B unchanged.

```python
feed = trend.data_channel("A", mode="append", capacity=4096,
                          first_sequence=11, max_batches=16, max_gap_ms=150)
feed.resync_requested.connect(print)
accepted = feed.post([[4, 9], [5, 11]], sequence=11)
```

- `snapshot` can coalesce pending data into the latest snapshot. `append` uses `capacity` for a sliding window. In `patch` mode post a dictionary containing `base_revision`, `revision`, and `patch`. Set `first_sequence` for the first batch. `max_batches` and `max_bytes` bound the pending queue.
- `post` reports acceptance. `applied` reports application. Inspect `status()` for the backlog, rejections, and sample age. The default is to copy inputs. To lend an array, supply `release` and keep the accepted buffer immutable until `release(sequence)`. The caller retains rejected buffers. Release callbacks can run on the producer thread, so keep UI work out of them.
- Call `feed.set_paused(True)` on the GUI thread to keep readings, selection and exports on the current data while acquisition continues. The channel processes new batches in order and keeps a single pending window with its own `max_bytes` limit. Call `feed.set_paused(False)` to publish the latest window in one update. Hidden views wait for activation. Control the producer separately to stop acquisition.
- In `status()`, `visible_sequence` and `buffered_sequence` identify the last applied and pending batches. The two ages `visible_age_ns` and `age_ns` use local receipt times. Inspect `frozen_bytes`, `buffered_bytes` and `pending_retired_rows` during a pause. When `history_expired` is true, the frozen data has left the live append window. Keep one writer per series. Resynchronize with a full snapshot after `history-replaced` or `history-over-budget`.
- Set `stale_ms` and listen for `stale_changed` to detect silence. Handle `resync_requested` after a gap exceeds `max_gap_ms` or a revision mismatch blocks updates. Stop the old producer, close the channel on the GUI thread, call `reset_data_source()`, submit a fresh snapshot, then reopen the channel for subsequent batches. Use `on_ui_deactivated()` and `on_ui_activated()` when switching pages. Stop production and `close()` before teardown.

Call `reset_data_source()` when changing producers. The new sequence can start at zero or one. Until a full snapshot or an append arrives, the last values remain readable and cannot serve as the base of a patch from the new producer. `data_status()["retainedSources"]` maps each pending source index to its previous generation. Read `sourceGeneration` on each exported series if some streams have already resumed. The first append starts a new window. To keep earlier samples, submit them as a snapshot first.

To reconcile batches, take a single `status()` snapshot and treat absent counters as zero. The totals satisfy `accepted = dequeued + pending + merged + discarded`. A new snapshot may replace a pending one (`merged`). Closing a channel discards any remaining queue entries (`discarded`). Rejected posts are counted separately. After a gap times out, `missing_ranges` lists the missing sequence numbers as half-open intervals. Dequeue, application, and display occur at different times. `visible_sequence` confirms application only.

### Link cursors, zoom, and selections

Use `ChartLink` with comparable axes. The `interval` is in milliseconds. `brush="x"` shares the horizontal range and `"xy"` shares both axes. Categories align by index. The host keeps order and units consistent. Use `flush()` to apply pending changes immediately.

```python
from InstructionX_UIKit.charts.links import ChartLink

link = ChartLink(chart, trend, parent=chart, brush="x", interval=12)
chart.set_view_range(1, 3)
chart.set_cursor(2)
chart.set_brush_range(x=(1, 2))
link.flush()
chart.set_cursor(None)
```

Pass endpoints in ascending order to `set_view_range` and `set_brush_range`, even on numeric axes with `min > max`. Zoom and reset preserve the axis direction. The `xRange` and `yRange` in `export_data("visible")` also use ascending order.

A histogram accepts `[left, right, count]` rows by default. To bin a one-dimensional sample array, set `binMode="samples"` and provide increasing `edges`. Every bin includes its left endpoint. Only the last bin includes its right endpoint. Set `density=True` for uneven widths. The height shows density and the tooltip gives the interval and count. When you pick a sample bin, `dataIndex` identifies the bin and `sourceIndex` is `None`. Add `sourceOffset` to each local row in `sourceIndices` to recover its original position within this source generation.

## Planar fields and profiles

A scalar has shape `(ny, nx)` and a vector field `(ny, nx, 2)`. Axes must be strictly monotonic and may descend. A regular grid can use `origin` and `spacing`. Set `location` to `node` or `cell` for nodes or cell centers. `direction` is an orthogonal basis. `valid=True` includes a sample and `mask=True` hides it. Probing `(0.5, 0)` below should give `0.25 K`. Profile `step` uses data units.

```python
import numpy as np
from InstructionX_UIKit.charts import templates

axis = np.linspace(-1, 1, 65)
x, y = np.meshgrid(axis, axis)
temp = {"x": axis, "y": axis, "values": x*x + y*y, "unit": "K"}
flow = {"x": axis, "y": axis, "values": np.stack((-y, x), axis=-1), "unit": "m/s"}
plane = ChartWidget()
plane.set_option(templates.field_overlay(
    temp, flow, [.25, .5, 1.], names=("T", "Contours", "V"),
    scalar_style={"colorScale": {"min": 0., "max": 2., "show": True}},
))
print(plane.probe(.5, 0., series="T"))
profile = templates.field_slice(temp, path=[(-1., 0.), (1., 0.)], step=.05)
```

## 3D views and a standalone navigator

Import `charts.three` explicitly. Reuse the matrix above and fix the physical range for comparisons over time. `grid3D.bounds` takes the minimum and maximum corners. `scale` adjusts the proportions of the three axes. `camera.sensitivity` is in degrees per pixel. Camera snapshots store angles in radians. The embedded navigator and a separate widget can share the same camera.

```python
from InstructionX_UIKit.charts.three import Chart3DWidget, ChartViewNavigator

space = Chart3DWidget()
space.set_option({
    "grid3D": {"labels": ["X", "Y", "Z"], "scale": [1, 1, 1],
               "bounds": [[-1, -1, 0], [1, 1, 2]]},
    "camera": {"projection": "orthographic", "sensitivity": .4},
    "viewNavigator": {"show": True, "position": "topRight", "size": 128},
    "series": [{"type": "surface3D", "name": "T", "data": temp}],
})
space.camera.align("+Z", flip=False)
saved = space.camera.snapshot()
space.camera.switch_projection()
space.camera.set_camera(saved)
navigator = ChartViewNavigator(camera=space.camera)
navigator.configure(size=144, labels={"+Z": "Top", "-Z": "Bottom"})
```

| Input | Result |
| --- | --- |
| Left or middle drag, Shift drag, wheel | Orbit, pan, and zoom at the pointer. Ctrl or Meta drag also zooms. Esc cancels the gesture. |
| Click ±Z, ±Y, or ±X | Face the XY, XZ, or YZ plane respectively. In a face view, the depth axis collapses. Use `align("+Z", flip=False)` for a repeatable orientation. |
| Keypad 1, 3, 7 and Ctrl | View from −Y, +X, or +Z. Ctrl selects the opposite direction. Keypad 5 changes projection. Home resets the camera. |
| Alt drag with `brush3D.enabled` | Select points in a rectangle. `through` controls inclusion of occluded points. For code use `points_in_rect`. |

Volumes use `(nz, ny, nx)` array order. Positions use `(x, y, z)`. Use `volume_probe`, `volume_section`, and `set_slice_cursor` for volumes and `surface_section` for surface profiles. Use `path_sample` to look up a trajectory at a given time and `maxTimeGap` to break it across missing intervals. Measure isosurfaces, voxels, slices, and volume rendering separately.

For interactive updates to large volumes, create a `data_channel` for `isosurface3D` on the GUI thread and call `post` from the producer. Extraction runs in the background with one job in flight per channel and at most two running across the process. Changing sources invalidates previous results. A threshold change triggers a new calculation. Inspect `preparing`, `jobs_started`, `jobs_completed`, `jobs_discarded`, and `last_prepare_ns` in `status()`. The duration covers computation only. Direct calls to `submit_frame` still prepare data synchronously on the GUI thread.

The per-series `maxTriangles` budget defaults to 1.5 million for isosurfaces and 4 million for geometry such as surfaces, meshes, bars, streamtubes, tensor ellipsoids, voxels, and radiation patterns. Construction fails if the series exceeds this budget. The host can narrow the range or set a different budget. In 2D, contours, streamlines, and triangular meshes also check a limit of 4 million screen geometry points. Measure sustained rates on the intended hardware at the intended input size.

## Price, volume, and export

`price_volume` returns two configurations. Candle order is open, close, low, high. Put `None` at the same position in both series for a suspended session. The host supplies trading calendars, moving averages, and alert rules.

```python
from InstructionX_UIKit.charts import templates

price, volume = templates.price_volume(
    ["A", "B", "C"], [[10., 12., 8., 13.], None, [12., 11., 10., 15.]],
    [300, None, 240], names=("Price", "Volume"),
)
market = templates.linked_charts(price, volume, ratio=(3, 1))
```

For 2D use `raw`, `visible`, or `summary`. 3D supports `raw` only. Call `refresh()` on a table to read the latest version. A 2D image takes a logical size and DPR. A 3D export uses the current viewport and omits the navigator by default. This snippet writes two PNG files to the current directory.

```python
table = chart.create_data_table(scope="visible", series="Sample")
snapshot = chart.export_data("raw", series="Sample")
image = chart.export_image(size=(960, 540), dpr=2.)
assert (image.width(), image.height()) == (1920, 1080)
assert chart.save_png("trend.png", size=(960, 540), dpr=2.)
assert space.save_png("surface.png", include_navigator=True)
```

## Upgrade and rollback

1. When upgrading from `alpha-v1.0.4` or `alpha-v1.0.5`, first replay saved configurations with existing imports, registration order, options, and themes. On the test branch, `tests/test_chart_release_replay.py` checks published exports, signatures, and host behavior. Keep the previous lock file, package, and unmodified configuration.
2. These extensions ship in this source tree. For older installations check `hasattr(chart, "capabilities")` before reading `capabilities()["series"]` and `["options"]`. Older clients can pass two complete `line` series for interval bounds. Look up the actual types for each composition. To roll back, stop producers, close channels, restore the prior installation and matching configuration, and replay the same input. Save new chart types in separate files.
3. Inspect `capabilities()` after the first real frame. Check `canvasActive`, `graphicsApi`, and `directCanvas` for 2D, or `deviceActive`, `backend`, and `diagnostics()` for 3D. Read `fallbackReason` on fallback. Qt selects the platform graphics API. `UIKIT_CHART_BACKEND=raster` selects the 2D software reference and `rhi` the explicit snapshot path. Preserve the data and disable the affected experimental view if the device is unsupported or rendering is incorrect.
4. Treat the new capabilities as experimental. Atlas examples and 4K stress tests have different loads, especially 20,000 market records, layered 512² fields, 200,000 triangles, and 256³ volumes. Measure sample age, data acceptance, drawing submissions, and actual presentation separately. Short runs, software exports, and results on a single device cannot establish sustained 60 FPS at physical 4K. Validate presentation, recovery, and endurance on each target platform.

## Atlas index

The 12 categories contain 120 entries covering 53 2D series (including the original 21), 14 base 3D series, 37 compositions, and 16 supporting features. Select a title to open its Demo source. Search by the second column and configure the series or options in the third. A `+` separates multiple layers or views.

The last column links to each example’s controls and lists selected field names. The count includes controls for changing the sample input. See [shared options](../demo/chart_lab/atlas/features/common.py) for readouts, interactions, and colors, and [3D navigation](../demo/chart_lab/atlas/features/space.py) for orientation and scale.


### Trends and comparisons

| Demo and source | Search key | Series or option | Input | Controls |
| --- | --- | --- | --- | --- |
| [062 Line](../demo/chart_lab/atlas/classic.py#L9) | `line` | `line` | [x, y] for actual and planned values | [45 controls](../demo/chart_lab/atlas/features/lines.py#L32) · `lineStyle`, `showSymbol`, `markPoint`, `smooth`, `step` |
| [063 Bars](../demo/chart_lab/atlas/classic.py#L30) | `bar` | `bar` | categories and multiple value columns | [26 controls](../demo/chart_lab/atlas/features/cartesian.py#L36) · `barWidth`, `stack`, `itemStyle.radius` |
| [038 Range band](../demo/chart_lab/atlas/analysis.py#L38) | `rangeArea` | `rangeArea + line` | [x, low, high] with [x, measurement] | [29 controls](../demo/chart_lab/atlas/features/analysis.py#L11) · `areaStyle`, `lineStyle` |
| [094 Area chart](../demo/chart_lab/atlas/combos.py#L175) | `filledArea` | `line` | categories and monthly volume | [11 controls](../demo/chart_lab/atlas/features/combos.py#L144) · `baseline`, `area_style`, `line_style` |
| [039 Range bars](../demo/chart_lab/atlas/analysis.py#L56) | `rangeBar` | `rangeBar` | [category, start, end] | [21 controls](../demo/chart_lab/atlas/features/analysis.py#L28) · `itemStyle`, `groupGap` |
| [064 Pictorial bars](../demo/chart_lab/atlas/classic.py#L59) | `pictorialBar` | `pictorialBar` | usage and capacity by region | [13 controls](../demo/chart_lab/atlas/features/cartesian.py#L59) · `capacity · symbol`, `symbolUnit`, `symbolMargin`, `emptyColor` |
| [054 Horizon chart](../demo/chart_lab/atlas/analysis.py#L278) | `horizon` | `horizon` | [time, signal] | [6 controls](../demo/chart_lab/atlas/features/analysis.py#L218) · `baseline`, `bandWidth`, `bands` |
| [083 Sparkline](../demo/chart_lab/atlas/combos.py#L15) | `sparkline` | `line + scatter` | time series by service | [11 controls](../demo/chart_lab/atlas/features/combos.py#L10) · `limits`, `endpoint`, `color` |
| [086 Population pyramid](../demo/chart_lab/atlas/combos.py#L66) | `population` | `bar` | [age band, count A, count B] | [8 controls](../demo/chart_lab/atlas/features/combos.py#L51) · `gap`, `width` |
| [073 Radar](../demo/chart_lab/atlas/classic.py#L182) | `radar` | `radar` | upper bounds and group vectors | [14 controls](../demo/chart_lab/atlas/features/shares.py#L44) · `compare · indicator.reference`, `shape`, `symbol`, `areaStyle` |
| [070 Parallel coordinates](../demo/chart_lab/atlas/classic.py#L146) | `parallel` | `parallel` | dimensions and observations | [10 controls](../demo/chart_lab/atlas/features/cartesian.py#L172) · `parallelAxis`, `axisOrder`, `axisFilters` |
| [071 Theme river](../demo/chart_lab/atlas/classic.py#L156) | `themeRiver` | `themeRiver` | [period, amount, topic] | [13 controls](../demo/chart_lab/atlas/features/cartesian.py#L188) · `seriesOrder`, `smooth`, `gap`, `categoryColors` |

### Composition and targets

| Demo and source | Search key | Series or option | Input | Controls |
| --- | --- | --- | --- | --- |
| [072 Pie and donut](../demo/chart_lab/atlas/classic.py#L169) | `pie` | `pie` | names and values | [24 controls](../demo/chart_lab/atlas/features/shares.py#L13) · `sectors · radius`, `padAngle`, `totalLabel`, `minPercent` |
| [075 Funnel](../demo/chart_lab/atlas/classic.py#L222) | `funnel` | `funnel` | ordered names and counts | [15 controls](../demo/chart_lab/atlas/features/shares.py#L101) · `conversion · denominator`, `gap`, `label.position` |
| [084 Percentage stack](../demo/chart_lab/atlas/combos.py#L41) | `percentBar` | `bar` | raw values by channel and region | [11 controls](../demo/chart_lab/atlas/features/combos.py#L22) · `order`, `label_min` |
| [041 Waterfall](../demo/chart_lab/atlas/analysis.py#L87) | `waterfall` | `waterfall` | opening value, changes and totals | [19 controls](../demo/chart_lab/atlas/features/analysis.py#L54) · `itemStyle`, `label` |
| [085 Pareto](../demo/chart_lab/atlas/combos.py#L49) | `pareto` | `bar + line` | categories and defect counts | [11 controls](../demo/chart_lab/atlas/features/combos.py#L35) · `target`, `dual_axis`, `line_style` |
| [047 Bullet chart](../demo/chart_lab/atlas/analysis.py#L190) | `bullet` | `bullet` | actual, target and reference intervals | [11 controls](../demo/chart_lab/atlas/features/analysis.py#L151) · `rangeRatio`, `barRatio`, `targetStyle` |
| [087 Progress rings](../demo/chart_lab/atlas/combos.py#L78) | `progressRing` | `pie` | names, actuals and targets | [10 controls](../demo/chart_lab/atlas/features/combos.py#L61) · `width`, `gap`, `start_angle`, `target_scale` |
| [074 Gauge](../demo/chart_lab/atlas/classic.py#L193) | `gauge` | `gauge` | name, reading and bounds | [37 controls](../demo/chart_lab/atlas/features/shares.py#L59) · `thresholds · axisLine`, `pointer`, `target`, `peak` |
| [057 Marimekko](../demo/chart_lab/atlas/special.py#L30) | `marimekko` | `marimekko` | [region, edition, quantity] | [13 controls](../demo/chart_lab/atlas/features/special.py#L29) · `gap`, `colors`, `minLabelWidth` |

### Distributions and relationships

| Demo and source | Search key | Series or option | Input | Controls |
| --- | --- | --- | --- | --- |
| [065 Scatter](../demo/chart_lab/atlas/classic.py#L67) | `scatter` | `scatter` | [x, y, size] | [20 controls](../demo/chart_lab/atlas/features/cartesian.py#L77) · `symbol`, `symbolSize` |
| [040 Histogram](../demo/chart_lab/atlas/analysis.py#L68) | `histogram` | `histogram` | [left edge, right edge, count] | [13 controls](../demo/chart_lab/atlas/features/analysis.py#L42) · `binMode`, `itemStyle` |
| [068 Box plot](../demo/chart_lab/atlas/classic.py#L110) | `boxplot` | `boxplot` | five-number summary, sample size and outliers | [24 controls](../demo/chart_lab/atlas/features/cartesian.py#L132) · `barWidth`, `medianLineStyle`, `outlierStyle` |
| [043 Violin](../demo/chart_lab/atlas/analysis.py#L121) | `violin` | `violin` | group, density curve and quantiles | [17 controls](../demo/chart_lab/atlas/features/analysis.py#L102) · `maxWidth`, `areaStyle` |
| [069 Heatmap](../demo/chart_lab/atlas/classic.py#L127) | `heatmap` | `heatmap` | [column, row, value], None for missing cells | [15 controls](../demo/chart_lab/atlas/features/cartesian.py#L159) · `gap`, `colorScale`, `label` |
| [042 Error bars](../demo/chart_lab/atlas/analysis.py#L105) | `errorBar` | `errorBar` | [x, center, low, high] | [9 controls](../demo/chart_lab/atlas/features/analysis.py#L71) · `capWidth`, `symbolSize` |
| [048 Hexagonal bins](../demo/chart_lab/atlas/analysis.py#L208) | `hexbin` | `hexbin` | [x, y] or [x, y, weight] | [11 controls](../demo/chart_lab/atlas/features/analysis.py#L166) · `radius`, `colorScale` |
| [055 Beeswarm](../demo/chart_lab/atlas/special.py#L9) | `beeswarm` | `beeswarm` | grouped observations with IDs | [8 controls](../demo/chart_lab/atlas/features/special.py#L8) · `symbolSize`, `groupWidth` |
| [050 Ridgeline](../demo/chart_lab/atlas/analysis.py#L231) | `ridgeline` | `ridgeline` | group names and density curves | [13 controls](../demo/chart_lab/atlas/features/analysis.py#L106) · `overlap`, `areaStyle` |
| [103 Raincloud](../demo/chart_lab/atlas/engineering.py#L122) | `raincloud` | `violin + boxplot + scatter` | grouped samples, density and five-number summary | [24 controls](../demo/chart_lab/atlas/features/engineering.py#L135) · `jitter`, `max_width`, `box_width` |
| [101 Empirical CDF](../demo/chart_lab/atlas/engineering.py#L95) | `ecdf` | `line` | one-dimensional latency samples | [10 controls](../demo/chart_lab/atlas/features/engineering.py#L108) · `guides`, `resolution`, `lineStyle`, `areaStyle` |
| [089 Q–Q plot](../demo/chart_lab/atlas/combos.py#L98) | `qqPlot` | `line + scatter` | [theoretical quantile, sample quantile] | [16 controls](../demo/chart_lab/atlas/features/combos.py#L86) · `reference`, `tails`, `tail_symbol` |
| [090 Correlation matrix](../demo/chart_lab/atlas/combos.py#L123) | `correlation` | `heatmap` | variables and [column, row, coefficient] | [10 controls](../demo/chart_lab/atlas/features/combos.py#L100) · `precision`, `colors` |
| [102 Bland–Altman plot](../demo/chart_lab/atlas/engineering.py#L106) | `blandAltman` | `scatter` | paired readings and limits of agreement | [11 controls](../demo/chart_lab/atlas/features/engineering.py#L122) · `labels`, `outlier_symbol` |
| [066 Ripple scatter](../demo/chart_lab/atlas/classic.py#L80) | `effectScatter` | `effectScatter` | coordinates, ID and phase | [19 controls](../demo/chart_lab/atlas/features/cartesian.py#L99) · `rippleEffect`, `symbolSize`, `colorScale` |
| [056 Set intersections](../demo/chart_lab/atlas/special.py#L21) | `upset` | `upset` | exclusive combinations and counts | [6 controls](../demo/chart_lab/atlas/features/special.py#L16) · `sort`, `sets` |

### Hierarchies and flows

| Demo and source | Search key | Series or option | Input | Controls |
| --- | --- | --- | --- | --- |
| [077 Treemap](../demo/chart_lab/atlas/classic.py#L247) | `treemap` | `treemap` | directory tree and leaf weights | [11 controls](../demo/chart_lab/atlas/features/networks.py#L32) · `branches · gap`, `minLabelArea`, `breadcrumb` |
| [076 Sunburst](../demo/chart_lab/atlas/classic.py#L237) | `sunburst` | `sunburst` | weighted hierarchy | [13 controls](../demo/chart_lab/atlas/features/networks.py#L19) · `branches · innerRadius`, `minAngle`, `ringWidth` |
| [078 Tree](../demo/chart_lab/atlas/classic.py#L257) | `tree` | `tree` | root and recursive children | [16 controls](../demo/chart_lab/atlas/features/networks.py#L43) · `branches · orient`, `edge`, `collapsedPaths` |
| [053 Icicle](../demo/chart_lab/atlas/analysis.py#L268) | `icicle` | `icicle` | nested named items with weights | [7 controls](../demo/chart_lab/atlas/features/analysis.py#L207) · `orient`, `levelHeight`, `drillDown` |
| [061 Dendrogram](../demo/chart_lab/atlas/special.py#L81) | `dendrogram` | `dendrogram` | [left subtree, right subtree, distance] | [13 controls](../demo/chart_lab/atlas/features/special.py#L78) · `threshold`, `lineWidth`, `labels` |
| [079 Sankey](../demo/chart_lab/atlas/classic.py#L273) | `sankey` | `sankey` | nodes and flows | [11 controls](../demo/chart_lab/atlas/features/networks.py#L68) · `network · nodeWidth`, `nodeGap`, `curveness`, `lineStyle` |
| [080 Network](../demo/chart_lab/atlas/classic.py#L287) | `graph` | `graph` | node and link snapshot | [17 controls](../demo/chart_lab/atlas/features/networks.py#L78) · `network · layout`, `force`, `draggable`, `fixedPositions` |
| [052 Chord diagram](../demo/chart_lab/atlas/analysis.py#L257) | `chord` | `chord` | nodes and weighted links | [9 controls](../demo/chart_lab/atlas/features/analysis.py#L197) · `gap`, `ringWidth` |
| [081 Routes](../demo/chart_lab/atlas/classic.py#L302) | `lines` | `lines` | stations, coordinates and moving marker phase | [16 controls](../demo/chart_lab/atlas/features/networks.py#L95) · `lineStyle`, `symbol`, `trailEffect.clock` |
| [082 Choropleth](../demo/chart_lab/atlas/classic.py#L313) | `map` | `map` | host polygons and values keyed by name | [13 controls](../demo/chart_lab/atlas/features/networks.py#L113) · `geo.regions`, `colorScale`, `itemStyle` |

### Monitoring and schedules

| Demo and source | Search key | Series or option | Input | Controls |
| --- | --- | --- | --- | --- |
| [045 Status timeline](../demo/chart_lab/atlas/analysis.py#L154) | `statusTimeline` | `statusTimeline` | [lane, start, end, state] | [14 controls](../demo/chart_lab/atlas/features/analysis.py#L122) · `hatchedStates`, `rowHeight`, `merge` |
| [059 Gantt](../demo/chart_lab/atlas/special.py#L51) | `gantt` | `gantt` | task IDs, spans, progress and dependencies | [12 controls](../demo/chart_lab/atlas/features/special.py#L50) · `rowHeight`, `dependencyWidth`, `milestoneSize` |
| [049 Event raster](../demo/chart_lab/atlas/analysis.py#L219) | `eventRaster` | `eventRaster` | [channel, time, event ID] | [9 controls](../demo/chart_lab/atlas/features/analysis.py#L178) · `rowHeight`, `lineWidth` |
| [060 Flame graph](../demo/chart_lab/atlas/special.py#L69) | `flame` | `flame` | [call path, samples] | [10 controls](../demo/chart_lab/atlas/features/special.py#L65) · `sort`, `orient`, `drillDown`, `levelHeight` |
| [088 Control chart](../demo/chart_lab/atlas/combos.py#L86) | `controlChart` | `line + scatter` | observations, center line and limits | [14 controls](../demo/chart_lab/atlas/features/combos.py#L73) · `line_style`, `symbol_size` |

### Markets

| Demo and source | Search key | Series or option | Input | Controls |
| --- | --- | --- | --- | --- |
| [067 Candlesticks](../demo/chart_lab/atlas/classic.py#L101) | `candlestick` | `candlestick` | [open, close, low, high] | [15 controls](../demo/chart_lab/atlas/features/cartesian.py#L119) · `hollow`, `upperWickWidth`, `lowerWickWidth` |
| [104 Price and volume](../demo/chart_lab/atlas/engineering.py#L138) | `priceVolume` | `candlestick + bar` | dates, OHLC records and volume | [11 controls](../demo/chart_lab/atlas/features/engineering.py#L154) · `hollow`, `body_width`, `ratio` |
| [092 OHLC bars](../demo/chart_lab/atlas/combos.py#L144) | `ohlcBar` | `candlestick` | open, close, low and high by session | [6 controls](../demo/chart_lab/atlas/features/combos.py#L124) · `tick_length`, `wick_width` |
| [091 Order book](../demo/chart_lab/atlas/combos.py#L136) | `depthBook` | `line` | [price, size] on both sides | [10 controls](../demo/chart_lab/atlas/features/combos.py#L113) · `opacity`, `spread`, `colors` |
| [046 Volume profile](../demo/chart_lab/atlas/analysis.py#L178) | `volumeProfile` | `volumeProfile` | [low price, high price, buys, sells] | [6 controls](../demo/chart_lab/atlas/features/analysis.py#L143) · `gap`, `peakColor`, `buyColor`, `sellColor` |
| [051 Footprint](../demo/chart_lab/atlas/analysis.py#L244) | `footprint` | `footprint` | [time, price, buys, sells] | [8 controls](../demo/chart_lab/atlas/features/analysis.py#L187) · `imbalance`, `timeStep`, `priceStep` |
| [058 Renko](../demo/chart_lab/atlas/special.py#L43) | `renko` | `renko` | [trading day, close] | [9 controls](../demo/chart_lab/atlas/features/special.py#L40) · `brickSize`, `reversal`, `includePartial` |

### Signals and engineering

| Demo and source | Search key | Series or option | Input | Controls |
| --- | --- | --- | --- | --- |
| [044 Spectrogram](../demo/chart_lab/atlas/analysis.py#L137) | `spectrogram` | `spectrogram` | time, frequency and amplitude matrix | [14 controls](../demo/chart_lab/atlas/features/analysis.py#L110) · `colorScale`, `frequencyUnit` |
| [100 Stem plot](../demo/chart_lab/atlas/engineering.py#L82) | `stem` | `lines + scatter` | [sample number, value] | [15 controls](../demo/chart_lab/atlas/features/engineering.py#L96) · `symbol`, `width`, `baseline` |
| [097 Bode plots](../demo/chart_lab/atlas/engineering.py#L30) | `bode` | `line` | [frequency, magnitude, phase] | [18 controls](../demo/chart_lab/atlas/features/engineering.py#L44) · `unwrap`, `cutoff`, `limits` |
| [098 Nyquist plot](../demo/chart_lab/atlas/engineering.py#L41) | `nyquist` | `line + scatter` | [frequency, real part, imaginary part] | [18 controls](../demo/chart_lab/atlas/features/engineering.py#L65) · `critical`, `conjugate`, `arrow_interval` |
| [096 Smith chart](../demo/chart_lab/atlas/engineering.py#L20) | `smith` | `line` | [frequency, resistance, reactance] | [14 controls](../demo/chart_lab/atlas/features/engineering.py#L22) · `reference`, `highlight`, `frequency_unit` |
| [099 Phase portrait](../demo/chart_lab/atlas/engineering.py#L69) | `phasePortrait` | `line` | [time, displacement, velocity] | [10 controls](../demo/chart_lab/atlas/features/engineering.py#L84) · `tail`, `until`, `origin` |
| [095 Ternary plot](../demo/chart_lab/atlas/engineering.py#L11) | `ternary` | `scatter` | [component A, component B, component C] | [12 controls](../demo/chart_lab/atlas/features/engineering.py#L9) · `vertices`, `divisions`, `highlight` |
| [093 Wind rose](../demo/chart_lab/atlas/combos.py#L152) | `windRose` | `bar` | direction and frequency by speed band | [10 controls](../demo/chart_lab/atlas/features/combos.py#L132) · `gap`, `maximum`, `colors` |

### Planar fields

| Demo and source | Search key | Series or option | Input | Controls |
| --- | --- | --- | --- | --- |
| [025 Scalar field](../demo/chart_lab/atlas/fields.py#L53) | `scalarField` | `scalarField` | x and y axes, value grid and mask | [17 controls](../demo/chart_lab/atlas/features/fields2d.py#L36) · `interpolation`, `colorScale` |
| [026 Contours](../demo/chart_lab/atlas/fields.py#L59) | `contour` | `contour` | scalar grid and levels | [27 controls](../demo/chart_lab/atlas/features/fields2d.py#L80) · `majorEvery`, `majorLineStyle`, `label` |
| [027 Filled contours](../demo/chart_lab/atlas/fields.py#L66) | `filledContour` | `contour` | scalar grid and thresholds | [27 controls](../demo/chart_lab/atlas/features/fields2d.py#L84) · `levels`, `colorScale` |
| [029 Planar vectors](../demo/chart_lab/atlas/fields.py#L90) | `vectorField` | `vectorField` | grid with values[row, column, 2] | [18 controls](../demo/chart_lab/atlas/features/fields2d.py#L109) · `density`, `length`, `colorScale` |
| [030 Streamlines](../demo/chart_lab/atlas/fields.py#L105) | `streamline` | `streamline` | seed IDs and integrated paths | [16 controls](../demo/chart_lab/atlas/features/fields2d.py#L126) · `arrowInterval`, `lineStyle` |
| [035 Linked section](../demo/chart_lab/atlas/fields.py#L190) | `fieldSlice` | `templates.field_slice()` | scalar grid and section endpoints | [8 controls](../demo/chart_lab/atlas/features/fields2d.py#L200) · `step`, `line_style`, `color_scale` |
| [028 Unstructured mesh](../demo/chart_lab/atlas/fields.py#L74) | `meshField` | `meshField` | nodes, triangles and vertex values | [11 controls](../demo/chart_lab/atlas/features/fields2d.py#L88) · `showEdges`, `lineStyle` |
| [031 Line integral convolution](../demo/chart_lab/atlas/fields.py#L130) | `lic` | `vectorField` | regular vector field and noise seed | [13 controls](../demo/chart_lab/atlas/features/fields2d.py#L144) · `lic.radius`, `lic.contrast`, `density` |
| [032 Tensor field](../demo/chart_lab/atlas/fields.py#L136) | `tensorField` | `tensorField` | [x, y, Txx, Txy, Tyy] | [13 controls](../demo/chart_lab/atlas/features/fields2d.py#L158) · `size`, `unit` |
| [033 Wind barbs](../demo/chart_lab/atlas/fields.py#L155) | `windBarb` | `windBarb` | [x, y, eastward, northward] | [9 controls](../demo/chart_lab/atlas/features/fields2d.py#L172) · `length`, `width` |
| [034 Particle trails](../demo/chart_lab/atlas/fields.py#L172) | `particleTrace` | `particleTrace` | [particle ID, time, x, y] | [16 controls](../demo/chart_lab/atlas/features/fields2d.py#L183) · `lifetime`, `tailLength`, `headSize` |
| [036 Slope field](../demo/chart_lab/atlas/fields.py#L197) | `slopeField` | `vectorField + line + scatter` | [x, y, slope], initial value and solution | [14 controls](../demo/chart_lab/atlas/features/fields2d.py#L211) · `length`, `density`, `lineStyle` |
| [037 Field overlay](../demo/chart_lab/atlas/fields.py#L220) | `fieldOverlay` | `scalarField + contour + vectorField` | aligned scalars, vectors and levels | [30 controls](../demo/chart_lab/atlas/features/fields2d.py#L225) · `colorScale`, `levels`, `density` |

### 3D geometry

| Demo and source | Search key | Series or option | Input | Controls |
| --- | --- | --- | --- | --- |
| [001 Height surface](../demo/chart_lab/atlas/space.py#L37) | `surface3D` | `surface3D` | x and y axes, values[row, column] | [28 controls](../demo/chart_lab/atlas/features/space.py#L60) · `interval`, `lineStyle`, `colorScale` |
| [002 3D scatter](../demo/chart_lab/atlas/space.py#L45) | `scatter3D` | `scatter3D` | ids and vertices[N, 3] | [26 controls](../demo/chart_lab/atlas/features/space.py#L85) · `symbolSize`, `brush3D`, `grid3D.bounds` |
| [003 Timed trajectory](../demo/chart_lab/atlas/space.py#L58) | `line3D` | `line3D` | [time, x, y, z] | [26 controls](../demo/chart_lab/atlas/features/space.py#L106) · `timeCursor`, `maxTimeGap`, `symbolInterval` |
| [004 3D bars](../demo/chart_lab/atlas/space.py#L73) | `bar3D` | `bar3D` | [x, y, start, end] | [23 controls](../demo/chart_lab/atlas/features/space.py#L122) · `barWidth`, `zeroPlane` |
| [005 3D bubbles](../demo/chart_lab/atlas/space.py#L83) | `bubble3D` | `scatter3D` | [id, x, y, z, weight] | [24 controls](../demo/chart_lab/atlas/features/space.py#L97) · `sizeRange`, `minSize`, `maxSize`, `brush3D` |
| [006 Triangle mesh](../demo/chart_lab/atlas/space.py#L95) | `mesh3D` | `mesh3D` | vertices, faces and vertex values | [29 controls](../demo/chart_lab/atlas/features/space.py#L134) · `showEdges`, `lineStyle` |
| [007 Wireframe](../demo/chart_lab/atlas/space.py#L116) | `wireframe3D` | `surface3D` | x and y axes, height matrix | [19 controls](../demo/chart_lab/atlas/features/space.py#L144) · `interval`, `hiddenLine` |
| [008 Parametric surface](../demo/chart_lab/atlas/space.py#L126) | `parametric3D` | `mesh3D` | positions P[v, u, 3] | [30 controls](../demo/chart_lab/atlas/features/space.py#L153) · `interval`, `showEdges` |
| [009 3D contours](../demo/chart_lab/atlas/space.py#L139) | `contour3D` | `surface3D` | height matrix and levels | [34 controls](../demo/chart_lab/atlas/features/space.py#L176) · `baseline`, `projectBase`, `contourStyle` |
| [010 Terrain](../demo/chart_lab/atlas/space.py#L146) | `terrain3D` | `surface3D` | horizontal coordinates and elevation | [35 controls](../demo/chart_lab/atlas/features/space.py#L185) · `exaggeration`, `levels`, `baseline` |
| [011 Waterfall spectrum](../demo/chart_lab/atlas/space.py#L158) | `waterfall3D` | `line3D` | time, frequency and amplitude grid | [21 controls](../demo/chart_lab/atlas/features/space.py#L195) · `spacing`, `showPeaks` |
| [012 Ribbon](../demo/chart_lab/atlas/space.py#L171) | `ribbon3D` | `line3D` | left and right edges, each [N, 3] | [26 controls](../demo/chart_lab/atlas/features/space.py#L205) · `colorScale`, `grid3D.scale` |
| [023 3D network](../demo/chart_lab/atlas/volume.py#L170) | `network3D` | `network3D` | nodes with IDs and directed edges | [29 controls](../demo/chart_lab/atlas/features/volume.py#L200) · `bundle`, `edgeWidth`, `edgeOpacity` |

### 3D fields and volumes

| Demo and source | Search key | Series or option | Input | Controls |
| --- | --- | --- | --- | --- |
| [013 Vector field](../demo/chart_lab/atlas/volume.py#L11) | `vectorField3D` | `vectorField3D` | positions and vectors, both [N, 3] | [28 controls](../demo/chart_lab/atlas/features/volume.py#L10) · `length`, `equalLength`, `anchor` |
| [014 Streamlines](../demo/chart_lab/atlas/volume.py#L36) | `streamline3D` | `streamline3D` | vertices, path offsets and speed | [24 controls](../demo/chart_lab/atlas/features/volume.py#L43) · `showSeed`, `arrowInterval`, `width` |
| [015 Streamtubes](../demo/chart_lab/atlas/volume.py#L45) | `streamtube3D` | `streamline3D` | paths, offsets and radius | [27 controls](../demo/chart_lab/atlas/features/volume.py#L50) · `sides`, `caps` |
| [016 Orthogonal slices](../demo/chart_lab/atlas/volume.py#L61) | `slice3D` | `slice3D` | values[z, y, x], origin and spacing | [25 controls](../demo/chart_lab/atlas/features/volume.py#L63) · `cursor`, `crosshair`, `crosshairStyle` |
| [017 Isosurfaces](../demo/chart_lab/atlas/volume.py#L68) | `isosurface3D` | `isosurface3D` | volume, threshold and secondary values | [32 controls](../demo/chart_lab/atlas/features/volume.py#L78) · `threshold`, `inside`, `colorScale` |
| [018 Volume rendering](../demo/chart_lab/atlas/volume.py#L80) | `volume3D` | `volume3D` | volume and transfer function | [26 controls](../demo/chart_lab/atlas/features/volume.py#L94) · `step`, `transfer` |
| [019 Voxels](../demo/chart_lab/atlas/volume.py#L90) | `voxel3D` | `voxel3D` | sparse [i, j, k, value] and spacing | [31 controls](../demo/chart_lab/atlas/features/volume.py#L117) · `excludeBoxes`, `showEdges` |
| [020 Deformation](../demo/chart_lab/atlas/volume.py#L110) | `deformation3D` | `deformation3D` | nodes, elements, displacements and scalar data | [35 controls](../demo/chart_lab/atlas/features/volume.py#L142) · `factor`, `showOriginal`, `showEdges` |
| [021 Tensor ellipsoids](../demo/chart_lab/atlas/volume.py#L130) | `tensor3D` | `tensor3D` | position and six symmetric tensor components | [30 controls](../demo/chart_lab/atlas/features/volume.py#L180) · `axisWidth`, `detail` |
| [022 Uncertainty ellipsoids](../demo/chart_lab/atlas/volume.py#L150) | `uncertainty3D` | `tensor3D` | means, covariance and observations | [30 controls](../demo/chart_lab/atlas/features/volume.py#L190) · `factor`, `pointSize`, `opacity` |
| [024 Radiation pattern](../demo/chart_lab/atlas/volume.py#L194) | `radiation3D` | `mesh3D` | azimuth, elevation and gain | [31 controls](../demo/chart_lab/atlas/features/volume.py#L219) · `mapping`, `azimuthCut`, `referenceSphere` |

### Coordinates and annotations

| Demo and source | Search key | Series or option | Input | Controls |
| --- | --- | --- | --- | --- |
| [105 Cartesian grid](../demo/chart_lab/atlas/accessories.py#L25) | `grid` | `grid` | categories, deliveries and targets | [15 controls](../demo/chart_lab/atlas/features/accessories.py#L26) · `grid.left`, `grid.right`, `grid.top` |
| [106 Polar coordinates](../demo/chart_lab/atlas/accessories.py#L35) | `polar` | `polar` | [direction, frequency] | [15 controls](../demo/chart_lab/atlas/features/accessories.py#L36) · `polar.shape`, `radiusAxis` |
| [107 Single axis](../demo/chart_lab/atlas/accessories.py#L52) | `singleAxis` | `singleAxis` | two sets of scores | [16 controls](../demo/chart_lab/atlas/features/accessories.py#L48) · `singleAxis`, `symbolSize` |
| [108 Calendar](../demo/chart_lab/atlas/accessories.py#L63) | `calendar` | `calendar` | [date, commits] | [9 controls](../demo/chart_lab/atlas/features/accessories.py#L61) · `calendar.range`, `cellSize`, `wrap` |
| [109 Marked area](../demo/chart_lab/atlas/accessories.py#L77) | `markArea` | `markArea` | line with two interval boundaries | [6 controls](../demo/chart_lab/atlas/features/accessories.py#L72) · `markArea.data` |
| [110 Point annotation](../demo/chart_lab/atlas/accessories.py#L85) | `markPoint` | `markPoint` | time series and extremum type | [6 controls](../demo/chart_lab/atlas/features/accessories.py#L83) · `markPoint.data` |
| [111 Reference line](../demo/chart_lab/atlas/accessories.py#L92) | `markLine` | `markLine` | output and target | [7 controls](../demo/chart_lab/atlas/features/accessories.py#L93) · `markLine.data`, `barWidth`, `label.show` |
| [112 Graphic overlay](../demo/chart_lab/atlas/accessories.py#L99) | `graphic` | `graphic` | task count and graphic elements | [14 controls](../demo/chart_lab/atlas/features/accessories.py#L106) · `graphic.shape`, `graphic.style` |

### Interaction and supporting components

| Demo and source | Search key | Series or option | Input | Controls |
| --- | --- | --- | --- | --- |
| [113 Zoom](../demo/chart_lab/atlas/accessories.py#L112) | `dataZoom` | `dataZoom` | time and power | [9 controls](../demo/chart_lab/atlas/features/accessories.py#L121) · `dataZoom.start`, `dataZoom.end`, `mode` |
| [114 Rectangle selection](../demo/chart_lab/atlas/accessories.py#L127) | `brush` | `brush` | [score A, score B] | [8 controls](../demo/chart_lab/atlas/features/accessories.py#L132) · `brush.outOfBrush.opacity` |
| [115 Color mapping](../demo/chart_lab/atlas/accessories.py#L137) | `visualMap` | `visualMap` | [hour, weekday, traffic] | [7 controls](../demo/chart_lab/atlas/features/accessories.py#L143) · `visualMap.min`, `max`, `orient` |
| [116 Timeline](../demo/chart_lab/atlas/accessories.py#L147) | `timeline` | `timeline` | quarter and full series per step | [8 controls](../demo/chart_lab/atlas/features/accessories.py#L150) · `timeline.playInterval`, `autoPlay` |
| [117 Toolbox](../demo/chart_lab/atlas/accessories.py#L168) | `toolbox` | `toolbox` | sessions and closing prices | [6 controls](../demo/chart_lab/atlas/features/accessories.py#L162) · `toolbox.feature` |
| [118 Title and subtitle](../demo/chart_lab/atlas/accessories.py#L176) | `title` | `title` | site and output | [7 controls](../demo/chart_lab/atlas/features/accessories.py#L173) · `title.text`, `subtext`, `left` |
| [119 Legend](../demo/chart_lab/atlas/accessories.py#L184) | `legend` | `legend` | months and hours by team | [20 controls](../demo/chart_lab/atlas/features/accessories.py#L183) · `legend.show`, `legend.overflow`, `series.stack` |
| [120 Tooltip](../demo/chart_lab/atlas/accessories.py#L197) | `tooltip` | `tooltip` | months and orders by region | [12 controls](../demo/chart_lab/atlas/features/accessories.py#L200) · `tooltip.trigger`, `series.smooth` |
