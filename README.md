# <a name="readme-top"></a>![InstructionX UIKit](docs/assets/instructionx-uikit.svg)

<p align="center">
  <strong>简体中文</strong> · <a href="README.en.md">English</a>
  &nbsp; / &nbsp;
  <a href="CHANGELOG.md">alpha v1.0.5</a>
</p>

**InstructionX UIKit** 是面向 Windows、macOS 和 Linux 的 PySide6 桌面组件库。你可以在已有的 Qt 窗口里加一个按钮，也可以搭建带停靠面板、实时图表和节点编辑器的工作台。

组件库提供 **197 个 QWidget 组件**、**13 个响应式布局预设**、**52 个动画预设**。随附的开发手册支持试用组件、查阅接口和复制完整的 Python 脚本。

<p align="center">
  <a href="#快速上手">快速上手</a> · <a href="#第一个组件">第一个组件</a> · <a href="#界面预览">界面预览</a> · <a href="#开发指南">开发指南</a>
</p>

## 快速上手

使用 **Python 3.14+** 和 **PySide6 6.12.0**。安装 Git 和 uv 后，运行以下命令打开交互式开发手册。本文演示的预览版位于 `uniform_style` 分支。

```bash
git clone -b uniform_style https://github.com/KKPIP-Tech/InstructionX_UIKit.git
cd InstructionX_UIKit
uv run --locked main.py
```

<details>
<summary>用 pip 安装或复用现有环境</summary>

CI 使用 `uv.lock` 锁定依赖。要复现相同环境，请用上面的 `uv run --locked`。`requirements.txt` 同样固定了 PySide6 和 Addons 的版本，其他依赖按兼容范围安装。请先激活 Python 3.14+ 虚拟环境。

```bash
python -m pip install -r requirements.txt
python main.py
```

已有同步好的 uv 环境时，运行 `uv run --no-sync main.py` 即可跳过重复同步。

</details>

