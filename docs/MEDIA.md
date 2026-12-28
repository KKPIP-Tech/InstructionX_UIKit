# 媒体组件（EXP）

[English](MEDIA.en.md) · [接口与示例](USAGE.md#媒体组件exp) · [回到项目首页](../README.md)

在审片工具里，点一下画面就能拿到原片像素和帧号。在多轨编辑器里，移动一段镜头时可以先看字幕、原声和标记将如何变化，再决定是否接受。两种应用可以共用同一套媒体控件，也可以只装一个检视器或一块电平表。

打开手册，在「媒体组件（EXP）→ 组合示例」中点击「打开媒体组合工作台」。示例的图像、字幕、波形和工程都由 Demo 生成，可以直接运行。

![海岸短片工作台，中央为 19 点蒙版，右侧为亮度波形，下方为主故事线、字幕、原声和附属轨](screenshots/media_workbench_dark.png)

## 拿一段镜头试试

1. **从停帧开始。** 工作台打开在第 480 帧。切换「取点」，点击灯塔。宿主使用 960 × 540 的全幅代理，读数映射回 3840 × 2160 的原片。切回「蒙版」，拖动塔顶的节点，松手后撤销一次。
2. **移动带声片段。** 点击「切分」，再点向右箭头「向后一位」。观察播放头、原声和关联对象。撤销后关闭「关联跟随」重试。单独隐藏「连接线」只改变绘制。
3. **校对一句字幕。** 打开「字幕校对」，点选一句，修改文字并确认。返回「剪辑」，定位到同一句。字幕条、画面叠字和校对列表共享标识。
4. **保存一个输出请求。** 在「输出设置」中加入队列，再编辑项目。先前的任务保留排队时的工程版本。这个队列模拟宿主回执，不写文件。

[工作台窗口](../demo/media_workbench.py)负责信号连接和预览。[示例工程](../demo/media_project.py)持有项目与最近 64 步历史。工作台预览显示主故事线和字幕，附属轨用于演示连接与编辑。完整的多层合成、解码和混音交给应用。

## 按需要选择控件

18 个公开的 `QWidget` 覆盖 24 组能力。控件从 `InstructionX_UIKit.components` 导入，帧、轨道、时间和请求类型从 `InstructionX_UIKit.media` 导入。可在手册中按类名搜索、开始独立示例或复制整段可运行的代码。全局搜索 `AV01` 至 `AV24` 可直达对应的媒体条目。在媒体分类及其条目内也可以输入 `M01` 至 `M24`，其他页面保留原有的航行仪表编号。

| 需要实现的功能 | 采用的控件 | 应用提供的内容 |
| --- | --- | --- |
| 原片拾取、钢笔蒙版、裁切变换、双帧划像与差值 | [VideoViewer](USAGE.md#videoviewer-视频检视器) | 帧、色彩描述、来源版本与编辑回执 |
| 示波与调色 | [VideoScopes](USAGE.md#videoscopes-视频示波器)、[ColorInspector](USAGE.md#colorinspector-调色面板) | 统计平面、参考范围、调色栈与 LUT |
| 播放与定位 | [MediaTransport](USAGE.md#mediatransport-播放控制条) | 时钟、能力、实际定位结果 |
| 素材库、胶片和源范围 | [MediaBin](USAGE.md#mediabin-素材库)、[Filmstrip](USAGE.md#filmstrip-胶片时间线) | 素材、缩略图、代理映射和原声组 |
| 时间标尺、多轨编辑和标记审阅 | [MediaTimeline](USAGE.md#mediatimeline-时间标尺与共享视野) | 时间基准、轨道、片段、标记和关联策略 |
| 多选属性与动画 | [ClipInspector](USAGE.md#clipinspector-片段属性检查器)、[KeyframeEditor](USAGE.md#keyframeeditor-关键帧曲线) | 参数模式、对象锁和局部时间映射 |
| 字幕区间与双语校对 | [CaptionEditor](USAGE.md#captioneditor-字幕轨道与双语校对) | 字幕、语言、重叠策略和转写候选 |
| 特效与转场 | [EffectBrowser](USAGE.md#effectbrowser-特效与转场浏览器) | 效果目录、可用源余量与预览回调 |
| 原声波形与电平 | [AudioWaveform](USAGE.md#audiowaveform-音频波形)、[AudioLevelMeter](USAGE.md#audiolevelmeter-多声道电平表) | 原始采样或峰值摘要、声道布局和计量块 |
| 频谱、瀑布与响度 | [SpectrumAnalyzer](USAGE.md#spectrumanalyzer-频谱与瀑布图)、[LoudnessHistory](USAGE.md#loudnesshistory-响度历史) | 频谱帧、时间戳、测量标准、整段或区间结果 |
| 对象定位与声道路由 | [SpatialAudioPanner](USAGE.md#spatialaudiopanner-空间音频点位)、[ChannelMatrix](USAGE.md#channelmatrix-声道路由矩阵) | 布局和端口版本、声对象坐标、增益和路由 |
| 导出范围、预检与队列 | [ExportPanel](USAGE.md#exportpanel-导出设置与任务) | 预设、原片检查、文件路径、编码服务和任务回执 |

## 第一个窗口

在仓库根目录[准备运行环境](USAGE.md#1-安装)，将下面的脚本保存为 `review.py`，再运行 `uv run --no-sync python review.py frame.png`。可以传入任意可读图片。不传参数时显示空态。点击画面可以在终端看到来源、帧号、时间、整数像素和 UV。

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
        raise SystemExit(f"无法读取图片 {path}")
    viewer.set_source("review", epoch=1)
    viewer.set_frame(MediaFrame(image, "review", 756, Fraction(756, 60), epoch=1))
viewer.show()
sys.exit(app.exec())
```

- `set_source` 选定可接受的来源和世代。切换素材、重新定位或断流重连时提升 `epoch`，让过期的解码结果失效。宿主要为每帧提供可识别的 `frame_id`。
- `pts` 以秒计，可用 `Fraction` 或 `MediaTime`。代理图覆盖全幅时通过 `source_size` 指明原片宽高。裁切和蒙版坐标以原片为准。视口逻辑坐标始于画面子控件的左上角，不包含工具栏。
- `map_to_source` 按已绘制的快照逆变换。黑边、右边界、下边界或不可逆变换返回 `None`。需要将源坐标投回画面时使用 `map_from_source`。按下后换帧，抬起不会误发点击。
- 当字幕需要与视频同时更新时，使用 `add_frame_layer`，提供绘制范围及包含文字、样式、位置的缓存键。只需跟随鼠标的辅助线可使用 `add_layer`。两种回调都接收同一个坐标映射。
- 控件在 GUI 线程接收数据。在界面线程调用 `viewer.open_inbox("review", epoch=1)`，将返回的入口交给工作线程。解码后调用 `inbox.push(frame)`，界面只保留最新的完整帧。交付后不能复写像素。借用外部内存的 `QImage` 应先复制或保证底层存储持续有效。

### 拖动与取消定位

素材监看与节目监看可在 `set_state` 或 `set_timebase` 指定不同的 `playback_id`。多视图共享一个时钟时，用 `cmd.sender_id` 找到发送请求的控件。把原命令交回它，再用 `set_position` 将已确认的时间广播给同域其他视图。

`MediaTransport.scrubbed` 提供预览帧。用 `command_requested` 接收松手后发出的定位请求，交给播放器并回填实际到达的帧号。宿主可把自己的取消操作绑定至 `cancel_scrub()`。收到 `scrub_cancelled` 后撤下预览，读取最新确认位置即可。取消预览不改变播放器的运行状态。

胶片时间线在定位和发送选区之前，先通过 `scrubbed(None)` 撤下已显示的临时画面。宿主可以调用 `Filmstrip.cancel_scrub()` 停止掠览、选区拖动和边缘滚动，保留最近确认的范围。

音频波形的 `scrubbed` 提供有效采样索引、精确秒数和版本。用 `scrub_finished` 撤下临时试听，分别监听 `seek_requested` 和 `range_requested` 处理定位和选区。调用 `cancel_scrub()` 可以撤销未完成的手势。

播放条和时间轴都可传入 `offset` 设置时码起点。需要跳号计数时使用精确帧率并显式传入 `drop_frame=True`。计数与 [FFmpeg 的时码规则](https://ffmpeg.org/doxygen/trunk/timecode_8c_source.html)对照验证。使用示例见[时码与时间单位](USAGE.md#mediatimeline-时间标尺与共享视野)。

### 已有 GPU 画面或分析结果

宿主已有 Qt RHI 纹理时，用 [VideoTexture](USAGE.md#直接从宿主的-qrhi-纹理取帧) 按当前设备借出 RGBA8 或 NV12。检视器在同一命令队列复制到自己的纹理，用于后续重绘和取点。每次借用对应同一帧，设备切换后可能再次请求。没有备用画面时，使用 `texture_requested` 的侧别和帧对象调用 `supply_texture`。A 侧的固定参考补图后仍保持锁定。

示波器用 `set_target(key)` 标明当前画面和区域。响应 `analysis_requested` 时，已有桶数据的应用直接回填 `set_scope_frame`，有原始整数分量的应用调用 `set_planes`。后者在支持的设备上使用计算着色器。监听 `scope_frame_changed` 获取就绪的结果，通过 `analysis_stats()` 查看实际路径。颜色转换、量程和统计版本由应用指定。

在「视频示波器」试用程序绘制的海岸插画、八色色条或十一阶灰阶。全画面上下翻转时，每列的样本分布保持不变。波形设置可调节迹线亮度，也能在 RGB 并排和叠加间切换。调用 `set_mode("rgb_overlay")` 检查三路信号重合处，用 `set_trace_gain(2)` 将显示增益提高一倍。「峰值轮廓」只提亮当前各列的最高和最低电平。可以用 `set_envelope(False)` 恢复纯密度图。调整显示不改变源像素和计数。

将指针放在太阳中心，亮度波形上会标出对应的高光。反过来指向波形，检视器会标出参与统计的源列。`set_sample` 使用宿主提供的像素和信号码值，`clear_sample` 清除标记。打开「单行分析」后拖动滑块，观察同一行从左到右的亮度。第 112 行穿过太阳，第 428 行穿过山体。

### 蒙版与跟踪

调用 `set_tool("mask")` 并以 `set_masks(paths, revision=7)` 传入有序图层。属性栏可编辑轮廓、羽化、反相和合成方式，也可以按编号选中重叠的点，输入源坐标与切线。提交单条路径时接收 `mask_edit_requested`。图层重排通过 `mask_stack_requested` 提交整组新顺序。

用钢笔创建新路径时，加入三个不同的顶点后首点会亮起。点击首点闭合，按「提交路径」确认。切换工具或进入双帧对比返回 False 时，先用 `mask_draft()` 检查尚未提交的路径。宿主可以让用户继续绘制、提交路径，或明确放弃后调用 `cancel_edit()`。换源、换帧或切换版本会令旧草稿失效。

异步分析前，调用 `begin_mask_tracking()` 获取当前帧和版本的凭证。宿主计算完毕后在 GUI 线程调用 `offer_mask_result(request, paths)`。用户可以保留手工草稿，也可以请求载入结果。切换镜头后旧凭证会失效。详情见[蒙版工具](USAGE.md#videoviewer-蒙版工具)。

## 一次剪辑怎样生效

把下面的代码保存为 `timeline.py`。运行后拖动 B 的中部，将其中心越过 C 的中心。C 和 B 的起点分别变为 240 和 420。把操作停在两个中心恰好重合的位置，顺序不变。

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
        view.reject_edit(edit.operation_id, "工程已更改")
        return
    if view.set_sequence(edit.after, operation_id=edit.operation_id):
        print(edit.kind, [(c.id, c.start) for c in edit.after.ordered["v"]])

view.edit_requested.connect(commit)
view.select_clip("b")
view.show()
sys.exit(app.exec())
```

这里用同步回填展示最短接入路径。实际应用在收到 `edit_requested` 后按 `operation_id` 去重，核对 `base_revision`、受影响的轨道和锁。成功时一次性持久化整个候选快照，再携同一操作标识调用 `set_sequence`。失败时调用 `reject_edit`。移动期间的 `edit_previewed` 只用于显示草稿。撤销恢复 `edit.before` 的内容并分配更高的修订号。

| 设置 | 作用 |
| --- | --- |
| `set_magnetic_enabled(True)` | 主故事线按相邻中心换序。收拢空隙是独立动作 |
| `set_follow_connections(True)` | 一并移动受影响片段所关联的字幕、音效等对象。关闭后，受影响的外接项保位并断开，重新打开不会自动接回 |
| `set_snap_policy(True, pixels=6)` | 用逻辑像素指定吸附容差，按当前时窗换算成时间 |
| `set_connections_visible(False)` | 隐藏连接线，保留关联和声音 |

前三项在新控件上默认独立关闭。Demo 工作台显式开启。视频区间使用左闭右开的帧范围，切点归右段。音频区间按样本计，保留分数帧率对应的采样相位。详情见[原声实例与声画同步](USAGE.md#原声实例与声画同步)。

## 接入声音

在已有 `QApplication` 的 GUI 线程构造电平表。下面的 `publish` 可由宿主的分析线程调用。输入按当前布局的声道顺序排列，每个块提供绝对峰值、平方和以及削波标志。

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

音频设备回调的线程隔离和缓冲由宿主负责。声道布局更新时提升版本并重新取得 `inbox()`。累计峰值、平方和及样本数可以保留短峰和不等长块的均方根。声道 ID 应在重排后保持稳定。频谱和响度组件使用应用提供的分析数据，不打开录音或播放设备。

播放器若要按视频帧驱动电平表，可以使用 `meter.set_auto_refresh(False)`。在界面线程选取视频帧时，对同一时刻的音频汇总调用 `inbox.seal()`，再在宿主锁外调用 `meter.refresh()`。晚到的块会进入下一批，短峰原样保留。断流时也需要继续调用 `refresh()`。

## 集成前核对

- **快捷键与文案。** 媒体组件不注册全局编辑快捷键。用 `add_marker` 等操作连接宿主命令，并在文本编辑或输入法组字时处理冲突。使用 `set_language`、`set_translations` 覆盖共享文案，素材名称、轨道名、参数标题和任务消息由宿主传入。
- **显示和回退。** 实窗视频通过 Qt RHI 上传 RGBA8 或 NV12，Qt 选择平台后端。时间轴与分析视口使用原生画布。读取 `render_stats()` 可区分当前后端和回退原因。NV12 支持 BT.601、BT.709、BT.2020 系数及全范围和有限范围。指定矩阵不会启用 HDR 显示管线。
- **验收范围。** 视频提交、工程帧率、代理预览速度和操作系统实显是四种读数。当前处于实验阶段，尚未在所有场景验证持续原生 4K60。音频格式认证、颜色管理、编解码、语音识别和真实设备同步由接入应用验证。
