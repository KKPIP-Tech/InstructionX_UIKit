# <a name="readme-top"></a>![InstructionX UIKit](docs/assets/instructionx-uikit.svg)

<p align="center">
  <a href="README.md">简体中文</a> · <strong>English</strong>
  &nbsp; / &nbsp;
  <a href="CHANGELOG.md">alpha v1.0.5</a>
</p>

**InstructionX UIKit** is a PySide6 toolkit for building desktop apps on Windows, macOS and Linux. Add a single control to an existing Qt window or build a workspace with dockable panels, live charts and a node editor.

Explore **197 QWidget components**, **13 responsive layouts** and **52 animation presets**. The interactive guide lets you try examples, look up APIs and copy complete Python scripts.

<p align="center">
  <a href="#quick-start">Start</a> · <a href="#first-widget">Example</a> · <a href="#gallery">Gallery</a> · <a href="#guides">Guides</a>
</p>

## Quick start

Use **Python 3.14+** and **PySide6 6.12.0**. With Git and uv installed, run the following commands to open the interactive guide. The `uniform_style` branch contains the preview shown here.

```bash
git clone -b uniform_style https://github.com/KKPIP-Tech/InstructionX_UIKit.git
cd InstructionX_UIKit
uv run --locked main.py
```

<details>
<summary>Using pip or an existing environment</summary>

CI uses the versions in `uv.lock`. Use `uv run --locked` above to reproduce that environment. The pip commands below use `requirements.txt`, which pins PySide6 and Addons to the same release and allows compatible versions of the other dependencies. Activate a Python 3.14+ virtual environment first.

```bash
python -m pip install -r requirements.txt
python main.py
```

If uv has already synced this environment, `uv run --no-sync main.py` starts the guide without syncing again.

</details>

