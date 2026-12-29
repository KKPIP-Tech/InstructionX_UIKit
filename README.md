# <a name="readme-top"></a>![InstructionX UIKit](docs/assets/instructionx-uikit.svg)

<p align="center">
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/dynamic/regex?url=https://raw.githubusercontent.com/KKPIP-Tech/InstructionX_UIKit/dev/InstructionX_UIKit/__init__.py&amp;search=__version__%20%3D%20%22%28%5Cw%2B%29-%28v%5B0-9.%5D%2B%29&amp;replace=%241%20%242&amp;label=version" alt="InstructionX UIKit alpha v1.0.5"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/python/required-version-toml?tomlFilePath=https://raw.githubusercontent.com/KKPIP-Tech/InstructionX_UIKit/dev/pyproject.toml&amp;logo=python" alt="Python 3.14+"></a>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/dynamic/regex?url=https://raw.githubusercontent.com/KKPIP-Tech/InstructionX_UIKit/dev/requirements.txt&amp;search=PySide6%3D%3D%28%5B0-9.%5D%2B%29&amp;replace=%241&amp;label=PySide6&amp;logo=qt" alt="PySide6 6.12.0"></a>
  <a href="#快速上手"><img src="https://img.shields.io/static/v1?label=platform&amp;message=Windows%20%7C%20macOS%20%7C%20Linux" alt="Windows, macOS, Linux"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/KKPIP-Tech/InstructionX_UIKit" alt="GPL-3.0-only"></a>
</p>

<p align="center">
  <strong>简体中文</strong> · <a href="README.en.md">English</a>
</p>

**InstructionX UIKit** 是面向 Windows、macOS 和 Linux 的 PySide6 桌面组件库。你可以给已有的 Qt 窗口加一个按钮，也可以搭建带停靠面板、实时图表和节点编辑器的工作台。组件处理显示和交互，应用提供数据、设置文案并执行业务逻辑。

`InstructionX_UIKit.components` 导出 **215 个 QWidget 组件**。项目还提供 **13 个响应式布局预设**、**52 个动画预设**和独立的医疗可视化模块。随附的交互式开发手册支持试用组件、查阅接口和复制完整的 Python 脚本。

<p align="center">
  <a href="#快速上手">快速上手</a> · <a href="#第一个组件">第一个组件</a> · <a href="#界面预览">界面预览</a> · <a href="#开发指南">开发指南</a> · <a href="#实验功能">实验功能</a> · <a href="#demo-示例数据">Demo 数据</a> · <a href="#测试与验证">测试与验证</a>
</p>

## 快速上手

使用 **Python 3.14+** 和 **PySide6 6.12.0**。安装 Git 和 uv 后，从 `dev` 分支启动开发手册。首次运行时，uv 会按 [uv.lock](uv.lock) 安装依赖。手册可以在没有外部示例数据时启动。

```bash
git clone -b dev https://github.com/KKPIP-Tech/InstructionX_UIKit.git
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

手册有 **18 个分类**、**294 个主条目**。可以按类名、方法名或信号名搜索，也可以打开[高级组件](docs/USAGE.md#高级组件)，按用途浏览图表、蓝图、编辑器、复合输入和任务工具。

1. 选择「快速开始 → 运行示例」，点击「保存」，观察按钮进入加载状态并恢复。
2. 按 <kbd>Ctrl</kbd> + <kbd>K</kbd>，macOS 上用 <kbd>⌘</kbd> + <kbd>K</kbd>。输入 `AttachmentComposer.set_tool_widget` 后按回车，查看如何替换工具栏控件。
3. 搜索 `CheckDraw`，调整动画时长，切到「完整脚本」并复制更新后的 Python 代码。在搜索框内按 <kbd>Esc</kbd> 可清空筛选。

[导航与快捷键](docs/USAGE.md#21-使用开发手册) · [近期新增组件](docs/USAGE.md#本轮新增界面类) · [下载示例数据，复现截图](#demo-示例数据)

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
button.setMinimumWidth(280)
button.show()
app.exec()
```

按住按钮或空格键一秒即可切换主题，提前松手会取消。按钮复位后，再按住一秒就能切回来。