手册有 **17 个分类**、**275 个主条目**。搜索 `EXP` 可查看两个实验性分类和高级组件中的 [SpatialView 空间视图（EXP）](docs/SpatialView.md)。可以按类名、方法名或信号名检索。打开[高级组件](docs/USAGE.md#高级组件)可按用途浏览图表、蓝图、编辑器、复合输入和任务工具。

1. 选择「快速开始 → 运行示例」，点击「保存」，观察按钮进入加载状态并恢复。
2. 按 <kbd>Ctrl</kbd> + <kbd>K</kbd>，macOS 上用 <kbd>⌘</kbd> + <kbd>K</kbd>。输入 `AttachmentComposer.set_tool_widget` 后按回车，查看如何替换工具栏控件。
3. 搜索 `CheckDraw`，调整动画时长，切到「完整脚本」并复制更新后的 Python 代码。在搜索框内按 <kbd>Esc</kbd> 可清空筛选。

[导航与快捷键](docs/USAGE.md#21-使用开发手册) · [近期新增组件](docs/USAGE.md#本轮新增界面类)

## 第一个组件

<p align="center">
  <a href="docs/screenshots/switch_zh_idle.png"><img width="30%" src="docs/screenshots/switch_zh_idle.png" alt="等待长按切换主题"></a>
  <a href="docs/screenshots/switch_zh_holding.png"><img width="30%" src="docs/screenshots/switch_zh_holding.png" alt="按住进度达到 55%"></a>
  <a href="docs/screenshots/switch_zh_done.png"><img width="30%" src="docs/screenshots/switch_zh_done.png" alt="确认后切到暗色主题"></a>
</p>

把代码保存为仓库根目录下的 `first_widget.py`，然后运行 `uv run --locked first_widget.py`。如果已激活装好依赖的虚拟环境，也可以运行 `python first_widget.py`。

```python
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.components import HoldToButton

app = QApplication([])
theme = ThemeManager.instance()
theme.apply(app)

button = HoldToButton(
    "按住切换主题",
    title="外观设置",
    holding_text="继续按住 · {percent}%",
    done_text="主题已切换",
    duration=1000,
)
button.confirmed.connect(theme.toggle)
button.show()
app.exec()
```

按住按钮或空格键一秒即可切换主题，提前松手会取消。按钮复位后，再按住一秒就能切回来。

`HoldToButton` 负责显示进度、发出 `confirmed` 信号。应用决定确认后执行什么操作。你可以修改三个阶段的文案，用 `duration` 设置毫秒数，或传入 `color="success"` 等主题色。[按钮接口与示例](docs/USAGE.md#41-输入与按钮)

## 界面预览

下图均来自开发手册的实际窗口。选择图片可查看原始分辨率。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/overview_dark.png">
  <img src="docs/screenshots/overview_light.png" width="100%" alt="开发手册首页，左侧可搜索分类，中间是入门示例，右侧是页内目录">
</picture>

<p align="center">
  <a href="docs/screenshots/overview_light.png">亮色首页</a> ·
  <a href="docs/screenshots/overview_dark.png">暗色首页</a>
</p>

| 试用按钮的尺寸和状态 | 查找工具栏替换方法 |
| --- | --- |
| [![按钮变体、图标、尺寸与 Python 用法](docs/screenshots/button_light.png)](docs/screenshots/button_light.png) | [![从搜索结果打开附件工具栏控件替换方法](docs/screenshots/api_dark.png)](docs/screenshots/api_dark.png) |
| **按用途浏览高级组件** | **修改组件文案** |
| [![图形与节点、编辑器、复合输入和任务工具](docs/screenshots/advanced_light.png)](docs/screenshots/advanced_light.png) | [![修改空态提示和字数模板，保留已输入的内容](docs/screenshots/i18n_dark.png)](docs/screenshots/i18n_dark.png) |
| **预览响应式仪表盘** | **定位一次调用中的失败步骤** |
| [![带宽度选择器、指标和趋势图的仪表盘](docs/screenshots/layout_dashboard_light.png)](docs/screenshots/layout_dashboard_light.png) | [![瀑布图中的嵌套调用、耗时与错误标记](docs/screenshots/trace_waterfall_dark.png)](docs/screenshots/trace_waterfall_dark.png) |

<details>
<summary>展开查看长按确认、动画、图表、蓝图和代码编辑器</summary>

| 定制长按操作 | 调整对勾绘制时长 |
| --- | --- |
| [![同一组件用于发布和删除，按钮颜色和文案均可调整](docs/screenshots/hold_to_button_light.png)](docs/screenshots/hold_to_button_light.png) | [![CheckDraw 预览、时长滑块和示例代码](docs/screenshots/anim_painted_light.png)](docs/screenshots/anim_painted_light.png) |
| **配置折线图** | **在暗色主题下检查同一组数据** |
| [![折线图参数与实时更新的 Python 代码](docs/screenshots/charts_light.png)](docs/screenshots/charts_light.png) | [![暗色主题下的折线图和对应代码](docs/screenshots/charts_dark.png)](docs/screenshots/charts_dark.png) |
| **连接节点与引脚** | **编辑代码与查看诊断** |
| [![蓝图画布、节点连线和属性面板](docs/screenshots/blueprint_light.png)](docs/screenshots/blueprint_light.png) | [![代码编辑器的行号、语法高亮和小地图](docs/screenshots/code_editor_light.png)](docs/screenshots/code_editor_light.png) |

</details>

## 开发指南

按任务进入[使用手册](docs/USAGE.md)中的示例，也可以在桌面手册里搜索对应的类名或方法名。

### 窗口与交互

- **[主题](docs/USAGE.md#3-主题系统)** · 为已有窗口设置外观，浏览 1,671 个 [Iconoir 图标](docs/USAGE.md#35-图标iconoir)，试用 `QDial` 等 33 个 Qt 原生控件。
- **[自定义文案](docs/USAGE.md#36-国际化与界面文案)** · 用 `set_translations` 单独修改组件的按钮、占位符和动态提示。手册中搜索 `i18n` 可预览修改效果。
- **[响应式布局](docs/USAGE.md#5-布局用法)** · 在 768 和 390 逻辑像素下预览仪表盘，用 [WorkspaceLayout](docs/USAGE.md#51-workspacelayout-布局模型) 保存标签分组和停靠位置。
- **[动效](docs/USAGE.md#6-动画用法)** · 从 28 个属性动画和 24 个自绘动画中选择预设。可以先试 `fade_in` 和 `CheckDraw`。

### 数据与编辑器

- **[表格与任务](docs/USAGE.md#4-组件用法)** · 给 `DataGrid` 接入模型，用 `TraceWaterfall.append_spans` 追加调用记录，用 `DotFlow.set_progress` 更新步骤进度。
- **[飞行与航行仪表（EXP）](docs/USAGE.md#44-飞行与航行仪表)** · 打开分类首页，切换飞行、航行、雷达和声呐实时预览。搜索 `B01` 或 `B02`，暂停并切换六联表与主飞行显示，对照同一时刻的读数。选择「完整脚本」可复制含实时模拟的独立程序。搜索 `B03` 复现定位断流。搜索 `R03`、`R04` 可在船用雷达上试用目标层与量测工具。示例离线运行，地理图形仅取自[公开的旧金山湾局部数据](THIRD-PARTY.md#6-demo-地理数据)。实际图源和业务数据由应用提供。
- **[医疗数据可视化与HIS系统（EXP）](docs/USAGE.md#medical-demo)** · 搜索「鲨鱼」查看全身 CT，或搜索 `PTB-XL` 切换心电导联和时间段。按手册下载原始文件后可离线预览。仓库不附带医疗数据。
- **[图表](docs/USAGE.md#71-快速上手)** · 27 个示例覆盖 21 种系列。用 `set_option` 配置图表，再用 [`chart.stream()`](docs/USAGE.md#83-实时数据接入) 接入实时数据。
- **[节点图](docs/USAGE.md#91-核心概念)** · 在 `BlueprintCanvas` 上连接带类型的引脚，再[序列化节点图](docs/USAGE.md#98-序列化)。
- **[代码编辑](docs/USAGE.md#104-查找替换)** · 接入查找替换和[诊断](docs/USAGE.md#105-诊断断点与折叠)，或在 Markdown 编辑器旁显示[实时预览](docs/USAGE.md#1010-markdowneditor-源码与预览)。

### 集成到应用

将 [`InstructionX_UIKit/`](InstructionX_UIKit/) 的上级目录加入 Python 模块搜索路径。在已有项目中，复用现有的 `QApplication` 和事件循环，创建控件前调用一次 `ThemeManager.instance().apply(app)`。

组件库只提供可复用的组件和接口。应用传入数据并处理信号。例如用户拖入文件时，`AttachmentComposer` 发出 `files_received`，应用负责校验路径、生成预览和上传。示例所需数据由 [`demo/`](demo/) 接入，示例业务流程也由它处理。

常规控件使用 Qt Widgets、QSS 和 QPainter。图表和蓝图在真实窗口中默认使用 `QCanvasPainterWidget` 和 QRhi，由 Qt 选择平台图形接口。WebEngine 仅用于 Markdown 中的 Mermaid 图表。

**预览版验证范围** · [Windows 混合缩放记录](docs/superpowers/reports/2026-12-21-mixed-dpi.md)和[手册实测](docs/superpowers/reports/2026-12-21-manual.md)列出了已检查的场景。macOS 和 Wayland 实体显示器之间的混合缩放仍待验证，[真实 4K 性能验收](docs/USAGE.md#86-rhi缩放与真实验收)尚未通过。

[设计令牌](docs/Design.md) · [组件设计规范](docs/COMPONENT-DESIGN-CONTRACT.md) · [API 弃用与迁移](docs/DEPRECATION.md) · [变更记录](CHANGELOG.md)

## 参与贡献

[![uniform_test 分支的自动化测试](https://github.com/KKPIP-Tech/InstructionX_UIKit/actions/workflows/test-matrix.yml/badge.svg?branch=uniform_test)](https://github.com/KKPIP-Tech/InstructionX_UIKit/actions/workflows/test-matrix.yml?query=branch%3Auniform_test)

遇到问题时，请在 [Issues](https://github.com/KKPIP-Tech/InstructionX_UIKit/issues) 中提供最小复现、预期和实际结果，并附上操作系统、屏幕缩放、Python 和 PySide6 版本。涉及绘制时，请注明亮暗主题并附上截图。

源码、手册和文档在 `uniform_style` 上维护，测试脚本单独放在 [`uniform_test`](https://github.com/KKPIP-Tech/InstructionX_UIKit/tree/uniform_test/tests)。提交源码后，在同一仓库根目录切换到测试分支，合并改动并运行独立测试脚本。

```bash
git switch uniform_test
git merge --no-ff uniform_style
uv run --locked tests/test_core.py
```

使用 pip 环境时可直接执行 `python tests/test_core.py`。测试脚本独立运行，无需 pytest。运行完整套件、配置离屏字体或排查超时时，请参阅[测试与 CI](docs/USAGE.md#87-独立测试墙与-ci)。

## 许可证

InstructionX UIKit 源码按 [GNU GPL v3.0](LICENSE)（`GPL-3.0-only`）发布。第三方代码、字体、图标及可选示例数据的来源与许可见 [THIRD-PARTY.md](THIRD-PARTY.md)。

## 致谢与第三方

**SpatialView 空间视图（EXP）** 示例使用了以下公开资源，感谢数据作者和发布机构。

| 示例 | 数据与模型来源 | 许可 |
|---|---|---|
| 点云与实测位姿 | `stairs` 楼梯扫描序列来自 [ETH Zurich 点云配准数据集](https://www.research-collection.ethz.ch/items/100a8c95-7d38-4e80-a3ce-0e211153a22b)，作者为 François Pomerleau、Ming Liu、Francis Colas 和 Roland Y. Siegwart | CC BY 4.0 |
| 数字孪生 | ROBOTIS 的 [TurtleBot3 Description](https://github.com/ROBOTIS-GIT/turtlebot3/blob/main/turtlebot3_description/package.xml) 提供 Burger 和 Waffle Pi 的机器人描述与三维网格 | Apache 2.0 |
| 三维高斯展墙 | cfahlgren1 发布的 [The Met in 3D](https://huggingface.co/datasets/cfahlgren1/met-splats-ply/blob/main/README.md) 使用[大都会艺术博物馆开放获取计划](https://www.metmuseum.org/hubs/open-access)的藏品照片，每件模型由单张照片重建 | CC0 1.0 |

这些文件由 Demo 按需从本地读取，仓库和 UIKit 安装包均不附带。查阅[下载链接、版本与使用说明](THIRD-PARTY.md#spatial-demo)。

心电示例引用 PhysioNet 的 PTB-XL v1.0.3，影像示例引用 Figshare 的鲨鱼全身 CT 和 ImSURE 各向异性体模。口扫与牙位示例使用 Zenodo 的上下颌原始 STL 和 DenPAR 单片牙位表。多回波影像可选 OpenNeuro ds007418 v1.0.5 的 0.5 mm 四回波扫描与 ds006926 v1.0.0 的静息态时间序列。轴位视频来自 Edlow 等在 Dryad 发布的 7 T 离体脑研究。HIS 预览使用 PhysioNet 公开的 MIMIC-IV Demo 2.2。见[原始论文、数据版本及 CC0、CC BY 4.0 和 ODbL 1.0 许可](THIRD-PARTY.md#medical-data)。

**本软件使用了 MiSans 字体。** 默认界面字体 [MiSans Global](https://hyperos.mi.com/font/zh/) 由小米联合蒙纳、汉仪制作，采用[小米独立许可](https://hyperos.mi.com/font/zh/download/)。打包时请保留 `InstructionX_UIKit/resources/uikit.rcc`，并在应用的第三方声明中展示 `InstructionX_UIKit.MISANS_NOTICE`。详见[字体使用说明](THIRD-PARTY.md#5-misans-global-字体)。

感谢 Luca Burgio 与 [Iconoir](https://github.com/iconoir-icons/iconoir) 社区提供图标，也感谢 Qt for Python、qrcode、Pillow、Matplotlib、NumPy 和 Mermaid 的贡献者。

---

[返回顶部](#readme-top) · [English](README.en.md)
