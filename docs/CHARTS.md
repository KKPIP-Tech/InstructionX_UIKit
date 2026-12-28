# 图表开发指南

[English](CHARTS.en.md) · [使用手册](USAGE.md) · [按用途查图](#图鉴索引)

想把实测曲线画在预期范围里，可以从 **038 区间带** 开始。要从曲面读出一条剖线，可以打开 **科学工作台**。同一个图鉴条目里可以播放数据、改配置、查看输入，再复制成独立运行的 Python 程序。

| [亮色图鉴](screenshots/chart_atlas_light.png) | [暗色三维曲面](screenshots/chart_surface_dark.png) |
| --- | --- |
| ![按用途筛选图鉴](screenshots/chart_atlas_light.png) | ![三维曲面与视角导航器](screenshots/chart_surface_dark.png) |

## 找到合适的示例

按[项目安装说明](../README.md)准备 Python 3.14 和锁定的 PySide6 6.12.0。以下命令从仓库根目录运行。`--no-sync` 适用于已经装好依赖的环境。

```shell
uv run --no-sync main.py
uv run --no-sync python -m demo.chart_lab atlas --entry 038
uv run --no-sync python -m demo.chart_lab atlas --entry surface3D --dark
uv run --no-sync python -m demo.chart_lab science
```

主窗口进入「高级组件 → ChartWidget」。用分类缩小范围，输入编号、标题或英文标识。点卡片进入预览，选择 30 Hz 或 60 Hz 播放，也可单步、局部修订、模拟重连。切到「配置」看输入，「脚本」复制可运行程序，「数据」核对读数。频率指 Demo 的目标换数节拍。旧页的 27 个示例仍可从「参数演示」进入。

打开「工作台」可查看多图交互。命令行中把最后一条命令的 `science` 替换成下列任一标识即可。

| 工作台 | 可以尝试的操作 |
| --- | --- |
| `monitor` 实时监控 | 在延迟分布中点选一根柱，核对样本与参考区间。 |
| `engineering` 工程测量与频谱 | 移动波形游标，比较同一时刻的频谱。 |
| `business` 经营与项目排程 | 选择甘特条，核对起止时间与项目进度。 |
| `finance` 量价与交易时段 | 缩放价格图，读取相同交易时段的成交量。 |
| `science` 空间响应与剖面 | 旋转曲面、移动剖线，沿距离读取响应值。 |

## 第一张图

先运行下面的完整程序。后面的片段按顺序插到最后一行 `sys.exit(app.exec())` 之前。独立窗口调用 `show()`，嵌入现有程序时用宿主的 `QApplication` 和布局。示例数据只存在于 Demo 和这些代码片段中。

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

`ChartWidget.validate_option(option)` 可在挂载前检查版本和扩展选项。系列数据还会在实际装入时校验。省略 `schema_version` 沿用版本 1。`set_option` 替换整张图，`update_option` 合并配置，其中 `series` 列表整体替换。修改单条线可用 `chart.update_series("Sample", {"lineStyle": {"width": 3}})`。用唯一名称，重名时优先使用索引。要更换类型、名称或坐标系，请提供完整配置。

### 样式、读数和本地化

- 缺省保留既有样式。`chartStyle.preset` 可选 `analysis`、`monitor`、`report`，`chartStyle.palette` 可选 `semantic` 或 `distinct`。按系列设置 `itemStyle`、`lineStyle`、`areaStyle`，支持状态样式的系列可另设 `emphasis`、`select`、`blur`。通过 `set_series_visible` 和 `set_series_selected` 区分隐藏与选中。
- 传入已翻译的 `title.text`、系列名、类目、单位、表头和导航器标签。切换语言时同时更新按名称引用的系列。使用 `time` 轴时传 Unix 毫秒，`timeZone` 默认 `UTC`，`timeFormat` 使用 Qt 格式。`log` 轴要求正数。
- 用 `item_at(pos)` 检查屏幕位置，用 `probe(x, y, series=...)` 读取场值。原始 `dataIndex` 用于返回宿主数据。需要键盘操作时启用 `keyboardNavigation`，在支持的图上用方向键和 Home、End 移动焦点，`focused_item()` 取当前项。宿主通过 `item_clicked`、`selection_changed`、`cursor_changed`、`view_range_changed` 接收变化。

## 更新数据

### 同一时刻的多条曲线

这里两条系列属于同一 `frameGroup`。先换整帧，再只改最后一行。`[start, end)` 含起点、不含终点，替换行数必须相同。示例第二次读数应为 10，区间为 4 到 11。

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

| 术语 | 用途 |
| --- | --- |
| `generation` | 一次数据源会话。重连后隔离旧任务，上一张完整图保留到新数据到达。 |
| `sequence` | 生产者的批次序号。追加要求连续，完整帧允许跳号。 |
| `timestamp_ns` | 与接收端同一单调时钟的采样时间，用于判断新鲜度。 |
| `revision` | 已发布的数据版本。补丁的 `base_revision` 必须匹配，组内可传按系列名索引的版本字典。 |
| `frameGroup` | 一次提交必须包含命中组的全部源系列。引用 `fieldRef` 的派生图层跟随源更新。跨窗口仍需宿主协调显示时序。 |

`False` 表示请求未应用，可读 `data_status()` 中的 `reason` 和 `revisions`。格式或尺寸错可能抛出 `ValueError` 或 `TypeError`。单系列可用 `set_series_data`、`append_series_data`、`patch_series_data`。数值场补丁可传 `{"blocks": [{"field": "values", "start": [0, 0], "values": [[1.0]]}]}`，起点遵循数组维度顺序。需要改变拓扑时优先给完整帧。原有高频折线仍可使用 `set_stream_data`。

**一次修订分多块到达时**，在宿主端收齐后一次提交。若事先知道分块范围，可在补丁里与 `blocks` 并列传 `"blockLayout": [{"field": "values", "start": [0, 0], "shape": [1, 1]}]`。每个块在清单中占一项，`field` 默认是 `values`，掩码可单列为 `mask`。提交顺序任意。同一字段的块不能重叠。缺块时同步调用返回 `False`，`reason` 为 `incomplete-blocks`。补全后按原基准版本重新提交整组。通道收到残缺包会请求重新同步。形状错误、重复块或未声明的块会导致校验失败。省略清单时仍按原约定把所传块视为完整的一次修订。

`field_slice()` 和 `linked_charts()` 的 `patch_data()` 同样支持分块清单。缺块时在相应子图的 `data_status()` 中查原因，两个窗格仍保留上一批数据。切换来源后，`section()` 中的 `revision` 和 `sourceGeneration` 对应实际可读的剖线，新来源先调用 `set_data()` 提交完整帧。

### 共享输入和后台线程

`dataset` 提供公共列，`encode` 把列映射到坐标。这里两条趋势共享时间列。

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

在 GUI 线程创建通道。采集线程只调用 `post`，避免从工作线程操作 QWidget。以下代码给 A 追加两行，B 保持原样。

```python
feed = trend.data_channel("A", mode="append", capacity=4096,
                          first_sequence=11, max_batches=16, max_gap_ms=150)
feed.resync_requested.connect(print)
accepted = feed.post([[4, 9], [5, 11]], sequence=11)
```

- `snapshot` 允许合并成最新快照，`append` 配合 `capacity` 保留滑动窗口，`patch` 传含 `base_revision`、`revision`、`patch` 的字典。`first_sequence` 规定首批。`max_batches` 与 `max_bytes` 限制待处理数据。
- `post` 返回是否收下，`applied` 报告应用状态。`status()` 可查积压、丢弃和采样年龄。默认复制输入。传 `release` 借用数组时，成功后保持只读，直到收到 `release(sequence)`。拒收时仍由调用方持有。回调可能在生产线程执行，避免直接访问 UI。
- 采集继续时，在 GUI 线程调用 `feed.set_paused(True)`，本通道的读数、选区和导出仍对应暂停时的数据。通道按序处理新批次，只留一个最新窗口，其数据另受 `max_bytes` 限制。调用 `feed.set_paused(False)` 一次追到最新，隐藏的视图在重新激活后才会更新。要停止采样，请由宿主暂停生产者。
- `status()` 的 `visible_sequence` 和 `buffered_sequence` 分别是通道最后已应用和暂存的批次号。`visible_age_ns`、`age_ns` 分别从这两类数据的接收时刻起算。暂停时可查 `frozen_bytes`、`buffered_bytes` 和追加窗口的 `pending_retired_rows`。当 `history_expired` 为真，宿主可提示“当前画面已超出保留窗口”。同一系列应只有一个写入者。若收到 `history-replaced` 或 `history-over-budget`，请从完整快照重新同步。
- 断流提示可设 `stale_ms` 并监听 `stale_changed`。缺号超出 `max_gap_ms` 或修订失配时处理 `resync_requested`。先停止旧生产者，在 GUI 线程关闭通道，调用 `reset_data_source()`，送入新来源的完整快照，再为下一批重建通道。停用页面时调用 `on_ui_deactivated()`，恢复用 `on_ui_activated()`。销毁前结束生产并 `close()`。

切换数据源时调用 `reset_data_source()`，从第零批或第一批重新开始。新源首次整批或追加前，旧值仍可查询，不能用新源的局部补丁改写。此时 `data_status()["retainedSources"]` 将尚待更新的源系列序号映射到旧代次。导出的每个系列带 `sourceGeneration`，在部分恢复时按它区分来源。新源第一批追加从空窗口开始。若要继续旧窗口，先整批传入需要保留的数据。

对账时，从同一次 `status()` 读取各项，未出现的计数按 0 处理。已接收的批次满足 `accepted = dequeued + pending + merged + discarded`。其中 `merged` 表示被新快照替代的待处理批次，`discarded` 包含关闭时清掉的积压。拒收另计。增量缺号超时后，`missing_ranges` 用左闭右开区间列出缺少的批次。出队、应用和屏幕显示是三个时刻，`visible_sequence` 只能证明数据已经应用。

### 游标、缩放与框选

`ChartLink` 连接坐标含义一致的图。`interval` 以毫秒计。`brush="x"` 只联动横向范围，`"xy"` 同步两轴。类目轴按序号对齐，宿主负责类目顺序和单位一致。`flush()` 立即应用待处理动作。

```python
from InstructionX_UIKit.charts.links import ChartLink

link = ChartLink(chart, trend, parent=chart, brush="x", interval=12)
chart.set_view_range(1, 3)
chart.set_cursor(2)
chart.set_brush_range(x=(1, 2))
link.flush()
chart.set_cursor(None)
```

数值轴用 `min > max` 反向显示时，`set_view_range` 和 `set_brush_range` 仍按从小到大传入端点。缩放和恢复沿用轴方向。`export_data("visible")` 中的 `xRange`、`yRange` 也按从小到大排列。

直方图默认接收 `[left, right, count]`。也可传 `binMode="samples"`、递增的 `edges` 和一维原始样本。相邻箱左闭右开，最后一箱含右端点。不等宽时设置 `density=True`，柱高表示密度，提示显示区间和计数。点选样本箱时，`dataIndex` 是箱号，`sourceIndex` 为 `None`。`sourceIndices` 是当前保留窗口中的行号，逐个加上 `sourceOffset` 得到该代数据内的原始行号。

## 二维场和剖面

标量矩阵形状为 `(ny, nx)`，矢量为 `(ny, nx, 2)`。轴严格单调，可递减。规则网格可用 `origin` 和 `spacing`，`location` 区分节点 `node` 与单元中心 `cell`。`direction` 为正交基。`valid=True` 表示有效，`mask=True` 表示遮挡。下例查询 `(0.5, 0)` 应读到 `0.25 K`。剖线的 `step` 使用数据坐标单位。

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

## 三维和独立导航器

从 `charts.three` 显式导入。这里复用上例的矩阵，用固定物理范围比较各帧。`grid3D.bounds` 给出最小、最大角点，`scale` 调整三轴显示比例。`camera.sensitivity` 单位为度/像素，相机快照中的角度用弧度。内嵌导航器和独立控件可以共享同一个相机。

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

| 操作 | 效果 |
| --- | --- |
| 左键或中键拖动，Shift 拖动，滚轮 | 分别旋转、平移和围绕指针缩放。Ctrl 或 Meta 拖动也可缩放，Esc 取消当前手势。 |
| 点击 ±Z、±Y、±X | 分别对齐 XY、XZ、YZ 面。对齐后深度方向投影重合，屏幕只标展开的轴。`align("+Z", flip=False)` 可重复回到同一面。 |
| 小键盘 1、3、7，Ctrl 加对应键 | 分别沿 −Y、+X、+Z 观察。Ctrl 选择反向。5 切换正交与透视，Home 复位。 |
| `brush3D.enabled` 下 Alt 拖动 | 框选点。`through` 决定是否包含被挡点。也可调用 `points_in_rect`。 |

体数据按 `(nz, ny, nx)` 排列，空间位置按 `(x, y, z)` 传入。`volume_probe`、`volume_section`、`set_slice_cursor` 用于体场取值与切片，`surface_section` 用于曲面剖线。`path_sample` 按时间查询轨迹，用 `maxTimeGap` 限制跨缺口连接。等值面、体素、切片与体绘制的成本不同，分开测量。

大体数据需要持续交互时，可在 GUI 线程为 `isosurface3D` 创建 `data_channel`，从采集线程 `post`。等值面在后台提取，每通道最多一项在途，进程内最多同时提取两项。换源会使旧结果失效，修改阈值后按新配置重新计算。用 `status()` 查看 `preparing`、`jobs_started`、`jobs_completed`、`jobs_discarded` 和 `last_prepare_ns`。最后一项仅计数值计算耗时。`submit_frame` 仍在调用线程同步准备，须从 GUI 线程调用。

`maxTriangles` 是单系列几何预算。等值面默认 150 万，曲面、网格、柱体、流管、张量椭球、体素和方向图等默认 400 万。超出预算会拒绝构建，宿主可调整范围或显式配置预算。二维场的轮廓、流线和三角网还会检查 400 万个屏幕几何点的上限。输入规模与可持续帧率需在目标硬件上实测。

## 量价组合与导出

`price_volume` 返回两份配置。蜡烛顺序是开、收、低、高。停牌在两张图的对应位置都给 `None`。交易日历、均线计算和告警策略由宿主提供。

```python
from InstructionX_UIKit.charts import templates

price, volume = templates.price_volume(
    ["A", "B", "C"], [[10., 12., 8., 13.], None, [12., 11., 10., 15.]],
    [300, None, 240], names=("Price", "Volume"),
)
market = templates.linked_charts(price, volume, ratio=(3, 1))
```

二维导出支持原始值 `raw`、可见范围 `visible` 和摘要 `summary`，三维只导出 `raw`。表格用 `refresh()` 显式更新。二维导出指定逻辑尺寸和 DPR，三维按当前视口导出，导航器默认关闭。以下片段会在当前目录写两张 PNG。

```python
table = chart.create_data_table(scope="visible", series="Sample")
snapshot = chart.export_data("raw", series="Sample")
image = chart.export_image(size=(960, 540), dpr=2.)
assert (image.width(), image.height()) == (1920, 1080)
assert chart.save_png("trend.png", size=(960, 540), dpr=2.)
assert space.save_png("surface.png", include_navigator=True)
```

## 接入旧项目与回退

1. 从 `alpha-v1.0.4` 或 `alpha-v1.0.5` 升级时，先保留现有 import、选项、注册顺序和主题，回放存档。测试分支中的 `tests/test_chart_release_replay.py` 核对旧导出、签名和宿主行为。保留原锁文件、安装包和未修改的配置副本。
2. 这些扩展随当前源码提供。旧包使用前检查 `hasattr(chart, "capabilities")`，再查 `capabilities()["series"]` 和 `["options"]`。旧宿主可继续传两条完整的 `line` 系列表达上下界。组合标识不能直接当作类型。回滚时停止生产者，关闭新通道，恢复上一版安装环境和相应配置，再回放同一输入，不要把含新类型的存档覆盖旧文件。
3. 实窗首帧后查看 `capabilities()`。二维看 `canvasActive`、`graphicsApi`、`directCanvas`，三维看 `deviceActive`、`backend` 和 `diagnostics()`。发生降级时检查 `fallbackReason`。平台图形 API 由 Qt 选择。`UIKIT_CHART_BACKEND=raster` 用于二维软件对照，`rhi` 为显式快照路径。设备不支持或画面异常时，宿主应保留源数据并停用受影响的实验视图。
4. 新增能力按实验范围验证。图鉴示例和 4K 压力负载不同，特别是 20,000 条行情、多层 512² 场、20 万面网格和 256³ 体。采样时间、数据提交、绘制提交与实际显示分别统计。短测、软件导出、单一平台的结果均不足以证明物理 4K 持续 60 FPS。跨平台实显、设备恢复与长时间运行仍需在目标环境验证。

## 图鉴索引

12 类共 120 项，涵盖 53 种二维系列（含原有 21 种）、14 种三维基础系列、37 种组合模式及 16 项配套。点击名称查看 Demo 的输入和配置。第二列用于搜索，第三列列出实际系列或选项。多个系列以 `+` 分隔，表示同一示例使用多个图层或视图。


### 趋势与对比

| 图鉴和示例源码 | 搜索标识 | 系列或配置项 | 输入 | 可调参数 |
| --- | --- | --- | --- | --- |
| [062 折线图](../demo/chart_lab/atlas/classic.py#L9) | `line` | `line` | [x, y] 实测与计划 | `lineStyle`、`showSymbol` |
| [063 柱状图](../demo/chart_lab/atlas/classic.py#L22) | `bar` | `bar` | 类目与多列数值 | `barWidth`、`stack` |
| [038 区间带](../demo/chart_lab/atlas/analysis.py#L24) | `rangeArea` | `rangeArea + line` | [x, 下界, 上界] 与 [x, 测量值] | `areaStyle`、`lineStyle` |
| [094 填充面积图](../demo/chart_lab/atlas/combos.py#L123) | `filledArea` | `line` | 类目与各月蓄水量 | `baseline`、`area_style`、`line_style` |
| [039 区间柱](../demo/chart_lab/atlas/analysis.py#L38) | `rangeBar` | `rangeBar` | [类目, 起点, 终点] | `itemStyle`、`barWidth` |
| [064 象形柱图](../demo/chart_lab/atlas/classic.py#L31) | `pictorialBar` | `pictorialBar` | 各区用量和容量 | `capacity · symbol`、`symbolUnit`、`symbolMargin`、`emptyColor` |
| [054 分带趋势图](../demo/chart_lab/atlas/analysis.py#L205) | `horizon` | `horizon` | [时间, 信号] | `baseline`、`bandWidth`、`bands` |
| [083 迷你趋势图](../demo/chart_lab/atlas/combos.py#L13) | `sparkline` | `line + scatter` | 各服务的时间序列 | `limits`、`endpoint`、`color` |
| [086 人口塔](../demo/chart_lab/atlas/combos.py#L46) | `population` | `bar` | [年龄层, 第一组人数, 第二组人数] | `gap`、`width` |
| [073 雷达图](../demo/chart_lab/atlas/classic.py#L148) | `radar` | `radar` | 维度上限与各组向量 | `compare · indicator.reference`、`shape`、`symbol`、`areaStyle` |
| [070 平行坐标图](../demo/chart_lab/atlas/classic.py#L118) | `parallel` | `parallel` | 维度配置与多列测量值 | `parallelAxis`、`axisOrder`、`axisFilters` |
| [071 主题河流图](../demo/chart_lab/atlas/classic.py#L128) | `themeRiver` | `themeRiver` | [周期, 数量, 主题] | `seriesOrder`、`smooth`、`gap`、`categoryColors` |

### 占比与目标

| 图鉴和示例源码 | 搜索标识 | 系列或配置项 | 输入 | 可调参数 |
| --- | --- | --- | --- | --- |
| [072 环形图（饼图）](../demo/chart_lab/atlas/classic.py#L141) | `pie` | `pie` | 扇区名称和数值 | `sectors · radius`、`padAngle`、`totalLabel`、`minPercent` |
| [075 漏斗图](../demo/chart_lab/atlas/classic.py#L171) | `funnel` | `funnel` | 按步骤排列的名称和数量 | `conversion · denominator`、`gap`、`label.position` |
| [084 百分比堆叠图](../demo/chart_lab/atlas/combos.py#L29) | `percentBar` | `bar` | 各渠道在每个地区的原值 | `order`、`label_min` |
| [041 瀑布图](../demo/chart_lab/atlas/analysis.py#L56) | `waterfall` | `waterfall` | 起始值、增量与合计标识 | `itemStyle`、`label` |
| [085 帕累托图](../demo/chart_lab/atlas/combos.py#L37) | `pareto` | `bar + line` | 类别与缺陷数量 | `target`、`dual_axis`、`line_style` |
| [047 子弹图](../demo/chart_lab/atlas/analysis.py#L131) | `bullet` | `bullet` | 当前值、目标值与参考区间 | `chartStyle.preset`、`grid` |
| [087 多重目标环](../demo/chart_lab/atlas/combos.py#L58) | `progressRing` | `pie` | 名称、实绩与目标 | `width`、`gap`、`start_angle` |
| [074 仪表盘](../demo/chart_lab/atlas/classic.py#L158) | `gauge` | `gauge` | 名称、测量值及上下限 | `thresholds · axisLine`、`pointer`、`target`、`peak` |
| [057 变宽堆叠图](../demo/chart_lab/atlas/special.py#L30) | `marimekko` | `marimekko` | [地区, 版本, 数量] | `gap`、`color` |

### 分布与关联

| 图鉴和示例源码 | 搜索标识 | 系列或配置项 | 输入 | 可调参数 |
| --- | --- | --- | --- | --- |
| [065 散点图](../demo/chart_lab/atlas/classic.py#L39) | `scatter` | `scatter` | [x, y, 点径] | `symbol`、`symbolSize` |
| [040 直方图](../demo/chart_lab/atlas/analysis.py#L48) | `histogram` | `histogram` | [箱左界, 箱右界, 频数] | `binMode`、`itemStyle` |
| [068 箱线图](../demo/chart_lab/atlas/classic.py#L82) | `boxplot` | `boxplot` | 五数概括、样本量和异常点 | `barWidth`、`medianLineStyle`、`outlierStyle` |
| [043 小提琴图](../demo/chart_lab/atlas/analysis.py#L81) | `violin` | `violin` | 分组名称、密度点列与分位数 | `maxWidth`、`areaStyle` |
| [069 热力图](../demo/chart_lab/atlas/classic.py#L99) | `heatmap` | `heatmap` | [列, 行, 值]，缺报使用 None | `gap`、`colorScale`、`label` |
| [042 误差棒](../demo/chart_lab/atlas/analysis.py#L65) | `errorBar` | `errorBar` | [x, 中心, 下界, 上界] | `capWidth`、`symbolSize` |
| [048 六边形密度图](../demo/chart_lab/atlas/analysis.py#L139) | `hexbin` | `hexbin` | [x, y] 或 [x, y, 权重] | `radius`、`colorScale` |
| [055 蜂群图](../demo/chart_lab/atlas/special.py#L9) | `beeswarm` | `beeswarm` | 带标识的分组测量值 | `symbolSize`、`groupWidth` |
| [050 山脊图](../demo/chart_lab/atlas/analysis.py#L161) | `ridgeline` | `ridgeline` | 分组名称与密度点列 | `overlap`、`areaStyle` |
| [103 雨云图](../demo/chart_lab/atlas/engineering.py#L98) | `raincloud` | `violin + boxplot + scatter` | 分组样本、密度与五数概括 | `jitter`、`max_width`、`box_width` |
| [101 经验累积分布图](../demo/chart_lab/atlas/engineering.py#L74) | `ecdf` | `line` | 一维时延样本 | `guides`、`line_style` |
| [089 Q–Q 分位数图](../demo/chart_lab/atlas/combos.py#L76) | `qqPlot` | `line + scatter` | [理论分位数, 样本分位数] | `reference`、`tails`、`tail_symbol` |
| [090 相关矩阵](../demo/chart_lab/atlas/combos.py#L84) | `correlation` | `heatmap` | 变量名与 [列, 行, 相关系数] | `precision`、`colors` |
| [102 均差图](../demo/chart_lab/atlas/engineering.py#L85) | `blandAltman` | `scatter` | 成对的读数与一致性界限 | `labels`、`outlier_symbol` |
| [066 涟漪散点图](../demo/chart_lab/atlas/classic.py#L52) | `effectScatter` | `effectScatter` | 测点位置、标识和涟漪相位 | `rippleEffect.clock`、`indices`、`symbolSize` |
| [056 集合交集图](../demo/chart_lab/atlas/special.py#L21) | `upset` | `upset` | 互斥集合列表与计数 | `sort`、`sets` |

### 层级与流向

| 图鉴和示例源码 | 搜索标识 | 系列或配置项 | 输入 | 可调参数 |
| --- | --- | --- | --- | --- |
| [077 矩形树图](../demo/chart_lab/atlas/classic.py#L192) | `treemap` | `treemap` | 目录树与叶节点数值 | `branches · gap`、`minLabelArea`、`breadcrumb` |
| [076 旭日图](../demo/chart_lab/atlas/classic.py#L182) | `sunburst` | `sunburst` | 带权重的多层树 | `branches · innerRadius`、`minAngle`、`ringWidth` |
| [078 树图](../demo/chart_lab/atlas/classic.py#L202) | `tree` | `tree` | 根节点与递归子节点 | `branches · orient`、`edge`、`collapsedPaths` |
| [053 冰柱图](../demo/chart_lab/atlas/analysis.py#L195) | `icicle` | `icicle` | 带名称和权重的嵌套子项 | `chartStyle.preset`、`grid` |
| [061 聚类树](../demo/chart_lab/atlas/special.py#L72) | `dendrogram` | `dendrogram` | [左子树, 右子树, 距离] | `threshold`、`lineWidth`、`labels` |
| [079 桑基图](../demo/chart_lab/atlas/classic.py#L218) | `sankey` | `sankey` | 节点与带流量的连接 | `network · nodeWidth`、`nodeGap`、`curveness`、`lineStyle` |
| [080 关系图](../demo/chart_lab/atlas/classic.py#L232) | `graph` | `graph` | 节点和连接的完整快照 | `network · layout`、`force`、`draggable`、`fixedPositions` |
| [052 弦图](../demo/chart_lab/atlas/analysis.py#L184) | `chord` | `chord` | 节点与带权重的连接 | `gap`、`ringWidth` |
| [081 路径线图](../demo/chart_lab/atlas/classic.py#L244) | `lines` | `lines` | 站点、路线坐标和亮点相位 | `lineStyle`、`symbol`、`trailEffect.clock` |
| [082 分区地图](../demo/chart_lab/atlas/classic.py#L255) | `map` | `map` | 分区轮廓与按名称匹配的数值 | `geo.regions`、`colorScale`、`itemStyle` |

### 监控与排程

| 图鉴和示例源码 | 搜索标识 | 系列或配置项 | 输入 | 可调参数 |
| --- | --- | --- | --- | --- |
| [045 状态时间图](../demo/chart_lab/atlas/analysis.py#L106) | `statusTimeline` | `statusTimeline` | [行, 开始, 结束, 状态] | `hatchedStates`、`rowHeight` |
| [059 甘特图](../demo/chart_lab/atlas/special.py#L49) | `gantt` | `gantt` | 任务标识、起止、进度与依赖 | `chartStyle.preset`、`grid` |
| [049 事件栅格图](../demo/chart_lab/atlas/analysis.py#L149) | `eventRaster` | `eventRaster` | [通道, 时间, 事件标识] | `rowHeight`、`lineWidth` |
| [060 火焰图](../demo/chart_lab/atlas/special.py#L62) | `flame` | `flame` | [函数路径, 采样数] | `chartStyle.preset`、`grid` |
| [088 控制图](../demo/chart_lab/atlas/combos.py#L65) | `controlChart` | `line + scatter` | 测量序列、中心线和上下限 | `line_style`、`symbol_size` |

### 金融行情

| 图鉴和示例源码 | 搜索标识 | 系列或配置项 | 输入 | 可调参数 |
| --- | --- | --- | --- | --- |
| [067 K 线图](../demo/chart_lab/atlas/classic.py#L73) | `candlestick` | `candlestick` | [开盘, 收盘, 最低, 最高] | `hollow`、`upperWickWidth`、`lowerWickWidth` |
| [104 量价联动图](../demo/chart_lab/atlas/engineering.py#L114) | `priceVolume` | `candlestick + bar` | 日期、开收低高价、成交量 | `hollow`、`body_width`、`ratio` |
| [092 OHLC 短划线图](../demo/chart_lab/atlas/combos.py#L103) | `ohlcBar` | `candlestick` | 各交易日的开收低高价 | `tick_length`、`wick_width` |
| [091 订单簿深度图](../demo/chart_lab/atlas/combos.py#L95) | `depthBook` | `line` | 买卖两侧的 [价位, 该档数量] | `opacity`、`spread`、`colors` |
| [046 价格成交量分布](../demo/chart_lab/atlas/analysis.py#L120) | `volumeProfile` | `volumeProfile` | [价格下界, 价格上界, 买量, 卖量] | `chartStyle.preset`、`grid` |
| [051 价量足迹图](../demo/chart_lab/atlas/analysis.py#L171) | `footprint` | `footprint` | [时间, 价位, 买量, 卖量] | `chartStyle.preset`、`grid` |
| [058 砖形图](../demo/chart_lab/atlas/special.py#L41) | `renko` | `renko` | [交易日, 收盘价] | `brickSize`、`reversal`、`includePartial` |

### 信号与工程

| 图鉴和示例源码 | 搜索标识 | 系列或配置项 | 输入 | 可调参数 |
| --- | --- | --- | --- | --- |
| [044 时频谱图](../demo/chart_lab/atlas/analysis.py#L92) | `spectrogram` | `spectrogram` | 时间、频率与时频矩阵 | `colorScale`、`unit` |
| [100 离散信号图](../demo/chart_lab/atlas/engineering.py#L63) | `stem` | `lines + scatter` | [序号, 测量值] | `symbol`、`width`、`baseline` |
| [097 波特图](../demo/chart_lab/atlas/engineering.py#L29) | `bode` | `line` | [频率, 幅值, 相位] | `unwrap`、`cutoff`、`limits` |
| [098 奈奎斯特曲线](../demo/chart_lab/atlas/engineering.py#L39) | `nyquist` | `line + scatter` | [频率, 实部, 虚部] | `critical`、`conjugate`、`arrow_interval` |
| [096 史密斯圆图](../demo/chart_lab/atlas/engineering.py#L19) | `smith` | `line` | [频率, 电阻, 电抗] | `reference`、`highlight`、`frequency_unit` |
| [099 相平面轨迹](../demo/chart_lab/atlas/engineering.py#L50) | `phasePortrait` | `line` | [时间, 位移, 速度] | `tail`、`until`、`origin` |
| [095 三元相图](../demo/chart_lab/atlas/engineering.py#L11) | `ternary` | `scatter` | [组分甲, 组分乙, 组分丙] | `vertices`、`divisions`、`highlight` |
| [093 风玫瑰图](../demo/chart_lab/atlas/combos.py#L111) | `windRose` | `bar` | 方位与各风速档频率 | `gap`、`maximum`、`colors` |

### 二维场

| 图鉴和示例源码 | 搜索标识 | 系列或配置项 | 输入 | 可调参数 |
| --- | --- | --- | --- | --- |
| [025 连续标量场](../demo/chart_lab/atlas/fields.py#L33) | `scalarField` | `scalarField` | x、y、数值矩阵与掩码 | `interpolation`、`colorScale` |
| [026 二维等值线](../demo/chart_lab/atlas/fields.py#L41) | `contour` | `contour` | 标量网格与等值级 | `majorEvery`、`majorLineStyle`、`label` |
| [027 填色等值区](../demo/chart_lab/atlas/fields.py#L48) | `filledContour` | `contour` | 标量网格与分级阈值 | `levels`、`colorScale` |
| [029 二维矢量场](../demo/chart_lab/atlas/fields.py#L72) | `vectorField` | `vectorField` | 规则网格与 values[行, 列, 2] | `density`、`length`、`colorScale` |
| [030 二维流线图](../demo/chart_lab/atlas/fields.py#L79) | `streamline` | `streamline` | 带标识的种子与积分点列 | `arrowInterval`、`lineStyle` |
| [035 场剖面联动](../demo/chart_lab/atlas/fields.py#L133) | `fieldSlice` | `templates.field_slice()` | 标量网格与剖线端点 | `step`、`line_style`、`color_scale` |
| [028 非结构网格场](../demo/chart_lab/atlas/fields.py#L56) | `meshField` | `meshField` | 节点 P、三角形 F 与节点值 | `showEdges`、`lineStyle` |
| [031 线积分卷积图](../demo/chart_lab/atlas/fields.py#L93) | `lic` | `vectorField` | 规则矢量网格与噪声种子 | `lic.radius`、`lic.contrast`、`density` |
| [032 二维张量场](../demo/chart_lab/atlas/fields.py#L99) | `tensorField` | `tensorField` | [x, y, Txx, Txy, Tyy] | `size`、`unit` |
| [033 风羽图](../demo/chart_lab/atlas/fields.py#L108) | `windBarb` | `windBarb` | [x, y, 东向量, 北向量] | `length`、`width` |
| [034 粒子迹线图](../demo/chart_lab/atlas/fields.py#L119) | `particleTrace` | `particleTrace` | [粒子标识, 时间, x, y] | `lifetime`、`tailLength`、`headSize` |
| [036 微分方程方向场](../demo/chart_lab/atlas/fields.py#L140) | `slopeField` | `vectorField + line + scatter` | [x, y, 斜率]、初值与解曲线 | `length`、`density`、`lineStyle` |
| [037 标量与矢量叠加](../demo/chart_lab/atlas/fields.py#L156) | `fieldOverlay` | `scalarField + contour + vectorField` | 同域标量、矢量与等值级 | `colorScale`、`levels`、`density` |

### 三维几何

| 图鉴和示例源码 | 搜索标识 | 系列或配置项 | 输入 | 可调参数 |
| --- | --- | --- | --- | --- |
| [001 三维曲面图](../demo/chart_lab/atlas/space.py#L31) | `surface3D` | `surface3D` | x、y 与 values[行, 列] | `interval`、`lineStyle`、`colorScale` |
| [002 三维散点图](../demo/chart_lab/atlas/space.py#L38) | `scatter3D` | `scatter3D` | ids 与 vertices[N, 3] | `symbolSize`、`brush3D`、`grid3D.bounds` |
| [003 三维轨迹图](../demo/chart_lab/atlas/space.py#L51) | `line3D` | `line3D` | [时间, x, y, z] | `timeCursor`、`maxTimeGap`、`symbolInterval` |
| [004 三维柱状图](../demo/chart_lab/atlas/space.py#L64) | `bar3D` | `bar3D` | [x, y, 起点, 终点] | `barWidth`、`zeroPlane` |
| [005 三维气泡图](../demo/chart_lab/atlas/space.py#L74) | `bubble3D` | `scatter3D` | [id, x, y, z, 权重] | `sizeRange`、`minSize`、`maxSize`、`brush3D` |
| [006 非规则三角曲面](../demo/chart_lab/atlas/space.py#L86) | `mesh3D` | `mesh3D` | vertices、faces 与顶点值 | `showEdges`、`lineStyle` |
| [007 三维线框图](../demo/chart_lab/atlas/space.py#L102) | `wireframe3D` | `surface3D` | x、y 与高度矩阵 | `interval`、`hiddenLine` |
| [008 参数曲面图](../demo/chart_lab/atlas/space.py#L112) | `parametric3D` | `mesh3D` | 参数曲面 P[v, u, 3] | `interval`、`showEdges` |
| [009 三维等值线](../demo/chart_lab/atlas/space.py#L124) | `contour3D` | `surface3D` | 高度矩阵与等值级 | `baseline`、`projectBase`、`contourStyle` |
| [010 地形高程图](../demo/chart_lab/atlas/space.py#L131) | `terrain3D` | `surface3D` | 水平坐标与高程矩阵 | `exaggeration`、`levels`、`baseline` |
| [011 三维瀑布频谱](../demo/chart_lab/atlas/space.py#L142) | `waterfall3D` | `line3D` | 时间、频率与幅值矩阵 | `spacing`、`showPeaks` |
| [012 三维带状图](../demo/chart_lab/atlas/space.py#L154) | `ribbon3D` | `line3D` | 左右边界各为 [N, 3] | `colorScale`、`grid3D.scale` |
| [023 三维关系网络](../demo/chart_lab/atlas/volume.py#L148) | `network3D` | `network3D` | 带标识的节点与有向边 | `bundle`、`edgeWidth`、`edgeOpacity` |

### 三维场与体数据

| 图鉴和示例源码 | 搜索标识 | 系列或配置项 | 输入 | 可调参数 |
| --- | --- | --- | --- | --- |
| [013 三维矢量场](../demo/chart_lab/atlas/volume.py#L11) | `vectorField3D` | `vectorField3D` | 位置 P 与矢量 U 各为 [N, 3] | `length`、`equalLength`、`anchor` |
| [014 三维流线图](../demo/chart_lab/atlas/volume.py#L34) | `streamline3D` | `streamline3D` | 路径顶点、分段偏移与速度 | `showSeed`、`arrowInterval`、`width` |
| [015 三维流管图](../demo/chart_lab/atlas/volume.py#L43) | `streamtube3D` | `streamline3D` | 折线、分段偏移与半径 | `sides`、`caps` |
| [016 正交切片图](../demo/chart_lab/atlas/volume.py#L59) | `slice3D` | `slice3D` | values[z, y, x]、原点与间距 | `cursor`、`crosshair`、`crosshairStyle` |
| [017 三维等值面](../demo/chart_lab/atlas/volume.py#L66) | `isosurface3D` | `isosurface3D` | 体数据、阈值与第二属性 | `threshold`、`inside`、`colorScale` |
| [018 体绘制](../demo/chart_lab/atlas/volume.py#L78) | `volume3D` | `volume3D` | 体数据与颜色、透明度映射 | `step`、`transfer` |
| [019 体素图](../demo/chart_lab/atlas/volume.py#L86) | `voxel3D` | `voxel3D` | 稀疏 [i, j, k, 值] 与间距 | `excludeBoxes`、`showEdges` |
| [020 有限元变形图](../demo/chart_lab/atlas/volume.py#L99) | `deformation3D` | `deformation3D` | 节点、单元、位移与节点值 | `factor`、`showOriginal`、`showEdges` |
| [021 三维张量椭球](../demo/chart_lab/atlas/volume.py#L117) | `tensor3D` | `tensor3D` | 位置与六个对称张量分量 | `axisWidth`、`detail` |
| [022 不确定性椭球](../demo/chart_lab/atlas/volume.py#L132) | `uncertainty3D` | `tensor3D` | 均值、协方差与观测点 | `factor`、`pointSize`、`opacity` |
| [024 三维方向图](../demo/chart_lab/atlas/volume.py#L162) | `radiation3D` | `mesh3D` | 方位、仰角与增益矩阵 | `mapping`、`azimuthCut`、`referenceSphere` |

### 坐标与标注

| 图鉴和示例源码 | 搜索标识 | 系列或配置项 | 输入 | 可调参数 |
| --- | --- | --- | --- | --- |
| [105 直角坐标系](../demo/chart_lab/atlas/accessories.py#L16) | `grid` | `grid` | 类目、交付数与计划数 | `grid.left`、`grid.right`、`grid.top` |
| [106 极坐标系](../demo/chart_lab/atlas/accessories.py#L26) | `polar` | `polar` | [方向, 频率] | `polar.shape`、`radiusAxis` |
| [107 单轴坐标系](../demo/chart_lab/atlas/accessories.py#L39) | `singleAxis` | `singleAxis` | 两组成绩序列 | `singleAxis`、`symbolSize` |
| [108 日历坐标系](../demo/chart_lab/atlas/accessories.py#L50) | `calendar` | `calendar` | [自然日, 提交数] | `calendar.range`、`cellSize`、`wrap` |
| [109 区间标注](../demo/chart_lab/atlas/accessories.py#L64) | `markArea` | `markArea` | 折线与两个区间端点 | `markArea.data` |
| [110 极值标注](../demo/chart_lab/atlas/accessories.py#L72) | `markPoint` | `markPoint` | 时序值与极值类型 | `markPoint.data` |
| [111 参考线](../demo/chart_lab/atlas/accessories.py#L79) | `markLine` | `markLine` | 产量与目标值 | `markLine.data`、`lineStyle` |
| [112 图形叠加](../demo/chart_lab/atlas/accessories.py#L86) | `graphic` | `graphic` | 任务计数与装饰图元 | `graphic.shape`、`graphic.style` |

### 交互与配套

| 图鉴和示例源码 | 搜索标识 | 系列或配置项 | 输入 | 可调参数 |
| --- | --- | --- | --- | --- |
| [113 数据缩放](../demo/chart_lab/atlas/accessories.py#L97) | `dataZoom` | `dataZoom` | 时刻与用电功率 | `dataZoom.start`、`dataZoom.end` |
| [114 矩形刷选](../demo/chart_lab/atlas/accessories.py#L107) | `brush` | `brush` | [语文, 数学] | `brush.outOfBrush.opacity` |
| [115 数值颜色映射](../demo/chart_lab/atlas/accessories.py#L117) | `visualMap` | `visualMap` | [时段, 星期, 客流量] | `visualMap.min`、`max`、`orient` |
| [116 时间轴](../demo/chart_lab/atlas/accessories.py#L127) | `timeline` | `timeline` | 季度与每季完整系列 | `timeline.playInterval`、`autoPlay` |
| [117 工具栏](../demo/chart_lab/atlas/accessories.py#L138) | `toolbox` | `toolbox` | 交易日与收盘价 | `toolbox.feature` |
| [118 标题与副标题](../demo/chart_lab/atlas/accessories.py#L146) | `title` | `title` | 车间名称与产量 | `title.text`、`subtext`、`left` |
| [119 图例](../demo/chart_lab/atlas/accessories.py#L154) | `legend` | `legend` | 月份与各团队工时 | `legend.show`、`series.stack` |
| [120 悬浮提示框](../demo/chart_lab/atlas/accessories.py#L163) | `tooltip` | `tooltip` | 月份与两区订单量 | `tooltip.trigger`、`series.smooth` |
