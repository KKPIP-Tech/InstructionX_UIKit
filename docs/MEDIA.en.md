# Media components (EXP)

[中文](MEDIA.md) · [API examples in Chinese](USAGE.md#媒体组件exp) · [Project home](../README.en.md)

A review tool can identify the source pixel and frame beneath the pointer. A multitrack editor can show how moving a shot will affect captions, audio and markers before the project accepts the change. Pick the widgets you need for either task. A viewer or a meter can run on its own.

Open **媒体组件（EXP） → 组合示例 → 媒体组合工作台** in the interactive guide and select **打开媒体组合工作台**. The demo generates all the artwork, captions, waveforms and project data locally.

![The coastal project in dark mode, with a 19-point mask on a lighthouse, a luma waveform and connected video, caption and audio tracks](screenshots/media_workbench_dark.png)

## Try one shot

1. **Inspect a paused frame.** The workbench opens on frame 480. Switch to 取点 and click the lighthouse. The demo maps its 960 × 540 proxy to the full 3840 × 2160 source. Choose 蒙版, drag a node on the roof and undo the edit.
2. **Move a clip with sound.** Use 切分 to split the clip, then the right arrow (向后一位) to move it one place later. Watch the playhead, original sound and connected items. Undo and repeat with 关联跟随 off. The 连接线 switch only affects the drawing of the connections.
3. **Correct a caption.** Open 字幕校对, select a line, edit it and confirm. Return to 剪辑 and seek to the same line. The text overlay, timeline and caption list use the same cue ID.
4. **Queue an export.** Add a job under 输出设置 and make another edit. The job keeps the project revision it received when queued. The demo simulates status changes and writes no media files.

The [workbench window](../demo/media_workbench.py) connects signals and renders previews. The [demo project](../demo/media_project.py) owns the current snapshot and up to 64 history entries. The preview shows the primary storyline and captions. Additional tracks demonstrate connections and edits. Applications supply full layer compositing, decoding and mixing.

## Choose a widget

The 18 public widgets cover 24 areas of media work. Import widgets from `InstructionX_UIKit.components` and values such as frames, clips and requests from `InstructionX_UIKit.media`. Search the guide by class name to open an example and copy the complete script. Use `AV01` through `AV24` to reach media topics from anywhere. Within the media section, `M01` through `M24` also work. Elsewhere, these short codes open marine instruments.

| Task | Widgets | Supplied by the application |
| --- | --- | --- |
| Pixel picking, Bézier masks, framing, wipes and differences | [VideoViewer](USAGE.md#videoviewer-视频检视器) | Frames, color descriptions, source generations and edit acknowledgements |
| Scopes and grading | [VideoScopes](USAGE.md#videoscopes-视频示波器), [ColorInspector](USAGE.md#colorinspector-调色面板) | Analysis planes, reference ranges, grade stack and LUTs |
| Playback and seeking | [MediaTransport](USAGE.md#mediatransport-播放控制条) | Clock, capabilities and actual seek results |
| Source selection and skimming | [MediaBin](USAGE.md#mediabin-素材库), [Filmstrip](USAGE.md#filmstrip-胶片时间线) | Assets, thumbnails, proxy mapping and source audio groups |
| Ruler, multitrack editing and marker review | [MediaTimeline](USAGE.md#mediatimeline-时间标尺与共享视野) | Time base, tracks, clips, markers and editing policies |
| Multi-selection and animation | [ClipInspector](USAGE.md#clipinspector-片段属性检查器), [KeyframeEditor](USAGE.md#keyframeeditor-关键帧曲线) | Parameter definitions, locks and local time mapping |
| Subtitle timing and bilingual review | [CaptionEditor](USAGE.md#captioneditor-字幕轨道与双语校对) | Cues, languages, overlap policy and transcript candidates |
| Effects and transitions | [EffectBrowser](USAGE.md#effectbrowser-特效与转场浏览器) | Presets, available material on both sides of the cut and preview callbacks |
| Waveforms and metering | [AudioWaveform](USAGE.md#audiowaveform-音频波形), [AudioLevelMeter](USAGE.md#audiolevelmeter-多声道电平表) | Samples or peak summaries, channel layouts and meter blocks |
| Spectrum, waterfall and loudness | [SpectrumAnalyzer](USAGE.md#spectrumanalyzer-频谱与瀑布图), [LoudnessHistory](USAGE.md#loudnesshistory-响度历史) | Bins, timestamps, measurement profile and program or interval results |
| Object placement and routing | [SpatialAudioPanner](USAGE.md#spatialaudiopanner-空间音频点位), [ChannelMatrix](USAGE.md#channelmatrix-声道路由矩阵) | Layout and port revisions, object coordinates, gains and routes |
| Output range, preflight and queue | [ExportPanel](USAGE.md#exportpanel-导出设置与任务) | Presets, source checks, paths, encoders and job updates |

## Open a viewer

From the repository root, run `uv sync --locked --no-install-project`. Save this example as `review.py` and run `uv run --no-sync python review.py frame.png` with any readable image. The viewer opens empty if no path is supplied. Click inside the picture to print the source, frame number, presentation time, pixel and UV coordinates.

```python
from pathlib import Path
from fractions import Fraction
import sys

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import MediaFrame

app = QApplication([])
ThemeManager.instance().apply(app)
viewer = VideoViewer()
viewer.resize(1100, 680)
viewer.pointer_clicked.connect(
    lambda hit: print(hit.source_id, hit.frame_id, hit.pts, hit.pixel, hit.uv)
)
if len(sys.argv) > 1:
    path = Path(sys.argv[1])
    image = QImage(str(path))
    if image.isNull():
        raise SystemExit(f"Cannot read image {path}")
    viewer.set_source("review", epoch=1)
    viewer.set_frame(MediaFrame(image, "review", 756, Fraction(756, 60), epoch=1))
viewer.show()
sys.exit(app.exec())
```

- `set_source` restricts incoming frames to a source and generation. Increase `epoch` after changing assets, seeking or reconnecting to reject obsolete decoder results. Supply a distinct `frame_id` for each frame.
- Give `pts` in seconds as a `Fraction` or `MediaTime`. For a full-frame proxy, set `source_size` to the original dimensions. Crops and masks use original pixels. Logical viewport coordinates start at the top left of the picture area, excluding the toolbar.
- `map_to_source` uses the last drawn transform. Letterboxing, the excluded right and bottom edges, and singular transforms return `None`. Use `map_from_source` for the opposite direction. A press and release spanning two displayed frames will not trigger a pick.
- Use `add_frame_layer` to composite captions with the video frame. Provide the drawing bounds and a cache key that reflects text, style and placement. A pointer guide can use `add_layer`. Both callbacks receive the same coordinate mapping.
- Deliver frames on the GUI thread. For a background decoder, call `viewer.open_inbox("review", epoch=1)` on the GUI thread. Pass the returned inbox to the worker and call `inbox.push(frame)` after decoding. Only the latest complete frame waits for delivery. Keep submitted pixels immutable. Copy borrowed `QImage` data or retain its backing store for the entire time the frame is in use.

### Scrubbing and cancelling a preview

Assign a distinct `playback_id` to each source or program monitor with `set_state` or `set_timebase`. If several views share a clock, route the original command back to the widget identified by `cmd.sender_id`. Publish the confirmed time to the other views with `set_position`.

Use `MediaTransport.scrubbed` for preview frames. On release, handle the seek from `command_requested` and acknowledge the frame the player actually reached. Bind your own cancel action to `cancel_scrub()`. When `scrub_cancelled` fires, dismiss the preview and read the last confirmed position. Playback continues in its current state.

The filmstrip ends an active preview with `scrubbed(None)` before sending a seek or range request. Use `Filmstrip.cancel_scrub()` to end skimming, a range drag and edge scrolling while keeping the confirmed range.

Use `AudioWaveform.scrubbed` to preview a valid sample, its exact time in seconds and the source revision. End the preview on `scrub_finished` and handle `seek_requested` and `range_requested` separately. Call `cancel_scrub()` to discard a gesture without changing the confirmed range.

Pass an integer frame `offset` to the transport or timeline to set the timecode origin. To use drop-frame numbering, pass an exact rate such as `Fraction(30000, 1001)` and set `drop_frame=True`. The counter follows [FFmpeg’s timecode convention](https://ffmpeg.org/doxygen/trunk/timecode_8c_source.html). Frame indices, timestamps and sample positions stay unchanged.

### GPU frames and video scopes

Applications with Qt RHI textures can lend a pair of NV12 planes or one RGBA8 texture through [VideoTexture](USAGE.md#直接从宿主的-qrhi-纹理取帧). The viewer records a device-local copy and keeps its own texture for subsequent draws. The provider must return the same content if a device change requires a second acquisition. If a CPU fallback is unavailable, pass the side and the exact frame received through `texture_requested` to `supply_texture`. Replacing a missing A frame preserves the reference lock.

Call `set_target(key)` on the scope panel to specify the frame and region. Respond to `analysis_requested` with `set_scope_frame` for existing counts or `set_planes` for raw integer planes. The latter uses a compute shader on supported devices. Listen for `scope_frame_changed` to get the finished result. Check `analysis_stats()` for the path used. The host specifies the color conversion, signal range and analysis version.

Try a procedurally drawn coast, color bars or a grayscale step chart in Video Scopes. Flip the whole frame vertically and the waveform stays the same because each column still contains the same samples. Use Waveform settings to adjust trace intensity or switch between RGB parade and overlay. Call `set_mode("rgb_overlay")` to inspect overlapping channels and `set_trace_gain(2)` to double display gain. The peak envelope highlights the highest and lowest occupied levels in each column of the current frame. Use `set_envelope(False)` for density alone. These display options preserve the source values and counts.

Point at the sun to find its highlight on the luma waveform. Hover over the waveform to see which source columns contributed to a bin. Pass the source pixel and its signal values to `set_sample`. Call `clear_sample` on pointer exit. Switch to single-line analysis and move the slider. Line 112 crosses the sun and line 428 crosses the mountains.

### Masks and tracking

Call `set_tool("mask")`, then pass the ordered layers to `set_masks(paths, revision=7)`. The inspector lets you edit the outline, feathering, inversion and blend operation. Use the node list to select an obscured point and enter its source coordinates and tangent offsets. Listen for `mask_edit_requested` on a single path and `mask_stack_requested` when the order of the whole stack changes.

With the pen, the first point lights up after three distinct points. Click it to close the path, then select 提交路径 to commit. If `set_tool()` or `set_pair()` returns False, check `mask_draft()`. Let the user keep drawing, commit the path, or explicitly discard it with `cancel_edit()`. Changing the source, frame or revision invalidates the old draft.

Before starting a tracker, call `begin_mask_tracking()` to capture the current frame and revision. Return the result on the GUI thread with `offer_mask_result(request, paths)`. The user can keep a manual draft or request the new result. Changing shots invalidates the previous request. See the [mask API](USAGE.md#videoviewer-蒙版工具).

## Accept an edit

Save this script as `timeline.py`. Drag the middle of B until its center crosses the center of C. C now starts at 240 and B at 420. Stopping exactly at the shared center preserves their order.

```python
import sys

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.components import MediaTimeline
from InstructionX_UIKit.media import MediaClip, MediaSequence, MediaTrack

app = QApplication([])
ThemeManager.instance().apply(app)
view = MediaTimeline(overview=False)
view.resize(1152, 530)
view.set_sequence(MediaSequence(
    60, (MediaTrack("v", "V1", story=True),),
    (MediaClip("a", "v", 0, 240, "A"),
     MediaClip("b", "v", 240, 360, "B"),
     MediaClip("c", "v", 600, 180, "C")),
))
view.set_magnetic_enabled(True)
view.set_follow_connections(False)
view.set_snap_policy(True, pixels=6, targets=("edge", "marker", "head", "start"))

def commit(edit):
    if edit.base_revision != view.sequence().revision:
        view.reject_edit(edit.operation_id, "Project changed")
        return
    if view.set_sequence(edit.after, operation_id=edit.operation_id):
        print(edit.kind, [(c.id, c.start) for c in edit.after.ordered["v"]])

view.edit_requested.connect(commit)
view.select_clip("b")
view.show()
sys.exit(app.exec())
```

The example acknowledges edits synchronously. In a project, deduplicate `edit_requested` by `operation_id`, validate `base_revision` and check every affected track and lock. Commit the candidate snapshot atomically, then call `set_sequence` with the same operation ID. Call `reject_edit` on failure. Keep `edit_previewed` drafts out of history. Undo restores the contents of `edit.before` under a higher revision.

| Setting | Behavior |
| --- | --- |
| `set_magnetic_enabled(True)` | Reorder the primary storyline when a clip crosses its neighbor’s center. Closing gaps is a separate action |
| `set_follow_connections(True)` | Move connected captions, effects and other items with affected clips. With following off, affected items stay in place and detach. Turning following back on does not reattach them |
| `set_snap_policy(True, pixels=6)` | Specify a tolerance in logical pixels, converted to time for the current zoom |
| `set_connections_visible(False)` | Hide lines without changing attachments or sound |

The first three options default to off independently. The demo enables all three. Frame ranges are half-open and the cut belongs to the right segment. Audio ranges retain sample precision and fractional phase at non-integer frame rates. See [source audio and synchronization](USAGE.md#原声实例与声画同步).

## Feed a meter

Construct the meter on the GUI thread of an existing `QApplication`. An analysis worker may call `publish`. Each block supplies absolute peaks, sums of squares and clipping flags in the order of the current channel layout.

```python
from time import monotonic
from InstructionX_UIKit.components import AudioLevelMeter
from InstructionX_UIKit.media import Channel, ChannelLayout, MeterBlock

meter = AudioLevelMeter()
meter.set_channels(ChannelLayout(3, (Channel(11, "L"), Channel(12, "R")), "Main", 48000))
inbox = meter.inbox()

def publish(first_sample, count, peaks, sums_of_squares, clipped):
    block = MeterBlock(3, first_sample, count, peaks, sums_of_squares, clipped)
    return inbox.push(block, monotonic())
```

Keep device callbacks isolated from Python widgets. When the layout changes, increment its version and retrieve the new `inbox()`. Combining maxima, sums of squares and sample counts preserves transient peaks and correct RMS across unequal blocks. Keep channel IDs stable when reordering. Spectrum and loudness views consume analysis from the application and do not open audio devices.

To use the video clock for the meter, set `meter.set_auto_refresh(False)`. As you select each frame on the GUI thread, call `inbox.seal()` under the same lock used to publish the matching audio and video. Release the lock before calling `meter.refresh()`. Blocks arriving during rendering stay in the next batch, including short peaks. Keep calling `refresh()` during a dropout.

## Integration checks

- **Shortcuts and language.** Bind actions such as `add_marker` in your own command system. Resolve text focus and input method composition there. The widgets install no global media shortcuts. Set shared labels with `set_language` and `set_translations`. The application supplies asset names, track names, parameter captions and job messages.
- **Rendering.** The viewer uploads RGBA8 or NV12 via Qt RHI. Qt selects the platform backend. The timeline and analysis views use native canvases. Check `render_stats()` for the current backend and fallback reason. NV12 supports BT.601, BT.709 and BT.2020 coefficients with full or limited range. Specifying a matrix does not enable an HDR display pipeline.
- **Validation.** Frame submissions, project frame rate, proxy playback speed and actual system presentation measure different things. This series is experimental. Sustained native 4K60 has yet to pass across all scenarios. Validate color management, codecs, transcription, certified audio formats and hardware synchronization with the services used in your application.