`HoldToButton` 负责显示进度、发出 `confirmed` 信号。应用决定确认后执行什么操作。你可以修改三个阶段的文案，用 `duration` 设置毫秒数，或传入 `color="success"` 等主题色。[按钮接口与示例](docs/USAGE.md#41-输入与按钮)

## 界面预览

以下截图来自 Windows 下运行的开发手册，使用 PySide6 6.12.0 和 150% 显示缩放。点击图片可查看原图。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/overview_dark.png">
  <img src="docs/screenshots/overview_light.png" width="100%" alt="开发手册首页，左侧可搜索分类，中间是入门示例，右侧是页内目录">
</picture>

<p align="center">
  <a href="docs/screenshots/overview_light.png">亮色首页</a> ·
  <a href="docs/screenshots/overview_dark.png">暗色首页</a>
</p>

### 实验功能实拍

| 主飞行显示 · `B02` | 船用导航雷达 · `R02` |
| --- | --- |
| [![主飞行显示中的姿态、速度、高度和航向](docs/screenshots/primary_light.png)](docs/screenshots/primary_light.png) | [![船用雷达的目标、回波和量测线](docs/screenshots/radar_dark.png)](docs/screenshots/radar_dark.png) |
| **鲨鱼全身 CT · `VolumeView`** | **225 件藏品展墙 · `SpatialView`** |
| [![529 层鲨鱼全身 CT 体绘制、方向方片和裁剪控件](docs/screenshots/medical_volume_dark.png)](docs/screenshots/medical_volume_dark.png) | [![高斯外观工作台中单击查看全部后的 225 件藏品](docs/screenshots/gallery_dark.png)](docs/screenshots/gallery_dark.png) |

还可以查看[仪表分类页的实时联动](docs/screenshots/flight_dark.png)和[同一套鲨鱼 CT 的多平面重建](docs/screenshots/medical_mpr_light.png)。仪表可直接离线运行。下排截图使用公开的 CC0 样本，见[下载与复现步骤](#demo-示例数据)和[样本来源](THIRD-PARTY.md#demo-screenshots)。

### 常用组件与开发工具

| 试用按钮的尺寸和状态 | 查找工具栏替换方法 |
| --- | --- |
| [![按钮变体、图标、尺寸与 Python 用法](docs/screenshots/button_light.png)](docs/screenshots/button_light.png) | [![从搜索结果打开附件工具栏控件替换方法](docs/screenshots/api_dark.png)](docs/screenshots/api_dark.png) |
| **按用途浏览高级组件** | **修改组件文案** |
| [![高级组件分类中的 SpatialView、图表、蓝图与编辑器](docs/screenshots/advanced_light.png)](docs/screenshots/advanced_light.png) | [![界面文案与国际化示例中的文本框、字数提示和空态](docs/screenshots/i18n_dark.png)](docs/screenshots/i18n_dark.png) |
| **预览响应式仪表盘** | **查看调用链中的失败步骤** |
| [![带宽度选择器、指标和趋势图的仪表盘](docs/screenshots/layout_dashboard_light.png)](docs/screenshots/layout_dashboard_light.png) | [![瀑布图中的嵌套调用、耗时与错误标记](docs/screenshots/trace_waterfall_dark.png)](docs/screenshots/trace_waterfall_dark.png) |

<details>
<summary>展开查看长按确认、动画、图表、蓝图和代码编辑器</summary>

| 定制长按操作 | 调整对勾绘制时长 |
| --- | --- |
| [![同一组件用于发布和删除，按钮颜色和文案均可调整](docs/screenshots/hold_to_button_light.png)](docs/screenshots/hold_to_button_light.png) | [![CheckDraw 预览、时长滑块和示例代码](docs/screenshots/anim_painted_light.png)](docs/screenshots/anim_painted_light.png) |
| **调整折线端点、平滑与阈值颜色** | **旋转曲面与切换投影** |
| [![折线图的起止点、分段着色和图下特性栏](docs/screenshots/chart_atlas_light.png)](docs/screenshots/chart_atlas_light.png) | [![三维曲面的暗色预览、视角导航器与播放控件](docs/screenshots/chart_surface_dark.png)](docs/screenshots/chart_surface_dark.png) |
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
- **[图表](docs/CHARTS.md)** · 从 12 类、120 项示例中选一张图，直接在图下调节特性，查看数据并复制当前设置的 Python 脚本。试试折线的首尾标记、500 万点曲线或 16 图同屏。原有 27 项「参数示例」与 5 个工作台也可从左侧进入。[快速上手](docs/USAGE.md#71-快速上手) · [实时数据](docs/USAGE.md#83-实时数据接入) · [English](docs/CHARTS.en.md)
- **[节点图](docs/USAGE.md#91-核心概念)** · 在 `BlueprintCanvas` 上连接带类型的引脚，再[序列化节点图](docs/USAGE.md#98-序列化)。
- **[代码编辑](docs/USAGE.md#104-查找替换)** · 接入查找替换和[诊断](docs/USAGE.md#105-诊断断点与折叠)，或在 Markdown 编辑器旁显示[实时预览](docs/USAGE.md#1010-markdowneditor-源码与预览)。

### 实验功能

在手册里搜索 `EXP`，可找到三个实验分类和「高级组件 → 图形与节点」下的空间视图。

| 手册入口 | 可以先试什么 | 示例数据 |
| --- | --- | --- |
| [媒体组件（EXP）](docs/MEDIA.md) · 18 个控件和 1 个组合示例 | 打开[媒体组合工作台](docs/MEDIA.md#拿一段镜头试试)，调整灯塔蒙版、切分镜头、移动原声并校对字幕。也可以单独试用调色、示波器和空间声场。 | Demo 生成代理帧、声音分析数据和示例工程，无需下载。输出队列只演示操作和回执。 |
| [飞行与航行仪表（EXP）](docs/USAGE.md#44-飞行与航行仪表) · 126 个条目 | 搜索 `B01`、`B02`，暂停模拟并对照六联表与主飞行显示。用 `B03` 复现定位断流，用 `R03`、`R04` 试用雷达目标与量测工具。 | Demo 生成实时信号，地图使用[旧金山湾局部公开数据](THIRD-PARTY.md#6-demo-地理数据)。 |
| [医疗数据可视化与HIS系统（EXP）](docs/USAGE.md#medical-demo) · 39 个组件和 1 个数据来源页 | 搜索 `PTB-XL` 切换心电导联和时间段，或打开 `VolumeView` 旋转查看鲨鱼全身 CT。 | 按[下载指南](#demo-示例数据)将所选[医疗样本](THIRD-PARTY.md#medical-data)放入 `data/medical/` 的对应子目录。 |
| [SpatialView 空间视图（EXP）](docs/SpatialView.md) · 高级组件 | 逐站回放点云扫描，查看机器人关节与传感器，或在三维高斯展墙中选择「查看全部」。 | 按[下载指南](#demo-示例数据)将[空间样本](THIRD-PARTY.md#spatial-demo)放入 `data/spatial/`。 |

实验示例仅用于界面开发与演示。实际应用自行提供图源、测量值、参考区间和告警规则。

### 集成到应用

将 [`InstructionX_UIKit/`](InstructionX_UIKit/) 的上级目录加入 Python 模块搜索路径。在已有项目中，复用现有的 `QApplication` 和事件循环，创建控件前调用一次 `ThemeManager.instance().apply(app)`。

组件库只提供可复用的组件和接口。应用传入数据并处理信号。例如用户拖入文件时，`AttachmentComposer` 发出 `files_received`，应用负责校验路径、生成预览和上传。示例所需数据由 [`demo/`](demo/) 接入，示例业务流程也由它处理。

常规控件使用 Qt Widgets、QSS 和 QPainter。图表和蓝图在真实窗口中默认使用 `QCanvasPainterWidget` 和 QRhi，由 Qt 选择平台图形接口。WebEngine 仅用于 Markdown 中的 Mermaid 图表。

[设计令牌](docs/Design.md) · [组件设计规范](docs/COMPONENT-DESIGN-CONTRACT.md) · [API 弃用与迁移](docs/DEPRECATION.md) · [变更记录](CHANGELOG.md)

## Demo 示例数据

**[完整下载与存放指南](docs/DEMO-DATA.md)** · [English](docs/DEMO-DATA.en.md)

在 `main.py` 旁新建 `data/`，按需创建下表中的目录。点击文件名下载，浏览器直接显示文本时使用「链接另存为」。在仓库根目录运行 `uv run --locked main.py`，按最后一列操作即可复现对应页面。

| 想看什么 | 下载文件 | 保存目录 | 在手册中打开 |
| --- | --- | --- | --- |
| 十二导联心电 · 121 KB | [00001_hr.hea](https://physionet.org/files/ptb-xl/1.0.3/records500/00000/00001_hr.hea) 和 [00001_hr.dat](https://physionet.org/files/ptb-xl/1.0.3/records500/00000/00001_hr.dat)，两份都要 | `data/medical/ptb-xl/1.0.3/` | `PTB-XL` →「重新读取」 |
| 鲨鱼 CT · 143 MB | [RMNH.PISC.34025 Halaelurus boesemani.zip](https://ndownloader.figshare.com/files/7350949)，保留原 ZIP | `data/medical/shark/v1/` | `VolumeView` 或 `MprView` →「鲨鱼全身 CT」→「读取示例」 |
| 博物馆展墙 · 501 MB | 先试 [22860.ply](https://huggingface.co/datasets/cfahlgren1/met-splats-ply/resolve/20715946bd3db099180d3acf2a56513e64c22f8e/splats32k/22860.ply) 和 [200.ply](https://huggingface.co/datasets/cfahlgren1/met-splats-ply/resolve/20715946bd3db099180d3acf2a56513e64c22f8e/splats32k/200.ply)，或按指南批量下载[截图中的 225 件](docs/samples/spatial-gallery-225.txt) | `data/spatial/splats32k/` | `SpatialView` →「高斯外观」→「重新读取」→「展墙」→「查看全部」 |

完整指南另列出点云、机器人、脑电、磁共振、口腔和 HIS 等示例的文件、解压方式和核对步骤。飞行与航行仪表无需另行下载。Git 忽略 `data/`，Demo 和测试不会自动下载样本。

## 测试与验证

**先选择测试分支。** 源码分支提供组件库、Demo 和文档。独立测试脚本只保存在对应测试分支的 `tests/` 目录中。

| 用途 | 源码分支 | 测试分支 |
| --- | --- | --- |
| 使用已合入的功能、日常维护 | [`dev`](https://github.com/KKPIP-Tech/InstructionX_UIKit/tree/dev) | [`test`](https://github.com/KKPIP-Tech/InstructionX_UIKit/tree/test/tests) |
| 开发与验证较大改动 | [`uniform_style`](https://github.com/KKPIP-Tech/InstructionX_UIKit/tree/uniform_style) | [`uniform_test`](https://github.com/KKPIP-Tech/InstructionX_UIKit/tree/uniform_test/tests) |

### 本地运行

如果按「快速上手」克隆了仓库，在仓库根目录切换到 `test` 即可运行全量离屏测试。每个脚本在独立进程中执行，默认按可用的逻辑 CPU 核心数并行。日志开头的「调度」一行会显示实际并行数。

**Windows · PowerShell**

```powershell
git switch test
uv run --locked python tools/run_test_wall.py --platform offscreen --font-dir "$env:WINDIR\Fonts"
```

**Linux · Bash**

在 Ubuntu 上安装 [CI 列出的 Qt 运行库、字体和 Xvfb](.github/workflows/test-matrix.yml) 后执行。部分脚本会创建原生窗口，需要可用的显示服务。

```bash
git switch test
xvfb-run -a -s "-screen 0 1920x1080x24 -nolisten tcp" \
  uv run --locked python tools/run_test_wall.py \
  --platform offscreen --font-dir /usr/share/fonts/truetype/dejavu
```

| 调试目标 | 用法 |
| --- | --- |
| 只跑 Markdown 相关脚本 | 在命令末尾加 `--pattern "test_markdown_*.py"` |
| 限制为最多 4 路并行并输出 JSON 报告 | 加 `--jobs 4 --json` |
| 在第一个失败处停止 | 加 `--fail-fast`，此时按顺序串行执行 |
| 单独验证主题和设计令牌 | 直接运行 `uv run --locked python tests/test_core.py`，无需 pytest |

医疗和空间测试可使用已就位的本地样本，缺少样本时仍能离线运行。[更多测试选项](docs/USAGE.md#87-独立测试墙与-ci)

### GitHub Actions

[UIKit test matrix](https://github.com/KKPIP-Tech/InstructionX_UIKit/actions/workflows/test-matrix.yml) 仅手动触发。运行时选择 `test` 或 `uniform_test`。工作流按 `uv.lock` 安装依赖，核对 PySide6 与 Qt 版本，在 Ubuntu 上执行静态检查，并在 Windows 和 Ubuntu 上分别运行测试。

[Actions #49](https://github.com/KKPIP-Tech/InstructionX_UIKit/actions/runs/52014680491)（2026-12-26，[`test@c158a05c`](https://github.com/KKPIP-Tech/InstructionX_UIKit/commit/c158a05cd59bd9031773db1a019031ca906be948)）在两个平台上均以 4 路并行完成 **584 项检查**。每个平台 **555 项通过、29 项因离屏环境跳过、0 项失败**。本次共有 583 个脚本，其中逐页像素对照按亮暗主题分成两项，每项覆盖 275 个手册页面。

**实机验证** · [Windows 混合缩放记录](docs/superpowers/reports/2026-12-21-mixed-dpi.md)、[手册实测](docs/superpowers/reports/2026-12-21-manual.md)和 [SpatialView 实显报告](docs/superpowers/reports/2026-12-26-spatial-delivery.md)分别列出测试设备与覆盖范围。macOS 和 Wayland 实体显示器之间的混合缩放仍待验证，组件库整体的[真实 4K 性能验收](docs/USAGE.md#86-rhi缩放与真实验收)尚未通过。

## 参与贡献

遇到问题时，请在 [Issues](https://github.com/KKPIP-Tech/InstructionX_UIKit/issues) 中提供最小复现、预期和实际结果，并附上操作系统、屏幕缩放、Python 和 PySide6 版本。涉及绘制时，请注明亮暗主题并附上截图。

开发较大改动时，先在 `uniform_style` 提交组件、手册或文档，再在同一仓库合入 `uniform_test`。测试脚本只提交到测试分支。以修改 README 为例，最后一条命令会检查双语文档的相对链接，并运行两个版本的首个组件示例。

```bash
git switch uniform_test
git merge --no-ff uniform_style
uv run --locked python tests/test_readme.py
```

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