The guide covers **275 topics in 17 categories**. Search for `EXP` to find the two experimental categories and [SpatialView (EXP)](docs/SpatialView.en.md) under Advanced Components. The interface is in Chinese, and search accepts English class, method and signal names. Search for `advanced` to browse [advanced components](docs/USAGE.md#高级组件), including charts, node graphs, editors, composite inputs and task tools.

1. Select **快速开始** (Quick start), then **运行示例** (Run example). Click **保存** (Save) to see the button enter and leave its loading state.
2. Press <kbd>Ctrl</kbd> + <kbd>K</kbd> or <kbd>⌘</kbd> + <kbd>K</kbd> on macOS. Search for `AttachmentComposer.set_tool_widget` and press Enter to see how to replace a toolbar control.
3. Search for `CheckDraw`, change the duration and switch to **完整脚本** (Full script). Copy the updated Python code. Press <kbd>Esc</kbd> in the search field to clear the filter.

[Navigation and shortcuts](docs/USAGE.md#21-使用开发手册) · [Recently added components](docs/USAGE.md#本轮新增界面类)

## First widget

<p align="center">
  <a href="docs/screenshots/switch_en_idle.png"><img width="30%" src="docs/screenshots/switch_en_idle.png" alt="Ready to switch themes"></a>
  <a href="docs/screenshots/switch_en_holding.png"><img width="30%" src="docs/screenshots/switch_en_holding.png" alt="Hold progress at 55%"></a>
  <a href="docs/screenshots/switch_en_done.png"><img width="30%" src="docs/screenshots/switch_en_done.png" alt="Theme changed to dark"></a>
</p>

Save this as `first_widget.py` in the repository root and run `uv run --locked first_widget.py`. In an activated environment with the dependencies installed, use `python first_widget.py`.

```python
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.components import HoldToButton

app = QApplication([])
theme = ThemeManager.instance()
theme.apply(app)

button = HoldToButton(
    "Hold to switch themes",
    title="Appearance",
    holding_text="Keep holding · {percent}%",
    done_text="Theme changed",
    duration=1000,
)
button.confirmed.connect(theme.toggle)
button.show()
app.exec()
```

Hold the button or <kbd>Space</kbd> for one second to switch themes. Release early to cancel. Once the button resets, hold it again to switch back.

`HoldToButton` tracks progress and emits `confirmed`. Your application connects that signal to an action. Customize the three labels, set `duration` in milliseconds or pass a theme color such as `color="success"`. [Button API and examples](docs/USAGE.md#41-输入与按钮)

## Gallery

These screenshots show the running guide. Select an image to view it at full resolution.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/overview_dark.png">
  <img src="docs/screenshots/overview_light.png" width="100%" alt="Guide home with category search, starter examples and a page outline">
</picture>

<p align="center">
  <a href="docs/screenshots/overview_light.png">Light theme</a> ·
  <a href="docs/screenshots/overview_dark.png">Dark theme</a>
</p>

| Try button sizes and states | Look up a toolbar method |
| --- | --- |
| [![Button variants, icons, sizes and Python example](docs/screenshots/button_light.png)](docs/screenshots/button_light.png) | [![Search result for AttachmentComposer.set_tool_widget](docs/screenshots/api_dark.png)](docs/screenshots/api_dark.png) |
| **Browse advanced components** | **Customize UI text** |
| [![Charts, node graphs, editors, composite inputs and task tools](docs/screenshots/advanced_light.png)](docs/screenshots/advanced_light.png) | [![Customize an empty state and a character count without clearing input](docs/screenshots/i18n_dark.png)](docs/screenshots/i18n_dark.png) |
| **Build a responsive dashboard** | **Find a failed span in a trace** |
| [![Dashboard with a width selector, metrics and trends](docs/screenshots/layout_dashboard_light.png)](docs/screenshots/layout_dashboard_light.png) | [![Nested calls, durations and errors in TraceWaterfall](docs/screenshots/trace_waterfall_dark.png)](docs/screenshots/trace_waterfall_dark.png) |

<details>
<summary>Show hold actions, animation, charts, the node editor and the code editor</summary>

| Customize a hold action | Tune a checkmark animation |
| --- | --- |
| [![HoldToButton configured for publishing and deleting](docs/screenshots/hold_to_button_light.png)](docs/screenshots/hold_to_button_light.png) | [![CheckDraw preview, duration slider and generated code](docs/screenshots/anim_painted_light.png)](docs/screenshots/anim_painted_light.png) |
| **Configure a line chart** | **Inspect the same data in dark mode** |
| [![Line chart options beside the updated Python code](docs/screenshots/charts_light.png)](docs/screenshots/charts_light.png) | [![The line chart and code in dark mode](docs/screenshots/charts_dark.png)](docs/screenshots/charts_dark.png) |
| **Connect nodes and pins** | **Edit code and inspect diagnostics** |
| [![Blueprint canvas, connections and property panel](docs/screenshots/blueprint_light.png)](docs/screenshots/blueprint_light.png) | [![Code editor with line numbers, syntax highlighting and a minimap](docs/screenshots/code_editor_light.png)](docs/screenshots/code_editor_light.png) |

</details>

## Guides

The [API guide](docs/USAGE.md) and design documents are in Chinese. The links below jump to the relevant examples. You can also search for the identifiers in the desktop guide.

### Layout and interaction

- **[Themes](docs/USAGE.md#3-主题系统)** · Style an existing window, browse 1,671 [Iconoir icons](docs/USAGE.md#35-图标iconoir) and try the 33 native Qt controls, including `QDial`.
- **[UI text](docs/USAGE.md#36-国际化与界面文案)** · Use `set_translations` to change button labels, placeholders and dynamic messages for a single widget. Search for `i18n` in the desktop guide to try it.
- **[Layouts](docs/USAGE.md#5-布局用法)** · Preview a dashboard at 768 and 390 logical pixels. Use [WorkspaceLayout](docs/USAGE.md#51-workspacelayout-布局模型) to save tab groups and dock positions.
- **[Motion](docs/USAGE.md#6-动画用法)** · Choose from 28 property animations and 24 custom-painted presets. Start with `fade_in` and `CheckDraw`.

### Data and editors

- **[Tables and tasks](docs/USAGE.md#4-组件用法)** · Connect a model to `DataGrid`, append spans with `TraceWaterfall.append_spans` or update a step with `DotFlow.set_progress`.
- **[Flight and marine instruments (EXP)](docs/USAGE.md#44-飞行与航行仪表)** · Switch between live flight, marine, radar and sonar previews on the category page. Search for `B01` or `B02` to pause the simulation and compare the six-pack with the primary flight display at the same instant. Choose **完整脚本** (full script) to copy a standalone example with the same live inputs. Try `B03` for a positioning outage or `R03` and `R04` for target and measurement overlays on marine radar. Examples run offline with [open data for a small part of San Francisco Bay](THIRD-PARTY.md#6-demo-地理数据). Applications supply their own map providers and operational data.
- **[Medical data visualization and HIS (EXP)](docs/USAGE.md#medical-demo)** · Search for `VolumeView` for the whole-body shark CT or `PTB-XL` for ECG leads and time ranges. Download the original files for offline previews. The repository includes no medical data.
- **[Charts](docs/USAGE.md#71-快速上手)** · Explore 27 examples covering 21 series types. Configure the chart with `set_option` and use [`chart.stream()`](docs/USAGE.md#83-实时数据接入) for continuous input.
- **[Node graphs](docs/USAGE.md#91-核心概念)** · Connect typed pins on a `BlueprintCanvas` and [serialize the graph](docs/USAGE.md#98-序列化).
- **[Code editing](docs/USAGE.md#104-查找替换)** · Add search and replace, display [diagnostics](docs/USAGE.md#105-诊断断点与折叠) or give a Markdown editor a [live preview](docs/USAGE.md#1010-markdowneditor-源码与预览).

### Integrating the toolkit

Make sure the parent directory of [`InstructionX_UIKit/`](InstructionX_UIKit/) is on Python’s import path. In an existing app, reuse its `QApplication` and event loop. Call `ThemeManager.instance().apply(app)` once before creating widgets.

Pass in your own data and connect signals to your application. For example, `AttachmentComposer` emits `files_received` when a user drops files. Your application validates the paths, creates previews and handles uploads. The [demo](demo/) supplies the inputs and handles example workflows.

Standard controls use Qt Widgets, QSS and QPainter. Charts and blueprints default to `QCanvasPainterWidget` and QRhi in desktop windows. Qt selects the graphics API. WebEngine is confined to Mermaid diagrams in Markdown.

**Preview status** · [Windows mixed-DPI checks](docs/superpowers/reports/2026-12-21-mixed-dpi.md) and [guide tests](docs/superpowers/reports/2026-12-21-manual.md) document the scenarios tested. Mixed-DPI setups on physical macOS and Wayland displays remain unverified. The toolkit has yet to pass the [4K performance tests](docs/USAGE.md#86-rhi缩放与真实验收).

[Design tokens](docs/Design.md) · [Component guidelines](docs/COMPONENT-DESIGN-CONTRACT.md) · [API deprecation policy](docs/DEPRECATION.md) · [Changelog](CHANGELOG.md)

## Contributing

[![CI for uniform_test](https://github.com/KKPIP-Tech/InstructionX_UIKit/actions/workflows/test-matrix.yml/badge.svg?branch=uniform_test)](https://github.com/KKPIP-Tech/InstructionX_UIKit/actions/workflows/test-matrix.yml?query=branch%3Auniform_test)

To [report a bug](https://github.com/KKPIP-Tech/InstructionX_UIKit/issues), include a minimal example, expected and actual behavior, OS, display scale, Python version and PySide6 version. For rendering issues, include the theme and a screenshot.

Submit toolkit, demo and documentation changes to `uniform_style`. Tests live on [`uniform_test`](https://github.com/KKPIP-Tech/InstructionX_UIKit/tree/uniform_test/tests). After committing your changes, run the following commands from the repository root to merge and test them in the same checkout.

```bash
git switch uniform_test
git merge --no-ff uniform_style
uv run --locked tests/test_core.py
```

If you installed the dependencies with pip, run `python tests/test_core.py` instead. Each test runs as a standalone script without pytest. See [testing and CI](docs/USAGE.md#87-独立测试墙与-ci) for the full suite, offscreen fonts and timeouts.

## License

InstructionX UIKit is licensed under the [GNU GPL v3.0](LICENSE) (`GPL-3.0-only`). See [THIRD-PARTY.md](THIRD-PARTY.md) for the sources and licenses of third-party code, fonts, icons and optional demo assets.

## Acknowledgements

We thank the following contributors for the public datasets and models used in the **SpatialView (EXP)** examples.

| Example | Data and model credits | License |
|---|---|---|
| Point clouds and measured scanner poses | The `stairs` sequence from the [ETH Zurich point cloud registration dataset](https://www.research-collection.ethz.ch/items/100a8c95-7d38-4e80-a3ce-0e211153a22b) by François Pomerleau, Ming Liu, Francis Colas and Roland Y. Siegwart | CC BY 4.0 |
| Digital twin | ROBOTIS provides robot descriptions and 3D meshes for Burger and Waffle Pi in [TurtleBot3 Description](https://github.com/ROBOTIS-GIT/turtlebot3/blob/main/turtlebot3_description/package.xml) | Apache 2.0 |
| 3D Gaussian gallery | [The Met in 3D](https://huggingface.co/datasets/cfahlgren1/met-splats-ply/blob/main/README.md) by cfahlgren1 reconstructs each object from a single photograph made available through [The Metropolitan Museum of Art’s Open Access program](https://www.metmuseum.org/hubs/open-access) | CC0 1.0 |

The demo reads these optional files locally. They are distributed separately from the repository and the UIKit package. See [downloads, versions and usage notes](THIRD-PARTY.md#spatial-demo).

ECG and imaging examples use PTB-XL v1.0.3 on PhysioNet, and a whole-body shark CT and ImSURE Anisotropic Phantom v1 on Figshare. The dental examples use original jaw scans and the DenPAR per-image tooth table on Zenodo. The MRI examples use OpenNeuro ds007418 v1.0.5 for 0.5 mm four-echo volumes and ds006926 v1.0.0 for resting-state time series. The axial video comes from the 7 T ex vivo brain study by Edlow et al. on Dryad. HIS previews use MIMIC-IV Demo 2.2 on PhysioNet. See the [papers, dataset citations and CC0, CC BY 4.0 and ODbL 1.0 terms](THIRD-PARTY.md#medical-data).

**This software uses the MiSans font.** [MiSans Global](https://hyperos.mi.com/font/zh/), the default UI font, was created by Xiaomi with Monotype and Hanyi. It is covered by [Xiaomi’s separate license](https://hyperos.mi.com/font/zh/download/). Include `InstructionX_UIKit/resources/uikit.rcc` when packaging your application and display `InstructionX_UIKit.MISANS_NOTICE` in its third-party notices. See the [font attribution notes](THIRD-PARTY.md#5-misans-global-字体).

Thanks to Luca Burgio and the [Iconoir](https://github.com/iconoir-icons/iconoir) community for the icons, and to the contributors to Qt for Python, qrcode, Pillow, Matplotlib, NumPy and Mermaid.

---

[Back to top](#readme-top) · [简体中文](README.md)
