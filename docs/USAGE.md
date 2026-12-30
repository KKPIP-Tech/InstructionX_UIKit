# USAGE — InstructionX_UIKit 使用方法

> 本文档覆盖安装、快速开始、主题系统、215 个 QWidget 组件、13 个布局、52 个动画预设、桌面工作区、图表引擎、蓝图与编辑器。
> 所有示例均与仓库真实 API 一致；离屏验证一律使用 `QT_QPA_PLATFORM=offscreen`。

## 目录

- [1. 安装](#1-安装)
- [2. 快速开始](#2-快速开始)
  - [使用开发手册](#21-使用开发手册) · [下载与存放 Demo 示例数据](DEMO-DATA.md)
  - [SpatialView 空间视图（EXP）](#spatial-view)
- [3. 主题系统](#3-主题系统)
  - [3.6 国际化与界面文案](#36-国际化与界面文案)
- [4. 组件用法](#4-组件用法)
  - [4.1 输入与按钮](#41-输入与按钮)
  - [4.2 数据展示](#42-数据展示)
  - [4.3 导航与反馈](#43-导航与反馈)
  - [4.4 飞行与航行仪表（EXP）](#44-飞行与航行仪表)
  - [4.5 医疗数据可视化与HIS系统（EXP）](#medical-demo)
  - [医疗适配契约与接口示例](#medical-contract)
- [5. 布局用法](#5-布局用法)
- [6. 动画用法](#6-动画用法)
- [7. 图表用法（InstructionX_UIKit.charts 原生引擎）](#7-图表用法instructionx_uikitcharts-原生引擎)
- [8. 大数据与实时渲染（图表引擎进阶）](#8-大数据与实时渲染图表引擎进阶)
  - [8.7 独立测试墙与 CI](#87-独立测试墙与-ci)
- [9. 蓝图模式（InstructionX_UIKit.blueprint 节点图）](#9-蓝图模式instructionx_uikitblueprint-节点图)
- [10. 代码编辑器（InstructionX_UIKit.code_editor，仿 VS Code）](#10-代码编辑器instructionx_uikitcode_editor仿-vs-code)
- [11. 常见问题](#11-常见问题)
- [媒体组件（EXP）](#媒体组件exp) · [中文入门](MEDIA.md) · [English guide](MEDIA.en.md)

## 1. 安装

在仓库根目录执行以下命令，按 `uv.lock` 安装与 CI 一致的依赖并核对实际加载的 Qt 版本。

```bash
uv sync --locked --no-install-project
uv run --no-sync python tools/check_qt_lock.py
```

`pyproject.toml`、`requirements.txt` 和 `uv.lock` 都固定使用 PySide6 6.12.0。使用 `python -m pip install -r requirements.txt` 时，其他直接依赖按兼容范围安装。要复现完整的测试环境，请使用上面的 uv 命令。

```
PySide6==6.12.0
PySide6-Addons==6.12.0
qrcode[pil]>=7.4
matplotlib>=3.11.1
numpy>=2.0
```

依赖仅 PySide6（含 Addons）、qrcode（二维码）、已批准的 matplotlib（LaTeX 公式）与 NumPy（大数据管线），无其他第三方库。

## 2. 快速开始

### 2.1 使用开发手册

在仓库根目录使用已安装依赖的 Python 运行 `python main.py`。已有 uv 环境可执行 `uv run --no-sync main.py`。入口创建 `QApplication`，调用 `ThemeManager.instance().apply(app)`，再显示手册主窗口。初始尺寸为 1440 × 900 逻辑像素，空间不足时按所在屏幕调整。

手册可以直接离线浏览。要复现 README 的[仪表、鲨鱼 CT 与博物馆展墙](DEMO-DATA.md#quick)，按[示例数据指南](DEMO-DATA.md)创建与 `main.py` 同级的 `data/`。指南提供逐文件下载、目录层级、解压要求和页面操作。[English](DEMO-DATA.en.md)

#### 从一个按钮开始

1. 打开「快速开始」，选择「运行示例」。点击预览窗口中的「保存」，观察加载状态和完成反馈。
2. 进入「按钮与操作 → Button」，试用不同尺寸、图标与加载状态。点击「查看代码」，用「完整脚本」切换到包含应用、主题和事件循环的代码。将它复制为仓库根目录下的 `first_button.py`，即可执行 `python first_button.py`。
3. 选择「接口参考」，搜索 `set_loading`。展开声明可查看参数和用途。点击「导入语句」可查看所属类的导入方式，「复制」对应当前展示的内容。也可以按类型筛选方法、信号、属性和数据字段。
4. 通过面包屑返回分类，或在「相关条目」里找到 `HoldToButton`。手册窗口一次保留一个独立预览，再运行示例会替换上一次预览。

#### 查找、导航与返回

| 操作 | 方法 |
|---|---|
| 定位组件、方法或信号 | 按 `Ctrl+K` 聚焦搜索框，macOS 用 `⌘K`。试用「点阵任务流」、`DotFlow.set_progress` 或 `AttachmentComposer.submitted` |
| 打开分类或分区 | 输入「高级组件」、`advanced` 或「复合输入」等完整名称后按回车。要直接打开其中一项，先用方向键选中再按回车 |
| 选择搜索结果 | 用上下方向键移动焦点，按回车打开。结果上按 `Esc` 返回搜索框，在框内再按 `Esc` 清空筛选 |
| 在页内跳转 | 使用右侧「本页内容」。空间有限或画布较宽时，使用顶栏同名菜单 |
| 后退、前进、回首页 | 顶栏箭头或 `Alt+Left`、`Alt+Right`、`Alt+Home`。阅读历史保留最近 128 个位置 |
| 切换亮暗色 | 使用顶栏分段按钮。「扩展与集成 → 组合工作台」还能选择「跟随系统」 |
| 体验宣传片中的工作区 | 搜索 `00:33`，或进入「扩展与集成 → 组合工作台」，选择语言后点击「打开组合工作台」。[操作与快捷键](#component-workbench) |

目录有 18 类、293 个主条目。搜索 `EXP` 或「实验性」可筛选三个实验分类及 SpatialView 实验条目。每个条目都有可独立运行的 Python 用法，示例数据及交互处理保留在 Demo。接口参考覆盖 UIKit 对外导出的类、函数及配套类型，并列出常用的 Qt 继承方法和信号。完整的 Qt 基类成员以 PySide6 文档为准。

#### 高级组件

在首页或侧栏打开「高级组件」。按用途浏览 15 个条目，也可以搜索 `advanced` 或下面的分区名。数据表格、树和属性编辑集中在「数据视图」，停靠面板和命令面板集中在「桌面工作区」。

| 分区 | 条目 |
|---|---|
| 图形与节点 | `ChartWidget`、`LinePrimitiveView`、`BlueprintCanvas`、`SpatialView`（EXP） |
| 代码与文档 | `CodeEditor`、`DiffEditor`、`JsonEditor`、`MarkdownEditor`、`MarkdownView` |
| 复合输入 | `AttachmentComposer`、`BudgetSliderGroup` |
| 日志与任务 | `LogViewer`、`TaskPanel`、`DotFlow`、`TraceWaterfall` |

<a id="spatial-view"></a>
#### SpatialView 空间视图（EXP）

[完整接入指南](SpatialView.md) · [English](SpatialView.en.md) · [验证记录](superpowers/plans/spatial-progress.md)

在「高级组件 → 图形与节点」打开独立空间视图。按[空间数据指南](DEMO-DATA.md#spatial)将楼梯点云或机器人 ZIP 放在 `data/spatial/`，将[展墙的 PLY 模型](DEMO-DATA.md#gallery)放在 `data/spatial/splats32k/`。选好场景后点击「重新读取」。没有文件时会显示空态。应用只需调用组件接口，运行时没有样本路径依赖。[样本来源](../THIRD-PARTY.md#spatial-demo)

```python
from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import CloudBlock, FrameMeta, SpatialScene

def show_points(parent, xyz, source, session):
    view = SpatialView(parent)
    view.activate_session(source, session)
    block = CloudBlock.from_xyz("points", xyz, frame_id="map", revision=1)
    view.set_scene(SpatialScene(FrameMeta(source=source, session=session),
                                revision=1, clouds=(block,)))
    view.fit_scene()
    return view
```

- 空间单位为米，右手坐标系 Z 向上，时间戳为整数纳秒。工作线程先构建只读块，GUI 线程原子替换场景。可传 `intensity`、`rgb`、`ring`、`label`、`source_ids` 和 `time_offset_ns`。过滤无效坐标时保留来源索引。相机独立修订。
- 中键或左键拖动旋转，Shift 加中键或右键平移，Ctrl 加中键或滚轮定点缩放。中键单击固定世界旋转中心，C 清除。双指平移缩放。句号聚焦，R 复位，M 测量，Esc 取消。调用 `set_navigation(sensitivity=1, reverse_wheel=False)` 调整。用 `set_follow_target(object_id)` 指定部件，再调用 `set_camera("follow")` 进入跟随视角。
- `set_config(point_size=2, color_mode="height")` 以物理像素设置点径。另有 `intensity`、`mono`、`rgb` 三种模式。用三色或五色 `colors`、`height_range` 与 `intensity_range` 覆盖默认色带和范围。`set_depth_range` 以米制区间裁剪观察深度。用 `set_texts`、`set_translations` 自定义文案。
- `set_tool("select" | "measure" | "ground")` 切换工具。监听 `selection_changed` 与 `measurement_finished` 获取来源、世界坐标、三维长度、水平长度与高差。地面工具可指定 `plane_z`，近平行视角拒绝求交。
- 通过 `set_runtime_policy`、`open_inbox`、`set_frame`、`apply_delta` 接入实时或回放快照。同一批地图与位姿可通过 `inbox.publish(frame, delta=change)` 一起入队，保证界面收到地图增量时已有对应修订的动态帧。使用 `Entity`、`MeshAsset`、`Joint` 和 `Sensor` 描述孪生模型。组件默认只读，授权、联锁和执行均由宿主处理。
- 大场景用 `set_scene_index` 绑定分层索引，按请求回交点云或高斯块。用 `PagingPolicy(prefetch_bytes=...)` 从驻留预算中预取粗层，改善快速跨区时的覆盖。`GaussianBlock` 支持 0 到 3 阶球谐。高斯外观不参与精确测距。
- 绑定分层索引后，`diagnostics()["pages"]["plan_pending"]` 表示可见范围尚在排队或计算。关闭图层后即使没有新的读取请求，也要等规划完成再更新可见数量。
- `diagnostics()` 报告实际后端、失败原因、资源和修订。`frame_submitted` 是 Qt 提交时间，不能证明屏幕实际呈现。离屏使用软件路径，桌面默认 QRhi。组件处于实验阶段。

#### 按用途查找示例

「Qt 原生控件」「属性动画」「自绘动画」可单独打开 33 个 Qt 控件、28 个属性动画和 24 个自绘动画。进入「高级组件 → ChartWidget」可按用途浏览 [120 项图鉴](CHARTS.md#图鉴索引)。在左侧选择图名或搜索编号、标题、英文标识与配置项。右侧大图下方的「特性」支持搜索、逐项调节和恢复。原有 27 个图表示例仍在「参数示例」中。调整动效时长或图表选项后，可复制按当前参数生成的脚本。回到总览时沿用原控件和设置。

#### 接入数据模型

侧栏「数据视图 → DataGrid 数据表格」演示筛选、冻结首列、三档行高、排序、
编辑校验、分批追加和选区导出。Demo 页面持有样本数据和加载计时器，
切页会取消未完成的追加，重置可以恢复初始记录。CSV 预览只显示在页面内。
「数据视图 → TreeTable 层级表格」展示由 Demo 模型按需加载子项、
分组排序、跨排序恢复展开状态和右键复制路径。
「数据视图 → DataInspector 属性检查器」可切换三条记录，编辑属性并在当前页
查看写回结果。复制和预览入口由 Demo 的权限开关控制，仅用于演示宿主行为。

#### 本轮新增界面类

在 Demo 左侧搜索框输入「新增」，即可筛出下表中的独立示例。输入类名后按回车可直接打开，大小写不限。在搜索框内按 `Esc` 或清空搜索即可恢复目录。筛选本身不会创建示例或启动数据生成。

| 导航分类 | 公开类 | 可以尝试的操作 |
|---|---|---|
| 数据视图 | `DataGrid`、`TreeTable`、`PropertyGrid`、`FilterPanel`、`DataInspector` | 排序后跟踪选区、展开子项、编辑属性、组合筛选和查看写回结果 |
| 高级组件 | `LogViewer`、`TaskPanel` | 暂停追加、筛选日志，取消或重试任务 |
| 按钮与操作 | `HoldToButton` | 自定义颜色和三段文案，按住确认或松手回退 |
| 高级组件 | `TraceWaterfall` | 回放嵌套调用、定位耗时区间和失败步骤 |
| 高级组件 | `AttachmentComposer` | 添加附件、编辑多行正文、切换模式和提交草稿 |
| 高级组件 | `DotFlow` | 跟踪阶段进度、暂停和模拟中止后重新运行 |
| 桌面工作区 | `WorkspaceView`、`TabWorkspace`、`BottomPanel`、`FloatingPanel`、`CommandPalette` | 重排标签、恢复底栏和浮窗、搜索并执行命令 |
| 桌面工作区 | `DockManager`、`AutoHideDockWidget`、`MissingDockPanel` | 拆分停靠组、自动隐藏、替换未加载面板 |
| 高级组件 | `JsonEditor`、`MarkdownEditor` | 校验与格式化 JSON，切换源码、分栏和预览 |
| 高级组件 | `LinePrimitiveView` | 观察实验折线的局部写入与重采样，默认 ChartWidget 渲染路径保持原样 |

相对 `dev@16342a9`，本表中的 11 个组件使 `InstructionX_UIKit.components` 公开导出的 QWidget 从 59 个增至 70 个。后四行的 11 个类由桌面、编辑器和图表模块提供。已存在的 `DoubleSpinBox`、`CircleProgress` 和 `DiffEditor` 也可独立打开，不计入新增类。组合示例在「扩展与集成 → 组合工作台」。演示数据、业务回调和权限逻辑均保留在 Demo。

### 2.2 最小应用骨架

```python
import sys
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit.components.button import Button

app = QApplication(sys.argv)
ThemeManager.instance().apply(app)          # 应用亮色主题（QSS + 字体 + 调色板）

btn = Button("确定", variant="primary", size="md")
btn.clicked.connect(lambda: print("clicked"))
btn.show()
sys.exit(app.exec())
```

要点：先建 `QApplication`，再 `apply()`，然后正常使用任何 Qt / 组件库控件即可，全局 QSS 自动生效。

## 3. 主题系统

**默认界面字体与署名**

本软件使用了 MiSans 字体。首次调用 `ThemeManager.instance().apply(app)` 会把 MiSans Global 注册到当前应用。嵌入的 12 个可变字库与 L3 生僻字库无需系统安装或在线下载，切换主题不会重复注册。代码编辑器保留等宽字体。若打包遗漏 `InstructionX_UIKit/resources/uikit.rcc`，应用会提示并使用系统后备字体。

接入应用需在「关于」或「第三方声明」等可见界面特别注明使用 MiSans。下面的 `about_layout` 由宿主提供，UIKit 不会向宿主窗口插入界面。

```python
from PySide6.QtWidgets import QLabel
from InstructionX_UIKit import MISANS_NOTICE

about_layout.addWidget(QLabel(MISANS_NOTICE))
```

详见[小米授权条款](https://hyperos.mi.com/font/zh/download/)及[字库清单和重建步骤](../THIRD-PARTY.md#5-misans-global-字体)。请勿单独分发、改编或转授权字体。

### 3.1 模式切换

```python
from InstructionX_UIKit.theme import ThemeManager

tm = ThemeManager.instance()     # 单例
tm.set_mode("dark")              # 显式设置（"light" / "dark" / "system"）
tm.toggle()                      # 亮暗互切
print(tm.mode)                   # 当前模式
```

调用 `apply(app)` 后，可用 `set_mode()` 或 `toggle()` 切换主题。选择 `system` 时，Qt 根据 `styleHints().colorScheme()` 或调色板判断系统亮暗。配置控件应读取 `tm.mode`，这样「跟随系统」能保持选中。绘图和配色应使用 `tm.effective_mode` 或 `T()`。

`theme_changed(str)` 发出实际生效的 `"light"` 或 `"dark"`。自绘控件可在构造函数中连接绑定方法，让 Qt 在控件销毁时自动解除连接。

```python
ThemeManager.instance().theme_changed.connect(self.update)
```

手册切换主题时会同步刷新当前页、独立窗口和已展开的弹层。已浏览的隐藏页保留实例，多次换肤后仅在返回前更新一次样式。宿主应用直接使用控件时无需处理手册的页面缓存。

### 3.2 T() 取令牌

```python
from InstructionX_UIKit.theme import T

color = T("color.primary")       # "#3F5E8C"（亮）/ "#7C98C4"（暗）
focus = T("color.focus")         # 焦点边框和自绘焦点环，允许与主色分别覆盖
gap = T("space.4")               # 16
radius = T("radius.md")          # 8
shadow = T("shadow.md")          # {"blur": 16, "offset": (0, 4), "color": (16, 24, 40, 64)}
```

### 3.3 apply_shadow 与 set_property

```python
from InstructionX_UIKit.theme import apply_shadow, set_property

apply_shadow(card, "md")         # level: "sm" / "md" / "lg"，挂 QGraphicsDropShadowEffect

set_property(button, "variant", "primary")   # 改 QSS 变体并自动 unpolish/polish
set_property(button, "size", "sm")           # 内部映射为 uiksize，规避内置 size 属性冲突
set_property(edit, "error", "true")          # 错误态红边框
```

注意：`size` 是 QWidget 内置属性，直接 `widget.setProperty("size", "sm")` 无效；务必使用 `set_property()`（详见 Design.md §11.3）。

### 3.4 设计令牌状态机（TokenState）

`T()` 只是读取；当需要**订阅**令牌变化、按类型取令牌、或做会话级调参时，
请使用 `InstructionX_UIKit.tokens.TokenState`（单例，以 ThemeManager 当前模式为源，
`set_mode` / `toggle` 时自动刷新并发射 `mode_changed`）：

```python
from InstructionX_UIKit.tokens import TokenState

ts = TokenState.instance()

# 按类型读取（所有预设令牌均可经状态机获得）
ts.value("color.primary")        # 等价 T()，但支持 default：ts.value("k", 默认值)
ts.color("color.primary")        # QColor
ts.size("space.4")               # 16（int；space./radius./font. 等数值令牌）
ts.font("title.lg", "bold")      # 按字阶 + 字重直接得到 QFont
ts.shadow("md")                  # {"blur": 16, "offset": (0, 4), "color": (...)}

# 分组导出（当前模式 dict 副本）
ts.colors() / ts.typography() / ts.spacing() / ts.radii()
ts.shadows() / ts.durations() / ts.easings() / ts.breakpoints()

# 断点状态（供响应式组件订阅）
ts.set_width(self.width())       # 窗口 resize 时调用；跨档发射 breakpoint_changed
ts.current_breakpoint            # "xs" / "sm" / "md" / "lg" / "xl"

# 信号订阅示例
ts.token_changed.connect(lambda key: print("令牌变更:", key))
ts.mode_changed.connect(lambda mode: print("模式:", mode))
ts.breakpoint_changed.connect(lambda bp: print("断点:", bp))
```

**运行时覆盖（仅当前会话）**：

```python
ts.set_token("color.primary", "#FF6600")   # 发射 token_changed；不改 LIGHT/DARK 常量
ts.reset_token("color.primary")            # 还原单个
ts.reset_all()                             # 还原全部
```

**与 QSS 的关系**：`set_token` 只改变状态机视图（`value()` / `T()` / 分组导出），
**已生成的全局 QSS 不会自动随之变化**。因此：

- 自绘组件（`paintEvent` 中用 `T()` 取色的 Switch / Rating / SegmentedControl 等）
  应监听 `token_changed` 并 `update()` 重绘——上述三个组件已内置该监听；
- 依赖 QSS 的控件若需响应覆盖，请重新 `build_qss(ts.tokens)` 并
  `app.setStyleSheet(...)`，或改用自绘 + 信号订阅的方式。

`T()` 内部即委托 `TokenState`，旧代码无需修改即可感知会话覆盖。

### 3.5 图标（Iconoir）

图标来自 [Iconoir v7.12.1](https://github.com/iconoir-icons/iconoir)（MIT），完整内置 **1,383 Regular + 288 Solid = 1,671 个**，运行时按主题色渲染；QtSvg 不可用时回退到 QPainter 手绘：

```python
from InstructionX_UIKit import (
    Icon, get_icon, get_pixmap, icon_svg, icon_names, search_icons,
    ICON_NAMES, ICONOIR_NAMES, ICONOIR_REGULAR_NAMES, ICONOIR_SOLID_NAMES,
)

# 可复用的图标对象：修改颜色 / 尺寸 / 描边后重新取图
icon = Icon("home", size=24)
icon.set_color("#1677ff").set_stroke_width(2.0)
button.setIcon(icon.qicon())
label.setPixmap(icon.pixmap())
icon.set_color(None)                            # 恢复当前主题次要文本色

get_icon("home", size=16)                       # Iconoir 原名
get_icon("home", size=20, color="#1677ff",
         stroke_width=2.0)                      # 尺寸 / 颜色 / 描边宽度
get_icon("iconoir:stats-report", size=24)       # 直接使用 Iconoir 原名
get_icon("io:check")                            # io: 是 iconoir: 的简写
get_icon("heart-solid", size=24)                # Solid 变体

get_pixmap("home", 32, color="#1677ff")          # 自定义控件要 QPixmap 时
icon_svg("home", color="#1677ff", stroke_width=2.0)  # 内嵌 SVG 源码
icon_names(solid=False)                         # Regular 1383 个
icon_names(solid=True)                          # Solid 288 个
search_icons("arrow")                           # 名称搜索

ICON_NAMES       # 完整 Iconoir 名列表（1,671 个）
ICONOIR_NAMES    # 完整 Iconoir 名列表（1,671 个）
```

Demo 左侧「设计基础 → 图标库」可搜索、按 Regular/Solid 过滤、切换尺寸与描边，并通过调色盘实时设置图标颜色，同时查看 `get_icon` 调用示例。

第三方来源与完整 MIT 许可证见项目根目录 [THIRD-PARTY.md](../THIRD-PARTY.md)。

### 3.6 国际化与界面文案

组件上的文字可以单独指定。按钮文案和对话框标题等优先用组件公开的构造参数或 setter。修改内置提示、计数模板或无障碍名称时，在界面线程调用 `set_translations` 即可。手册中打开「设计基础 → 界面文案与国际化」可实时预览。

```python
from InstructionX_UIKit import set_translations, translation_catalog
from InstructionX_UIKit.components import Dialog, TextArea

dialog = Dialog(title="保存草稿", ok_text="保存")
set_translations({"dialog.cancel": "稍后处理"}, root=dialog)

editor = TextArea(show_count=True)
set_translations({"text_area.count": "已输入 {count} 个字符"}, root=editor)
editor.setPlainText("草稿")  # 显示「已输入 2 个字符」
set_translations(None, root=editor)  # 恢复默认计数，保留输入

# 列出可覆盖的键及原始模板，也可传入 "en_US" 查看英文默认值。
for key, template in translation_catalog().items():
    if key.startswith("dialog."):
        print(key, template)
```

省略 `root` 时设置应用默认文案。传入窗口、单个控件或布局返回的容器只影响对应的 Qt 对象树。例如 `set_translations({"layout.empty": "拖入文件开始"}, root=panel)` 可替换容器内的默认占位。需要按语言切换时，还可从 `InstructionX_UIKit` 导入以下函数。

- `set_language("zh_CN")` 使用中文。英语及其他非中文地区默认用英文，应用可传入自己的译文。支持 `QLocale`。传入 `None` 恢复父级选择，全局默认使用中文。
- `translation_catalog(language)` 返回词条副本。使用 `set_translations(mapping, root=...)` 一次替换当前范围的覆盖表。就近覆盖优先，未覆盖项继承父级和全局设置，最后使用所选语言内置文案。传入空字符串可隐藏文字。切换语言保留自定义表，传入 `None` 清除。
- `translate("text_area.count", root=panel, count=8)` 读取当前文案。模板用命名占位符，允许重排或省略。未知键、错误类型和不支持的占位符在应用前报错。
- 显式传入的业务文本由宿主管理。已有组件随设置刷新，手动重组外层容器后可调用 `retranslate(root)`。不修改全局 Qt 地区、宿主翻译器或业务数据。由 Qt 或操作系统提供的原生菜单和系统对话框沿用宿主翻译器及平台设置。

## 4. 组件用法

导入约定：`from InstructionX_UIKit.components.<模块> import <类>`。示例中省略 `QApplication` 骨架，实际运行请参考 §2.2。

### 4.1 输入与按钮

**Button**（`button.py`）—— 六变体按钮，支持加载态与撑满。

```python
from InstructionX_UIKit.components.button import Button
btn = Button("提交", variant="primary", size="md")  # variant: primary/default/dashed/text/link/danger；size: sm/md/lg；shape: round/circle
btn.clicked.connect(lambda: print("提交"))
btn.set_loading(True)        # 开始等待，保留文案并阻止重复触发
btn.set_loading(False)       # 宿主收到结果后恢复
btn.set_block(True)          # 撑满父布局宽度
add = Button("+", shape="circle", variant="primary")
add.setAccessibleName("添加")
```

加载期间 `is_loading()` 为真，`isEnabled()` 为假，按钮阻止鼠标、键盘、快捷键和 `click()` 触发。调用方仍可用 `setEnabled()` 或 `setDisabled()` 更新加载结束后的可用状态。父控件的禁用独立生效，结束加载不会绕过它。

圆形按钮随尺寸和密度自动保持等宽高，适合单个图标或短符号。加载时只显示居中的旋转弧，保留原始 `text()` 和宿主设置的无障碍名称，结束后恢复符号。

普通按钮会为加载弧和文字预留宽度。宿主限定宽度时，按钮按剩余空间省略文字。若连一个可辨认的字都放不下，则只显示旋转弧。需要展示完整文案时，请让布局使用控件的 `sizeHint()`。

**IconButton**（`icon_button.py`）—— 图标按钮（QToolButton）。

```python
from InstructionX_UIKit.components.icon_button import IconButton
ib = IconButton(text="搜索", variant="default", size="md", shape="circle")
ib.set_symbol("?")           # 无 QIcon 时用文本符号；也可 set_icon(QIcon)
ib.clicked.connect(lambda: print("icon clicked"))
```

**HoldToButton**（`hold_to_button.py`）—— 通用长按操作按钮

```python
from InstructionX_UIKit.components import HoldToButton

button = HoldToButton(
    "按住发布", color="success", duration=1500, parent=panel,
    holding_text="准备发布 · {percent}%", done_text="已确认发布",
)
button.confirmed.connect(on_confirm)
button.canceled.connect(on_cancel)

# 可选的完整卡片
button.set_icon("send")
button.set_prompt("发布预览", "发布后组内成员可查看。")
button.set_subject(item_name, item_summary, badge=initials)

# 也可以在运行时切换用途
button.set_color("danger")
button.set_icon("trash")
button.set_prompt("删除所选项目", "删除后无法恢复。")
button.set_text("按住删除", "已确认删除", holding_text="再按住 {seconds} 秒删除")
```

- `color` 和 `set_color()` 接受随主题变化的 `primary`（默认）、`success`、`warning`、`danger`，也可传入 `QColor` 或 Qt 颜色字符串。自定义色在切换主题时保持原值。用 `color()` 读取实际颜色副本。标题图标使用 UIKit 图标名，传入空字符串可隐藏。
- `text`、`holding_text`、`done_text` 分别控制待机、长按和完成文案。长按文案中的 `{seconds}` 和 `{percent}` 分别替换为剩余秒数和整数百分比，也能直接使用固定文本。调用 `set_text()` 时可单独传入待机文案，省略的其他阶段保持原值。`display_text()` 返回当前阶段文本。
- 省略标题、说明和对象信息即可嵌入工具栏。用 `set_size("sm" | "md" | "lg")` 和 `set_duration(ms)` 修改尺寸和时长。时长为正整数毫秒，默认 1500。
- 按住左键、空格或回车至阈值后发出一次 `confirmed`，由宿主执行操作。普通点击和调用 `button().click()` 都不能触发确认。提前松开时发出 `canceled` 并回退，回退期间重新按住会从剩余进度继续。
- 移出按钮、失焦、禁用、隐藏、Esc 或 `cancel()` 会立即取消。调用 `reset()` 或更换操作对象会清空状态。用 `progress_changed(float)`、`progress()` 读取 0 到 1 的显示进度，`phase()` 依次区分 `idle`、`holding`、`release`、`done`、`reset`。
- `set_reduced_motion(True)` 关闭按压缩放、扫光和回退动画，确认仍需按满设定时间。

**CheckBox**（`checkbox.py`）—— 复选框，支持三态。

```python
from PySide6.QtCore import Qt
from InstructionX_UIKit.components.checkbox import CheckBox
cb = CheckBox("记住我", checked=True)
cb.stateChanged.connect(lambda s: print(Qt.CheckState(s)))
tri = CheckBox("全选", tristate=True)          # 三态；set_check_state(Qt.PartiallyChecked)
```

**RadioButton / RadioGroup**（`radio.py`）—— 单选与分组封装。

```python
from InstructionX_UIKit.components.radio import RadioButton, RadioGroup
r1, r2 = RadioButton("选项A", checked=True), RadioButton("选项B")
group = RadioGroup()
group.add_button(r1, id=1); group.add_button(r2, id=2)
group.idToggled.connect(lambda i, on: on and print("选中", i, group.checked_text()))
```

**Switch**（`switch.py`）—— 自绘滑块开关。

```python
from InstructionX_UIKit.components.switch import Switch
sw = Switch(checked=True, size="md")           # 支持 sm / md / lg
sw.toggled.connect(lambda on: print("开关", on))
```

**LineEdit**（`line_edit.py`）—— 单行输入，前缀/后缀、清除、密码、错误态。

```python
from InstructionX_UIKit.components.line_edit import LineEdit
edit = LineEdit(placeholder="请输入用户名", clearable=True, size="md")
edit.textChanged.connect(print)
edit.set_error(True)                            # 校验失败：红边框；set_error(False) 恢复
pwd = LineEdit(placeholder="密码"); pwd.set_password_mode(True)   # 自带明文切换按钮
```

**TextArea**（`text_area.py`）—— 多行输入，自适应高度与字数统计。

```python
from InstructionX_UIKit.components.text_area import TextArea
ta = TextArea(placeholder="请输入简介", auto_height=True, min_rows=3, max_rows=8,
              max_length=200, show_count=True)
ta.textChanged.connect(lambda: print(ta.count()))
```

**AttachmentComposer**（`attachment_composer.py`）—— 附件编辑器

```python
from InstructionX_UIKit.components import Attachment, AttachmentComposer

editor = AttachmentComposer(
    presentation="cards", placeholder="请输入说明",
    modes=["问答", "编辑"], models=model_names, show_assist=True,
)
editor.add_requested.connect(choose_attachments)
editor.files_received.connect(validate_local_paths)
editor.add_attachment(Attachment("a", "说明.pdf", detail="12 页", tag="PDF"))
editor.submitted.connect(handle_draft)
```

- `presentation="chips"` 在上方显示标签，`"cards"` 在下方显示预览卡。`set_presentation()` 保留选择和正文。`editor()` 返回原生多行编辑框。`set_text()`、`text()` 和 `set_placeholder()` 控制正文及占位文案。
- `Attachment` 必须有唯一 `attachment_id` 和 `name`。可提供 `title`、`detail`、`tag`、`icon`、`color` 和预先生成的 `thumbnail`（QImage）。通过 `attachments()`、`set_attachments()`、`add_attachment()`、`remove_attachment(id)`、`clear_attachments()` 管理附件。支持 `attachment_activated(id)`、`attachment_removed(id)`、`attachments_changed()`。
- 批量追加可用 `add_attachments(items)`。整批校验成功后才更新列表，滚动到最后一项并发出一次 `attachments_changed`。标识重复或数据无效时保留原列表。
- 加号发出 `add_requested`。拖入或粘贴本地文件时，`files_received` 提供路径元组，由宿主校验后显式添加。选择、读取、预览数据生成、上传与权限判断均由宿主处理。移除仅影响当前草稿。
- `set_modes()`、`set_models()` 设置可选项。可用 `set_mode()`、`set_model()`、`set_assist()` 改变选择并监听相应的 `mode_changed`、`model_changed`、`assist_changed`。模式过多时自动改用下拉框。使用 `set_reduced_motion(True)` 减少过渡。

**替换附件编辑器的工具栏控件**

```python
from InstructionX_UIKit.components import Button, ComboBox, SegmentedControl

editor.set_tool_widget("add", Button("添加附件", parent=editor))
editor.set_tool_widget("mode", ComboBox(parent=editor))
editor.set_tool_widget("model", SegmentedControl(parent=editor))
editor.set_tool_visible("assist", False)
previous = editor.set_tool_widget("mode", None)  # 恢复默认的自适应模式选择器
```

- 可替换 `add`、`assist`、`mode`、`model`、`submit` 五个位置。用 `tool_widget(slot)` 获取当前控件，`set_tool_visible(slot, visible)` 单独控制显隐。空间不足时内置模式选择器优先转为下拉框，工具栏按需换行。
- 添加、辅助与提交位置自动绑定 `QAbstractButton` 的子类，沿用 `add_requested`、`assist_changed` 与 `submit()`。模式与模型位置自动绑定 `ComboBox`、`QComboBox` 或 `SegmentedControl`，列表以编辑器的 `set_modes()` 和 `set_models()` 为准，选中值与提交快照双向同步。
- 也可以放入任意自定义 QWidget，或传入 `bind=False` 保留自己的选项与逻辑。此时由应用连接信号并回填相应的选择或调用 `submit()`。编辑器接管传入控件的所有权。替换或恢复时会断开自动绑定，并返回已隐藏且脱离父级的旧自定义控件，供调用方复用或释放。
- 回车换行，Ctrl 或 Command 加回车调用 `submit()`。仅正文含非空白字符时发出 `submitted(ComposerDraft)`，包含 `text`、`attachments`、`mode`、`model`、`assist`。可用 `draft()` 单独取快照。异步处理时由宿主调用 `set_submitting(True)` 防止重复提交，成功后调用 `show_sent()`，失败后用 `set_submitting(False)` 解除等待。回执保留当前编辑内容，宿主可显式调用 `clear()` 清空正文和附件。

**SpinBox / DoubleSpinBox**（`spin_box.py`）—— 数字调节框。

```python
from InstructionX_UIKit.components.spin_box import SpinBox, DoubleSpinBox
sp = SpinBox(minimum=0, maximum=100, value=20, step=5, size="md")
sp.valueChanged.connect(print)
dsp = DoubleSpinBox(minimum=0.0, maximum=10.0, value=1.5, step=0.1, decimals=2, suffix=" kg")
```

**ComboBox**（`combo_box.py`）—— 下拉选择，支持搜索过滤。

```python
from InstructionX_UIKit.components.combo_box import ComboBox
combo = ComboBox(["北京", "上海", "广州"], searchable=True, placeholder="请选择城市")
combo.currentTextChanged.connect(print)
combo.set_items(["杭州", "南京"])               # 运行时替换选项
combo.setMaxVisibleItems(8)                     # 显示行数上限，超出后滚动
```

`size` 控制输入框尺寸。需要同时调整列表与菜单的行高时，使用 `DensityManager` 对宿主应用 `compact`、`standard` 或 `touch`，对应的行高下限为 22、28、44 个逻辑像素。搜索模式下，提交或离开编辑框时只接受与选项完全相同的文本，否则回到上一次有效选择。

**Slider**（`slider.py`）—— 滑块支持刻度和拖动提示，轨道从最小值一侧填充。

```python
from PySide6.QtCore import Qt
from InstructionX_UIKit.components.slider import Slider
sl = Slider(Qt.Horizontal, minimum=0, maximum=100, value=30)
sl.set_ticks(10)                                # 刻度间隔
sl.set_tip_enabled(True)                        # 拖动时显示当前值
sl.valueChanged.connect(print)
```

运行中可直接调用 `sl.setOrientation(Qt.Vertical)`、`sl.setInvertedAppearance(True)`
或 `sl.setLayoutDirection(Qt.RightToLeft)`，手柄和填充方向会一起更新。
如果自行使用原生 `QSlider`，请在显示前指定方向。显示后变更反向属性时用
`InstructionX_UIKit.theme.set_property(sl, "invertedAppearance", True)` 刷新 Qt 的样式缓存。

**BudgetSliderGroup**（`budget_slider.py`）—— 多滑块总和上限约束，预算墙夹取与超额再分配。

```python
from InstructionX_UIKit.components.budget_slider import BudgetSliderGroup, BudgetSpec
group = BudgetSliderGroup(title="预算分配", cap=120, specs=[
    BudgetSpec("甲", maximum=40, value=22, suffix=" 万"),
    BudgetSpec("乙", maximum=40, value=18, suffix=" 万"),
])
group.set_specs([BudgetSpec("丙", maximum=50, value=30)])   # 重建全部行
group.set_cap(120)                            # 收紧合计上限；None 回到 Σmax
group.valueChanged.connect(lambda index, value: print(index, value))
group.budgetChanged.connect(lambda total, cap, remaining: print(total, cap, remaining))
print(group.values(), group.total, group.remaining)
```

一次按键只在实际值改变时通知。调用 `set_values()` 或 `set_cap()` 后，
发生变化的行分别触发 `valueChanged`，整组 `valuesChanged` 只发一次。
仅改变上限且各行数值不变时，只触发 `budgetChanged`。
可以混用整数行和小数行。汇总保留各行和上限所需的小数位，每行只允许使用
其精度可表示的剩余额度。上限低于各行最小值之和时，`set_cap()` 抛出
`ValueError` 并保持原状态。
追加或重建滑块行时保留显式上限，调用 `set_cap(None)` 可恢复按各行最大值求和。

**DatePicker**（`date_picker.py`）—— 日期选择（自定义日历弹层）。

```python
from InstructionX_UIKit.components.date_picker import DatePicker
dp = DatePicker(size="md")                      # 默认今天；DatePicker(QDate(2025, 1, 1))
dp.dateChanged.connect(print)
print(dp.date_str())                            # "yyyy-MM-dd"
```

**TimePicker**（`time_picker.py`）—— 时间选择。

```python
from InstructionX_UIKit.components.time_picker import TimePicker
tp = TimePicker(size="md")                      # 默认当前时间
tp.timeChanged.connect(print)
print(tp.time_str())                            # "HH:mm:ss"
```

**Rating**（`rating.py`）—— 星级评分，支持半星与只读。

使用 Tab 聚焦，方向键按当前精度加减分值。Home 清零，End 选择满分。只读状态
允许聚焦查看，不会因键盘或鼠标操作改变分值。调用方可用 `setAccessibleName()`
提供评分对象的名称。

```python
from InstructionX_UIKit.components.rating import Rating
rt = Rating(count=5, value=3.5, allow_half=True, star_size=20)
rt.valueChanged.connect(lambda v: print("评分", v))
rt.set_read_only(True)                          # 展示模式
```

**ColorPicker**（`color_picker.py`）—— 色块按钮 + QColorDialog。

```python
from InstructionX_UIKit.components.color_picker import ColorPicker
cp = ColorPicker(color="#3F5E8C", size="md", show_text=True)
cp.colorChanged.connect(lambda c: print(c.name()))
```

**AutoComplete**（`auto_complete.py`）—— 输入补全（QCompleter 封装，延迟过滤）。

```python
from InstructionX_UIKit.components.auto_complete import AutoComplete
ac = AutoComplete(["apple", "banana", "cherry"], placeholder="输入水果名", delay=200)
ac.set_items(["apricot", "blueberry"])         # 更新候选
```

**Cascader**（`cascader.py`）—— 级联选择。

```python
from InstructionX_UIKit.components.cascader import Cascader
cas = Cascader(options=[
    {"value": "zj", "label": "浙江", "children": [
        {"value": "hz", "label": "杭州"}, {"value": "nb", "label": "宁波"}]},
    {"value": "js", "label": "江苏", "children": [{"value": "nj", "label": "南京"}]},
], placeholder="请选择地区")
cas.pathChanged.connect(lambda path: print("选中路径", path, cas.labels()))
```

**Transfer**（`transfer.py`）—— 穿梭框。

```python
from InstructionX_UIKit.components.transfer import Transfer
tf = Transfer(items=["苹果", "香蕉", "橙子", "葡萄"], source_title="可选", target_title="已选")
tf.changed.connect(lambda targets: print("目标列表", targets))
tf.set_target_items(["苹果"])
```

**UploadWidget**（`upload.py`）—— 拖拽上传。

```python
from InstructionX_UIKit.components.upload import UploadWidget
up = UploadWidget(hint="拖拽文件到此处，或点击选择文件", button_text="选择文件")
up.filesChanged.connect(lambda files: print("当前文件", files))
up.remove_file("/tmp/a.txt")                    # 编程移除；clear() 清空
```

**SegmentedControl**（`segmented.py`）—— 分段控制器。

```python
from InstructionX_UIKit.components.segmented import SegmentedControl
seg = SegmentedControl(["日", "周", "月"], current=1, size="md")
seg.setAccessibleName("时间范围")
seg.currentChanged.connect(lambda i: print("切到", seg.current_text()))
```

每组占一个 Tab 停靠点。方向键向前或向后选择，跳过禁用项，到达边界时停留。
Home 和 End 分别选择首个和末个可用项。空组及全部禁用的组不参与 Tab 导航。

**FormLayout / FormItem**（`form.py`）—— 表单布局与校验。

```python
from InstructionX_UIKit.components.form import FormLayout
from InstructionX_UIKit.components.line_edit import LineEdit
form = FormLayout()
name = LineEdit(placeholder="必填")
row = form.add_row("姓名", name, required=True,
             validator=lambda v: len(v) >= 2 or "姓名至少 2 个字符")  # 校验器收字段值，返回 True/None 通过，返回字符串为错误信息
form.validate_all()                             # 全部校验，失败项显示红字错误行
row.label_text = "用户名"                       # 同步标签和已有的默认错误，不重新运行校验器
from InstructionX_UIKit import set_translations
set_translations({"form.required_marker": "必填 ", "form.required": "请填写{label}"}, root=row)
```

### 4.2 数据展示

**Avatar**（`avatar.py`）—— 头像：图片 / 文字 / 图标回退。

```python
from InstructionX_UIKit.components.avatar import Avatar
av = Avatar(text="小明", size="md", shape="circle")   # size: sm(24)/md(32)/lg(40) 或像素 int；shape: circle/square
av.set_image("user.png")        # 传路径或 QPixmap；加载失败回退文字
av.set_icon(icon)               # 再次回退为图标
```

**Badge**（`badge.py`）—— 徽标角标。

```python
from InstructionX_UIKit.components.badge import Badge
from InstructionX_UIKit.components.button import Button
badge = Badge(Button("消息"), count=8, max_count=99)   # 超过 max 显示 "99+"
badge.set_count(100)
dot = Badge(Button("设置"), dot=True, color="danger")  # 独立红点模式
```

**Card**（`card.py`）—— 卡片容器。

```python
from InstructionX_UIKit.components.card import Card
from PySide6.QtWidgets import QLabel
card = Card(title="账户概览", bordered=True, hoverable=True)
card.set_extra(Button("更多", variant="link"))         # 右上角操作区
card.set_widget(QLabel("内容区"))                      # 也可 card.body_layout().addWidget(...)
card.set_footer(QLabel("更新于今天"))
```

**Descriptions**（`descriptions.py`）—— 描述列表，列数自适应。

```python
from InstructionX_UIKit.components.descriptions import Descriptions
desc = Descriptions(title="用户信息", column=2, bordered=True)   # column=0 按宽度自适应
desc.set_items([("姓名", "张三"), ("城市", "杭州"), ("角色", "管理员")])
desc.add_item("注册时间", "2025-01-01")
```

**ListWidget**（`list_view.py`）—— 统一项高列表。

```python
from InstructionX_UIKit.components.list_view import ListWidget
lw = ListWidget(item_height=36)
lw.add_item("收件箱"); lw.add_items(["星标", "草稿箱"])
lw.currentTextChanged.connect(print)
```

**Table**（`table.py`）—— 表格：斑马纹、排序、空状态。

```python
from InstructionX_UIKit.components.table import Table
tb = Table(sortable=True)
tb.set_data(["姓名", "分数"], [["张三", 90], ["李四", 86]])
tb.set_empty_text("暂无数据")
tb.cellClicked.connect(lambda r, c: print(r, c))
```

**DataModel**（`InstructionX_UIKit.data`）—— 面向 DataGrid、TreeTable 和
PropertyGrid 的通用 Qt Model/View 数据适配层。模型只保存调用方传入的列定义
与行快照，不生成演示数据或处理业务流程。

```python
from InstructionX_UIKit import DataColumn, DataModel

model = DataModel(
    [DataColumn("name", "姓名"), DataColumn(
        "score", "分数", editable=True,
        validator=lambda value: value >= 0 or "分数不能为负数",
    )],
    [{"name": "张三", "score": 90}, {"name": "李四", "score": 86}],
)
view.setModel(model)                  # view 可以是任意 QTableView 子类
model.append_rows([{"name": "王芳", "score": 92}])
model.insert_rows(0, [{"name": "赵六", "score": 88}])
model.remove_rows(1, 1)
model.set_rows([])                    # 空数据由上层视图决定占位呈现
```

`DataColumn.validator` 由宿主提供单元格校验器。返回 `True` 或 `None` 表示通过，
返回 `False` 或错误文本表示拒绝写入；组件不生成校验规则，也不保存业务错误状态。

`DataModel.sort()` 采用稳定排序，空值在升序和降序时都放在最后。选区、当前单元格和
`QPersistentModelIndex` 会跟随原记录，排序值相同的记录仍能区分。整体调用
`set_rows()` 会重置模型，此时由宿主按业务 ID 恢复选区。

需要过滤时可以组合 Qt Proxy Model，过滤器只匹配模型的显示文本。

```python
from InstructionX_UIKit import DataFilterProxyModel

proxy = DataFilterProxyModel()
proxy.setSourceModel(model)
proxy.set_filter_columns([0])         # 只搜索姓名列
proxy.set_filter_text("张")
grid.set_model(proxy)
```

需要多个条件时可以使用 `set_filter_terms()`。默认要求每个条件都命中，
`match_all=False` 时任一条件命中即可。该接口仍只匹配模型的显示文本。

```python
proxy.set_filter_terms(["张", "管理员"], match_all=True)
```

**DataGrid**（`data_grid.py`）—— 基于 Qt Model/View 的高密度数据表格。它只
负责视图、行高和空态，不复制数据，也不为单元格创建独立 QWidget。

```python
from InstructionX_UIKit.components.data_grid import DataGrid

grid = DataGrid(model=model, empty_text="暂无记录")
grid.set_loading(True, "正在读取下一批")
try:
    model.append_rows(next_rows)       # next_rows 由调用方取得
finally:
    grid.set_loading(False)
grid.set_compact(True)                 # 22px 行高
grid.set_sorting_enabled(True)         # 交给模型的 sort() 处理
saved_columns = grid.column_state()    # 宿主可自行保存为 JSON
grid.restore_column_state(saved_columns)
freeze_diagnostics = grid.set_frozen_columns([0, 1])
assert not freeze_diagnostics
copied_text = grid.copy_selection()  # 复制当前选区为制表符文本
grid.paste_clipboard()               # 粘贴到当前可编辑单元格
csv_text = grid.export_selection(",", include_headers=True)  # 返回 CSV 文本，由宿主决定保存位置
grid.show()
```

`export_selection()` 只返回分隔文本，不创建文件、不访问网络，数据落盘和业务权限由宿主负责。

`DataGrid`、`Table` 和 `PropertyGrid` 按当前行列的显示顺序响应 Tab 和 Shift+Tab。
越过最后或第一格时焦点移到表格外的下一项或上一项。默认单元格编辑器也遵循此规则。
调用 Qt 的 `setTabKeyNavigation(False)` 可关闭视图内的逐格 Tab 导航。

`set_loading(bool, text=None)` 只更新非阻塞提示，空表时居中显示，已有记录时
在数据区角落显示，原有选区和滚动位置不变。空间不足时暂时隐藏，视口变大后自动恢复。`is_loading()` 查询当前状态，
`loading_changed(bool)` 只在状态发生变化时发出。调用方负责启动和取消加载、
处理失败并通过模型写入数据。组件不会根据行数变化自动结束加载。

`set_frozen_columns([0, 1])` 按从零开始的连续逻辑列固定表头和数据。
可以在冻结区调整列宽、点击表头排序或选择整行。两个视口共享选区并同步纵向滚动。
窗口过窄或指定了所有列时，保留冻结配置，暂时使用单视口横向滚动，留出可用空间后
自动恢复。传入 `None` 取消冻结并恢复原列显隐与行表头约束。
列状态快照保留冻结前的显隐和实际宽度。复制、粘贴和导出按显示顺序包含
冻结列并跳过隐藏行列。制表符和换行按带引号的分隔文本处理。
粘贴时，宿主模型的只读标记和校验仍然生效，拒绝某个单元格不会回滚其他单元格。

需要统一切换整个工作区的密度时，可以把宿主提供的 QWidget 根节点交给
`DensityManager`。`compact`、`standard`、`touch` 分别映射到 `sm`、`md`、`lg`，
输入控件、DataGrid 与 TreeTable 的数据行、NavMenu 的导航项和分组、
Pagination 的翻页按钮对应的三档高度分别为 22、28 和 44px。
同一控件树下的 QMenu 使用对应档位的最小行高，允许大字体撑高菜单项。
触控档将支持尺寸档的输入控件点击区域至少扩展到 44px，切换主题后仍然生效。
`SegmentedControl` 的每项至少占 44×44 逻辑像素，标题上下的留白也可点击。
`Rating` 每颗星独占一格，星形居中，允许半星时分别点左半格和右半格选取半星和整星。
`Slider` 在触控档中支持从手柄周围 44×44 的区域起拖，点按远处的轨道可直接定位。
纵向、反向和从右向左布局遵循 Qt 的滑块方向。设置 `setTracking(False)` 后松手提交数值。
`Tabs` 和 `TabWorkspace` 的标签标题与默认关闭按钮各自保留至少 44×44 的触控空间。
关闭工作区标签只发出携带稳定 ID 的请求，是否移除页面由宿主决定。
重复设置当前档位不会重复通知。新增后代控件后，可使用 `apply()` 或
`apply(当前档位)` 重新扫描。宿主中名称相同的业务方法 `set_size` 不会被调用。

```python
from InstructionX_UIKit import DensityManager

density = DensityManager(workspace)
density.set_density("touch")
density.density_changed.connect(lambda name: print("密度:", name))
density.apply()                 # 当前档位重新扫描新增的后代控件
density.apply("compact")       # 切换档位并发出 density_changed
```

密度管理器只修改宿主控件树的视觉和交互尺寸，不读取或改变业务数据。

**FilterPanel**（`filter_panel.py`）—— 数据视图过滤条。它可以绑定
`DataFilterProxyModel`，由调用方决定过滤列和模型数据，也可以作为独立文本输入
使用。

```python
from InstructionX_UIKit.components.filter_panel import FilterPanel

filters = FilterPanel(proxy, placeholder="搜索名称")
filters.set_filter_columns([0])
filters.filter_changed.connect(print)
filters.clear_filter()
```

**PropertyGrid**（`property_grid.py`）—— 面向属性编辑的两列表格。属性条目、
标签、分组和值均由调用方提供，组件只处理展示、类型保持的编辑和变更信号。
通过 `PropertyEditorSpec` 可以声明 `enum`、`date`、`time`、`datetime`、
`color`、`file`、`directory`、`structured` 或宿主提供的 `custom` 编辑器。
文件和目录编辑器只返回路径文本，不负责读写文件。自定义编辑器的工厂和
取值回调由宿主提供，组件不读取对象反射或执行业务校验。

```python
from InstructionX_UIKit.components.property_grid import PropertyEntry, PropertyGrid

properties = PropertyGrid([
    PropertyEntry("name", "名称", "文档", group="基本"),
    PropertyEntry("enabled", "启用", True),
    PropertyEntry("version", "版本", "1.0", editable=False),
])
properties.property_changed.connect(
    lambda property_id, value: print(property_id, value)
)
properties.set_value("enabled", False)
```

```python
from datetime import date
from InstructionX_UIKit.components.property_grid import PropertyEditorSpec

properties.set_entries([
    PropertyEntry("release", "发布日期", date.today(), editor="date"),
    PropertyEntry(
        "format", "格式", "JSON",
        editor=PropertyEditorSpec(
            "enum", {"choices": [("JSON", "json"), ("CSV", "csv")]}
        ),
    ),
    PropertyEntry("metadata", "元数据", {"enabled": True}, editor="structured"),
])
```

**DataInspector**（`data_inspector.py`）—— 带标题的属性检查器容器。它复用
`PropertyGrid` 展示调用方传入的属性快照，不执行对象反射或选择查询。

```python
from InstructionX_UIKit.components.data_inspector import DataInspector

inspector = DataInspector(properties, title="当前属性")
inspector.property_changed.connect(lambda property_id, value: print(property_id, value))
text = inspector.export_entries(",", include_headers=True)
selected = inspector.export_entries(selected_only=True)
copied = inspector.copy_selection()
inspector.clear()
```

`export_entries()` 返回可见属性的显示文本，默认使用制表符并带表头。
`copy_selection()` 只复制选中的可见行，不带表头。无选区时返回空字符串并保留剪贴板。
字段授权、敏感内容处理、权限提示与保存位置均由宿主决定。需要限制查看的字段应在传入
检查器前由宿主移除。

**TraceWaterfall**（`trace_waterfall.py`）—— 调用链瀑布图

```python
from InstructionX_UIKit.components import TraceSpan, TraceWaterfall

spans = [
    TraceSpan("job", "构建", 0, 8, kind="agent"),
    TraceSpan("run", "运行", 1, 6, parent_id="job", group="构建组", kind="tool"),
]
view = TraceWaterfall(spans, title="调用记录", cost_unit="¥", speed=1.5)
view.span_activated.connect(lambda key: print(view.span(key)))
view.replay()
```

- `set_spans()` 接受 `TraceSpan` 或同字段映射的可迭代对象。区间使用相对秒数，允许并行或零时长。标识必须唯一，子区间须落在父区间内。可提供多棵树，父子输入顺序不限。校验失败时保留原图。
- `kind` 可为 `step`、`agent`、`model`、`tool`，`status` 可为 `done`、`failed`、`retry`。可选 `group`、`subtitle`、`icon`、`input_text`、`output_text`、`note` 由调用方提供。不要传入未获授权展示的敏感内容。
- `stats()` 返回 `TraceStats`。按已播放比例展示叶子区间的 `cost`、`tokens_in`、`tokens_out`，父行只汇总后代。调用数按开始时刻统计，错误数和最慢标记按完成时刻计算。费用只是展示值。可用 `set_stats_visible(False)` 隐藏统计。
- 初始显示全程。`play()`、`pause()`、`replay()`、`set_speed()`、`seek(seconds)` 控制回放，`duration()`、`position()`、`is_playing()` 读取状态。支持 `playing_changed`、`position_changed`、`finished` 信号。隐藏或最小化暂停时钟，恢复显示后续播。`set_reduced_motion(True)` 省略过渡。
- 追加调用可用 `append_span(TraceSpan("save", "保存", 8, 10))` 或 `append_spans(batch)`。既有结点可追加子项，新增子项必须在父区间内。同批支持乱序，标识重复、缺父项、越界或成环时整批拒绝。接收工作线程的数据时应通过 Qt 信号将批次交到界面线程。
- 追加保留原分组颜色、折叠、筛选、倍速及已固定的详情。在末尾且没有固定详情时自动跟随新数据，回看历史或回放时保留原播放位置。可指定 `follow=True` 定位最新时间或 `follow=False` 保持原时间。拖动标尺时以手势为准，手动滚动后短时间内不抢滚动位置。组件保留全部传入区间供回放，持续采集时由应用分批推送并用 `set_spans()` 切换记录范围。
- 在组件内用系统查找快捷键或 `focus_search()` 聚焦搜索框。`set_query()` 和图例会弱化无关行。上下键选行，左右键折叠或展开，回车固定详情，Esc 关闭。也可用 `set_collapsed(id, value)` 控制展开状态并监听 `collapsed_changed`。
- `reveal_span(id, pin=True)` 暂停回放、展开祖先、跳到该区间末尾并滚动到目标行。设 `pin=False` 只选行。目标不存在时返回 `False` 并保持原状态。程序定位不触发用户操作信号 `span_activated`。传入 `highlight=True` 时需保持 `pin=True`，会清除旧筛选并仅突出指定标识。点关闭、再点同一行、按 Esc 或切换选择会自动结束临时高亮，关闭固定详情时发出 `detail_closed(span_id)`。新的搜索或图例选择将取代临时高亮。`clear_highlights()` 清除搜索、图例高亮、选中行和详情，保留当前进度及折叠状态。

**TreeTable**（`tree_table.py`）—— 基于调用方层级模型的多列表格。组件提供
统一行高、列交互、排序开关和空态，不复制节点或处理业务树结构。

```python
from InstructionX_UIKit.components.tree_table import TreeTable

tree_table = TreeTable(model=hierarchical_model)
tree_table.set_compact(True)
tree_table.set_sorting_enabled(True)
tree_table.set_root_decoration_visible(True)
paths = tree_table.expansion_state(role=Qt.UserRole)
diagnostics = tree_table.restore_expansion_state(paths, role=Qt.UserRole)
```

展开快照是相对于当前根节点的路径数组，只访问已展开的分支。
默认路径由行号构成，适用于顺序不变的模型。需要跨排序或重建恢复时，
由宿主为第一列提供同级唯一、稳定的字符串或整数标识，保存和恢复传入同一角色。
恢复时会折叠旧分支，按路径展开，返回缺失或歧义路径的诊断。懒加载仍走
模型的 Qt 接口，异步数据到达后宿主可以再次应用快照。

**Tree**（`tree.py`）—— 树：缩进线、复选。

```python
from InstructionX_UIKit.components.tree import Tree
tree = Tree(checkable=True, indent_lines=True)
tree.set_data([("水果", [("苹果", []), ("香蕉", [])]), ("蔬菜", [("白菜", [])])])
tree.expand_all()
tree.itemClicked.connect(lambda item, col: print(item.text(0)))
```

**Timeline**（`timeline.py`）—— 时间轴。

```python
from InstructionX_UIKit.components.timeline import Timeline
tl = Timeline(pending="进行中...")
tl.add_item("创建订单", time="09:30")
tl.add_item("支付成功", time="09:35", color="success")   # color: primary/success/warning/danger
tl.add_item("发货", time="10:00", color="primary")
# 绘制参数（可选）：轴线侧 / 线宽线型 / 节点半径 / 行距 / 字号
tl.set_axis_side("right")            # "left"（默认）或 "right"
tl.set_line(1.5, Qt.DashLine)
tl.set_dot(6)
tl.set_row_spacing(4)
tl.set_fonts(title_size=14, time_size=11)
```

**Statistic**（`statistic.py`）—— 统计数值卡。

```python
from InstructionX_UIKit.components.statistic import Statistic
st = Statistic(title="今日营收", value=12800, precision=0)
st.set_prefix("¥"); st.set_suffix("元")
st.set_trend(12.5)            # >=0 绿色上升箭头；<0 红色下降；clear_trend() 清除
```

**Calendar**（`calendar.py`）—— 日历。独立日历与 `DatePicker` 弹层的表头和每周首日跟随组件地区，默认使用中文、周一为首日。

```python
from PySide6.QtCore import Qt
from InstructionX_UIKit import set_language, set_translations
from InstructionX_UIKit.components.calendar import Calendar

cal = Calendar()
set_language("en_US", root=cal)
cal.setFirstDayOfWeek(Qt.Monday)                # 手动指定后，切换地区仍从周一开始
set_translations({"calendar.weekday_1": "Mon", "calendar.month_1": "Jan"}, root=cal)
cal.clicked.connect(lambda d: print(d.toString("yyyy-MM-dd")))
```

用 `set_language("en_US", root=dp)` 同时设置日期输入框与弹层。只改弹层时将 `root` 设为 `dp.calendar()`。星期键的编号固定为周一 1 至周日 7，月份键为 1 至 12。

**Carousel**（`carousel.py`）—— 走马灯。

```python
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel
from InstructionX_UIKit.components.carousel import Carousel
car = Carousel(autoplay=3000)               # 每 3000 毫秒自动切换
car.add_page(QLabel("第一屏", alignment=Qt.AlignCenter))
car.add_page(QLabel("第二屏", alignment=Qt.AlignCenter))
car.go_to(0)
car.next()
car.prev()
```

两页及以上才会自动播放。悬停时暂停翻页，切到后台页面或最小化时同时暂停翻页和进行中的滑动。恢复后只按当前配置继续播放。用 `set_autoplay(0)` 关闭自动翻页，手动调用 `go_to()` 仍可切换。

**ImageView**（`image_view.py`）—— 圆角图片，失败占位、hover 预览。

```python
from InstructionX_UIKit.components.image_view import ImageView
iv = ImageView(source="banner.png", radius=8)   # 路径不存在时显示占位插画
iv.clicked.connect(lambda: print("预览"))
iv.set_source("other.png")
```

**QRCodeView**（`qrcode_view.py`）—— 二维码（qrcode 库）。

```python
from InstructionX_UIKit.components.qrcode_view import QRCodeView
qr = QRCodeView(text="https://example.com", size=128, error_correction="M")  # L/M/Q/H
qr.set_text("https://example.org")
qr.to_pixmap().save("qr.png")
```

**CommentView**（`comment.py`）—— 评论，可嵌套回复。

```python
from InstructionX_UIKit.components.comment import CommentView
cm = CommentView(author="张三", content="写得很好", time="5 分钟前", actions=["回复", "赞"])
cm.action_triggered.connect(lambda name: print("操作", name))
cm.add_reply(CommentView(author="李四", content="谢谢", time="刚刚"))
```

**Collapse**（`collapse.py`）—— 折叠面板。

```python
from InstructionX_UIKit.components.collapse import Collapse
from PySide6.QtWidgets import QLabel
col = Collapse(accordion=True)                       # 手风琴：同时仅展开一个
col.add_panel("基础信息", QLabel("姓名 / 城市"), expanded=True)
col.add_panel("高级设置", QLabel("..."))
col.panel_toggled.connect(lambda i, expanded: print(i, expanded))
```

**Empty**（`empty.py`）—— 空状态。标题和说明按纯文本显示，随宽度自动折行。传入 `description` 或调用 `set_description()` 可指定文字。省略说明时可用 `empty.description` 覆盖内置提示。

```python
from InstructionX_UIKit.components.empty import Empty
em = Empty(description="暂无搜索结果")
em.set_action("重新加载", callback=lambda: print("reload"))
```

**set_tooltip**（`tooltip.py`）—— 富样式工具提示。

```python
from InstructionX_UIKit.components.tooltip import set_tooltip
set_tooltip(button, "快捷键 Ctrl+S", title="保存")   # title 可选；全局 QSS 已统一 QToolTip 样式
```

**Popover**（`popover.py`）—— 气泡卡片。

```python
from InstructionX_UIKit.components.popover import Popover
from PySide6.QtWidgets import QLabel
pop = Popover(title="筛选", content=QLabel("条件区域"), parent=anchor_button)
pop.set_shadow("md")   # 可选 sm、md（默认）、lg，传 None 仅保留描边
pop.show_for(anchor_button, placement="bottom")    # top/bottom/left/right，空间不足自动翻转
```

卡体和箭头共用一层柔影，点击阴影、外部区域或按 Esc 可关闭气泡。气泡沿实际弹出方向淡入。打开后更换投影等级、标题、正文或字号，气泡会重新计算尺寸并对齐锚点。指定方向和反方向都不足时会尝试另一个轴，实际方向可用 `pop.placement()` 读取。需要沿用紧凑的无投影外框时，可在弹出前调用 `pop.set_shadow(None)`。

**MarkdownView**（`markdown_view.py`）—— Markdown 渲染（Qt 内置引擎，原生渲染，无 WebView）。

```python
from InstructionX_UIKit.components.markdown_view import MarkdownView
view = MarkdownView("# 标题\n\n**加粗**、`行内代码`、表格、任务列表均支持")
view.append_markdown("\n\n- 流式追加的一项")      # AI 逐 token 输出场景
view.linkActivated.connect(print)                  # 点击链接信号（默认系统浏览器打开 http/https）
```

支持 CommonMark + 部分 GFM（表格 / 任务列表 / 删除线 / 代码围栏）。样式全部来自设计令牌：代码块为等宽字族 + `bg.subtle` 底色，文字颜色与正文一致，**不做语法高亮**。`variant="plain"` 为透明无边框变体（嵌入气泡 / 列表用）。无内容时显示空占位（`set_empty_text()` 可改）。已知限制：脚注 / 内嵌 HTML 不支持，网络图片不加载。

**LaTeX 数学公式**：支持 `$...$` 行内公式、`$$...$$` / `\[...\]` / `\(...\)` 与 `\begin{equation}` 等环境的块级公式。常规 Python 应用由 matplotlib mathtext 在本地独立进程中异步渲染透明底图片（2x 超采样，高 DPI 清晰），结果按（源码, 颜色, 字号）LRU 缓存（上限 512 条）。缓存命中时复用图片，文档仍需排版。跨行书写的表达式在渲染时以空格连接各行，保留原始 Markdown。环境内的表达式也受 MathText 语法限制，无法排版完整的多行对齐环境。渲染期间公式以等宽源码占位，完成后自动重排；渲染失败回退为源码显示。代码围栏 / 行内代码中的 `$...$` 不会被当作公式，货币写法（`$5`）遵循 Pandoc 规则不误判。块级公式独占段落时自动居中。主题切换后公式按新文本色自动重绘。

**Mermaid 图表**：闭合的 ` ```mermaid ` 代码围栏渲染为**交互式图表**（`MermaidView` 查看器叠加在文档中的图位上）：拖动平移、Ctrl+滚轮缩放（普通滚轮留给页面滚动）、右上角工具条（放大 / 缩小 / 复位 / 适宽），像 GitHub 的 Mermaid 展示一样可随意调整。图位块级居中，按视口可用宽度的 80% 适配，视口尺寸变化时自动重适配。渲染由 `InstructionX_UIKit.mermaid` 子包完成：默认经隐藏 QWebEnginePage 执行**官方 mermaid.js**（v10.9.3，随包分发不联网；这是项目内唯一破例使用 Web 技术的位置），排版与光栅化都在 Chromium 内完成（SVG → canvas 2x → PNG，透明底）——官方全量图型可用（flowchart、sequenceDiagram、pie、gantt、classDiagram、stateDiagram、erDiagram、mindmap 等）。文档内叠加层使用实时 SVG 的 WebEngine 交互页面；查看器就绪后将底层 PNG 替换为同尺寸透明图，避免拖动或缩放时出现双份内容。独立 MermaidView 使用同一实时交互实现。WebEngine 不可用时自动降级为内置 QPainter 自绘渲染器（flowchart / sequenceDiagram / pie 子集，交互保留）。渲染经 LRU 缓存 + 异步执行，与公式共享占位 → 就地资源替换管线；流式追加中未闭合的 mermaid 围栏按普通代码块降级显示，闭合后重排为图表。图表颜色全部来自主题令牌，主题切换自动重绘。语法错误时显示失败占位图。已知限制：`erDiagram` 中含中文的实体名 / 关系标签需加双引号；WebEngine 首次渲染有页面加载延迟，重负载下宽限期为 60 秒，后续命中缓存零耗时。

`MermaidView` 也可脱离 MarkdownView 单独使用（交互查看器）：

```python
from InstructionX_UIKit.mermaid import MermaidView
v = MermaidView("flowchart LR\n    A[开始] --> B[结束]")
v.render_failed.connect(print)     # 语法错误信号；rendered() 为成功信号（无参数，尺寸经 v.natural_size() 获取）
```

Chart／Blueprint 在真实窗口默认使用 `QCanvasPainterWidget + QRhi` 直接绘制，由 Qt 自动选择平台图形 API；当前 Windows 实测为 Direct3D 11。显式 `UIKIT_CHART_BACKEND=rhi` / `UIKIT_BLUEPRINT_BACKEND=rhi` 可启用 `QQuickView + Scene Graph` 完整快照回退，`raster` 用于软件验证。不要强制 OpenGL，也不需要旧版 GL 预热。只有 QQuickView 回退路径使用 `QSG_RENDER_LOOP=basic`；直接 Canvas 不经过 QQuickWindow，也不依赖该设置。Demo 主窗口在显示前让顶层表面匹配 Qt 自动选择的 RHI API，避免首次进入重型页面时销毁并重建可见窗口。

### 4.3 导航与反馈

**Tabs**（`tabs.py`）—— 标签页：line / card / segmented 三种样式。

```python
from PySide6.QtWidgets import QLabel
from InstructionX_UIKit.components.tabs import Tabs
tabs = Tabs(variant="line")                        # line/card/segmented
tabs.addTab(QLabel("页一"), "概览"); tabs.addTab(QLabel("页二"), "明细")
tabs.currentChanged.connect(print)
```

**Anchor**（`anchor.py`）—— 锚点导航，配合 QScrollArea 高亮。

```python
from InstructionX_UIKit.components.anchor import Anchor
anchor = Anchor()
anchor.add_item("base", "基础", target=section_base)   # key / 标题 / 目标控件
anchor.add_item("adv", "高级", target=section_adv)
anchor.bind_scroll_area(scroll_area)                   # 滚动时自动高亮当前段
anchor.currentChanged.connect(lambda key: print("当前锚点", key))
```

**Breadcrumb**（`breadcrumb.py`）—— 面包屑。

```python
from InstructionX_UIKit.components.breadcrumb import Breadcrumb
bc = Breadcrumb(["首页", "商品", "详情"], separator="/")
bc.itemClicked.connect(lambda index, text: print("点击", index, text))
```

**DropdownButton**（`dropdown.py`）—— 下拉菜单按钮。

```python
from InstructionX_UIKit.components.dropdown import DropdownButton
dd = DropdownButton("更多操作")
dd.add_item("edit", "编辑", shortcut="Ctrl+E", callback=lambda: print("编辑"))
dd.add_item("del", "删除", danger=True)
dd.add_separator()
dd.triggered.connect(lambda key: print("菜单", key))
```

**NavMenu**（`nav_menu.py`）—— 侧边导航菜单。

```python
from InstructionX_UIKit.components.nav_menu import NavMenu
nav = NavMenu()
nav.add_group("控制台"); nav.add_item("dash", "仪表盘", group="控制台")
nav.add_item("set", "设置")                            # 顶层项
nav.set_current("dash")
nav.currentChanged.connect(lambda key: print("导航", key))
```

禁用导航项后，点击和 `set_current()` 都不会激活该项。禁用当前项会清除选择并发出一次 `currentChanged("")`。重新启用时保留原点击绑定，初始禁用的导航项同样适用。

**PageHeader**（`page_header.py`）—— 页头。

```python
from InstructionX_UIKit.components.page_header import PageHeader
from InstructionX_UIKit.components.button import Button
ph = PageHeader(title="订单详情", subtitle="ORD-2025-0001", show_back=True)
ph.set_breadcrumb(["首页", "订单", "详情"])
ph.add_action(Button("导出", variant="default"))
ph.backClicked.connect(lambda: print("返回"))
```

**Pagination**（`pagination.py`）—— 分页。

```python
from InstructionX_UIKit.components.pagination import Pagination
pg = Pagination(total=235, page_size=10, current=1)
pg.set_show_jumper(True)
pg.set_show_size_changer(True, options=[10, 20, 50])
pg.currentChanged.connect(lambda p: print("页码", p))
pg.pageSizeChanged.connect(lambda s: print("每页", s))
```

**DotFlow**（`dot_flow.py`）—— 点阵任务流

```python
from InstructionX_UIKit.components import DotFlow, DotFlowStep

flow = DotFlow([DotFlowStep("准备", "flash"), DotFlowStep("处理", "cube", "success")])
flow.set_step(0, message="读取清单", timestamp="09:00:00")
flow.set_progress(0.4, elapsed=1.2)
flow.advance(elapsed=3.0, message="开始处理")
flow.set_progress(1.0, elapsed=2.0)
flow.finish("处理完成")
```

- `set_steps()` 支持步骤名称、`DotFlowStep(title, icon, color)` 或同字段映射，按输入顺序显示。组件不读取系统时间生成任务数据。进度使用 0 到 1，耗时使用秒，日志时间戳为宿主提供的字符串。
- 默认 `presentation="stack"`，已完成的步骤按等宽行显示在上方。第 4 条完成记录出现时，默认保留最近 3 条。可点击展开按钮或调用 `set_history_expanded(True)` 回看更早的记录。展开区域最多占十行，超出部分可滚动。用 `history_expanded()` 读取状态，`history_expanded_changed(bool)` 监听变化。
- 构造时传入 `presentation="timeline"` 或调用 `set_presentation("timeline")` 切换为横向时间线。可滚动查看已完成、当前与待执行步骤，进入新阶段时自动显示当前节点。进度与日志刷新不会改变回看位置。用 `presentation()` 读取模式，切回 `"stack"` 保留展开状态、进度和耗时。
- 用 `set_step(index)` 进入指定阶段，用 `set_progress(value, elapsed=...)` 更新进度，`set_log(message, timestamp)` 替换当前日志。填满后由应用调用 `advance(elapsed=...)` 记录本步耗时并切换，最后一步推进后显示摘要。也可以调用 `finish(message, total=...)` 显式完成，未记录耗时的步骤不补值。
- `fail(message, timestamp=...)` 保留失败位置并停止波纹，重新调用 `set_step()` 可重试，`reset()` 清除记录。`step_durations()` 返回各步耗时，`elapsed()` 在完成后返回总耗时。
- `status()` 返回 `idle`、`running`、`failed` 或 `done`。可连接 `step_changed`、`progress_changed` 和 `status_changed`。`set_paused()` 只控制点阵动画，`set_reduced_motion(True)` 保留进度显示并关闭装饰动效。宿主负责暂停任务与数据推送。

**Steps**（`steps.py`）—— 步骤条。

```python
from PySide6.QtCore import Qt
from InstructionX_UIKit.components.steps import Steps
steps = Steps(orientation=Qt.Horizontal)
steps.set_steps(["填写信息", "确认订单", {"title": "支付", "description": "扫码或刷卡"}])
steps.set_current(1)                  # 之前自动 finish，当前 process，之后 wait
steps.set_status(2, "error")          # wait/process/finish/error
steps.clear_status(2)                 # 清除显式状态，恢复按 current 推导
# 绘制参数（可选）：节点半径 / 连接线宽线型 / 字号
steps.set_node(10)
steps.set_link(1.5, Qt.DashLine)
steps.set_fonts(title_size=14, desc_size=12)
steps.steps()                         # 归一化步骤副本；steps.orientation() 返回方向
```

**Alert**（`alert.py`）—— 警告提示条。

```python
from InstructionX_UIKit.components.alert import Alert
al = Alert(type="warning", title="注意", description="磁盘空间不足 10%", closable=True)
al.add_action("去清理", callback=lambda: print("clean"))
al.closed.connect(lambda: print("已关闭"))
```

**Dialog**（`dialog.py`）—— 统一对话框。

```python
from PySide6.QtWidgets import QLabel
from InstructionX_UIKit.components.dialog import Dialog
Dialog.confirm(window, "删除确认", "删除后不可恢复，是否继续？",
               on_result=lambda ok: print("结果", ok))        # 非阻塞
Dialog.info(window, "提示", "保存成功", on_close=lambda: print("closed"))
dlg = Dialog(window, title="自定义"); dlg.set_content(QLabel("任意内容")); dlg.open()
```

**Drawer**（`drawer.py`）—— 抽屉。

```python
from PySide6.QtWidgets import QLabel
from InstructionX_UIKit.components.drawer import Drawer
dr = Drawer(window, position="right", size=360, title="详情", resizable=True)
dr.set_content(QLabel("抽屉内容"))
dr.open()                                     # 滑入动画；close() 滑出
```

**Notification**（`notification.py`）—— 右上角通知提醒。

```python
from InstructionX_UIKit.components.notification import Notification
Notification.notify(window, "构建完成", "耗时 32 秒", type="success", duration=4000)
Notification.error(window, "构建失败", "见第 3 个错误")     # info/success/warning/error 便捷方法
Notification.close_all()
```

**Message**（`message.py`）—— 顶部居中轻提示。

`Message` 和 `Notification` 的 `duration` 单位为毫秒。设为 0 时保留到手动关闭，调用返回实例的 `dismiss()` 可淡出，`close()` 可立即关闭。

```python
from InstructionX_UIKit.components.message import Message
Message.show(window, "已保存", type="success", duration=2000)
Message.info(window, "正在同步"); Message.warning(window, "网络较慢")
Message.error(window, "提交失败")
```

**Popconfirm**（`popconfirm.py`）—— 气泡确认框。

```python
from InstructionX_UIKit.components.popconfirm import Popconfirm
pc = Popconfirm.confirm(del_button, "确认删除该记录？",
                        on_result=lambda ok: print("确认" if ok else "取消"))
pc.confirmed.connect(lambda: print("do delete"))          # 也可连信号
```

**ResultView**（`result.py`）—— 结果页。

```python
from InstructionX_UIKit.components.result import ResultView
rv = ResultView(status="404", title="页面不存在", subtitle="请检查地址是否正确")
rv.add_action("返回首页", callback=lambda: print("home"), variant="primary")
# status: success / error / info / warning / 404
```

**Skeleton**（`skeleton.py`）—— 骨架屏。

```python
from InstructionX_UIKit.components.skeleton import Skeleton
sk = Skeleton(avatar=True, title=True, rows=3, button=True, active=True)  # active: 微光动画
sk.stop(); sk.start()                          # 数据到达后 setVisible(False) 换真实内容
```

**Spinner**（`spinner.py`）—— 加载指示器。

```python
from InstructionX_UIKit.components.spinner import Spinner
sp = Spinner(size="md", tip="加载中...")       # size: sm(16)/md(24)/lg(32)
sp.set_spinning(False)                         # 暂停（等价 stop()）；start() 恢复
```

**ProgressBar / CircleProgress**（`progress_bar.py`）—— 进度。

```python
from InstructionX_UIKit.components.progress_bar import ProgressBar, CircleProgress
pb = ProgressBar(value=40, status="normal")    # status: normal/success/warning/error
pb.set_status("success")
pb.set_show_info(True)
pb.setFormat("完成 %v / %m")                  # 也可用 %p 表示百分比数值
pb.resetFormat()                              # 恢复 progress.percent 文案
cp = CircleProgress(value=75, width=110, stroke=8, status="normal")
cp.valueChanged.connect(lambda v: print(v)); cp.set_value(90)
```

原生水平 `QProgressBar` 保留默认轨道宽度。若希望标准百分比始终显示在轨道右侧，
可用下面的动态属性启用独立文字列。为控件预留额外的 `T("space.12")` 宽度即可保持轨道长度。

```python
from PySide6.QtWidgets import QProgressBar
from InstructionX_UIKit.theme import set_property

bar = QProgressBar()
bar.setFormat("%p%")
set_property(bar, "uikProgressInfo", "outside")
```

**Tour**（`tour.py`）—— 漫游式引导。

```python
from InstructionX_UIKit.components.tour import Tour
tour = Tour(window)                            # 以窗口为父控件，全屏遮罩
tour.add_step(search_button, "搜索", "在此输入关键字")
tour.add_step(nav_menu, "导航", "从这里进入各模块")
tour.finished.connect(lambda: print("完成")); tour.skipped.connect(lambda: print("跳过"))
tour.start()
```

### 4.1 无障碍名称、描述和状态

UIKit 不替宿主猜测业务语义。宿主可以通过 `set_accessible()` 为自定义控件
设置无障碍名称和描述，`accessibility_state()` 返回名称、角色、焦点、启用、
选中和展开状态快照，便于接入自己的自动化或屏幕阅读器验收。图标按钮支持
构造参数 `accessible_name`，DataGrid 默认名称为“数据表格”，也可以传入
宿主自己的名称。CommandPalette、TabWorkspace 和 BottomPanel 已为内部关键
控件提供稳定名称。

```python
from InstructionX_UIKit import accessibility_state, set_accessible
from InstructionX_UIKit.components import IconButton

button = IconButton(text="+", accessible_name="新增项目")
set_accessible(button, description="创建一个由宿主提供的新项目")
print(accessibility_state(button))
```

### 4.4 飞行与航行仪表

手册中的「飞行与航行仪表（EXP）」为实验性分类，仅供开发演示，不能用于实际导航。

打开分类首页可在飞行、航行、雷达和声呐之间切换。单击表名进入用法，或按编号、中文标题、类名搜索。分类页的三个单表共用同一模拟时刻。窄窗口优先显示中间的姿态仪或船首向仪。

- **连续模拟与历史回放**　111 个主页面及全部 18 个图层或变体提供播放栏。默认打开即播放，启用减少动态效果时可手动开始。支持暂停、重播、0.5×、1× 和 2×。移出滚动区、切页或最小化时停表，返回后从原时刻继续。弹出的示例窗口有独立时钟。R10 每两秒切换一个历史天气产品，手动选看后暂停，过期时次撤去覆盖网格。
- **检查样本**　点击「播放样本」、步进、修改通道或选择异常场景后，连续模拟让出控制权。点击「启动模拟」重新载入模拟输入。R01 的 H、V 键可切换水平和垂直回波。R04、R18、R19 的回波随时间变化，手动设置的量测原点、标绘偏置和警戒区草稿保持不变。R21 至 R23 用空格冻结采样窗口，解除后可见最新帧，暂停模拟则连数据源也停下。
- **接入应用**　「核心代码」展示初始化和一次发布。「完整脚本」包含独立入口，有实时演示时还包含对应的输入函数和定时器。开发者可换成自己的信号源，向同一个组件持续调用 `set_data()`、`set_frame()`、`set_view_state()` 或 `set_echo_frame()`。模拟时刻和轨迹用于观察显示，其中部分过程加速。实际业务、时钟、告警判断和图纸由宿主提供。

六联表、主飞行显示与操船综合显示小于 640×400 时保留选中表位，可按方向键或点击标题两侧的箭头轮换检查各组读数，放大后恢复整屏。

在 A02 姿态仪的「接口参考」中可以查看 `Reading`、`FrameMeta` 和各类快照。每个仪表的数据设置方法列出接收的字段，展开 `set_config` 可查默认值和范围。点击「完整脚本」可复制独立运行的 PySide6 程序。

在 B01 或 B02 播放到第二步后暂停，切换面板可对照同一航向和侧滑量。B03 播放到 2.1 秒时仅定位数据过期，2.5 秒收到新定位，2.7 秒的迟到旧包被丢弃。单表数据来自外部，编辑状态和重播样本均由手册处理。

示例只使用离线输入。组件本身不采集、不发射、不判断风险，不提供设备控制服务。

```python
from InstructionX_UIKit.components import Attitude, Reading

view = Attitude()
view.set_config(ladder_step=5, show_bank_scale=True)
view.set_texts(title="Attitude", pitch="Pitch", roll="Bank", stale="Expired")
view.set_data({"pitch": Reading(5, "deg", source="AHRS", channel="p", ttl_s=2),
               "roll": Reading(15, "deg", source="AHRS", channel="r", ttl_s=2)})
```

- 在 GUI 线程调用。每次发布完整替换。传入 `None` 清空，保留选项。配置先整体验证，未知键抛出 `TypeError`，范围错误抛出 `ValueError`。
- 字段后缀 `?` 表示可缺省，`[]` 表示有序数组，`point` 是纬度、经度。裸值按字段单位解释。使用 `Reading(value, unit, reference, source, channel, session, sequence, sampled_at, received_at, ttl_s, quality, reason)` 分别指定单位、基准、来源和质量。静态读数可以省略时序。源端 `sampled_at` 必须带时区。接收时间使用同一单调时钟，不能直接相减。
- 可传字典或不可变 `DataMap`。其他输入载体为 `EchoFrame`、`TargetBatch`、`ViewState`、`FlightFrame`、`VesselFrame` 和 `PanelFrame`。用 `meta=FrameMeta(source=..., session=..., sequence=..., ttl_s=...)` 指定整帧时序。整帧和分路分别到期，历史样本可通过对应读取方法查看。
- `EchoFrame` 将坐标、回波及有效掩码作为一个发布单元。任何带序号的分路被判为重复、乱序或会话不匹配时整帧丢弃，不推进其他分路序号，也不延长旧帧的时效。建议用一份 `FrameMeta` 为同一扫描编号。气象雷达横、纵切片各自排序，`activate_session()` 同时作用于两者的指定来源和通道。
- 每个组件支持 `clock=` 注入秒时钟、`refresh_data()` 重算、`quality(field)` 查询。状态为 `valid`、`missing`、`suspect`、`stale`、`invalid`。重连前调用 `activate_session(source, session, channel="")`，分路未指定通道时用字段名。旧包不重置时效。只有开始全新流或回放跳转时调用 `reset_stream()` 清除排序历史。
- 界面文案通过全局 `instrument.*` 翻译目录或实例 `set_texts({...})` 替换。字段名、`title`、`unit.字段名` 与质量状态可单独设为空串。无参数调用恢复默认文案。只读表支持 Tab 聚焦、回车查看详情、上下选择字段、Esc 返回和复制读数。
- 设备初始化失败且没有具体错误信息时，回波、组合面板和视景仪表分别使用 `echo_init_failed`、`panel_unavailable`、`vision_unavailable`。可用 `view.set_texts(vision_unavailable="视景绘制暂不可用")` 单独替换。设备提供的错误信息原样保留。软件回退日志的模板使用 `instrument.viewport_fallback` 与 `instrument.panel_fallback`，可在翻译目录中配置。

#### Attitude · 姿态仪（A02）

借固定机身参照和可转动的地平线，判断机头俯仰与左右坡度。

- 使用 `set_data(DataMap)` 发布 `pitch:deg, roll:deg`。
- 用 `set_config(ladder_step=5, show_bank_scale=True)` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。只读。聚焦时读屏依次报告抬头或低头、左右坡度和有效性。拖动仪面不改变姿态。

右坡度时地平线逆时针转。单轴失效时撤下姿态背景。

#### Heading · 航向仪（A05）

同时读取当前机头朝向、所用北向基准和选定航向的相对位置。

- 使用 `set_data(DataMap)` 发布 `heading:deg, selected_heading:deg?, reference:str`。
- 用 `set_config(face="rose", tick_deg=5, pad_digits=3)` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。只读。悬停选定标记或键盘聚焦后显示同基准最短角差与方向。离开后收起角差。

跨北沿最短有向角更新卡面。`angle_difference()` 读取相对差角，`set_reduced_motion(True)` 关闭插值，`face="arc"` 切换弧段显示。

#### MarineHeading · 船首向与对地航迹（M01）

对照船首所指与船舶实际移动方向，读出两者的角度差和偏离侧。

- 使用 `set_data(DataMap)` 发布 `heading:deg, course_over_ground:deg?, heading_ref:str, course_ref:str`。
- 用 `set_config(show_gap=True, card_up="heading")` 配置显示。
- `source_inspected(field: str)`。点击读数或聚焦后按左右键查看对应来源，基准不同则隐藏夹角。操作不切换主罗经。

`card_up` 接受 `heading`、`north`。`angle_difference()` 仅在同一北向基准下返回有向角。航迹失效不影响船首向。

#### RudderAngle · 舵角及舵令（M04）

比较当前舵令与实舵位置，识别舵机反馈滞后和两者方向相反的情况。

- 使用 `set_data(DataMap)` 发布 `actual:deg, ordered:deg?, rudder_id:str`。
- 用 `set_config(port_limit=35, starboard_limit=35)` 配置显示。
- `rudder_changed(rudder_id: str)`。以左右键或点击舵号切换查看通道，始终显示当前舵号。拖动刻度不会改变舵令。

`rudder_ids` 是宿主可选舵号序列。宿主收到 `rudder_changed` 后负责传入该舵机的完整快照。省略 `ordered` 会立即撤下指令标记。

#### 雷达显示路径

气象雷达、船用雷达与导航显示中的气象叠层保留 QWidget 接口。真实窗口的回波使用 QRhiWidget，Qt 按平台选择后端。扫描的强度、缺测和遮蔽按原始矩阵传入，在设备像素中心反投影，距圈、标注和游标共享同一视口。离屏、设备不支持或着色器不可用时使用软件绘制。需要对照时，在构造仪表前设置环境变量 `UIKIT_INSTRUMENT_BACKEND=raster`。高密度扫描恰在波束交界时可能因浮点精度产生孤立像素差异，拾取使用原始双精度坐标。

#### WeatherRadar · 机载气象雷达 WX（R01）

从机头前方的降水回波读出距离、覆盖边界与强度，同时检查雷达当前工作状态。

- 使用 `set_echo_frame(EchoFrame)` 发布 `scan_id:str, range:nm, sector:deg[], intensity:int[][], valid:bool[][], reason:str[][]?, tilt:deg, gain:str, mode:str`。
- 用 `set_config(projection="horizontal", ring_step_nm=20)` 配置显示。
- `cursor_moved(bearing: float, distance_nm: float)`。点选或用方向键移动游标，显示方位和距离。可切换已接收的水平与垂直切片，切换不启动发射。

同形矩阵按方位束、距离门排列。`set_slice(projection, payload)` 向指定切片发布一帧，H 与 V 切到 `horizontal`、`vertical`。`set_cursor(angle, distance_nm)` 设定观测位置，`gate_at` 返回等级，缺测为 −1，遮蔽为 −2，超域或待机为 `None`。

#### MarineRadar · 船用导航雷达 PPI（R02）

以本船为量测原点，对照雷达回波、船首方向以及独立的船舶目标。

- 使用 `set_echo_frame(EchoFrame)` 发布 `scan_id:str, range:nm, own:point?, heading:deg?, reference:str, intensity:int[][], valid:bool[][]`。
- 用 `set_config(orientation="north", motion="relative", ring_step_nm=2)` 配置显示。
- `view_changed(orientation: str, range_nm: float)`。按 N 或 H 切换北向上与艏向上，滚轮和加减键改变视口。更新朝向时重新投影所有可见图层。

`set_view_state({"orientation": "heading", "range_nm": 6})` 调整视口。`project` 与 `unproject` 在真方位、海里和逻辑像素间转换。`geographic_available()` 标识能否叠加地理目标。`set_cursor` 按真方位放置量测点。按 N、H 切换朝向，加减键或滚轮缩放，Home 复位。

#### Airspeed · 指示空速 IAS（A01）

读出指示空速和当前所处的机型速度区间，观察接近区间边界的过程。

- 使用 `set_data(DataMap)` 发布 `ias:kt`。
- 用 `set_config(speed_bands=(), max_kt=200, face="dial", unit="kt")` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。只读。悬停或聚焦某段色弧时显示机型给出的区间名称和端点，移开即收起，指针继续更新。

区间项使用 `name`、`low`、`high` 和可选语义色 `role`。上下限相同表示单一限位。`face="tape"` 显示带尺。无机型配置时不画速度区间，地速不会补入 IAS。`unit="km/h"` 只切换读数和刻度，区间输入仍为节。使用 `set_variant("mach_readout")` 进入 A13。

#### BaroAltitude · 气压高度（A03）

同时核对气压高度、压力基准模式和设定值，便于比较同一段回放。

- 使用 `set_data(DataMap)` 发布 `altitude:ft, pressure_mode:str, pressure_setting:hpa`。
- 用 `set_config(tick_ft=100, pressure_unit="hPa")` 配置显示。
- `pressure_unit_changed(unit: str)`。点击压力单位或聚焦后按空格，在公制与英制间切换显示。保留原始高度及设定压力。

按空格或点击压力读数切换 `hPa` 与 `inHg`。高度保留负值和原始标高，不根据压力重复修正。

#### VerticalSpeed · 垂直速度（A06）

看清爬升或下降方向，比较带符号的实测升降率与选定升降率。

- 使用 `set_data(DataMap)` 发布 `vertical_speed:ft_min, selected_rate:ft_min?`。
- 用 `set_config(span=2000, display_unit="ft/min", tick=500)` 配置显示。
- `unit_changed(unit: str)`。按空格或点单位切换英尺每分和米每秒。同步重排刻度及目标标记，两个原始量保持不变。

按空格或点击选定速率切换 `ft/min` 与 `m/s`。超量程时指针在边缘停止，读数保留方向和原值。

#### TurnCoordinator · 转弯协调仪（A04）

对照协调仪指示量、转弯率与侧滑球位置，识别转弯方向和偏滑。

- 使用 `set_data(DataMap)` 发布 `turn_indication:float?, slip:float?, turn_rate:deg_s?`。
- 用 `set_config(face="auto", slip_span=1.0, turn_span=1.0)` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。只读。聚焦后报告指示量来源及偏滑方向。无协调仪指示量时自动改为左右速率刻度。

`face` 支持 `auto`、`aircraft` 与 `rate`。`display_mode()` 查询实际表面。没有指示量时自动切换到独立转弯率，侧滑球仍按自己的通道显示。

#### AirTrafficDisplay · 空中交通态势（R06）

查看本机附近的交通报告、相对高度与垂直趋势，区分方位已知与方位缺失的目标。

- 使用 `set_targets(TargetBatch)` 发布 `source:str, traffic:{id:str, bearing:deg?, range:nm?, relative_alt:ft?, trend:str, state:str}[]`。
- 用 `set_config(range_nm=6, alt_filter="all", orientation="heading")` 配置显示。
- `traffic_selected(source: str, track_id: str)`。点选目标或在列表用方向键选择，回车查来源。切换高度过滤后仍保留外部告警提示。

`set_targets` 按来源替换，`targets()` 按来源读取，`None` 清空全部。`selected_target()` 返回复合标识，`target_position` 在无方位时返回 `None`。`alt_filter` 支持 `above`、`below`、`all`，保留外部告警。空格切换窄屏列表。方位以本机机头为零，北向上时由宿主传入 `heading_deg`。

#### MarineSpeed · 双航速 SOG / STW（M02）

在同一刻度上比较船舶相对海底和周围水体的速度，核对各自来源。

- 使用 `set_data(DataMap)` 发布 `speed_over_ground:kt?, speed_through_water:kt?, sog_source:str, stw_source:str`。
- 用 `set_config(max_kn=15, digits=1)` 配置显示。
- `source_inspected(field: str)`。只读。点击或用上下键聚焦任一行，展开数据源和采样时间。另一行失效时保留有效读数。

定位断流时有效的计程仪读数保留，零速和缺测有区别。

#### RateOfTurn · 转向率 ROT（M03）

观察船首正在向哪一舷转动、每分钟改变多少度以及数据如何取得。

- 使用 `set_data(DataMap)` 发布 `rate_of_turn:deg_min, derived:bool`。
- 用 `set_config(limit=30, major_step=10)` 配置显示。
- `source_inspected(field: str)`。只读。聚焦后按回车或点击来源标签查看采样时刻及推算标志，关闭详情不影响转向率更新。

裸数值按 °/min。`Reading(0.2, "deg_s")` 显示为 12 °/min，`data()` 保留原始输入。正号向右，负号向左。

#### Depth · 水深仪（M05）

确认水深数值的测量起点，辨别船底、水线与换能器位置之间的差异。

- 使用 `set_data(DataMap)` 发布 `depth:m, reference:str, transducer_id:str`。
- 用 `set_config(unit="m", digits=1)` 配置显示。
- `unit_changed(unit: str)`。点击单位或聚焦后用左右键在米和英尺间切换，同步换算刻度和数值，测深基准始终不变。

`reference` 识别 `keel`、`transducer`、`surface` 和 `waterline`。可传入其他基准全文，此时仅显示文本。米与英尺切换不会再扣除偏移。

#### SteeringMode · 操舵模式（M06）

辨认当前操舵方式、掌握控制权的站位以及设备已经接受的目标。

- 使用 `set_data(DataMap)` 发布 `mode:str, control_source:str, active_target:deg?, target_type:str, feedback_at:datetime`。
- 用 `set_config(show_station=True, time_zone="UTC")` 配置显示。
- `feedback_inspected(mode: str)`。模式栏只读。点击或回车展开最近一次反馈详情，状态未回报时显示未知，键盘不能切换模式。

已知模式为 `manual`、`heading` 和 `track`，未知代码保持未知。反馈使用带时区的 datetime。可以显示 UTC、本机 `local` 或本机可用的 IANA 时区。

#### 宿主与图层

通过 `host.add_layer(layer)` 将兼容的 QObject 图层绑定到同一画布。图层复用宿主的时钟和输入区域，后添加的图层优先拾取。可用 `layers()` 查询，`layer.set_visible(False)` 暂时隐藏，或用 `host.remove_layer(layer)` 解除选中并归还所有权。宿主销毁时仍挂载的图层一同销毁。

#### VesselTargetLayer · AIS 与雷达跟踪目标（R03）

叠加他船的自动识别报告和雷达跟踪结果，检查每个位置来自哪一路设备。

- 使用 `set_targets(TargetBatch)` 发布 `source:str, tracks:{id:str, pos:point, course:deg?, speed:kt?, age:s, state:str, link:str?}[]`。
- 用 `set_config(show_labels=True, vector_minutes=6)` 配置显示。
- `target_selected(source: str, track_id: str)`。点选或用上下键遍历目标，按回车打开详情，Esc 取消选择。来源切换后以复合标识保持选择。

通过 `layer = host.add_layer(VesselTargetLayer())` 挂载到 `MarineRadar`。按 `(source, id)` 独立选择。每次 `set_targets` 只替换一个来源，空列表保留观测，`None` 清空全部。宿主可通过 `set_view_state` 独立提供 `own`、真 `heading` 和 `range_nm`。近距离经纬度展示采用局部近似，仅供界面演示。

#### BearingRangeTool · 电子方位线与活动距圈（R04）

在雷达视图中使用两组电子方位线和活动距圈，读取指定点相对测量原点的方向与距离。

- 使用 `set_data(DataMap)` 发布 `markers:{id:str, origin:point, bearing:deg, radius:nm, ref:str}[]`。
- 用 `set_config(angle_step=1, distance_step_nm=0.1, movable_origin=True)` 配置显示。
- `marker_changed(key: str, bearing: float, radius_nm: float)`。Tab 选择量测组，左右调角度、上下调距离，Home 复位原点。拖动手柄和键盘操作共享量测模型。

通过 `host.add_layer(BearingRangeTool())` 挂载。`T` 表示真北，`R` 表示相对艏线。`set_marker_visible` 控制单组，`markers()` 返回当前读数。按 Tab 选择组，方向键调整，Home 复位到本船。原点变化触发 `origin_changed`。

#### VesselTargetCard · 船舶目标详情（R05）

查看一艘选中船舶的来源、距离及外部提供的最近会遇数据，识别陈旧报告。

- 使用 `set_data(DataMap)` 发布 `source:str, track_id:str, bearing:deg, distance:nm, cpa:nm?, tcpa:s?, age:s`。
- 用 `set_config(time_unit="min", bearing_ref="T", digits=2)` 配置显示。
- `source_selected(track_id: str, source: str)`。点击或用左右键在同一目标的来源间切换，Esc 返回。新目标未带预测时立即清除旧预测区。

`sources` 接受可用来源序列。左右键发送当前目标和请求的来源，宿主负责回填。`tcpa` 为秒，负值表示已过最近点，零和缺测单独显示。

#### SixPack · 经典六联表（B01）

让读者用固定表位扫读飞行状态，并在同一时刻核对姿态、速度和转弯。

- 使用 `set_frame(FlightFrame)` 发布 `airspeed:A01, attitude:A02, baro_altitude:A03, turn:A04, heading:A05, climb:A06`。
- 用 `set_config(show_labels=True, zoomable=True)` 配置显示。
- `focus_changed(instrument: str)`。默认只读。按方向键移动表位焦点，回车放大当前表，按 Esc 返回原位。放大前后共用时间戳。

`instrument(key)` 访问固定子表，`focused_instrument()` 与 `set_focus_instrument(key)` 查询和移动焦点。使用方向键选择，回车放大或还原，Esc 返回。单路失效保留该表位。

#### ConningDisplay · 操船综合显示（B03）

同时比较船首向、实际航迹和保持目标，结合双航速、转向率、舵角与水深观察船体响应。

- 使用 `set_frame(VesselFrame)` 发布 `heading:M01, speed:M02, turn:M03, rudder:M04, depth:M05, steering:M06`。
- 用 `set_config(orientation="heading_up", show_order=True)` 配置显示。
- `focus_changed(instrument: str)`。只读。点选罗盘标记或按左右键轮换查看方向来源，焦点随标记移动。点击模式栏只查看控制来源。

`heading_up` 为艏向上，`north_up` 为北向上。`show_order` 可单独隐藏舵令。左右键检查船首或航迹来源。`instrument("speed")` 和 `instrument("heading")` 允许检查各自独立的输入时效。

#### PrimaryFlightDisplay · 基础主飞行显示 PFD（B02）

将姿态、空速、高度、升降率和方向合在一个视野内，便于对照同一帧的变化。

- 使用 `set_frame(FlightFrame)` 发布 `airspeed:A01, attitude:A02, baro_altitude:A03, turn:A04, heading:A05, climb:A06`。
- 用 `set_config(show_slip=True, heading_span=100, show_pressure=True)` 配置显示。
- `focus_changed(instrument: str)`。只读。聚焦带尺可查看原始读数和质量。切换到六联表时保留回放位置，不允许拖动指针修改目标。

与 `SixPack` 共用同一 `FlightFrame`。`show_slip` 控制侧滑球，`heading_span` 控制底部可视角度，`show_pressure` 切换气压显示。点击表位或按方向键后回车可查看相应原始通道。

#### HSI · 水平态势 HSI（A07）

从航向、航道线和偏差杆之间的相对位置看清导航源给出的偏离量。

- 使用 `set_data(DataMap)` 发布 `heading:deg, course:deg, source:str, deviation:float, full:float, unit:str, flag:str, reference:str`。
- 用 `set_config(dot_count=2, show_course_tail=True)` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。只读。聚焦航道或悬停偏差杆时展开满偏量、单位及导航源。切回简图保留当前数据源。

deviation_fraction() 返回有符号的满偏比例。导航源、偏差、满偏量或方向基准不可信时不绘制活动杆。悬停偏差杆或使用 Tab 聚焦后会显示量程。

#### FlightDirector · 飞行指引 FD（A08）

在实测姿态上辨认飞行指引的俯仰与滚转指令，明确两轴修正方向。

- 使用 `set_data(DataMap)` 发布 `pitch_cmd:deg, roll_cmd:deg, pitch:deg, roll:deg, active:bool, mode:str`。
- 用 `set_config(style="crossbars", pitch_gain=4, roll_gain=2)` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。只读图层，指针事件传给下层姿态仪。外部取消指引时撤去双杆，保留姿态读数和停用标记。

可挂到 Attitude 和 PrimaryFlightDisplay。每度增益使用逻辑像素，style 可选 crossbars 或 vbar。command_offsets() 在两轴和宿主均有效时返回 (横移, 纵移)。

#### FlightModeAnnunciator · 飞行模式栏 FMA（A09）

逐轴区分正在引导飞机的模式和等待截获的模式，核对自动驾驶接通状态。

- 使用 `set_data(DataMap)` 发布 `thrust:str, lateral:str, vertical:str, ap:str, lat_arm:str?, vert_arm:str?, thrust_arm:str?`。
- 用 `set_config(highlight_ms=2500, show_armed=True)` 配置显示。
- `mode_changed(axis: str, old: str, new: str)`。只读。外部模式切换时短暂框选变化的单元格，减少动态效果时保留静态边框。聚焦可读全称。

只有可信生效模式之间的切换发出 mode_changed。set_reduced_motion(True) 会将框选保留到下一次变化。使用 set_texts({"mode.HDG": "航向保持"}) 可替换模式名称。

#### EngineCluster · 发动机表组（A10）

并排比较多台发动机在相同阶段的转速、排气温度和滑油压力。

- 使用 `set_frame(PanelFrame)` 发布 `ids:str[], n1:pct[], egt:celsius[], oil:psi[], phase:str`。
- 用 `set_config(limits={"n1": (0, 100)}, columns=2, max_pct=110)` 配置显示。
- `selection_changed(engine_id: str)`。点击发动机编号或用左右键选列。框线跟随选择，回车显示该台的限制区间与传感器状态。

每台设备用唯一编号定位。selected_id() 查询当前选择，set_selected_id(key) 按编号切换。限制区间由宿主提供。数组缺项请在对应位置传入 None 或 Reading，后续通道不会前移。

#### Wind · 风向风速（M07）

同时读出风从何处吹来、风速大小，以及读数所依据的风型和参照系。

- 使用 `set_data(DataMap)` 发布 `winds:{kind:str, speed:kt, from_angle:deg, angle_ref:str, speed_ref:str}[]`。
- 用 `set_config(kind="true", digits=1)` 配置显示。
- `wind_kind_changed(kind: str)`。点击风型或用左右键选择已有的真风、视风通道。未接入的选项禁用并解释缺少的来源。

available_kinds() 只返回已接入且唯一的 true 和 apparent。按回车查看可用性。angle_ref 传入 T、M 或 R，speed_ref 传入 water 或 ground。

#### Current · 流向流速（M08）

从水流去向和速度判断流动方向，核对测量来源及方位所用的北向基准。

- 使用 `set_data(DataMap)` 发布 `set_angle:deg?, drift:kt, reference:str, source:str`。
- 用 `set_config(show_streamlines=True, digits=1)` 配置显示。
- `source_inspected(field: str)`。点击流向读数或按回车查看来源和方位基准。静流时收起方向箭头并保留零速。

点击方向或回车只发出 source_inspected。静流与流速中断分开呈现，不计算风流合成。

#### LegProgress · 航段进度（M09）

核对当前航段的起终点、剩余航程和预计抵达时间，并区分两种方位。

- 使用 `set_data(DataMap)` 发布 `leg_id:str, origin:str, target:str, remaining:nm, eta:datetime?, planned:deg, bearing:deg, ref:str, fraction:float?`。
- 用 `set_config(time_zone="UTC", distance_digits=1)` 配置显示。
- `leg_inspected(leg_id: str)`。点击目标点或按回车预览航段详情。切换预览只改变选中项，活动航段以外部回报为准。

航段连线是示意图。可选 fraction 由宿主提供 0 至 1 的进度，省略则不绘制船位。按回车或点击预览时发出 leg_inspected，航段切换由宿主回填。

#### CrossTrackError · 横向偏距 XTE（M10）

沿计划航行方向看清本船在航线哪一侧，以及横向距离占量程的比例。

- 使用 `set_data(DataMap)` 发布 `distance:nm, side:str, leg_id:str`。
- 用 `set_config(half_span=0.5, unit="NM")` 配置显示。
- `span_changed(half_span: float)`。点击量程或用加减键调整显示范围。超出量程时船标停在边缘并显示实际偏距，航线保持不动。

half_span 和 distance 使用海里。unit 仅改变显示单位，支持 NM、m。side 为 port、starboard 或零偏时的 center。点击加减调整显示范围。

#### PropulsionMonitor · 推进状态总览（M11）

对照各推进器接收的车令、实际转速与旋向，快速找出反馈异常的轴系。

- 使用 `set_frame(PanelFrame)` 发布 `shafts:{id:str, order:str, speed:rpm?, rotation:str, valid:bool}[]`。
- 用 `set_config(rpm_max=150, show_rotation=True)` 配置显示。
- `shaft_selected(shaft_id: str)`。点击桨图或用左右键选择轴系，突出对应车令和反馈。回车查看详情，不改变车钟档位。

rotation 接收 cw 或 ccw。valid=False 仅使本轴反馈失效，车令仍可读。使用 selected_id() 或 set_selected_id(key) 在多个轴系间保持选择。

#### TargetSelector · 目标选择器（C01）

在提交目标前对照实测、当前生效值与编辑草稿，追踪请求是否已经收到回执。

- 使用 `set_data(DataMap)` 发布 `active:float, draft:float, measured:float?, unit:str, reference:str, request_id:str?, state:str, revision:int?, mode:str?, reason:str?`。
- 用 `set_config(minimum=0, maximum=359, step=1, wrap=True, display_span=180)` 配置显示。
- `target_requested(value: float, request_id: str)`。方向键按步长调整草稿，回车仅提交一次意图，Esc 放弃草稿。等待回执时锁定重复提交并显示请求号。

用 edit(value)、cancel_edit() 和 submit() 操作草稿，用 draft()、request_id() 和 edit_state() 查询。set_config(read_only=True) 允许只读检查。宿主回填完整快照和相同请求号，accepted 继续等待，applied 由权威数据给出生效值，rejected、timeout 或 conflict 结束等待。超时不自动重发，迟到和不同会话的回执不写入状态。revision、mode 和 reason 为可选修订、模式和原因。

#### AlertList · 集中告警与确认（C02）

按事件和来源查看告警优先级、出现顺序以及确认和解除进度，保留每次状态变化。

- 使用 `set_data(DataMap)` 发布 `events:{id:str, source:str, level:str, title:str, raised:datetime, ack:datetime?, cleared:datetime?, state:str}[]`。
- 用 `set_config(sort_by="priority", show_cleared=True)` 配置显示。
- `ack_requested(event_id: str)`。上下键选事件，回车展开记录。选中确认按钮后只发出确认意图，收到宿主反馈才更新确认时间。

每个事件使用唯一 id。按 source、raised、ack、cleared 和 state 接收外部结果，event_changed 同步报告记录变化。request_ack() 只发送意图，宿主可以回填确认时间或用 release_ack(key) 释放失败请求。事件从快照移除不代表解除。支持 sort_by 为 priority、time 或 input。

#### GnssStatus · 卫星定位与完整性（C03）

对照卫星几何分布、参与解算数量和精度，判断当前定位方式与外部完整性状态。

- 使用 `set_data(DataMap)` 发布 `fix:str, used:int, accuracy:m?, correction:str, integrity:str, satellites:{id:str, az:deg, el:deg, used:bool}[]?`。
- 用 `set_config(show_sky=True, show_unused=True)` 配置显示。
- `satellite_selected(sat_id: str)`。只读。点选卫星或按方向键循环定位，突出其编号和参与状态。选择只改变详情，不调整接收机。

天顶位于中心，水平仰角位于外圈。satellite_position(key) 返回逻辑像素坐标，未知位置不绘制。用 selected_id()、set_selected_id(key) 核对选中对象。

#### SourceStatus · 数据源与质量（C04）

对照多个通道的来源、最后更新时间与失效原因，定位某项读数停止刷新的环节。

- 使用 `set_data(DataMap)` 发布 `channels:{key:str, device:str, age:s, ttl:s, state:str, reason:str?, previous:str?}[]`。
- 用 `set_config(age_span=6, show_previous=True)` 配置显示。
- `channel_selected(key: str)`。点击一行或按上下键查看来源切换记录，回车展开异常原因。选择仅定位问题，不改变当前数据源。

channel_state(key) 按秒比较 age 和 ttl。静态样本默认停留在快照时刻。实时输入可设 advance_age=True 从单调接收时刻累加。以完整 DataMap 的同一 source、channel、session 和递增 sequence 发布，切换设备后旧序号不延长时效。

#### ReplayTimeline · 多通道回放条（C09）

让多组遥测沿同一时间轴同步回放，定位缺测段和事件，并确认游标时刻与播放速度。

- 使用 `set_data(DataMap)` 发布 `duration:s, cursor:s, rate:float, paused:bool, tracks:str[], gaps:{track:str, start:s, end:s}[], markers:s[]`。
- 用 `set_config(snap_to_events=True, show_gaps=True)` 配置显示。
- `playback_requested(action: str, value: float)`。拖动先预览，松开只发送一次定位请求。左右键逐帧移动，空格请求暂停或继续，最终位置以宿主为准。

宿主响应 `seek` 时使用秒数，`rate` 使用倍速，`previous`、`next`、`play`、`pause` 携带当前游标秒数。可通过 `rates` 指定可选倍速。拖动时 `preview_position()` 仅读取预览，返回 `None` 表示无预览。宿主用完整快照更新，跳转时同步重置各面板时序。

#### AngleOfAttack · 迎角指示器（AoA）（A11）

结合当前襟翼构型和探头标定区间，检查迎角所在区段和剩余刻度。

- 使用 `set_data(DataMap)` 发布 `angle:deg?, ratio:float?, config_id:str, probe:str`。
- 用 `set_config(scale="degrees", calibration_id="FLAP 10", bands=[{"low":0, "high":9, "role":"success"}])` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。只读。悬停分段条或按 Tab 聚焦时显示当前标定单位及各段端点。无标定时读出原始量。

每个分段可有 `name` 和语义色 `role`。`calibration_id` 为空时使用首次有效构型。切换构型不匹配时仅展示原始量，切换至 `scale="ratio"` 时请提供独立的比例分段与 `ratio` 读数。

#### RadioAltimeter · 无线电高度表（RAD ALT）（A12）

读取无线电测高源给出的地表上方高度，确认读数是否落在可测范围内。

- 使用 `set_data(DataMap)` 发布 `height:ft, sensor:str, in_range:bool`。
- 用 `set_config(range_ft=2500, show_ground=True)` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。只读。聚焦时附报测高源、量程及信号状态。超量程后隐藏测距端点，明确显示范围外。

`height` 仅接收离地高度。测距线按量程比例的平方根缩放，以便辨识近地变化。`in_range=False` 或超出量程时不画端点。

#### AirDataVector · 真空速、地速与风矢量（TAS/GS）（A14）

比较相同时间点的真空速、地速和风来向，读出逆风或侧风的影响。

- 使用 `set_frame(PanelFrame)` 发布 `tas:kt, gs:kt, wind_from:deg?, wind_speed:kt, reference:str, heading:deg`。
- 用 `set_config(orientation="north_up", draw_aircraft=True)` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。只读。聚焦风矢量时读出来向、北向基准和风速。无风且方向未定义时撤下方向箭头。

`north_up` 为北向上，`heading_up` 按航向旋转。空心圆是来向，箭头指向去向。`Reading.reference` 与整帧 `reference` 不一致的方向不参与绘制。

#### CourseDeviation · 航道偏差指示器（CDI）（A17）

读取相对选定航道的横向偏差，区分向台、背台和无有效指示。

- 使用 `set_data(DataMap)` 发布 `source:str, course:deg, deviation:float, full:float, unit:str, flag:str`。
- 用 `set_config(dots_each_side=5, show_flag=True)` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。只读。悬停偏差针或按 Tab 聚焦时展开每点偏差及当前单位。越界时在对应侧保留箭头。

`deviation_fraction()` 返回有符号满偏比例。超出刻度时保留实际数值。`flag` 为 `OFF` 或 `INVALID`、来源缺失、单位冲突或非正满偏量时隐藏针。

#### ApproachDeviation · 进近双轴偏差（LOC/GS、GP）（A18）

检查进近时的横向和垂直引导偏差，识别当前可用的轴与引导源。

- 使用 `set_data(DataMap)` 发布 `lat_source:str, vert_source:str, lat_dots:float?, vert_dots:float?, full_dots:float`。
- 用 `set_config(step_dots=0.5, positive="right_up")` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。只读图层。鼠标穿透到主显示，键盘由宿主逐轴读出偏差点数。失效的轴单独显示叉号。

用 `PrimaryFlightDisplay.add_layer(ApproachDeviation())` 取得句柄。`axis_fractions()` 返回右、上为正的比例。`positive` 可取 `right_up`、`right_down`、`left_up`、`left_down`。Page Up 和 Page Down 分别检查横向、垂直引导，Esc 回到双轴。

#### DmeReadout · 测距仪（DME）（A20）

确认测距台的身份与斜距保持状态，并读取相对台站的接近率。

- 使用 `set_data(DataMap)` 发布 `station:str, slant:nm, closing:kt, hold:bool, source:str`。
- 用 `set_config(distance_digits=1, show_closing=True)` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。只读。聚焦保持徽标时显示实际测距来源，识别码失效时不沿用上一台站的名称。

虚线只表示当前测距链路，不代表水平距离。切换选台时请传入实际保持的测距源。台站识别码缺失时撤下连线，独立标量仍保留自己的质量。

#### ApproachMinimums · 进近最低标准标记（DA/DH/MDA）（A21）

在高度尺旁标出适用的最低标准和基准，并区分设定标记与已到达事件。

- 使用 `set_data(DataMap)` 发布 `kind:str, minimum:ft, source:str, current:ft, reached:bool`。
- 用 `set_config(tick_ft=100, edge_marker=True)` 配置显示。
- `minimum_state_changed(reached: bool)`。只读图层。聚焦宿主高度带时并读标准与事件状态。仅在上游报告到达时点亮到达标识。

`PrimaryFlightDisplay.add_layer(ApproachMinimums())` 绑定一条独立基准的标尺，与气压高度窗分列。到达状态以 `reached` 为准，不推算阈值。`minimum_state()` 在事件缺失或来源不符时返回 `None`。为 `reached` 指定 `Reading.reference` 时须与 `source` 一致。

#### ComTuner · 通信电台调谐（COM）（A23）

区分通信电台正在使用的信道和待用信道，辨认收听与发话状态。

- 使用 `set_data(DataMap)` 发布 `radio:str, active:str, standby:str, spacing:khz, activity:str`。
- 用 `set_config(channel_plan=["118.000","118.025","123.450"], show_swap=True)` 配置显示。
- `swap_requested(radio: str, standby: str)`。点击待用信道或用方向键预览。回车仅提交模拟交换意图，显示待确认。按 Esc 撤销编辑。

信道列表须由调用方按顺序提供，缺少可用列表时只读。左右键或点击待用栏两侧循环预览。`swap_requested` 回调可用 `request_id()` 取得本次编号，再调用 `resolve_request(编号, "accepted")` 或 `resolve_request(编号, "applied", 完整快照)`。拒绝、超时和冲突使用 `rejected`、`timeout`、`conflict`，迟到回执返回 `False`。`read_only=True` 可关闭编辑。

#### NavTuner · 导航电台调谐（NAV）（A24）

核对导航接收机主备频率、收到的台站识别码和当前信号状态。

- 使用 `set_data(DataMap)` 发布 `receiver:str, active:mhz, standby:mhz, ident:str?, status:str`。
- 用 `set_config(step_khz=50, decimals=2)` 配置显示。
- `tune_requested(receiver: str, frequency: float)`。点备频或用方向键逐档预览，回车发出模拟调谐请求。未获确认时，主用频率和台标均保持原样。

可用 `range_mhz` 限定可预览范围。`station_ident()` 仅在 `status="IDENT"` 且存在新台标时有效。调谐完成用 `resolve_request(request_id, "applied", 完整快照)` 回报，尚未识别时将 `ident` 置空。调谐意图不改变主用频率。

#### TransponderPanel · 应答机与识别状态（XPDR）（A26）

检查应答机四位代码、工作模式和报告高度，识别临时识别指示状态。

- 使用 `set_frame(PanelFrame)` 发布 `code:str, mode:str, ident:bool, reported:ft?`。
- 用 `set_config(show_reported=True, allow_preview=True)` 配置显示。
- `code_requested(code: str)`。点数位或用左右键定位，输入零至七。回车只发出模拟代码请求，按 Esc 恢复最近的确认值。

代码必须是四位八进制字符串。点击数字窗后可点下方数字，或用左右键选位、上下键循环。`allow_preview=False` 禁止编辑。`code_requested` 仅报告意图，匹配 `request_id()` 的 `resolve_request` 生效回执必须包含同模式完整帧。

#### AutoflightSelector · 自动飞行目标选择器（MCP/FCU）（A27）

在同一面板核对自动飞行各轴的实测量、已接受目标和编辑中的新数值。

- 使用 `set_frame(PanelFrame)` 发布 `ias:kt, heading:deg, alt:ft, vs:ft_min, sel_ias:kt?, sel_mach:float?, sel_hdg:deg, sel_alt:ft, sel_vs:ft_min`。
- 用 `set_config(alt_step_ft=100, heading_step=1, vs_step=100)` 配置显示。
- `target_requested(axis: str, value: float)`。点击目标或用方向键修改草稿。回车发出模拟选择事件，等待宿主回报，拒绝或取消时还原。

左右键选轴，上下键预览，回车只发送 `sel_ias`、`sel_mach`、`sel_hdg`、`sel_alt` 或 `sel_vs` 对应意图。`speed_mode` 为 `auto`、`ias` 或 `mach`。速度基准变化会撤销旧意图。确认生效须调用 `resolve_request(编号, "applied", 完整帧)`，由宿主负责实际限制。

#### FlightLegProgress · 活动航段与航路进度（FPL）（A29）

核对活动航段的起止航路点、目标航迹、未飞距离和预计到达日期。

- 使用 `set_data(DataMap)` 发布 `start:str, end:str, track:deg, remaining:nm, total:nm, eta:datetime, reference:str`。
- 用 `set_config(time_zone="UTC", show_progress=True)` 配置显示。
- `details_changed(expanded: bool)`。点击终点或聚焦后按回车展开完整到达日期和时区。按 Esc 收起详情，航段选择保持不变。

跨日差按 `eta` 的 `Reading.sampled_at` 或整帧采集时刻计算，不借用系统当前时间。`time_zone` 可为 `UTC`、`local`、固定偏移如 `UTC+08:00` 或本机可用的 IANA 时区名。

#### FlightTrim · 三轴配平指示（TRIM）（A30）

按机型给出的中立点读取俯仰、横滚与偏航配平位置和偏移方向。

- 使用 `set_data(DataMap)` 发布 `pitch:pct, roll:pct, yaw:pct, neutral:pct[]`。
- 用 `set_config(axis_order=("pitch","roll","yaw"), span=100)` 配置显示。
- `selection_changed(axis: str)`。只读。用上下键聚焦各轴，突出该轴的中立点及读数。悬停显示端点名称和量程，不可拖动调节。

`neutral` 固定按俯仰、横滚、偏航索引。`axis_order` 仅改变布局。端点名称可用 `set_texts(pitch_low=..., pitch_high=..., roll_low=..., yaw_high=...)` 替换。键盘与悬停只改变检查轴。

#### TurbineSpeed · 涡轮转子转速（N1/N2/Ng）（A31）

按发动机和转子类型比较每根轴的转速百分比，识别各自的限值位置。

- 使用 `set_data(DataMap)` 发布 `engine:str, rotors:str[], speeds:pct[], limits:pct[], refs:rpm[]`。
- 用 `set_config(max_pct=110, decimals=1)` 配置显示。
- `details_changed(rotor: str, expanded: bool)`。只读。悬停限值或键盘聚焦转子时展开对应轴的参考转速与限制。重复选择可收起详情。

`rotors` 必须是本台发动机内的唯一编号，百分比、限制和转速基准按原下标配对。方向键切换转子，回车或重复点选可收起参考转速。只有表弧受量程约束，读数保留原值。

#### TurbineTemperature · 涡轮温度（EGT/ITT/TGT）（A32）

查看选定发动机的测温位置、实时温度和当前运行阶段对应的允许上限。

- 使用 `set_data(DataMap)` 发布 `engine:str, probe:str, temperature:celsius, phase:str, limit:celsius?`。
- 用 `set_config(max_c=1000, step_c=100)` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。只读。聚焦限制线时显示对应运行阶段和测点。更换测点后重新载入适用量程及限制标记。

`probe_ranges` 按测点名提供 `(上限, 步长)`。阶段切换时同步发布适用 `limit`，留空即撤下原限制区。读数超量程时只截断指针。

#### EngineOil · 滑油压力与温度（OIL）（A36）

从同一发动机的两条尺度读取滑油压力和温度，核对各自的工作区间。

- 使用 `set_frame(PanelFrame)` 发布 `engine:str, pressure:psi, temperature:celsius`。
- 用 `set_config(pressure_unit="psi", oil_bands={"pressure": (38, 82), "temperature": (56, 112)})` 配置显示。
- `pressure_unit_changed(unit: str)`。点击压力单位或按空格切换压力显示。温度通道不受影响，聚焦任一刻度可查看工作区间。

`pressure_range`、`temperature_range` 与工作区间均按输入单位设置。按空格或单击压力读数切换 psi 与 kPa。温度及原输入保持原单位。未传工作区间时不会显示正常范围。

#### FuelConsumption · 耗油率与累计耗油（FF）（A37）

对比各发动机当前耗油率与同一计量起点以来的累计用油量。

- 使用 `set_data(DataMap)` 发布 `ids:str[], flow:float[], used:float[], unit:str, elapsed:s, density_kg_l:float?`。
- 用 `set_config(flow_max=1200, show_total=True)` 配置显示。
- `selection_changed(engine_id: str)`。点发动机编号或按上下键选行，突出该台的流量与累计耗量。按 Esc 回到全机汇总，计量不中断。

`unit` 表示质量 `kg` 或体积 `L`，瞬时流量使用每小时值。`display_unit` 默认 `source`。只有提供有效的 `density_kg_l` 才能跨量纲显示。`flow_max` 使用显示单位。Esc 返回合计，信号携带空字符串。

#### AircraftFuelSystem · 燃油分布与供油路径（FUEL）（A38）

结合各油箱余量、可用燃油、泵和阀门反馈，检查当前供油路径。

- 使用 `set_frame(PanelFrame)` 发布 `ids:str[], fuel:kg[], usable:kg[], pumps:bool[], crossfeed:str, flow:bool[]`。
- 用 `set_config(tank_capacity=(1600,1600), layout="twin")` 配置显示。
- `selection_changed(node_id: str)`。点击油箱或方向键聚焦节点，高亮相连管线并展开可用量。泵和阀符号只提供状态详情。

可用按编号的映射或按输入顺序的序列提供 `tank_capacity`。`flow` 是实际供油反馈，不从泵或阀位推导。`layout="list"` 强制状态列表。存在重复编号或单箱缺测时总量标为不完整。

#### HighLiftDevices · 襟翼与前缘缝翼（FLAP/SLAT）（A39）

对照手柄挡位和左右翼面行程，区分襟翼与缝翼正在移动或已到位。

- 使用 `set_data(DataMap)` 发布 `handle:str, flaps:deg[], slats:deg[], moving:bool[]`。
- 用 `set_config(sides=("L","R"), unit="deg")` 配置显示。
- `selection_changed(surface: str)`。悬停翼面或按方向键选择位置，显示该侧实际角与运动状态。手柄只读，切换焦点不触发收放。

输入两侧按左、右排列。`moving` 依次为左襟翼、右襟翼、左缝翼、右缝翼，选择键如 `flaps.right`。`unit="pct"` 时传入百分比值，切换单位会清空快照以防将角度误作行程。仅手柄变化不代表翼面已动作。

#### LandingGear · 起落架与舱门（GEAR）（A40）

在机体轮廓上核对各支起落架的锁定状态和舱门位置，找出过渡中的部件。

- 使用 `set_data(DataMap)` 发布 `gear:str[], locks:str[], doors:str[], handle:str`。
- 用 `set_config(layout="tricycle", show_doors=True)` 配置显示。
- `selection_changed(gear_id: str)`。只读。点击支柱或用方向键查看对应锁定反馈及舱门状态。未知或冲突时保留文字提示和编号。

`positions` 约定前、左、右支柱的编号。编号不全时回退列表。`locks` 接受 `DOWN`、`UP`、`TRANSIT`、`CONFLICT`，`doors` 另识别 `OPEN`、`SHUT`、`CLOSED`，未知代码保留原文。`handle` 不参与锁定判断。

#### VoyageLegTable · 航路点与航段表（M12）

逐段核对航路点位置、计划航向和航程，区分正在执行与待审的航线版本。

- 使用 `set_data(DataMap)` 发布 `revision:str, active:str, legs:{id:str, end:point, course:deg, length:nm}[], draft:str?`。
- 用 `set_config(coord_format="dm", course_ref="T")` 配置显示。
- `leg_selected(leg_id: str)`。上下键或点击选择航路点，回车查看坐标和版本差异。浏览其他行时仍标明当前航段。

`coord_format` 可为 `dm` 或 `decimal`，`course_ref` 为同一输入航线的真北 `T` 或磁北 `M`。`set_selected_id` 只浏览，执行版本与活动行来自完整快照。

#### WheelOverIndicator · 转舵线预告（WOL）（M13）

在进入弯道前区分转舵线与航路点，读出距转舵线的距离和剩余时间。

- 使用 `set_data(DataMap)` 发布 `to_line:nm, remaining:s, radius:m, turn:deg, passed:bool, waypoint:str`。
- 用 `set_config(show_tangent=True, unit="NM")` 配置显示。
- `turn_inspected(waypoint: str)`。点击或回车查看本次转向的计划半径和方向。过线后改为已通过，操作不会认可或执行转向。

图形是相对入航方向的示意，不依据半径反算船位。`to_line` 输入海里，可用 `unit="m"` 切换显示；`passed` 由上游提供，已通过时撤下倒计时。

#### AnchorWatchPlot · 锚泊监视与走锚警戒（M15）

查看船位相对已记录锚位的摆动范围，核对最近位置和外部越界状态。

- 使用 `set_data(DataMap)` 发布 `anchor:point, radius:m, track:{pos:point, at:datetime}[], outside:bool?`。
- 用 `set_config(north_up=True, trail_minutes=30)` 配置显示。
- `sample_selected(index: int)`。点击轨迹或用左右键查看历史点，按 Esc 返回最新位置。缩放只改视野，不能拖移锚位。

相对位置按球面等距方位投影显示。`outside` 只接受上游结果。`north_up=False` 时用 `up_deg` 指定顶部方位。滚轮或加减键调整视野。轨迹缺测时只保留同锚位、同源最后有效记录，清空或切换锚位即撤下。

#### DockingVelocity · 船体纵移与艏艉横移速度（M17）

分辨船舶整体的进退方向，以及船艏和船艉是否在向同一侧横移。

- 使用 `set_data(DataMap)` 发布 `surge:cm_s, bow:cm_s?, stern:cm_s?, reference:str`。
- 用 `set_config(positive="ahead_starboard", vector_scale=3)` 配置显示。
- `station_selected(station: str)`。点击测点或用上下键依次聚焦，突出对应箭头及测点名称。各通道只读，切换不影响速度基准。

`positive` 可按设备约定取 `ahead_starboard`、`ahead_port`、`astern_starboard` 或 `astern_port`。零速显示静止，单路缺失撤下该箭头。`vector_scale` 是每 cm/s 的逻辑像素长度。

#### TunnelThruster · 侧推器指令与反馈（M19）

查看各侧推器的指令推力和实际反馈，判断推力方向是否一致以及设备是否可用。

- 使用 `set_data(DataMap)` 发布 `units:{id:str, ordered:pct?, actual:pct?, state:str}[]`。
- 用 `set_config(positive="starboard", show_order=True)` 配置显示。
- `unit_selected(unit_id: str)`。按上下键或点击设备编号查看单机状态，选中行突出显示。推力条只读，拖动不会发送指令。

`positive` 指定正值为 `starboard` 或 `port`，横尺向右恒为右舷。`state` 独立显示。`READY`、`STOPPED`、`FAULT` 有默认本地化文本，其他状态使用外部文案。

#### EngineOrderTelegraph · 主机车钟应答（M22）

核对来自驾驶台的车令与机舱最近一次回令是否一致，并看清各自的发生时刻。

- 使用 `set_data(DataMap)` 发布 `station:str, order:str, ordered_at:datetime, reply:str?, replied_at:datetime?`。
- 用 `set_config(steps=("FULL","HALF","SLOW","STOP","ASTERN"), time_zone="UTC")` 配置显示。
- `entry_inspected(side: str)`。只读。点击车令或回令，或按左右键切换详情，显示控制站与时间。选择档位不会发出应答。

`steps` 为上游定义的有序档位，可用 `set_texts({"step.档位键": "显示名称"})` 本地化。`ordered_at` 与 `replied_at` 各自带时区。新车令到来后若需保留前一回令，应同时给出原回令和原时刻，不能用当前系统时间替代。

#### MarineEngineVitals · 主机温压监视（M26）

快速比较同一台主机的滑油压力、油温与冷却液温度，识别接近限值的项目。

- 使用 `set_frame(PanelFrame)` 发布 `engine_id:str, channels:{name:str, value:float?, unit:str, low:float, high:float}[]`。
- 用 `set_config(show_bounds=True, show_units=True)` 配置显示。
- `channel_selected(name: str)`。点击或用上下键逐行查看上下限与测量来源，选中行高亮。切换主机后旧机组详情自动收起。

`name` 在当前机组内唯一，`value` 可用 `Reading` 提供来源。`low` 和 `high` 是各通道在同一输入单位下的工作区间，越界保留原值。换机后重新定位，原详情收起。

#### TankLevelBank · 舱柜液位与容量（M29）

按油、水等介质分别核对每个舱柜的液位、实际容积和可用容量。

- 使用 `set_data(DataMap)` 发布 `tanks:{id:str, fluid:str, level:m?, volume:m3?, capacity:m3, source:str}[]`。
- 用 `set_config(group_by="fluid", show_level=True)` 配置显示。
- `tank_selected(tank_id: str)`。点击舱号或用左右键选择舱柜，详情列出标定容量与来源。只有液位的舱柜隐藏容积填充。

按 fluid 或 source 排序。汇总始终按介质独立计算，缺少实测容积、标定无效或重复舱号时不显示该组总数。

#### MarineInclinometer · 电子倾斜仪与横摇周期（M32）

查看当前船体向哪一舷倾斜，比较观测窗内两侧最大横摇幅度和横摇周期。

- 使用 `set_data(DataMap)` 发布 `heel:deg, port_peak:deg, starboard_peak:deg, period:s?, window:s`。
- 用 `set_config(positive="starboard", span=30)` 配置显示。
- `peak_selected(side: str)`。点击峰值或用左右键选择舷侧，显示观测时段和对应峰值。切换焦点不会清除峰值或重置零点。

正向可取 starboard 或 port。两个峰值始终输入无符号幅值。指针达到弧尺端点时保留原始数值并以箭头提示超量程。

#### SailingVmg · 有效航速（VMG）（M36）

查看航速投影到风轴或目标方向后的有效分量，判断是在接近还是远离目标。

- 使用 `set_data(DataMap)` 发布 `modes:{kind:str, vmg:kt, speed:kt, delta:deg, target:str, source:str}[]`。
- 用 `set_config(kind="waypoint", show_projection=True)` 配置显示。
- `vmg_mode_changed(kind: str)`。点击模式或用左右键选择向风与向标视图。缺失相应目标时禁用该选项，切换不改变导航目标。

kind 支持 waypoint 和 wind，船速矢量相对所选目标轴顺时针为正。输入投影与船速和角差显著不符时保留读数并提示，取消投影图形。

#### HeadingSourceMonitor · 多罗经航向比对（M46）

查看主用和备用罗经的航向读数，判断哪些来源能够对齐比较以及相差多少。

- 使用 `set_data(DataMap)` 发布 `primary:str, sources:{id:str, heading:deg?, ref:str, at:datetime, quality:str}[]`。
- 用 `set_config(span=5, max_skew_ms=500)` 配置显示。
- `source_inspected(source_id: str)`。点击或用上下键选择来源查看采样时刻和质量。更换查看行不会切换主用罗经，不可比时列明原因。

采样时刻必须带时区。max_skew_ms 为含端点的最大时间差，quality 使用 valid、suspect、stale、invalid 或 missing。检查选中行只发出 source_inspected。

#### VerticalProfile · 垂直剖面 VSD（R09）

沿活动航路或当前航迹查看前方地形、飞机高度与航路点约束在垂直方向上的关系。

- 使用 `set_data(DataMap)` 发布 `distance:nm[], terrain:ft?[], path:ft[], own_alt:ft, constraints:{at:nm, alt:ft}[], datum:str, basis:str`。
- 用 `set_config(range_nm=40, show_path=True)` 配置显示。
- `station_selected(distance_nm: float)`。拖动或左右键平移剖面游标，联动航图中的对应点。切换航路和航迹时重置距离起点。

station_selected 可交给宿主同步地图光标，切换 basis 或 datum 会复位至首个可信站位。各高度的 Reading.reference 如不为空，必须与 datum 一致。

#### ResolutionAdvisoryLayer · 避撞决断咨询 RA（R07）

将外部避撞系统给出的决断咨询投到垂直速度刻度，核对当前状态与数据时效。

- 使用 `set_data(DataMap)` 发布 `state:str, restricted:ft_min[][], indicated:ft_min[][], expires:datetime`。
- 用 `set_config(show_expiry=True, hatch_restricted=True)` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。只读。聚焦咨询标记可核对来源及剩余有效期。无指令时隐藏叠层，底表仍独立刷新。

通过 VerticalSpeed 或 PrimaryFlightDisplay 的 add_layer 挂载。仅 RA 与 SIM 显示，须同时提供两个区间数组，无区间的一组传空数组。按 F2 或点状态标记查看范围、来源和剩余秒数。可注入 utc_now 用于回放。

#### 外部图源的请求与释放

通过 `set_provider(provider)` 注入界面线程的 QObject。该对象实现 `request(state, revision)` 与 `cancel(revision)`，并定义 `ready = Signal(int, object, object)`。服务可在后台准备画面，通过信号返回本次请求号、`QImage` 和对应配准参数。实际图纸、数据库、网络访问、业务权限及版本管理均由应用提供。

- `set_view_state(payload)` 接受完整快照，`view_state()` 读取宿主输入。图源收到的请求额外提供 `size`、`dpr`、`theme` 与图面配准信息。每张图使用 `round(width*dpr)` 和 `round(height*dpr)` 物理像素并设置相应的 `setDevicePixelRatio(dpr)`。图源在发出信号后不得继续修改仍在跨线程排队的图像。
- 地图图源默认每次重新请求。仅当内容、许可和覆盖范围均独立于实时读数时，图源可声明类属性 `static_map = True`。同一来源、通道、会话下，视口复用一张校验通过的图面或继续等待同一请求。底图标识、中心、尺寸、DPR、主题、采样时刻、投影、基准、周期、米每像素、方位、定向方式、比例尺、修订号或机场变化均会重新请求。位置、航线、天气等叠层仍按最新读数绘制。图源本身发生变化时须调用 `refresh_surface()`，或更新图面标识。动态、授权可变或自行绘制实时叠层的图源应保留默认行为。
- 请求号由视口分配，与设备的数据版本分离。图源必须原样传回。仅当前服务在途请求的首份结果可以更新画面，取消失败或服务切换后迟到的响应将被丢弃。`request_timeout_ms` 从调用图源的 `request()` 开始按单调时钟计时。即使回放暂停或界面线程繁忙，超时后送达视口的结果仍会被丢弃。
- `surface_status()` 查询状态，`refresh_surface()` 重试。未接入、等待、未覆盖、未授权、版本或投影不符分别显示。窗口隐藏或页面休眠时撤图，重新显示只请求最新快照，`set_provider(None)` 解绑。
- Demo 仅使用[旧金山湾公开资料的局部轮廓](../THIRD-PARTY.md#6-demo-地理数据)说明接入流程。示例图面没有导航用途。实际应用须传入自己的合法图源。

#### MapTransform · 外部图面配准

`MapTransform.from_request(state)` 从视口的请求中提取图面标识、中心、逻辑尺寸、每逻辑像素米数、顺时针朝向、投影、基准、周期及带时区采样时刻。图源可用关键字补充实际的 `status`、`cycle`、`sampled_at` 与 `features`。`revision` 是可选的视野版本，海图必须与请求载荷一致。只传入与成图时相符的参数。

- `to_pixel((lat, lon))` 返回相对图面左上角的 `QPointF`，`to_geo(point)` 反查纬经度。地理基准为 WGS84，跨日期变更线取近侧。中心纬度须在南北纬 89.99 度以内。
- `Equirectangular` 采用中心纬度为标准纬线的等距圆柱，`Mercator` 采用按中心纬度归一化的球面墨卡托，半径 6378137 米。仅供本地显示和拾取。其他投影、无效坐标及极点返回空，外部服务须先将数据投影到支持的图面。
- 图片物理分辨率由请求中的 `dpr` 和逻辑像素尺寸共同决定。手册与离线示例中的底图由示例程序单独生成。

#### AviationMapView · 航空移动地图（R24）

在航空移动地图上核对本机位置、活动航段、目标点和数据库周期，作为导航显示的底图。

- 使用 `set_view_state(ViewState)` 发布 `surface_id:str, own:point?, track:deg?, heading:deg?, flight_plan:point[], active_leg:int, cycle:str, fix:str`。
- 用 `set_config(orientation="track", range_nm=40)` 配置显示。
- `leg_selected(index: int)`。鼠标或方向键平移，Home 回到本机。切换北向上与航迹向上时保留选中对象和当前范围。

以 set_provider 注入外部图源。北向、航向、航迹向上分别按 N、H、T，Home 恢复跟随。加减键缩放，PageUp、PageDown 或点击检查航段。active_leg 和 leg_selected 按航段起点从 0 编号，画面编号从 1 开始。方向需真北基准，定位推算用 DR。partial 状态须提供 coverage 纬经度多边形，未覆盖处停用拾取。

#### TerrainAwareness · 地形与障碍物（R08）

对照本机位置与周边地形相对高差，核实图幅覆盖及地形告警系统状态。

- 使用 `set_data(DataMap)` 发布 `bounds:point[], relative_height:ft[][], covered:bool[][], obstacles:point[], taws:str`。
- 用 `set_config(palette="terrain", show_obstacles=True)` 配置显示。
- `cell_selected(row: int, column: int)`。点击或方向键定位地形采样点，回车读取高差与来源。隐藏地形图层仍保留独立告警状态。

在 `AviationMapView` 上调用 `add_layer(TerrainAwareness())`。调用方提供 WGS84 纬经矩形的两个对角或四角、从北到南及从西到东排列的相对高差（英尺）和同形布尔掩码。`levels_ft` 为三个递增分界，`selected_cell()` 的行列从 0 起。只在等距圆柱投影和时间对齐时落图。设备状态 `taws` 独立于着色，不从高差推断告警。Demo 采用旧金山湾局部公开高程和模拟缺测区，来源见 `THIRD-PARTY.md`，不可用于导航。

#### DatalinkWeatherLayer · 数据链天气图层（R10）

查看经数据链分发的天气产品，辨别产品产生时间、覆盖范围与本机雷达扫描的区别。

- 使用 `set_data(DataMap)` 发布 `product:str, issued_at:datetime, valid_until:datetime, bounds:point[], bins:int[][], covered:bool[][]`。
- 用 `set_config(show_age=True, opacity=0.8)` 配置显示。
- `product_selected(product: str, issued_at: str)`。点击时间标签或用左右键切换已缓存时次，回车查看生成时刻。切换时保持地图中心。

在 `AviationMapView` 中绑定 `DatalinkWeatherLayer(utc_now=...)`。将带时区的生成时间、有效截止、WGS84 纬经矩形、由北到南和从西到东排列的整型网格以及同形覆盖掩码作为完整快照提交。0 透明，1 至 4 依次着色，更高等级沿用第 4 级，负值缺测。`product_times()` 最多保留同一来源、会话及产品的八个 UTC 时次，`selected_time()` 返回正在查看的时间。`data()` 仍是最近接收的数据。过期、时间超前和失配的产品不叠图。可注入回放时钟并在跳转后调用宿主的 `refresh_data()`。

宿主用 `layer.set_selected_time(layer.product_times()[0])` 回看首个缓存时次，调用前先检查列表非空。传入 `None` 恢复跟踪最新产品。缺少时区或时次已被淘汰时抛出 `ValueError`，保留当前选择。程序切换不发出 `product_selected`，不改变接收序号和地图中心。

#### NauticalChartView · 电子海图视口（R14）

承载海图引擎的视图，将本船、活动航线和外部标绘对象放在统一地理参考下。

- 使用 `set_view_state(ViewState)` 发布 `surface_id:str, center:point, scale:int, projection:str, revision:int, own:point?, heading:deg?, track:deg?, route:point[]?`。
- 用 `set_config(orientation="north", follow=True)` 配置显示。
- `viewport_changed(revision: int, center: tuple, scale: int)`。拖动或方向键平移，加减键缩放，Home 恢复跟船。缩放结束再请求新视口，过期响应按版本丢弃。

用 `set_provider(provider)` 连接外部图源，详见 `MapTransform`。`scale` 是比例尺分母，每逻辑像素按 `pixel_mm` 毫米换算，默认 0.28。真北、真艏向、真航迹对应 `north`、`heading`、`track`。`follow` 为初始跟船偏好，手动平移后 `is_following()` 变为假。`view_scale()`、`viewport_revision()` 和 `center_position()` 为当前视野。图源返回的 `MapTransform.revision` 应与请求快照的 `revision` 一致。它和 `ready` 的服务请求号各自校验，鼠标滚轮停下 110 毫秒后才请求新图。航线为 WGS84 坐标序列，缺口不连接。演示轮廓只作示意，真实海图、航线、图源许可及叠加数据由外部提供。

#### ChartCoverage · 海图覆盖与版本（R15）

对照当前视口与可用海图的编绘比例尺、版本、更新日期和覆盖范围。

- 使用 `set_data(DataMap)` 发布 `cell_id:str, edition:str, updated:datetime, compiled_scale:int, view_scale:int, coverage:str, cells:str[][]?`。
- 用 `set_config(show_revision=True, warn_overscale=True)` 配置显示。
- `cell_selected(cell_id: str)`。点击图幅行或按回车查看图源和更新记录。切换图幅时保持视口中心，等待引擎返回。

传入当前图幅的版次和带时区的更新时间。可选 `cells` 为按视口从上到下、从左到右排列的等大分区编号矩阵，空字符串为缺图。可用 `full`、`partial`、`uncovered`、`removed`、`waiting`、`stale`、`no_license` 表示覆盖状态。图幅切换只发信号，外部保持视口并在加载完成后回填。`is_overscale()` 对比两档有效分母，隐藏提示不影响查询。

#### TargetTrailLayer · 尾迹与历史位置（R17）

区分雷达回波余迹、历史目标点与当前目标，核对各自使用的时间窗和参考系。

- 使用 `set_data(DataMap)` 发布 `track_id:str, mode:str, path_type:str, points:point[], age:s[], origin:point`。
- 用 `set_config(window_s=360, interval_s=60)` 配置显示。
- `history_selected(track_id: str, age_s: int)`。方向键在历史点间移动，空格暂停局部查看。切换参考时重建路径，避免形成跨段假轨迹。

在 `MarineRadar` 上挂载 `TargetTrailLayer()`。每次按同一索引提供全部 WGS84 位置和非负秒龄。`mode` 为 `true` 或 `relative`，相对运动按宿主提供的参考原点对齐。`path_type` 为 `target` 或 `echo`。间隔从最新有效点起算，重复秒龄或缺失点不绘制。`selected_age()` 返回所选秒龄，信号给出四舍五入后的整数秒。`set_frozen(True)` 冻结一份路径，切源、切换参考或原点跳变超过 `jump_nm` 后解除。组件不跟踪目标，不拼接跨批数据。

#### RadarStatusBar · 雷达状态与参数栏（R20）

把雷达设备的模式和参数回读集中显示，区分画面缩放与设备采集量程。

- 使用 `set_data(DataMap)` 发布 `device:str, mode:str, range:nm, gain:str, tilt:deg?, sea:pct?, rain:pct?, revision:int`。
- 用 `set_config(profile="marine", editable=False)` 配置显示。
- `setting_requested(key: str, value: object, revision: int)`。默认只读。授权后 Tab 选参数，方向键改草稿，回车提交一次请求，Esc 取消。回读前保持原值。

`marine` 显示海雨杂波，`airborne` 显示倾角。通过 `ranges_nm`、`gain_modes`、`tilt_range`、`tilt_step` 和 `clutter_step` 配置选项。开启 `editable=True` 才能编辑。提交后读取 `request_id()`，再用 `resolve_request(id, state, payload)` 回填。生效需同源、同设备与模式、版本递增，且字段与草稿一致。宿主负责权限与实际应用，视口缩放不触发设备请求。

#### EchoSounder · 时深回波图（R21）

强度矩阵可在真实窗口使用由 Qt 选择设备的 QRhiWidget。时刻、深度与缺测索引在软件和设备路径上共用，锐利度跟随窗口所在屏幕。仅传单值水深时仍绘制趋势线。设备不支持时保留原数据和标注并转为软件绘制。启动前可设 `UIKIT_INSTRUMENT_BACKEND=raster` 核对软件画面。

按采样时间查看水下回波随深度的分布，辨别底部回波、悬浮反射和数据中断。

- 使用 `set_echo_frame(EchoFrame)` 发布 `sensor:str, at:datetime[], depth:m[], strength:int[][], valid:bool[], datum:str`。
- 用 `set_config(window_s=60, auto_range=True)` 配置显示。
- `column_selected(index: int, depth_m: float)`。空格冻结本地历史窗，用鼠标或左右键查列。恢复实时视图时跳到最新样本并保留断流缺口。

`at` 为严格递增的带时区时间，`valid` 按时间列，`depth` 为每行的递增米数。`strength` 行为深度、列为时次，0 至 4 对应强度等级，负值缺测。只传单值水深时，省略强度或传空数组，并按时次给 `depth`。`cadence_s` 为预期采样间隔，0 采用相邻时差的中位数，缺口不补值。关闭 `auto_range` 时用 `range_m` 指定纵轴。`set_frozen()` 只冻结显示，`echo_frame()` 保持最新输入。`selected_sample()` 返回原始列号和查看的深度，未覆盖时为空。

#### NavigationDisplay · 导航显示 ND（B04）

在自机周围核对当前航段、下一航点、航向和量程，识别气象与交通叠加信息。

- 使用 `set_frame(PanelFrame)` 发布 `map_data:R24, leg:A29, heading:A05, radar:R01?, traffic:R06?, waypoint_ids:str[]?`。
- 用 `set_config(orientation="heading_up", range_nm=40, show_traffic=True)` 配置显示。
- `waypoint_selected(key: str)`。滚轮改量程，方向键选航点，回车展开详情。切换朝向仅改变当前视图，航段激活状态由宿主提供。

`set_provider()` 注入与 R24 兼容的外部图源。真航向来自 A05，R01 水平扇面和 R06 方位均相对机头。`show_weather`、`show_traffic` 独立控制叠加，错时阈值用 `max_skew_ms` 配置。`waypoint_ids` 与航点一一对应，应非空且唯一，省略时从 01 编号。`selected_waypoint()` 仅代表查看状态。`instrument(key)` 可为子表配置文字。

#### EngineAlertDisplay · 发动机与机组告警显示（B08）

按发动机编号比较推力相关转速和温度，结合运行阶段查看外部告警及确认情况。

- 使用 `set_frame(PanelFrame)` 发布 `engines:A10, phase:str, alerts:C02`。
- 用 `set_config(engine_count=2, primary="N1", secondary="EGT")` 配置显示。
- `alert_selected(event_id: str)`。点选发动机查看各通道限制，按上下键浏览告警。回车只打开对应事件，不更改确认或解除状态。

`engines`、`alerts` 按 A10 和 C02 发布。`primary` 与 `secondary` 从 `N1`、`EGT`、`OIL` 中选两个通道，使用 `ranges` 设置同量程标尺，`limits` 提供各通道的外部限制。`selected_engine()` 与 `selected_alert()` 分别保留当前查看的编号。`alert_selected` 只表示打开事件，不能替代 C02 的确认请求。

#### BridgeDisplay · 综合驾驶台（B10）

把同一目标在雷达、海图和目标卡中的位置联动起来，同时保留本船操纵数据与告警。

- 使用 `set_frame(PanelFrame)` 发布 `conning:B03, radar:R02?, tracks:R03, chart:R14?, selected:str?, alerts:C02`。
- 用 `set_config(layout="split", link_targets=True, show_heading=True)` 配置显示。
- `target_selected(source: str, track_id: str)`。点击目标或用上下键切换，按来源与编号联动高亮。按 Esc 清除选择。两图缺少可靠对应关系时分别显示。

`set_provider()` 只向海图注入外部服务。`selected` 采用 `来源:编号`，`selected_target()` 返回二元组。`target_position(view,source,track_id)` 返回指定子视口中的逻辑像素坐标。缺图、无船位、时间差超过 `max_skew_ms` 或本船位置相差超过 `max_position_delta_m` 时不跨图匹配。`layout` 支持 `split`、`radar` 和 `chart`，窄屏调用 `set_active_view()` 切换，告警与本船摘要保留。

#### FlightControlSurfaces · 飞行操纵面监视（F/CTL）（A41）

检查不同操纵面的指令偏角及实测偏角，识别偏差方向和不可用通道。

- 使用 `set_frame(PanelFrame)` 发布 `ids:str[], ordered:deg[], actual:deg[], available:bool[]`。
- 用 `set_config(layout="fixed_wing", positive="trailing_down")` 配置显示。
- `selection_changed(surface: str)`。点击操纵面或按上下键选行，机形与数据行同步高亮。按回车展开该通道来源，无法拖动翼面。

传入的指令与实测使用同一符号约定。`positive` 取 `trailing_down` 或 `trailing_up`，仅说明上游的正向，不自动反号。默认位置识别 AIL L、AIL R、ELEV、SPL、SPL L 和 SPL R。其他编号可通过 `positions={编号: (x1, y1, x2, y2)}` 指定机形上的线段，坐标原点在图心，向右和向下为正，边界为 ±1。按回车查看指令与实测的通道来源。

#### CabinPressure · 座舱增压表（CAB PRESS）（A42）

同时读取座舱高度、座舱升降率与内外压差，分辨客舱压力变化的方向。

- 使用 `set_frame(PanelFrame)` 发布 `cabin_alt:ft, cabin_rate:ft_min, differential:psi`。
- 用 `set_config(psi_scale=(-1,10), show_rate_arrow=True)` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。只读。聚焦时依次播报座舱高度、升降方向和压力差，按 Tab 离开。零升降率时收起箭头。

`cabin_alt` 仅表示座舱高度。升降率为零或无效时隐藏箭头。压差可为负，零压差保留零位。

#### AircraftHydraulics · 液压回路监视（HYD）（A43）

按液压回路追踪油量、泵源、隔离阀位置与实际压力之间的关系。

- 使用 `set_frame(PanelFrame)` 发布 `circuits:str[], pressure:psi[], fluid:pct[], pump:str[], valve:str[]`。
- 用 `set_config(scale_psi=3500, show_isolation=True)` 配置显示。
- `selection_changed(circuit: str)`。点击回路或用上下键切换高亮路径。聚焦泵或阀门只展开状态来源，不改变任何部件位置。

`valve` 使用 OPEN、CLOSED 或宿主的未知状态。泵的输入只作状态文字，回路连线表示物理连接。压力和余量分开读取。点击泵或阀门或按回车查看来源。

#### AircraftElectrical · 发电机与汇流条（ELEC）（A44）

沿电源与汇流条的连接关系查看带电状态，区分供电源和联络接触器。

- 使用 `set_frame(PanelFrame)` 发布 `sources:str[], volts:v[], amps:a[], freq:hz[]?, contacts:str[], tie:str, buses:str[]`。
- 用 `set_config(topology="dual_ac", bus_ids=("AC1","AC2"))` 配置显示。
- `selection_changed(node_id: str)`。点击母线或键盘聚焦节点，高亮上游连接并展示电压、电流和频率。触点图标只读，无法合闸。

母线编号由应用按电源列位置提供。`topology` 可取 dual_ac、dual_dc 或 mixed。混合供电用 `current_types=("ac", "dc")` 对应各母线。方向键或点击母线选中相应电源，信号携带电源节点 ID。OPEN、CLOSED 以外的触点反馈用断线与问号表示。

#### IceProtection · 防冰与除冰状态（ICE）（A45）

从机体分区辨认已选择的防护、实际工作状态和独立结冰探测信息。

- 使用 `set_frame(PanelFrame)` 发布 `zones:str[], selected:bool[], status:str[], ice:str`。
- 用 `set_config(layout="twin", show_detector=True)` 配置显示。
- `selection_changed(zone: str)`。点击分区或用上下键定位，展开加热或周期除冰的反馈详情。聚焦探测标志只查看探头状态。

支持 WING、ENG L、ENG R、PITOT 分区或通过 `positions` 按 A41 的方式配置位置。CYCLE 表示周期除冰，HEAT 表示持续加热，ON 为一般启用反馈。点击或按 End 只查看探测通道，按方向键返回区域，回车展开当前区域的反馈来源。

#### MachReadout · 马赫数与限制标记（M）（A13）

从同一条马赫刻度比较当前读数和机型给出的最大使用马赫数。

- 使用 `set_data(DataMap)` 发布 `mach:float, limit:float?, source:str`。
- 用 `set_config(digits=3, scale=(0.5,0.9))` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。只读。聚焦时按小数位读出马赫数和限制标记。移入限值线可查看其机型配置来源。

在 Airspeed 上调用 `set_variant("mach_readout")` 取得同一非窗口句柄。宿主的空速单位不会改变该变体的读数，传入 `set_variant(None)` 恢复空速表。

#### LoadFactor · 法向过载表（G）（A15）

读取机体法向瞬时过载，并对照当前统计时间窗内出现过的正负峰值。

- 使用 `set_data(DataMap)` 发布 `normal_g:float, min_g:float, max_g:float, window:s`。
- 用 `set_config(scale=(-3,6), show_peaks=True)` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。只读。聚焦或悬停峰值线显示统计时长和对应极值。回放时间窗变化后重新读取两端标记。

`normal_g`、`min_g` 和 `max_g` 都是带符号的 g 数值。切换统计窗口、回放或跳转后重新发布峰值，省略时撤下对应标记。

#### AirTemperature · 大气温度表（OAT/SAT/TAT）（A16）

在统一温标上比较外气温、静温与总温，并能查到相应的探头通道。

- 使用 `set_data(DataMap)` 发布 `oat:celsius, sat:celsius, tat:celsius, probes:str[]`。
- 用 `set_config(unit="C", scale=(-50,20))` 配置显示。
- `selection_changed(channel: str)`。点击测点名或用上下键聚焦对应通道，突出测点和探头编号。切换温标时全部通道同时换算。

输入始终为摄氏度，`scale` 也以摄氏度定义。`unit` 可取 C 或 F，空格键切换显示温标。探头按 OAT、SAT、TAT 顺序绑定，缺测保留原行。

#### RadioMagneticIndicator · 双针无线电磁指示器（RMI）（A19）

把两座导航台的方位投到同一旋转罗盘上，比较它们相对机头的方向。

- 使用 `set_data(DataMap)` 发布 `heading:deg, bearings:deg[], stations:str[], sources:str[], reference:str`。
- 用 `set_config(needle_styles=("single","double"))` 配置显示。
- `selection_changed(source: str)`。点击台标或用上下键切换高亮通道，保留另一支针及台标。聚焦时读出接收机和方位基准。

每个接收机按原下标绑定台标、绝对方位和针型。用 `relative_bearing(source)` 查询有向短弧。未给出统一基准时保留独立读数，隐藏无法换算的指针。

#### NavigationPerformance · 导航性能对照（RNP/ANP）（A22）

在当前航段的同一距离尺度上比较所需与实际导航性能，核对监视状态。

- 使用 `set_data(DataMap)` 发布 `leg:str, rnp:nm, anp:nm?, monitor:str`。
- 用 `set_config(scale_nm=0.5, digits=2)` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。只读。悬停航段或按 Tab 聚焦后读出标识、两项性能和监视状态。切换航段时清空未更新的比较条。

切换航段时以完整快照成对更新。缺一项就隐藏比较条，`comparison()` 仅在同一航段两项都有效时返回 (ANP, RNP)。监视状态只显示宿主输入。

#### AudioSelector · 音频选择与内话（ACP）（A25）

对照发射话筒的选路、多路监听与实际接收活动，检查内话的隔离范围。

- 使用 `set_frame(PanelFrame)` 发布 `mic:str, monitors:str[], receiving:str[], isolation:str, volume:pct`。
- 用 `set_config(channels=("COM1","COM2","NAV1"), show_volume=True)` 配置显示。
- `monitor_requested(channel: str, enabled: bool)`。方向键移动焦点，空格切换监听草稿。回车仅提交模拟选择，实际监听灯等待外部反馈后变化。

`channels` 由宿主按显示顺序提供。监视灯只跟随快照，方向键选择后用空格编辑，回车发送 `monitor_requested`，Esc 取消草稿。主机读取 `request_id()`，再通过 `resolve_request` 回报。组件本身不访问音频设备或执行控制命令。

#### AutothrottleStatus · 自动油门与推力模式（A/T）（A28）

辨别自动油门处于预位还是已接通，并按当前模式读取速度或推力目标。

- 使用 `set_data(DataMap)` 发布 `state:str, mode:str, unit:str, targets:float[], actual:float[], ids:str[]`。
- 用 `set_config(range_pct=110, show_actual=True)` 配置显示。
- `selection_changed(engine_id: str)`。只读。点击发动机标签或左右键切换查看对象，当前台高亮。脱开后撤去目标，保留实测量。

`ENGAGED` 显示目标。脱开与预位时撤下目标并保留实测。`SPD`、`SPEED`、`IAS`、`MACH` 使用速度目标标题和可选 `speed_max` 量程。百分比采用 `range_pct`，没有适用标尺时仅给出数值。

#### ShaftTorque · 轴扭矩表（TRQ）（A33）

读取动力轴输出扭矩，在有额定参考值的情况下查看当前负载比例。

- 使用 `set_data(DataMap)` 发布 `shaft:str, torque_nm:float?, torque_pct:pct?, rated_nm:float?, limit_nm:float?`。
- 用 `set_config(unit="N*m", max_nm=2500)` 配置显示。
- `unit_changed(unit: str)`。点击单位或按空格切换扭矩与额定比例。参考值缺失或无效时禁用切换，并展示原因。

`N*m` 和 `%` 表示两种显示单位，`max_nm`、`rated_nm`、`limit_nm` 以牛米表示。仅当原通道缺省且额定值有效时推导另一量纲。额定值缺失时停止换算并保留原始单位，`displayed_unit()` 返回主读数的单位。

#### PistonPower · 活塞机转速与进气压力（RPM/MAP）（A34）

在同一画面观察活塞发动机转速及进气歧管绝对压力的对应关系。

- 使用 `set_frame(PanelFrame)` 发布 `engine:str, speed:rpm, map_inhg:float`。
- 用 `set_config(rpm_max=3000, map_max=40, bands=piston_bands)` 配置显示。
- `selection_changed(channel: str)`。只读。点击表面或用左右键聚焦一项以查看机型区间。另一项保持更新，按 Esc 返回双表。

`bands` 是分别以 speed 和 map_inhg 为键的区间集合，每项包含 low、high、name 和 role。进气绝对压力单位为 inHg。按左右键查看当前量程的机型区间，Esc 返回双表。

#### CylinderTemperatures · 逐缸温度柱图（CHT/EGT）（A35）

按气缸编号比较缸头与排气温度分布，定位当前热点和记录峰值。

- 使用 `set_data(DataMap)` 发布 `cyl:int[], cht:celsius[], egt:celsius[], peaks:celsius[]?`。
- 用 `set_config(cht_max=250, egt_max=900, peak_channel="EGT")` 配置显示。
- `selection_changed(cylinder: int)`。点击柱或用左右键选择气缸，竖向高亮贯穿两组温度。聚焦缺测列时报告具体故障探头。

气缸按正整数编号排序，读数始终按原始下标关联。方向键、点击或在有焦点时滚轮横向浏览。独立探头可传入带 `source` 与 `quality` 的 Reading。用 `peak_channel` 声明峰值属于 EGT 或 CHT。

#### KeelClearanceProfile · 沿航线龙骨下净空（UKC）（M14）

在航程剖面上定位预测净空最小的区段，判断其距本船多远、对应哪个时刻。

- 使用 `set_data(DataMap)` 发布 `profile:{along:nm, clearance:m?, at:datetime}[], issued_at:datetime`。
- 用 `set_config(show_minimum=True, time_zone="UTC")` 配置显示。
- `sample_selected(index: int)`。移动光标或用左右键逐点查看净空预测，按 Home 返回起点。跳至缺测区时明确显示无预测。

`along` 按海里递增，`clearance` 按米，时刻需含时区。缺测、不单调或无效的记录将断开相邻线段。可用 `minimum_index()` 和 `selected_index()` 读原始序号。净空由宿主预测，和当前测深独立。

#### ManOverboardMarker · 人员落水标记（MOB）（M16）

识别人员落水事件的初始记录点与后续外部定位，核对时间和来源。

- 使用 `set_data(DataMap)` 发布 `event_id:str, initial:point, at:datetime, latest:point?, updated_at:datetime?, source:str`。
- 用 `set_config(show_link=True, time_zone="UTC")` 配置显示。
- `event_selected(event_id: str)`。点击标记或在图层内用方向键选择事件，回车展开坐标和时间。仅浏览记录，不发射任何消息。

在 `NauticalChartView` 用 `add_layer(ManOverboardMarker())` 挂载。点十字圆环或菱形，也可以按 M 进入，方向键切换原始与更新定位，回车展开，Esc 返回底图。只接受 WGS84，更新定位需提供不早于初始记录的时刻。没有设备控制和对外发送操作。

#### BerthApproach · 艏艉距岸与靠近速率（M18）

分别核对船艏和船艉距泊位的垂直距离，判断哪一端正在靠近或离开岸线。

- 使用 `set_data(DataMap)` 发布 `side:str, bow_gap:m, stern_gap:m, bow_rate:cm_s?, stern_rate:cm_s?`。
- 用 `set_config(positive="closing", digits=1)` 配置显示。
- `station_selected(station: str)`。点击艏艉标记或按上下键切换测点，突出对应距岸线。画面随外部泊位侧别变化，不发出操纵指令。

`side` 接受 `port` 或 `starboard`，`positive` 可取 `closing` 或 `opening`。上、下键或点击某一行检查该端。靠离方向取自该端垂直岸线的有符号速率，未提供完整垂距时仅绘已知测点。

#### PropellerPitch · 可调螺距桨（CPP）（M23）

比较轴系桨距设定和实测桨距，识别零螺距以及前进与倒车区间。

- 使用 `set_data(DataMap)` 发布 `shaft_id:str, ordered:float?, actual:float, unit:str, zero:float`。
- 用 `set_config(limits=(-100,100), positive="ahead")` 配置显示。
- `shaft_selected(shaft_id: str)`。点击或按左右键查看指定轴的桨距，切换时同时更新单位和量程。表针只读，不接受拖拽调节。

用 `shaft_ids` 指定可查看的轴。点击轴号或按左右键发出 `shaft_selected`，宿主收到后更新对应量程、零位、单位和实测数据。`positive` 取 `ahead` 或 `astern`。标尺将两段分别映射到 `zero` 两侧。量程外的数据仅以数字展示。

#### ShaftPower · 轴系扭矩与功率（M25）

在同一轴号下核对转速、扭矩和实测功率，识别方向变化或单路数据缺失。

- 使用 `set_data(DataMap)` 发布 `shaft_id:str, speed:rpm?, torque:kn_m?, power:kw?`。
- 用 `set_config(show_sign=True, torque_digits=1)` 配置显示。
- `channel_selected(field: str)`。点击测点或用方向键切换聚焦读数，查看采样质量和时间。传感器离线时仅对应位置出现缺测。

每路可携带自己的 `Reading.sampled_at` 与 `source`，也能从 `DataMap.meta` 继承。`show_sign=False` 隐藏显式正号，负值始终保留负号。

#### MarineFuelEndurance · 燃油消耗与续航（M27）

查看当前耗油、可用油量及外部估算的可航时间和航程，确认航速基准。

- 使用 `set_data(DataMap)` 发布 `flow:l_h, available:l, capacity:l, hours:h?, range_nm:nm?, speed_ref:str`。
- 用 `set_config(show_capacity=True, digits=1)` 配置显示。
- `estimate_inspected(speed_ref: str)`。点击预测区或回车查看估算基准。来源停更时标明过期，继续显示仍有效的油量与耗油率。

`speed_ref` 为 `STW`（对水）或 `SOG`（对地）。时间和距离均由外部估算，航程缺少航速基准时撤下。零耗率不触发除法，仍可接收独立的有效预测。点击预测区或按回车检查基准。

#### MarineSwitchboard · 发电机与母线负载（M28）

沿单线图核对发电机接入的母线段、母联开合情况以及各段电压与负载。

- 使用 `set_frame(PanelFrame)` 发布 `generators:{id:str, bus:str, breaker:str, power:kw}[], buses:{id:str, volts:v, frequency:hz}[], tie:str`。
- 用 `set_config(show_frequency=True, layout="split")` 配置显示。
- `node_selected(node_id: str)`。点选节点或按方向键沿拓扑移动，突出关联支路并显示实测状态。点击断路器不会改变分合状态。

`generators` 和 `buses` 使用跨集合唯一的 `id`，机组通过 `bus` 引用母线。`breaker` 和 `tie` 接受 `open`、`closed`。未知时断口留空并标问号。`layout="list"` 可固定为逐段列表，超过两段母线或支路关系不完整时自动采用列表。

#### BilgeMonitor · 舱底水监测（M31）

核对舱底积水、高水位开关和排水泵运行状态，识别泵运转后仍有积水的舱位。

- 使用 `set_data(DataMap)` 发布 `space:str, high:bool?, level:cm?, pump:str, pump_fault:bool?`。
- 用 `set_config(show_section=True, scale_cm=60)` 配置显示。
- `space_selected(space: str)`。点击舱位或用左右键切换查看。缺连续液位时仅保留开关与泵的回读，浏览不会启动排水。

配置 `spaces` 后点击舱号或按左右键请求另一个舱位，数据由宿主回传。`pump` 的 `running` 和 `stopped` 对应运行与停止，其余文本原样显示。未收到连续液位时剖面不填充，离散高位和故障信号仍然可见。

#### DraftAndTrim · 艏艉吃水与纵倾（M33）

比较船艏、船中和船艉的吃水，读出艏艉吃水差并核对船舶纵倾方向。

- 使用 `set_data(DataMap)` 发布 `forward:m?, midship:m?, aft:m?, trim:m?, positive:str`。
- 用 `set_config(digits=2, show_midship=True)` 配置显示。
- `station_selected(station: str)`。点击水尺或用左右键查看测点和最近读数。切换测点时纵倾正负约定保持可见，不更改校准值。

船艏朝右。`positive="aft"` 表示艉倾为正，`"forward"` 表示艏倾为正。符号基准未知时不标注倾向。测点缺测时保留其他水尺，纵倾必须单独传入。

#### TideStationCurve · 潮位与高低潮时刻（M34）

核对指定潮站的当前潮高、下一次高低潮及对应时区，辨别实测和预测区间。

- 使用 `set_data(DataMap)` 发布 `station:str, datum:str, samples:{at:datetime, height:m, forecast:bool}[], turns:{at:datetime, high:bool}[]`。
- 用 `set_config(time_zone="UTC", show_extrema=True)` 配置显示。
- `sample_selected(index: int)`。点击曲线或用左右键逐时查看潮位，游标标明实测或预报。切换潮站时清除旧曲线和游标。

`samples` 按有时区的 `at` 递增，`forecast` 显式标记是否为预报，缺测点断线。`turns` 只给出极值时刻和高低潮类型，不会插值生成潮高。切站请按整帧同时更新序列和基准。`selected_index()` 返回原始样本下标。

#### BridgeWatchStatus · 驾驶台值班报警状态（BNWAS）（M41）

查看值班报警设备的运行模式、所在阶段和设备回报的剩余时间，确认通信状态。

- 使用 `set_data(DataMap)` 发布 `mode:str, phase:str, remaining:s?, fault:bool?, online:bool`。
- 用 `set_config(show_stages=True, format="mm_ss")` 配置显示。
- `phase_inspected(phase: str)`。只读。点击阶段或按回车查看设备状态详情。通信中断后标明最后回报时刻，不在本地续计或复位。

`stages` 接收设备阶段名序列，`format` 可改为 `seconds`。只显示设备回报的倒计时。`online=False` 时撤下计时与轨道选中，最后回报时刻读取 `phase.sampled_at` 或整帧的 `meta.sampled_at`。查看阶段不会发出确认或复位命令。

#### VoyageRecorderStatus · 航行数据记录仪状态（VDR）（M42）

区分记录与回放状态，核对每个输入通道是否可用及最近一次成功写入时间。

- 使用 `set_data(DataMap)` 发布 `mode:str, channels:{id:str, samples:str[]}[], written_at:datetime?, storage_fault:bool?, online:bool`。
- 用 `set_config(interval_s=5, time_zone="UTC")` 配置显示。
- `channel_selected(channel_id: str)`。点击通道或用上下键选择并展开缺失区间。查看记录不启停设备，进入回放后始终显示历史时标。

`samples` 按时间顺序传入，`ok` 和 `valid` 表示可用。其余状态保留为断点。`written_at` 为最后时间片结束时刻，回放使用 `mode="replay"`。选中行的缺口在底部展开，左右键查看多段缺口。`missing_intervals(id)` 返回相对写入时刻的秒数区间，左闭右开。

#### NavtexInbox · 航行安全信息收件箱（NAVTEX）（M43）

按发射台和报文类型浏览航行安全信息，核对接收时间、正文和接收质量。

- 使用 `set_frame(PanelFrame)` 发布 `messages:{station:str, category:str, serial:str, at:datetime, body:str, quality:str, read:bool}[]`。
- 用 `set_config(time_zone="UTC", unread_first=True)` 配置显示。
- `message_opened(index: int)`。点击或用上下键选报文，回车展开全文，按 Esc 返回列表。已读仅作用于收件箱，保留原始正文。

`message_opened` 提供原始 `messages` 序号，排序不会重编号。用 `selected_index()` 查看选中序号。组件用只读纯文本保留正文，不解释标记。回车打开，Esc 返回，PageUp、PageDown 或滚轮查看长报文。已读标志需要由宿主回传。

#### NavigationLightStatus · 航行灯与信号灯监视（M45）

根据船体灯位核对航行灯的亮灭反馈，分辨待反馈、灯具故障和线路异常。

- 使用 `set_data(DataMap)` 发布 `lamps:{id:str, location:str, ordered:bool, actual:bool?, fault:str?}[]`。
- 用 `set_config(show_labels=True, bow_up=True)` 配置显示。
- `lamp_selected(lamp_id: str)`。点击灯位或用上下键选择一盏灯，联动突出对应状态行。灯位图只用于巡检，不接受开关指令。

`location` 取 `mast`、`port`、`starboard`、`stern`。重复或其他灯位只在列表中呈现。`actual` 缺失时保留待反馈状态。`fault` 由宿主提供可读说明，点击灯位不会切换照明。

#### LightningLayer · 闪电活动（R11）

按发生时间呈现闪电活动，在同一视图内分辨近期观测和较早观测。

- 使用 `set_data(DataMap)` 发布 `events:{id:str, bearing:deg, range:nm?, age:s, source:str}[]`。
- 用 `set_config(window_s=600, recent_s=120)` 配置显示。
- `window_changed(seconds: int)`。选择时间窗或用加减键调整，聚焦点位读取来源与年龄。筛选只影响显示，原始事件仍可回看。

传入相对本机的真方位和时龄，距离未知时用弧段表示方向。点击或按 L 聚焦，左右键逐个查看来源和时龄，Esc 返回。加减键修改时间窗，Ctrl 加减或滚轮仍缩放地图。时龄由外部更新，调整时间窗不删除原始数据。

#### AirportSurfaceView · 机场场面图（R13）

将本机位置、跑道、滑行道与停机位放在同一机场场面图中核对。

- 使用 `set_view_state(ViewState)` 发布 `airport:str, surface_id:str, cycle:str, own:point?, accuracy:m?, heading:deg?, center:point?`。
- 用 `set_config(follow=True, orientation="north")` 配置显示。
- `feature_selected(feature_id: str)`。拖动或方向键平移，用加减键缩放，Home 回到本机。选中对象可查属性，不发出滑行指令。

宿主将跑道、滑行道、停机位等绘到图面，并在 `MapTransform.features` 逐项传入 `id`、`path`（WGS84 纬经度点序列，单点、折线或闭环）、可选 `description`。点选或按 F 查看，`selected_feature()` 返回编号。精度未提供或超过 `max_accuracy_m` 时隐藏本机并使用 `center`。图面标识须区分机场。示例仅含旧金山机场部分公开对象，禁止用于实际运行。

#### DepthContourLayer · 安全等深线与水深标注（R16）

在海图中区分用户设定的安全等深线数值、引擎实际采用的线和图上水深注记。

- 使用 `set_data(DataMap)` 发布 `requested:m, effective:m, datum:str, contours:{depth:m, path:point[]}[], soundings:{pos:point, depth:m}[], revision:int?, surface_id:str?, source:str?`。
- 用 `set_config(show_soundings=True, label_step_px=96)` 配置显示。
- `contour_selected(depth_m: float)`。点击或 Tab 聚焦线段查看出处。设置变化先显示待更新状态，收到同版本图层后才替换线。

图源按 `viewport_changed` 的版本发布 `revision` 和 `surface_id`，`source` 用于查看出处。静态贴图省略版本时绑定提交当下的视口。设置变化先调用 `set_requested(米数)`，新的 `requested` 与视口匹配后才能显示 `effective`。点击或按 Tab 查看线段，再按 Esc 退出。只展示图载标注，不读取声呐数据。示例是公开高程的局部负值示意，禁止导航。

#### ParallelIndexLayer · 平行标绘线 PI（R18）

在雷达图上放置带方位与偏置值的平行标绘线，为目视比对提供固定参照。

- 使用 `set_data(DataMap)` 发布 `lines:{id:str, angle:deg, offset:nm, side:str}[], reference:str`。
- 用 `set_config(offset_step_nm=0.1, angle_step=1)` 配置显示。
- `line_edited(key: str, angle: float, offset_nm: float)`。选择线后以左右键调整偏置，上下键改变方位，Esc 撤销当前编辑。只保存在本地标绘中。

点击标绘线或按 P 切换，左右键改偏距，上下键改真方位，Esc 撤销本次调整，回车保留本地数值。`line_values(id)` 读取当前本地结果。只接受 `reference="T"`，偏距为非负海里，`side` 取 `port` 或 `starboard`。收到新快照时以宿主值为准。

#### RadarZoneLayer · 警戒区与捕获区（R19）

对照雷达设备已采用区域与本地编辑草稿，检查启用状态和区域来源。

- 使用 `set_data(DataMap)` 发布 `zones:{id:str, vertices:point[], enabled:bool}[], version:int, editable:bool`。
- 用 `set_config(handle_step_nm=0.1, show_draft=True)` 配置显示。
- `zone_requested(key: str, vertices: list, version: int)`。拖动或用方向键微调手柄，Esc 取消，确认后提交编辑意图。外部确认前保持原区域。

WGS84 顶点和设备启用状态由宿主提供。按 Z 切区，方括号键选顶点，方向键微调或拖动手柄。Esc 撤销未提交草稿，回车只发 `zone_requested`。同版等待时不可重复提交。宿主用更新版本的 `set_data` 回报实况，或用 `reject_request(id, version)` 退回。可用 `selected_zone()`、`draft_vertices()`、`is_pending()` 检查。

#### InstrumentClock · 世界时与航程计时（C05）

同时查看世界时、当地时间、航程耗时与倒计时，明确目前使用的时钟及暂停状态。

- 使用 `set_data(DataMap)` 发布 `utc:datetime, zone:str, elapsed:s, remaining:s?, state:str, clock:str`。
- 用 `set_config(show_seconds=True, use_24h=True)` 配置显示。
- `timer_requested(action: str)`。点击计时区切换查看经过或剩余时间，按空格只向宿主请求暂停或继续，状态以回传的时钟为准。

`utc` 必须含时区，`zone` 支持 `local`、`UTC`、固定 UTC 偏移和本机可用的时区名。跨日用相对 UTC 日期的有符号日差表示。`clock` 可为 `sim` 或 `wall`。空格触发 `pause`、`resume` 意图，宿主回传 `running`、`paused` 状态和同一时钟的计时值。

#### BatteryMonitor · 电池与能量（C06）

查看电池组的剩余电量、放电负载及温度，识别预测余时是否仍有有效来源。

- 使用 `set_data(DataMap)` 发布 `packs:{id:str, charge:pct, voltage:v, current:a, power:kw, temp:celsius, remaining:s?, estimated:datetime?}[]`。
- 用 `set_config(current_positive="discharge", show_estimate=True)` 配置显示。
- `pack_selected(pack_id: str)`。只读。按左右键轮换电池组并同步刷新单位和来源。点击余时可查看估算时间，失效后不延续旧预测。

设置 `current_positive="charge"` 反转充放电约定。可额外给每个电池组传入 `source`。点击余时或回车查看 `estimated`，预测不跟随本机时间倒数。余时缺失或过期不会沿用上一组的数据。

#### InstrumentEventLog · 仪表事件时间线（C07）

对比源事件时刻与接收时刻，按设备、版本及确认历史追溯迟到事件的实际顺序。

- 使用 `set_data(DataMap)` 发布 `events:{id:str, source:str, source_at:datetime, received_at:datetime, revision:int, history:str[]}[]`。
- 用 `set_config(order_by="source_at", show_delay=True)` 配置显示。
- `seek_requested(event_id: str)`。点选行查看事件详情，左右键切换相邻事件，回车向宿主请求定位源时刻。晚到记录保留接收时间。

按 `source_at` 或 `received_at` 排序。`find_events(text)` 查找来源和历史，`set_selected_id(id)` 选中。PageUp 或 PageDown 逐条核对历史。回车和定位按钮只发事件 ID，宿主根据原始记录定位源时刻，不修正传输顺序。

#### ReferenceBadge · 单位与基准标记（C08）

在读数旁标明单位、方向或垂向基准和设备来源，使相同单位下的不同测量语义可辨。

- 使用 `set_data(DataMap)` 发布 `unit:str, reference:str, source:str, label:str`。
- 用 `set_config(compact=False, show_source=True, anchor="value_end")` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。默认随主表只读。主表获得焦点时同步展示基准全称与来源。标记不截获指针事件，也不改变读数。

在高度表或水深表上用 `add_layer(ReferenceBadge())` 添加一个只读标记。`anchor` 可选 `value_end` 或 `below`。`label` 提供基准全称，紧凑模式聚焦主表后展开。标注与主表的显示单位、基准或有明确来源的读数冲突时显示提示。切换水深单位时由宿主在 `unit_changed` 信号中同步标注，组件不改变原始值。

#### ChannelComparison · 多设备对比（C10）

把同一物理量的多路读数放在统一尺度上比较，观察设备间差异及各通道有效性。

- 使用 `set_data(DataMap)` 发布 `metric:str, unit:str, channels:{id:str, value:float?, state:str}[]`。
- 用 `set_config(scale_min=0, scale_max=100, layout="bars")` 配置显示。
- `channel_selected(device_id: str)`。用上下键逐行浏览，点击设备可突出该行便于对照。切换列表次序后仍以设备编号保留选择。

在 `EngineCluster` 或 `PropulsionMonitor` 使用 `set_variant("channel_comparison")`，以 `set_variant(None)` 还原。按上下键或点击行选择，也可用 `set_selected_id()`。`state` 按通道质量提供，只有 `valid` 的同单位读数绘制条形。不同单位可由 `Reading.unit` 或行内 `unit` 指明，单独显示。调整 `layout` 为 `table` 可固定表格。

#### AircraftSystemsDisplay · 飞机系统综览（B09）

沿设备和管路关系定位飞机系统异常，分清传感器缺测、断开支路与运行设备。

- 使用 `set_frame(PanelFrame)` 发布 `page:str, fuel:A38?, controls:A41?, pressure:A42?, hydraulic:A43?, electric:A44?, focus:str?, load:pct?, faults:str[]?`。
- 用 `set_config(show_bus_labels=True, highlight_path=True)` 配置显示。
- `device_selected(device_id: str)`。用方向键沿连接线查看相邻节点，回车展开来源与关联告警。开关只反映上游状态，不能在图上操作。

`page` 支持 FUEL、HYD、ELEC、FCTL 和 PRESS，`set_active_page()` 保留各系统当前选择。通过 `instrument("electric").set_config(bus_ids=...)` 指定母线。`faults` 可提供整页说明，也可用 `设备编号:说明` 关联选中设备。面板只显示上游已知状态，点击连接线不会发送控制命令。

#### MultiFunctionDisplay · 多功能显示 MFD（B05）

在不同页面组合中浏览航图、发动机和系统信息，换页时持续看到公共告警。

- 使用 `set_frame(PanelFrame)` 发布 `page:str, layout:str, navigation:B04?, engine:B08?, systems:B09?, alerts:C02`。
- 用 `set_config(show_softkeys=True, side_ratio=0.32)` 配置显示。
- `page_changed(key: str)`。点击标签或按左右键换页，软键只改变视图或打开详情。返回原页时恢复选中对象和缩放比例。

`page` 支持 NAV、ENG、SYS，`layout` 为 `single` 或 `split`。`set_provider()` 接入外部导航图源。`set_active_page()`、`show_alerts()` 和软键只改查看状态。左右键切页，Shift 加左右键操作当前子表，PageUp 和 PageDown 切换系统。公共告警入口保持可用，返回页面保留选择和缩放。

#### FlightManagementPanel · 飞行管理显示与操作面板（B07）

检查航路页面的行列内容与版本，区分正在编辑的片段、已提交草稿和已生效航路。

- 使用 `set_frame(PanelFrame)` 发布 `page:str, rows:{key:str, left:str, right:str}[], scratch:str, revision:int, status:str`。
- 用 `set_config(row_count=5, show_line_keys=True)` 配置显示。
- `draft_submitted(key: str, text: str, revision: int)`。点击行选键或按方向键定位，文字先写入暂存区。回车只提交草稿给宿主校验，Esc 可撤销本次输入。

点击左右行选键、按上下键定位，F2 进入原生暂存区。`select_field(key, column)` 指定 left 或 right。`edit(text)` 仅更新草稿。`submit()` 或回车发送行键、内容与版本，宿主同步读取 `selected_field()` 与 `request_id()`。`resolve_request()` 的 accepted 只确认校验，applied 需要同源完整帧、递增版本和一致的目标单元，拒绝或超时不会改写航路。Esc 只撤销尚未提交的输入。`read_only=True` 禁止提交。

#### DockingDisplay · 靠泊与低速操纵（B11）

对照艏艉各自的离岸距离与横移方向，并查看纵向速度、侧推器反馈和实际舵角。

- 使用 `set_frame(PanelFrame)` 发布 `length:m, beam:m, motion:M17, berth:M18, thrusters:M19?, rudder:M04?`。
- 用 `set_config(bow_up=True, show_offsets=True, view_scale=1.0)` 配置显示。
- `point_selected(key: str)`。只读。点击测点或用上下键切换艏艉，右栏同步显示来源和时间。拖动图面只能平移视图。

船体速度由 `motion` 提供，横向正值默认向右。距岸及靠离速率单独由 `berth` 提供。`bow_up=False` 旋转整个船体局部坐标系，`show_offsets=False` 隐藏图上横距。各测点使用自己的来源和采样时刻。拖动只改变平移量，`reset_view()` 可复位。

#### EngineRoomDisplay · 机舱监视（B12）

沿燃油泵阀追踪油柜到主机与推进轴的连接，对照发电机、母线负载及各设备数据质量。

- 使用 `set_frame(PanelFrame)` 发布 `propulsion:M11, engine:M26, power:M28, tanks:M29, fuel_path:{tank:str, pump:str, running:bool?, valve_open:bool?, engine:str}[], bus_load:pct?`。
- 用 `set_config(show_topology=True, show_sources=True)` 配置显示。
- `device_selected(device_id: str)`。点选设备或按方向键沿回路移动，详情区显示来源与更新时间。泵阀图形只读，点击不会切换开关。

`shaft_links` 由应用明确提供主机号到推进轴号的映射，未提供时轴系与主机独立显示。油路通过 `tank`、`pump`、`engine` 关联，泵运行、阀位和实际流量互不推导。`select_device(system, key)` 切换查看对象，按系统保留编号。点击只读符号不会操作设备。`show_topology=False` 使用系统列表。

#### RotorTachometer · 旋翼与发动机双针转速（Nr/Ne）（A46）

在双针转速盘上观察主旋翼与发动机转速的相对变化及两针分离程度。

- 使用 `set_data(DataMap)` 发布 `nr:rpm, ne:rpm, ref_nr:rpm, ref_ne:rpm`。
- 用 `set_config(percent_scale=(60,120), show_raw=True)` 配置显示。
- `selection_changed(rotor: str)`。点击图例或用左右键突出对应针，展开该轴的参考转速。即使两针重合，两行数值仍可分别聚焦。

两路原始转速与基准均用 rpm。实针表示旋翼，空心短针表示发动机。左右键或点击图例检查该轴基准。异常参考转速只撤下对应百分比和针差，保留独立的原始转速。

#### RotorControlPositions · 总距、周期变距与脚蹬位置（A47）

把周期变距杆的二维位置与总距、脚蹬行程并置，查看各轴输入幅度。

- 使用 `set_frame(PanelFrame)` 发布 `collective:pct, lateral:pct, forward:pct, pedals:pct`。
- 用 `set_config(neutral=(0,0,0), positive="right_forward")` 配置显示。
- `selection_changed(axis: str)`。只读。聚焦后用方向键轮换查看各轴行程和中立点，选中轴加粗。指针拖动不改变操纵位置。

`positive` 可设为 `right_forward`、`left_forward`、`right_aft` 或 `left_aft`，机体显示坐标固定右正前正。`neutral` 依次给出横向、纵向、脚蹬三轴的原始中立位置。总距 0 至 100%，其余三轴 −100 至 100%。不据此估算实际桨叶角。

#### DroneLinkStatus · 遥测与控制链路（C2）（A48）

分别查看上行控制和下行遥测链路的心跳年龄、信号质量与丢包情况。

- 使用 `set_data(DataMap)` 发布 `directions:str[], age:ms[], loss:pct[], rssi:float[], unit:str, window:s`。
- 用 `set_config(signal_scale=(-110,-40), show_age=True)` 配置显示。
- `selection_changed(direction: str)`。点方向箭头或用上下键查看该链路的计量单位与统计窗。一路中断时仅在该行显示断开标记。

以 `UP` 和 `DOWN` 区分控制与遥测。上游负责心跳年龄和有效期，年龄无效或丢包率 100% 时断开该向箭头。`unit` 和 `signal_scale` 由宿主提供，单位未知时只显示原始值和未标定提示。

#### HomeVector · 返航点相对位置（HOME）（A49）

以当前无人机位置为原点，查看返航点所在方向、水平距离及相对高度。

- 使用 `set_data(DataMap)` 发布 `home_id:str?, distance:m?, bearing:deg?, relative_alt:m?, reference:str`。
- 用 `set_config(orientation="north_up", range_m=1000)` 配置显示。
- `details_changed(expanded: bool)`。只读。点房屋或聚焦后展开返航点编号、北向基准和高度基准。此操作只查阅信息，不启动返航。

`north_up` 只接受真北 T，`reference_up` 允许宿主显式选用磁北 M。`relative_alt` 为飞机相对当前返航点的高度，使用 `Reading` 时可将 `reference` 指定为 `home_id`，编号不符时撤下数值。距离超量程时符号停在边缘并标出超界。回车或点击图标只切换基准详情。

#### EnergyVariometer · 总能量补偿升降表（TE Vario）（A50）

辨别补偿后的升降趋势，同时读取选定时间窗的平均值和补偿模式。

- 使用 `set_data(DataMap)` 发布 `rate:m_s, mode:str, average:m_s?, window:s`。
- 用 `set_config(span=5, tick=1, show_average=True)` 配置显示。
- `quality_changed(field: str, old: str, new: str)`。点击平均值或键盘聚焦时展开统计窗。切换外部补偿模式后，均值在积累足够样本前保持待定。

宿主提供 `rate` 和 `average` 的同模式补偿值，组件不引入普通垂直速度。首次完整静态快照接受现成均值。模式、采集来源、统计窗口切换或瞬时通道中断后，须等待新窗口跨度和新的有效均值。优先使用采样时刻，无时刻时使用可注入的单调时钟。回放重开先调用 `reset_stream()`。

#### DynamicPositionOffset · 动力定位偏移（DP）（M20）

量出船位相对动力定位目标的两个分量和总偏移，观察其与警戒圈的关系。

- 使用 `set_data(DataMap)` 发布 `target:point, position:point?, east:m?, north:m?, radius:m, heading:deg?`。
- 用 `set_config(frame="north", show_components=True)` 配置显示。
- `frame_changed(frame: str)`。点击参考系或用左右键选择北向或船首向视图。缺航向时停用船首向，平移不改定位目标。

`north` 以真北向上，`heading` 以船首向上。位置与目标用 WGS84，经纬度点对可在未传东、北分量时计算局部偏移。仅接入偏移传感器可省略 `position` 字段，若已提供但失效则撤下船标。拖动只平移图面，Home 复位。

#### MooringLineLoad · 系泊缆张力（M21）

按导缆位置比较每根缆绳的当前张力和峰值，定位超过各自限值的缆位。

- 使用 `set_data(DataMap)` 发布 `lines:{id:str, lead:str, load:kn_force?, peak:kn_force?, limit:kn_force}[]`。
- 用 `set_config(show_peak=True, sort_by="lead")` 配置显示。
- `line_selected(line_id: str)`。点击缆线或用上下键选缆，联动定位张力条。回车查看峰值，测力计失联时撤去实测条。

`lead` 由宿主定义导缆位置与排序标签，可按 `lead`、`id` 或 `input` 排列。千牛使用 `kN` 或 `kn_force`。点选示意缆线或按上下键定位，回车在限值与峰值间切换。断线意味着当前读数不可用，未提供限值时不推断过载。

#### AzimuthThruster · 全回转推进器（M24）

对照全回转推进器的目标和实测方位，辨认推力作用方向及其大小。

- 使用 `set_data(DataMap)` 发布 `unit_id:str, location:str, ordered:deg?, actual:deg, thrust:pct, vector_kind:str`。
- 用 `set_config(reference="bow", show_order=True)` 配置显示。
- `unit_selected(unit_id: str)`。点选设备或用左右键切换推进器，突出设备位置和箭头含义。不能通过拖动箭头改变推进方位。

用 `unit_ids` 指定设备列表。按左右键或点击设备号发出 `unit_selected`，由宿主提交对应快照。方位按船首向右为正。`thrust` 和 `jet` 分别表示推力和喷流方向，组件不擅自反转。实测与目标之间以最短角差标出偏角。

#### BallastFlowDiagram · 压载泵阀与管路状态（M30）

从舱柜、阀门和泵的连接关系判断当前回路，区分设备运转与管内实际流量。

- 使用 `set_frame(PanelFrame)` 发布 `nodes:{id:str, kind:str, state:str}[], pipes:{start:str, end:str, flow:m3_h?}[]`。
- 用 `set_config(show_direction=True, show_flow=True)` 配置显示。
- `node_selected(node_id: str)`。点击或用方向键选择泵阀，突出其相邻管段并查看反馈。点选设备不触发启停或开关操作。

将 `tank`、`valve`、`pump` 节点按回路顺序传入，`pipes` 用起止 ID 关联，正流量从 start 到 end，负值反向。泵状态使用 RUNNING 或 STOPPED，阀使用 OPEN 或 CLOSED。没有测量值时停止对应流向动画。上下键换设备，左右键沿线查看，分支回路使用 PageUp、PageDown。`set_reduced_motion(True)` 停止动画，保留方向符号。

#### WaveConditions · 波高、波向与周期（M35）

读取有效波高和波谱峰值周期，分清观测给出的浪向是来向还是传播方向。

- 使用 `set_data(DataMap)` 发布 `height:m, period:s?, angle:deg?, direction:str, ref:str, observed_at:datetime`。
- 用 `set_config(show_crests=True, time_zone="UTC")` 配置显示。
- `observation_inspected(direction: str)`。点击波向环或按回车查看方向约定和观测时刻。无有效波向时隐藏箭头，保留波高与周期。

`direction` 分别使用 `from` 和 `to` 表示来向和传播方向，`ref` 使用 T 或 M。环缘标记给定方位，中心箭头按波浪实际传播方向绘制。点击圆盘或按回车检查来源，Esc 返回。无有效方向时仍可读取波高、峰值周期和带时区的观测时刻。

#### SailingLaylines · 左右舷换舷线（Laylines）（M37）

比较左右舷受风时到达目标点的预测路径，识别换舷位置和预计时刻。

- 使用 `set_data(DataMap)` 发布 `target:point, port:point[], starboard:point[], port_at:datetime?, starboard_at:datetime?, model_at:datetime`。
- 用 `set_config(show_tacks=True, time_zone="UTC")` 配置显示。
- `tack_selected(side: str)`。点击线段或按左右键选受风舷，突出对应折点和时刻。模型过期后撤下预测线，不改变航路点。

在 `NauticalChartView` 上挂载 `SailingLaylines()`。按行进顺序传入两条 WGS84 路径，终点省略时自动连接 `target`，目标前最后一点为换舷点。左右键分别选择左、右舷受风，也可点击路径。Esc 取消选择。由提供方给 `model_at` 添加 `Reading` 有效期，过期只保留独立目标。

#### SailingPolar · 船速极图与目标船速（M38）

在当前真风条件下对比实速与极图目标船速，判断与参考性能相差多少。

- 使用 `set_data(DataMap)` 发布 `version:str, tws:kt, twa:deg, actual:kt, target:kt?, curve:{angle:deg, speed:kt}[]`。
- 用 `set_config(max_kn=10, rings=4)` 配置显示。
- `angle_selected(angle: float)`。点击曲线或用左右键选取采样风角，显示该点参考速度。浏览极图不会改变当前真风角的实测标记。

`twa` 和 `curve` 按有符号风角 −180° 至 +180° 输入，左舷为负。目标值由调用方提供，超出已提供的本舷样本范围或断点处显示无对应目标。点选曲线或按左右键查样本，Esc 退出查点。曲线、目标和实测互相独立，超量程读数保留原值并用边缘三角标记。

#### RaceStartLine · 起航线与到线时间差（M39）

核对船艏与起航线的相对位置，读出按目前预测到线时将提前或落后多少秒。

- 使用 `set_data(DataMap)` 发布 `port_end:point?, starboard_end:point?, bow:point, crossing:point?, start:datetime, now:datetime, delta:s?`。
- 用 `set_config(positive="late", show_crossing=True)` 配置显示。
- `end_selected(side: str)`。点击端点或用左右键查看端点坐标，按回车查看交线预测。不能拖动旗标或重设起航时刻。

用 `now` 驱动倒计时。`delta` 指预测到线时刻与起航时刻的差，`positive` 可选 `late` 或 `early`。两端与船艏必须使用 WGS84。预测的几何交点和时间差分别传入。端点或船艏缺失时撤下预测。点旗标或按左右键查坐标，回车切换交点详情，Esc 收起。

#### WindShiftHistory · 风向摆动与换舷记录（M40）

追踪真风相对移动基准的变化，区分短时风向摆动与船舶换舷事件。

- 使用 `set_data(DataMap)` 发布 `samples:{at:datetime, wind:deg, baseline:deg, tack:str}[], ref:str`。
- 用 `set_config(window_min=15, show_tacks=True)` 配置显示。
- `sample_selected(index: int)`。拖动游标或用左右键回看各时刻的风向与受风舷，按 End 回到最新点。回看期间不停止接收数据。

按时间顺序提供带时区的 `samples`，受风舷使用 `port` 或 `starboard`，`ref` 使用 T 或 M。组件分别展开风向和基准，以最短角差显示相对摆动。拖动或左右键锁定样本时刻，End 跟随最新点。宿主连续替换含已有历史的整批快照。锁定样本移出输入后恢复跟随，选中信号返回原序号。

#### DscCallLog · 数字选择性呼叫记录（DSC）（M44）

按时间检查接收的数字选择性呼叫，识别呼叫类型、发送台和随附位置。

- 使用 `set_data(DataMap)` 发布 `calls:{kind:str, mmsi:str, at:datetime, pos:point?}[]`。
- 用 `set_config(time_zone="UTC", sort="newest")` 配置显示。
- `call_selected(index: int)`。点击或按上下键浏览呼叫，回车展开位置详情。未附位置时明确提示，查看记录不会自动应答。

将 `mmsi` 以字符串传入，保留台号前导零。`kind` 使用调用方文案，`pos` 可省略。按 `newest`、`oldest` 或 `input` 排序，按上下键或点选查看，回车展开十进制度坐标，Esc 返回。`call_selected` 返回原始下标，查看不会自动应答。

#### 由图源提交已投影的视景

合成视景 R12 和平视显示 B06 可以接收 `QImage`，也可由图源在 `ready` 的第二个参数中交付 `ProjectedScene`。两种方式使用相同的请求号、尺寸、设备像素比与配准校验。海图、机场图和移动地图仍接收 `QImage`。视景关闭或图源不再有效时，控件会撤下依赖配准的内容。

```python
from InstructionX_UIKit.components import ProjectedScene
from InstructionX_UIKit.theme import T

# 在图源实现中使用本次请求的尺寸和实际同步的投影结果。
def publish_scene(provider, state, revision, projected_outline, registration):
    layer = (projected_outline, T("color.instrument.ground"), 1.0)
    image = ProjectedScene(state["size"], state["dpr"], T("color.instrument.sky"), (layer,))
    provider.ready.emit(revision, image, registration)
```

`polygons` 按从后到前的顺序绘制，每项传入顶点序列、填充和 0 到 1 的不透明度。至少提供一个简单多边形，每个至少三个顶点。顶点和渐变端点均用图面左上角为原点的逻辑像素坐标，向右、向下为正。填充使用 Qt 颜色字符串，或 `(起点, 终点, 起始色, 结束色)` 线性渐变。底色必须不透明。宿主负责数据许可、投影、时间对齐和图层顺序，组件只保存当前快照并绘制。没有有效画面时传入相应的无图状态。

真实窗口由 Qt Canvas Painter 在本机图形设备上直接绘制投影多边形。离屏、设备不可用或设置 `UIKIT_INSTRUMENT_BACKEND=raster` 时使用相同顶点和原始设备分辨率的软件绘制。`QImage` 输入仍按原图面显示，不需要接入设备对象。

#### SyntheticVisionView · 合成视景 SVS（R12）

接入外部合成视景画面，并向用户说明当前视场、参考姿态和画面对齐状态。

- 使用 `set_view_state(ViewState)` 发布 `surface_id:str, pose_at:datetime, fov:deg, pitch:deg, roll:deg, registered:bool`。
- 用 `set_config(fallback="attitude", max_skew_ms=100)` 配置显示。
- `registration_changed(registered: bool)`。Tab 查看配准信息，空格切换本地视景层。只改变显示状态，不能更改设备姿态解算。

`set_provider` 沿用外部图源接口。图源按请求的逻辑尺寸、DPR 与水平视场投影，`ready` 回传 `QImage` 或 `ProjectedScene` 与包含 `surface_id`、`size`、`pose_at`、`pitch`、`roll`、`fov`、`registered` 的配准映射。标明图源实际位姿和带时区的采样时刻。响应超过 `request_timeout_ms`、时刻差超限或视野不符会撤图。`fallback` 可选 `attitude` 或 `blank`。空格切换图层，Tab 检查标识和时刻，再按 Tab 离开。仅用于模拟。

#### ForwardSonar · 前视声呐（R22）

前距和深度轴可以不等距。设备与软件路径按相同的物理坐标查找测点，覆盖标记和强度共用索引。等比例模式保留真实长宽比，未扫描区不返回测点。

以换能器为原点查看船艏前方的垂直剖面，同时读取前向距离、深度和实际扫描边界。

- 使用 `set_echo_frame(EchoFrame)` 发布 `sensor:str, ahead:m[], depth:m[], bins:int[][], covered:bool[][], pitch:deg`。
- 用 `set_config(aspect="equal", show_cursor=True)` 配置显示。
- `point_selected(ahead_m: float, depth_m: float)`。移动游标或使用方向键选取样本，按回车查看测点坐标。超出覆盖区只报告未扫。

`bins`、`covered` 的行对应深度，列对应前距，两个轴都使用严格递增的非负米数。掩码为假时只显示未扫，有效零级表示无回波。`equal` 使用等比例轴，`stretch` 铺满。悬停或方向键查原始网格，回车在前距及深度与换能器斜距之间切换。空格冻结或恢复。

#### SideScanSonar · 侧扫声呐（R23）

宽窗将同一时间轴的两舷回波并排显示，也支持各舷的采样列数不同。窄窗只绘制所选舷侧，切换时从原始矩阵取值。缺失一舷时另一舷仍可浏览。设备绘制不可用时自动保留相同的时间方向、斜距、调色板和缺测斜纹。

比较左右舷回波随时间的变化，识别单侧断流并核对当前使用的距离类型。

- 使用 `set_echo_frame(EchoFrame)` 发布 `port:int[][], starboard:int[][], times:datetime[], slant_range:m, valid:bool[][]`。
- 用 `set_config(palette="amber", time_axis="down")` 配置显示。
- `sample_selected(side: str, column: int, slant_m: float)`。点击任一舷或用左右键切换选择，上下键改变时间位置。暂停后左右图保持同一时间基准。

两舷分别提供按时间行、斜距列的二维强度矩阵。每行从近到远，`valid` 每行依次标记左、右舷。`sample_selected` 传回原始距离列和列中心的米数，`selected_sample()` 同时返回时间行。上下键移动时间，左右切舷，正负键移动距离，空格冻结或恢复同一时间窗。`time_axis` 可选 `down` 或 `up`，`palette` 可选 `amber` 或 `echo`。

#### HeadUpDisplay · 平视显示 HUD（B06）

在模拟外景上核对航向、速度、高度、姿态和航迹矢量，观察配准状态对可用符号的影响。

- 使用 `set_frame(PanelFrame)` 发布 `scene_id:str, fov:deg, calibrated:bool, attitude:A02, airspeed:A01, altitude:A03, heading:A05, vector:point?, director:A08?`。
- 用 `set_config(density="normal", show_ladder=True, show_director=True)` 配置显示。
- `density_changed(level: str)`。仅供模拟观察。按键循环切换符号密度，悬停查看标定来源。输入失配时撤下依赖视场的符号。

`density` 可选 `normal`、`minimal`、`full`。`vector` 为相机坐标系的向右角和向上角，单位度。`set_provider` 可接入合成视景服务，提供时需为姿态或面板指定带时区的采样时刻。未接入服务时允许单独查看已标定的符号。`projection_ready()` 返回配准状态。通道错时、未标定或已绑定的视景失效时保留独立读数。仅用于模拟。

#### GroundStationDisplay · 无人机地面站（B13）

按载具核对当前位置、回传航迹、返航点和遥测状态，同时监视姿态、链路与剩余电量。

- 使用 `set_frame(PanelFrame)` 发布 `vehicle:str, attitude:A02, path:point[], battery:C06, link:A48, home:A49, fix:C03`。
- 用 `set_config(orientation="north_up", show_home=True, trail_size=80)` 配置显示。
- `vehicle_selected(vehicle: str)`。按 Tab 聚焦载具列表，选择后等待对应快照再绘制。点选返航点只显示位置详情，不发送返航请求。

用 `vehicle_ids` 提供编号列表，`select_vehicle()` 请求切换并发出 `vehicle_selected`，`selected_vehicle()` 返回等待或显示的编号。初次接受完整帧后锁定该编号，其他载具迟到帧将丢弃。`reset_stream()` 解除锁定。WGS84 航迹按旧到新传入，`orientation` 使用 `north_up` 或 `track_up`。`set_provider()` 可接入外部地图，未提供时保留局部网格。返航点仅在定位完整性为 valid 或 ok、真北方位和距离同步有效时显示，点选不产生返航命令。

地面站的局部视野跟随最新位置。航迹与返航点接近视野边缘时自动扩展，范围明显缩小时再收紧，避免轻微距离变化导致底图反复缩放。返航点和航迹按每次有效输入重新定位。

#### RotorcraftDisplay · 旋翼机与悬停显示（B14）

悬停时对照机体前向、右向的漂移速度与离地高度，并同时检查转速、扭矩和总距。

- 使用 `set_frame(PanelFrame)` 发布 `rotor:A46, torque:A33, controls:A47, forward:m_s?, right:m_s?, height:A12`。
- 用 `set_config(drift_span=2.0, show_rings=True)` 配置显示。
- `scale_changed(span: float)`。只读。聚焦漂移图后按加减键调整显示范围，箭头和刻度同步变化。方向键浏览动力通道的来源。

`forward` 和 `right` 是机体轴速度（m/s）。可用 `Reading(reference="body")` 显式标注。缺轴、基准不符、不同步或超出 `max_skew_ms` 时不合成箭头。超量程时端点贴边，速度仍显示原值。`selected_axis()` 与 `selection_changed` 对应当前检查的动力通道。嵌套子表只读，扭矩缺少额定基准时保留绝对值。

<a name="medical-demo"></a>

### 4.5 医疗数据可视化与HIS系统（EXP）

按组件名查看[全部 39 个组件的示例下载与存放方法](DEMO-DATA.md#medical)。可分别准备[心电和监护](DEMO-DATA.md#signals)、[CT](DEMO-DATA.md#ct)、[磁共振与视频](DEMO-DATA.md#mri)、[结构化测量](DEMO-DATA.md#qin)、[口腔](DEMO-DATA.md#dental)或 [HIS](DEMO-DATA.md#his)。使用自有数据时请参阅[医疗适配契约](#medical-contract)。

在手册里搜索 `HIS` 进入实验分类，搜索 `PTB-XL` 或 `WFDB` 可直达数据来源条目。使用系统浏览器打开 [PhysioNet 的 PTB-XL v1.0.3 下载目录](https://physionet.org/content/ptb-xl/1.0.3/records500/00000/#files)，也可复制同一链接。打开手册和切换主题不会发起下载。

1. 在 Files 列表中分别下载 `00001_hr.hea` 和 `00001_hr.dat`。前者是头文件，后者是信号文件。这对文件对应 12 导联、500 Hz、10 秒的同一条记录。
2. 保留原文件名，放入项目根目录的 `data/medical/ptb-xl/1.0.3/`。该目录已由 Git 忽略，提交和发布时只使用受版本控制的内容。
3. 打开分类首页或条目，已打开时点击「重新读取」。文件通过发布方的 SHA-256 校验后，`EcgView` 按 3×4 连续分栏显示心电纸，默认长节律条为 II。下拉框可切换节律条，分段控件可选全程、前 5 秒或后 5 秒。手动缩放或平移至其他区间后会出现「自定义」，可在切换预设后返回上次查看的位置。切换导联保留时间窗。横轴使用秒，纵轴使用毫伏，后半段保留原记录时刻。
4. 若缺少文件或校验失败，重新读取会清除旧图并提示原因。示例只读取这一对原始文件。独立脚本默认以当前工作目录为根，也可将项目根目录传给 `medical_sources(root=...)`。

原始数据由 PhysioNet 提供。请阅读[论文、数据版本、发布平台和许可](../THIRD-PARTY.md#medical-data)。医疗数据仅供本地开发验证。实际应用由开发者提供授权数据并负责业务处理。

**鲨鱼全身 CT**　从 [Springer Nature Figshare](https://springernature.figshare.com/articles/dataset/Full_body_CT_scan_of_a_Halaelurus_boesemani_RMNH_PISC_34025_/4540438) 下载 `RMNH.PISC.34025 Halaelurus boesemani.zip`，原名放入 `data/medical/shark/v1/`，无需解压。属 Kamminga 等发表于 *Scientific Data* (2017) 的公开扫描，数据使用 CC0。见[具体标本来源、层数说明和校验值](../THIRD-PARTY.md#medical-data)。

1. 搜索「鲨鱼」或 `VolumeView`，在下拉框选择「鲨鱼全身 CT」。两个原包都存在时优先加载鲨鱼，只有体模时直接展示体模。只在点击「下载页」时使用系统浏览器。
2. 三维体绘制初始展示全身侧面。拖动旋转，切换 MIP 查看高密度结构，勾选裁剪盒可调整三个轴的截取位置。「复位」恢复全身视角。多平面重建的右下区提供全身投影。
3. 二维视口从空间顺序的第 50 层打开。滚轮或底部滑块可浏览全部 529 层，每层 512 × 512，体素间距为 0.39 × 0.39 × 0.50 mm。显示方向指扫描参考系。完整性按实际 DICOM 文件、不同实例及连续空间位置交叉检查。原包说明中的 531 与实际 `.dcm` 数量有出入。
4. 自选数据由开发者负责授权和处理。切换数据时清空旧帧和交互状态，旧任务返回的结果会丢弃。项目不提交数据文件。

影像示例还可选用 Bettinelli 等在 *Scientific Data* (2022) 发表的 ImSURE 各向异性体模。详见[论文、数据 DOI、许可与文件摘要](../THIRD-PARTY.md#medical-data)。

1. 从 [Figshare 发布页](https://figshare.com/articles/dataset/ImSURE_Anisotropic_Phantom/16669222) 下载 v1 原始 `ImSURE_Anisotropic_Phantom.zip`，原样放入 `data/medical/imsure/v1/`。无需解压。
2. 搜索 `ImageViewport` 进入二维影像视口并选择「各向异性体模」，或进入序列、DICOM 元素、调窗、方向、标注、重建、十字线或体绘制条目。首次显示会核验本地包，后续可点击「读取示例」。此体模初始为第 146 层，重建视图初始定位在三个切面均含体模的位置。体模中有保留为零值的背景。
3. 「下载页」仅在点击时打开外部浏览器。没有本地文件时可直接选择其他获授权的数据，状态栏会标明「自选文件」。整套体数据预览使用 QRhi 设备，离屏软件环境可用小体进行验证。
4. 发布时排除整个 `data/` 目录，勿将下载文件、解压结果或患者影像纳入代码包。文档中的 CC0 示例窗口见[截图来源与范围](../THIRD-PARTY.md#demo-screenshots)。

[完整组件规划与验收范围](superpowers/plans/2026-12-25-medical.md)单独跟踪。数据来源条目不计作已经交付的医疗组件。

## 5. 布局用法

每个布局模块提供 `create_xxx(...) -> QWidget` 工厂函数，也可直接实例化导出的布局类。布局按容器宽度响应断点，见[设计规范 §7.2](Design.md#72-各布局的响应行为摘要)。

卡片、列表条目、文案及内容控件均由调用方提供。没有数据时显示空态。按布局选用 `set_items(...)`、`set_content(...)` 或 `set_cards(...)` 更换内容。交互示例位于 [demo/pages/presets/](../demo/pages/presets/)，仅供手册使用。

```python
from InstructionX_UIKit.layouts.top_nav_bar import create_top_nav_bar, TopNavBar
w = create_top_nav_bar(           # 工厂函数：内容全部参数化
    brand="控制台",
    menu_items=["首页", "产品", "文档"],
    search_placeholder="搜索文档、组件...",
    cards=[("功能模块一", "模块说明。", "color.primary.subtle")],
)
w.menu_buttons[1].clicked.connect(lambda: print("产品"))
w.search_field.textChanged.connect(lambda text: print("搜索", text))
```

顶栏的 `set_brand_widget(widget)` 支持自行提供标记。传入 `None` 即可移除，替换时返回已隐藏、脱离父级的旧控件，由调用方复用或释放。未传入搜索提示或用户文字时，`search_field` 或 `user_button` 分别为 `None`。窄屏菜单沿用 `menu_buttons` 的点击、禁用和勾选状态。

各布局内容参数一览：

| 布局 | 内容参数 |
|---|---|
| `create_top_nav_bar(...)` | `brand` / `menu_items` / `search_placeholder` / `user_text` / `title` / `subtitle` / `cards=[(标题, 描述, 色块键)]` 或 `cards=[widget]`，支持 `set_brand_widget(widget)` |
| `create_holy_grail(...)` | `title` / `nav_items` / `header_actions` / `footer_note` / `status` / `center=widget` / `side=widget`，`set_status(text)` 更新页脚，`nav_buttons` 与 `action_buttons` 连接操作 |
| `create_card_grid(...)` | `items=[(标题, 描述, 色块键)]`（或 QWidget）；`set_items()` |
| `create_single_column(...)` | `kicker` / `title` / `subtitle` / `cover_key`（控件或色彩令牌） / `paragraphs`（可混排文本与控件） / `quote` / `actions=[(文本, variant)]` |
| `create_sidebar_layout(...)` | `brand` / `nav_items=[(图标名, 文本)]` / `content=widget`，支持 `set_content()` 与 `set_brand_widget(widget)`，后者返回被替换的标记控件 |
| `create_master_detail(...)` | `items=[(标题, 摘要, 正文)]` / `title` / `actions`，`set_items()` 替换列表，`set_detail_widget(widget)` 在正文后嵌入控件 |
| `create_split_panel(...)` | `nav_items` / `list_items` / `content=widget`；`set_content()` |
| `create_dashboard_grid(...)` | `cards=[QWidget × 9]`（依次占 3/3/3/3/8/4/6/6/12 列跨度）；`set_cards()` |
| `create_hero_section(...)` | `kicker` / `title` / `subtitle` / `primary_text` / `secondary_text` / `hint` / `illustration` |
| `create_centered_container(...)` | `title` / `subtitle` / `actions` / `cards=[(标题, 描述, 色块键)]` / `note` |
| `create_waterfall(...)` | `items=[(标题, 色块键, 档位2-6[, 元信息])]`（或 QWidget） |
| `create_media_left_right(...)` | `sections=[(标题, 正文, QWidget 或色彩令牌)]` / `link_text`，按 `link_buttons` 顺序连接操作 |
| `create_chat_conversation(...)` | `messages=[{"role": "user"/"assistant", "content": markdown, "info": 自定义文案}]` / `show_input`；`add_message(info=...)` / `append_to_message()` 流式追加 / `finish_message()` 冻结计时 / `update_message()` 整体替换 / `set_message_stats()` 覆盖统计 / `set_message_info()` 更新 AI 气泡自定义文案 / `set_actions_always_visible()`；气泡操作条（复制 / 删除 / 编辑 / 重新生成 / 继续生成）；信号 `messageSubmitted` / `messageDeleted` / `messageEdited` / `regenerateRequested` / `continueRequested` |

下表把工厂函数和手册里的操作一一对应。预览宽度是上限，实际值还受可用空间约束。预览区改变同一实例的逻辑宽度，右上角显示实际宽度和对应断点。可以先输入内容，再切换宽度检查控件重排和状态保留。

| 函数 | 布局行为 | 在「布局预设」中试一试 |
|---|---|---|
| `create_top_nav_bar()` | 窄屏用「菜单」访问折叠的按钮，正文独立滚动 | 按标题或作者检索文档，点击头像只看自己的内容，再从菜单打开收藏 |
| `create_holy_grail()` | 按档位记住分栏比例，最窄时保留导航菜单 | 切换草稿、编辑正文，拖动分隔线并核对页脚状态 |
| `create_card_grid()` | 每行按断点放置 1 至 4 张卡片 | 收藏一个布局，从缩略图打开教程，再后退查看收藏状态 |
| `create_single_column()` | 版心居中，最大宽度 760 px | 为带封面的手记切换正文字号并收藏 |
| `create_sidebar_layout()` | 窄屏收为图标栏，内容与导航可独立滚动 | 在学习清单中勾选任务，从「学习」打开对应教程 |
| `create_master_detail()` | 宽屏左右分栏，窄屏列表在上、详情在下 | 给不同条目写批注并标记完成 |
| `create_split_panel()` | 三栏与两栏分别记忆宽度，单栏沿用原来的 `nav_buttons` 与 `list_widget` | 选择目录和文章，缩窄后从菜单和下拉框切换，标记阅读进度 |
| `create_dashboard_grid()` | 12 列网格，卡片可跨 3、4、6 或 12 列 | 切换本周和上周，悬停检查折线，拖动滑块调整运动目标 |
| `create_hero_section()` | 插图接收自定义控件，通过 `primary_button` 和 `secondary_button` 连接操作 | 合起或展开图层，再切换插图配色 |
| `create_centered_container()` | 内容限宽 960 px，单列时操作区移到标题下方 | 修改偏好，检查待保存数量，批量保存或重置 |
| `create_waterfall()` | 按最短列放置卡片，高度取自 `card_height` 或尺寸提示，`set_items()` 沿用当前列数 | 放大风景插画、加入收藏并调整可用宽度 |
| `create_media_left_right()` | 图文左右交替，窄屏时演示区移到文案上方 | 挑选封面，调整进度，按住按钮演练发布 |
| `create_chat_conversation()` | 消息列与输入区对齐，正文支持 Markdown 和流式追加 | 发送本机消息，选择「插入示例」试用公式和图表，再编辑或续写 |

`MasterDetail.current_index()` 返回从 0 开始的行号，空列表为 -1。`set_current_index(index)` 选中指定行，越界抛出 `IndexError`。用 `currentChanged(int)` 订阅索引变化。调用 `set_items()` 后默认选中首行，同索引的内容替换由宿主自行更新附加控件。`set_detail_widget(None)` 可移除附加控件，替换时返回已隐藏且脱离父级的旧控件。

**流式对话的气泡操作条**：每个气泡底部悬停显现一行操作条（`set_actions_always_visible(True)` 可常显）。左侧为统计文案「约 N tokens」（AI 消息追加「· M tok/s · 用时 X.Xs」，token 数为启发式估算，可用 `set_message_stats()` 传入真实值覆盖）；AI 消息可在统计区最前段显示开发者自定义文案（`add_message(..., info="模型名")` 或 `set_message_info(index, text)`，如模型名称、运行状态，流式途中可多次更新）。右侧图标按钮：共有复制 / 删除，AI 消息加重新生成 / 继续生成，用户消息加编辑（内联编辑）。流式输出结束时调用 `finish_message(index)` 冻结计时。

```python
conv = create_chat_conversation()
idx = conv.add_message("assistant", "", info="InstructionX-Lite")
for chunk in stream:                      # 逐 token 追加
    conv.append_to_message(idx, chunk)
conv.finish_message(idx)                  # 冻结「用时」统计
conv.set_message_info(idx, "已完成")       # 更新自定义文案（如运行状态流转）
conv.regenerateRequested.connect(         # 操作条「重新生成」
    lambda i: conv.update_message(i, "")) #   → 清空后重新流式追加
conv.messageEdited.connect(lambda i, t: print("编辑为:", t))
conv.messageDeleted.connect(lambda i: print("删除了第", i, "条（索引已前移）"))
```

### 5.1 WorkspaceLayout 布局模型

`WorkspaceLayout` 独立于 QWidget 树保存面板位置、Tab 分组、可见性、浮动窗口
几何、拆分树和活动面板。它只保存调用方提供的面板 ID 与透明状态引用，
DockManager 再负责把模型映射为具体窗口。

```python
from InstructionX_UIKit import PanelPlacement, WorkspaceLayout

layout = WorkspaceLayout("main")
layout.add_panel(PanelPlacement("explorer", panel_type="sidebar", area="left"))
layout.add_panel(PanelPlacement("output", area="bottom", tab_group="lower"))
layout.set_active_panel("explorer")
snapshot = layout.to_dict()           # 可交给宿主保存为 JSON
restored = WorkspaceLayout.from_dict(snapshot)
```

`LayoutPersistence` 负责把布局快照原子写入 JSON 文件，并在文件缺失或损坏时
返回诊断。文件内容只包含工作区布局模型。

```python
from InstructionX_UIKit import LayoutPersistence

LayoutPersistence.save("settings/workspace.json", layout)
restored, diagnostics = LayoutPersistence.load(
    "settings/workspace.json", workspace_id="main"
)
if restored is not None:
    docks.restore_layout(restored)
```

旧布局版本由宿主提供迁移函数。迁移函数只接收和返回 JSON 友好的布局对象，
返回结果没有声明 `layout_version` 时自动前进一个版本。迁移失败会返回诊断，
不会把不完整快照交给 DockManager。

```python
def migrate_v0(payload):
    migrated = dict(payload)
    migrated["layout_version"] = 1
    return migrated

restored, diagnostics = LayoutPersistence.load(
    "settings/legacy-workspace.json",
    migrations={0: migrate_v0},
)
```

使用 `DockManager` 时，宿主窗口和面板 QWidget 仍由调用方创建。

```python
from PySide6.QtWidgets import QLabel, QMainWindow
from InstructionX_UIKit import DockManager, DockPanelSpec

window = QMainWindow()
docks = DockManager(window, "main")
docks.add_panel(
    DockPanelSpec("explorer", "资源管理器", owner="workspace", area="left"),
    QLabel("由调用方提供的面板内容"),
)
layout = docks.save_layout()
diagnostics = docks.restore_layout(layout)
```

缺失面板默认只返回诊断，不会改变已注册面板。需要继续显示工作区结构时，
可以启用通用占位。占位使用原面板 ID，宿主随后注册同 ID 的真实面板时会自动
替换占位。

```python
diagnostics = docks.restore_layout(layout, show_missing=True)
```

`MissingDockPanel` 提供通用占位，其 `panel_id` 可用于匹配稍后加载的面板。宿主可按稳定标识补注册。

```python
from InstructionX_UIKit.desktop import DockPanelSpec, MissingDockPanel

dock = docks.panel(panel_id)
if dock is not None and isinstance(dock.widget(), MissingDockPanel):
    area = docks.panel_area(panel_id) or "left"
    docks.add_panel(DockPanelSpec(panel_id, title, area=area), content)
```

Dock 面板可以由宿主按需要拆分或归入同一标签组。`split_panel()` 的第一个
参数是要移动的面板，第二个参数是已有的目标面板，方向支持
`horizontal`、`vertical` 和对应的 Qt 枚举。`tabify_panels()` 返回未注册或仍处于
浮动状态的面板 ID，便于宿主记录可选面板诊断。
已合并为标签的面板也可以直接调用 `split_panel()` 拆出，目标的其他标签仍归在一起，
原本隐藏的标签保持隐藏。手动调整后调用 `save_layout()` 可记录拆分比例。

```python
docks.split_panel("output", "explorer", "vertical")
missing = docks.tabify_panels(["output", "problems"])
```

宿主也可以用统一 API 在停靠区域之间移动面板，或切换为浮动面板。浮动几何
使用桌面逻辑坐标，省略时沿用面板在桌面上的位置和尺寸。非活动标签优先沿用
当前标签的位置。浮动窗口会按屏幕可用区域修正，非法区域不会改变已有状态。

```python
docks.set_panel_area("output", "right")
docks.set_panel_area("output", "float", floating_geometry=(80, 80, 640, 420))
assert docks.panel_area("output") == "float"
docks.set_panel_area("output", "bottom")
```

这些操作使用 Qt 的跨平台 Dock API。面板内容、拖动手势和业务状态仍由宿主提供。

恢复 `float` 面板时，`DockManager` 会根据保存坐标选择可用屏幕，并把窗口
尺寸和位置限制在该屏幕的可用区域内。布局来自已断开的显示器或超出工作区时，
仍会保留面板而不会恢复到屏幕外。`FloatingPanel.restore_geometry()` 遵循相同
的屏幕边界契约。

宿主可以显式维护活动面板。活动 ID 会随 `save_layout()` 写入快照，恢复时会在
对应面板已经注册的条件下还原。传入 `None` 会清除活动状态，未知 ID 返回
`False` 并保留当前状态。`active_panel_changed` 信号在状态实际变化时发出
新的面板 ID，清除状态时发出 `None`，重复设置同一 ID 不会重复通知。

```python
docks.set_active_panel("output")
snapshot = docks.save_layout()
docks.restore_layout(snapshot)
assert docks.active_panel == "output"
```

Dock 面板也可以启用悬停自动隐藏。自动隐藏只收起调用方提供的面板内容，仍保留
原生 `QDockWidget` 的停靠、浮动和键盘行为。宿主可以显式展开、收起或固定面板，
状态会随 `WorkspaceLayout` 一起保存和恢复。

```python
docks.add_panel(
    DockPanelSpec("inspector", "属性", area="right", auto_hide=True),
    property_widget,
)
docks.set_panel_auto_hide("inspector", True)
dock = docks.panel("inspector")
dock.reveal_auto_hide()
dock.collapse_auto_hide()
```

`DockManager.auto_hide_changed` 通知启用状态变化，
`DockManager.auto_hide_visibility_changed` 通知内容展开或收起。未知面板的设置
会返回 `False`，不会修改其他面板。

也可直接把 `AutoHideDockWidget` 加入宿主窗口。标题和内容由宿主提供。

```python
from PySide6.QtCore import Qt
from InstructionX_UIKit.desktop import AutoHideDockWidget

dock = AutoHideDockWidget(title, parent=window)
dock.setWidget(content)
window.addDockWidget(Qt.BottomDockWidgetArea, dock)
dock.set_auto_hide_enabled(True)
dock.collapse_auto_hide()
dock.reveal_auto_hide()
```

#### 不同缩放比例的显示器

`Dialog`、`FloatingPanel` 与浮动的 `AutoHideDockWidget` 默认随显示器调整。宿主可以为自己的
顶层窗口单独启用 `set_screen_adaptation(window)`。在窗口创建后调用即可，不会提前
创建窗口句柄。传入 `False` 停用并解除监听。

```python
from InstructionX_UIKit import set_screen_adaptation

set_screen_adaptation(window)
```

系统负责拖动和窗口贴靠。切换屏幕、缩放比例或工作区后，组件根据当前屏幕可用区和
窗口边框校正逻辑尺寸。可用区较小时暂时缩小，返回宽屏后恢复原尺寸。调用方设置的
最小尺寸、布局恢复和主动调整大小优先。最大化、全屏、最小化期间不改写窗口。
窗口可保留跨屏放置，系统窗口管理器决定最终位置。

多窗口工作区使用 `WorkspaceWindowManager` 管理宿主提供的顶层 QWidget。布局模型
保存窗口 ID、工作区 ID、屏幕名称、几何和可见状态。`WindowPlacement.geometry`
沿用含系统边框的桌面逻辑坐标。Dock 浮动几何和 `FloatingPanel.geometry_state()`
记录客户区。恢复时先按屏幕名称定位，找不到时依次尝试快照左上角所在屏幕和主屏幕。
Qt 提供系统边框尺寸后，按屏幕可用区校正窗口外框。若宿主最小尺寸大于可用区，
优先保留标题栏和左上角。最终屏幕位置受系统窗口管理器约束。

```python
from InstructionX_UIKit import WorkspaceWindowManager

windows = WorkspaceWindowManager("main")
windows.register_window("inspector", inspector_window)
snapshot = windows.save_layout()
diagnostics = windows.restore_layout(snapshot)
```

窗口数据可以交给宿主自己的配置存储。现有 `LayoutPersistence` 专门处理
`WorkspaceLayout` 面板快照，窗口快照按 `WorkspaceWindowLayout.to_dict()` 写入
同一类 JSON 配置即可。缺失窗口只返回诊断，不会阻止其余窗口恢复。

通过 `split_panel()` 建立的拆分关系会写入 `WorkspaceLayout.split_tree`，
随布局快照一起保存。`restore_layout()` 会先恢复面板区域和标签组，再按快照中的
面板 ID 与方向重建拆分。快照中的面板缺失或关系无效时只返回诊断。

在所有 Dock 都由当前管理器托管的窗口中，`save_layout()` 还会在 JSON 的可选
`dock_state` 字段中保存 Qt 窗口状态。这样可恢复手动拖动产生的嵌套分栏、宽高和当前标签。
快照只应来自可信的宿主配置。状态上限为 1 MiB，包含校验信息。旧快照、损坏状态、
修改过的面板位置、不同工作区或面板集合均使用结构化布局恢复。浮动窗口仍受当前屏幕约束。

Qt 的窗口状态同时包含工具栏。宿主要一起恢复它们时，为每个工具栏设置稳定、唯一的
`objectName`，并在两个调用中都传入 `include_toolbars=True`。默认保留宿主工具栏。

```python
snapshot = docks.save_layout(include_toolbars=True)
diagnostics = docks.restore_layout(snapshot, include_toolbars=True)
```

`TabWorkspace` 通过稳定 ID 管理标签顺序和关闭请求，标签内容由调用方提供。
当标签标题获得焦点时，按方向键切换，按 Delete 请求关闭当前标签。
仅启用且可见的默认关闭按钮支持该操作。长按不会连续请求关闭，
内容编辑器内的 Delete 仍交给编辑器。宿主决定是否移除标签。
普通 `Tabs` 开启默认关闭按钮后也可通过 Delete 发出 `tabCloseRequested`。

```python
from InstructionX_UIKit import TabWorkspace

tabs = TabWorkspace()
tabs.add_tab("document-1", editor_widget, "文档 1")
tabs.tab_close_requested.connect(lambda tab_id: tabs.close_tab(tab_id))
tabs.set_current_tab("document-1")
```

`PageContribution` 为宿主提供页面扩展契约。注册表只保存稳定 ID、版本、
owner、可见性／启用条件和 QWidget 工厂，页面上下文与页面实例均由宿主持有。
它不会生成 Demo 数据，也不会替宿主处理导航或业务状态。页面工厂返回的实例
可以直接交给 `TabWorkspace`。

```python
from InstructionX_UIKit import (
    PageContribution,
    PageContributionHost,
    PageContributionRegistry,
    TabWorkspace,
)
from PySide6.QtWidgets import QLabel


def build_page(context, parent):
    return QLabel(context["text"], parent)


pages = PageContributionRegistry()
pages.register(PageContribution(
    "preview", "预览", owner="host", version="1.0",
    factory=build_page,
    visible_when=lambda context: bool(context.get("enabled")),
    destroy=lambda page: page.deleteLater(),
))

tabs = TabWorkspace()
page_host = PageContributionHost(tabs, pages)
page_host.mount(
    "preview",
    {"enabled": True, "text": "宿主提供的内容"},
    select=True,
)
```

`clear_owner()` 会逐项注销指定 owner 的描述。已连接的
`PageContributionHost` 会接收注销信号，移除已挂载页面并在描述仍可用时调用
显式销毁回调。没有宿主适配器时，注册表不持有页面实例，调用方仍需自行管理
自己的对象。需要自动挂载和释放页面时，`PageContributionHost` 也会监听工作区
移除事件，在未提供显式销毁回调时调用 QWidget 的 `deleteLater()`。宿主仍需
自行决定导航和上下文更新，`refresh()` 只负责重新评估可见性和启用状态。未
注册页面、重复 ID、缺失工厂和非 QWidget 工厂返回都会给出明确诊断。

`PanelContribution` 与 `PanelContributionHost` 为 Dock 面板提供同样的宿主无关
契约。面板的停靠区域、类型、标题和窗口能力由注册描述给出，面板 QWidget、
上下文和业务数据由宿主创建并传入。工作区直接移除 Dock 时，宿主适配器会释放
对应实例。

```python
from InstructionX_UIKit import (
    DockManager,
    PanelContribution,
    PanelContributionHost,
    PanelContributionRegistry,
)
from PySide6.QtWidgets import QLabel, QMainWindow


def build_inspector(context, parent):
    return QLabel(context["text"], parent)


window = QMainWindow()
docks = DockManager(window, "main")
panels = PanelContributionRegistry()
panels.register(PanelContribution(
    "inspector", "属性", owner="host", area="right",
    factory=build_inspector,
    destroy=lambda panel: panel.deleteLater(),
))
panel_host = PanelContributionHost(docks, panels)
panel_host.mount("inspector", {"text": "宿主提供的属性内容"})
```

`PanelContributionRegistry.clear_owner()` 会逐项注销描述。已连接的
`PanelContributionHost` 会同步移除对应 Dock，并调用显式销毁回调。宿主也可以
直接使用宿主的 `clear_owner()` 先移除实例，再注销注册描述。重复 ID、非法停靠
区域、缺失工厂和非 QWidget 工厂返回都会给出明确诊断。

`CommandContribution` 与 `CommandContributionHost` 将命令元数据和宿主执行回调
组合为统一扩展契约。命令注册表仍由 UIKit 管理，执行上下文和实际业务操作由
宿主提供。可见性为假时命令不会挂载，启用条件会同步到 `CommandSpec.enabled`。

```python
from InstructionX_UIKit import (
    CommandContribution,
    CommandContributionHost,
    CommandContributionRegistry,
    CommandRegistry,
)


def save(context):
    context["document"].save()


contributions = CommandContributionRegistry()
contributions.register(CommandContribution(
    "save", "保存", owner="host", category="文件", shortcut="Ctrl+S",
    execute=save,
))
commands = CommandRegistry()
command_host = CommandContributionHost(commands, contributions)
command_host.mount("save", {"document": document})
commands.execute("save")
```

命令宿主的 `refresh()` 会重新评估可见性和启用条件，`clear_owner()` 只移除
目标 owner 已挂载的命令。宿主卸载扩展时应先清理命令实例，再注销贡献描述。
命令回调、文档对象和业务数据始终属于宿主程序。

`NavigationContribution` 与 `NavigationContributionHost` 将导航项挂载到
`NavMenu`。导航分组、图标、上下文和选中后的激活回调由宿主提供，宿主适配器
只同步可见性、启用状态和实例生命周期。

```python
from InstructionX_UIKit import (
    NavigationContribution,
    NavigationContributionHost,
    NavigationContributionRegistry,
)
from InstructionX_UIKit.components import NavMenu


def open_page(context):
    context["workspace"].set_current_tab(context["tab_id"])


navigation = NavigationContributionRegistry()
navigation.register(NavigationContribution(
    "editor", "编辑器", owner="host", group="工作区",
    activate=open_page,
))
menu = NavMenu()
navigation_host = NavigationContributionHost(menu, navigation)
navigation_host.mount("editor", {"workspace": workspace, "tab_id": "editor"})
```

`refresh()` 会重新评估导航项的可见性和启用状态，`clear_owner()` 只移除指定
owner 已挂载的导航项。导航回调、工作区对象和页面业务状态属于宿主程序。

`MenuContribution` 与 `MenuContributionHost` 将宿主提供的 `QMenu` 工厂挂载到
`QMenuBar`。菜单中的 QAction、快捷键、业务回调和上下文均由宿主处理，宿主
适配器只同步菜单可见性、启用状态和生命周期。

```python
from InstructionX_UIKit import (
    MenuContribution,
    MenuContributionHost,
    MenuContributionRegistry,
)
from PySide6.QtWidgets import QMenu, QMenuBar


def build_file_menu(context, parent):
    menu = QMenu(parent)
    menu.addAction(context["open_action"])
    menu.addAction(context["save_action"])
    return menu


menus = MenuContributionRegistry()
menus.register(MenuContribution(
    "file", "文件", owner="host", factory=build_file_menu,
))
menu_host = MenuContributionHost(QMenuBar(), menus)
menu_host.mount("file", {
    "open_action": open_action,
    "save_action": save_action,
})
```

`refresh()` 会重新评估菜单可见性和启用状态，`clear_owner()` 只移除指定 owner
已挂载的菜单。菜单内容和业务 QAction 始终属于宿主程序。

`ContextMenuContribution` 与 `ContextMenuContributionHost` 用于把宿主提供的
`QMenu` 工厂挂载到任意 `QWidget`。宿主上下文通过 `ContextMenuRequest.context`
传入，菜单工厂还可以读取触发控件、局部坐标、全局坐标和触发原因。UIKit 只
负责拦截 Qt 上下文菜单事件、创建和释放菜单，不保存业务数据，也不创建业务
动作。挂载点原本的 `contextMenuPolicy` 会在卸载时恢复。

```python
from InstructionX_UIKit import (
    ContextMenuContribution,
    ContextMenuContributionHost,
    ContextMenuContributionRegistry,
)
from PySide6.QtWidgets import QMenu


def build_row_menu(request, parent):
    menu = QMenu(parent)
    menu.addAction(request.context["open_action"])
    return menu


menus = ContextMenuContributionRegistry()
menus.register(ContextMenuContribution(
    "row", "行操作", owner="host", factory=build_row_menu,
))
menu_host = ContextMenuContributionHost(menus)
menu_host.mount("row", table, {"open_action": open_action})
```

`refresh()` 更新挂载点的宿主上下文，`clear_owner()` 按 owner 移除挂载。
上下文菜单的显示、启用状态和释放回调均可根据 `ContextMenuRequest` 处理。

`ToolbarContribution` 与 `ToolbarContributionHost` 将宿主提供的 `QToolBar` 工厂
挂载到 `QMainWindow` 的指定工具栏区域。工具按钮、动作、快捷键和业务状态均
由宿主提供，适配器只负责区域、可见性、启用状态和生命周期。

```python
from InstructionX_UIKit import (
    ToolbarContribution,
    ToolbarContributionHost,
    ToolbarContributionRegistry,
)
from PySide6.QtWidgets import QMainWindow, QToolBar


def build_tools(context, parent):
    toolbar = QToolBar(parent)
    toolbar.addAction(context["save_action"])
    return toolbar


window = QMainWindow()
toolbars = ToolbarContributionRegistry()
toolbars.register(ToolbarContribution(
    "main", "主工具栏", owner="host", area="top", factory=build_tools,
))
toolbar_host = ToolbarContributionHost(window, toolbars)
toolbar_host.mount("main", {"save_action": save_action})
```

`refresh()` 会重新评估工具栏可见性和启用状态，`clear_owner()` 只移除指定
owner 已挂载的工具栏。工具按钮和业务动作始终属于宿主程序。

各类 Contribution Registry 的 `unregister()` 和 `clear_owner()` 都会发出注销
信号。已连接的宿主适配器会同步移除对应的页面、面板、命令、导航项、菜单或
工具栏，并执行可用的销毁回调。注册表不持有未挂载实例，宿主仍负责自己的
上下文和业务资源。

`PropertyEditorContribution` 与 `PropertyEditorContributionHost` 为属性编辑器
Dock 提供独立的扩展契约。属性编辑器的条目、选择对象、校验和写回逻辑均由
宿主上下文及 QWidget 工厂提供。UIKit 不读取对象反射，也不保存属性数据。

```python
from InstructionX_UIKit import (
    DockManager,
    PropertyEditorContribution,
    PropertyEditorContributionHost,
    PropertyEditorContributionRegistry,
)
from PySide6.QtWidgets import QLabel, QMainWindow


def build_property_editor(context, parent):
    return QLabel(context["text"], parent)


window = QMainWindow()
docks = DockManager(window, "main")
editors = PropertyEditorContributionRegistry()
editors.register(PropertyEditorContribution(
    "selection", "选择属性", owner="host", area="right",
    property_type="selection", factory=build_property_editor,
))
property_host = PropertyEditorContributionHost(docks, editors)
property_host.mount("selection", {"text": "宿主提供的属性"})
```

`PropertyEditorContributionHost.refresh()` 会重新评估属性编辑器的可见性和启用状态，
宿主的 `clear_owner()` 只移除已挂载实例。注册表的 `clear_owner()` 会通知已
连接的宿主，使其同步卸载 Dock 并调用显式销毁回调。没有宿主适配器时，注册表
不持有属性编辑器实例。重复 ID、非法停靠区域、缺失工厂和非 QWidget 工厂返回
都会给出明确诊断。

`EditorContribution` 与 `EditorContributionHost` 为编辑器标签页提供独立的
扩展契约。`editor_type` 和 `language` 是供宿主识别的元数据，文档模型、文本
内容、保存动作和业务状态都由宿主上下文与工厂处理。

```python
from InstructionX_UIKit import (
    EditorContribution,
    EditorContributionHost,
    EditorContributionRegistry,
    TabWorkspace,
)


def build_editor(context, parent):
    return context["widget_factory"](parent)


tabs = TabWorkspace()
editors = EditorContributionRegistry()
editors.register(EditorContribution(
    "document", "文档", owner="host", editor_type="text",
    language="markdown", factory=build_editor,
))
editor_host = EditorContributionHost(tabs, editors)
editor_host.mount("document", {"widget_factory": make_editor}, select=True)
```

编辑器宿主会把稳定 ID、编辑器类型和语言写入实例动态属性
`uikeditorid`、`uikeditortype` 和 `uiklanguage`，并在标签被工作区移除时调用
显式销毁回调或 `deleteLater()`。`refresh()` 会同步可见性和启用状态，
`clear_owner()` 只移除已挂载实例。上下文、编辑器数据和保存逻辑始终属于宿主
程序。

`PaintContribution` 为非 QWidget 绘制提供宿主无关的扩展契约。注册表只保存
稳定 ID、层级、可见性／启用条件和 QPainter 回调。`PaintContributionHost` 会在
目标 QWidget 上方创建透明且鼠标穿透的绘制图层，按 `z_index` 顺序调用回调。
目标控件、上下文和绘制数据由宿主提供，回调不得保存 QPainter 或执行业务流程。

```python
from PySide6.QtGui import QPen
from InstructionX_UIKit import (
    PaintContribution,
    PaintContributionHost,
    PaintContributionRegistry,
)
from InstructionX_UIKit.theme import T


def paint_marker(painter, rect, context):
    painter.save()
    try:
        painter.setPen(QPen(context["color"], 2))
        painter.drawLine(rect.left(), rect.center().y(),
                         rect.right(), rect.center().y())
    finally:
        painter.restore()


registry = PaintContributionRegistry()
registry.register(PaintContribution(
    "selection-marker", "选中标记", owner="host", z_index=20,
    paint=paint_marker,
))
paint_host = PaintContributionHost(
    chart_widget,
    registry,
    {"color": T("color.primary")},
)
```

宿主可以通过 `set_context()` 替换绘制上下文，通过 `clear_owner()` 或
`unregister()` 移除贡献。主题和令牌变化会请求图层重绘。绘制图层使用
QWidget／QPainter，不指定 OpenGL 或其他平台图形 API，Chart 和 Blueprint 的
QRhi 后端仍由 Qt 自动选择。

Demo 仓库还提供 `demo.standalone_host.create_standalone_host()` 作为独立
PySide6 宿主示例。它只依赖 UIKit 的公开 Contribution API 和 PySide6，页面、
Dock、命令、菜单与工具栏的上下文仍由宿主提供，不依赖 InstructionX 主窗口或
业务服务。该模块属于 Demo，不会被打包进 Kit 运行时。

```python
from demo.standalone_host import create_standalone_host

window = create_standalone_host()
window.show()
```

<a id="component-workbench"></a>

#### 组合工作台

运行 `uv run --no-sync main.py`，打开「扩展与集成 → 组合工作台」。选择「中文」或
「English」，点击「打开组合工作台」。下方的「运行示例」也会打开同一个窗口。
选择「完整脚本」可以复制整套示例，使用已安装 UIKit 的 Python 环境独立运行。

按宣传片 00:33 起的操作，可以体验一次完整的布局调整。

1. 在「预览」中拖动滑杆，把进度从 47% 调到 77%。圆环、进度条、右侧属性值和底部 Python 用法会同步更新。在「属性面板」中调整圆环直径、线宽和状态颜色，或切换只读状态。
2. 拖动「属性面板」的标题栏，把它移出主窗口。也可以双击标题栏切换浮动和停靠。此时中央预览区会随可用空间变宽。
3. 切到「图表」查看柱状图、环形图、雷达图和桑基图。再切到「蓝图」拖动节点。左侧组件列表中还可以试用按钮、开关、树形列表、数据表格和代码编辑器。
4. 在工作台内按 `Ctrl+K`，搜索「恢复默认布局」（英文为 `Restore default layout`）并回车，或直接按 `Ctrl+1`。属性面板重新停靠，窗口回到「预览」，进度仍为 77%。

用 `Ctrl+S` 记录当前窗口的面板位置、标签顺序、所选页面和分隔条位置，按
`Ctrl+2` 恢复。首次保存之前，`Ctrl+2` 会打开属性面板浮动的预览布局。
布局记录只在当前窗口内有效。恢复布局不会覆盖进度、蓝图节点位置或编辑器草稿。

也可以在仓库根目录直接启动工作台。

```powershell
uv run --no-sync python -m demo.showcase_main
uv run --no-sync python -m demo.showcase_main --english
```

`demo/workbench/window.py` 中的 `ComponentWorkbench` 用 `WorkspaceView` 组织标签和底部面板，
由 `DockManager` 管理左右面板，通过 `PageContributionHost` 挂载图表页。
示例数据、命令回调和布局记录都由 Demo 提供。原来的集成示例仍可用
`uv run --no-sync python -m demo.showcase_main --classic` 单独启动。

#### 浮动面板

`FloatingPanel` 提供无模态浮动容器，内容和几何持久化由调用方管理。

```python
from InstructionX_UIKit import FloatingPanel

panel = FloatingPanel("属性", property_widget)
panel.restore_geometry((120, 120, 480, 360))
panel.show_panel()
```

恢复几何时会限制在目标屏幕的可用区域内。宿主可以传入 `QScreen`，适配多屏
布局和屏幕工作区变化。

```python
panel.restore_geometry(saved_geometry, screen=window.screen())
```

`FocusManager` 为宿主统一维护多个 QWidget 的焦点顺序，并提供前后导航。
`DragDropManager` 只处理宿主注册的 MIME 类型和原始字节，不解析文件或业务对象。
`ClipboardManager` 统一访问 Qt 系统剪贴板，支持文本和 MIME 原始字节。
`UndoRedoManager` 管理宿主提供的有限容量命令历史，不持有或解析业务状态。

```python
from InstructionX_UIKit import ClipboardManager, DragDropManager, FocusManager

focus = FocusManager(workspace)
focus.set_focus_order((search_box, table, editor))
focus.focus_next()

drop = DragDropManager(editor)
drop.register("application/x-uikit-node", on_node_drop)
clipboard = ClipboardManager()
clipboard.set_data("application/x-uikit-node", b"...", text="节点")

from InstructionX_UIKit import UndoRedoCommand, UndoRedoManager

history = UndoRedoManager(limit=100)
history.execute(
    UndoRedoCommand(
        "修改标题",
        undo=restore_old_title,
        redo=apply_new_title,
    )
)
history.undo()
```

``on_node_drop`` 接收 `DragDropPayload`，由宿主决定字节载荷的格式和业务处理。
管理器会在关闭时移除事件过滤器并恢复目标控件原有的拖放状态。
`execute()` 会先调用 `redo` 再登记命令，`record()` 适用于宿主已经完成状态变更的情况。
撤销或重做回调抛出异常时，历史栈保持不变；超出 `limit` 的最旧命令会被丢弃。

`CommandRegistry` 只管理命令元数据和调用方提供的回调，快捷键冲突可以在
绑定到宿主窗口前统一诊断。

```python
from InstructionX_UIKit import CommandRegistry, CommandSpec

commands = CommandRegistry()
commands.register(
    CommandSpec("save", "保存", category="文件", shortcut="Ctrl+S"),
    callback=save_document,
)
commands.execute("save")
conflicts = commands.shortcut_conflicts()
```

调用方可以使用 `set_enabled()` 更新命令状态。状态实际变化时会发出
`changed(command_id)`，`ShortcutManager` 和 `CommandPalette` 会自动刷新绑定与
结果列表；重复设置相同状态不会重复通知。

快捷键绑定由 `ShortcutManager` 连接到宿主 QWidget，冲突命令会全部跳过并
通过 `conflicts` 和 `conflict_detected` 提供诊断。

```python
from InstructionX_UIKit import ShortcutManager

shortcuts = ShortcutManager(window, commands)
shortcuts.refresh()
```

`CommandPalette` 复用同一个命令注册表，搜索结果只来自宿主注册的命令。
搜索框内使用上下方向键可以移动到可用命令，按 Enter 执行并关闭，按 Esc 取消。
命令列表更新后按稳定 ID 保留仍可执行的当前项。没有可用命令时 Enter 不触发操作。

```python
from InstructionX_UIKit import CommandPalette

palette = CommandPalette(commands, window)
palette.command_selected.connect(lambda command_id: print("已执行", command_id))
palette.open_palette()
```

`BottomPanel` 和 `WorkspaceView` 提供中心标签区与可选底部面板的组合容器。
底部内容、标题和面板业务状态均由调用方提供，工作区只负责 QWidget 所有权、
可见性和分隔条尺寸。

```python
from PySide6.QtWidgets import QLabel
from InstructionX_UIKit import WorkspaceView

workspace = WorkspaceView()
workspace.tab_workspace.add_tab("document-1", editor_widget, "文档 1")
workspace.set_bottom_panel(QLabel("由调用方提供的日志内容"), "输出")
workspace.bottom_panel_visibility_changed.connect(print)
snapshot = workspace.splitter_sizes()
workspace.restore_splitter_sizes(snapshot)
```

恢复时单个损坏面板会被跳过并记录在 `diagnostics`，未知布局版本会明确拒绝，
避免用错误 Schema 覆盖工作区。

## 6. 动画用法

### 6.1 属性类动画（`InstructionX_UIKit/anim/property.py`，28 个预设）

统一约定：`from InstructionX_UIKit.anim import property as animp`，调用即启动并返回动画句柄（已 parent 到目标，可 `stop()`）；公共参数 `duration`（ms 或 DURATION 键名）、`easing`（QEasingCurve.Type 或 EASING 键名）、`loops`。

```python
from InstructionX_UIKit.anim import property as animp
animp.fade_in(widget)                                   # 透明度 0→1（normal/standard）
animp.fade_out(widget, hide=True)                       # 淡出后 setVisible(False)
animp.slide_in(panel, direction="right", distance=120)  # 从右侧滑入（建议无活动布局）
animp.zoom_in(dialog_card, from_scale=0.85)             # 缩放进入 + 淡入
animp.spring_pop(badge)                                 # OutBack 弹性弹出
animp.badge_pop(unread_badge)                           # 角标从 0 弹入
animp.stagger_in(card_box, interval=80)                 # 子控件依次淡入上移
animp.blur_in(hero_image, radius=24)                    # 模糊→清晰
animp.mask_reveal(banner, direction="circle")           # 遮罩揭示：right/left/down/up/circle
animp.hover_lift(card, dy=4)                            # 悬停上浮 + 阴影（装事件过滤器）
h = animp.button_morph_loading(submit_btn); h.restore() # 按钮收缩为方块呼吸；restore() 还原
animp.ripple(primary_btn)                               # 点击涟漪叠加层
animp.clear_ripple(primary_btn)                         # 清除涟漪滤镜与叠加层（演示重放 / 场景重置用）
animp.switch_toggle(switch_btn)                         # 按压回弹 + 切换选中态
animp.pulse(icon, loops=3)                              # 心跳缩放
animp.bounce(ok_icon)                                   # 弹跳（OutBounce）
animp.swing(bell_icon, angle=12)                        # 摇摆衰减
animp.shake(password_edit)                              # 水平抖动（表单错误反馈）
animp.flash_highlight(row, times=2)                     # 高亮闪烁（默认 warning 色）
animp.float_loop(tip_card)                              # 无限上下漂浮
glow = animp.pulse_glow(avatar)                         # 只读头像的辉光呼吸，glow.stop() 停止
animp.breathing(tip_label)                              # 透明度呼吸
animp.gradient_flow(panel, colors=["#3F5E8C", "#3E7E5F"])  # 背景渐变流动（无限循环，用 anim.restore() 还原）
animp.gradient_text_flow(title_label)                   # 文字逐字渐变流动
animp.cross_fade(stacked, index=1)                      # 页面交叉淡化（或 a 淡出 b 淡入）
animp.page_transition(stacked, 1, kind="slide")         # QStackedWidget 切页 fade/slide
animp.slide_transition(panel_a, to=panel_b)             # 两控件间滑动过渡
animp.container_morph(card, size=(320, 200), radius=12) # 尺寸/圆角变形
animp.shared_element(thumb, to_widget=detail_slot)      # 共享元素从 A 几何飞到 B
```

#### 辉光和悬停投影

`pulse_glow()` 默认以 1600 毫秒为周期，在 8 到 28 个逻辑像素之间改变半径。省略 `color` 时光晕跟随主题主色，传入的颜色会保留自身的透明度。需要更宽的光晕时，可用 `max_blur=60`，并在父容器四边各留出 64 个逻辑像素，避免被裁切。

传入 `loops=0` 时不会播放，也不会隐藏原控件。播放中调用 `glow.setLoopCount(0)` 会立即停止并还原。默认的独立无限循环在切页、窗口隐藏或最小化时暂停，重新显示后从原进度继续。手动暂停的辉光会保持暂停，隐藏时调用 `resume()` 会等到显示后再继续。有限次数的动画仍按原有时序运行。把循环辉光加入动画组后，由组接管计时，调用 `group.start()` 开始播放，组停止时还原原控件。

辉光期间显示控件快照，原控件隐藏且无法点击。主题、尺寸或屏幕像素比变化时会更新快照，普通内容变化不会逐帧采集。需要持续响应点击的按钮可用 `lift = animp.hover_lift(button, dy=4, shadow_to="md")`，用 `lift.uninstall()` 移除。布局重排时，光晕和上浮点击区跟随目标控件，外围投影允许点击相邻按钮。

### 6.2 自绘类动画（`InstructionX_UIKit/anim/painted.py`，24 个控件）

使用 `from InstructionX_UIKit.anim.painted import Xxx` 导入自绘动画控件。
默认循环的控件在显示时开始计时。切页和窗口最小化会暂停计时，回到页面后从原进度继续。
调用方主动暂停的动画由调用方恢复。在隐藏期间调用 `stop()` 后，再次显示也会保持停止。

```python
from InstructionX_UIKit.anim.painted import SpinnerArc, LikeBurstButton, MagneticButton, CheckDraw
from InstructionX_UIKit.anim.painted import BouncingDots, SkeletonShimmer, Shimmer, ProgressStriped
from InstructionX_UIKit.anim.painted import ParallaxArea, ScrollReveal, HorizontalScrollStrip, StickyHeader
from InstructionX_UIKit.anim.painted import ScrollProgressBar, ScrollStoryArea, MarqueeLabel, FluidBackground
from InstructionX_UIKit.anim.painted import TypewriterLabel, TextDecodeLabel, NumberRollLabel
from InstructionX_UIKit.anim.painted import LetterStaggerLabel, CardTilt, CubeRotator, FlipCard, CoverFlow

SpinnerArc(size=32, speed=10.0)                          # 旋转圈加载
LikeBurstButton(size=44)                                 # 点赞心形 + 粒子爆裂
MagneticButton(text="hover 我", max_offset=8.0)          # 磁吸跟随鼠标
ck = CheckDraw(size=28); ck.start()                      # 对勾逐笔描绘；start() 重播
BouncingDots(count=3, diameter=8)                        # 跳动的点（输入中暗示）
SkeletonShimmer()                                        # 骨架屏微光扫过
Shimmer(overlay=True)                                    # 任意区域微光（可作覆盖层）
ProgressStriped(value=0.6, height=10)                    # 条纹流动进度条
pa = ParallaxArea(); pa.addLayer(label, factor=0.5)      # 视差滚动容器，factor 越小越慢
ScrollReveal(content=page, threshold=0.85)               # 子控件入视口渐显
HorizontalScrollStrip(items=["苹果", "香蕉", "橙子"])      # 纯文本超宽时无缝循环，含控件时末尾回卷，悬停暂停
sh = StickyHeader(); sh.setHeaderWidget(bar); sh.setBody(body, cover_height=120)  # 粘性固定头
ScrollProgressBar(area=scroll_area, height=4)            # 滚动进度条
st = ScrollStoryArea(); st.addStep("第一步", "准备环境")   # 滚动驱动叙事时间线
MarqueeLabel(text="很长很长的公告文本", speed=1.6)        # 跑马灯
FluidBackground(colors=["#3F5E8C", "#3E7E5F"], blobs=3)  # 流体渐变背景
TypewriterLabel(text="逐字打出这段话", interval=60)       # 打字机
TextDecodeLabel(text="解码这段文字")                      # 乱码→明文解码
nr = NumberRollLabel(value=0, decimals=0, prefix="¥"); nr.setValue(12800)   # 数字滚动 count-up
LetterStaggerLabel(text="逐字进场标题")                   # 字符依次淡入上浮
tilt = CardTilt(content=card, max_angle=10.0)            # 鼠标 3D 透视倾斜
tilt.set_shadow("md")                                    # 底部柔影随卡片底边移动
CubeRotator(front="正面", side="侧面")                    # 立方体两面旋转
FlipCard(front="正面", back="背面")                       # 点击翻转 180°；flip() 编程翻转
CoverFlow(items=["一月", "二月", "三月", "四月", "五月"])   # 立体透视轮播（条目标题）
```

`CardTilt.set_shadow()` 可选 `"sm"`、`"md"`、`"lg"` 三档柔影，传入 `None` 可关闭。未调用时沿用经典椭圆，可通过 `"classic"` 切回。Demo 的「自绘动画」页默认展示中档柔影。

## 7. 图表用法（InstructionX_UIKit.charts 原生引擎）

`InstructionX_UIKit.charts` 提供 QWidget 接口和 ECharts 风格的 option。真实窗口默认用 `QCanvasPainterWidget` 直接绘制，Qt 通过 QRhi 自动选择平台后端。图表不依赖 WebView、JavaScript 或 QtCharts。默认配色来自主题令牌，支持亮暗切换。[图表开发指南](CHARTS.md)按 12 个类别索引 53 种二维系列、14 种三维基础系列、37 种组合和 16 项配套。需要独立三维控件与视角导航器时，从 `InstructionX_UIKit.charts.three` 导入 `Chart3DWidget` 和 `ChartViewNavigator`。下面以原有系列为例，更多输入格式和组合写法可从图鉴直达 Demo 源码。

### 7.1 快速上手

```python
from InstructionX_UIKit.charts import ChartWidget

chart = ChartWidget(parent)
chart.set_option({                          # 全量设置（ECharts 风格 dict）
    "title": {"text": "月度销量"},
    "tooltip": {"trigger": "axis"},
    "legend": {"show": True},               # 点击图例切换系列显隐
    "xAxis": {"type": "category", "data": ["1月", "2月", "3月", "4月", "5月", "6月"]},
    "yAxis": {"type": "value", "name": "件"},
    "series": [
        {"type": "bar", "name": "线下门店", "data": [120, 132, 101, 134, 156, 230],
         "stack": "总量", "barWidth": 0.6, "barBorderRadius": 3},
        {"type": "bar", "name": "线上商城", "data": [220, 182, 191, 234, 290, 330],
         "stack": "总量", "barWidth": 0.6, "barBorderRadius": 3},
    ],
})
# series 列表整体替换。保留两组配置，只改第一组的数值并播放过渡。
series = chart.option()["series"]
series[0]["data"] = [130, 120, 150, 160, 170, 240]
chart.update_option({"series": series})

# 后续只替换单个系列的数据窗口，可直接按名称更新。
chart.set_stream_data([135, 124, 153, 162, 175, 245], series="线下门店")
```

- `set_option(option)`：全量替换并播放入场动画；`update_option(option)`：dict 深合并、list 替换，数据变化自动插值过渡。
- 改一项配置用 `chart.update_series("线下门店", {"barWidth": 0.5})`。新图可用 `ChartWidget.validate_option(option)` 预检，再通过 `set_option` 挂载。用 `chart.export_data("raw")` 读取原始数据，或用 `chart.save_png("chart.png", size=(960, 540), dpr=2)` 导出图片。
- option 可显式设置 `schema_version`，当前版本为 `1`；省略时按当前版本处理，非法、过期或未来版本会抛出 `ValueError`，避免把不兼容的模型静默交给渲染器。
- `chart.option()` 取当前 option 拷贝；`chart.anim.set_progress(1.0)` 直接跳到动画末帧（截图 / 测试用）。
- 配色：默认调色板实时取主题令牌（`color.primary / success / warning / danger / …`）；option 顶层 `"color": ["#...", ...]` 可覆盖。
- 通用键：`title`（text/subtext/left）、`legend`（show/orient）、`tooltip`（trigger: item/axis）、`grid`（left/right/top/bottom 边距）。
- 类别轴上使用 `tooltip: {"trigger": "axis"}` 时，折线和散点按实际类别匹配。标量序列使用原始下标，稀疏点对可提供类别名或从 0 开始的全量类别下标。当前类别缺少该系列的点时，提示框省略这一行。
- 数值轴上的折线和散点按鼠标附近的原始横坐标取值。横坐标相同的系列可以合并显示。使用 `[x, y]` 数据时，提示值来自该点原始的 `y`，适用于非等距、倒序和缩放后的数据。

需要在没有 QWidget 的环境中准备和验证图表配置时，可以使用 `ChartOptionModel`。
它只保存调用方传入的 option 快照，不创建控件、不生成数据，也不处理业务逻辑。
模型的 `option_changed` 信号可以由宿主连接到 `chart.set_option`，或者由宿主自行
把快照交给其他渲染器。

```python
from InstructionX_UIKit.charts import ChartOptionModel

model = ChartOptionModel({"series": [{"type": "line", "data": [1, 3, 2]}]})
chart.set_option_model(model)       # 建立模型与渲染控件的双向同步
model.update_option({"title": {"text": "由宿主提供的标题"}})
```

### 7.2 直角坐标系列（grid / 平行 / 日历）

```python
# line 折线：smooth / areaStyle / step / showSymbol / lineStyle
{"type": "line", "name": "北京", "smooth": True, "areaStyle": {"opacity": 0.18},
 "data": [2, 5, 11, 19, 25, 29, 31, 30, 26, 19, 10, 4]}

# pictorialBar 象形柱：symbol(rect/circle/pin) / symbolRepeat / symbolSize
{"type": "pictorialBar", "name": "年降雨量", "symbol": "circle",
 "symbolRepeat": True, "symbolSize": 12, "data": [580, 1200, 1800, 1950, 1450, 950]}

# scatter 散点：symbolSize 固定值，或数据带第三维时按第三维 6~24px 映射
{"type": "scatter", "name": "城市天气样本",
 "data": [[25.3, 62.0, 80], [31.2, 78.5, 42]]}        # [气温, 湿度, AQI]

# effectScatter 涟漪散点：QTimer 驱动扩散圆
{"type": "effectScatter", "name": "湾区样本点", "symbolSize": 12,
 "rippleEffect": {"period": 3, "scale": 2.6}, "data": [[-122.28171, 37.87727], [-121.9912, 37.55633]]}

# candlestick K线（OHLC，红涨绿跌，colorUp/colorDown 可覆盖）
{"type": "candlestick", "name": "示例股价",
 "data": [[12.0, 13.2, 11.5, 13.8], [13.2, 12.6, 12.1, 13.9]]}   # [开, 收, 低, 高]

# boxplot 箱线：[min, Q1, 中位, Q3, max]
{"type": "boxplot", "name": "加班工时", "data": [[4.2, 8.5, 12.0, 18.3, 30.1]]}

# heatmap 热力（grid）：[x下标, y下标, 值]；配合顶层 visualMap 或默认主题色带
{"xAxis": {"type": "category", "data": ["8时", "10时", "12时"]},
 "yAxis": {"type": "category", "data": ["周一", "周二"]},
 "visualMap": {"min": 0, "max": 120, "inRange": {"colors": ["#EBEFF5", "#3F5E8C"]},
               "orient": "vertical"},
 "series": [{"type": "heatmap", "name": "客流量",
             "data": [[0, 0, 58], [1, 0, 96], [2, 1, 77]]}]}

# heatmap 热力（日历）：coordinateSystem: "calendar"，数据 [日期, 值]
{"calendar": {"year": 2026, "cellSize": "auto"},
 "series": [{"type": "heatmap", "name": "代码提交", "coordinateSystem": "calendar",
             "data": [["2026-01-05", 3], ["2026-06-01", 9], ["2026-12-31", 5]]}]}

# parallel 平行坐标：parallelAxis 定义维度，每行数据一条折线穿轴
{"parallelAxis": [{"name": "语文", "min": 40, "max": 100}, {"name": "数学"}],
 "series": [{"type": "parallel", "name": "学生成绩",
             "data": [[82, 90], [66, 78]]}]}

# themeRiver 主题河：[[时间, 值, 系列名], ...]，流带平滑 + 居中基线
{"series": [{"type": "themeRiver", "name": "话题热度",
             "data": [["2026-01", 16, "新机发布"], ["2026-01", 24, "系统更新"],
                      ["2026-02", 22, "新机发布"], ["2026-02", 18, "系统更新"]]}]}
```

### 7.3 层级占比系列

```python
# pie 饼 / 环形 / 南丁格尔玫瑰；label.position: outside/inside/center（中心总计）
{"type": "pie", "name": "部门预算", "radius": ["42%", "72%"], "roseType": "radius",
 "label": {"show": True, "position": "outside"},
 "data": [{"name": "研发", "value": 420}, {"name": "市场", "value": 260}]}

# radar 雷达：indicator 定义维度，多系列各一个多边形
{"type": "radar", "name": "产品评估", "shape": "polygon", "splitNumber": 5,
 "indicator": [{"name": "功能", "max": 100}, {"name": "性能", "max": 100}],
 "areaStyle": {"opacity": 0.22},
 "data": [{"name": "本季度", "value": [82, 90]}, {"name": "上季度", "value": [70, 78]}]}

# gauge 仪表盘：min/max、progress 进度弧、axisLine 分段色、pointer、detail
{"type": "gauge", "name": "季度目标完成率", "min": 0, "max": 100,
 "data": [{"name": "完成率", "value": 72}],
 "progress": {"show": True, "width": 10},
 "axisLine": {"lineStyle": {"width": 10, "color": [[0.6, "#3FA46A"], [1.0, "#E64545"]]}},
 "pointer": {"show": True, "length": "62%"}, "detail": {"show": True}}

# funnel 漏斗：sort / gap / label.position(outer/inside)
{"type": "funnel", "name": "注册转化", "sort": "descending", "gap": 2,
 "data": [{"name": "访问落地页", "value": 100}, {"name": "点击注册", "value": 64}]}

# sunburst 旭日：层级 data，value 缺省累计子级
{"type": "sunburst", "name": "营收构成", "radius": ["18%", "92%"],
 "label": {"show": True, "minAngle": 8},
 "data": [{"name": "硬件", "children": [{"name": "手机", "value": 46},
                                        {"name": "平板", "value": 22}]}]}

# treemap 矩形树图（squarified）：breadcrumb / gapWidth / label
{"type": "treemap", "name": "存储占用", "gapWidth": 1, "breadcrumb": {"show": True},
 "data": [{"name": "视频", "children": [{"name": "电影", "value": 46}]},
          {"name": "应用", "value": 24}]}
```

### 7.4 关系流向系列

```python
# tree 树图：orient(LR/TB)、edge(polyline/curve)、symbolSize
{"type": "tree", "name": "组织架构", "orient": "LR", "edge": "polyline",
 "data": [{"name": "总经理", "children": [{"name": "技术中心",
           "children": [{"name": "前端组"}, {"name": "后端组"}]}]}]}

# sankey 桑基：nodes/links（source/target 为名称或下标）
{"type": "sankey", "name": "能源流向", "nodeWidth": 14, "nodeGap": 10,
 "data": [{"name": "煤炭"}, {"name": "工业"}, {"name": "居民"}],
 "links": [{"source": "煤炭", "target": "工业", "value": 46},
           {"source": "煤炭", "target": "居民", "value": 12}]}

# graph 关系图：layout(force/circular)，force 可设 repulsion/seed
{"type": "graph", "name": "知识图谱", "layout": "force",
 "force": {"repulsion": 1.0, "seed": 42}, "symbolSize": 14, "label": {"show": True},
 "data": [{"name": "芯片"}, {"name": "手机"}],
 "links": [{"source": "芯片", "target": "手机"}]}

# lines 线图（grid 直角坐标下）：coords 起终点对；trailEffect 移动亮点
{"xAxis": {"type": "value", "name": "经度"}, "yAxis": {"type": "value", "name": "纬度"},
 "series": [{"type": "lines", "name": "湾区流向（模拟）",
             "lineStyle": {"width": 2, "curveness": 0.2},
             "trailEffect": {"show": True, "period": 4, "symbolSize": 5},
             "data": [{"coords": [[-122.58539, 38.12056], [-121.9912, 37.55633]]}]}]}
```

### 7.5 坐标系

除默认 grid 外还有三个坐标系，系列用 `coordinateSystem` 挂接：

```python
# polar 极坐标：angleAxis（类别/数值）+ radiusAxis
{"polar": {"shape": "polygon"},
 "angleAxis": {"type": "category", "data": ["北", "东北", "东", "东南"]},
 "radiusAxis": {"type": "value"},
 "series": [{"type": "line", "name": "风向频率", "coordinateSystem": "polar",
             "areaStyle": {"opacity": 0.2},
             "data": [["北", 12], ["东北", 8], ["东", 15], ["东南", 22]]}]}

# singleAxis 单轴：一行数值轴，系列在其上排布
{"singleAxis": {"left": 40, "right": 40, "name": "分数"},
 "series": [{"type": "scatter", "name": "期末成绩分布",
             "coordinateSystem": "singleAxis", "symbolSize": 10,
             "data": [62.5, 75.0, 88.5, 91.0]}]}

# 日历按整周换行，单元格最大边长为 18 个逻辑像素
{"calendar": {"year": 2026, "cellSize": 18, "wrap": True},
 "series": [{"type": "heatmap", "name": "每日步数(千)",
             "coordinateSystem": "calendar",
             "data": [["2026-03-08", 8], ["2026-09-21", 11]]}]}
```

默认的日历沿水平方向排列所有周。指定数字 `cellSize` 时保持固定格宽，使用
`"auto"` 时自动适配一行。窄卡片可设置 `calendar.wrap=True`。引擎按整周
换行，在可用高度内选择格宽，数字 `cellSize` 作为上限。每格至少 3 个逻辑像素，
极小视口或超长日期区间需由调用方提供足够空间。换行后 `cell_rect()`、
`map_point()` 和 `date_at()` 仍共用日期坐标，行间标题区不命中日期。

### 7.6 组件与地图

```python
# 标注（系列级）：markPoint / markLine / markArea
{"type": "line", "name": "月度均价", "data": [96, 102, 88, 115, 108, 130],
 "markPoint": {"data": [{"type": "max"}, {"type": "min"}]},
 "markLine": {"data": [{"type": "average", "name": "均值"}]},   # 或 {"yAxis": 300, "name": "警戒线"}
 "markArea": {"data": [[{"xAxis": "3月"}, {"xAxis": "5月"}]]}}

# dataZoom：slider（底部双把手）+ inside（滚轮缩放、拖拽平移），可同时存在
"dataZoom": [{"type": "slider", "start": 0, "end": 100}, {"type": "inside"}]

# brush 矩形刷选 / toolbox 工具箱（saveAsImage 导出 PNG、restore、dataZoom 开关）
"brush": {"toolbox": ["rect", "clear"], "outOfBrush": {"opacity": 0.35}}
"toolbox": {"feature": ["saveAsImage", "dataZoom", "restore"]}

# timeline 图表时间轴：options[i] 为各帧 option（切帧经 update_option 深合并，
# series 为 list 替换语义——帧内需携带完整系列定义，不能只给 data）
"timeline": {"data": ["2024", "2025", "2026"], "autoPlay": False}
"options": [{"series": [{"type": "bar", "name": "月度销量", "data": [...]}]}, ...]

# map 地图：区域多边形必须由调用方经 geo.regions 传入，Kit 不内置地图数据
{"visualMap": {"min": 0, "max": 100, "inRange": {"colors": ["#EBEFF5", "#3F5E8C"]}},
 "geo": {"regions": {"甲区": [[0, 0], [40, 0], [20, 30]]}},
 "series": [{"type": "map", "name": "区域销量", "map": "custom-map",
             "data": [{"name": "甲区", "value": 82}]}]}
# 旧金山湾样例轮廓由 Demo 程序读取，模拟数值与连线由 Demo 提供。

# graphic 绝对定位图形元素（circle/rect/text/line）
"graphic": [{"type": "text", "left": 150, "top": 48,
             "style": {"text": "水印文本", "fill": "#C78A2B", "fontSize": 14}}]
```

启用 `dataZoom` 的 `inside` 模式后，在直角坐标系绘图区内滚动可围绕指针位置缩放。绘图区外、仅配置滑块或关闭内部缩放时，未处理的滚轮事件可继续传给外层滚动区域。用 `set_option()` 替换配置后，移除的缩放组件不再响应滚轮。

时间轴、缩放条和图例会各自预留位置。使用布局管理器时，图表会按字体和已启用的操作区调整默认最小高度。宿主显式限制最小、最大或固定高度时，请给这些区域留足空间，尤其是窄窗口下的多行图例。

### 7.7 图表后端与数据来源

- 默认直接绘制。显式设置 `UIKIT_CHART_BACKEND=rhi` 时使用 QQuickView 呈现 QPainter 绘制的完整快照。离屏环境和设备不可用时支持软件绘制。宿主不需要指定具体图形 API。
- 由调用方传入数据、文案和事件处理函数。Demo 自己生成示例数据、管理采集线程，并在切页或最小化时暂停采集。图表只管理自身的动画、入图定时器和绘制。自行接入外部数据源时，调用方仍需管理生产者的暂停与关闭。
- 在仓库根目录运行 `uv run main.py`，打开「高级组件 → ChartWidget」。进入「工作台」体验监控、工程、经营、行情和科学场景，也可以运行 `uv run --no-sync python -m demo.chart_lab atlas --entry 038` 直接查看区间带。在「折线图」下选择「实测线 → 标记 → 仅首尾」，再切到「脚本」，可查看按原始行号标记起点与终点的写法。选择「全部测点」后可调整形状、直径和边框。
- 左侧「性能演示」保留「巨量数据与实时流」和「16 图同屏」。巨量数据默认在后台准备 150 万点，可选 5 万、50 万、150 万、500 万或自定点数。将视窗缩至 128 点，尝试移动取样位置并查看测点。参考绘制耗时、采样点数、流式入图频率和窗口呈现帧率分别统计。
- 图表公共契约见本节及 `InstructionX_UIKit/charts/core.py`、`series_cartesian.py`、`series_hierarchy.py` 的公开 API；可经 `register_series` / `register_component` 扩展自定义系列与组件。仓库不依赖未随发行包分发的私有 SPEC 文件。

### 7.8 实验性折线图元

主 Demo 的「高级组件 → LinePrimitiveView 折线图元」提供 5 万、150 万和 500 万点波形，
支持局部浏览、自动移动和单点脉冲写入。示例数据、分批生成和浏览节奏由 Demo 管理。
硬件路径显示最近一次顶点更新字节数，软件回退只显示实际采样数。

`LinePrimitiveView` 是独立的单序列绘制原型，只接收等间距的一维有限实数。
数据和更新时机由调用方提供。完整图表继续使用 ChartWidget，现有的
`gpuDirect`、`gpuVersion` 和默认 Canvas 路径保持原语义。

```python
from InstructionX_UIKit.charts.line_primitive import LinePrimitiveView

view = LinePrimitiveView(parent, stroke_width=2.0)
view.set_data(values)
view.set_visible_range(0, len(values))
view.update_data(start, replacement)  # 从原始下标 start 起替换，保持总长度
stats = view.render_stats()
```

每次 `set_data` 持有当前数据的一份只读副本，重设可见区间。按物理像素列
保留极值及原始下标，横坐标由下标决定，纵坐标按所选区间自动映射。
`update_data(start, values)` 只接受范围内的一维有限实数，失败时保留原数据。
更新不改变可见区间。区间外或相同数值的写入不请求新帧。小范围更新只重采样
命中的像素桶，同一帧中的多次写入会合并。纵向极值变化时重新映射全部可见点。
空序列清屏，单点居中。线宽为大于零且不超过 128 的逻辑像素数。
真实窗口通过 Qt 自动选择的 QRhi 设备更新动态顶点缓冲区并提交三角形。
`software=True`、离屏环境、初始化或渲染失败时使用相同几何的 QPainter 回退。
`backend_changed` 通知运行时回退。`render_stats()` 返回当前后端、采样点数、
顶点缓冲区资源 ID、容量、累计上传次数、顶点上传字节与绘制命令次数。
局部更新按变化的线段范围写入原顶点缓冲区。每次几何更新最多提交 32 个范围，
过于分散时合并首尾区间。新缓冲区、数据整体替换或切换范围时重新上传完整几何。
`last_upload_offset` 是最近一次几何更新的第一段字节偏移，`last_upload_bytes`
和 `last_upload_regions` 分别给出该次更新的顶点总字节和范围数。软件路径均为零。
`frame_submitted` 对应 QRhiWidget 提交信号，不代表系统最终呈现或完整图表帧率。

## 8. 大数据与实时渲染（图表引擎进阶）

本节所有能力均为**加法式扩展**：既有 `set_option` / `update_option` 语义与调用方式完全不变，
只在数据规模或刷新频率需要时才启用。

### 8.1 渲染后端：直接 Canvas、RHI 快照与软件视口

图表绘制由内部视口承载，**公共 QWidget API 不变**：

- **默认直接 Canvas**：真实窗口使用 `QCanvasPainterWidget + QRhi`，由 Qt 自动选择平台图形 API；当前 Windows 实测为 Direct3D 11，不强制 OpenGL，也不经过 QQuickWindow。
- **显式 RHI 快照回退**：设置 `UIKIT_CHART_BACKEND=rhi` / `UIKIT_BLUEPRINT_BACKEND=rhi` 使用 `QQuickView + Scene Graph` 完整快照；Canvas 能力不足时也回退到该路径。现有系列、交互、生命周期与视觉近似回归已通过，但真实 4K 性能门槛尚未通过。
- **软件视口**：offscreen／minimal 平台或 RHI 初始化失败时使用普通 QWidget，复用同一绘制体，供功能与像素回归使用。

显式 RHI 快照中，完整系列、坐标轴、组件与 tooltip 在 GUI 线程由 QPainter 生成最终帧，再通过纹理节点呈现；RHI 不等于自动加速 QPainter。默认 Canvas 复用相同布局与数据管线，以 QCanvasPainter 命令直接绘制。诊断时可设置 `UIKIT_CHART_BACKEND=raster` 强制软件参考，但不能把软件计时当作真实交换帧。旧 `UIKIT_CHART_GL`、`gl_available()`、`QOpenGLWidget` 与 VBO / GLSL 管线已移除。

```python
info = chart.capabilities()  # 在真实窗口的第一帧后查询
print(info["backend"], info["canvasActive"], info["graphicsApi"])
print(info["directCanvas"], info["fallbackReason"])
```

### 8.2 自动降采样与保真承诺

`parse_data_point` 解析标量、坐标对及其 `value` 包装。缺少纵坐标、坐标含 `NaN` 或正负无穷时返回空纵值，普通折线在该处断开，按下标取提示时不把空值显示为零。自动量程按列取有限数值，不把点径或其他维度混入纵轴。类目名称仍可使用字符串。

直角坐标折线默认在点数超过「绘图区像素宽 × 2」时自动降采样。对于标量序列和横坐标单调的数值点对，`dataZoom` 或手动设置的横轴范围决定可见区间。放大到阈值以内时，会保留窗口内每个点。两侧另外保留连接折线所需的相邻点，窗外点不参与悬停命中。

遇到缺测的像素桶会另外保留有效极值和断点，折线不会跨缺口补线。同一像素列内有多个极短片段时，仍按列限制参与绘制的点数。放大到阈值以内可查看原始片段。

降采样按可见区间内的原始下标分桶，每桶保留最低点和最高点，并按输入顺序连线。等距数据可逐列核对极值。显式横坐标允许重复或倒序，非等距数据按点数分桶。横坐标折返时保留全序列的分桶顺序，避免截断反复穿过窗口的曲线。`dataIndex` 始终指向原始序列。

```python
# 默认自动（minmax）；可显式指定方法或调整阈值系数
{"type": "line", "name": "信号", "data": ys}
{"type": "line", "name": "信号", "data": ys, "sampling": "minmax"}   # 显式指定
{"type": "line", "name": "信号", "data": ys, "samplingSafety": 2.0}  # 阈值系数（上限 4.0）
```

> **`sampling: None` 不再等于「全分辨率绘制」**。它只表示「不做额外降采样」，
> 阈值仍取 `绘图区像素宽 × samplingSafety` ——屏幕像素是**不可豁免的下限**。
> 理由既是画质也是稳定性：绘图区约 1000 像素宽时，150 万点里每列有上千个点落在
> 同一个像素列上，多出来的点**既看不到也点不到**（悬停命中同样按采样点判定），
> 而代价是实测 `layout` 2.8 秒、单帧绘制 8.8 秒——事件循环在这段时间完全不响应，
> Windows 会直接判定 AppHang 并杀掉进程。需要更密的点就把图表画大（4K 下阈值自动
> 升到 7000+），而不是关掉采样。

**大数组建议直接传 numpy 数组**：此时按**引用**持有、零拷贝，内存不翻倍；传 Python 列表
则一次性转为紧凑缓冲区。两种方式渲染结果一致。

```python
import numpy as np
ys = np.asarray(collect(), dtype=np.float64)
chart.set_option({"series": [{"type": "line", "name": "信号", "data": ys}]})
# 注意：传入后请勿原地修改该数组（图表按引用持有）
```

一维标量散点的 `large` 模式按横轴可见范围聚合。每桶的横坐标为中间点的原始下标，纵坐标为桶内均值，透明度反映点数。放大到可见点数低于或等于阈值时恢复原始点径和位置。带显式坐标或点径的结构数据保持逐点绘制。

```python
{"type": "scatter", "name": "点云", "data": pts, "large": True}
```

### 8.3 实时数据接入

| 输入方式 | 推荐入口 |
| --- | --- |
| 已有的折线滑窗 | `set_stream_data` 或 `chart.stream()`，沿用原有节拍。 |
| 单系列的整批替换、追加和修订 | `set_series_data`、`append_series_data` 和 `patch_series_data`。追加要指定容量，等长行补丁按左闭右开区间替换。分块场可同时提交 `blocks` 和预先声明的 `blockLayout`，缺块时保留上一帧。 |
| 多条曲线或同一时刻的不同图层 | 为源系列声明同一个 `frameGroup`，用 `submit_frame` 或 `patch_frame` 同时更新。缺组员或版本不符时保留上一帧。 |
| 采集线程发批次 | GUI 线程创建 `data_channel`，生产线程调用 `post`。通过 `set_paused(True)` 冻结读数并继续采样，`set_paused(False)` 追到最新。通过 `status()` 查积压、历史淘汰和批次缺口。`visible_sequence` 表示已应用的批次，实际显示时间需单独测量。通过 `resync_requested` 处理缺号和版本失配。换源后用 `retainedSources` 识别上次留存的画面。 |

[完整代码](CHARTS.md#更新数据)演示整帧替换、局部修订、队列与重连。多视图共享游标和缩放可用 `InstructionX_UIKit.charts.links.ChartLink`，三维相机可通过 `camera.snapshot()` 存档。

界面线程已经持有整个数据窗口时，可直接调用 `chart.set_stream_data(values, series="信号")`。它只替换目标系列的数据，保留其他系列与样式。参数 `series` 接受从 0 开始的渲染器序号或系列名。名称按字符串精确匹配，重名时取第一项，建议使用唯一名称。找不到目标返回 `False`。用名称绑定的采集会话每次提交都会重新定位，系列重排后仍写入同名系列，移除后跳过写入。

直接换数即使点数相同也会更新自动轴和显式横坐标，固定的范围仍按调用方设置。二维数值数组按行读取，折线和散点前两列为横纵坐标，散点第三列可控制点径。需要高频更新时，优先使用一维数值数组和固定纵轴，避免重复统计范围。

采集线程可按数据到达节奏写入，界面线程按定时器节拍取最新窗口入图。

```python
chart.set_option({"xAxis": {"type": "category", "data": []},
                  "yAxis": {"type": "value"},
                  "series": [{"type": "line", "name": "信号", "data": []}]})

sess = chart.stream(series="信号", window=20000)   # 保留最近 2 万点
sess.write(value)        # 采集线程里高频调用（任意线程安全）
sess.write([v1, v2, v3])
sess.close()             # 结束时停止

print(sess.stats)        # {"batches", "points", "frames", "merged", "dropped", "buffered"}
```

参数：`series`（名称或序号）、`window`（保留点数，决定内存上界）、`interval`（入图节奏，
默认 1/90 秒）、`auto_scale`（是否自动跟随 y 范围）。

`sess.stats["frames"]` 统计取走的窗口，`buffered` 统计环形缓冲中的点数。缺失的系列、提交被拒和异常都可能让取走的窗口未能入图。定时器成功提交时，`last_apply_seconds` 记录本次写入系列的耗时，`last_apply_interval` 记录相邻两次成功提交的间隔，`mean_apply_interval()` 对最近 60 个间隔取均值，单位均为秒。停用页面会清空计时样本，重新激活时恢复的数据不参与计时。少于两次成功提交时平均间隔为零。间隔取倒数得到入图频率，不能用来推算屏幕帧率或合成等待时间。

开启自动量程后，单条折线在数据上下方各留 5% 余量。多系列按共享坐标系计算，柱图包含正负堆叠和零基线。调用方设置的单侧或双侧边界优先。运行中会话独立的自动量程计算最多每秒 8 次。最后一批若在间隔内到达，会话在后续空闲节拍补算一次，不重复提交数据。窗口长度变化时仍会同步类别和坐标。

在界面线程调用 `close()` 会立即补齐最后一批已入图数据的量程，丢弃尚未入图的批次。若已通过其他入口写入新数据或替换配置，关闭会话会保留新图。页面隐藏时关闭会话不会请求重绘。

写入与复制窗口时短暂互斥，保证采集线程环绕覆盖缓冲时，界面仍能取得同一时刻的完整快照。
数据转换和绘制在锁外进行。每次写入返回该批保留的点数，`total_written` 统计累计输入点数，
`dropped` 包含单批超出窗口容量的部分。会话按定时器节拍读取最新窗口，空闲时不重绘。
关闭后会话不再接收数据或参与切页恢复。独立使用 `FrameCoalescer` 时，`take()` 仍会按顺序
合并自上次读取以来的所有批次。

```python
from InstructionX_UIKit.charts.stream import RingBuffer, FrameCoalescer
```

**页面激活状态：** `ChartWidget`、`BlueprintCanvas` 与 `ChatConversation` 提供
`on_ui_activated()` / `on_ui_deactivated()`，供页面宿主和插件管理器调用。隐藏或最小化时，
停止实时入图定时器、图表动画、Blueprint 流动与聊天批处理；恢复时只提交最新数据，
不补跑隐藏期间的帧。调用方显式启动的动画保留运行状态和进度。`StreamSession.set_active(bool)`
可单独控制一个流式会话，`close()` 仍负责最终释放。

暂停期间，`ChatConversation` 仍接收 `append_to_message()`、`update_message()`、
`set_message_info()` 和 `set_message_stats()`。此时可以从 `messages()` 读取最新正文，
恢复后气泡一次显示累计结果。`finish_message()` 按调用时刻结束计时。
若宿主显式调用过 `on_ui_deactivated()`，重新显示窗口后还需调用 `on_ui_activated()`。
数据源的暂停、重试、取消和重新生成由调用方管理。

### 8.4 RHI 快照与 `gpuDirect` 兼容

既有 option 可以保留 `gpuDirect` 与 `gpuVersion`，流式更新不会丢失这些字段；真实窗口默认由直接 Canvas 视口承载，显式 RHI 回退路径使用完整 QPainter 快照。**当前不创建旧 VBO / GLSL 管线，该选项本身不是独立加速开关。**

```python
{"type": "line", "name": "信号", "data": ys, "gpuDirect": True}
```

`benchmark()` 为兼容旧调用保留返回字段：`cpu_ms` 是 QPainter 参考绘制耗时，`gpu_ms` 当前为 `None`，`gl` 恒为 `False`，`rhi` 报告实际平台后端。`gpu_active` 只表示 RHI 已初始化，不表示存在独立顶点上传；`ok` 只判断参考绘制预算，不能代替真实 FPS。异常几何仍由 `ChartWidget.overload_limited()` 的 400 万点护栏处理，不再引用 `gl_series.GL_MAX_POINTS`。

### 8.5 性能测量与历史对照

先记录物理像素、实际后端、输入规模和交互方式。图鉴中的 30 Hz 与 60 Hz 是数据播放目标，`data_status()` 提供已接收版本。需要另查外部呈现事件，确认新画面到达屏幕的时刻。特别是分时行情、叠加等值线的标量场、曲面和体绘制，不能用单层图的结果推断组合性能。下列数字保留早期对照条件。

RHI 负责平台呈现，但不会自动加速 QPainter 的 CPU 路径光栅化。初步分段测量（候选实现 `f8ddfc3`，不是最终性能验收）：

| 阶段 | 平均耗时 |
|---|---:|
| Chart `_series_pixmap` | 约 283.77ms |
| Chart `_paint_dynamic` | 约 300.78ms |
| Chart `_layout_all` | 约 17.61ms |
| RHI `updatePaintNode` | 约 0.0866ms |

普通实线的 `RoundJoin` 与整帧快照是显式 RHI 快照路径的主要成本。上述数值属于该历史路径的测量，不是直接 Canvas 的正式结果。真实 3840×2160、八个 2 万点系列的初步短测中，一张 Chart 约 1.19 FPS，另一张仅 1 帧，Blueprint 约 2.39 FPS，且有多个 286–455ms UI 长任务，**该路径不满足 60 FPS 门槛**。原生几何、渐变描边和改变笔型均产生像素差异；零像素线程分片最快仍约 154ms，独立进程分片约 62ms，均未作为正式加速路径接入。

原有系列在默认 Canvas 的视觉检查允许轻微光栅化差异，不能有错图、明显错位或缺失内容。早期双图 Canvas 短测约 62.4 FPS，两个视口 P95 约 18.0–18.5ms、P99 约 30.8–31.2ms，仍因 P95 超过 16.67ms 未达标。该短测不替代 3840×2160、5×60 秒正式结果。

### 8.6 RHI、缩放与真实验收

Chart 与 Blueprint 真实窗口默认使用 `QCanvasPainterWidget + QRhi`，不需要 `UIKIT_CHART_BACKEND=quick`，也不存在旧 `UIKIT_CHART_GL` / `UIKIT_BLUEPRINT_GL` 开关。Qt 根据 Windows、Linux 或 macOS 的平台和能力自动选择 Direct3D 11、Vulkan、Metal 或其他可用后端，UIKit 不直接调用 `QQuickWindow.setGraphicsApi(OpenGL)`。显式 `rhi` 后端使用 `QQuickView + Scene Graph` 完整快照，只有该路径使用 `QSG_RENDER_LOOP=basic`。

默认 Canvas 路径在 resize 时直接更新布局和绘制，不使用旧帧拉伸。显式 RHI 快照路径连续 resize 时可复用旧帧并在停顿约 100ms 后恢复，设置 `UIKIT_RESIZE_PREVIEW=off` 可关闭该预览。诊断可设置 `UIKIT_CHART_BACKEND=raster`，但软件参考结果不能作为真实呈现通过证据。设计与门禁见 `docs/superpowers/plans/2026-11-14-scene-graph-chart-design.md`。

真实验收脚本位于 `tests/perf/`（仅在 `uniform_test` 分支）：

```powershell
# 3840×2160 复杂场景：预热 5 秒，5 轮各 60 秒，保存帧提交原始数据
.venv\Scripts\python.exe tests\perf\run_realtime.py --seconds 60 --rounds 5 --enforce

# 默认 Canvas 实现也执行同一负载、时长与门槛
.venv\Scripts\python.exe tests\perf\run_realtime.py --seconds 60 --rounds 5 --backend canvas --tag formal-canvas --enforce

# A–H 隔离：静止、移动、缩放、恢复各 30 秒，并播放低振幅测试音
.venv\Scripts\python.exe tests\perf\run_window_matrix.py --phase-seconds 30 --audio
.venv\Scripts\python.exe tests\perf\run_window_matrix.py --phase-seconds 30 --audio --backend canvas

# 原 gpuDirect option 的 RHI 兼容、样式、像素与资源生命周期
.venv\Scripts\python.exe tests\perf\run_gpu_direct.py

# 前台窗口与原生指针预检
.venv\Scripts\python.exe tests\perf\check_native_input.py

# 真实标题栏与客户区边框，系统及手动回退各 5×30 秒
.venv\Scripts\python.exe tests\perf\run_native_gestures.py --regions titlebar window --gestures move left right top bottom top-left top-right bottom-left bottom-right --seconds 30 --rounds 5

# 混合 DPI 跨屏与双击最大化／还原
.venv\Scripts\python.exe tests\perf\run_native_cross_screen.py --seconds 30 --rounds 5
.venv\Scripts\python.exe tests\perf\run_native_window_actions.py --seconds 30 --rounds 5

# PresentMon 跟踪启动权限预检（不自动提权）
.venv\Scripts\python.exe tests\perf\check_presentmon.py
```

当自动化进程处于低完整性、无法操作前台窗口时，可用当前用户的普通交互权限运行同一脚本，不提升管理员权限：

```powershell
# 位置参数依次为脚本、超时秒数、标签；-- 后为原测试参数
powershell -NoProfile -ExecutionPolicy Bypass -File tests\perf\run_interactive.ps1 tests\perf\run_realtime.py 600 formal-canvas -- --seconds 60 --rounds 5 --backend canvas --tag formal-canvas --enforce
```

启动器自动注销临时计划任务，保存日志、退出码与超时结果。`ExecutionPolicy Bypass` 只用于当前测试进程，不修改系统策略；也不能绕过 PresentMon 自身的权限要求。

这些脚本不会把离屏绘制耗时冒充实际 FPS。窗口矩阵使用真实客户区截图与相应后端的帧提交信号（默认 Canvas 使用 `frameSubmitted`，显式 RHI 使用 `QQuickView.frameSwapped`）；程序几何变化不等于原生鼠标验收，帧提交也不能替代 PresentMon 外部呈现数据。`run_realtime.py` 在 Windows 使用 Win32 前台激活，Linux 和 macOS 使用 Qt 窗口激活并记录 `qt-activation`。原生移动、跨屏和标题栏手势脚本仍使用平台专项输入工具，当前 Windows 实现使用 `SetCursorPos` 和 `SendInput`。普通交互探针已验证真实前台、点击、鼠标移动与恢复；系统跨屏历史完成 5×30 秒功能长测，每轮 120 次往返。当前源码的完整原生窗口长测与帧率验收仍需完成。PresentMon 需要管理员权限或 `Performance Log Users` 用户组，当前启动跟踪返回 `access denied`，没有外部呈现数据；预检脚本不会自动提权。

### 8.7 独立测试墙与 CI

`uniform_test` 与合并后的 `test` 分支提供统一测试入口。默认按当前进程可用的逻辑 CPU 核心数并行执行 `tests/test_*.py`，每项仍使用独立的 Python 进程。亮色与暗色逐页对照分别启动，优先与画廊检查一起运行。日志按完成进度输出，最终报告按文件路径和主题排序。每项从启动时单独计时，默认 300 秒超时，超时退出码为 124。指定 `--timeout 0` 可关闭超时。性能脚本不计入该套件。

可用 `--jobs N` 或 `-j N` 指定并行进程数。调试单一窗口、剪贴板或焦点时可选 `--jobs 1`。`--fail-fast` 保留严格首错即停的行为，按发现顺序逐项执行。

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
$env:QT_QPA_FONTDIR = "C:\Windows\Fonts"
uv sync --locked --no-install-project
uv run --no-sync python tools/check_qt_lock.py
uv run --no-sync python tools/run_test_wall.py --platform offscreen --font-dir "$env:QT_QPA_FONTDIR"
uv run --no-sync python tools/run_test_wall.py --jobs 4 --pattern "test_spatial_*.py" --json
uv run --no-sync python tools/run_test_wall.py --pattern "test_core.py" --json
```

摘要分列 `passed`、`skipped`、`failed`，三者之和为 `total`。仅输出单行 `[跳过] 原因` 并以 0 退出的脚本会保留 `skip_reason`。脚本内跳过某个非必需的历史对照不会改变该脚本的通过状态。默认允许离屏环境跳过原生窗口脚本。需要全部执行时添加 `--require-all`，出现跳过或失败都会返回非零退出码。JSON 还会记录并行数 `jobs`、整轮耗时 `elapsed_seconds`、Qt 平台和字体目录。

`.github/workflows/test-matrix.yml` 仅接受手动触发（`workflow_dispatch`），推送和拉取请求不会启动测试。默认分支包含该工作流后，具有写入权限的开发者可在 GitHub 的 **Actions → UIKit test matrix → Run workflow** 中选择与源码配套的测试分支。`uniform_style` 对应 `uniform_test`，`dev` 对应 `test`。测试脚本只在测试分支上维护。CI 无需下载[可选样本](DEMO-DATA.md)，本地已有文件时相关脚本会追加实样检查。

工作流在 Ubuntu 上执行静态审计，在 Windows 和 Ubuntu 上分别运行测试墙。三个任务都通过 `.github/actions/setup-project` 读取 `.python-version`，按 `uv.lock` 同步依赖，并检查 PySide6、Addons、Essentials、shiboken6 以及实际加载的 Qt 版本。锁文件需要更新或版本核对失败时，当前任务会在审计或测试前停止。真实窗口、原生输入、PresentMon 和 4K 性能仍需单独验收。

## 9. 蓝图模式（InstructionX_UIKit.blueprint 节点图）

类 UE5 Blueprint / ComfyUI 的节点图编辑器：**纯 UI 与交互，不含业务执行逻辑**。扩展性第一——节点类型、引脚类型、菜单、节点体内容全部可注册 / 覆写。完整演示见 Demo「高级组件 → BlueprintCanvas 节点画布」（`demo/pages/blueprint.py`），组件契约见本节及 `InstructionX_UIKit/blueprint/` 的公开 API。Demo 页的“恢复示例图”用于回到六节点流水线，“大图基准”会由 Demo 生成 1000 个节点和 5000 条连线，供宿主观察大图加载、缩放和裁剪行为。生成期间可按“恢复示例图”取消，切页或最小化会暂停进度。此时运行、编辑、保存与撤销暂时停用，恢复或生成完毕后可继续操作。该示例数据只属于 Demo，UIKit 不内置这组数据。

打开 Demo 的「蓝图（节点图）」后，默认显示六个节点。按住节点或分组标题拖动，松手后可一次撤销整组位移。
标题旁的“撤销”和“重做”按钮会随当前图的编辑历史更新。画布获得焦点时可使用系统标准撤销、重做快捷键，按钮提示会显示本机键位。手势尚未结束时，首次快捷键只取消当前手势。

拖动引脚可以新建连线。按住 **Shift** 从已连接的引脚拖到另一个同方向、类型兼容的引脚即可改接该端。一个引脚共用多条线时，先单击选中其中一条。改接期间保留原线，按 **Esc**、切出窗口、拖至空白或不兼容位置松手都会取消改接。选中连线后可按 **Delete** 删除。

节点加入画布后仍可调用 `node.add_input()` 和 `node.add_output()` 增加引脚，热区与布局会一起更新。同方向 ID 重复时抛出 `ValueError`，输入和输出可以使用相同 ID。

右侧“编辑工具”支持按标题、类型或 ID 循环查找，按 Enter 跳到下一项。窄窗口可以从工具栏展开面板。框选或按住 Ctrl 多选后，可以分组、解组、六向对齐或吸附到可见点阵。按钮使用 `canvas.snap_nodes(canvas.visible_grid_size())`，其中 `visible_grid_size()` 提供跟随缩放变化的场景点距。`snap_nodes()` 的默认固定步长仍为 20。
按 Esc、切换页面或窗口失焦会取消尚未提交的拖动。右键拖动画布，滚轮缩放，右上角可以收起或展开属性面板。
在「节点编辑」「命名空间」「代码与接口」之间切换会保留当前编辑视图。示例的节点位置、属性面板与模拟执行均由 Demo 管理。

### 9.1 核心概念

| 概念 | 类 | 说明 |
| --- | --- | --- |
| 图 | `BlueprintGraph` | 节点 / 边容器，`add_edge` 全量校验（方向相反、类型兼容含 `any` 通配、单连接替换、禁止自连 / 重复），支持模型级撤销 / 重做，信号驱动界面同步 |
| 节点 | `BlueprintNode` | `inputs` / `outputs` 引脚、`properties` 自定义参数、`status`（idle/running/done/error）、`elapsed_ms` 耗时 |
| 引脚 | `Pin` / `PinDirection` | `data_type` 决定颜色（`PIN_COLORS`：any/int/float/str/image/tensor/exec），输入可设 `multi` 多连接 |
| 边 | `Edge` | `from_*`（输出端）→ `to_*`（输入端） |
| 空间索引 | `SpatialIndex` | 固定网格矩形索引，供画布框选和连线磁吸做粗筛 |
| 分组 | `BlueprintGroup` / `BlueprintGraph` | 保存稳定分组 ID、标题和有序节点 ID，支持撤销、解组与序列化 |
| 注册表 | `NodeRegistry` / `register_node_type` | 节点类型单例注册表：注册 / 搜索 / 分类 / `create`，键为 `(owner, type_name)`，支持命名空间隔离；`register_pin_type` 扩展引脚配色 |
| 画布 | `BlueprintCanvas` | 平移 / 缩放 / 框选 / 拖线建边 / 创建与右键菜单 / Delete 删除 / 序列化 / 节点搜索与定位 / 六向对齐 / 网格吸附 |
| 运行指示 | `ExecutionController` | 经 `canvas.execution()` 取得：仅做 UI 状态展示，**不执行业务逻辑** |

### 9.2 快速上手（10 行）

```python
from PySide6.QtCore import QPointF
from InstructionX_UIKit.blueprint import BlueprintGraph, BlueprintCanvas

graph = BlueprintGraph()
canvas = BlueprintCanvas(graph)                 # 直接当 QWidget 用
a = canvas.add_node_at("start", QPointF(40, 120))     # 内置起始节点
b = canvas.add_node_at("resize", QPointF(360, 120))   # 经注册表创建
graph.add_edge(a.id, "out", b.id, "in")          # 校验通过返回 Edge
canvas.fit_view()                                # 适应视图
```

图模型的编辑历史不依赖画布，可由宿主接入菜单或快捷键：

```python
graph.can_undo(); graph.can_redo()
graph.remove_items(node_ids=selected_ids, edge_ids=selected_edge_ids)
graph.undo(); graph.redo()                       # 返回是否实际执行
graph.history_changed.connect(
    lambda can_undo, can_redo: update_actions(can_undo, can_redo))
graph.clear_history()                             # 保留当前图，清除历史
```

节点、连线、单连接替换、节点拖动和清空操作均按一次模型操作记录。撤销 / 重做会保留
节点与边对象身份，并通过原有增删信号同步画布。`BlueprintGraph.from_dict()`
和 `BlueprintCanvas.from_dict()` 加载完成后自动清空历史，打开文件不会生成撤销项。

`remove_items(*, node_ids=(), edge_ids=())` 合并删除指定节点、显式选中的边和节点关联边。
重复和未知 ID 会被忽略。没有实际变化时返回 `False`，也不清空重做历史。
画布上的 Delete、Backspace 和右键「断开所有连线」均只生成一条历史。
撤销会按原顺序恢复模型、分组成员和两端的关联边，宿主仍可监听逐项增删信号。

节点右键菜单的“重命名”和“属性”通过画布转发节点 ID。宿主决定编辑界面、校验规则
和属性数据。调用 `graph.rename_node(node_id, title)` 记录一次可撤销的标题变更。
节点不存在或标题未变时返回 `False`。直接调用 `node.set_title()` 仍可用于无历史更新。

```python
canvas.node_rename_requested.connect(edit_title)
canvas.node_properties_requested.connect(show_properties)
```

主 Demo 中，右键选择“重命名”会展开右侧编辑工具并选中标题。按 Enter 或移开焦点
提交，Esc 取消。空白标题保留原值。选择“属性”会展开对应节点的表单。

已有连线可通过 `graph.reconnect_edge(edge_id, *, from_node=None, from_pin=None, to_node=None, to_pin=None)` 改接任意一端或两端。未指定的字段保留原值。成功返回原 `Edge` 对象，实际变更时图和画布都会发射 `edge_reconnected(edge)`。画布会更新曲线、引脚颜色、命中区域和路径高亮。连接不存在的端口、重复连线、方向或类型不匹配、自连都会返回 `None`，原图和历史保持不变。改接到已有连线的非 `multi` 输入会替换原线，撤销一次即可恢复两条线。

```python
# source、target、other 是宿主创建并加入图的节点
edge = graph.add_edge(source.id, "out", target.id, "in")
if edge is not None:
    changed = graph.reconnect_edge(edge.id, to_node=other.id, to_pin="in")
```

`BlueprintCanvas` 内部维护 `SpatialIndex`。框选和连线磁吸先按场景矩形粗筛，
再执行完整的节点与引脚几何判断。节点增删、拖动、尺寸变化和视图恢复会同步更新索引。

大图可在确定画布尺寸和视野后调用 `canvas.iter_prepare_view(batch_size=64)`。它返回迭代器，不创建定时器，不改动图数据、选区或撤销记录。每次在 GUI 线程推进一批，返回 `(stage, done, total)`，分别表示阶段、该阶段已处理数和总数。宿主可按自己的时间安排继续、暂停或调用 `close()` 放弃。批量参数需要正整数，布尔值和其他非法值引发 `ValueError`。

- `nodes` 准备视口和预取范围内的原生引脚，直接 Canvas 也会准备节点绘图命令。
- `edges` 仅在直接 Canvas 存在可批量处理的静止连线时出现。软件和显式 RHI 回退无需这个阶段。
- 推进至迭代结束即可。图结构变化或画布销毁会提前结束。视野、布局、换肤或端点发生变化时，正常显示会按最新状态重算。未准备的内容仍会照常绘制。

```python
from PySide6.QtCore import QTimer

# canvas 已放入宿主布局并取得目标尺寸
canvas.hide()
canvas.fit_view()
batches = canvas.iter_prepare_view(batch_size=32)
timer = QTimer(canvas)

# 在宿主持有的定时器回调中调用，隐藏时由宿主暂停定时器
def prepare_next():
    progress = next(batches, None)
    if progress is None:
        timer.stop()
        canvas.show()
        timer.deleteLater()

timer.timeout.connect(prepare_next)
timer.start(1)
```

节点搜索只使用组件维护的节点元数据，不解释宿主业务字段。模型和画布都支持按节点 ID、类型名或标题
检索，画布还可以把命中的节点居中并选中：

```python
matches = canvas.search_nodes("推理")
if matches:
    canvas.focus_node(matches[0].id)
```

宿主如果需要按 `properties` 或外部业务数据筛选，应自行读取节点并实现筛选逻辑。

画布支持对当前选中节点或显式 ID 列表做六向几何对齐。`left`、`right`、`top`、`bottom`
按节点外接矩形边界对齐，`hcenter` 和 `vcenter` 对齐节点组外接矩形的水平或垂直中心。
每次实际移动会作为一条撤销记录，边、节点属性和选中顺序保持不变：

```python
canvas.align_nodes("left")
canvas.align_nodes("hcenter", ["node-a", "node-b"])
```

网格吸附是显式调用的几何操作，不改变现有拖动行为。它按节点左上角坐标吸附到最近网格，
可传入网格尺寸和场景原点，默认使用当前选中节点：

```python
canvas.snap_nodes(20.0)
canvas.snap_nodes(16.0, ["node-a", "node-b"], origin=QPointF(8, 8))
```

实际移动会作为一条撤销记录，组件不会读取或修改节点业务属性。

图模型提供节点分组基础能力。一个节点可归属于一个分组，成员顺序由宿主传入的 ID 列表保留，
创建分组和解组各形成一条撤销记录，分组数据随图序列化：

```python
group = graph.create_group(["node-a", "node-b"], "预处理", group_id="preprocess")
graph.group_for_node("node-a")
graph.ungroup(group.id)
```

分组只保存结构化的节点元数据，节点位置、边关系和节点 `properties` 由各自 API 维护。
画布提供同一模型的选择代理和组外接矩形查询：

```python
canvas.select_nodes(["node-a", "node-b"])
group = canvas.group_nodes(title="预处理")
canvas.group_bounds(group.id)
canvas.ungroup_nodes(group.id)
canvas.move_group(group.id, QPointF(24, 16))
```

`select_nodes()` 保留有效节点首次出现的顺序，`additive=True` 会保留原有节点与边。
每次选区改变后，`selection_changed` 只发出一次最终的节点 ID 列表，回调内可通过
`selected_edges()` 读取此刻的边。重复设置同一选区或清空空选区不会触发通知。

要根据选区创建属性表单，可让宿主连接 `canvas.selection_settled.connect(update_form)`。
该信号与 `selection_changed` 一样传入节点 ID 列表。按下节点或分组时先更新选中态，
松手或取消拖动后才用最终选区通知一次。拖动中删除节点不会把已移除的 ID 交给表单。
直接 Canvas 在拖动改变选区时优先等落点帧提交，再由事件循环发送通知。被遮挡等
情况通过单次定时器兜底。等待期间重新选择只通知最新选区，切页回来也不会重放旧选择。
单击未移动、取消、软件视口和显式 RHI 快照路径仍在手势结束时通知。
没有待结束的拖动时，程序选择、清空和仅边变化在原通知后立即发送。
同一选区内只移动节点时请使用 `node_moved`，无需重建属性表单。

未传分组 ID 的 `ungroup_nodes()` 要求当前选择全部属于同一分组。
画布会在节点和连线下方绘制分组背景、边框与标题，组框随节点几何和主题实时更新。
`move_group()` 按场景位移整组节点，并把整次移动记录为一条位置撤销项。
直接拖动组框标题会平移整组节点，并沿用相同的位置历史和边界更新机制。

### 9.3 注册自定义节点（含 body_builder）

```python
from InstructionX_UIKit.blueprint import register_node_type
from InstructionX_UIKit.components.spin_box import SpinBox
from InstructionX_UIKit.components.combo_box import ComboBox

def build_resize_body(node, container):
    """节点体构建器：container 透明、自带 QVBoxLayout，写回 node.properties。"""
    width = SpinBox(16, 4096, int(node.properties.get("width", 640)), size="sm")
    width.valueChanged.connect(lambda v: node.properties.__setitem__("width", int(v)))
    container.layout().addWidget(width)
    combo = ComboBox(items=["nearest", "bilinear", "bicubic"], size="sm")
    combo.currentTextChanged.connect(
        lambda s: node.properties.__setitem__("interpolation", s))
    container.layout().addWidget(combo)

register_node_type(
    "resize", "Resize", "处理",
    inputs=[{"id": "in", "name": "进入", "data_type": "exec"},
            {"id": "img", "name": "图像", "data_type": "image"}],
    outputs=[{"id": "out", "name": "退出", "data_type": "exec"},
             {"id": "img", "name": "图像", "data_type": "image"}],
    accent="warning", body_builder=build_resize_body,
    description="调整图像尺寸",
)
register_pin_type("audio", "#E0A030")  # 可选：扩展引脚类型配色
```

注意：画布为避免与节点拖拽冲突，将节点体设为鼠标透明——`body_builder` 注入的控件在画布内作展示用；交互编辑建议放到侧栏属性面板（Demo 蓝图页用 `demo.pages.playground.ParamForm` 实现，写回同一份 `node.properties` 后 `node.changed.emit()` 刷新外观）。

### 9.4 命名空间隔离（owner）

多个插件 / 模块可能注册**同名节点类型**（如 `load_image`）但引脚定义不同。注册、查询、创建均可携带 `owner` 关键字参数划定命名空间，同名类型在不同 owner 下共存、互不影响；`owner=None` 为全局命名空间（内置 `start` 等留在全局），**不传 owner 的旧调用行为完全不变**。

```python
from InstructionX_UIKit.blueprint import register_node_type, NodeRegistry, BlueprintCanvas, BlueprintGraph

# 两个「插件」各自注册同名但引脚不同的 load_image
register_node_type("load_image", "加载图像", "输入", owner="plugin_a",
                   outputs=[{"id": "img", "name": "图像", "data_type": "image"}])
register_node_type("load_image", "载入图像", "IO", owner="plugin_b",
                   outputs=[{"id": "mat", "name": "张量", "data_type": "tensor"}])

reg = NodeRegistry.instance()
reg.spec("load_image", owner="plugin_a")   # 各得各的定义
reg.spec("load_image", owner="plugin_b")
reg.spec("load_image")                     # 全局未命中时跨空间查找；
                                           # 多命中记 WARNING 并返回首个

# 画布 / 创建菜单 / 节点体在指定 owner 时按「该 owner + 全局」范围解析，
# 因此画布始终可用全局内置类型（start 等）
canvas = BlueprintCanvas(BlueprintGraph(), owner="plugin_a")
```

解析规则汇总：

- 指定 owner 的查询 / 创建（`spec` / `create` / `search` / `categories` / `specs`）范围为「该 owner + 全局命名空间」，该 owner 优先；
- 同命名空间内重复注册同名类型：引脚定义相同则静默幂等，不同则覆盖并记 WARNING（标准库 `logging`）；
- `NodeRegistry` 内部键为 `(owner, type_name)`；`NodeSpec.owner` 为信息性字段，`register` 未显式传 owner 时回退取它。
- `NodeRegistry.clear_owner(owner)` 只清理精确 owner 的节点类型，返回按注册顺序排列的类型名；重复调用幂等，传入 `None` 会拒绝，且不会影响全局类型或其他 owner。已创建节点不会因注册项清理而自动销毁。

完整演示见 Demo「高级组件 → BlueprintCanvas 节点画布」的「命名空间」页签（`demo/pages/blueprint.py`）。

### 9.5 节点视觉贡献契约

`GraphNodeVisualContribution` 描述宿主提供的节点视觉工厂。注册表只管理
稳定 ID、版本、owner、可见性／启用条件和显式销毁回调，不保存业务数据，也
不负责插件启停。工厂接收节点模型和由宿主决定的 parent，返回的视觉对象由
宿主持有。把贡献绑定到节点类型时，在 `register_node_type()` 传入
`visual_id`，再把同一注册表传给 `BlueprintCanvas`。画布集成路径要求工厂
返回 QWidget 或 None。返回 None、可见条件为假或工厂异常时，节点回退到
properties 文本展示。画布创建的实例会在注销、`clear_owner()`、删除节点、
关闭或销毁控件时执行创建该实例时的销毁回调。重新注册、重新打开画布会按当前
节点状态创建新实例。`node.changed` 触发时重新判断可见性和启用条件。
宿主直接调用 `registry.create()` 创建的对象仍由宿主负责，应在注销前调用
`registry.destroy()`。

```python
from InstructionX_UIKit.blueprint import (
    BlueprintCanvas,
    GraphNodeVisualContribution,
    GraphNodeVisualRegistry,
    register_node_type,
)

registry = GraphNodeVisualRegistry()
registry.register(GraphNodeVisualContribution(
    visual_id="preview.card",
    node_type="preview",
    title="预览卡片",
    owner="plugin_a",
    version="1.0",
    factory=lambda node, parent: build_preview(node, parent),
    visible_when=lambda node: bool(node.properties.get("show_preview")),
    enabled_when=lambda node: node.status != "error",
    destroy=lambda visual: visual.deleteLater(),
))

register_node_type(
    "preview", "预览", "展示", owner="plugin_a",
    visual_id="preview.card",
)
canvas = BlueprintCanvas(
    graph, owner="plugin_a", visual_registry=registry,
)

visual = registry.create("preview.card", node, parent)
if visual is not None:
    # 宿主在卸载或替换前负责释放自己创建的视觉对象。
    registry.destroy("preview.card", visual)
registry.clear_owner("plugin_a")
```

画布集成已经覆盖 QWidget 软件路径、直接 Canvas 上方的原生节点控件和显式
RHI 快照。业务内容和节点属性仍由调用方提供，Kit 不读取 Demo 数据、不执行
工作流，也不依赖宿主插件管理器。示例中的节点数据、视觉文案和工厂逻辑由
Demo 或宿主程序提供。

### 9.6 运行指示 API（ComfyUI 式，纯 UI）

```python
ex = canvas.execution()
ex.set_path([a.id, b.id, c.id])   # 高亮路径边（流动虚线动画）
ex.start(a.id)                    # running：脉冲描边 + 标题栏旋转圈
ex.finish(a.id)                   # done：success 描边 + 耗时徽标（缺省自动计时）
ex.fail(b.id, "模拟失败")          # error：danger 描边 + tooltip
ex.reset()                        # 全部回 idle，清耗时与路径
# 信号：node_started(str) / node_finished(str, float) / finished()
```

Demo 蓝图页的「运行」按 exec 链拓扑序用 QTimer 逐节点模拟（每节点 200–800ms 随机耗时），「单步」逐节点推进——全部只是状态指示，无业务逻辑。

### 9.7 渲染后端（RHI）

画布真实窗口默认由 `QCanvasPainterWidget + QRhi` 承载，Qt 自动选择平台图形 API；当前 Windows 实测为 Direct3D 11，不强制 OpenGL。显式 `UIKIT_BLUEPRINT_BACKEND=rhi` 或 Canvas 能力不足时使用 `QQuickView + Scene Graph` 完整快照。offscreen／minimal 使用同一绘制体的 QWidget 软件视口。

GUI 线程按既有顺序生成背景、边、节点与自定义体的最终快照，再通过纹理节点呈现。无可见自定义体（`body_builder`）的节点使用缓存位图；视图手势期间，带体节点也临时切换为冻结位图代理，结束后恢复真实子控件并补偿几何落位。原生容器负责节点、引脚、自定义体的命中、文本输入焦点、Delete、滚轮和菜单路由，不是只显示一张不可交互图片。

旧 `UIKIT_BLUEPRINT_GL`、`QOpenGLWidget`、GL 预热和句柄重建说明均已移除。隐藏和最小化会停止同步，恢复时重新生成最新帧；`clear()` 用透明纹理替换旧内容，避免隐藏或销毁后的残影。真实性能仍须按复杂场景验收，不能仅凭 RHI 名称推断已达到帧率目标。

### 9.8 序列化

```python
data = canvas.to_dict()      # {"graph": {...}, "view": {"zoom", "offset"}}
canvas.from_dict(data)       # 重建节点 / 边并还原视图状态
graph.to_dict()              # 仅数据层：{"schema_version": 1, "nodes": [...], "edges": [...]}
```

全部 JSON 友好（`json.dumps` 可直接序列化），含节点位置、引脚、properties 与画布 zoom/offset。
`BlueprintGraph.from_dict()` 兼容没有版本号的旧图，未来版本会明确拒绝并保留当前图。
加载画布时先校验节点、引脚、连线、分组和视图坐标，失败会抛出 `ValueError` 并保留原有选区、视图、当前图和撤销记录。旧格式可省略引脚方向，按所在的输入或输出数组推断。空图应提供 `{"nodes": []}`。连线必须引用已有节点上方向和类型兼容的引脚，不能重复或占用同一单连接输入。宿主负责在加载前检查自定义属性的业务约束。

### 9.9 应用场景

节点图天然适合「可视化拼装 + 数据流」类工具：**PyTorch 模块拼装**（把 Conv / Attention / 融合等模块注册为节点类型，properties 承载超参数，图结构导出为构建脚本）、**着色器 / 材质流水线**（纹理输入、滤镜、混合节点，引脚类型映射数据格式）、**AI 流水线编排**（加载→预处理→推理→后处理→落盘，如 Demo 预置图），以及规则引擎、音视频转码链、ETL 流程等。库只负责编辑与状态展示，真正的执行调度由应用层按图拓扑自行实现。

## 10. 代码编辑器（InstructionX_UIKit.code_editor，仿 VS Code）

纯 PySide6 实现（无 WebView / JavaScript），对齐 VS Code 编辑区体验。编辑器契约以本节和 `InstructionX_UIKit/code_editor/` 的公开 API 为准。旧版私有 SPEC 文件不属于发行仓库，也不是运行时依赖。

### 10.1 快速上手（6 行）

```python
from InstructionX_UIKit.code_editor import CodeEditor

editor = CodeEditor()
editor.set_language("python")          # 内置语言名，见 9.2
editor.set_text("def main():\n    print('hello')\n")
editor.cursor_position_changed.connect(lambda ln, col: print(f"行 {ln} 列 {col}"))
editor.text_edited.connect(lambda: print("内容已修改"))
```

内置语言：`python` / `cpp` / `js` / `ts` / `json` / `sql` / `log` / `html` / `css` / `markdown` / `qss` / `plain`。

SQL 文件可直接传入 `set_language("sql")`，或通过 `language_for_file("query.sql")`
按扩展名识别。语法高亮覆盖常用查询、数据变更、连接、事务、DDL 关键字、类型、
聚合函数、数字、字符串和单行／块注释。组件只负责编辑和显示，SQL 执行由宿主程序提供。

Log 文件可直接传入 `set_language("log")`，或通过
`language_for_file("server.log")`按扩展名识别。高亮覆盖时间戳、日志级别、
键值字段、数字、URL、字符串和注释。日志内容由宿主程序传入，组件不读取或生成业务日志。

> `set_text()` 按「新文档」语义重置断点、诊断、搜索高亮、多选与折叠状态；
> 切换文件请直接调用它，不要复用旧文档的行级状态。

大文本可由宿主先取到字符串，再调用 `set_text_async(text)`。控件在 Qt 界面线程分批准备文档、
语法高亮、折叠和括号层级，完成前仍可查看旧文档。控件隐藏或窗口最小化时暂停，恢复显示后继续。
调用方如果需要立即读取结果，仍可调用同步接口 `set_text(text)`。

```python
editor.load_finished.connect(lambda: print("文档已载入"))
editor.load_cancelled.connect(lambda: print("已取消载入"))
editor.load_failed.connect(lambda message: print("载入失败", message))
editor.set_text_async(text)
# editor.is_loading() 包含因隐藏而暂停的任务
# editor.cancel_load() 返回是否取消了尚未提交的请求
```

成功时替换底层 `QTextDocument`，重置撤销历史和行级状态。已持有文档或光标的调用方需在
`load_finished` 后重新从 `text_area()` 获取。再次载入、同步设置文本、编辑旧文档、输入法开始预编辑、
改变语言服务或制表宽度会取消待处理请求。非字符串输入同步抛出 `TypeError`。
准备失败发出 `load_failed(str)` 并保留旧文本。语法引擎、自定义回调、长单行、换肤与最终文档切换
仍有同步工作，分批载入不保证单次耗时上限。

### 10.2 视图选项

```python
editor.set_font_family("Cascadia Code")   # 多字体族，回退到 MONO_FAMILY
editor.set_font_size(13)                  # 像素字号，8-32
editor.set_tab_size(4)                    # 缩进宽度（按字体度量换算 tab stop）
editor.set_word_wrap(True)                # 自动换行
editor.set_minimap_visible(True)          # 右侧小地图（字符级缩略 + 视口框拖动 / 点击跳转）
editor.set_line_numbers("relative")       # "on" | "off" | "relative"（相对行号，VS Code 同款）
editor.set_indent_guides(True)            # 缩进参考线
editor.set_bracket_colorization(True)     # 嵌套括号层级着色
editor.set_whitespace_visible(True)       # 行尾空白可见
editor.set_readonly(True)                 # 只读（Diff 视图复用）
```

### 10.3 光标、选择与导航

```python
editor.goto_line(42, column=5)
line, col = editor.cursor_position()      # 1-based

editor.cursor_position_changed.connect(lambda ln, col: ...)
editor.selection_changed.connect(lambda text: ...)
editor.text_edited.connect(lambda: ...)
editor.language_changed.connect(lambda name: ...)
```

快捷键（可用 `shortcut()` / `set_shortcut()` 读写，`slug` 见 `_DEFAULT_SHORTCUTS`）：
`find`(Ctrl+F) / `replace`(Ctrl+H) / `goto_line`(Ctrl+G) / `select_next_occurrence`(Ctrl+D) /
`trigger_completion`(Ctrl+Space) / `redo`(Ctrl+Y)。

按住 Alt（macOS 为 Option）单击文本区可在任意可见位置增减插入点。若桌面环境拦截
Alt 手势，可以从宿主调用 `editor.set_cursors(positions)`。传入相对于文档起点的
Qt UTF-16 偏移，重复项合并，最后一个作为主光标。空列表退出多光标。越界、拆分
字符或超过 4096 个不同位置时拒绝整次设置。主 Demo 提供“多光标示例”按钮。

使用 `Ctrl+D` 选中当前词，继续按键逐个添加匹配。首次输入替换选区，继续输入时各光标
同步前进。可批量输入、换行、Tab、退格、删除、粘贴、复制和剪切。每次批量操作可一次撤销。
输入法预编辑显示在主光标，普通提交会同步写入全部选区。输入法指定相对替换范围时交由
主光标原生处理。按 Esc、普通单击或移动主光标退出多选。通过 `multi_selections()` 可读取
各选区的 Qt UTF-16 起止偏移。相等的起止偏移表示插入点，最后一项是主光标。

```python
editor.set_shortcuts_enabled(False)       # 整组禁用（宿主自行接管按键时）
editor.set_shortcut("trigger_completion", "Ctrl+J")
editor.shortcuts()                        # {"find": "Ctrl+F", ...} 当前全表
```

### 10.4 查找替换

```python
editor.open_find_bar(replace=False)   # 顶部右侧浮条：区分大小写 / 全字 / 正则 / 上下一个 / 替换 / 全部替换
editor.find_count()                   # (当前第几个, 命中总数)
editor.find_next(); editor.find_prev()
editor.replace_current(); editor.replace_all()
editor.close_find_bar()
```

搜索命中全部高亮（当前命中强化）+ 小地图标记；区域优先级：选区 > 诊断 > 搜索当前命中 > 搜索命中 > 选中词 > 括号匹配 > 自定义层 > 语法。

搜索和替换会把匹配位置转换为 Qt 的 UTF-16 偏移，支持包含扩展汉字的文本。
只读模式允许查找、跳转和复制，同时禁止替换、缩进写入和补全写入。

### 10.5 诊断、断点与折叠

```python
editor.set_diagnostics([
    {"line": 47, "column": 5, "length": 14, "severity": "error",
     "message": "discount 未做边界检查"},
    {"line": 68, "column": 9, "length": 8, "severity": "warning", "message": "缺省值可能为 None"},
])
editor.diagnostics()                  # 读回列表
editor.diagnostic_lines()             # {line: 最高严重级}

editor.toggle_breakpoint(5)           # 点行号槽左侧同样可切换
editor.breakpoints()                  # {5, ...}
editor.breakpoint_toggled.connect(lambda line, on: ...)

editor.fold_all(); editor.unfold_all()
editor.fold(12); editor.unfold(12)    # 折叠基于缩进的默认折叠器
editor.fold_points(); editor.folded_lines()
```

严重级取 `SEVERITY_COLORS` 的键：`error` / `warning` / `info`。宿主可挂任意区域高亮层：

```python
editor.set_region_highlight("blame", [(3, 8)], "#8A6D3B")   # 自定义 layer 名 + 十六进制色
```

### 10.6 补全与悬停 provider

补全默认按**当前语言**取候选：语言关键字/内置符号 + 当前文档中出现的标识符
（Pylance 风格 symbol），**默认不返回代码片段模板**（Python 不会出现 JS 关键字）；
`plain` / `markdown` 默认没有内置候选；也可完全替换为宿主自己的 provider：

```python
def complete(prefix: str, line: int, col: int, language: str):
    # 返回 [{"label": str, "kind": str, "detail": str, "insert": str}, ...]
    return [it for it in MY_ITEMS.get(language, [])
            if it["label"].lower().startswith(prefix.lower())]

editor.set_completion_provider(complete)                 # 全局 fallback
editor.set_completion_provider(complete, language="python")  # 只覆盖 Python
editor.set_completion_auto_trigger(False)                # 全局关闭自动弹

# 按语言配置：JSON 不自动弹，HTML 不启用补全；其它语言继承全局默认
editor.set_completion_auto_trigger(False, language="json")
editor.set_completion_enabled(False, language="html")
editor.set_completion_document_symbols(False, language="json")  # 只保留关键字，不补文档标识符

# 查询当前语言/指定语言的实际配置
editor.completion_enabled()               # 当前语言是否启用
editor.completion_auto_trigger("python")  # Python 是否输入自动触发

# 模块级注册，供所有 CodeEditor 共享
from InstructionX_UIKit.code_editor import register_completion
register_completion("mylang", my_provider)  # fn(prefix,line,col,language)

def hover(line: int, col: int):
    return "<b>calculate_total</b>(items, discount=0.0) -> float"   # 富文本；None 表示不弹

editor.set_hover_provider(hover)           # 延迟约 300ms
```

旧的 3 参数 provider 仍然兼容：`fn(prefix, line, col)`。

### 10.7 语言注册表与语法色板

宿主可以在应用主线程安装一组语言服务。高亮工厂接收文档，补全接收前缀、行、列和语言名，悬停接收行与列。两个回调中的行列从 1 开始，列按 Qt 的 UTF-16 单位计数。

```python
from InstructionX_UIKit.code_editor import (
    CodeEditor, HighlightEngine, HighlightRule, LanguageProvider,
    language_for_file, language_provider_for, register_language_provider,
    unregister_language_provider,
)

def highlight(document):
    return HighlightEngine(document, "rules", [HighlightRule(r"\bwhen\b", "keyword")])

def complete(prefix, line, column, language):
    return [{"label": "when", "insert": "when "}] if "when".startswith(prefix) else []

services = LanguageProvider(
    "rules", extensions=(".rule", "rule.txt"), engine_factory=highlight,
    completion=complete, hover=lambda line, column: f"第 {line} 行，第 {column} 列",
)
register_language_provider(services)
editor = CodeEditor()
editor.set_language(language_for_file("example.rule.txt"))
assert editor.hover_provider() is language_provider_for("rules").hover

# 在宿主卸载扩展时调用
unregister_language_provider("rules")
```

每个语言名只接受一组扩展，重复安装抛出 `ValueError`。可为内置语言补充服务，未填的字段沿用已有高亮与补全。扩展名不区分大小写，优先匹配最长后缀，同后缀优先选后安装的扩展。卸载时已有编辑器会关闭旧提示、更新高亮并保留文本与撤销记录。宿主负责扩展的注册和卸载，回调中引用的宿主对象应在卸载之后再释放。

实例设置的补全和悬停优先。模块级 `register_completion` 优先于整组服务的补全，最后使用内置候选。独立的高亮注册和查询方式仍可使用。

```python
from InstructionX_UIKit.code_editor import (
    register_language, language_for_file, registered_languages,
    SYNTAX_LIGHT, SYNTAX_DARK, syntax_palette, create_engine,
)

language_for_file("app/main.py")     # 'python'（按扩展名）
registered_languages()               # ['cpp', 'css', ...]

def my_engine(document):             # 自定义语言的 QSyntaxHighlighter 工厂
    return MyEngine(document)

register_language("mylang", my_engine, [".my", ".myl"])
```

语法色板是固定低饱和的亮/暗两套（`SYNTAX_LIGHT` / `SYNTAX_DARK`，与界面令牌解耦，
`theme_changed` 时自动重刷，无需手动重启），这样调整 UI 配色不会破坏代码可读性。

### 10.8 DiffEditor（并排 / 内联 / 自动）

```python
from InstructionX_UIKit.code_editor import DiffEditor

diff = DiffEditor()
diff.set_documents(old_text, new_text, language="python",
                   old_title="原始", new_title="修改后")

diff.set_view_mode("auto")        # "side-by-side" | "inline" | "auto"
diff.view_mode()                  # auto 下返回实际生效模式
diff.set_auto_breakpoint(900)     # 容器宽 < 900px 时 auto 自动切内联

diff.hunk_count(); diff.current_hunk()
diff.next_hunk(); diff.prev_hunk()
diff.hunk_changed.connect(lambda index, total: ...)

diff.set_char_diff_enabled(True)          # 行内字符级差异高亮
diff.set_overview_ruler_visible(True)     # 右侧变更概览标尺
diff.set_revert_enabled(True)             # 显示「还原此块」按钮
diff.revert_hunk(0); diff.hunk_reverted.connect(lambda index: ...)
```

并排模式左右两侧共用一条滚动位置（同步滚动），删除行左侧 danger 底、插入行右侧 success 底、
replace 行左侧 danger 底 / 右侧 success 底（VS Code 风格）；内联模式删除行前缀 `-`、
插入行前缀 `+`，前缀列自绘。

若需要在大文本对比过程中继续操作界面，可调用 `set_documents_async()`。
参数顺序与 `set_documents()` 相同，旧结果保留到并排、内联两种视图都已就绪。

```python
diff.load_finished.connect(lambda: print("差异块数", diff.hunk_count()))
diff.load_cancelled.connect(lambda: print("已取消对比"))
diff.load_failed.connect(lambda message: print("准备失败", message))
diff.set_documents_async(old_text, new_text, language="plain")
# diff.is_loading() 查询待处理状态，diff.cancel_load() 取消本次对比
```

控件隐藏或窗口最小化时暂停，重新显示后继续。重新提交对比、调用同步接口或有效回滚会取消待处理请求。
空字符串是合法文档。分批接口要求文档、语言和标题均为字符串，类型错误同步抛出 `TypeError`。
语言服务在准备时改变可能导致载入失败，可在服务就绪后重试。只读子编辑器在成功后更换底层文档，
需要读取最新内容时监听 `DiffEditor.load_finished`。高密度差异、超长单行、语言高亮和三栏切换仍需实测。
回滚更新组件内的新文档，宿主可通过 `hunk_reverted` 读取 `new_text()` 并决定如何保存。

### 10.9 JsonEditor JSON 编辑器

`JsonEditor` 复用 `CodeEditor` 的 JSON 高亮，提供 JSON 值格式化、文本校验和
解析。值与文本都由宿主传入，组件不读取文件、不访问网络，也不解释业务字段。

```python
from InstructionX_UIKit.code_editor import JsonEditor

editor = JsonEditor({"enabled": True, "items": [1, 2]}, indent=2)
editor.validation_changed.connect(lambda valid, message: print(valid, message))
editor.json_changed.connect(lambda value: print("JSON 已通过校验", value))
editor.set_text('{"enabled": false}')
value = editor.json_value()
```

非法文本会保留在编辑器内，`validate()` 返回 `False`，`last_error()` 提供错误
消息，宿主可以在用户继续编辑后再次校验。

### 10.10 MarkdownEditor 源码与预览

`MarkdownEditor` 是 Markdown 的纯编辑组件，源码区复用 `CodeEditor`，预览区
复用 `MarkdownView`。文本由宿主通过 API 提供，组件不读取或保存文件，也不处理
文档业务状态。显示模式支持 `source`、`preview` 和 `split`。

```python
from InstructionX_UIKit.code_editor import MarkdownEditor

editor = MarkdownEditor("# 标题\n\n正文", mode="split")
editor.markdown_changed.connect(lambda text: print("Markdown 已修改", text))
editor.set_mode("preview")
editor.set_readonly(True)
```

`source_editor()` 和 `preview()` 可分别访问内部编辑器与预览视图，`markdown()`
返回当前源码快照。预览仍支持 `MarkdownView` 的公式、Mermaid 和主题联动。
仅显示源码时，或编辑器处于尚未打开的隐藏页面时，修改文本不会创建预览或提交新的公式与图表渲染。
第一次显示预览或分栏时才创建预览控件。显式调用 `preview()` 也会创建并同步最新文本，且保留当前显示模式。
已创建的预览会复用，切回源码后多次输入只在重新显示预览时统一更新一次。
普通 Markdown 不启动公式渲染进程。首次显示公式后，UIKit 才按需启动一个本地 Python 进程，复用它串行渲染公式。进程通过标准输入输出传递参数和 PNG，退出应用时自动关闭。单条公式失败会保留源码，后续公式仍可渲染。冻结打包或嵌入式宿主缺少独立 Python 入口时，UIKit 改在界面事件循环中每次处理一条公式。此时首次加载 matplotlib 或渲染复杂公式可能短暂阻塞界面。
Mermaid 渲染服务也在文档第一次包含闭合图表代码块时连接。

### 10.11 LogViewer 增量日志视图

`LogViewer` 是只读的有界日志组件。日志行由宿主传入，组件不读取文件、不连接
日志服务，也不解析业务字段。`append_lines()` 适合批量接收实时日志，超过
`max_lines` 时只保留最新内容。

```python
from InstructionX_UIKit.components import LogViewer

viewer = LogViewer(max_lines=5000)
viewer.line_appended.connect(lambda line: print("已显示", line))
viewer.append_lines(["[INFO] 工作区已启动", "[WARN] 配置缺少可选字段"])
viewer.set_max_lines(2000)
viewer.set_filter_text("warn")       # 只显示匹配文本的日志块
viewer.set_auto_scroll(False)         # 由宿主控制是否跟随最新日志
viewer.clear_log()
```

`line_count()` 返回当前行数，`lines_trimmed` 报告一次批量裁剪的旧行数量。
过滤只影响显示，不修改宿主传入的原始日志行；过滤文本大小写不敏感，传入空文本会恢复全部显示。
该组件可以直接嵌入 `BottomPanel`，底部面板标题和日志数据仍由 Demo 或宿主应用
负责。

### 10.12 TaskPanel 宿主驱动任务面板

`TaskPanel` 只展示宿主传入的任务快照。它不启动任务、不执行调度、不读取服务，
并通过 `max_tasks` 限制内存中的任务条目数量。

```python
from InstructionX_UIKit.components import TaskItem, TaskPanel

tasks = TaskPanel([
    TaskItem("build", "构建示例", "running", 35, "正在处理"),
])
tasks.set_status_labels({"running": "进行中", "success": "已完成", "pending": "等待中"})
tasks.update_task("build", progress=100, status="success", detail="已完成")
tasks.upsert_task(TaskItem("lint", "检查代码", "pending"))
```

`TaskItem.status` 支持 `pending`、`running`、`success`、`error` 和 `canceled`。
`set_status_labels(mapping)` 同步更新已有行和后续新增行，未覆盖的状态显示原始值。
`status_labels()` 返回映射副本，传入 `None` 可清除自定义文案。切换文案不会更改任务或发出任务变更信号。
任务数据、更新时机和业务动作由 Demo 或宿主程序负责，组件只发出新增、变更和移除信号。

### 10.13 扩展绘制钩子

```python
editor.set_paint_hook(lambda painter, text_area: ...)        # 文本区叠加绘制
editor.set_line_label_provider(lambda line: "覆盖 12x")       # gutter 附加标签
editor.set_line_marker_provider(lambda line: "coverage")     # gutter 标记图标
```

### 10.14 主题与嵌入

`CodeEditor` / `DiffEditor` 的全部界面颜色经 `T()` 令牌读取并连接 `theme_changed`
（语法 token 色板除外，见 10.7），`ThemeManager.instance().set_mode("dark")` 后自动换肤；
控件背景透明防全局 QSS 污染，
可直接放进任意布局 / `SplitPanel` / `Tabs`。子控件访问器：
`text_area()` / `gutter()` / `minimap()` / `find_bar()` / `completion_popup()` / `hover_bubble()` / `highlight_engine()`。

## 11. 常见问题

**Q1：设置了 `size="sm"` 但样式不生效？**
`size` 是 QWidget 内置 `Q_PROPERTY`，`setProperty("size", "sm")` 会失败且不会成为动态属性。务必使用：

```python
from InstructionX_UIKit.theme import set_property
set_property(widget, "size", "sm")     # 内部自动映射为 uiksize 动态属性
```

QSS 中 `[size="..."]` 与 `[uiksize="..."]` 两组选择器均已定义，实际生效的是 `uiksize`。组件库构造参数（如 `Button(size="sm")`）与 `set_size()` 方法已内置该映射。

**Q2：如何在无显示环境下测试 / 截图？**

```bash
QT_QPA_PLATFORM=offscreen python your_script.py
```

```python
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"   # 须在 import PySide6 之前
from PySide6.QtWidgets import QApplication
app = QApplication([])
w = MyWidget(); w.resize(400, 300); w.show()
w.grab().save("shot.png")                     # 离屏下 grab() 可用
```

在 `uniform_test` 或 `test` 分支可直接用 `python tests/test_xxx.py` 运行单个脚本，并行运行见[独立测试墙与 CI](#87-独立测试墙与-ci)。本地截图目录 `tests/shots/` 不提交。

**Q3：动画一闪而过 / 根本没动？**
动画对象被 Python 垃圾回收。`InstructionX_UIKit.anim.property` 的所有预设已把动画 parent 到目标控件，正常不会失效；如果你自己 new `QPropertyAnimation`，请保存引用：

```python
self._anim = QPropertyAnimation(w, b"pos", self)   # 给 parent 或存成员变量
self._anim.start()
```

**Q4：布局会把 slide_in、bounce、float_loop 等动画弹回原位吗？**
这些预设会为布局内的组件保留原来的位置，再在透明叠加层上绘制快照。若位移或光晕超出父容器的边界，请在容器内为动效留出空间。手动对布局中的组件执行 `pos` 或 `geometry` 动画时，布局刷新仍可能重置位置。

**Q5：已经有静态投影的控件能播放辉光或缩放吗？**
可以。`pulse_glow()`、`hover_lift()`、`blur_in()` 和 `zoom_in()` 取控件自身的快照，动画期间使用预设的视觉效果，结束后保留原有静态投影。每个 QWidget 只能安装一个 `QGraphicsEffect`，需要自行叠加其他 Qt 效果时，可分别挂在父容器和子控件上。

**Q6：主题切换后哪些东西需要手动处理？**
QSS 控件、组件库自绘控件和 `apply_shadow()` 安装的静态投影会自动跟随主题。修改或重置对应的 `shadow.*` 令牌时，已有投影也会立即更新。若调用方自行缓存了 `T()` 返回值，可在 `paintEvent` 中重新读取，或连接 `theme_changed` 信号更新缓存。

**Q7：Notification / Message / Popconfirm 的 anchor 传什么？**
传依附的窗口级控件（通常是主窗口 `self`），用于定位弹层；它们是非阻塞的，静态方法调用即显示并返回实例，可继续连接信号或 `dismiss()`。

**Q8：Dialog.confirm 为什么是回调而不是 exec()？**
组件库对话框走「非阻塞 + 回调」风格：`Dialog.confirm(parent, title, text, on_result=lambda ok: ...)`。需要阻塞语义的场合可用 `dlg.exec()`（Dialog 继承 QDialog），但推荐保持回调风格与 Notification / Popconfirm 一致。

**Q9：FormLayout 的 validator 怎么写？**
校验器接收字段「值」（由 `extract_value` 从控件提取，如 LineEdit 的 text()），返回 `True` / `None` 表示通过，返回字符串表示错误信息，`False` 表示「不合法」通用错误：

```python
form.add_row("邮箱", edit, required=True,
             validator=lambda v: "@" in v or "邮箱格式不正确")
```

**Q10：如何给 QLabel 做文字降级？**
QSS 内置了 `role` 动态属性选择器：

```python
from InstructionX_UIKit.theme import set_property
set_property(label, "role", "secondary")   # secondary / tertiary / hint
```

<a id="medical-contract"></a>
## 医疗适配契约（EXP）

需要先看本地预览时，可按[组件与公开样本对照表](DEMO-DATA.md#medical)选择数据。以下接口供宿主接入自己的授权数据。

通过 `InstructionX_UIKit.medical` 导入。读取方把单文件或目录交给 `SourceSet.local(path, limits=...)`，也可用 `SourceSet({name: bytes_or_handle})` 显式提供同组资源。句柄提供 `size` 和 `read_at(offset, length)`。文件只允许相同授权目录的相对关联项。调用者负责授权、传输和存储。

插件从 `Adapter` 派生，按需实现 `read(source, selection, cancel)`、`encode(document, profile)` 和 `close()`。用 `Manifest.json_schema()` 获取声明结构，`Manifest.from_dict(...)` 拒绝未知字段。清单中的 proof 与 license_ref 只是宿主核验所用引用。宿主独立核实授权、环境与构建后显式调用 `registry.install(manifest, probe, factory, approved=True)`。探测函数只看受限前缀与只读提示，返回 `Probe(score, edition)`。未知语义、同分和不兼容版本均不自动加载。通过 `MedicalError.code`、`stage` 和 `candidates` 处理失败。

`registry.open(source)` 返回可关闭会话。在调用方工作池用 `session.read_async(executor)` 读取，交付结果前调用 `session.check()`。调用 `registry.disable(plugin_id)` 或通过 `replace=True` 切换版本即撤销旧会话。隔离模式只接收宿主提供的进程代理工厂。写出能力独立声明，`Encoded` 返回新字节、引用和损失，不自动保存。

`SourceToken` 标记非身份来源和代次。`SignalBlock` 接受样本数 × 通道数的数组，可指定有理采样率、起始序号和时刻、逐点时间与质量掩码。每个 `Channel` 可带比例、零点、单位和标签。`SignalWindow` 持有只读分段和事件。图像、体、网格和显示事件分别使用 `FrameRef`、`Volume`、`Mesh` 和 `DisplayEvent`，用 `DocumentRef` 约束对象键与修订。缺少标定时只能报告原始值。

### 设备波形表

`read_signal_csv(source, token, mapping)` 读取宿主授权的 `SourceSet`，返回按时间段组织的 `SignalWindow`。用 `SignalMapping(columns, rate, time=..., time_scale_ns=..., seq=..., segment=...)` 指定采样率、时间列、每单位纳秒数、序号和分段列。每个 `SignalColumn(field, channel, missing=..., valid=..., quality=...)` 可指定原始缺失码、有效位或质量列。逗号小数需要明确设置 `decimal=","` 和其他列分隔符。无校准时不推断物理幅值。

### W01 多通道生理波形

`from InstructionX_UIKit.medical import WaveformView`。文件用 `view.set_document(block_or_window)` 装入，`set_channels(keys)` 选路，`set_window(seconds)` 调整窗口，`seek(stamp_ns)` 回看，`play(speed)` 播放，`freeze()` 冻结。`set_mode("scroll")` 滚动，`set_mode("sweep")` 扫线，`set_gain(value, channel=...)` 调单路相对倍率。波形按各通道绝对峰值分别归一化，不能按不同行的像素高度推断幅值。真实读数见 `sample_at(channel, time_ns)` 与 `sample_selected` 的原样本。空格切换播放或冻结，方向键平移，F6 遍历画面按钮，回车执行。滚轮或加减键缩放文件时窗，最大为当前记录的实际时长。`set_window()` 和走速调整也遵守文件上限。切换来源时重新应用请求的窗宽，实时输入不因初始缓存较短而缩窄。

实时先在界面线程调用 `send = view.bind_source(token, clock_map=...)`。生产线程只调用 `send(block)`，返回假表示拒收。信号块携带通道、连续序号、频率和源时间。更新代次会撤回旧来源。默认迟到 150 ms、静默 500 ms 可按设备策略调整。未绑定时钟时不能测采集时延。调用 `disconnect_source()` 标记断开，重新连接需要新代次。`stream_status()` 区分丢失、正常覆盖和来不及显示的覆盖。`visible_range_changed` 携带可见样本、源、观看和扫线状态。实时冻结保留最近一次已绘制的采样窗口，刚到达但未绘制的块留在后台。首帧之前冻结会读取已接收的块。后台继续接收并检查失联，`follow_latest()` 直接显示最新窗口。

真实窗口默认使用 Qt 自动选择的 QRhi 设备。对同步实时滚动的连续区间，波形和心电共用有界线段缓冲，按物理像素抗锯齿绘制。存在缺口、过密数据、扫线、卡尺或设备缺少实例化能力时保留 Canvas 路径，按连续区间分别保留原始顺序和峰谷。显式传入 `backend="canvas"` 可核对 Canvas，`backend="raster"` 可核对软件绘制。通过 `render_info()` 查看实际设备、缓冲占用和累计上传字节。`set_submit_observer()` 仅报告 Qt 提交，不能用来推断实际显示延迟。

### W02 十二导联心电图

`EcgView` 继承波形文件和实时入口。历史默认 `set_layout("3x4")`、`set_arrangement("sequential")`，10 秒记录从左到右各 2.5 秒。`set_arrangement("synchronous")` 让每列回到同一起点，节律条保留完整窗口。实时只支持同步，所有导联使用同一个完整时窗。`set_layout("6x2")`、`set_layout("12x1")` 改变列数。`set_rhythm("II")` 设置长条，传入 `None` 关闭。长布局上下键或滚轮滚动，Ctrl+滚轮调时窗。纸面能完整放下时也可以直接滚轮缩放，尽量保持指针下的采样时刻。手动放大时每栏至少保留两个采样周期，记录更短时按实际时长显示。`set_leads(keys, labels=...)` 显式映射输入与显示名。未提供的导联保留原槽位。

走速 `set_speed(25)` 与增益 `set_gain(10)` 使用 mm/s 和 mm/mV 相对标尺，参考脉冲和菜单项均由宿主配置。Demo 调用 `set_paper_controls(speeds=(12.5, 25, 50), gains=(2.5, 5, 10, 20), pulse=(1, 200))`，脉冲参数依次为毫伏、毫秒。省略脉冲时不显示标定，省略某组选项时只显示当前标尺。纸格缩放不改变原始读数或通道标定。屏幕物理尺寸未经校准。按 mV、µV、uV 或 V 换算，未知单位保留空槽。点击波形从 `lead_selected` 取实际通道、窗口、样本、节律标志、来源和布局修订。`set_events([(time_ns, text), ...])` 添加宿主事件。示例中的「同步回放」按时钟发送本地记录的块，到达文件末尾即停，不连接设备。

### W03 波形卡尺层

在已有 `WaveformView` 或 `EcgView` 上创建 `tool = SignalCaliperLayer(view, channels=keys, channel=key)`。调用 `set_cursor("A", key, sequence, segment=...)` 和 `set_cursor("B", ...)` 定位到原始点。A、B 键切换端点，方向键移动一个点，按 Shift 移动十点，Ctrl+Z 撤销，Esc 隐藏。可单独设置 `set_snap()`、`set_aligned()`、`set_mode("single" | "dual" | "interval")`。需要返回原图时调用 `set_visible(False)`，移除用 `detach()`。

`interval_changed` 与 `interval()` 返回两个原样本及 B−A 的带符号时差和幅差。缺口或跨段两项均为空，单位不一致时只报告时差。冻结后 `export_json()` 返回独立 UTF-8 字节，`import_json()` 核对通道、原序号、时基、标定、单位、代次与修订。宿主负责存取。共享的 `encode_annotations`、`decode_annotations` 按完整引用核对版本，不覆盖原文件。

### WFDB 与 JSON 信号

`read_wfdb(SourceSet.local(header_path), token, annotations=relative_name)` 读取信号及可选 MIT 事件，附加原文默认不显示。支持 16、61、80、160、24、32、212、310、311。对未覆盖的编码用 `wfdb_header()` 仅浏览头字段。按原始交织帧校验后再处理正向错位，多频信号按原频率返回。固定布局和带零长度布局头的变布局记录保留各段原始增益，变布局按明确信号名和单位对应。缺少整个分段和声明空段分别用 `window.gaps` 中的 `missing_part` 和 `gap` 记录。时间边界用 `window.extent`，未取得的尾段也包含在内。校验失败、截断、未知编码和不明确的通道布局拒收。字段与字节顺序参考 PhysioNet 的[头格式](https://physionet.org/physiotools/wag/header-5.htm)、[信号编码](https://physionet.org/physiotools/wag/signal-5.htm)与[注记说明](https://physionet.org/physiotools/wag/annot-5.htm)。

`read_signal_json(source, token, mapping, records=("series", "rows"))` 在指定路径读取对象数组。顶层为数组可省略 records。映射和 CSV 共用，数字按原始计数保留，缺测、无效码与零分别处理。

### DICOM 复用波形与短字段

以 `doc = read_dicom(source)` 获取元素索引，`read_dicom_waveform(doc, token, group=0, names=...)` 按零基复用组与显式通道键读取原始交错值。原单位不作推测，灵敏度、校正系数、基线或单位不全时仅供原值检查。填充值按通道掩蔽，非零通道偏移单独保留。可用 `doc.field_tree(allowed=...)` 选择允许显示的标签，默认无敏感原文。约束见 DICOM 的[文件封装](https://dicom.nema.org/medical/dicom/current/output/chtml/part10/chapter_7.html)、[数据元素结构](https://dicom.nema.org/medical/dicom/current/output/chtml/part05/chapter_7.html)和[波形模块](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.10.9.html)。

### 经典 DICOM 序列

`dicom_index(SourceSet.local(folder))` 检查 Part 10 前缀，读取目录或 DICOMDIR 的同根引用。按检查、序列、坐标系、方向、像素间距与时间维分组。先检查返回的 `failures` 和每组的 `reasons`，再用 `read_dicom_frame(dataset, token, index=0)` 按零基帧取像素，或用 `series.volume(token)` 构造已验证的规则体。重复层、间距异常和未知几何不生成体。局部量测和跨帧配准分别检查几何和参考坐标系。

`dataset.private(group, creator, offset, vr=...)` 按当前序列项的创建者定位，未声明 VR 时只返回元素范围。获授权的显式小端封装语法可传入 `extra_syntaxes` 并分别登记 `codecs[syntax]` 解码器。未知语法与错误长度直接拒收。几何参考[影像平面](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.7.6.2.html)，私有标签参考[私有元素作用域](https://dicom.nema.org/medical/dicom/current/output/chtml/part05/sect_7.8.html)。

### X01 DICOM 标签查看器

`DicomElementView.set_document(doc.field_tree(allowed), frame_key=..., names=...)` 接受经过脱敏的字段树。请在工作线程建立树，只将已授权内容交给界面。`find(text)` 分批匹配，`previous_match()` 和 `next_match()` 展开路径，`element_selected` 发出一基序列项号、标签、帧和字节位置。私有字段开关只影响结构显示，不放开读取限制。

#### 序列缩略条

`SeriesStrip.set_entries(rows, provider=...)` 接受 `SeriesEntry(key, title, count, group, revision, thumbnail)` 列表。异步提供者接收条目、物理像素大小、取消令牌，返回独立的 `QImage`，不得访问窗口。可用 `frame_image(frame)` 从源像素生成预览。按 Ctrl 切换单项，Shift 连选，左右方向键和 Home、End 导航。`set_group(key)` 过滤分组，`selection_changed` 给出当前键及选中键元组。需要联动大图时由宿主通过 `set_preview(widget)` 装配独立视口、读取原帧。预览不作为测量数据。

#### 医学影像视口

`ImageViewport.set_document(frame_or_frames, index=0, title="")` 装入只读 `FrameRef`。大序列用 `set_sequence(refs)`，将 `frame_requested` 提供的引用及请求编号交给宿主任务，再在界面线程调用 `present_frame(ticket, frame_or_none)`。过期请求和错误修订返回 False，缺帧不沿用旧内容。播放时，宿主可先异步准备下一帧，核对播放请求仍有效，再以 `set_frame_index(i, prepared=frame)` 一次提交位置与图像。仅适用于 `set_sequence` 模式。引用不匹配时拒绝切换。序列索引属于浏览顺序，时间来自逐帧标记。`frame_changed` 是内容状态通知，实际显示另行取证。

图像工具栏包括翻层、平移、缩放、调窗、旋转、探针和临时测距。中键平移，右键调窗。方向键、滚轮翻层，Ctrl 加滚轮围绕光标缩放，I 反相，H、V 镜像，R 转 90 度，0 复位。`set_view` 中的角度为顺时针，水平和垂直镜像作用在旋转后。`image_to_view` 和 `view_to_image` 在逻辑坐标和零基像素中心之间转换。未知标定仅返回像素长度，缺少空间方向时隐藏侧别。灰阶用 [DICOM LINEAR 窗](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.11.2.html)；非 LINEAR 输入不套用该窗。`probe_at` 读取原数据，反相与显示窗不改变读数。

#### 方向与标尺层

`axis = OrientationLayer(view, length=None, badges=True)` 将角标和标尺装到影像视口。`set_parts(directions=True, ruler=True)` 控制各自可见性，`set_length(value)` 固定标尺代表的真实长度。`axis.state()` 给出物理长度、逻辑像素跨度、方向和绑定的帧。屏幕左、右、上、下依次对应 `marks` 四项。仅已声明的 LPS、RAS 空间计算侧别。极窄视口或无可信间距时省略标尺。`detach()` 解除连接。

#### 窗宽窗位编辑器

`WindowLevelEditor.set_document(frame)` 以有效灰度生成分布。大数据可在工作线程统计，再把等宽分箱、输入范围和宿主预设交给 `set_histogram(counts, (low, high), window=(center, width), presets=...)`。预设是键到（显示名、中心、宽度）的映射。`window_changed` 报告窗口、附加反相、单位和预设键。直方图上下键选择低端、中点、高端，左右键调节。端点交叉收敛至阈值窗。非法宽度和非有限数值被拒绝。宿主只把中心、宽度和反相交给 `ImageViewport.set_window`。

#### 二维标注的源值与测量

`image_annotation(frame, key, kind, anchors)` 使用零基像素中心的列、行坐标。`measure_image(frame, item)` 按原始仿射计算点、折线、线段、夹角、矩形、椭圆及简单多边形。区域覆盖包括落在边界的像素中心，圆椭圆周长以 512 个等角采样点作周期积分。统计从有效原值按帧系数换算，标准差除以有效数量。面积单位是长度单位的平方。只在宿主显式提供资产版本并核对帧号、坐标、校准和结果后，`migrate_image_annotation` 才会把旧版单直线 JSON 转成新的 `Annotation`。写出使用独立的 `encode_annotations` 字节串。

#### 标注与二维测量层

`layer = AnnotationLayer(view)` 装配工具栏和图元清单。`panel=False` 保留宿主工具栏。`set_tool` 支持点、直线、折线、角、箭头、文字、椭圆、矩形和多边形。拖动可画直线，选取后拖端点或整体。连续点击三点量角。多边形或折线用回车或右键结束，Esc 取消，Ctrl+Z、Ctrl+Y 撤销和重做。文字由宿主处理 `text_requested` 后调用 `add`。只读和锁定会限制修改。

`annotations_changed` 给出编辑差量，`statistics_ready` 只返回仍属于当前图元的统计结果。`set_annotations` 或 `import_json` 整体载入，`unresolved` 返回失配原因。`export_json()` 生成独立字节串，遇到未解析引用必须明确 `include_unresolved=True` 保留，不能静默丢弃。原始标注和导出文件由宿主单独保存和控制访问。

#### 多平面重建视口

`MprView.set_document(volume)` 需要有可信仿射的三维 `Volume`，显式标为不规则的堆栈不能用于重建。`set_layout` 接受 grid、linked 或单面 axial、coronal、sagittal。`set_angles(x, y, z)` 以同一物理交点旋转三条正交轴。`set_projection(mode, thickness)` 支持平面、最大、最小与平均值厚层投影。`set_position(xyz, space="index")` 的分量按列、行、层排列，默认世界空间。`sample_at` 读取换算值，不用投影结果替代原体素。

中键平移，滚轮逐层定位，Ctrl 加滚轮缩放，Shift 拖动斜切，厚层模式下 Shift 加滚轮调整厚度，再次点按厚层按钮选择投影。`plane_changed` 的 `revision` 适用于同一画面的所有分区。原生 QRhi 在一次绘制中采样同一份三维纹理，软件路径按同一仿射逐片计算。右下体绘制区用中键或左键旋转，Shift 或 Ctrl 加中键平移，滚轮围绕光标缩放，左键单击反查共享交点。`set_preview(angles=..., crop=..., mode=..., pan=(dx, dy), zoom=1.16)` 设置三维分区，平移单位为逻辑像素。`plane_state()["preview"]` 读取三维分区状态。移动相机不会改变三个切面的角度、缩放和定位。

#### 十字定位和空间联动

`link = ViewLink()` 后为每个视口创建 `CrosshairLayer(view, link=link)`。`set_mode` 选择 free、snap 或 locked。`MprView(layout="linked")` 使用一个主分区和两个正交辅助分区。方向键沿当前平面移动，PageUp、PageDown 沿法线移动。二维宿主拒收离开当前帧的世界点。只有双方参考标识、方向空间和单位均已确认且相同，才同步世界点。相同来源的不同代次、重复事务和返回给发起者的消息均会拒收。`accept_position` 可接收宿主转发的同契约事务。

#### 三维体绘制视口

`VolumeView.set_document(volume, step=None)` 只接受已标定规则体，默认以最小空间尺度的 0.55 倍固定步长取样。超过 4,096 步或 `max_bytes` 纹理预算时拒绝并通知宿主。`set_camera` 控制角度、缩放、正交或透视及世界焦点。`set_camera(focus=world, pan=(dx, dy))` 固定世界旋转中心并以逻辑像素平移显示，`camera()` 分别返回这两项。左键或中键绕当前屏幕方向旋转，Shift 或 Ctrl 加中键平移，滚轮围绕光标缩放，右键拖动调窗。三维传递函数预览、多平面重建的三维分区及网格视图沿用相同的中键手势。转弯时旋转轴随当前移动方向更新，连续拖过半圈后仍可直接上下或左右转动。沿原轨迹反向拖回可恢复姿态。三维视口在平移中滚动可连续缩放，按 Esc 停止当前手势并保留已到达的姿态。`set_crop` 的三对边界按 X、Y、Z 归一化到整个体素外盒。八个角点可拖拽，按住 Shift 沿纵深调整。方向键微调相机或焦点滑块。`set_controls(False)` 用全窗显示。

在支持的 QRhi 设备上，较大的整数体会在后台按 8³ 体素建立极值索引，超出索引容量时改用 16³ 体素分块。体绘制和多平面三维预览只跳过不会改变结果的区段，拖动和松手时沿用相同的物理步长与显示分辨率。索引最多 4 MiB。正交视图还会用 12 KiB 的屏幕分区表缩短射线的首尾空段，保留原始采样位置。有限值构成的单精度浮点体使用同样的分区表，按 16³ 体素保留原精度上下界，不量化或改写源纹理。包含非有限值的浮点体仍逐点检查有效性。切换到透视、超出深度编码范围或投影不稳定时，自动退回完整射线。纹理预算不足、数据密集或设备不支持时可直接沿射线采样。用 `render_info()["block_index"]` 查看最近一次绘制是否使用索引，`block_upload_bytes` 统计索引累计上传字节数，已计入 `uploaded_bytes`。

`set_mode` 支持 composite、mip、minip。`set_transfer` 接受位置、颜色及不透明度组成的节点，按严格递增的 0 到 1 排列。透明度按物理步长修正，累计至少 99.5% 后可终止采样。合成模式的 `pick(point)` 返回累计不透明度首次达到 10% 的样本，极值投影采用沿射线首次命中的极值。纯透明合成无可信点时为 None，单击不会读回整张图像。投影位置与裁剪框共用相机模型。

#### 授权网格文件

`read_mesh(source, token, format=None, key=..., partition=...)` 按内容或明确语法读取 STL、PLY、OBJ。STL 重合点合并，PLY 按声明属性次序和类型读取顶点与颜色，可选面。OBJ 保持独立法向及 UV 角点索引，材质名称只作为相对引用记录。多边形按首点扇形拆分，非凸面应先由宿主三角化。退化面不进入可拾取几何，单独列入 `materials`；越界索引拒收。未知标尺只使用模型单位，宿主须同时提供 `unit`、`scale` 和 `calibration` 才能声明物理值。格式参考 [STL 二进制记录](https://www.loc.gov/preservation/digital/formats/fdd/fdd000505.shtml)、[PLY 原始规范](https://gamma-web.iacs.umd.edu/POWERPLANT/papers/ply.pdf) 和 [Wavefront OBJ](https://www.loc.gov/preservation/digital/formats/fdd/fdd000507.shtml)。

#### 口内扫描与网格视口 `MeshView`（D02 / L04）

从 [Zenodo 的研究数据页](https://zenodo.org/records/11280343) 取得 `3485_Clinical_Trial.zip` 中 `3485_Clinical_Trial/Sirona/T0/` 的 `3485_OnyxCeph3_Export_OK.stl` 和 `3485_OnyxCeph3_Export_UK.stl`，保留文件名放入 `data/medical/tanner/v1/`。搜索「口扫」打开手册。Demo 只读取校验通过的原始网格，不自动联网。见[两份文件的摘要、论文和署名](../THIRD-PARTY.md#medical-data)。

```python
from InstructionX_UIKit.medical import MeshView, SourceSet, SourceToken, read_mesh

# 读取可放入宿主工作线程。只把不可变结果交给界面线程。
mesh = read_mesh(SourceSet.local(path), SourceToken("viewer", 1), partition="surface")
view = MeshView(parent)
view.set_document(mesh, names={"surface": title})
view.set_mode("wire")
view.set_clip((1, 0, 0, 0), guide_only=True)
view.surface_picked.connect(handle_pick)
```

- `solid`、`wire`、`points` 分别显示着色曲面、选中分区的线框或点云。无面时只拾取点。每层可调用 `set_visible`、`set_opacity` 和 `set_texture`。纹理由宿主授权并提供，缺失时保留几何。无设备时仅支持受限规模的软件参考绘制。
- 中键绕当前可见分区的包围盒中心旋转，前表面随鼠标移动。Shift 或 Ctrl 加中键平移，右键也可平移。旋转工具保留左键拖动，单击拾取。滚轮或触控板围绕光标缩放，方向键转动，0 重置。剖切状态可用左键拖动偏移或选择坐标轴。显示用 `offsets` 不改变原始点。`poses` 是刚性变换，跨层测量还需要 `registered`、共同参考空间和有来源的相同单位。
- 界面线程调用 `apply_patch(MeshPatch(base, mesh), ready=False, ttl_ms=...)`。宿主确认边界后用 `commit_patch(partition, mesh.ref)` 发布。变换冲突、修订跳号或超时会触发 `snapshot_requested`。用 `replace_partition` 补同源全量快照，切源则重新调用 `set_document`。空格冻结或跟随最新，不回放积压。失效期间禁止复用旧锚点。

#### 三维视角拖动

在 `VolumeView`、`MprView` 的三维分区、`MeshView`、曲面测量和传递函数的内嵌预览中，按住中键拖动可旋转，按住 Shift 或 Ctrl 加中键可平移。滚轮和触控板以光标为缩放中心。选择测量或裁剪工具后，仍可用中键调整视角，左键留给当前工具。按 Esc、切出窗口或失去鼠标捕获时保留当前姿态并结束拖动。旋转或平移中调用 `set_camera` 或 `set_preview` 也能从新的姿态继续。

#### 三维观察方向

VolumeView、MprView 的三维预览和 MeshView 在左下角按当前相机投影绘制正交方片。正对时显示一面，倾斜时显示两面或三面，底部按面积最大的可见面标出观察侧。它不改变相机和鼠标的操作区域。

LPS、RAS 体使用扫描坐标的 L/R、A/P、H/F，字母指向相机所在侧。未声明此类空间的体和网格显示模型轴的正负号及坐标平面。主机可用 `set_texts()` 覆盖方向字母、轴名、平面和斜视文案。动物标本的扫描坐标不保证与标本自身的解剖方向一致。

#### 曲面标注与测量层（EXP）

在网格视口上安装 `layer = SurfaceMeasureLayer(view, mode="path")`。点选两处比较三维直线与沿网格边的近似路径，按住端点拖动，松开后提交一次编辑。空白处拖动旋转，右键平移，滚轮缩放。Shift 加方向键移动光标，加 Ctrl 时每步十个逻辑像素，回车添加锚点。PageUp、PageDown 切换记录，Delete 删除，Ctrl 加 Z 或 Y 撤销或重做。

```python
from InstructionX_UIKit.medical import MeshView, SurfaceMeasureLayer

view = MeshView()
layer = SurfaceMeasureLayer(view)
view.set_document(mesh)  # 宿主提供已获准的三角网格
layer.measurement_changed.connect(on_measurement)
# 也可用 layer.add_pick(view.pick(pos)) 提交有效命中。
# 在同一来源、分区和修订的视图中操作
payload = layer.export_json()
layer.import_json(payload)
```

`distance` 与 `path` 使用两点，`angle` 取中间点夹角，`section` 按三点与网格求交，返回分段及其长度之和，`point` 记录单点。直接输入用 `add(mode, anchors)`，锚点给出 `partition` 和 `face`、`barycentric`，或一个 `vertex`。未提供三角面的点云没有沿面路径。路径在端点所在面内连接相邻顶点，中途沿网格边搜索。断开网格仅可报告空间直线。检查 `measurement()["reason"]`，计算过程中 `surface.pending` 尚无路径数值，`local` 是原始顶点空间，`world` 包含已确认比例与配准，忽略展示偏移。

物理单位同时需要 `Mesh.unit`、正比例和 `calibration`。更正标尺后，由宿主明确传入 `set_annotations(items, recalibrate=True)` 重算。拓扑、位姿、坐标空间或来源版本变化仍须重新核对。标注不写入模型，`issues()` 中尚待核对的记录禁止直接导出。手册可使用第三方说明所列的 Tanner 上颌 STL，本地未提供文件时显示空态。

#### 牙位图（EXP）

通过 `chart = Odontogram()` 创建牙位图。由宿主调用 `chart.set_document(ref, teeth, system="FDI")`。输入可为纯编号列表，也可按牙位传入 `code`、`state`、`label`、`areas`、`role`。每项可独立指定 `system`。支持 FDI 与 Universal 的 32 个恒牙及 20 个乳牙常规编号，外部体系须同时传原编号和明确的 `fdi`。状态有 present、unknown、missing、unerupted、implant、fragment、restored 和 marked。未给记录的位置不允许点选。牙位的 role、按状态传入的 palette 和按牙面指定的 areas 均使用去除 color. 前缀的颜色令牌名。

`set_view(dentition="mixed", mirrored=True, numbering="source")` 可以切换混合牙列、镜像和原码。按住 Ctrl 多选，Shift 拖动框选，按数字 1 至 5 选择上、右、下、左、中央牙面。M 和 D 为近中、远中，F 或 B 为唇颊侧，P 或 L 为腭舌侧，I 或 O 为切缘或咬合面。`teeth_selected` 保留来源修订及每颗牙原编号。宿主用 `set_selection()` 按 FDI 键定位，同源更新用 `update_teeth()`。

下载 [DenPAR 原始包](https://zenodo.org/records/16645076)，置于 `data/medical/denpar/v1/`，保留文件名和压缩格式。Demo 按原表行切换，不跨片合并，核验条件及文献见[第三方说明](../THIRD-PARTY.md#medical-data)。

#### 患者信息条（EXP）

创建 `PatientBanner(masked=True)`，以 `set_document(DisplayEvent(ref, {"fields": slots}))` 安装完整摘要。每个槽位须有非敏感稳定键 `key` 和已获准显示的 `value`。另可传字段标题 `label`、类型 `kind`（identity、field、detail、flag、note）、标记色 `tone` 和专用遮蔽文字 `masked`。不得在键、标题、替代文案或引用中放入身份值。宽度不足时按字段换行，布局应尊重 `heightForWidth()`。

`set_masked(True)` 同时遮蔽所有槽位和辅助说明，禁止从组件复制。未遮蔽时也要显式 `set_copy_enabled(True)` 才允许 Ctrl 加 C。左右键选择字段，回车发出仅含键和来源引用的 `field_activated`。组件不清理系统剪贴板中的既有内容，也不替代宿主的权限边界。切源用完整事件，修订用 `apply_event()`。过期、掉线或跳号时清空可见字段，等待宿主提供完整快照。

[PhysioNet 公开演示库](https://physionet.org/content/mimic-iv-demo/2.2/hosp/#files)的 `patients.csv.gz` 和 `admissions.csv.gz` 放入 `data/medical/mimic-iv-demo/2.2/hosp/` 后可对照四种显示方式。文献和许可见[第三方说明](../THIRD-PARTY.md#medical-data)。

#### 远呼状态单元（EXP）

用 `CallTile.set_document(event)` 装入一个 DisplayEvent，`values` 的 location、category、wait 和 stamp 由宿主提供。call、talk 各以 text、tone 和可选 active 表示状态。两者相互独立。动作栏按 `actions` 创建最多四个原生按钮，每个动作有 key、text、variant 和 enabled。通过 `action_button(key)` 取得当前按钮配置图标。按下后如果数据版本改变，此次点击不作用于新版本。

`action_requested` 仅报告动作键、来源引用、观测版本和来源状态。宿主确认后用 `apply_event()` 提交新状态。差分必须连续，跳号会保留末次状态并请求全量。使用本机单调纳秒指定 expires_ns。失联、跳号或过期时暂停通常动作，仅允许显式设置 `offline=True` 的操作，开启只读后所有动作停用。没有内置音视频、呼叫路由或等待值外推。

Demo 从 [MIMIC-IV Demo 2.2](https://physionet.org/content/mimic-iv-demo/2.2/hosp/#files) 的 `transfers.csv.gz` 中只读取科室名。文件放在 `data/medical/mimic-iv-demo/2.2/hosp/`。点击开始后由 Demo 本地处理等待、响应、通话、挂断和失联。

#### 科研体的时相与坐标

通过 `medical.read_nifti(source, token, key="series-a")` 读取 NIfTI-1 或 NIfTI-2 的单文件标量 .nii 和 .nii.gz。使用 `SourceSet` 限制输入、展开容量和总层数。四维体按时间、层、行、列保留原值，`medical.volume_at(volume, index)` 取得带独立时相引用的三维体，交由 MPR 和体绘制组件。缩放和偏移仍保存在体上。无可信时间单位时 `dimensions["interval_ns"]` 为 `None`。

空间矩阵按 RAS 解释，已知的空间单位统一换算到毫米。检查 `dimensions["conflict"]`、`dimensions["transforms"]` 和 `geometry.calibrated`。qform 与 sform 不一致时默认禁用空间换算，可由宿主核实后在读取时明确指定 `transform="qform"` 或 `"sform"`。跨对象测量需要宿主确认共同空间与变换。不同文件应使用不同来源键。双文件、复数、向量和更高维度未声明支持。

#### 帧号与有效区间

`medical.FramePoint(ref, number, timestamp_ns=None, duration_ns=None)` 只保存一个源帧的引用和位置。帧号严格递增，缺帧保留原编号。可用纳秒持续长度标出每帧有效区间。没有完整时间戳时使用帧序号，不把像素间距、空间层号或外部设备的刷新率当作采集时钟。

#### FrameNavigator 帧与时间轴

将同一来源的 `FramePoint` 序列交给 `set_document(points)`，监听 `frame_requested`，以事件里的引用和序号取帧。宿主显示影像后调用 `present_frame(event["ticket"], frame.ref)`，读取失败时传入 `None`。已知显示帧时可在初始化传入 `current=帧号`。调用 `set_thumbnail(ref, image)` 补充缩略图，缩放只影响缩略条。游标进入缺口时没有新的影像请求，`state()["displayed"]` 仍报告最后确认帧。

按左右键逐帧，Shift 加速，Home 和 End 到达两端。I 和 O 或拖动两端把手设置循环首尾，L 切换循环，空格播放或暂停。设置 `live=True` 后在界面线程调用 `append_frames`。冻结时游标、相对时间和缩略图使用保留的索引窗口，`state()["newest"]` 仍报告最新输入。逐帧前进超出冻结窗口时，进入仍可用的实时区间，`follow_latest()` 直接请求最新完整帧。图像和标注由宿主保存。图像渲染和实际显示延迟应单独记录。如已按[第三方说明](../THIRD-PARTY.md#medical-data)建立本地索引，帧导航器优先显示 1760 × 1760 轴位视频，播放进度使用视频的采样时间。可切换到 0.1 mm 的 1,148 层浮点原始影像，或 0.5 mm 的 256 层结构像。空间层按层号定位，主图使用原始像素，仅缩略条生成小图。支持选择未压缩三维 `.nii`，通过 `open_nifti` 按层读取，未生成播放时基。可改选静息态扫描，按真实时间播放 [OpenNeuro 的三组回波](https://openneuro.org/datasets/ds006926/versions/1.0.0)，文件名见[第三方说明](../THIRD-PARTY.md#medical-data)。

#### 不规则的影像维度表

用 `medical.DimensionAxis(key, labels, title, unit, spatial)` 描述一个维度。通过 `medical.DimensionIndex(axes, [(indices, ref), ...], revision=n)` 记录有效组合。索引从零开始，显示文本、单位、源引用和修订由宿主提供。未出现的组合保留为空。若存在重复组合，`candidates(indices)` 会列出全部候选，`resolve(indices)` 只返回唯一候选，避免自动覆盖。

#### DimensionSelector 多维索引器

使用 `set_document(index, current={"time": 0, "echo": 1, "layer": 3})` 设置一个实际存在的组合。轴名与维度数量取决于宿主。可通过 `set_matrix_axes("time", "echo")` 固定其余维度，矩阵中缺失和冲突的组合不可选。方向键在可见组合间移动。收到 `index_changed` 后，宿主按 `event["ref"]` 读取影像，完成时先判断 `selector.accepts(event)` 再发布，避免快速切换时串帧。手册可切换[原生 0.5 mm 等体素四回波](https://openneuro.org/datasets/ds007418/versions/1.0.5)与静息态数据。前者只导航回波和空间层，每次按需读取 360 × 480 个浮点采样，未生成额外时相。后者 [OpenNeuro 三组静息态回波](https://openneuro.org/datasets/ds006926/versions/1.0.0) 使用 200 个时间点和 40 个层位。自选文件只使用该文件实际提供的维度。

#### 压缩媒体集

用 `medical.media_sources(source, cancel=cancel)` 将单层 ZIP 作为命名资源集合传给 `medical.dicom_index`，读取 DICOMDIR、实例与缺件列表。只支持存储和 Deflate，保持相对目录，不写入磁盘。拒绝加密、链接、越界路径和歧义媒体目录。总展开量、文件数、深度、取消期限由 `Limits` 限定，压缩比上限默认 256。缺件补齐后应重建索引。

#### 增强型 DICOM CT 与 MR

用 `enhanced_series(dataset, token, revision=1, titles=axis_names)` 取得逐帧维度。把 `series.index` 交给 `DimensionSelector`，按 `series.frame(indices)` 读取选中帧。生成三维体时只传入非空间维，例如 `series.volume({"time": 1, "echo": 0})`。空间层按实际位置排序，冲突、缺层、未知几何、无效像素、异单位或不规则层距不合成为可测规则体。共享及逐帧功能组支持层序、时间、回波、扩散权重、梯度及心动相。未知指针保留维度序号，不把它解释为实测值。

#### 大体积 NIfTI 的逐层读取

未压缩单文件可用 `open_nifti(source, token)` 创建只读索引 `NiftiSlices`。输入集合的 `max_bytes` 约束文件总大小，`max_frames` 约束总层数，`decoded_bytes` 至少应能容纳单层。访问仅取文件头与所请求的完整原始层。宿主负责在索引存续期间保持来源不变，并在后台调用可能阻塞的读取。

```python
from InstructionX_UIKit.medical import Limits, SourceSet, open_nifti

source = SourceSet.local(path, limits=Limits(max_bytes=approved_file_bytes))
scan = open_nifti(source, token, cancel=cancel)
frame = scan.frame(scan.shape[-3] // 2, time=0, cancel=cancel)
```

层和时相均从零开始。三维帧引用的 fields 为 `(layer,)`，四维为 `(time, layer)`。只在有可靠时基时返回相对时间。压缩文件可用 `read_nifti` 在预算内整卷读取，或由宿主校验后解压到受控的本地文件再创建索引。

#### DICOM 封装帧与解码边界

可先调用 `read_dicom(source)` 浏览已识别的显式小端封装语法标签，再用 `read_dicom_frame(doc, token, index=n, cancel=cancel)` 读取一帧。支持 RLE 的 8 位、16 位灰阶。分帧核对基本和扩展偏移表，无表时多帧需一个片段对应一帧。歧义、截断或越界返回独立错误码，不能以空白图替代。已识别语法仍可能返回 `dicom.no_decoder`。宿主可对单一传输语法使用 `codecs={uid: decode}`，返回值须为经验证的未压缩小端字节。

#### 颜色、有损记录与定量用途

原生 RGB 支持交织和分平面，YBR_FULL 与原生 YBR_FULL_422 转为 RGB。可通过 `frame.dimensions["original_photometric"]` 追溯原始光度。压缩颜色的外部解码器应返回交织的 uint8 RGB。帧带有损历史或用途未验证时，`FrameRef.allows(purpose)` 默认关闭探针、几何量测和区域统计。宿主单独核验用途后，方可用 `dataclasses.replace(frame, dimensions=dict(frame.dimensions, verified_uses=("geometry",)))` 明确许可对应项。可选键为 `probe`、`geometry`、`statistics`，彼此独立。有损标记在关闭普通标题时仍保留，可用 `set_texts({"lossy": text})` 本地化。

#### JPEG、PNG 与多页 TIFF

用 `read_photo(source, token, page=0, key=photo_id, cancel=cancel)` 读取一张原尺寸图片。可在工作线程按零基页码读入，`frame.dimensions["frames"]` 为总页数，`stored_shape` 为方向归正前的行列。多文件使用宿主给定的独立 key。支持 8 位彩色、8/16 位灰阶 PNG 和常用经典 TIFF 编码，JPEG 原片默认限制量测。医学影像视口底部选择「DenPAR 高清牙片」可浏览四张原始牙片，文件位置见[第三方说明](../THIRD-PARTY.md#medical-data)。未按打印 DPI 推断物理标尺。拒绝动画 PNG、未知色深和页链循环。

#### DICOM JPEG 基线

传输语法 `1.2.840.10008.1.2.4.50` 仅按 8 位基线灰阶或 RGB / YBR 三通道解码。尺寸、通道、精度和变换必须一致。DICOM 像素不使用 JPEG 内嵌照片的方向替代空间几何。RGB 未声明变换时遵循数据集的光度说明，拒绝冲突标记。

#### DICOM JPEG 2000

原始码流限定为全精度 8 或 16 位单通道和 8 位三通道，支持 RGB、可逆和不可逆颜色变换。分量、符号、网格、量化和传输语法必须一致，单分量覆盖模式暂不接受。使用现有 qrcode[pil] 环境内的 Pillow 解码能力，缺少 OpenJPEG 时保留字段并返回 `dicom.no_decoder`。允许有损的 .91 语法按未验证的量测来源处理。

#### DICOM 无损 JPEG

支持 .57 的七种预测和 .70 的第一种预测，读取非层次 Huffman 编码的同尺寸灰阶、RGB 分量以及行边界重启。按编码精度恢复 16 位模差值。遇到降精度变换、分量缺失、错误重启编号或其他编码模式时返回明确错误，保留来源标签。

#### DICOM JPEG-LS

传输语法 .80 和 .81 支持同网格的灰阶与 RGB。识别逐分量、逐行与逐样本交织，核查预设阈值、重启边界和 NEAR。无损声明不得包含非零误差参数。近无损帧按受限用途显示。拒绝未实现的色彩变换、映射表和点变换。

#### 超声多帧与区域标尺

用 `cine_points(doc, token)` 读取索引并交给 `FrameNavigator.set_document`，界面需要图像时使用同一来源调用 `read_dicom_frame`。从指针明确指定的帧时间或时间增量向量和延迟构建纳秒时基，缺失或矛盾时仅保留一基帧号。持续时间未知时不以推荐播放速度代替采集时间。

区域序列保存在 `frame.dimensions["regions"]`。通过 `frame.measurement_geometry(anchors)` 取得测量几何。只有顶点外接框完全落在单一二维标定区域且两轴均为厘米时才换算毫米。跨区、方向单位不合、标定不明或重叠时只返回像素域。方向标签和标尺不会将局部标定扩展到整幅影像。

#### 颅颌面体与口扫定位

经典 CT 序列或增强 CT、X-Ray 3D Craniofacial 数据集可以交给 `read_cbct(document, token, fixed=...)`。多组回波或时相必须显式选择。灰度单位不明时保留空单位。斜切只由输入几何定位，不能凭文件名或牙位分组推断配准。

```python
from InstructionX_UIKit.medical import SpatialMapping

mapping = SpatialMapping(mesh.ref, volume.ref, matrix_mm, revision, confirmed=verified)
if mapping.accepts(mesh, volume):
    point = mapping.locate_surface(mesh, volume, hit)
    mpr.set_position(point["world"])
```

`matrix_mm` 将来源的毫米世界坐标映射到目标的毫米世界坐标。拾取使用原始局部坐标，模型的比例只应用一次，显示分离位移不会进入量测。用 `map_index` 传递连续索引，`map_world` 传递毫米坐标，反向需显式 `inverse()`。换源、换颌、修订改变或未确认时只允许独立查看。

#### NRRD 和独立头

`medical.read_nrrd(source, token, name=None, key=None, revision=0, cancel=None)` 读取内嵌或同一授权集合内的单个关联载荷，支持 raw 和单成员 gzip。`Volume.voxels` 的末三维按层、行、列排列。独立的 list、vector 或 time 轴移至最前，原始轴信息保存在 `dimensions`。仿射按列向量和原点解释，已知长度单位换算到毫米。未知方向或未标明单位不用于空间联动。读入标签保持整数，分段和用途由宿主指定。

#### 单文件 MetaImage 和关联 RAW

`medical.read_metaimage(source, token, name=None, space="LPS", unit_mm=1.)` 读取三维单通道二进制 MHA、MHD，保留原始存储值。支持两种端序、单成员 zlib 以及单个关联资源。逐轴应用方向、原点和非等距步长。使用其他坐标约定时由调用者指定空间和单位到毫米的比例，未知单位传 `unit_mm=None`。不依靠缺失字段补全配准。

#### 体绘制颜色和不透明度查找表

`medical.TransferCurve(points, interpolation="linear", revision=0)` 保存 2 到 64 个严格递增的 `(归一化位置, QColor 或颜色名称, 不透明度)` 节点。`sample(positions)` 查询非预乘 RGBA，`table(4096)` 返回只读的均匀采样。`VolumeView.set_transfer(curve)` 同时切换节点和插值方式，支持 linear、smooth、step。设备侧直接查询节点，不重传原体。

#### TransferFunctionEditor 体绘制传递函数

`editor.set_histogram(counts, (low, high), curve=curve, volume=volume, selected=3)` 接收宿主计算的直方图与显示域。可省略体，使用 `editor.curve_changed.connect(view.set_transfer)` 驱动独立的三维视口。初次装入后主动对外部视口调用 `view.set_transfer(editor.curve())` 并设置对应显示窗。双击添加节点，拖动折线或色标，Delete 删除，PageUp 和 PageDown 选择相邻节点。相同位置只选中，拖动不能跨越相邻节点。撤销和重做各保留至多 64 条。换源清空编辑历史，程序可通过 `set_read_only` 限制编辑。

#### FusionLayer 双序列融合层

使用 `layer = medical.FusionLayer(view, mode="lens", opacity=1.)` 挂到 ImageViewport 或 MprView。`layer.set_document(secondary, mapping, title=label)` 指定第二帧或体与主视口到第二序列的 `SpatialMapping`。映射在世界毫米空间工作，使用双方当前完整引用，需显式 `confirmed=True`。未确认、修订过期、两帧不共面或厚层投影时不叠加。并排查看由宿主装配第二视口。`set_blend` 支持 blend、tint、checker、lens，`set_lens((.5,.5), radius=112)` 指定相对切面中心及逻辑像素半径。拖动镜框调整半径，Alt 与方向键移动透镜。`index_at` 返回对应的第二网格连续索引，原始探针始终指向主序列。

#### DICOM SEG 与整网格统计

`medical.read_seg(medical.read_dicom(source), token)` 读取小端未封装的二值、分数、8 或 16 位单色标签对象。`document.frames` 保留原文件帧号、空间层号与来源帧。`document.for_segment(number)` 取出 `Segmentation`，重叠段逐段读取，缺少逐帧定位或层序不规则时报错。`mask.samples` 是原始整数，不对标签做线性插值。`statistics(number)` 在整张源网格上统计，概率累计值不转写为物理体积。单层缺少厚度时无体积。其他格式也可通过 `Segmentation(grid, segments)` 传入同一模型。

#### MaskEdits 局部编辑

使用 `edits = medical.MaskEdits(mask)` 为单个分割对象创建独立工作副本。`edits.paint([(x,y,z)], segment, expected=edits.revision)` 校验源和编辑修订，返回携带原引用、半开边界、修改前后码值的 `MaskPatch`。二维掩膜的 z 固定为零。分数图用 `code` 指定原码值。`erase=True` 仅擦除该标签，`undo` 和 `redo` 也返回补丁。`snapshot()` 生成只读结果，不会写回原对象。默认工作集上限 512 MiB，历史上限 32 MiB 且不超过 128 项。

#### 三维体的附着层

`VolumeView.add_layer(layer)` 与 `remove_layer(layer)` 管理共享同一 QRhi 目标的分割投影，`volume_changed` 在换源时发出新引用，清空时为 `None`。三维投影显示裁剪范围内射线上第一个可见分段，平面编辑使用原网格。分割透明度不会改变原体的射线拾取、体数据或传递函数。

#### SegmentationLayer 分割与轮廓

`medical.SegmentationLayer(view)` 可挂在 ImageViewport、MprView 或 VolumeView。调用 `set_document(mask, mapping, colors=palette)` 将源图毫米世界坐标映射到分割世界坐标。若宿主已逐像素核实二维掩膜，可用 `pixel_reference=frame.ref` 绑定同向同尺寸原帧并省略空间映射，此绑定不授予物理测量。分数按原始上限显示，最多 128 个活动分段。`set_display("both", opacity=.43)` 同时显示填充和轮廓。`select_segment` 独立于 `set_segment_visible`，`set_brush("paint", diameter=36)` 用原网格的最近邻标签编辑。三维视口只投影显示，不沿不确定深度落笔。跨视口共享 `MaskEdits` 时，将某层的 `mask_patch_created` 接到其他层的 `refresh`。

#### LandmarkPair 毫米坐标与残差

`medical.LandmarkPair(key, left, right, revision=0)` 保存两侧各自空间的毫米坐标。`pair.residual(a, b, mapping)` 用一次正向变换计算右侧实测位置减预测位置，返回 `predicted`、`vector` 和真实距离 `distance`。点对缺失一侧、变换丢失或来源修订不匹配时返回 `None`。`pair.update(side, point, expected=pair.revision)` 返回新修订。

#### LandmarkLayer 双视口对应点

创建 `review = medical.LandmarkReview()`，分别把 `medical.LandmarkLayer(view, side="left", review=review)` 和 `side="right"` 绑定到两个影像或重建视口。用 `review.set_document(left, right, pairs, mapping)` 同时设置原始资料、点对和方向明确的物理变换。宿主换源应调用 `clear()` 或重新绑定，单侧换帧不会把旧点画到新帧。

`review.add(medical.LandmarkPair(key))` 后分别点选两端，拖动已存在的点或按住 Shift 重新放置。Delete 清除当前一侧，PageUp 和 PageDown 切换。订阅 `pair_changed` 和 `selection_changed` 同步列表。`layer.set_display("vectors", factor=10)` 只放大画面中的向量，`review.result(key)["residual"]` 仍以目标空间毫米报告，坐标缺失或无有效映射时返回空。

#### 读取结构化测量与来源

调用 `report = medical.read_sr(dataset, token)`，`report.items[(1,)]` 为根，`report.children(path)` 给出子项顺序。读取 `report.groups`、`report.tracking(path)`、`item.value`、`item.unit` 和 `item.targets`。原始数值文本不会被换算或补齐，帧号从 1 开始。`report.unmapped` 列出未映射内容项，`item.original` 保留受控原始数据集，显示或导出时仍由宿主决定允许暴露哪些字段。`resolve(path)` 拒绝悬空或循环引用。

也可传入 `MeasurementReport(ref, items)`，用 `ReportItem`、`ReportCode`、`ReportTarget` 提供结构化节点、编码及目标。读取子集含小端基础文本、增强、综合和三维综合 SR 的常用内容项。模板标识仅用于索引。

#### ReportReferences 本地引用范围

构造 `index = medical.ReportReferences(frames, segments)`，仅提交已获准的 `FrameRef` 及 `SegDocument`。`index.locations(report, path)` 返回精确原帧、可选分割和零基中心坐标图形。`segments_for(frame)` 从源帧反查分割，`referring_items(report, ref, segment=number)` 返回显式引用路径。源帧缺失、分割无逐帧绑定、空间不一致或引用悬空均通过 `MedicalError.code` 反馈，禁止找名称相近的替代对象。

#### MeasurementReportView 结构化测量视图

`view.set_document(report, index, path=path, grouped=True)` 定位测量组。`select(path)` 或键盘在树中选择。`location_count`、`set_location(i)` 和 `location` 对应零基预览位置。内容树始终只读，双击条目、回车或点击定位按钮发出 `reference_activated`，只传稳定引用、范围、跟踪标识和图形。由宿主处理路由。`set_references(None)` 立即撤下影像和分割，保留数值、编码、单位及无法定位的原因。异步换源后用 `set_references(index, expected=ref)` 拦截迟到索引。

#### 读取灰阶软拷贝呈现状态

`state = medical.read_gsps(dataset, token, frame)` 只接受匹配系列、存储类、实例及帧的灰阶状态。`state.area` 保留旋转和水平翻转后两角所指的原始一基像素地址，允许外扩。`state.graphics` 中的 `PIXEL` 以左上角像素外缘为原点，`DISPLAY` 以显示区为基准。图形不生成结构化测量。仅支持 LINEAR 窗、符合源帧的线性重标定、灰阶反相和常用图文，保留原对象。

#### ImageViewport 的呈现状态

`view.set_presentation(state)` 一次应用 GSPS 方向、窗与显示区，按图层顺序叠加展示图形。`view.presentation_point("DISPLAY", (.5, .5))` 查询显示区中央，`"PIXEL"` 对应图像外边缘坐标。前者不受后续平移缩放影响。调用 `view.set_presentation()` 恢复原显示，换帧自动解除。`MAGNIFY` 按物理像素倍率显示。`TRUE SIZE` 另需宿主提供当前已校准屏幕的 `pixels_per_mm`，跨屏要重新核验。Demo 的影像标注页允许打开本机配套的灰阶呈现对象，不接受缺少显示器标定的实际尺寸模式。

#### 投照片用途及标尺

先以 `info = medical.projection_info(dataset)` 检查投照用途、方向、探测器间距和声明的校准。`read_projection(dataset, token, kind="panoramic")` 装入单帧，`kind` 可省略。只给出探测器尺寸、未知标定或有损时不生成解剖标尺。对于标明几何修正或参照物校准的投照，宿主仍需确认当前量测平面适用。处理用途图像未经宿主验证与转换会抛出 `projection.processing`。

#### DentalFilmGrid 牙片定位网格

用 `DentalFilm(key, frame, teeth=("14",), arch="upper", side="right")` 传入原片和已知牙位。空位传 `frame=None`，全景片设置 `mode="panoramic"`。通过 `grid.set_document(films)` 一次替换所有片位，再用 `select_tooth("14")` 联动牙位图，或用 `set_mode("panoramic")` 切换。片位键不变，拖换的原片携带标定、旋转和牙位。宿主通过 `slots_changed` 接收新排列，自行决定是否保存。

`set_layout(2)` 和 `set_layout(4)` 都显示上下两行。滚轮缩放，中键拖动详情，`set_linked(True)` 同步倍率。测量和局部框均用原片的零基像素坐标，`image_to_view` 与 `view_to_image` 可往返。只有几何和单位可用且宿主确认 `patient_plane=True` 的可信标定才能返回毫米。投照片还需明确患者间距，未校准和有损示例只显示像素。拖换片位不会改变原片引用。

#### PLY 点云与顶点属性

调用 `read_mesh` 读取无面的 PLY 时，`mesh.faces` 为 `None`。可切换 `view.set_mode("points")` 逐个拾取顶点。返回值按原数据提供 `normal`、`color`、`uv`，无属性则省略对应项。面内按重心插值，不修改源数组。RGB 或 RGBA 按各列声明的整数上界归一化，浮点颜色要求在零到一范围内。无面的点云保留空间直线工具，`SurfaceMeasureLayer.modes()` 中不含沿面和剖面。

#### OBJ 角点和量测

同一个 OBJ 顶点可以在相邻面使用不同的 UV 或法向。显示用的索引指向独立角点，`mesh.source_vertices` 记录各自对应的零基源顶点编号。拾取点时返回 `source_vertex`，拾取三角面时返回 `source_face_vertices`。沿面路径按源顶点连通，未引用同一源顶点的重合坐标不自动焊接。缺少部分属性会设置 `materials["incomplete_uv"]` 或 `materials["incomplete_normals"]`。

#### 授权的本地材质

默认 `read_mesh(source, token)` 只读取几何及材质名称。显式传入 `materials=True` 才允许访问同包 MTL 和本地图像。宿主可用 `SourceSet({"model.obj": obj_bytes, "lib/color.mtl": mtl_bytes, "lib/color.png": png_bytes}, primary="model.obj")` 限定可读资源。贴图相对 MTL 解析，拒绝网络、绝对路径和父目录。支持 `newmtl`、`Kd`、`d` 或 `Tr`、无附加变换的 `map_Kd` 及 PNG、JPEG、BMP。默认不改原图方向。未实现光照模型和凹凸贴图等高级材质通道。缺件时检查 `mesh.materials.get("issues", ())`，其中 `blocked` 表示超出许可范围，`library`、`material`、`texture`、`uv` 分别表示材质库、定义、贴图、坐标缺失或无效。

#### 三维材质切换与缺件提示

将上面读出的 `mesh` 交给 `view.set_document(mesh)`。用 `view.set_materials_visible(mesh.partition, False)` 暂时关闭材质，再传 `True` 恢复。右上方提供同一切换入口。该操作不更改源修订、摄像机、原始拾取或测量记录。`view.set_texture(key, image)` 覆盖分区的本地贴图，传 `None` 清除覆盖。用 `view.layer_state()["layers"][key]` 查询 `materials`、`materials_visible`、`texture` 和 `material_issues`。缺件、被阻止的引用及超过当前设备纹理上限的分面保留几何，最后一种情况报告 `device`。

#### 波形事件与通道

传入 `SignalWindow(blocks, annotations=(SignalEvent(time_ns, label, channel),))`，或用 `read_wfdb` 解析 MIT 注记文件。旧的 `events` 时间、标签对继续有效。完整事件用 `window.annotations` 取得，附注原文不会自动显示。指定通道的事件只画在对应信号上，空通道键表示全局。通过 `view.event_selected.connect(on_event)` 监听点选，用 `view.seek_event(index)` 回到记录中的指定位置。心电纸会把该时刻移到对应导联的分栏中，记录边界外允许留白，不补数据。信号缺口内无可用原样本时返回 `None`。

#### EDF、EDF+C 和 EDF+D

通过 `edf_header(source)` 获取通道、数字量程、物理量程、各路每记录样本数与连续类型。使用 `window = read_edf(source, token)` 读取，`view.set_document(window)` 显示。仅在有量纲时提供物理读数，负增益保留。重名标签时按普通信号的文件顺序传入唯一 `keys`，注记轨不在其中。各路保持独立频率，共享原始时间轴。时钟以文件起始秒为基准。EDF+D 跨缺口不补点，连续段内可以跨多个记录量测。注记按原始 UTF-8 返回，仅向有相应权限的查看者提供文件。纯注记、无时基和未知版次不绘制波形。参见 [EDF](https://www.edfplus.info/specs/edf.html) 与 [EDF+](https://www.edfplus.info/specs/edfplus.html) 规范。

#### 电极位置示意图 ElectrodeMap

宿主给出 `Electrode(key, label, x, y)` 序列，坐标按头顶投影单位圆表示，右侧为正 x、前方为正 y。调用 `view.set_document(token, electrodes, readings, selected=key, source=title)`。接触标记和阻抗相互独立，组件不从导联、电极编号、测量值或单位推断接触状态。不传任何读数也能浏览布局。宿主维护医学参考范围、警报规则、质量和展示权限。

```python
from InstructionX_UIKit.medical import DisplayEvent, DocumentRef, ElectrodeMap

view = ElectrodeMap(parent)
view.set_document(token, electrodes)
submit = view.bind_source()
event = DisplayEvent(DocumentRef(token, electrode_key, revision),
                     {"value": reading, "unit": unit, "contact": contact,
                      "source": source_title, "stamp": sample_time_text},
                     timestamp_ns=sample_ns, expires_ns=deadline_ns, quality=quality)
submit(event)
```

- `contact` 接受 `good`、`poor`、`unknown`，缺省为未知。未提供单位时不沿用旧单位。单调纳秒时间与注入的时钟同域。每个电极独立到期，失联用 `disconnect_source(key)`，切源后旧入口失效。界面线程也可调用 `apply_event`、`apply_events`。
- `status(key)` 报告电极、显示版本、最新版本和连接状态。`freeze()` 固定显示快照，输入继续更新。`follow_latest()` 恢复查看当前状态。滚轮缩放、拖动平移，方向键选取，Home 复位。调用 `select_electrode(key, locate=True)` 居中，`electrode_selected` 发出快照。
- `set_display("impedance")` 切换到阻抗值，`set_contact_visible(False)` 隐藏状态着色。所有操作标题支持 `set_texts`。Demo 接受自选 UTF-8 TSV，首行为制表符分隔的 `key label x y`。论文数据下载和用途见 [第三方说明](../THIRD-PARTY.md)。模拟接触等级仅由 Demo 产生，不构成论文结论。

#### 设备数值单元 MetricTile

布局中每个 `MetricTile` 只对应一个指标。使用者传入完整的 `DisplayEvent`，组件不设医学阈值、默认单位、参考范围、报警等级或有效期。源代次、指标键、单调递增的修订、`timestamp_ns` 和 `expires_ns` 由宿主确定。时间字段使用同一单调时钟，设备时间需由宿主映射。不给截止时间不会擅自推断过期。

```python
from InstructionX_UIKit.medical import MetricTile, DisplayEvent, DocumentRef

tile = MetricTile(parent)
tile.set_source(token, key)
tile.metric_activated.connect(show_details)
submit = tile.bind_source()
submit(DisplayEvent(DocumentRef(token, key, revision),
                    dict(label=code, name=title, value=value, unit=unit, stamp=sample_clock_text,
                         quality_bits=bits, source=device_text, trend=time_value_pairs),
                    sample_ns, expiry_ns, quality))
```

- `set_document(event)` 安装初始快照，`apply_event(event)` 在界面线程收取新版本，工作线程调用上述 `submit`。换源后旧入口失效。有效数字、复合字符串和零完整保留。新快照不继承旧单位。`secondary=(label, value, unit)` 显示附属指标。过期、缺测、断流不显示有效数值或单位，状态快照不会把过期记录当作当前值。
- `quality` 可取 `valid`、`intermittent`、`missing`、`invalid`、`unknown` 或 `offline`。质量位原样展示，不解释位语义。趋势为至多 4096 个时间严格递增的点，缺测放入 `(time, None)` 断线。使用 `mode` 选择 `line`、`step` 或 `points`。相对高度仅用于回看趋势。
- `status()` 返回显示时刻、当前状态和最新输入。`freeze()` 锁定当前读数，`follow_latest()` 恢复最新输入。`disconnect_source()` 主动标记失联。点击、空格或回车只发出激活信号。示例选择点击切换冻结。颜色通过 `set_accent` 选择 `neutral`、`muted`、`mint`、`cyan`、`violet`、`amber` 或 `rose`，文案由 `set_texts` 替换。
- Demo 支持相同字段的 BIDMC 数值表。以 1 Hz 回放原始秒序列，自动播放前先展示已有的一分钟趋势。跳转、冻结和断流按钮均为演示操作，详见[第三方说明](../THIRD-PARTY.md)。

#### 显式映射设备 XML 与样本来源

在已授权的环境调用 `read_signal_xml(source, token, mapping, cancel=...)`。传入的 `SignalXmlMapping(namespace, root, identity, records, columns, fields=())` 指定精确命名空间、根名、型号与版次条件、重复记录路径和 `SignalMapping`。身份条件是若干 `(路径元组, 期望字符串)`，例如 `((("Model",), model), (("@fw",), firmware))`。至少一项，逐项精确匹配。路径末段以 `@` 开头时取无命名空间属性。`fields` 使用 `(列名, 相对行的路径元组)`，未给映射则按同名直接子元素取值。仅接收 UTF-8 本地 XML，不执行外部读取、文档类型、处理指令或自定义实体。未知版本、歧义路径和缺失列阻止读取。

`signal_xml_fields(source, mapping, reveal=allowed_columns)` 输出 `FieldTree`。原值默认空，按宿主授权列单独放行。元素或属性的 `span` 与 `metadata["content"]` 为原始字节的半开范围，保留实体引用与多字节文本的定位关系。未匹配时只输出结构，结构名称和版次也须经宿主审核后才能放入业务界面。

`signal_reading(block, index, channel, revision=..., mapping=...)` 把表格或波形块内相对行号转成设备快照。保留源样本时刻、分段、序号与原始质量位。原码留在只读块中，未标定或失效的样本不送出物理读数。宿主另传 `timestamp_ns`、`expires_ns` 作为本机显示期限。此入口仅支持明确的行式字段映射，不自动识别厂商私有格式。

#### SCP-ECG 区段与节律波

使用 `scp_header(source)` 检查总长、全局 CRC、区段 CRC、目录位置和版本。`ScpHeader.field_tree()` 暴露结构与导联、量纲、时间间隔所在的字节范围，不输出身份字段。完整性错误直接失败。未支持版次只提供目录，具体限制见 `restriction`。

`read_scp_ecg(source, token, names=...)` 读取已验证的节律区段，返回 `SignalWindow`。目前实现 2.0 同版基础区段、独立节律波、16 位原始数据及标准前缀表、零至二阶差分。样本编号和字节位置从一基文件定义转成零基序号与纳秒时间，逐导联按区间分组。标准键无法唯一表示时要求宿主按原始列依次提供唯一键。未提供标定、节律依赖参考心搏、双模式或自定义压缩表不进入量测，不外推缺失导联。已作外部逐点核对的压缩组合仅为 2.0 标准表二阶差分、独立节律波，其他组合的外部参考需另行核验。

#### 外部受限读取进程

受信宿主注册 `Manifest(isolated=True, ...)`，独立核验许可后，在 `Registry.install(..., approved=True, isolation=make_proxy)` 传入工厂。工厂可返回 `IsolatedReader(manifest, launch=..., pack_request=..., unpack_result=..., timeout_ms=...)`。只通过 `session.read_async(pool, selection)` 使用。需要验证的插件不得在界面进程导入。授权撤回时调用 `registry.disable(plugin_id)` 并主动清空已显示内容，换源重建目标入口。交付前再次核对会话与源代次。

- 宿主实现 `launch()`，返回可信、受限、一次性的子进程句柄。使用二进制标准输入和输出管道，丢弃标准错误。宿主负责进程树、文件权限、内存、网络和受信可执行文件边界，禁止由输入数据决定命令或插件。代理不创建系统沙箱。
- `pack_request(source, selection, cancel)` 仅传授权字节。往返消息均为小端 8 字节无符号长度加一份载荷，结束时关闭流。超过源、注册表或插件的约束后拒收。响应由 `unpack_result(payload, selection, cap)` 核验尺寸、格式与版本，限额内再构造只读公开模型。不可反序列化任意对象。
- 超时、撤销或异常时停止交付并回收进程。无原文错误回传。替身回归验证的是隔离协议和生命周期，实际授权、平台权限策略及厂商 SDK 需单独验证。

#### 医学数值输入 ClinicalValueEdit

数值与定性原文由业务层维护。组件默认没有单位、比较符、候选词、医学阈值或精度限制。宿主用 `configure(mode="number", comparators=operators, units=units, precision=digits, locale=locale)` 传入规则，再用 `set_value(text, comparator=op, unit=unit)` 设置撤销基线。定性输入使用 `configure(mode="text", terms=terms)`，允许自由文本。配置更新会清空旧值。

`value()` 返回原始 `raw`、去除输入前缀的 `body`、比较符、单位、精度、状态以及可用的 `Decimal` 或定性文本。数字模式只识别指定地区的小数点，保留尾零。比较符既可从菜单选择，也可粘贴在数字前。冲突、未完成、精度超出或输入法组词中不提交，空值不补零。修改、确认和撤销分别发出 `value_edited`、`value_submitted`、`edit_cancelled`。Enter 对应 `accept_edit()`，Esc 对应 `cancel_edit()`。`set_read_only(True)` 禁止更改，`set_texts` 可替换文案。单位切换只改变选择，数值转换和保存由宿主决定。Demo 从 [MIMIC-IV 公开演示表](../THIRD-PARTY.md) 读取分离片段。

#### 检验值表格委托 ResultCellDelegate

将委托挂到已有 `DataGrid`。可采用下方只读模型，或提供实现相同数据角色的自有表模型。数据按稳定行键及来源修订更新，表头拖动、排序与滚动不影响字段身份。

```python
from InstructionX_UIKit.components import DataGrid
from InstructionX_UIKit.medical import ResultCellDelegate, ResultTableModel

grid = DataGrid(parent=parent)
model = ResultTableModel(grid)
model.set_columns(columns)
grid.set_model(model)
delegate = ResultCellDelegate(grid)
delegate.cell_activated.connect(on_result)
model.snapshot_requested.connect(request_snapshot)
model.set_document(token, events)
```

`columns` 为键、标题的有序对。可用键 `name code value unit flag status source stamp`。每行一条 `DisplayEvent`，所有显示字段传原始字符串或空值，不隐式格式化数字；可选 `tone` 接受 `plain accent caution critical muted`，由宿主指定外观。颜色和旗标独立，组件不推断异常。失效时隐藏旧结果、单位和旗标。完整原文可从模型的显示角色、辅助角色与提示读取。

`model.apply_event(event)` 接受同源增量或全量。增量跳号时发 `snapshot_requested`，在补齐之前不应用更多增量。`set_disconnected(key)` 标记失联，`status(key)` 返回状态和等待版本。多条截止时间共用一个定时器。`index_for(row_key, column_key)` 返回当前模型索引。点击、回车或空格触发 `cell_activated`。自有模型可在单元格 `Qt.UserRole` 提供事件、`Qt.UserRole + 1` 提供状态，在水平表头 `Qt.UserRole` 返回列键。构造参数可替换上述角色。宿主的显示、复制和无障碍角色必须使用相同的授权与失效规则。

#### 参考区间标尺 ReferenceBand

在 `BandRow(ref, title, raw, unit, intervals, marker, caption, domain)` 中，`raw` 原样显示，`marker` 是由宿主明确给出的几何位置。没有测量点时只展示区间，不从文字猜数值。`ReferenceInterval(key, low, high, unit, low_closed, high_closed)` 表示一段。数值推荐十进制字符串。某侧无界用 `None`。端点开闭由 `True`、`False`、`None` 分别表示包含、排除或未提供。区间并列时保留间隙，不根据位置推断异常，标尺可见坐标范围只影响绘制。

`set_document(row)` 或 `set_document(rows)` 安装同来源记录，`apply_row(row)` 按行键和版本替换。`location(key)` 返回命中段键和未声明开闭的端点。缺少区间或单位不匹配时不显示可用标尺。`set_heading` 配置标题与图例，`set_texts` 可替换所有界面标题。滚轮滚动，方向键或 `select_marker(key)` 定位并发送 `marker_activated`。Demo 的原文与动态几何示意分离。

`set_columns(3)` 最多并排三列，空间不足时自动减少列数。多列模式上方保留行名、原值和单位，下方显示区间与位置。原值连同单位放不下时显示缺值占位，点击后从 `marker_activated` 事件读取完整值。左右键依次选择，上下键在同列切换。`set_columns(1)` 恢复默认单列和说明文字。

#### 床位状态单元 BedTile

用 `set_document(event)` 安装每个稳定位置的完整 `DisplayEvent`。宿主提供位置键、`room` 区域、`label` 编号、`suffix` 后缀、`device` 设备标识，以及相互独立的 `occupancy` 和 `link` 字段。两者均接收 `text`、可选 Iconoir 图标名 `icon`、可选语义色名 `tone`（`plain muted accent notice critical teal`）。未提供占用时只显示未知。组件不关联设备、不调度或修改占用。

`apply_event` 只接受同源新修订。增量跳号、超时或 `set_disconnected()` 后淡化末次数据，保留位置，发出 `snapshot_requested` 等待完整快照。`source_status()` 和 `displayed_state()` 返回版本、最新可见内容和末次状态标志。原生点击与键盘触发 `activated`，只带来源、位置键、选择和观测版本。宿主按键调用 `set_selected`，独立管理焦点、重排和只读。Demo 使用公开表的科室名，其余床位交互在本地模拟。

#### DICOMweb 本地响应

`medical.read_dicomweb(source, response_ref, service, *, content_type=..., http=..., tags=(), preview=False)` 按响应分别传递唯一 `DocumentRef` 和 `QIDO-RS` / `WADO-RS` / `STOW-RS`。支持 DICOM JSON 查询和元数据、二进制 multipart/related、单独载荷及 JSON 回执。查询仅提取授权 `tags` 和关联 UID。`preview=True` 允许显示每项开头最多 4096 字符或 1024 个二进制字节的十六进制，宿主须先完成脱敏。资源关联用实例 UID 和从 1 开始的帧号。`web_payload(source, part)` 校验原始本地分段，`web_frame(source, part, index=0)` 仅解码完整实例。单独的压缩帧由宿主声明 `purpose="frame"` 并提供唯一帧地址及解码上下文。渲染、自带缩略图或未识别载荷无定量权限。不会请求地址、重试或发送数据。回执字段对照 [DICOM PS3.18 Annex I](https://dicom.nema.org/medical/dicom/current/output/chtml/part18/chapter_I.html)。

#### DicomWebPartsView · 本地资源

`view.set_document(parts, classes=class_names, reasons=reason_text, selected=part_key)` 按类型浏览同一代次的多份响应。`classes` 以 SOP 类 UID 为键，`reasons` 以 `(status, reason)` 为键。`select_part(key, emit=True)` 发送 `part_activated`，`related_parts(uid)` 跨分组查找。`set_mode(0/1/2)` 显示资源、响应头或授权预览。只读模式保留浏览操作。Demo 从本地 TCIA QIN MR 生成查询、乱序实例和模拟回执。

#### HL7 v2 ER7 本地读取

`medical.read_hl7(source, ref, *, charset=None, versions=None, cancel=None)` 接收一条 ADT、ORM、OML、ORU 或 ACK 报文。支持单一 ASCII、UNICODE UTF-8、8859/1 或 GB 18030-2000，宿主可收窄版次。使用 CR 或 CRLF 段边界。`message.at((段行, 字段, 重复, 分量, 子分量))` 使用一基坐标，可省略尾部层级。`message.locate(start, end)` 按左闭右开的原始字节范围定位。未知版本、无效分隔符、未支持的混合字符集等保留 `raw`、`issue`、`offset` 并清空结构。只解释结构及常用转义，不做消息投递、临床校验或 ACK 响应。依据 [HL7 v2.5.1 第 2 章](https://hl7.eu/HL7v2x/v251/std251/ch02.html) 和 [HL7 字符集表](https://terminology.hl7.org/6.5.0/CodeSystem-v2-0211.html)。

#### Hl7MessageView · 消息定位

`view.set_document(message, names=labels, selected=(2,3,1,2,1))` 设置字段说明和初始位置。`select_field(path)` 定位原文，`select_bytes(start, end)` 回到结构。`set_mode(0/1/2)` 切换联动、原文和结构。`field_selected` 只发位置和来源。宿主自行按原始段键关联结果表。手册从本地 MIMIC-IV Demo 检验表生成模拟 ORU 信封，消息本身并非论文数据。

#### FHIR R4 本地索引

`medical.read_fhir(source, ref, format="json", targets=host_refs)` 也可指定 `format="xml"`。支持 R4（4.0.1）单资源或 Bundle。`resources`、`links` 按结构路径索引，`index.children(path)` 为零基有序路径，根为 `(0,)`。`index.named(path, field)` 获取重复项。`location(path)` 给出可用于宿主表行或报告项的来源、原始字节位置及修订。未知扩展仅保留，XHTML 叙述只显示原文。`trace(path, limit=32)` 有界遍历，无法定位、重名或外部目标均不跟随。此入口做结构查看，不替代一致性验证。参见 HL7 的 [JSON](https://hl7.org/fhir/R4/json.html)、[XML](https://hl7.org/fhir/R4/xml.html) 和 [资源引用](https://hl7.org/fhir/R4/references.html)。

#### FhirResourceView · 资源和目标

`view.set_document(document, selected=path)` 用左侧结构定位中间原文并在右侧预览。`select_path(path)` 和 `select_bytes(start, end)` 支持反查。`activate_reference()` 发出 `reference_requested`，只有本地唯一匹配会在组件内部定位。`field_selected` 内 `location.fields` 依次为资源路径、字段路径、原文字节范围。宿主可将 `location` 作为 `DisplayEvent.ref` 或 `ReportItem.original` 传给结果表或测量报告以回查来源。

#### WS/T 846—2024 本地消息结构

`medical.read_wst846(source, ref, part=3, edition="2024", template=template)` 要求宿主声明版本和分册。`wst_template(part, revision=revision, fields=descriptions)` 提供总则附录 A 扩展或第 2 至 11 册各 A.1.1 的一条代表结构。`fields` 按相对消息根的路径传入 `label`、`type`、`constraint`、`cardinality`、`source`、`unit`，属性以 `@` 开头。`WstTemplate` 可承载授权的本地结构。`document.paths(path)` 保留重复位置。未知版本或不匹配时仅返回原文和原因。仅用于查看，不能据此认定整份消息通过标准校验。各册资料见国家卫生健康委员会发布的 WS/T 846 分册 [1](https://www.nhc.gov.cn/wjw/s9497/202411/0f2332e7d1b34cf7a67d9c1da50b6d4a/files/1739782633895_51902.pdf)、[2](https://www.nhc.gov.cn/cms-search/downFiles/cf97b9f519874ca7b03d49ec77d824ad.pdf)、[3](https://www.nhc.gov.cn/wjw/s9497/202411/6295f071326247679e5c16aefc11e839/files/1739782636615_21507.pdf)、[4](https://www.nhc.gov.cn/wjw/c100201/202411/ea575e2baab34db0990bd12aaf7d64b5/files/1733125981123_96558.pdf)、[5](https://www.nhc.gov.cn/fzs/c100048/202411/463d427bef9c4c12a71eaee349d9f605/files/1733125981005_17765.pdf)、[6](https://www.nhc.gov.cn/fzs/c100048/202411/463d427bef9c4c12a71eaee349d9f605/files/1733125981035_96986.pdf)、[7](https://www.nhc.gov.cn/wjw/s9497/202411/6ef016e0d4a54d51bcccb3ae57c1c35f/files/1739782641779_71995.pdf)、[8](https://www.nhc.gov.cn/wjw/zcwjtg/202411/308603c60d554dd49052b5bfb3a9d391/files/1733125981627_90057.pdf)、[9](https://www.nhc.gov.cn/fzs/c100048/202411/463d427bef9c4c12a71eaee349d9f605/files/1733125981403_89253.pdf)、[10](https://www.nhc.gov.cn/wjw/zcwjtg/202411/308603c60d554dd49052b5bfb3a9d391/files/1733125981063_67043.pdf)、[11](https://www.nhc.gov.cn/fzs/c100048/202411/463d427bef9c4c12a71eaee349d9f605/files/1733125981229_76732.pdf)。

#### Wst846MessageView · 分册与原文

`view.set_document(document)` 默认定位当前分册代表字段。通过 `select_path(document.identity)` 和 `select_bytes(start, end)` 双向联动。`path_selected` 保留版次、命名空间与原始范围。`set_mode(0/1/2)` 切换联动、原文或结构。手册示例仅用公开转科表中的科室名称，模拟第 3 册的部分结构及未映射扩展。

#### 授权字段与私有字典

宿主提供 `VendorIdentity(namespace, model, firmware, edition)`，用 `VendorDictionary(identity, revision, rules)` 绑定 `VendorRule`。`vendor_fields(tree, ref, identity, dictionary=..., include=..., reveal=...)` 将获准结构和允许披露的原值分别筛选后再传入控件。空白名单不披露原值。换算参数、输入与输出单位、码表均来自宿主。`private_fields(dataset, ref, identity, dictionary=..., reveal=...)` 按当前 DICOM 项的组、Private Creator、块内偏移和 VR 定位。未知固件不套用字典。SCP 及设备 XML 适配器提供的授权字段树可用 `trust_mapping=True` 和非空 `ref.mapping` 复用，XML 还会核对版本与质量位。

#### VendorFieldView · 授权代次与对照

通过 `generation = view.authorize(doc.ref.token, doc.revision)` 确认当前权限，随后 `view.set_document(doc, generation=generation)`。`select_key` 双向联动，`set_filter` 仅检索可见数据。`revoke()` 清空模型、选区、搜索及待处理操作，再次授权产生新代次。`copy_text(generation=generation)` 须授权时明确 `allow_copy=True` 且处于非只读状态，组件本身不操作系统剪贴板。示例读取公开 BIDMC 监护 CSV，规则和单位说明由 Demo 提供。

#### ArchPath 曲面展开的坐标契约

用 `ArchPath(volume.ref, points, up, revision)` 指定同一平面内有序的 2 至 256 个世界坐标、展开图的上方向和路径修订号。坐标及长度与体数据的已校准几何同单位。`sample(s)` 返回弧长中心与横断面横轴，`world(s, elevation, offset)` 映射回原空间。`locate(world)` 只接受展开中心面上的点；指定 `max_offset` 后在给定截面半宽内求逆，返回弧长、高度和偏移。多解、退折、重复点、交叉、非共面和越界会报告 `MedicalError`。`moved(index, point)` 生成下一修订，不改写历史路径。

#### CurvedReformatView 三视区联动

以 `view.set_document(volume, path, fractions=positions, visible=count, height=height, span=width, thickness=thickness, projection=mode, window=(center, width_value))` 传入规则体和同来源路径。弧长比例从 0 到 1 严格递增，支持 1 到 4096 个截面，最多同时显示 16 个。高度、截面宽和采样厚度使用体几何的空间单位。投影为 `plane`（零厚度）、`mean`、`mip` 或 `minip`。厚层只定位到中心面，不把亮度极值解释为物理深度。医学取值、标定和原图联动均由宿主决定。

`path_changed` 发出包含新路径的定位快照，`position_changed` 和 `locate_requested` 传递来源、修订、零基序号、弧长、世界点、连续索引和最近体素。外部用 `set_path` 替换同源新修订，或用 `locate_world(world, ref=ref, revision=rev)` 反向定位。无解时 `position()` 返回 None，界面关闭定位。选中路径编辑后拖动控制点或用方向键选点、Ctrl 加方向键微移。其他模式用方向键、Home、End、滚轮、展开图、滑轨或截面定位。F6 遍历操作，回车执行，Esc 退出编辑。只读模式保留浏览和定位。

手册可读取授权的 DICOM 目录或使用[本地扫描](../THIRD-PARTY.md#medical-data)。示例路径仅演示几何关系。

#### 曲面重建的本机预览

按[第三方贡献中的下载与校验说明](../THIRD-PARTY.md#medical-data)放置 DentVoxel v5 的 `img0001.nii.gz`，在「曲面重建视口」中选择「牙科 CBCT」。示例只读这一份已核验文件，保留原分辨率。按原图定位时把最近体素发送给三平面视口，关闭弹窗后可继续编辑路径。

#### PeriodontalChart 牙周记录图

用 `set_document(ref, teeth, sites=sites, periods=periods, values=values, metric=metric, unit=unit, ticks=ticks, faces=faces)` 提供患者右到左的牙位编号（FDI 或 Universal）、两面的六个位点名称、单期或双期标题、指标、单位、递增标尺和两个面名。每面三个名称按近中、中央、远中顺序给出。数值使用 `values[period][tooth][site]`，保留调用方原文，缺测留空。可提供 `short_labels`、`locale` 和 `precision`。手册中的六点数据及处理方式见[第三方说明](../THIRD-PARTY.md#medical-data)。

`select_site` 与 `set_period` 控制选择。方向键移动，Page Up 和 Page Down 切换上下颌，空格切换期次。调用 `set_plot_editing(step)` 以指定步长启用拖动描点，传 None 关闭。数值编辑或标为未测只发出 `site_edited`，载荷保留 ref、tooth、site、period、raw、number、state 和 precision。宿主验证后调用 `set_measurement(ref, tooth, site, period, value)`，过期引用返回 False。组件不判断正常值、异常值或临床意义。

#### BodySiteMap 身体部位选择图

通过 `set_document(ref, regions, aspect=width/height, markers=markers, lines=lines, multiple=True)` 传入正背两面轮廓、显示宽高比、已有标记和可选装饰线。每个 `BodyRegion(key, label, view, side, contour, anchor)` 的标识须唯一，`view` 使用 front 或 back，`side` 按患者自身定义，支持 left、right、center、both、unknown。轮廓和标记都用当前面左上角为原点的归一化坐标。已有标记使用 `BodyMarker(key, region, position, label)`，与当前选区分开维护。

`set_view` 管理双面、单面、镜像、平移和缩放。用 `regions_at` 取得覆盖同一点的全部候选；若重叠，`choices_requested` 发出稳定键，用户从列表选择或由宿主调用 `choose(key, ref=ref)` 确认。选择更新通过 `sites_selected` 发出。键盘方向键浏览，回车或空格选择，M 镜像，正负号缩放，0 复位，Esc 收起候选。示例中使用的公开名称见[第三方说明](../THIRD-PARTY.md#medical-data)。

#### read_encapsulated_model 读取 DICOM 模型

调用 `read_encapsulated_model(read_dicom(source), token, expected_instance=uid, expected_sha256=digest, expected_unit=unit)`。三个 expected 参数均可选，分别用于核对外部实例、内层有效载荷和单位。`document` 是外层元素，`payload()` 返回核对后的内层数据，`mesh` 可交给 MeshView 或 SurfaceMeasureLayer。支持 [M3D 二进制 STL](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_A.85.html) 与 [ASCII OBJ](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_A.85.2.4.html) 的面几何，不自动访问封装对象外的材质。仅明确 UCUM 毫米、无冲突并具备有效参考系时授予空间标定。`restrictions` 保留具体限制，来源或类型不匹配时拒绝解释。

#### read_rigid_registration 有方向的空间配准

先用 `reg = read_rigid_registration(read_dicom(source), token, revision=rev)` 检查已登记的目标参考系和各来源项。变换按 [DICOM C.20.2](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.20.2.html) 行序读取，先执行序列第一项。限正交、无反射的 RIGID 矩阵，拒绝缩放、仿射、形变和单帧子集引用。图像使用毫米 LPS，表面用已校准的毫米坐标和明确的参考系。

宿主核对来源与登记关系后再使用 `reg.bind(source_model.mesh, target_volume, confirmed=True)`。省略确认不能用于联合量测。将返回的 SpatialMapping 交给 `LandmarkPair.residual` 或 `locate_surface`，不要先手工移动网格。方向、原始实例集合、标定或参考系发生改变后原有绑定失效。需要反向时显式调用 `mapping.inverse()`。

#### HTJ2K 封装影像

调用 `read_dicom_frame(dataset, token, index=i)`，无须单独打开编解码器。使用已有 Pillow 环境，需具备 HT 解码能力的 OpenJPEG 2.5 及以上。按 [PS3.5 10.18](https://dicom.nema.org/medical/dicom/current/output/chtml/part05/sect_10.18.html) 和 [A.4.4](https://dicom.nema.org/medical/dicom/current/output/chtml/part05/sect_A.4.4.html) 约束每帧单片。支持全精度 8 或 16 位灰阶及 8 位彩色的纯 HT 编码块子集，校验能力标记、编码方式和颜色变换。无损 .201 和 .202 必须使用可逆变换，.202 另检查 RPCL、缩略层分解数量与单段 TLM 对应的块长。这里输出完整帧，未开放部分码流预览。允许有损的 .203 一律禁用定量取值。缺插件、混合块、冲突或截断仅返回错误，独立读取的标签仍可访问。

#### 本地视频帧索引

在读取线程调用 `track = open_video(source, token, key=opaque_id)`，在界面线程调用 `navigator.set_document(track.points)`。来源为 `SourceSet`，仅接受自包含、本地、单视频轨、单位像素宽高比、无旋转或裁剪、非分段的 MP4。源压缩字节保留在索引对象内，受输入上限约束。按实际样本表和合成时间偏移重排，拒绝多编辑、外部引用、缺失样本与时间冲突。时基不可信时显式传 `timed=False`，对外只展示编号。将宿主确认的源帧号作为 `numbers` 传入时，编号跳跃会保留空位。未提供帧号不猜测丢帧。`track.codec` 只说明文件声明，实际解码需核对平台能力。

#### 精确定位视频帧

用已解析的单轨索引构造 `VideoFrameReader(track, parent)`。以下代码在同一界面线程连接已有的导航器和影像视图。

```python
from InstructionX_UIKit.medical import VideoFrameReader

reader = VideoFrameReader(track, navigator)
def show_frame(ticket, frame):
    if navigator.present_frame(ticket, frame.ref):
        viewport.set_document(frame)

def failed(ticket, code):
    pending = navigator.state()["pending"]
    if pending and pending["ticket"] == ticket:
        navigator.present_frame(ticket, None)
        navigator.freeze()
        viewport.clear()

reader.frame_ready.connect(show_frame)
reader.failed.connect(failed)
navigator.frame_requested.connect(reader.request)
navigator.set_document(track.points)
```

每次读取只保留一个请求，校验平台编解码器及微秒精度的展示时间戳，定位失败不替换为相邻帧。切页调用 `cancel()`，换源先断开自己的连接再 `close()`。Qt Multimedia 通过无路径内存设备仅播放图像，支持能力随平台而异。实际核对过 H.264、MPEG-4 Part 2、Motion JPEG 三种编码的本地样本。颜色用 Qt 的源色彩信息转换为 RGB8，保留来源色彩描述，拒绝 HDR 和方向变换，默认关闭定量用途。解码副本抹去常见用户元数据盒、处理程序和编码器名称，原始文件不变。这不保证去标识，宿主仍须审核输入、画面和系统日志。

#### DICOM 视频与超声局部标尺

使用 `open_dicom_video(dataset, token, revision=revision)` 得到同一套视频轨道与帧号，可交给 `VideoFrameReader`。读取超声多帧和视频内镜中单片、本地单轨 MP4 的窄子集。按 [DICOM PS3.5 A.4.6](https://dicom.nema.org/medical/dicom/current/output/chtml/part05/sect_A.4.6.html)、[A.4.7](https://dicom.nema.org/medical/dicom/current/output/chtml/part05/sect_A.4.7.html) 和 [A.4.9](https://dicom.nema.org/medical/dicom/current/output/chtml/part05/sect_A.4.9.html) 分别限制为 .102 的 H.264 High 4.1、.104 的 High 4.2、.107 的 HEVC Main 5.1。所用播放器须支持对应编码。核对尺寸、帧数、方像素、8 位 YBR_PARTIAL_420 和时基。兼容性只覆盖这些样本及字段，不提供码流规范认证。原始时基与媒体时钟有冲突时停止。区域标定保存在每帧的 `dimensions["regions"]`。宿主独立验证超声区域和用途后，才能传入 `verified_geometry=True`。跨界或多个区域相交时保留像素单位。定量探针和统计仍然关闭。

#### 医学对象的受控写出

宿主以关键字构造 `DicomOutput`，显式提供原检查 UID、新系列和实例 UID、实现 UID、序号、日期时间与设备信息。身份和检查描述字段按宿主授权另行传入，留空时不自动复制原件。编码与本地写入是两项独立授权，均默认禁止。模板编码成功返回 `DicomExport`，可核对 `profile`、`instance`、`references`、`losses` 和 `digest`。确认后调用 `result.write_new(path, authorized=True, accept_losses=reviewed_losses, cancel=cancel)`。缺少确认、目标已存在、取消或文件系统不支持硬链接时拒绝交付，绝不回退为覆盖。输出为显式 VR 小端 Part 10。库不生成病人身份、诊断或归档请求。原文件和未映射内容须由宿主另行保留，写出不代表自动完成去标识或临床互操作认证。

#### 单帧 GSPS

使用 `encode_gsps(state, frame, context, label=host_label, authorized=True)`。原始图像需保留 Study、Series、SOP 和帧号，目标必须匹配当前修订。按 [灰阶呈现状态模块](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_A.33.html) 写入单帧、单一显示区域、可选线性窗、翻转旋转、呈现 LUT、图形及文字。读取的状态沿用原对象的物理间距或相对比例，新建状态可显式传 `pixel_spacing=True` 指定毫米间距。两类锚点保持 PIXEL 或 DISPLAY 原域，显示图形不创建测量。多帧引用范围、未支持的变换和关键冲突拒绝写出。单精度舍入、新状态替换原图文、可选原标签省略均列入结果，请逐项核对后写到新文件。

#### 原生 SEG 写出

调用 `encode_seg(masks, source_frames, context, properties=by_number, organization_uid=uid, label=label, authorized=True)`。传入一个 `Segmentation` 或同一网格的独立段序列，及每层对应的无损 `FrameRef`。患者 LPS、毫米标定、检查、参考系和层面要一致，允许同一平面上的原点偏移。每段由调用方用 `SegmentProperty(category, property_type, algorithm_name, tracking_id)` 提供语义代码和算法、跟踪信息。设备、编号、分类、分母、单位和掩膜都取自宿主。按 [分割 IOD](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_A.51.html) 和[段号规则](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.8.20.2.4.html) 支持原生二值、8 位分数、8 / 16 位标签。二值和分数段从 1 连续编号，独立保留重叠。标签 0 仅在指定像素填充值时作背景。编辑已读取的分割时传 `original=seg_document` 并提高变动网格的修订号。引用或分类冲突、隐式重编号、丢失来源、无可用深度会阻止导出。新实例不自动继承其他模块。

#### 综合 SR 的线长测量组

按 [TID 1500](https://dicom.nema.org/medical/dicom/current/output/chtml/part16/chapter_A.html#sect_TID_1500) 和 [TID 1501](https://dicom.nema.org/medical/dicom/current/output/chtml/part16/chapter_A.html#sect_TID_1501) 的选定子集调用 `encode_sr(measurements, frames, context, observer=observer, segments=seg_documents, authorized=True)`。每个 `LineMeasurement` 接收由 `image_annotation` 绑定的线段、SCT 长度编码、数值字符串、UCUM 毫米单位、跟踪 ID 和 UID。可选 `segmentation=seg_document.ref, segment=number`，调用方同时交付原始分割和对应的全部图像帧。帧号一基，UIKit 零基像素中心转换到 [SCOORD](https://dicom.nema.org/medical/dicom/current/output/chtml/part03/sect_C.18.6.html) 时两个坐标各加 0.5。重读必须同时恢复线端点、源帧与段。宿主给定的长度需与标定一致。不能无损写入的坐标、未知标注扩展、未解析段或更换单位均会拒绝写出。重开同一模板传 `original=report`，只允许已映射的内容树完整保留。结果标为 PARTIAL 和 UNVERIFIED，绝不生成审核签名、解释或诊断。

#### WS/T 846 的机构字典与修订隔离

从 `InstructionX_UIKit.medical` 导入 `WstCatalog`、`WstTemplate` 与 `wst_template`。宿主先确认原文可查看，为每个机构登记获准的模板。更换或停用时整体替换目录，同时使旧的加载任务失效。

```python
template = wst_template(part, revision=revision, fields=site_fields)
catalog = WstCatalog([(site_id, template)])
doc = catalog.read(source, ref, site=site_id, part=part, edition=edition,
                   service=service, revision=revision, cancel=cancel)
view.set_document(doc)
```

内置模板覆盖 2024 年版总则附录示例和第 2 至 11 册各一项 A.1.1 请求。其他服务由宿主通过 `WstTemplate` 提供根、命名空间、必需字段路径与修订。目录按机构、分册、版次、服务和修订精确匹配，同键重复会报错。消息根、交互标识、载荷或模板不符时仅保留原文与 `issue`。`doc.paths(path)` 保留重复字段，异名空间使用 `{URI}name`，属性以 `@` 开头。`doc.unmapped_extensions` 包括未映射的属性及文本。按 `doc.location(path)` 回查原始字节范围。组件不执行服务、不处理签章。

#### 设备读取器的会话与取消

探测成功后，`session.probe` 保留实际命中的 `namespace`、`device_model`、`firmware` 与 `edition`。设备插件应根据获准读取的版本信息逐项填写。读取时来源固定，`session.decoded_limit` 取当前插件、来源和注册表上限的最小值。宿主可调用 `session.read(selection, cancel=job)` 或 `session.read_async(pool, selection, cancel=job)`。取消单项任务不会使会话失效，迟到的可关闭结果会被回收。撤销整个插件用 `registry.disable(plugin_id)`，并由宿主清除已显示的受限对象。

#### 按设备、帧和操作授权的 DICOM 私有像素

私有封装的标签需符合显式小端布局。仅向 `extra_syntaxes` 提供已知的传输语法 UID。解码与私有字段字典各自注册，组件不提供厂商解码器。示例中的变量由宿主结合授权与参考结果生成。

```python
doc = read_dicom(source, extra_syntaxes=(uid,))
with registry.open(source, choose=plugin_id) as session:
    access = DeviceAccess(session, approved_manifest, identity, token, granted, verified, backend)
    decoder = PrivatePixelDecoder(doc, access, pixel_layout, frames=available, uses=per_frame)
    frame = read_dicom_frame(doc, token, index=index, codecs={uid: decoder}, cancel=cancel)
```

`DeviceAccess` 绑定已核对的完整插件声明、`VendorIdentity` 与来源代次。声明的 `syntax` 为 UID，模型为 `dicom.pixels` 第 1 版，必须提供解码、映射和固件版本。宿主分别传入获准、验证过和后端支持的操作集合，至少包含 `read`、`decode` 和 `view`。`PixelLayout(bits, stored, high, signed, photometric, planar, multi_fragment)` 对应分配位、实际位、最高位、有符号性、颜色表示、平面布局与该帧是否多片。解码插件收到资源名、从零开始的帧号、已核对的片段字节范围和解码长度，返回保留原位域的小端字节，彩色为交错 RGB。每个数据集使用独立的解码器，序列的 `volume(codecs=...)` 也可按数据集返回解码器映射。

`frames` 为获准帧号，`uses` 仅列出该帧已获验证的 `probe`、`statistics`、`geometry`。检查 `frame.allows(operation)` 后再启用工具。裸函数回调没有逐帧验证范围，仅供浏览。更换来源或撤回授权时关闭会话，清空旧视口并丢弃在途结果。

#### 用已有网格视口查看授权口扫工程

宿主核准工程清单和分区标定后，用 `ScanMember(partition, resource, span, pose, space, unit, scale, calibration, registered)` 逐项描述。资源名必须属于当前授权来源，`span` 为半开字节范围，`pose` 为刚体变换。分区键不可重复。已注册的分区须有相同的坐标空间和单位。

```python
project = read_scan_project(access, ref, members, cancel=cancel)
view.set_document(project.meshes, poses=project.poses, registered=project.registered)
```

`access` 为绑定 `mesh` 第 1 版的 `DeviceAccess`。`ref` 为宿主建立的 `DocumentRef`，其 `parser` 和 `mapping` 分别来自获准插件标识和映射修订。每次 `mesh` 请求向适配器提供来源、对象、修订、分区、资源范围和剩余容量。适配器只交付同源 `Mesh`。含单位时要求 `geometry` 权限，未标定工程只能按模型坐标查看。申请其他版本请重新探测，替换视口前由宿主校验来源代次。

#### 用设备映射恢复原始波形

模型为 `signals` 第 1 版。宿主传入采样率、通道、增益、零位、单位和时间锚点。`SampleField(channel, offset, dtype, quality_offset, quality_dtype)` 用字节偏移和带显式端序的数字类型描述样本位置。可选质量字段应已由适配器映射到规范质量位。读取器处理授权包的拆包、解压和设备码转换，仅返回所请求记录的字节。

```python
layout = PacketLayout(stride, fields, rate, ref.mapping)
packet = read_signal_packet(access, ref, layout, count=count, first_seq=start,
                            first_ns=timestamp, segment=segment, cancel=cancel)
wave.set_document(packet.block)
byte_range = packet.location(channel_key, sequence)
```

异频与时钟断点分开读取。`location` 返回解包后记录内的字节范围。可直接将 `block` 用于同一组件的实时入口。物理标定要求已授权和验证的 `probe` 能力。质量无效的样本不产生读数，拒绝字段重叠、精度丢失、长度错误及映射修订不符。

#### 仪器原文与结果表联动

宿主先核准 `instrument.results` 第 1 版读取器、本次允许披露的行键和 `VendorDictionary`。会话需具备 `read`、`view`、`fields` 能力。适配器收到 `fields` 请求后，返回相同的 `DocumentRef` 和按行键排列的 `InstrumentValue` 元组。原值的半开字节范围须指向主消息内实际文本，编码和小数符由宿主指定。

```python
batch = read_instrument_results(access, ref, dictionary, keys=allowed_keys, decimal=decimal,
                                encoding=encoding, cancel=cancel)
fields.set_document(batch.fields, generation=generation)
table_model.set_document(ref.token, batch.events)
```

`generation` 在读取前由 `fields.authorize(ref.token, dictionary.revision)` 取得。结果的 `ref.fields` 记录消息键、字典修订和原文范围。数值换算保留比较符，负比例反转不等号。未知字段、单位冲突和无效质量不产生有效结果。组件只显示宿主给出的标志、状态和时间，不提供阈值、不推断异常。撤销授权时调用 `fields.revoke()`，同时清空表格模型。

#### 原始采集的摘要、预览和限制

MR 采集与 CT 投影由获授权的外部适配器读取，组件不重建原始数据。宿主确认 `acquisition` 第 1 版插件的实际语法，传入允许披露的字段键。摘要只需 `view`、`read` 与 `summary`，额外请求预览须有 `preview` 权限。插件按键顺序返回同源 `VendorDocument` 与可选 `FrameRef`。预览只保留显示像素与显示参数，清除空间标定、读数单位和量测许可。

```python
fields.preview_changed.connect(image.set_document)
generation = fields.authorize(ref.token, ref.mapping)
# 读取部分交由宿主工作线程。
result = inspect_acquisition(access, ref, syntax, fields=allowed, preview=True, cancel=cancel)
# 在界面线程安装结果。
fields.set_inspection(result, generation=generation)
```

没有读取器时可传入 `access=None`，只得到限制状态。宿主也可用 `fields.show_restriction("unsupported")` 报告不可用、用 `fields.revoke()` 撤销显示权，两者都使旧代次失效并清空关联预览。若只获摘要权限，适配器不会收到预览请求。

#### 以宿主独立参考核验厂商已重建体

宿主对当前来源提供 `ReconstructionReference`，包括设备、采集语法、重建修订、用途、层行列形状、几何、强度单位、独立 `VoxelReference` 以及坐标和强度的绝对误差上界。点索引使用列、行、层，值为实际标定读数。各容差均须由宿主给出。

```python
# 在宿主的有界工作池内运行。
volume = read_reconstructed_volume(access, reference, cancel=cancel)
# 宿主确认来源和授权有效后在界面线程装入。
mpr.set_document(volume)
```

SDK 读取要求 `acquisition` 第 1 版、隔离注册与 `IsolatedReader`，同时核对 `read`、`view`、`volume`、`probe`、`geometry` 和 `statistics`。参考点不传给 SDK。若宿主已有合法取得的结果，可调用 `verify_reconstruction(access, reference, volume)`。重建体与采集对象须使用不同的对象键、相同的令牌、修订和解析映射，维度元数据须提供 `acquisition`、`source_key`、`reconstruction`、`purpose`、`plugin_version`、`device`（厂商命名空间、型号、固件、版次）与明确的 `quantitative=True`。只接受规则、标定完整且通过独立点和八角空间核对的体数据。宿主负责授权、隔离环境及标定参考的可信性。仅有摘要、预览或缺件时清空三平面。

#### 帧导航示例中的本地视频

医疗分组的「帧导航」可打开本地单视频轨 MP4、支持的 DICOM 视频和四维 NIfTI。原生解码器按源时间轴请求画面，未对齐的帧不会显示。未提供所需的解码器时页面给出提示。原始视频可以直接打开，逐帧索引为可选项。视频浏览不启用定量探针和空间测量。

## 媒体组件（EXP）

[中文入门与组件选型](MEDIA.md) · [English guide](MEDIA.en.md)

以下 18 个控件可独立嵌入，也可由应用通过帧标识、样本号和编辑回执组合使用。
控件从 `InstructionX_UIKit.components` 导入，数据与请求类型从 `InstructionX_UIKit.media` 导入。
示例中的播放时钟、解码、分析数据、历史记录与任务状态均由宿主负责。

### 媒体组合工作台

在手册中选择「媒体组件（EXP）→ 组合示例 → 媒体组合工作台」，点击「打开媒体组合工作台」。
独立窗口组合八个控件。复制完整示例可取得宿主代码、素材生成函数与独立启动入口。

1. 默认停在第 480 帧。选择「取点」读原片像素和归一坐标。选择「蒙版」调整灯塔轮廓，双击边线或按「+」插入点。用钢笔新建路径时，点首个顶点闭合，再点「提交路径」。开始新路径后，播放、换帧、切换素材和工具会等到提交或点击「取消路径」后才继续。
2. 点击「切分」再点右箭头「向后一位」。移动后播放头跟随所选镜头，右段继承切分前的变换、蒙版与源采样位置。
   关闭「关联跟随」再试一次。关闭「连接线」只影响显示。拖动水平分隔线可分配检视器与轨道的高度。
3. 从素材库拖入主轨或补充镜头。通过「片段属性」修改名称、旋转或原声增益。原声可以分离到音频轨，再收回原镜头。
4. 「字幕校对」和主轨的字幕共享 ID 与项目帧。修改并保存，再回到剪辑页。撤销和重做覆盖时间线、字幕、路径和属性。
5. 「输出设置」读取当前工程、循环范围和选区。排队后修改工程，观察已有任务保留的修订号。

`demo/media_project.py` 持有工程快照和最近 64 步历史，`demo/media_workbench.py` 负责信号、预览和模拟输出。
示例用 960 × 540 的代理表示 3840 × 2160 工程，示波器注明分析代理的尺寸。
工作台只展示主轨与字幕，补充轨用于编辑连接关系。原声波形来自合成信号，无声卡或真实编码器依赖。
应用自行选择解码、合成、混音、输出和快捷键方案。原生 4K 性能应另用全尺寸图像测量。

视频和音频控件可直接放入任意 QWidget 布局，无需创建工作区、命令注册表、工程或播放器。所有控件在 GUI 线程调用。生产线程可通过 Qt 排队信号提交拥有稳定存储的帧。示例数据、工程历史和快捷键均由宿主管理。现有 ImageView、Timeline 与 ReplayTimeline 接口保持不变。

### VideoViewer 视频检视器

```python
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage
from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import MediaFrame, MediaTime

app = QApplication([])
ThemeManager.instance().apply(app)
viewer = VideoViewer()
viewer.pointer_clicked.connect(lambda hit: print(hit.pixel, hit.uv, hit.frame_id, hit.pts))
image = QImage("frame.png")
if not image.isNull():
    viewer.set_frame(MediaFrame(image, "camera", 756, MediaTime.from_frames(756, 60)))
viewer.show()
app.exec()
```

- 也可以用 `viewer.set_frame(image, source_id=..., frame_id=..., pts=...)`。PTS 以秒为单位，推荐 Fraction 或 MediaTime。QImage 采用隐式共享，包装借用内存时请先复制。每帧必须有独立的帧标识，外部不可原地修改已交付的缓冲。若要严格隔离迟到帧，先用 `set_source(source_id, epoch)` 指定接收条件，换源、重连、定位时递增 epoch。
- `source_size` 指完整原片，图像可为全幅代理。源裁剪框 `crop=(x,y,w,h)`、非方像素比 sar、顺时针 rotation、mirror_x 和 mirror_y 依次参与变换。`set_view(fit="contain", zoom=1, pan=(0,0))` 支持 cover 和 native。滚轮以指针为锚，中键或 pan 工具平移。native 按屏幕 DPR 调整倍率。跨屏时原大模式保持中心源坐标，左右对比视野分别换算逻辑平移量。屏幕密度变化不触发用户编辑信号。
- 再次激活当前适配模式会重置手动缩放和平移，素材变换保留。手动调整后的百分比以当前适配模式为基准。用户改变视野时收到 `view_changed(MediaView)`，可读取 `viewer.view_revision` 与新画面的 `MediaHit.view_revision` 核对。用 `set_view` 回填不发出用户操作信号。
- `viewport()` 返回画面子控件。`map_to_source((x,y))` 以该视口的逻辑像素为输入，返回 MediaHit 或 None。黑边、右下排除边界、无效逆矩阵及定位中均不拾取。按下后换帧、失焦或拖动超过阈值取消点击。`map_from_source` 反向投影。只读叠层通过 add_layer 和 remove_layer 管理，回调接收局部 QPainter 与 MediaMapping。
- `pointer_moved` 合并连续移动并给出当前显示帧上的 `MediaHit`。进入黑边、离开视口、切换工具、定位、换帧或失活时，已发出的临时读数用一次 `None` 撤销。用 `pointer_clicked` 单独接收确认点。
- `controls=False` 只显示画面。控件文案可使用 set_translations 的 media.* 键替换。set_frame 与 set_view 回填不触发用户点击。frame_drawn 是绘制通知，不能作为实际呈现统计。隐藏时只保留最新待绘帧。Demo 中的 1280 × 720 编号图用于演示 4K 源坐标映射。

播放时，可用 `add_frame_layer(paint, bounds=area, cache_key=key)` 让字幕、帧号或检测框与单帧在同一次合成中显示。按以下约定注册。

- `paint(painter, mapping)` 只绘制当前帧。读取 `mapping.frame` 获取源与时间戳。使用视口的逻辑坐标，绘制位于调色之后、编辑手柄之前。回调在 GUI 线程执行，应避免解码、阻塞、再次提交画面或保存画笔。双帧比较及离线状态暂停绘制。
- `area(mapping)` 可选，返回逻辑像素的 QRectF。空矩形不绘制。缺省覆盖整个视口。GPU 只为可见范围的外接矩形分配图层，按真实物理尺寸上传。软件回退用相同的逻辑坐标和裁剪范围。
- `key(mapping)` 可选，返回可比较的不可变内容版本，例如字幕 ID、文本和样式版本组成的元组。省略或返回 None 时每帧重绘。宿主提供相同版本表示像素可复用。设备、几何或主题变化会重新绘制。停帧时调用 `refresh_frame_layers()` 主动刷新，`remove_frame_layer(paint)` 移除指定回调。

视频视口默认由 QRhiWidget 选择平台图形后端，支持 RGBA8 以及 `NV12(width, height, y, uv, y_stride, uv_stride, limited=True, matrix="bt709")`。宽高为正偶数，两个平面按各自的整行字节跨度提供，色度顺序为 UV。解码器也可以调用 `NV12.from_images(y, uv, limited=True, matrix="bt709")` 传递两张 Qt 持有的图像。Y 使用 `Format_Grayscale8`，UV 使用半宽半高的 `Format_Grayscale16`，相邻两个字节依次存放 U、V，保持原始字节顺序。每次填写下一帧要重新获取 `bits()` 以触发写时复制，禁止持有旧的写入指针或修改已经发布的图。若图像引用外部内存，先用 `copy()` 生成快照。矩阵支持 bt601、bt709 和 bt2020 系数，按 full 或 limited 范围转换，未提供 HDR 显示变换。传 `backend="raster"` 可显式使用软件路径。离屏、设备初始化或上传失败可通过 `render_stats()` 查询 backend、reason、uploads、upload_bytes、submitted 等可用字段。帧提交数不能代表实显帧率。

运行时如遇纹理或设备问题，`backend_changed` 报告切换到 `raster`。可点击“重试 GPU”或在 GUI 线程调用 `retry_backend()` 在原位置重建设备资源。返回 True 只表示已发起，`render_stats()["retrying"]` 表示尚未收到首次提交。以 `backend_changed("rhi")` 确认恢复。显式软件和离屏平台不会尝试升级。

着色器使用锁定的 PySide6 工具离线重建，命令为 `python tools/build_line_shaders.py media`。

#### 直接从宿主的 QRhi 纹理取帧

已在 GUI 线程用 Qt RHI 生成画面的宿主，可传入 `VideoTexture`。每一帧使用独立的描述对象，
`acquire(device, commands)` 在检视器的绘制线程调用，按需借出与这一帧对应的有效纹理。
下例中的 `pool` 和 `frame_id` 由应用提供。

```python
from contextlib import contextmanager
from InstructionX_UIKit.media import VideoTexture

def show_frame(viewer, pool, frame_id, pts):
    @contextmanager
    def acquire(device, commands):
        with pool.borrow(device, frame_id) as texture:
            yield texture

    image = VideoTexture(3840, 2160, acquire)
    viewer.set_frame(image, source_id="preview", frame_id=frame_id, pts=pts)
```

- 纹理由宿主创建和释放。借出时须已创建、同设备、可作复制源（`QRhiTexture.Flag.UsedAsTransferSource`），
  单采样、二维、顶行在前、未启用硬件 sRGB 转换。RGBA8 给出一张 `QRhiTexture`。
  `format="nv12"` 给出 R8 亮度与半宽半高 RG8 色度的二元组，按实际源指定 `matrix` 与 `limited`。
- 组件把复制命令记入当前队列后退出上下文。退出表示复制命令已经记录，GPU 可能仍在执行。
  通过同队列继续排入写入命令，或对独占资源调用 Qt 的 `deleteLater()`。复用外部原生内存前，
  宿主须自行确认 GPU 已完成。不要在上下文中启动另一帧、换源、更新界面或等待解码。
- 缩放和平移复用组件的设备副本。设备更换后可能重新借用同一帧。提供 `fallback=` 对应尺寸的
  QImage 或同色彩约定的 NV12 可支持设备重建、软件显示、CPU 比色和缩略图。只有 GPU 数据时，
  `color_at` 不触发回读，没有可用数值就返回 None。使用 `render_stats()` 查看
  `texture_copies`（成功排入复制的平面数）、`texture_reason`、`texture_fallbacks` 和 `unavailable`。
- 暂时无纹理可借用时返回或借出 None。缺少备用画面时，组件暂停取点，发出
  `texture_requested(side, frame, reason)`。当前侧为 A，对比时区分 A 和 B。
  在 GUI 线程用 `supply_texture(side, frame, image)` 回填该帧的画面，须使用原请求对象。
  若已切换画面或移交了新的副本，旧回调返回 False。固定的 A 侧补图不改变 B 侧和锁定状态。

#### VideoInbox 后台送帧

解码线程使用完整 `MediaFrame` 送入单帧入口。Qt 事件队列中至多等待一条唤醒通知。
入口隐藏时继续合并，在恢复显示时交出最新一帧。允许倒放，按送入顺序决定新旧。
外部缓冲请先复制，提交后不得修改同一个帧对象。

```python
# 在界面线程建立一次播放订阅。只把入口交给工作线程。
inbox = viewer.open_inbox("camera", epoch=7)

# 在解码线程中使用已有的 QImage 或 NV12 和秒时间戳。
accepted = inbox.push(MediaFrame(image, "camera", frame_id, pts, epoch=7))
```

- `push` 返回接收状态。素材或世代不符、入口已关闭时返回 False。用 `stats()` 查看合并、取走、拒绝和取消数。调用 `close()` 终止当前入口。
- 重新打开入口、切换来源、清空、接受直接回填的帧、进入对比或离开 ready 状态都会关闭旧入口。每次定位或重新连接推进世代。宿主在送入前自行排序并过滤过期的异步解码结果。
- 最终定位结果在界面线程通过 `set_frame` 单独回填。编辑事务、定位回执和音频事件不通过此入口合并。

### VideoViewer 蒙版工具

`set_masks(paths, revision=7)` 接收 MediaMask 数组。节点 MaskNode 保存全幅源像素、两条相对切线与稳定 ID。通过 `set_tool("mask")` 选择节点，拖动调整、双击曲线插点。pen、rectangle 和 ellipse 创建新路径，点击首点闭合钢笔路径。创建草稿须显式 commit_mask，cancel_edit 取消，set_mask_options 可切换可见性与只读。数值输入通过 select_node、request_mask 走相同的请求通道。

切换前先检查 `mask_draft()`。有草稿时，切换到其他工具的 `set_tool(name)` 和进入双帧对比的 `set_pair(a, b)` 返回 False 并保留原路径。重复选择当前工具返回 True。宿主可以继续绘制，或在用户确认后调用 `cancel_edit()` 放弃草稿再切换。保留修改时先闭合路径，调用 `commit_mask()` 并等宿主回填后再切换。换帧与换版本仍使旧草稿失效。

在 `controls=True, inspector=True` 的检视器中，选择任一蒙版工具即可打开属性栏。路径页调整羽化、扩张、反相、不透明度和合成方式。节点页按编号选点，位置以原片像素表示，入、出切线为相对偏移，支持联动、断开、转为角点和曲线中点插入。多次修改先预览，点击提交后仅发一个请求，取消可放弃草稿。拒绝时可以恢复同帧同版本的草稿。使用 `set_controls(True, inspector=False)` 可改由宿主自行提供属性面板。

图层按照 `masks()` 的顺序合成。`move_mask(mask_id, index)` 以零为起点，锁定层不允许改变位置。
`begin_mask_tracking()` 取得带当前帧与版本的请求凭证。宿主可以异步处理 `request.before`，
在 GUI 线程调用 `offer_mask_result(request, paths)` 交回原凭证与相同图层 ID 的候选结果。
只保留最近一次请求。换帧、切源或换版本后旧结果无效。收到建议时，手工草稿继续保留。
`resolve_mask_result(False)` 丢弃建议，传 True 则放弃手动草稿并发起整组替换。
换序与应用跟踪都发送 `mask_stack_requested(edit)`，其中 before、after 为整组路径。
预览期间 `masks()` 始终返回已确认版本。宿主通过 `set_masks(edit.after, revision=edit.base_revision+1,
operation_id=edit.operation_id)` 接收，或用 `reject_edit` 恢复。组件不执行跟踪推理。

移动仅发 mask_previewed，松手一次发 mask_edit_requested(MediaEdit)。宿主验证操作 ID、目标和 base_revision 后更新工程并记录一次历史，再调用 `set_masks(paths, revision=8, operation_id=edit.operation_id)`。拒绝时使用 reject_edit；撤销也要分配新修订。mask_coverage 按路径顺序执行扩张、盒滤波羽化、反相、透明度和 add、subtract、intersect，返回浮点覆盖率。默认不写文件或修改帧。

### ClipInspector 片段属性检查器

多个 `ClipParameter.group` 会生成可切换分组。`select_parameter(path)` 静默切换分组和属性，用户操作发出 `parameter_selected(path)`。用 `set_key_context(time=..., keys={path: key_id})` 区分无键和已写入的属性。空心菱形添加关键帧，实心菱形打开更新和移除菜单，取消不写入。宿主可将路径同步到 `KeyframeEditor.select_curve`。

`ClipInspector.set_schema([ClipParameter("gain", "增益", -60, 12, 0.5, " dB", 0, True)])` 定义字段。使用 `set_selection(["a","b"])` 及 `set_values({"a":{"gain":2},"b":{"gain":3}}, revision=4)` 选中两个实例。可传 locked 和 limits 指定逐对象锁与范围。拖动标签或 `request_parameter("gain", 1, mode="delta")` 保留原始差异，absolute 统一赋值。parameter_requested 的 before、after 与 targets 一一对应。宿主可回填新版本或 reject_edit。set_key_context 传入已映射的参数时刻和分段 ID，key_requested 只请求变更，由宿主管理动画数据。

### MediaTransport 播放控制条

`set_state(length=1920, frame_rate=60, position=756, loop_span=(720, 1200))` 装载宿主的时间快照。
帧号从 0 开始，长度不是可定位的最后一帧。`FrameClock` 支持分数帧率及由调用方给出的变帧率 PTS 表。
控件不接管播放线程、音频设备或全局按键。`set_capabilities` 可分别允许
`play / pause / stop / step / seek / volume / speed / mode / fullscreen`。未知长度可传 `length=None`。
设置 `live=True` 并传入 `length=None` 或移除 `seek` 能力即可显示无回看的直播控制条。
直播有可回看的帧数时传入 `length` 并启用 `seek`，控制条会显示可定位范围与直播标识。

拖动时的 `scrubbed` 是预览帧号，松手才发送定位命令。内联模式暂时显示预览时码，`position()` 和
`presented_pts()` 始终表示宿主确认的位置。宿主可将自己的取消操作接到 `cancel_scrub()`，手势中断时返回
`True` 并发出一次 `scrub_cancelled()`，可在这里撤下预览。切页、隐藏、失去鼠标捕获、关闭定位能力和更换
时钟也会撤回当前手势。此操作不会撤销已经发送给宿主的定位请求。

```python
from InstructionX_UIKit.components import MediaTransport

transport = MediaTransport()
transport.set_state(length=1920, frame_rate=60, position=756, playback_id="program")
transport.set_capabilities({"step", "seek"})
def handle(cmd):
    target = cmd.value if cmd.kind == "seek" else transport.position() + cmd.value
    transport.acknowledge(cmd, frame=target, playing=False)
transport.command_requested.connect(handle)
```

使用通用信号或对应的单项信号订阅一次。保存收到的 `MediaCommand`，异步完成后在 GUI 线程原样交给
`acknowledge`，失败时传 `error`。播放回报用 `set_position(frame, pts=..., epoch=...)`。
`activity_changed` 供宿主暂停隐藏页面的画面订阅，播放本身由宿主决定。

可在 `MediaTransport.set_state` 和 `MediaTimeline.set_timebase` 传入非空字符串 `playback_id`，
例如 `"source"` 和 `"program"`。未指定时以独立实例的标识为初值，后续省略沿用当前值。
连续更新 `set_position` 时也可以传入 `playback_id` 与 `epoch`，不匹配会返回 `False`。
可用 `widget.playback_id()` 和 `widget.sender_id()` 建立接收方映射。每个 `MediaCommand` 同时携带播放域 `playback_id`、组件实例 `sender_id`、动作类别 `domain` 和请求号。
即便多个视图共享一个播放域，命令回执也只能交回发出请求的控件。
回执中的播放状态与画面位置按各自最近一次确认的请求号更新。只确认暂停时可以省略 `frame` 和 `pts`，
这样保留最后一帧的实际呈现时间。定位中滑块指向请求帧，主时码和 `position()` 保留最近的确认帧。宿主拒绝请求时，滑块跟随最新确认位置。撤销某项控制能力或倍速后，相应未确认命令失效，其他请求仍可确认。

### MediaTimeline 时间标尺与共享视野

```python
from fractions import Fraction
from InstructionX_UIKit.components import MediaTimeline

timeline = MediaTimeline()
timeline.set_timebase(Fraction(30000, 1001), sample_rate=48000)
timeline.set_bounds(0, 1200)
timeline.set_window(990, 1020)
timeline.set_position(30000)
timeline.display_unit("samples")
```

`set_bounds` 与 `set_window` 的两个端点都是秒，可以传 `Fraction`。位置、循环端点和数值输入使用帧号。
`display_unit` 可在 `tc`、`frames` 和 `samples` 之间切换。只改变读数，不移动播放头。

`FrameClock`、`MediaTransport.set_state` 与 `MediaTimeline.set_timebase` 共用 `offset`（整数帧）和
`drop_frame`（默认关闭）。`offset` 只参与时码编号，帧号、定位、PTS、循环和采样计数保持原值。
传入精确分数帧率后可显式启用丢帧时码。例如下方的第 1800 帧显示为 `00:01:00;02`，视频没有丢掉画面。
支持的精确分母为 1001，分子为 30000、60000 或 120000。更换序列帧率时须重新指定计数制式。

```python
from fractions import Fraction
from InstructionX_UIKit.media import FrameClock

clock = FrameClock(Fraction(30000, 1001), drop_frame=True)
assert clock.timecode(1800) == "00:01:00;02"
assert clock.timecode(17982) == "00:10:00;00"
```

`window_changed(window, anchor, source, revision)` 传递用户调整的有理时间窗，外部回填不会重复通知。

点击或拖动标尺发出 `seek_requested(cmd)`。宿主用 `set_position(frame, request=cmd, pts=actual_seconds)`
回报实际帧。循环用 `loop_requested` 与 `set_loop((start, end), request=cmd)` 同步，清除时传 `None`。
`set_bounds()` 表示没有回看窗口，使用 `live_requested` 订阅回到直播。调整范围时，失去可回看目标的定位和循环请求不再接受回执。
`TimeSegment` 提供线性、倒速、定格段的源时刻映射，定格的反向查询返回完整时间窗。

#### 剪辑候选与工程版本

```python
from InstructionX_UIKit.media import (
    MediaClip, MediaSequence, MediaTrack, MediaMarker, EditPolicy, plan_edit
)

project = MediaSequence(60, (MediaTrack("main", story=True),),
                        (MediaClip("shot", "main", 0, 600, source_in=120),))
policy = EditPolicy(magnetic=True, follow=True, snap=True, tolerance=6)
cut = plan_edit(project, "split", "shot", frame=420, new_id="tail", policy=policy)
project = cut.after
```

`plan_edit` 返回含完整前后快照的 `MediaEdit`，没有变化时返回 `None`。发生 `EditConflict` 时读取
`code`、`target`，原快照保持原样。宿主按 `operation_id` 去重，确认 `base_revision` 后
整体提交。撤销时可使用 `edit.before.restored(current.revision + 1)` 恢复数据并提升版本号。
固定轨保留空行，动态轨 `dynamic=True` 通过 `SequenceIndex` 复用最先空闲的行。
素材区间、剪辑点、原声、批注及工程编号都由应用持有。

| 操作 | 参数和行为 |
| --- | --- |
| `move / nudge` | `delta` 是帧差。磁性主线上的 nudge 按相邻位置换序。可传 `track_id` 选择目标轨 |
| `split / roll / slip / trim_in / trim_out` | 切分使用 `frame`，其余使用有符号 `delta`。跨切点区间标记需显式 `value="split"` |
| `insert / update / delete` | 前两项通过 `value` 传入 MediaClip。移除策略选 keep、cascade 或 gap。删除时可指定改挂的 owner |
| `connect / pack` | 传 `owner`、`pin` 重新连接，不指定父项即解除。pack 的目标为需要收拢的轨道 ID |
| `marker / marker_remove` | 传入 MediaMarker 或待删 ID。新增可用 `project.marker_for(key, frame, owner=...)` 将项目位置绑定到源帧 |
| `track / track_order / track_remove` | 传入 MediaTrack、按序排列的 ID 或空轨标识。静音、独奏、隐藏和锁分别保存 |

`EditPolicy()` 默认关闭磁性、跟随和吸附。跟随关闭时，受移动影响的外接项保位并断开连接。
超出父段的锚点采用 reject、nearest 或 fix。精确调用的容差单位为帧。手势使用逻辑像素换算，
超出给定距离的相邻帧不会吸附。自由移动时，片段的起点和终点都可以对齐。
先排除会导致同轨重叠、连接冲突或关联项越界的位置，再按距离、目标类型顺序和标识选择。
`edit.context["snap_edge"]` 是实际对齐的项目帧。吸附改变起点时，`context["snapped"]` 保留调整后的起点。
磁性主线仍以严格越过相邻片段中心决定换序。

#### 原生多轨编辑

```python
from InstructionX_UIKit.components import MediaTimeline
from InstructionX_UIKit.media import MediaTrack, MediaClip, MediaSequence

view = MediaTimeline(overview=False)
view.set_magnetic_enabled(True)
view.set_follow_connections(True)
view.set_snap_policy(True, pixels=6, targets=("edge", "marker", "head", "start"))
view.set_conflict_policy(anchor="nearest", remove="keep")
view.set_sequence(MediaSequence(60, (MediaTrack("v", story=True),), (MediaClip("a", "v", 0, 240),)))
view.edit_requested.connect(lambda edit: view.set_sequence(edit.after, operation_id=edit.operation_id))
view.select_clip("a")
```

拖动片段中部移动，边缘修剪，连接点改挂。工具栏可逐帧修剪、向前向后换序、切分、删除、锁轨和设置目标轨。
`edit_previewed` 的草稿不进历史。`edit_requested` 只提交一次，宿主可用 `reject_edit(id, reason)` 拒绝。
`request_edit` 允许用相同的语义动作接入应用自己的菜单。项目切换用 `reset=True`，只读挂载使用
`readonly=True`。取消手势调用 `cancel_gesture()`。连接线和折叠由
`set_connections_visible` 和 `set_track_collapsed` 控制，二者不修改片段或音频路由。

#### 标记审阅

`set_review_visible(True)` 打开虚拟化批注列表。通过 `add_marker(title, owner=clip_id)` 在当前帧
添加源标记，不传 owner 则属于项目。传 `duration` 可以添加区间，也可以在标记带的空白处直接拖出区间。
`set_marker_filter(done=False, text="...")` 返回筛选后的标识，空参数清除筛选。修改标题、备注、类型、
完成状态和归属都会触发一次事务。`marker_edit_requested` 是通用 `edit_requested` 的细分通知，
两者选择其一作为宿主写入口。选中批注仅改变选区，显式调用 `jump_to_marker` 才发出跳转请求。

#### 原声实例与声画同步

`SourceAudio(id, stream_id, channels, sample_rate, lo, hi, source_sample=..., sample_count=...)`
作为 `MediaClip.audio` 的元素传入。lo、hi 以画面起点为零，允许负入点和延后出点。
源样本首位置可以是分数，`MediaSequence.audio_spans()` 返回载体 ID、可听的项目帧范围及实际源样本区间。
同一原声实例不会同时挂在画面和分离轨上。组件不初始化设备，不调用解码器。

```python
from InstructionX_UIKit.media import AudioChange, plan_edit

def detach(sequence, clip_id, instance_id, audio_track):
    change = AudioChange("detach", instance_id, track_id=audio_track, linked=True)
    return plan_edit(sequence, "audio", clip_id, value=change)
```

`range` 传入两个相对帧边界，`offset` 传有符号同步样本数。`link` 保留现有偏移，
`resync` 才重新对齐，`collect` 将分离的载体收回父片段。还可单独调整 gain、mute、route。
带偏移的切分、源余量不足、锁定和重复实例均整笔拒绝，应用可决定如何保留独立音轨后重试。

### AudioWaveform 音频波形

`set_source(source_id, sample_rate=..., channels=..., length=..., stream_id=..., revision=...)`
指定单声道计数的源，`set_window(a, b)`、`set_selection((a, b))` 使用半开采样范围。
原始数据通过 `put_peaks(channel, PeakBlock(first, samples))` 传入。摘要还需提供 maximum、
bucket、low_index、high_index 和最后一个有效样本之后的 end。缺样传 NaN，静音传零。
当分块重叠时，较细的采样覆盖粗略摘要，同一精度的区间采用最后回填的数据。缺样统计只计算当前
参考声道的可见区间。过零吸附可跨越相邻的原始样本块，遇到缺口、未加载区或摘要时停止。

按需加载时订阅 `peaks_requested`，在 GUI 线程将原请求以 `request=...` 回传。
未返回的区域用斜纹表示，整段缺样显示缺样提示。点击「重试」只重新请求当前视窗中含缺样的
分块，修复之前仍可查看已有波形。如果没有已确认的缺口，重试会重新发起尚未完成的读取。
`request_cancelled` 通知宿主停止解码。`set_snap_radius(n)` 在参考声道的原始采样上查找过零位置，
`set_amplitude` 调整显示比例。控件通过 `range_requested(SourceRange)` 返回精确半开区间，
由宿主决定是否同步到循环或项目，`set_selection` 不会再次发送请求。

拖动期间 `scrubbed(sample, seconds, revision)` 提供可试听的样本、精确秒数和版本。即使拖到末尾，
试听也只到最后一个有效样本。松手时先发 `scrub_finished()` 撤下试听，再请求确认新范围或位置。
单击直接发送 `seek_requested`。宿主可以调用 `cancel_scrub()` 取消正在进行的拖动，保留原选区。
切换声源、丢失鼠标捕获、窗口失活或隐藏时也会中止手势。

### Filmstrip 胶片时间线

`set_source(MediaAsset(...), cuts=..., waveform=...)` 装载源时间范围和可选的镜头边界、波形摘要。
`set_window(start, end)` 与 `set_selection((start, end))` 都接受源帧号。带时间戳表的素材需传入
`pts` 和末帧排除端 `end_pts`。窗口按呈现时间分配格宽。`MediaAsset.frame_at(seconds)` 将时刻换回源帧号，包含非零起点，末端返回排除端。内置紧凑、标准、展开三档密度。

订阅 `thumbnail_requested`，按请求中的 `size` 提供物理像素图像。
`put_thumbnail(request, image, actual_pts=...)` 仅接受当前订阅的结果，图像传 `None` 表示读取失败。
回填有效图像时，尺寸须与请求的物理尺寸相同，单张上限 32 MiB。尺寸或实际时间戳无效会返回
`False`，原请求仍可用，宿主可以修正后重新回填。已取消或已完成的请求即使参数相同也不能复用。
用 `retry_thumbnail(request)` 或右键点击失败格单独重试，重试按钮会处理所有失败格。
`set_waveform_visible(False)` 仅收起波形，不更改选段中的声道组。
宿主可订阅 `request_cancelled` 释放工作。`scrubbed(None)` 代表退出掠览，
`seek_requested` 为精确定位。选段通过 `range_requested` 请求，宿主确认后调用 `set_selection`。
点击定位或结束取段时会先撤销已显示的掠览，再发对应请求。移动到两端自动滚动时，预览跟随
当前指针对应的帧。宿主可用 `cancel_scrub()` 同时撤销临时画面、取段草稿和边缘滚动。
`insert_requested` 返回带素材版本和声道组的 `SourceRange`，不自动写入时间轴。

### MediaBin 素材库

通过 `set_assets(assets, revision=..., folders=...)` 装入 MediaAsset 列表。素材 ID 独立于名称和文件路径。
`set_selection(ids, primary=...)` 指定有序选区。`set_asset_range(key, first, last)` 接收首帧和最后一帧，
`asset_range(key)` 返回半开源范围。`set_proxy_state` 指定代理与原片时间映射的可用状态。
编辑首尾帧时，底栏实时显示选段时长、声道组和两侧可用帧数。插入和拖动均提交可见选段，
无效输入会阻止本次操作。点击离线角标发出 `relink_requested(key)`，不会切换当前选段。
`check_relink` 列出源时基、范围和声道组差异，不修改当前引用。

宿主订阅 `browse_requested` 打开自己的文件选择器，或接收用户拖入的路径。拖入时只接受复制，
指向分箱时高亮该行，其他区域沿用当前分箱。可用 `set_import_filter` 指定路径判定函数，
控件在每次拖放事件中对本地路径去重，放下时重新确认，不会自行移动或读取文件。`request_import` 发出
`import_requested(MediaImport)`，`report_import(batch_id, {path: error})` 合并进度，成功项传空错误。
未完成项只在未筛选的目标分箱和全部素材中显示占位。每次开始新批次会替换旧批次。
等当前批次的所有结果返回后，`retry_failed()` 仅重新请求失败项。清除筛选保留当前分箱。
悬停卡片时，`preview_requested` 提供 `(source_id, frame)`，变帧率源按实际显示时间取帧。
移出、滚动或更换来源时会发出一次 `None`，宿主据此撤销临时画面，不改变项目播放头。

缩略图与 Filmstrip 使用相同的回填协议。插入按钮只发出 `insert_requested(SourceRange)`，
拖入多轨视图后由 `MediaTimeline.insert_requested(MediaDrop)` 提供目标帧、轨与版本。
可用 `set_drop_filter` 限制媒体类型，实际创建剪辑实例前仍需由宿主核对源版本与轨锁。

#### 多轨内嵌的胶片与原声

`MediaTimeline.set_sources(assets, waves=...)` 复用素材身份和缩略图协议。waves 是按源 ID 或
`(source_id, stream_id, channel)` 索引的 PeakBlock 映射。按 `thumbnail_requested` 订阅可见帧，
用 `put_thumbnail` 回填。调用 `set_audio_expanded(track_id, True)` 展开各声道。
`reveal_clip(clip_id)` 在绘制时让目标行进入视野，保持选区和播放头不变。设 `horizontal=False` 可锁定当前时间窗。隐藏轨和已折叠的子行返回 `False`。
拖动波形两端可独立调整原声范围。工具栏中的分离操作需要先选择音频目标轨。
偏移按样本输入，入出点按帧差输入，增益按 dB 输入。操作仍由宿主统一确认和撤销。

### AudioLevelMeter 多声道电平表

```python
from InstructionX_UIKit.components import AudioLevelMeter
from InstructionX_UIKit.media import Channel, ChannelLayout, MeterBlock

meter = AudioLevelMeter()
meter.set_channels(ChannelLayout(1, (Channel(10, "L"), Channel(20, "R")), "Bus", 48000))
meter.push_levels(MeterBlock(1, 0, 2, (1.0, .5), (1., .25), (True, False)))
```

声道按布局顺序给出，稳定整数 ID 不随列位置改变。换布局时递增版本号。第一帧到达前为等待状态，
若宿主已在运行，可传 `running=True` 开启首包超时。音频回调应由宿主隔离，在工作线程对当前
`inbox()` 调用 `push(block, monotonic_seconds)`。两个固定缓冲区按峰值取最大、平方和及样本数累加、
削波位置取最后有效序号。避免从音频回调直接进入 Python 或操作 QWidget。

独立窗口默认自动刷新。需要与视频共用一个时钟时，调用 `meter.set_auto_refresh(False)`。
生产线程在宿主同一把短锁内发布音频汇总和对应的视频帧。在 GUI 线程持有该锁选取最新帧时，
对当前输入口调用 `inbox.seal()`，释放锁后再更新画面并调用 `meter.refresh()`。
这样耗时绘制期间到达的块会留给下一次读取，两个缓冲区继续累加短峰。只有消费线程能划定边界，
上一次尚未取走时 `seal()` 返回 False。不要把绘制、Qt 信号或解码放在锁内。暂停时停止划分批次，
断流时仍须定期调用 `refresh()` 检测超时。调用 `set_auto_refresh(True)` 可改回独立刷新。

`set_scale(low, high, warn_db=..., hot_db=...)` 配置显示范围。`set_mode("rms")` 只改变条体，
`reading(channel_id)` 包含峰值、均方根、峰帽与过载位置。`peak_reset_requested` 发出
`PeakReset` 后，宿主调用 `reset_through(request, accepted=True)`，只清除截止样本以内的记录。
`set_paused` 冻结保持时间，`stream_state_changed` 可区分等待、接收、暂停与断流。

### KeyframeEditor 关键帧曲线

用 `select_curve(object_id, path)` 和 `select_keys(ids)` 静默同步检查器的选择，`selected_keys()` 可读取当前 ID。用户切换参数会发出 `curve_changed(object_id, path)`。点击点位浮签后可直接输入时刻和值，`keys_previewed` 发布临时结果。`cancel_edit()` 撤销草稿并通过 `cancelled` 通知宿主恢复画面。

用 `KeyCurve(object_id, parameter, keys, time_domain="clip", origin=...)` 将关键点绑定到
`ClipParameter` 和对象 ID。project、clip 和 source 三种域分别对应项目帧、片段局部帧和源帧。
源域按 `source_in`、`speed` 和指定分段定位。`project_at` 与 `local_at` 支持双向换算。
`Keyframe` 的出侧插值可用 hold、linear 或 bezier，两个柄使用相对帧差和值差。

`set_curves(curves, revision=...)` 确认参数，`set_window(start, end)` 使用项目帧范围。
`set_domain(low, high)` 仅改变纵轴显示。选中、插入和删除键使用
`select_keys`、`insert_key` 与界面按钮。拖动过程走 `keys_previewed`，提交走
`keys_requested`，宿主应用后回填同一 operation_id 和新版本。时间戳重复、控制柄时序反转和越界值都会被拒绝。

#### CaptionCue 与 CaptionTrack 字幕数据

`CaptionTrack(cues, frame_rate, revision=0, policy=CaptionPolicy(...))` 使用项目帧，
按语言和轨道检查区间，以稳定 ID 定位。可通过 `active(frame)` 和 `visible(start, end)`
查询播放句与可见句，`issues` 按 ID 提供问题，`problems` 每对重叠只记录一次。
`trim`、`split`、`merge`、`align_next` 和 `substitute` 生成完整的 `MediaEdit`。
预览可传 `preview=True` 查看候选和问题。正式请求必须重新校验，宿主验收版本后写回。
`grapheme_boundaries(text)` 返回 Python 字符串中的字素边界。字幕通过 `pair` 关联不同语言，
通过 `owner` 和 `pin` 关联父镜头。镜头换序后由宿主调用 `cue.follow(before, after)`，
在同一次项目变更中回填，缺少父镜头时可选拒绝、固定到项目或就近重连。

### CaptionEditor 字幕轨道与双语校对

`set_cues(cues, frame_rate=..., revision=..., reset=True)` 打开字幕快照。通过 `set_policy` 配置阻断与提示，
通过 `set_locale(language, second=..., linked=False)` 指定双语配对和是否联动修剪。
`set_window(start, end)`、`set_playhead(frame)` 与 `set_speech(peaks, start, end, edges=...)`
都使用项目帧。传入 `set_picture(image, safe=(x,y,w,h))` 设置画面与归一化安全区，画面由宿主选择。
`set_review_mode(True)` 切换到列表，`set_follow(True)` 仅跟随滚动。使用 `select_cue(id)`
进行静默定位，监听 `seek_requested(id, frame, origin)` 处理主动定位。宿主处理快捷键时检查 `is_composing()`。

跨镜头移动可在 `set_cues` 传入 `sequence`，连接点越界时根据 `anchor_requested` 选择
`reanchor(operation_id, anchors)` 重新挂接或固定。普通编辑通过 `cue_previewed` 预览，
由 `cue_edit_requested` 请求提交。确认使用原 operation_id 和新版本再次调用 `set_cues`，
拒绝使用 `reject_edit`。保存期间本地草稿独立保留，播放回执不会移动插入点。

批量处理按当前语言、筛选范围和勾选行预览替换。锁定行默认阻止整批提交。
`set_caption_sources([CaptionSource(id, name, generation, mapping_revision)], kinds=...)`
指定宿主支持的 transcribe 和 translate 能力。收到 `transcription_requested(job)` 后，
宿主用 `set_candidates(job, cues)` 回填独立候选。失败用 `error` 说明原因。
取消、音源重连或项目版本更新都会隔离旧回执。候选需要勾选并确认才产生字幕编辑请求。
调用 `show_batch_review()` 可直接打开校对窗口。

#### VideoViewer 构图与裁切

`set_tool("crop")` 在画面上编辑源像素框。`MediaTransform(bounds, matrix, pivot_uv)`
将左闭右开源框、源到项目的仿射变换与框内归一化转轴保存在一起。矩阵支持六个 Qt 系数或按行书写的
3×3 列向量仿射矩阵。可调用 `around(rotate=..., scale=(...), flip_x=...)` 复合变换。
`set_constraints(CropConstraints(minimum=(100, 100), size_step=(2, 2), ratio=(16, 9)))`
启用对齐和比例限制。同路径被其他检查器占用时传 `busy=True`。

设定 `set_transform(value, revision=...)` 或 `set_bounds((x, y, w, h))` 后，用
`preview_transform(value)` 或拖动调整草稿。`reset_transform()` 只复位当前草稿。
监听 `transform_previewed` 与 `transform_requested`，在后者回填新修订与原 operation_id。
离开工具后源图和蒙版都按确认后的框取样，界面缩放、手柄移动不会重新编码原帧。

#### VideoViewer 双帧对比

将 `ComparisonFrame(frame, name, transfer, space, version, transform, project_time)`
传给 `set_pair(a,b)`。两侧分别携带帧、源到项目映射、处理版本与实际项目时刻。允许单侧缺失。
某侧纹理暂不可用时，划像与并排仍显示另一侧并接受其取点。缺失侧显示等待状态，差值暂停。
`texture_requested(side, frame, reason)` 每侧分别请求，可以在回调中通过 `supply_texture` 同步补图。
如果两侧传入 None（先解除 A 的固定），检视器清除旧取点，后续补图必须仍匹配当前帧。
`set_mode("wipe")` 使用划像，`set_split(.44)` 控制左侧比例。另有 `side_by_side` 和
`difference`。差值仅对同一时刻、共同原色空间、受支持传递函数且具有有效交集的区域生效。
可选 linear、srgb、bt709，其他域请宿主先转换。使用 `linear_difference` 可在显示量化前核对浮点差值。
划像收窄后可直接切换「仅 A」「仅 B」和「居中」，也可以输入百分比。比例到 0 或 1 时，
隐藏侧不会透过另一侧的留白，取点也不会命中它。分隔位置的读屏说明给出比例及两侧时间。

`set_locks(time=True, view=True)` 控制时刻校验和视野联动，主动取样发出 `sample_requested(side,hits)`。
`pin_reference()` 保持 A，解锁发出 `reference_requested(request_id, b, previous_a)`，
宿主在 `set_pair` 带回 request_id 后更新。失败用 `reference_failed` 反馈。
`comparison()` 给出已绘制的映射。返回单帧模式用 `set_tool("pick")`。

### VideoScopes 视频示波器

`VideoScopes(compact=True)` 适合停靠在检视器右侧。下拉列表切换亮度、RGB、色度和直方图，保留冻结与帧标识，悬停摘要可查完整分析信息。调用 `set_compact(False)` 恢复区域和原片控件。

`AnalysisKey.for_frame(frame, SignalRange(bits, black, white, center, space, transfer), grade_version=...)`
记录帧标识、信号范围、区域、采样步长和调色版本。调用 `set_target(key)` 后监听
`analysis_requested(key)`，宿主可用 `set_scope_frame(ScopeFrame(...))` 回填属于该键的统计，
也可用 `set_planes(key, luma, cb=cb, cr=cr, rgb=rgb, columns=448, bins=256)` 提供原始整数码值。
亮度和可选的成对色度平面形状为 (高, 宽)，可选的 RGB 用 (高, 宽, 3)。宿主负责色彩转换。
提供整幅原片或代理，组件按源像素区域和采样步长取样。只在可见、未冻结且键匹配时接收，
返回值表示是否接收，缓冲区在返回后即可复用。监听 `scope_frame_changed(frame)` 取得真正就绪的统计。
原生视口以 QRhi 计算分桶，最多保留最新一项。无计算或回读能力、快照超过 64 MiB 或桶超过
32 MiB 时在 CPU 按相同规则计算。可用 `analysis_stats()` 查询上次来源、回退原因和是否仍在排队。
整幅整数平面可用 `ScopeFrame.from_planes` 分块生成参考统计。已有分析服务可直接提供
逐码直方图、亮度矩阵、方形色度密度图与三分量矩阵。矩阵第 0 行对应最低码值。
数量不匹配、旧区域或过期版本都无法冒充当前测量。

`attach(viewer)` 让检视器支持源区域框选，`set_region((x,y,w,h))` 使用原片像素。
`set_mode` 支持 dual、luma、rgb、rgb_overlay、vector 和 histogram。亮度波形按源列统计码值，
同一源列上分布越密的地方越亮。RGB 并排显示三路相同增益的分量，叠加显示在同一位置合成颜色，
三路等强时为中性灰白。点击工具栏「波形设置」可切换到这两种显示，并调整迹线亮度。
`set_trace_gain(gain)` 接受 0.125 至 8 倍，`trace_gain()` 返回当前倍数。默认值为 1。
缩小窗口时先汇总同一显示格内的计数，指针读数对应汇总后的源列和码值区间。
调用 `set_envelope(True)` 或勾选「波形设置」中的「峰值轮廓」，可提亮当前画面每个显示列中最高和最低的有效电平。
每个通道独立标记，不填充空列，不跨帧积累。`envelope()` 返回此开关状态。组件默认关闭，独立教程打开以便观察天空高光。
叠加模式的 `probe_changed` 字典另含按 R、G、B 排列的 `counts`，`count` 取三者最大值。
设置增益和排列不改变素材、分析帧或计数，不请求重新解码。

检视器取点时可调用 `set_sample(key, (x, y), luma, rgb=(r, g, b), chroma=(cb, cr))`。传入原片的零基整数像素与同一分析阶段的整数码值。
RGB 和色度均可省略。标记只落在有样本的波形桶上，信息栏按给定黑白参考换算 IRE。移出画面时调用 `clear_sample()`。
过期、冻结、隐藏或区域外的取样返回 `False`。改变分析目标会清空旧标记。亮度和 RGB 的 `probe_changed` 字典还提供
`columns`、`codes` 两个左闭右开区间和 `channel`。已绑定的检视器同步标出这一段源列。不从密度反推行号。

使用 `set_region((0, row, width, 1))` 可检查零基扫描行。与全画面相同，横轴是源列，纵轴是信号电平。
示例「单行分析」可用滑块、行号或检视器点击定位。界面行号从 1 开始，取消后回到全画面。

`set_hold(True)` 冻结读数，
保留独立播放时钟。原片复查由 `original_requested` 交给宿主，采样区间和桶计数通过
`probe_changed` 读取。未知信号范围下只显示原始码值。

#### GradeStack 与 VideoViewer 调色预览

`GradeStack((GradeLayer(...), ...), version)` 按顺序在浮点线性空间处理曝光、对比度、饱和度、
三段色轮、分段线性亮度曲线、LUT 和混合强度。`sample(rgb, bypass=False)` 返回显示变换前的数值。
`ColorLut` 使用形状为 [N,3] 或 [蓝,绿,红,3] 的有限浮点表，三个轴均为归一化输入。
`VideoViewer.set_grade_preview(GradePreview(stack, context))` 启用单帧模式下的构图预览。
内置转换支持同原色空间的 linear、srgb 和 bt709，其他域由应用转换。GPU 单通道容纳 16 个生效层，
曲线和 LUT 图集最多 64 MiB，超出时走软件参考。实际显示可通过 `render_stats()` 核对。

### ColorInspector 调色面板

`set_color_context(ColorContext(...))` 指定原色、工作域、传递函数、信号范围与校准状态。
用 `set_grade(GradeStack(...))` 载入有序层，`set_frame(MediaFrame(...))` 载入画面。
`grade_previewed` 包含同一操作及逐次草稿编号，释放后 `grade_requested` 发送最终候选。
宿主调用 `set_grade` 带新版本和原 operation_id 确认，拒绝用 `reject_edit`。
原片、旁路、对比只影响预览。可用 `preview_changed` 同步独立的检视器。

`set_lut_presets` 提供可选表元数据。响应 `lut_requested` 时，向
`set_lut(request, values)` 传入原请求及整张表。维度、域、版本或请求不匹配时保留原表。
用 `set_scope_target(key)` 关联示波来源，监听 `scope_requested`，通过 `set_scope_data`
回填该帧、区域、旁路状态和处理版本对应的统计。首次设置分析目标也会发出请求。
通过 `scope_target()` 读取完整的 `AnalysisKey`，用 `grade_preview()` 取得当前参数快照。
调色和色彩上下文修改时分别递增 `GradeStack.version` 与 `ColorContext.version`。拖动草稿另有
`draft_id` 和 `draft_version`，取消后重回已确认版本。对比模式分析完整的处理侧，请勿把左右拼合图当作输入。
外部计算任务合并到最新请求即可，返回时须保留原始请求键。

### EffectBrowser 特效与转场浏览器

用 `set_catalog(presets, favorites=...)` 提供预设和收藏，用 `set_capabilities` 明确插件、可处理的像素格式、声道布局和预览档位。未声明插件或适用轨道的预设可浏览。响应 `cover_requested` 时调用 `put_cover` 回填目标尺寸的图像。将 `preview_requested` 和 `preview_seek_requested` 接到宿主的试用管线，通过 `set_preview(request, frame, progress)` 更新画面和混合位置，收到 `preview_cancelled` 时释放任务资源。试用不创建实例。

`set_target(sequence, target, choices=..., frame=...)` 同时提供目标和可用候选。片段集合按顺序生成独立实例。接缝使用左右 ID 和整数帧 cut。可给出按速率折算后的 `handles=(左尾, 右头)` 和版本，省略时按源长度、入点与变速推算。居中长度 N 的区间为 `[cut-N//2, cut-N//2+N)`。左尾覆盖后段，右头覆盖前段。余量不足须确认缩短。替换时传入 `existing`，检查 `after.dropped` 了解未沿用字段。

```python
timeline.set_effect_filter(browser.compatible)
timeline.effect_dropped.connect(browser.select_drop)
browser.set_kind("transition")
browser.set_timing(24, "center")
```

宿主收到 `effect_requested` 或 `transition_requested` 后复核版本、目标和余量。成功时调用 `confirm_effect(operation_id, sequence, target, instance_ids=...)` 返回新快照和实例 ID，检查器可订阅 `instances_created`。失败调用 `reject_edit` 保留旧效果。

### SpatialAudioPanner 空间音频点位

`set_layout(ChannelLayout(...))` 的扬声器按整数 ID 和位置展示，角色 `LFE` 单独列出。`set_objects(objects, revision)` 使用稳定的声对象 ID，并保留名称、版本、锁定、扩散、增益及可选的按帧排序轨迹。坐标向右、向前、向上为正，X 和 Y 为 −1 到 1，Z 为 0 到 1。无扬声器配置时仍可使用坐标编辑。

```python
from InstructionX_UIKit.components import SpatialAudioPanner
from InstructionX_UIKit.media import SoundObject

panner = SpatialAudioPanner()
panner.set_objects([SoundObject("A", (.6, .44, .36), spread=.24, gain_db=-3)], 1)
panner.select(["A"])
panner.set_projection("perspective", plane="xy")
panner.set_automation(180, write=True, window=(0, 360))
```

俯视 `xy`、正视 `xz` 只更新可见轴。透视中的操作平面为通过主对象的 `xy`、`xz` 或 `yz`。多选后整组使用同一钳制位移。`position_previewed` 用于试听；宿主在 `position_requested` 时根据按下时的布局、版本和时间执行一次操作。应用后通过 `set_objects(..., operation_id=...)` 回填，拒绝时调用 `reject_edit`。未内置音频播放或空间混音。

### SpectrumAnalyzer 频谱与瀑布图

```python
from InstructionX_UIKit.components import SpectrumAnalyzer
from InstructionX_UIKit.media import SpectrumFormat

spectrum = SpectrumAnalyzer(history_rows=512)
spectrum.set_format(SpectrumFormat(1, 48000, 4096, "Hann", 1024, reference=1., corrected=True))
spectrum.set_axis(20, 20000, "log")
spectrum.set_mode("waterfall")
spectrum.push_bins(bins, version=1, serial=0, sample=0)
```

由宿主给出 N/2+1 个非负频谱值，`quantity` 为 `amplitude` 或 `power`。明确参考值和窗增益修正后才显示绝对 dBFS。按起始样本和步长 H 留出历史缺行。改变格式时递增版本，旧包不会恢复过期图像。历史和冻结各最多占用 64 MiB 的频谱值，`freeze(False)` 直接回到最新一行。后台结果通过排队信号交至 GUI 线程。

`set_probe(hz, row=0)` 和 `probe_changed` 使用频点中心与采集时间。横轴切换保留 Hz。对数轴单列直流。拖选或 `set_band(low, high, closed=False, request=True)` 发出非空的 `band_requested`，默认取左闭右开频带。`set_mode` 还支持 `spectrum` 和 `overlay`。

### LoudnessHistory 响度历史

以 `LoudnessSession(id, bus, start, method, momentary_window, short_window)` 初始化会话，单位为秒。通过 `append_metrics(LoudnessMetrics(...))` 提交带测量时刻和序号的完整快照。五项有效位依次对应 M、S、I、响度范围和最大真峰值，可单独使用 `None` 表示待测。可选 `coverage` 描述本次更新覆盖的半开时间窗，空元组代表断流。只有更高序号能修订相同时刻。历史曲线保留各列峰谷，综合值由测量服务独立提供。

`set_target` 只改变参考线。切换算法请更换会话 ID。调用 `set_probe(seconds)` 可固定对照读数，仍会更新整段结果。拖选或 `select_interval(a, b)` 触发 `interval_selected`，从源信号复测后以原请求和截止到 b 的选区快照调用 `set_interval_result`。确认重置后订阅 `reset_requested`，成功时 `set_session(new_session, operation_id=request.operation_id)`，失败时 `reject_reset` 保留原会话。

### ChannelMatrix 声道路由矩阵

`set_ports(RoutePorts(version, inputs, outputs, gain, allowed_pairs))` 的输入和输出分别按整数 ID 标识。权限传允许的 ID 对集合，或传映射并以空字符串表示允许、非空原因为禁用。未声明能力时只读。增益上下限与步长使用 `GainRange`。设备缺失时用 `offline_inputs`、`offline_outputs` 保留原名。

`set_routes({(input_id, output_id): gain_db}, revision)` 提供实际稀疏连接。缺项代表断开，0 dB 为直通。`edit_routes(pairs, db)` 仅修改草稿，`None` 表示暂时断开。整批通过才写入草稿。用 `changes()` 查看差异，`output_summary(id)` 报告同相相加上界。面板不做自动衰减或监听。

`apply_routes()` 发出一次 `routes_requested`，宿主确认后通过 `set_routes(..., operation_id=...)` 更新实际路由。拒绝用 `reject_routes(operation_id, reason, errors=...)`。端口重排只改变显示顺序，失效的草稿会进入 `conflicts()`，可通过 `reassign` 改接或 `revert` 还原。

### 输出快照与任务边界

`ExportProject` 固定项目 ID、修订、帧率、整段范围、原片引用、入出点、选择区间和语言。范围按半开项目帧计。每个 `ExportSource` 都有版本与影响区间。不同封装、设备、编码和字幕组合由宿主以 `ExportCapability` 声明。音频以角色、总线和有序声道 ID 定义。视频码率和音频码率单位均为 bit/s。

`ExportSpec` 是一份不可变导出快照。调用 `problems` 核对能力与原片状态。输出帧数取区间时长乘以目标帧率向上取整，`estimate_mb` 使用十进制 MB、忽略封装开销，缺少码率时返回空值。宿主仍需核对目录写权限、重名、原版本是否可取和服务状态。原片离线或只提供代理时不得静默替换。

`ExportQueue` 区分预检、等待回执和已分配任务。通过 `ExportJob` 回填真实阶段、进度和结果。仅以宿主终态为准，已完成任务不会被迟到的进度覆盖。失败后的重试沿用旧快照、重新预检并分配新 ID。队列默认最多显示 512 项，宿主完成归档后可 `forget` 已终结任务。
正在等待预检或任务编号的请求会保留一个名额。重试得到答复前不能归档原任务。
任务编号和操作编号应在宿主中唯一。组件在队列容量范围内保留最近拒绝的操作及已归档记录，
屏蔽迟到的回执。永久去重由宿主负责。面板的 `set_jobs` 返回实际接受的条目数，超出容量或已失效
的回执不会中断同一批其他任务。直接调用 `ExportQueue.put` 时容量不足仍抛出 `EditConflict("capacity")`。

### ExportPanel 导出设置与任务

面板只展示设备能力、预览、配置和任务。宿主负责原片、媒体服务和文件操作。

```python
from InstructionX_UIKit.components import ExportPanel

panel = ExportPanel()
panel.set_project(project)
panel.set_capabilities(capabilities, device=device_id, allow_overwrite=False)
panel.set_presets(presets)
panel.set_destination(directory, filename)
panel.preflight_requested.connect(check_snapshot)
panel.export_requested.connect(start_export)
panel.cancel_requested.connect(cancel_export)
panel.retry_requested.connect(retry_export)
panel.query_requested.connect(lookup_by_operation_id)
```

`set_range("sequence" | "marked" | "selection")` 选择项目范围。变更预设保留目标路径。预览请求仅覆盖可见画幅，按 `request.frame` 提供首帧或末帧，使用 `set_preview(request, image)` 回填。字幕策略为 `burn`、`embed`、`sidecar`、`off`。不同语言各自确认。

`submit("now" | "queue")` 先请求预检。收到宿主结论后调用 `set_preflight(request, writable=..., exists=..., available=..., services=...)`。面板只在校验通过后发出真正的请求。由宿主在任务中回填同一个 `operation_id`，通过 `set_jobs` 递增状态版本。超时只查询原请求。若服务拒绝，请调用 `reject_export` 或 `reject_cancel`。重试使用旧任务的原始快照，原项目不可用时应重新创建任务。

`browse_requested`、`relink_requested`、`timeline_requested`、`log_requested` 和 `locate_requested` 是供宿主连接的入口。缺少编码能力或原片时不能生成任务。完成态、路径、重试和取消均由宿主报告。Demo 使用标明模拟状态的队列，不生成媒体文件。

#### 嵌入式媒体控件

`MediaBin(compact=True)` 使用单列素材卡片，隐藏管理工具。可通过 `set_compact(False)` 恢复分箱、搜索、源范围和导入工具。两种显示方式共享选择和源范围。`MediaTransport(inline=True)` 将时间码、定位条、上帧、播放、下帧和总时长排列在一行，适合检视器下方的控制区。播放能力和时钟仍由宿主提供。
