# <a name="readme-top"></a>![InstructionX UIKit](docs/assets/instructionx-uikit.svg)

<p align="center">
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/dynamic/regex?url=https://raw.githubusercontent.com/KKPIP-Tech/InstructionX_UIKit/dev/InstructionX_UIKit/__init__.py&amp;search=__version__%20%3D%20%22%28%5Cw%2B%29-%28v%5B0-9.%5D%2B%29&amp;replace=%241%20%242&amp;label=version" alt="InstructionX UIKit alpha v1.0.5"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/python/required-version-toml?tomlFilePath=https://raw.githubusercontent.com/KKPIP-Tech/InstructionX_UIKit/dev/pyproject.toml&amp;logo=python" alt="Python 3.14+"></a>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/dynamic/regex?url=https://raw.githubusercontent.com/KKPIP-Tech/InstructionX_UIKit/dev/requirements.txt&amp;search=PySide6%3D%3D%28%5B0-9.%5D%2B%29&amp;replace=%241&amp;label=PySide6&amp;logo=qt" alt="PySide6 6.12.0"></a>
  <a href="#quick-start"><img src="https://img.shields.io/static/v1?label=platform&amp;message=Windows%20%7C%20macOS%20%7C%20Linux" alt="Windows, macOS, Linux"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/KKPIP-Tech/InstructionX_UIKit" alt="GPL-3.0-only"></a>
</p>

<p align="center">
  <a href="README.md">简体中文</a> · <strong>English</strong>
</p>

**InstructionX UIKit** is a PySide6 toolkit for desktop apps on Windows, macOS and Linux. Add a single control to an existing Qt window or build a workspace with dockable panels, live charts and a node editor. Widgets handle rendering and interaction. Your application supplies the data, labels and business logic.

`InstructionX_UIKit.components` exports **215 QWidget components**. The project also includes **13 responsive layouts**, **52 animation presets** and a separate medical visualization module. The interactive guide lets you try examples, look up APIs and copy complete Python scripts.

<p align="center">
  <a href="#quick-start">Quick start</a> · <a href="#first-widget">First widget</a> · <a href="#gallery">Gallery</a> · <a href="#guides">Guides</a> · <a href="#experimental-features">Experimental features</a> · <a href="#demo-data">Demo data</a> · <a href="#testing-and-validation">Testing</a>
</p>

## Quick start

Use **Python 3.14+** and **PySide6 6.12.0**. With Git and uv installed, start the interactive guide from the `dev` branch. On the first run, uv installs the dependencies in [uv.lock](uv.lock). You can open the guide without downloading any sample datasets.

```bash
git clone -b dev https://github.com/KKPIP-Tech/InstructionX_UIKit.git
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

The guide covers **294 topics in 18 categories**. The interface is in Chinese, and search accepts English class, method and signal names. Search for `advanced` to browse [advanced components](docs/USAGE.md#高级组件), including charts, node graphs, editors, composite inputs and task tools.

1. Select **快速开始** (Quick start), then **运行示例** (Run example). Click **保存** (Save) to see the button enter and leave its loading state.
2. Press <kbd>Ctrl</kbd> + <kbd>K</kbd> or <kbd>⌘</kbd> + <kbd>K</kbd> on macOS. Search for `AttachmentComposer.set_tool_widget` and press Enter to see how to replace a toolbar control.
3. Search for `CheckDraw`, change the duration and switch to **完整脚本** (Full script). Copy the updated Python code. Press <kbd>Esc</kbd> in the search field to clear the filter.

[Navigation and shortcuts](docs/USAGE.md#21-使用开发手册) · [Recently added components](docs/USAGE.md#本轮新增界面类) · [Get the data used in the screenshots](#demo-data)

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
button.setMinimumWidth(280)
button.show()
app.exec()
```

Hold the button or <kbd>Space</kbd> for one second to switch themes. Release early to cancel. Once the button resets, hold it again to switch back.

