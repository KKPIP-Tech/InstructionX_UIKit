# 同窗图表合成、缩放与蓝图落点复核（2026-12-19）

源码 `ceafc02`，测试 `cbca551`。**功能检查通过，真实 4K 性能尚未通过。** Windows 上使用当前项目的 PySide6 6.11.1，DPR 1.5，120 Hz，Qt 自动选择 Direct3D 11。没有调整包或依赖版本。

## 现象与改动

1. 图表与进度条同窗变化时，Qt 会把有更新的纹理控件矩形合并到普通控件的更新区域。[Qt 6.11.1 的区域计算](https://github.com/qt/qtbase/blob/v6.11.1/src/widgets/kernel/qwidgetrepaintmanager.cpp#L744-L792)和[窗口底图的上传逻辑](https://github.com/qt/qtbase/blob/v6.11.1/src/gui/painting/qbackingstoredefaultcompositor.cpp#L85-L114)解释了为什么读取更新区域有助于定位开销。区域很小时，非空底图更新仍可能触发图像复制。
2. `89f93bc` 将图表和蓝图已有的纹理更新合入同窗的更新请求。只对已经实际绘制并提交、尺寸和 DPR 一致、可见且使用不透明背景的直接 Canvas 启用。首帧、设备重建、隐藏、换窗、窗口效果及原生子表面等走 Qt 常规路径。定时器仍合并连续写入，绘制时仍检查最新状态。Qt 负责[实际绘制](https://github.com/qt/qtbase/blob/v6.11.1/src/widgets/kernel/qrhiwidget.cpp#L234-L259)及[窗口提交](https://github.com/qt/qtbase/blob/v6.11.1/src/widgets/kernel/qrhiwidget.cpp#L322-L332)。
3. `007d019` 处理[设置尺寸时立即绘制](https://github.com/qt/qtbase/blob/v6.11.1/src/widgets/kernel/qrhiwidget.cpp#L213-L223)的情况。图表和蓝图在设置视口尺寸之前完成布局或可见性调整。只有上一帧已提交、新尺寸已画好且没有待处理写入时，才省去重复请求。
4. `ceafc02` 修复了同一轮窗口合成期间处理两次绘制的蓝图回退。落点已经画到纹理时，透明节点的移动还可能带来一次重绘。旧流程提前重放了整个静止场景。现在等这一落点实际提交，才安排清理。撤销或内容改变仍会使旧场景失效。

## 4K 同窗采样

测试 `27e82ce` 增加可选的同窗合成计时。两图各 4 条折线，每条 20,000 点，另含 12 个蓝图节点、11 条流动连线、增量 Markdown、滑块和进度条。每批数据摘要一致。窗口 2560×1440 逻辑像素，物理 3840×2160。使用测试窗口的被动模式，关闭进程资源采样。原始目录是 `temp/performance/<源码完整提交号>/realtime/<标签>/`。

| 源码和测试 | 标签 | 每轮秒数 | 左图 Qt 提交次数 | 两图各自的新数据次数/秒 | 左图新数据间隔 P95 毫秒 | P99 毫秒 |
|---|---|---:|---:|---:|---:|---:|
| `147f6ba` / `27e82ce` | mix_27e82ce_4k | 3.6 | 187、194 | 48.04、48.61 | 36.01、34.88 | 44.78、41.01 |
| `89f93bc` / `9be10dc` | mix_9be10dc_4k | 3.6 | 229、261 | 55.49、60.35 | 30.50、31.48 | 41.14、35.26 |
| `007d019` / `e8baadd` | mix_e8baadd_4k | 5.2 | 307、317、307 | 52.66、54.85、53.18 | 33.31、30.09、31.80 | 41.42、35.99、37.98 |

全部七轮功能检查通过、无过期折线绘制。原始窗口请求与左图提交时间逐条匹配，无溢出或缺失。七轮性能均未通过，脚本退出码为 2。任意同窗控件都可以触发提交。表格中新数据只计确实绘制并提交了更高数据序号的帧，分母为整轮记录时长。时间间隔使用相邻新数据的实际提交时刻。

按一次请求内真正画过的控件分组，以下只取两次 3.6 秒实验中的两类。面积是更新区域的外接矩形按 DPR 折算的百万物理像素。耗时是每组平均值，合成起点来自 Qt 调试消息。这段时间包括 CPU、驱动和等待，不能用来推算 GPU 指令耗时。

| 同窗绘制内容 | 源码 | 样本数 | 外接矩形面积 | 请求到提交毫秒 | 合成起点到提交毫秒 |
|---|---|---:|---:|---:|---:|
| 两图、滑块和进度条 | `147f6ba` | 24、34 | 5.123、5.294 | 19.48、19.96 | 11.74、12.11 |
| 两图、滑块和进度条 | `89f93bc` | 40、42 | 0.068、0.130 | 15.79、14.63 | 9.77、8.65 |
| 两图和正文 | `147f6ba` | 23、27 | 7.541、7.272 | 24.68、22.41 | 12.30、12.03 |
| 两图和正文 | `89f93bc` | 24、26 | 1.171、1.083 | 21.99、18.29 | 10.62、9.16 |

仅两图绘制时，两批共四轮的请求到提交均值为 5.24～6.60 毫秒。加入普通控件后仍有显著开销。各轮存在波动，不能据此宣称稳定达到每秒 60 帧。

## 图表窗口与蓝图拖动

- `a3bab1b`、`e8baadd` 覆盖稳定帧、窗口移动归属、窗口销毁、连续写入以及同窗缩放。两张图的更新合并到一次绘制，改挂后原窗口的请求不再驱动图表。四次稳定缩放中图表和蓝图各绘制一次。提交前再来新数据时检查最终值。
- `007d019` 的 Demo 入口回归核对了 2,095 次绘制与 129 项图形内容。快速切页、隐藏时换肤、改动 76 项参数、16 图同屏、实时页面暂停恢复、最小化还原均通过。检查从窗口客户区取图，避免图表自身抓图触发补绘。Windows 客户区检查不能证明外部显示时间。
- `cbca551` 强制在一次提交前绘制两次，要求两次都保留落点和静止纹理，之后检查释放和一次撤销。亮暗主题和 125%、150% 两档缩放通过，裁剪与重画的最大平均通道差为零。`ceafc02` 的示例图中，load_image 和 cnn 各 8 个中间位置、最终像素、遮挡、连线及撤销通过，事件到提交最大 4.82、9.99 毫秒。

使用 Demo 的千节点、5,000 条边、25% 缩放和定向 Qt 输入。每组四次手势，按下立即拖动与按住 150 毫秒后拖动交替进行，各输入 25 个位置，再在不同坐标松手。每次都检查落点、属性表单顺序和单次撤销。

| 源码 | 窗口逻辑尺寸 | 四次释放到提交毫秒 | 四次最长间隔中的最大值 |
|---|---|---|---:|
| `007d019` | 1440×900 | 66.82、43.78、41.20、41.96 | 73.12 |
| `ceafc02` | 1440×900 | 20.83、17.81、15.31、15.96 | 31.89 |
| `007d019` | 2560×1440 | 95.02、102.59、86.18、87.76 | 110.28 |
| `ceafc02` | 2560×1440 | 39.90、39.16、32.07、33.33 | 60.23 |

`ceafc02` 普通窗口连续拖动三轮，每轮 2.4 秒，前两轮最长 26.01、20.53 毫秒。**第三轮有一次 206.28 毫秒间隔，判为失败。** 输入间隔 202.52 毫秒，事件循环最长 197.75 毫秒，未记录到 Python 垃圾回收。缺少这次停顿的事件级记录，原因未确定。开启事件计时后四轮各 3.2 秒，最长分别为 22.62、18.88、19.70、21.16 毫秒。后四轮不覆盖前一批的失败。

以上均为 Windows 上的短时诊断。真实系统指针、外部呈现、窗口操作五轮、4K 每轮至少 60 秒共五轮、长期资源与其他平台均未在这里验收。更早的首次移动失败见[按下与首次移动](2026-12-19-blueprint-first-move.md)。

## 复测

在 `uniform_test` 根目录运行，保持原虚拟环境。每批使用未占用的输出路径。脚本仅在测试分支，机器原始记录不提交。

```powershell
Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
uv run --frozen --no-sync tests/test_canvas_gallery_window.py
.venv\Scripts\python.exe tests/test_canvas_frame_pacing.py
.venv\Scripts\python.exe tests/test_blueprint_stationary_layer.py
.venv\Scripts\python.exe tests/test_blueprint_drag_native.py --client
.venv\Scripts\python.exe tests/perf/run_blueprint_press.py --large --screen-size --output temp/check-composition-press.json
.venv\Scripts\python.exe tests/perf/run_blueprint_drag.py --large --zoom 0.25 --rounds 4 --seconds 3.2 --trace --profile-events --no-resources --output temp/check-composition-drag.json
$source = git rev-parse uniform_style
.venv\Scripts\python.exe tests/perf/run_realtime.py --windowed --passive --logical-width 2560 --logical-height 1440 --source-sha $source --tag check-composition --rounds 2 --seconds 3.6 --warmup 0.5 --profile-events --profile-composition --enforce --no-resources --only complex
```
