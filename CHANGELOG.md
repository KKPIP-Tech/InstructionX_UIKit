# 变更记录

## 尚未发布

以下改动截至 2026-12-28，开发预览版仍为 `alpha v1.0.5`。从旧环境升级时，请在仓库根目录执行 `uv sync --locked --no-install-project`，再运行 `uv run --no-sync python tools/check_qt_lock.py`。[安装说明](docs/USAGE.md#1-安装)

### 图表

- 新增[图表图鉴](docs/CHARTS.md)和[英文指南](docs/CHARTS.en.md)。120 个条目按用途分为 12 类，支持检索、播放、单步、局部修订、重连、查看数据和复制独立脚本。保留旧版 27 个示例的顺序及入口标识。
- 增加 32 种二维系列、14 种三维基础系列和 37 种组合模式。三维视角导航器可独立使用。转到轴向视图时，网格、刻度和标签随观察面更新。
- `ChartWidget` 保留原有导入与配置语义。可按系列换数、按组提交整帧或补丁，为采集线程创建有界输入通道，以及联动游标、选区和可见范围。
- 监控、工程、经营、行情和科学工作台示范宿主如何组织多张图。新增绘制路径与场景仍在实验验证中。30 Hz 和 60 Hz 是 Demo 的目标数据更新频率，实际帧率取决于负载、设备和呈现后端。

### 新增实验功能

- **[媒体组件（EXP）](docs/MEDIA.md)** 提供 18 个可独立使用的原生控件。检视器支持原片拾取、蒙版、裁切与双帧对比。时间线可分别开启磁性换序、关联跟随和吸附。另有关键帧、字幕、调色、音频监看、声场与输出面板。手册中的组合工作台演示了选片、剪辑、校对、撤销与输出请求。素材和示例工程由 Demo 生成，快捷键、解码、播放与编码均由接入应用决定。
- **[飞行与航行仪表（EXP）](docs/USAGE.md#44-飞行与航行仪表)** 从首批 19 页扩展到 126 个独立条目和 18 个附属图层或变体，合计 144 项。分类页可切换飞行、航行、雷达与声呐，129 个示例支持动态演示。可暂停、调整回放速度、逐步跳转或模拟断流。[仪表清单与实测范围](docs/superpowers/plans/2026-12-24-instruments.md)
- **[医疗数据可视化与HIS系统（EXP）](docs/USAGE.md#medical-demo)** 通过 `InstructionX_UIKit.medical` 提供 39 个组件，涵盖波形与心电、二维阅片、多平面重建、三维体绘制、口腔、HIS 与交换消息。另设一个数据来源页。30 组格式的 129 个分项已关联测试入口，设备互操作和实时显示验证范围见[开发记录](docs/superpowers/plans/medical-progress.md)。
- **[SpatialView 空间视图（EXP）](docs/SpatialView.md)** 位于「高级组件 → 图形与节点」。支持点云与轨迹回放、分块加载、三维拾取和测距、机器人关节与传感器展示、三维高斯单件浏览和多件展墙。[实显结果与适用范围](docs/superpowers/reports/2026-12-26-spatial-delivery.md)

### 交互与渲染

- 修复心电纸和文件波形刚打开时滚轮缩小超出记录范围、后续分栏出现大块空白的问题。缩放保持指针所在时刻，手册中的时间段选项与实际视窗同步。
- 统一体绘制、多平面重建的三维分区、传递函数预览和网格的旋转、平移及光标缩放。视角指示器显示带方向标记的方片，失去鼠标捕获后停止拖动。[三维导航](docs/superpowers/plans/medical-3d-navigation.md)
- 改进分数缩放下的仪表边缘、声呐采样和海图缺图提示。适配 Qt 6.12 的抗锯齿接口，图形后端仍由 Qt 选择。

### 开发手册与测试

- [开发手册](docs/USAGE.md#21-使用开发手册)现有 17 个分类、275 个主条目。搜索 `EXP` 可找到实验功能。应用负责数据、文案和业务规则，Demo 按需读取本地可选样本，未下载时仍可启动。
- 更新[中文版](README.md#界面预览)和[英文版](README.en.md#gallery)的手册实拍，新增飞行仪表、雷达、鲨鱼 CT 与三维高斯展墙。补充 [Demo 数据下载与存放指南](docs/DEMO-DATA.md)及其[英文版](docs/DEMO-DATA.en.md)，列出医疗和空间示例的文件、目录与打开方式，提供[截图中 225 件藏品的下载链接](docs/samples/spatial-gallery-225.txt)和[来源说明](THIRD-PARTY.md#demo-screenshots)。
- 开发与测试统一锁定 **PySide6 和 Qt 6.12.0**，同步更新 `pyproject.toml`、`requirements.txt` 与 `uv.lock`。CI 在运行前核对绑定包和实际加载的 Qt。
- [测试脚本](docs/USAGE.md#87-独立测试墙与-ci)默认按可用逻辑 CPU 核心数并行运行，各进程独享临时目录。亮暗主题逐页对照拆为两项，`--jobs` 可限制并行数，`--fail-fast` 按顺序执行。
- [GitHub Actions](.github/workflows/test-matrix.yml) 改为手动触发，保留 Windows 和 Ubuntu，移除 macOS 任务。源码分支 `dev` 和 `uniform_style` 分别在 `test` 和 `uniform_test` 运行完整测试。

## 1.0.5a1

开发预览版，手册显示为 `alpha v1.0.5`，包内版本标识为 `alpha-v1.0.5`。

- [自定义组件文案](docs/USAGE.md#36-国际化与界面文案)支持按应用、窗口和组件修改内置文字、动态提示与无障碍名称。原有默认语言为中文，显式传入的内容由应用管理。
- 手册增加「界面文案与国际化」交互示例。首页和侧栏单列[高级组件](docs/USAGE.md#高级组件)，按图形与节点、代码与文档、复合输入、日志与任务浏览，保留原有页面链接。
- 手册侧栏移除「新增组件」按钮。输入「新增」仍可筛选对应条目，按 `Esc` 清空搜索并恢复目录。
- [中文版](README.md)和[英文版](README.en.md) README 提供可运行的长按示例、手册实拍和按任务整理的开发指南。
- [开发手册](docs/USAGE.md#21-使用开发手册)提供组件、动效、布局和图表的交互示例、完整脚本及接口搜索。
- 修复下拉列表首次展开时的选项重叠，减少浏览多个页面后切换亮暗主题的等待时间。
- 改进高分屏输入框、图标按钮和图表文字的定位，兼容 Qt 6.11 与 6.12 的 Canvas 阴影绘制。

## 1.0.4a1

此版本为开发预览版。以下功能和未完成项记录当时的状态。

### 新增

- 增加 `UndoRedoManager` 通用撤销／重做命令栈。
- 增加 `LogViewer` 的文本过滤和自动滚动控制。
- 增加 `DataColumn.validator` 宿主校验回调。
- 增加 `DensityManager` 及 Compact、Standard、Touch 三档密度配置。
- 增加宿主驱动的 `TaskItem` / `TaskPanel` 任务状态展示组件。
- 增加统一测试墙入口和 Windows、Linux、macOS CI 测试矩阵。

### 兼容性与边界

- 修复初始禁用的导航项在启用后无法点击的问题。`NavMenu.set_current()` 不再触发禁用项的宿主回调。需要主动切换时请先启用对应项，贡献宿主通过 `refresh()` 同步新上下文。

- 组件库继续只提供组件和通用 API。示例数据、业务状态、文件读取、日志生成和图表数据均由 Demo 或宿主提供。
- Chart 与 Blueprint 默认使用 `QCanvasPainterWidget + QRhi`，显式 RHI 路径保留完整快照回退。项目不指定 OpenGL，也不依赖 Qt Commercial 模块。
- `DensityManager` 只调整宿主传入的 QWidget 树和现有控件尺寸约束，不解释业务数据。

### 已知未完成项

- 真实 3840×2160 复杂场景的五轮长时呈现门禁尚未通过。
- Linux、Wayland 和 macOS 的真实窗口、输入、DPI、多显示器及资源矩阵尚未完成。
- 真实 PresentMon 数据、长期 DataGrid 滚动和最终发布性能报告尚未完成。

完整的验收状态见 [路线图验收报告](docs/superpowers/reports/2026-12-10-roadmap-acceptance-status.md)。