`HoldToButton` tracks progress and emits `confirmed`. Your application connects that signal to an action. Customize the three labels, set `duration` in milliseconds or pass a theme color such as `color="success"`. [Button API and examples](docs/USAGE.md#41-输入与按钮)

## Gallery

These screenshots show the guide running on Windows with PySide6 6.12.0 and 150% display scaling. Select an image to view it at full resolution.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/overview_dark.png">
  <img src="docs/screenshots/overview_light.png" width="100%" alt="Guide home with category search, starter examples and a page outline">
</picture>

<p align="center">
  <a href="docs/screenshots/overview_light.png">Light theme</a> ·
  <a href="docs/screenshots/overview_dark.png">Dark theme</a>
</p>

### Experimental features in action

| Primary flight display · `B02` | Marine radar · `R02` |
| --- | --- |
| [![Attitude, speed, altitude and heading on the primary flight display](docs/screenshots/primary_light.png)](docs/screenshots/primary_light.png) | [![Marine radar with targets, echoes and a measurement line](docs/screenshots/radar_dark.png)](docs/screenshots/radar_dark.png) |
| **Whole-body shark CT · `VolumeView`** | **225 objects in one gallery · `SpatialView`** |
| [![Volume rendering of a 529-slice shark CT with orientation faces and clipping controls](docs/screenshots/medical_volume_dark.png)](docs/screenshots/medical_volume_dark.png) | [![All 225 objects in the Gaussian gallery after selecting Show all](docs/screenshots/gallery_dark.png)](docs/screenshots/gallery_dark.png) |

See the [live instrument overview](docs/screenshots/flight_dark.png) and [multiplanar reconstruction of the same shark CT](docs/screenshots/medical_mpr_light.png). The instruments run offline out of the box. The bottom row uses public CC0 samples. See [download and setup instructions](#demo-data) and [sample credits](THIRD-PARTY.md#demo-screenshots).

### Common controls and developer tools

| Try button sizes and states | Look up a toolbar method |
| --- | --- |
| [![Button variants, icons, sizes and Python example](docs/screenshots/button_light.png)](docs/screenshots/button_light.png) | [![Search result for AttachmentComposer.set_tool_widget](docs/screenshots/api_dark.png)](docs/screenshots/api_dark.png) |
| **Browse advanced components** | **Customize UI text** |
| [![SpatialView, charts, node graphs and editors in Advanced Components](docs/screenshots/advanced_light.png)](docs/screenshots/advanced_light.png) | [![Text field, character count and empty state in the localization example](docs/screenshots/i18n_dark.png)](docs/screenshots/i18n_dark.png) |
| **Build a responsive dashboard** | **Inspect a failed span in a trace** |
| [![Dashboard with a width selector, metrics and trends](docs/screenshots/layout_dashboard_light.png)](docs/screenshots/layout_dashboard_light.png) | [![Nested calls, durations and errors in TraceWaterfall](docs/screenshots/trace_waterfall_dark.png)](docs/screenshots/trace_waterfall_dark.png) |

<details>
<summary>Show hold actions, animation, charts, the node editor and the code editor</summary>

| Customize a hold action | Tune a checkmark animation |
| --- | --- |
| [![HoldToButton configured for publishing and deleting](docs/screenshots/hold_to_button_light.png)](docs/screenshots/hold_to_button_light.png) | [![CheckDraw preview, duration slider and generated code](docs/screenshots/anim_painted_light.png)](docs/screenshots/anim_painted_light.png) |
| **Try endpoints, smoothing, and threshold colors** | **Rotate a surface and switch projections** |
| [![Line chart with endpoint labels, threshold colors, and interactive controls](docs/screenshots/chart_atlas_light.png)](docs/screenshots/chart_atlas_light.png) | [![Surface in dark mode with a view navigator and playback controls](docs/screenshots/chart_surface_dark.png)](docs/screenshots/chart_surface_dark.png) |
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
- **[Charts](docs/CHARTS.en.md)** · Pick from 120 examples in 12 categories, adjust the controls below the chart, inspect the data, and copy a runnable Python script with your settings. Try endpoint labels, a five-million-point series, or 16 live charts side by side. The left pane also includes the original 27 examples under 参数示例 and five workbenches under 工作台. [Quick start](docs/USAGE.md#71-快速上手) · [Live data](docs/USAGE.md#83-实时数据接入) · [中文](docs/CHARTS.md)
- **[Node graphs](docs/USAGE.md#91-核心概念)** · Connect typed pins on a `BlueprintCanvas` and [serialize the graph](docs/USAGE.md#98-序列化).
- **[Code editing](docs/USAGE.md#104-查找替换)** · Add search and replace, display [diagnostics](docs/USAGE.md#105-诊断断点与折叠) or give a Markdown editor a [live preview](docs/USAGE.md#1010-markdowneditor-源码与预览).

### Experimental features

Search for `EXP` in the guide to find three experimental categories and SpatialView under **高级组件 → 图形与节点** (Advanced Components → Graphics and Nodes).

| Guide entry | Try it | Sample data |
| --- | --- | --- |
| [Media components (EXP)](docs/MEDIA.en.md) · 18 widgets and a workbench | In the [media workbench](docs/MEDIA.en.md#try-one-shot), adjust a lighthouse mask, split a clip, move its audio and edit captions. Try color controls, video scopes and spatial audio separately. | The demo generates proxy frames, audio analysis and a sample project. No downloads are required. The export queue simulates job updates. |
| [Flight and marine instruments (EXP)](docs/USAGE.md#44-飞行与航行仪表) · 126 topics | Pause the simulation to compare the six-pack (`B01`) with the primary flight display (`B02`). Try a positioning outage in `B03` or radar targets and measurement tools in `R03` and `R04`. | The demo simulates live inputs and uses [open data for part of San Francisco Bay](THIRD-PARTY.md#6-demo-地理数据). |
| [Medical data visualization and HIS (EXP)](docs/USAGE.md#medical-demo) · 39 components and one data source page | Search for `PTB-XL` to switch ECG leads and time ranges, or open `VolumeView` to rotate a whole-body shark CT scan. | Follow the [setup guide](#demo-data) to place [medical samples](THIRD-PARTY.md#medical-data) in the appropriate subdirectories of `data/medical/`. |
| [SpatialView (EXP)](docs/SpatialView.en.md) · Advanced Components | Step through point cloud scans, inspect robot joints and sensors, or select **查看全部** (Show all) in the 3D Gaussian gallery. | Follow the [setup guide](#demo-data) to save [spatial assets](THIRD-PARTY.md#spatial-demo) in `data/spatial/`. |

The experimental examples are for UI development and demonstrations only. Applications supply their own maps, measurements, reference ranges and alert rules.

### Integrating the toolkit

Make sure the parent directory of [`InstructionX_UIKit/`](InstructionX_UIKit/) is on Python’s import path. In an existing app, reuse its `QApplication` and event loop. Call `ThemeManager.instance().apply(app)` once before creating widgets.

Pass in your own data and connect signals to your application. For example, `AttachmentComposer` emits `files_received` when a user drops files. Your application validates the paths, creates previews and handles uploads. The [demo](demo/) supplies the inputs and handles example workflows.

Standard controls use Qt Widgets, QSS and QPainter. Charts and blueprints default to `QCanvasPainterWidget` and QRhi in desktop windows. Qt selects the graphics API. WebEngine is confined to Mermaid diagrams in Markdown.

[Design tokens](docs/Design.md) · [Component guidelines](docs/COMPONENT-DESIGN-CONTRACT.md) · [API deprecation policy](docs/DEPRECATION.md) · [Changelog](CHANGELOG.md)

## Demo data

**[Full download and setup guide](docs/DEMO-DATA.en.md)** · [简体中文](docs/DEMO-DATA.md)

Create `data/` next to `main.py` and the subdirectories you need below. Click each file to download it. If the browser opens plain text, choose **Save link as**. Run `uv run --locked main.py` at the repository root and follow the last column.

| Preview | Files to download | Destination | In the guide |
| --- | --- | --- | --- |
| Twelve-lead ECG · 121 KB | Get both [00001_hr.hea](https://physionet.org/files/ptb-xl/1.0.3/records500/00000/00001_hr.hea) and [00001_hr.dat](https://physionet.org/files/ptb-xl/1.0.3/records500/00000/00001_hr.dat) | `data/medical/ptb-xl/1.0.3/` | `PTB-XL` → **重新读取** (Reload) |
| Shark CT · 143 MB | [RMNH.PISC.34025 Halaelurus boesemani.zip](https://ndownloader.figshare.com/files/7350949). Keep the ZIP intact | `data/medical/shark/v1/` | `VolumeView` or `MprView` → **鲨鱼全身 CT** → **读取示例** (Load example) |
| Museum gallery · 501 MB | Try [22860.ply](https://huggingface.co/datasets/cfahlgren1/met-splats-ply/resolve/20715946bd3db099180d3acf2a56513e64c22f8e/splats32k/22860.ply) and [200.ply](https://huggingface.co/datasets/cfahlgren1/met-splats-ply/resolve/20715946bd3db099180d3acf2a56513e64c22f8e/splats32k/200.ply), or use the guide to download [all 225 objects in the screenshot](docs/samples/spatial-gallery-225.txt) | `data/spatial/splats32k/` | `SpatialView` → **高斯外观** → **重新读取** → **展墙** → **查看全部** (Show all) |

The full guide covers files, extraction and verification for point clouds, robots, EEG, MRI, dental and HIS examples. The instruments work without extra downloads. Git ignores `data/`. The Demo and tests never download these assets automatically.

## Testing and validation

**Choose a test branch first.** The source branches contain the toolkit, demo and documentation. Only their matching test branches include the standalone scripts under `tests/`.

| Purpose | Source branch | Test branch |
| --- | --- | --- |
| Use integrated features or make maintenance changes | [`dev`](https://github.com/KKPIP-Tech/InstructionX_UIKit/tree/dev) | [`test`](https://github.com/KKPIP-Tech/InstructionX_UIKit/tree/test/tests) |
| Develop and validate larger changes | [`uniform_style`](https://github.com/KKPIP-Tech/InstructionX_UIKit/tree/uniform_style) | [`uniform_test`](https://github.com/KKPIP-Tech/InstructionX_UIKit/tree/uniform_test/tests) |

### Run locally

If you cloned the repository in Quick start, switch to `test` and run the offscreen suite from the repository root. Each script runs in a separate process. By default the runner starts one worker per available logical CPU. The `[调度]` line at the start of the log shows the actual worker count.

**Windows · PowerShell**

```powershell
git switch test
uv run --locked python tools/run_test_wall.py --platform offscreen --font-dir "$env:WINDIR\Fonts"
```

**Linux · Bash**

On Ubuntu, install the [Qt runtime libraries, fonts and Xvfb listed in the workflow](.github/workflows/test-matrix.yml) first. Some scripts open native windows and need a display server.

```bash
git switch test
xvfb-run -a -s "-screen 0 1920x1080x24 -nolisten tcp" \
  uv run --locked python tools/run_test_wall.py \
  --platform offscreen --font-dir /usr/share/fonts/truetype/dejavu
```

| Task | Command or option |
| --- | --- |
| Run only the Markdown scripts | Append `--pattern "test_markdown_*.py"` |
| Use up to four workers and print a JSON report | Append `--jobs 4 --json` |
| Stop at the first failure | Append `--fail-fast` to run scripts sequentially and stop on failure |
| Check the theme and design tokens | Run `uv run --locked python tests/test_core.py` directly without pytest |

Medical and spatial tests can use local samples when available and run offline without them. [More test options](docs/USAGE.md#87-独立测试墙与-ci)

### GitHub Actions

Run [UIKit test matrix](https://github.com/KKPIP-Tech/InstructionX_UIKit/actions/workflows/test-matrix.yml) manually on `test` or `uniform_test`. The workflow installs dependencies from `uv.lock`, verifies the PySide6 and Qt versions, runs static checks on Ubuntu and runs the suite on Windows and Ubuntu.

[Actions #49](https://github.com/KKPIP-Tech/InstructionX_UIKit/actions/runs/52014680491) (December 26, 2026, [`test@c158a05c`](https://github.com/KKPIP-Tech/InstructionX_UIKit/commit/c158a05cd59bd9031773db1a019031ca906be948)) ran **584 checks** with four workers on each platform. On each platform, **555 passed, 29 were skipped in the offscreen environment and 0 failed**. The suite contained 583 scripts. The visual comparison script ran twice, once per theme, checking 275 guide pages each time.

**Hardware validation** · See the [Windows mixed-DPI checks](docs/superpowers/reports/2026-12-21-mixed-dpi.md), [guide tests](docs/superpowers/reports/2026-12-21-manual.md) and [SpatialView display measurements](docs/superpowers/reports/2026-12-26-spatial-delivery.md) for hardware and coverage. Mixed-DPI setups on physical macOS and Wayland displays remain unverified. The toolkit as a whole has yet to pass the [4K performance tests](docs/USAGE.md#86-rhi缩放与真实验收).

## Contributing

To [report a bug](https://github.com/KKPIP-Tech/InstructionX_UIKit/issues), include a minimal example, expected and actual behavior, OS, display scale, Python version and PySide6 version. For rendering issues, include the theme and a screenshot.

For larger changes, commit toolkit, guide or documentation updates on `uniform_style`, then merge them into `uniform_test` in the same checkout. Commit test scripts only on the test branch. For a README change, the last command below checks relative links and runs the first widget example in both languages.

```bash
git switch uniform_test
git merge --no-ff uniform_style
uv run --locked python tests/test_readme.py
```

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
