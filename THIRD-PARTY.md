# 第三方项目致谢 / Third-Party Notices

本文档记录 InstructionX_UIKit 使用、内置或参考过的第三方项目。新增或升级第三方资产时，必须同步更新本文件。

复现手册中的预览，请参阅 [Demo 下载与存放指南](docs/DEMO-DATA.md) · [English](docs/DEMO-DATA.en.md)。本页列出[仪表图源](#6-demo-地理数据)、[医疗数据](#medical-data)、[空间样本](#spatial-demo)和[文档截图](#demo-screenshots)的来源与许可。

> 本文件不改变各项目原有许可证；各项目仍以其原始许可证为准。

## 1. Iconoir

- 项目：Iconoir
- 来源：<https://github.com/iconoir-icons/iconoir>
- 官网：<https://iconoir.com/>
- 版本：**v7.12.1**
- 许可证：**MIT License**
- 版权：Copyright (c) 2021 Luca Burgio
- 在项目中的用途：`InstructionX_UIKit/icons.py` 的主图标来源。项目内置完整的 Iconoir v7.12.1 图标集：**1,383 个 Regular + 288 个 Solid = 1,671 个 SVG**，运行时用主题颜色替换 `currentColor` 后通过 QtSvg 渲染。

图标名统一使用 Iconoir 原名，不再保留 UIKit 早期手绘图标名映射；也可以使用 `get_icon("iconoir:<原名>")` 显式入口。

完整图标列表可通过 `icon_names()` / `search_icons()` 获取；Demo 左侧「设计令牌 → 图标库」页可视化全部图标。

Iconoir 的 MIT 许可证全文如下：

```text
MIT License

Copyright (c) 2021 Luca Burgio

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## 2. 运行时依赖

以下依赖由 `pyproject.toml` / `requirements.txt` 声明，未在本仓库中重新分发其源代码（PySide6 等由安装器提供）：

| 项目 | 许可证 | 来源 | 用途 |
|---|---|---|---|
| Qt for Python / PySide6 | LGPL-3.0 / GPL-3.0 / 商业许可（按 Qt 授权方式） | <https://doc.qt.io/qtforpython/> | GUI 基座、QtSvg、QtWebEngine |
| qrcode | BSD-3-Clause | <https://github.com/lincolnloop/python-qrcode> | QRCodeView |
| Pillow | HPND | <https://python-pillow.org/> | 图片编码 / QRCode 依赖 |
| matplotlib | PSF-based（Matplotlib License） | <https://matplotlib.org/> | MarkdownView 的 LaTeX 公式渲染 |
| numpy | BSD-3-Clause | <https://numpy.org/> | 图表引擎的大规模数据管线 |
| Mermaid | MIT | <https://github.com/mermaid-js/mermaid> | MarkdownView 的 Mermaid 图表渲染（内置 `mermaid.min.js`） |

### 视频示波器的实拍样例

Demo 从本机已安装的 Matplotlib 读取 `sample_data/grace_hopper.jpg`。可参看 [Matplotlib 的样例](https://matplotlib.org/stable/gallery/images_contours_and_fields/image_clip_path.html) 和美国海军历史与遗产司令部的 [Grace M. Hopper 肖像档案 NH 96919-KN](https://www.history.navy.mil/content/history/nhhc/our-collections/photography/numerical-list-of-images/nhhc-series/nh-series/NH-96000/NH-96919-KN.html)。仓库不另附照片，组件库不读取样例。若本机没有这张图片，Demo 直接显示自行生成的八色色条。

## 3. Canvas GPU 绘制模块

- 项目：Qt Canvas Painter（`PySide6.QtCanvasPainter`）
- 来源：<https://doc.qt.io/qt-6/qtcanvaspainter-module.html>，由公开 PySide6 安装包提供，本项目不编写或分发额外原生插件。
- 项目固定使用 **PySide6 6.12.0**。升级时须重新验证 Canvas 绘制与图形后端。
- 许可证：**GPL-3.0-only 或 Qt 商业许可**，本项目按所有者确认选择 **GPL-3.0-only**，不得误写为 LGPL。项目许可证全文见根目录 `LICENSE`；Qt 许可说明见 <https://doc.qt.io/qt-6/zh/licensing.html>。
- 用途：`QCanvasPainterWidget`、`QCanvasPainter`、`QCanvasPath` 与 QRhi 原生图元绘制，用于替代真实窗口中逐帧 QPainter 全帧快照。
- 内部依赖：Qt 该模块使用 NanoVG；Qt 官方第三方清单见 <https://doc.qt.io/qt-6/licenses-used-in-qt.html>。本项目不单独引入 NanoVG 包。

### 3.1 折线、仪表和医疗视口的离线着色器工具

折线、回波投影、医疗切面和网格着色器由本项目编写，现有资源最初使用 PySide6 6.11.1 附带的 `qsb` 离线生成
可跨后端读取的包。三维切面和分割投影的片段着色器已用锁定的 PySide6 6.12.0 工具重新生成。[Qt Shader Tools 的许可说明](https://doc.qt.io/qt-6.11/qtshadertools-index.html)
列明命令行工具可使用 GPLv3。项目采用该开源版本，不分发工具本体。
只有修改着色器源码时才需要运行 `python tools/build_line_shaders.py`（折线）、`python tools/build_line_shaders.py echo`（雷达及共用顶点着色器）、`python tools/build_line_shaders.py sonar`（声呐片段着色器）或 `python tools/build_line_shaders.py medical`（医疗视口）。
运行时由 [Qt GUI](https://doc.qt.io/qt-6.11/qtgui-index.html) 的 QShader、
QRhi 与 [Qt Widgets](https://doc.qt.io/qt-6.11/qrhiwidget.html) 的 QRhiWidget
读取已编译资源，不要求安装编译工具或新增 Python 依赖。

## 4. 测量工具（不随包分发）

- 项目：Intel PresentMon
- 来源与版本：[GameTechDev/PresentMon v2.6.0](https://github.com/GameTechDev/PresentMon/releases/tag/v2.6.0)
- 许可证：MIT（以官方 `LICENSE.txt` 为准）
- 用途：仅在 `temp/tools/` 作为真实呈现测量工具，不属于 UIKit 运行时依赖，不提交二进制。
- 完整性：发布 SHA-256 为 `b2a706bc6ad475749e3b7e3409263aa1e6906d45bdcf993f6dbc0f660188f1af`，本地文件哈希一致，签名者为 Intel Corporation。
- 权限说明：ETW 需要管理权限或 Performance Log Users 组权限；当前未获权限，未提权，未将 PresentMon 结果用于验收。

## 5. MiSans Global 字体

**本软件使用了 MiSans 字体。** MiSans Global 由小米主导，联合蒙纳、汉仪共同制作。许可方为小米科技有限责任公司。

- 请查阅[官方下载页及《MiSans 字体知识产权许可协议》](https://hyperos.mi.com/font/zh/download/)和[官方 FAQ](https://hyperos.mi.com/font/zh/faq/)。字体采用小米的独立许可，项目源代码的 GPL 授权不覆盖字体文件。
- 官方允许免费商用和在软件内嵌入。使用时须在软件中明确标注使用了 MiSans 字体。请勿改编或二次开发字库，亦不得把字库或其组件单独分发、转授权或出售。具体权利与义务以小米的协议为准。
- UIKit 的应用资源 `InstructionX_UIKit/resources/uikit.rcc` 嵌入简体主字库、Latin、TC、Tibetan、Arabic、Devanagari、Gurmukhi、Gujarati、Thai、Lao、Myanmar、Khmer 的完整可变字体及 L3 生僻字常规字重。字形、字重轴、字体内部名称及版权信息均保持原样。完整包中重复的静态导出格式不重复嵌入。
- 本次使用的原始文件为官网下载的 `MiSans_Global_ALL.zip`，SHA-256 为 `2322a01e3138661a3d76980cfd8167f704bbea60445df94a00c79d3d6ae85b57`。已取得同版官方完整包的维护者可在仓库根目录运行 `python tools/build_misans.py <压缩包路径>`，使用 PySide6 随附的 Qt 资源编译器重建并逐个核验。请勿将原始压缩包或解压出的字库提交到仓库。

## 6. Demo 地理数据

[美国人口普查局 2022 年加州统计区边界](https://catalog.data.gov/dataset/2022-cartographic-boundary-file-shp-current-county-subdivision-for-california-1-500000)的公开数据许可为 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)。使用该局 [CitySDK 发布的 GeoJSON](https://github.com/uscensusbureau/citysdk/blob/master/v2/GeoJSON/500k/2022/06/county-subdivision.json) 中的旧金山湾局部，原始文件 SHA-256 为 `4bed173bcd64954137fa3a534921f625c7a107c6c19d772381c8aa96400c6a5c`。原始比例尺为 1∶500 000。

- `demo/assets/sf_bay.json` 仅保留北纬 37.04 至 38.55 度、西经 123.20 至 121.55 度内的统计区名称和简化外环。裁剪后省略小于 0.000015 平方度的碎片，按 0.00085 度容差简化至五位小数，存储顺序为纬度、经度。轮廓可能存在细小缝隙，区域内部孔洞省略。
- 示例图面仅用于演示显示、切换和拾取。连线、业务数值、运动与故障场景由 Demo 模拟。轮廓不能用于导航或测量，未附带真实航图、海图、设备输入或在线图源。
- 图源与数据仅属于 Demo。UIKit 不内置底图、坐标样本或网络图源，不自动下载任何地理数据。实际图面及相关授权由集成方提供。地图示例范围仅限美国旧金山湾一带，排除中国全境及相关海域。

地形演示从 [Mapzen Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) 的 [N37W123 高程块](https://s3.amazonaws.com/elevation-tiles-prod/skadi/N37/N37W123.hgt.gz)中取样。压缩文件 SHA-256 为 `420e904f5d8f06edc19130b7cdee44fb04ad8b13ef518e73195ce70bb9930cad`。

- [数据来源与致谢](https://github.com/tilezen/joerd/blob/master/docs/attribution.md)包括 3DEP、GMTED2010、SRTM（U.S. Geological Survey）及 ETOPO1（NOAA/NESDIS/NCEI, U.S. Department of Commerce）。美国境内所用高程数据属于公有领域。
- 示例只取北纬 37.4 至 38 度、西经 122.8 至 122 度。把原始 3601 × 3601 的大端有符号 16 位网格按从北到南的行序裁出 `[0:2160, 720:3600]`，每 72 × 72 格取最大米值，负值归零，得到 30 × 40 的粗网格。Demo 将其换算为相对模拟高度的英尺值，另行提供虚构的障碍、覆盖掩码与状态。数据已简化，禁止用于导航、避障或计算安全高度。

合成视景与平视显示使用同一高程块的湾区局部八条剖面，均在 Demo 的 `scene_provider.py`。以第 470 行、第 1510 列为模拟相机参考点，向北按 405、289、200、132、70、40、23、13 格偏移值 d 取样。在列区间 [1510 − d, 1510 + d) 内每隔 max(1, d 整除 80) 列，取从第 470 − d 行起向南 max(1, d 整除 8) 行中的最大非负高程。示例只为演示视场与姿态变化，使用简化透视投影、模拟相机高度及配色，禁止用于实际飞行。

等深线演示使用同一高程块的旧金山湾局部负高程。以零为起点，在第 468 至 588 行每 12 行取一次，从第 2112 列向东寻找负高程绝对值从大到小穿过 6、10、15 米的位置，线性插值后按行相连。另选 5 个网格值做数字标注。演示基准 `DEMO` 无海图基准含义，不能推导实际水深或安全界线。

机场场面示例 `demo/instruments/airport_provider.py` 只保留美国旧金山国际机场（KSFO）的局部资料。

- [OurAirports 数据说明](https://ourairports.com/data/)明确采用公有领域授权。取 [KSFO 四条跑道](https://ourairports.com/airports/KSFO/runways.html)的端点、编号、宽度和长度，来源记录 240769 至 240772。跑道以示意线绘制。
- [FAA AIS 滑行道](https://services6.arcgis.com/ssFJjBXIUyZDrSYZ/ArcGIS/rest/services/AM_Taxiway/FeatureServer/0)与[停机坪](https://services6.arcgis.com/ssFJjBXIUyZDrSYZ/ArcGIS/rest/services/AM_Apron/FeatureServer/0)为公开使用数据，来源为 Federal Aviation Administration, Air Traffic Organization, Mission Support Services, Aeronautical Information Services。参阅 [FAA 数据声明](https://adds-faa.opendata.arcgis.com/pages/adds-data-disclaimer)。
- 在 2026-12-24 查询上述图层的 `FAA_ID='SFO'` 子集，采用 EPSG:4326。GeoJSON 原始响应的 SHA-256 分别为 `d391c2911747797dc6f715cca0fe520140a03df2586d3038424658d05439a856` 和 `c31fffa054f82a1e6ef36294a67904a512cfc0f0591b5968d19f656ee5031b3c`。仅取九段滑行道和四块停机坪外环，省略近邻顶点，坐标取六位小数。片段后缀为本页检查序号。模拟定位和演示周期不代表机场实况，资料过期且不完整，禁止用于导航或地面运行。

<a name="medical-data"></a>

## 7. Demo 医疗数据来源

「医疗数据可视化与HIS系统（EXP）」的心电示例引用 **PTB-XL v1.0.3**。从[发布方的文件目录](https://physionet.org/content/ptb-xl/1.0.3/records500/00000/#files)下载 `00001_hr.hea` 与 `00001_hr.dat`，两份原件放入 `data/medical/ptb-xl/1.0.3/`。参见[医疗组件与下载文件对照表](docs/DEMO-DATA.md#medical)。原文件不修改、不入库、不随 UIKit、Demo 或测试分发。

- **论文**　Wagner P, Strodthoff N, Bousseljot R-D, Kreiseler D, Lunze FI, Samek W, Schaeffter T. [PTB-XL, a large publicly available electrocardiography dataset](https://doi.org/10.1038/s41597-020-0495-6). *Scientific Data* 7, 154 (2020).
- **数据版本**　Wagner P, Strodthoff N, Bousseljot R-D, Samek W, Schaeffter T. [PTB-XL, a large publicly available electrocardiography dataset, v1.0.3](https://doi.org/10.13026/kfzx-aw45). PhysioNet (2022).
- **发布平台**　Pollard T, Moody BE, Lehman L, Gow B, Fernandes C, Xie C, Johnson A, Mark RG, Heldt T. [PhysioNet as a global platform for biomedical research](https://doi.org/10.1038/s44360-026-00096-z). *Nature Health* 1, 792–795 (2026).
- **许可**　数据使用 [Creative Commons Attribution 4.0 International（CC BY 4.0）](https://physionet.org/content/ptb-xl/view-license/1.0.3/)。使用该数据时请按发布方要求注明作者与来源、保留许可链接并说明改动。仅用于开发验证。

### ImSURE 各向异性体模

DICOM 元素、序列、阅片、窗宽窗位、方向、标注、十字线、重建和体绘制示例可读取以下论文公开的影像。原始压缩包只保留在开发者本地，仓库不分发切片、缩略图或导出结果。

- **论文**　Bettinelli A, Marturano F, Sarnelli A, Bertoldo A, Paiusco M. [The ImSURE phantoms: a digital dataset for radiomic software benchmarking and investigation](https://doi.org/10.1038/s41597-022-01715-6). *Scientific Data* 9, 695 (2022).
- **数据版本**　Bettinelli A, Marturano F. [ImSURE Anisotropic Phantom v1](https://doi.org/10.6084/m9.figshare.16669222.v1). Figshare (2021). [发布方下载页](https://figshare.com/articles/dataset/ImSURE_Anisotropic_Phantom/16669222)。
- **许可与使用**　[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。仅在本机按需解压 `DICOM/IMAGE` 的 291 张切片，未改写原始数据。显示时可进行调窗、空间重建及体绘制。外部使用请保留作者、来源、许可和改动说明。
- **完整性**　文件 `ImSURE_Anisotropic_Phantom.zip`，5,582,042 字节。下载后核对 Figshare 公布的 MD5 `31f0ce592a0beeafa17f986601a5b39c`，本地计算的 SHA-256 为 `f0bd769665c26d01bb5628b07ffa30336023d978084114a8a5c002cb84c19038`。

### 上下颌表面扫描

- **论文**　Filippon I, Tanner C, von Jackowski JA, Schulz G, Töpper T, Müller B. [Determining Aligner-Induced Tooth Movements in Three Dimensions Using Clinical Data of Two Patients](https://doi.org/10.3390/oral4040039). *Oral* 4(4), 487–504 (2024).
- **数据版本**　Tanner C, Filippon I, von Jackowski JA, Schulz G, Töpper T, Müller B. [研究配套数据 v1.0](https://doi.org/10.5281/zenodo.11280343). Zenodo (2024). [发布方下载页](https://zenodo.org/records/11280343)。
- **许可与使用**　[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。仅使用 `3485_Clinical_Trial.zip` 内 `3485_Clinical_Trial/Sirona/T0/` 下的上下颌原始 STL。模型仅在显示时分层、着色，未改写源文件。未采用规划、牙位标注或诊疗数据。不得将展示间距用于跨颌测量。请在使用数据时保留作者、来源、许可并说明改动。
- **本地校验**　以下摘要由原包成员经 ZIP CRC 核验后计算，非发布方对整个压缩包的摘要。原件、图像和转换产物均不入库。

| 原始文件 | 字节数 | SHA-256 |
|---|---:|---|
| `3485_OnyxCeph3_Export_OK.stl` | 26,942,334 | `febdc42d5e587b7835a2d3d330a0f54007757bdeda9f278cbdcae11b109f507e` |
| `3485_OnyxCeph3_Export_UK.stl` | 19,475,734 | `6434d02325878a1844eb75dc36e33e375affa1d913161802ff1d1e5c47f1fbdd` |

### 鲨鱼全身 CT

- **论文**　Kamminga P, de Bruin PW, Geleijns J, Brazeau MD. [X-ray computed tomography library of shark anatomy and lower jaw surface models](https://doi.org/10.1038/sdata.2017.47). *Scientific Data* 4, 170047 (2017).
- **数据版本**　Brazeau M, Kamminga P, De Bruin PW, Geleijns J. [Full body CT scan of a Halaelurus boesemani (RMNH.PISC.34025), v1](https://doi.org/10.6084/m9.figshare.c.3662366_D720.v1). [Springer Nature Figshare 下载页](https://springernature.figshare.com/articles/dataset/Full_body_CT_scan_of_a_Halaelurus_boesemani_RMNH_PISC_34025_/4540438)。标本来自荷兰 Naturalis Biodiversity Center，扫描由 Leiden University Medical Center 完成。
- **数据许可**　[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)。文献和原始扫描分别署名。文档仅展示两张[完整的 Demo 界面截图](#demo-screenshots)。仓库不附带扫描包、独立切片、体数据或缓存。
- **使用范围**　原包说明称有 531 个 DICOM 文件。经校验的压缩包实际包含 529 张 `.dcm` 切片、一个 `.avol`、一个 `.xml` 和说明文件。Demo 仅读取全部 529 张 DICOM 切片，按物理位置排序，层间距均为 0.5 mm。未补层、未改写原文件。调窗、重建和体绘制均为显示操作，方向按扫描坐标解释。
- **完整性**　原文件 `RMNH.PISC.34025 Halaelurus boesemani.zip`，143,137,417 字节。发布方 MD5 为 `2f75bd23b5b8d2cd6ec9df5f5a7b3b5d`。本地核验原包后计算的 SHA-256 为 `82adfbdb734e0549175951ebd9df0d4c3d4e027ca10d6356582184e7379031f2`。

### DenPAR 单张牙片及牙位表

- **论文**　Rasnayaka S, Leuke Bandara D, Jayasundara A, et al. [DenPAR: Annotated Intra-Oral Periapical Radiographs Dataset for Machine Learning](https://doi.org/10.1038/s41597-025-05906-9). *Scientific Data* 12, 1615 (2025).
- **来源**　Rasnayaka 等，[Zenodo 记录 16645076](https://zenodo.org/records/16645076)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。使用时须注明作者、出处、许可和改动。牙位编号转换参见 [ADA 编号说明](https://www.ada.org/resources/ada-library/oral-health-topics/forensic-dentistry-and-anthropology)和 [Universal 编号体系](https://www.ada.org/-/media/project/ada-organization/ada/ada-org/files/publications/cdt/universal_tooth_designation_system_valueset_2.pdf)。
- **使用范围**　牙位图按单片读取配套表中完整或部分可见的 FDI 编号，独立展示每条记录。空白位置不解释为缺牙。原表中无法识别、重复、上下颌冲突或侧别完全不符的记录保留行号并提示核对。牙面选择和镜像均属显示操作。界面不向原表写入。
- **影像示例**　医学影像视口可读取 `Dataset/Training/Images/503.jpg`、`Dataset/Testing/Images/504.jpg`、`Dataset/Validation/Images/500.jpg` 与 `Dataset/Training/Images/501.jpg`。四张各逾 200 万像素，保留原始图幅及方向。仅解码和显示，不推断物理标尺或诊断信息。
- **逐牙分割**　分割与轮廓页显示 503 号原图及同一发布包 `Dataset/Training/Masks (Tooth-wise)/503/` 中的 `mask1.png` 至 `mask5.png`。Demo 核对尺寸和互斥性，将五张无损掩膜合并为内存标签并着色。编号只对应文件，修改不会写回或分发。
- **本地校验**　`DenPAR Radiographs Dataset.zip`，141,022,635 字节。发布方 MD5 为 `4fcecde6bfa4dc47daec83b1f7856c7f`。原包 CRC 核对后本地计算的 SHA-256 为 `b9edb55020f2cb971ba771b4cf5e4b65c4abb4df957310bd2eccc83d5a08b072`。仓库不包含数据、图像或派生表。

### MIMIC-IV Clinical Database Demo

- **论文**　Johnson A E W, Bulgarelli L, Shen L, et al. [MIMIC-IV, a freely accessible electronic health record dataset](https://doi.org/10.1038/s41597-022-01899-x). *Scientific Data* 10, 1 (2023).
- **数据版本**　Johnson A, Bulgarelli L, Pollard T, Horng S, Celi L A, Mark R. [MIMIC-IV Clinical Database Demo v2.2](https://doi.org/10.13026/dp1f-ex47). PhysioNet (2023). [开放演示库目录](https://physionet.org/content/mimic-iv-demo/2.2/hosp/#files)，[上游 MIMIC-IV v1.0](https://physionet.org/content/mimiciv/1.0/)。数据遵循 [ODbL 1.0](https://physionet.org/content/mimic-iv-demo/view-license/2.2/)。
- **本地用途**　仅读取公开演示库，按发布方的 [SHA-256 清单](https://physionet.org/files/mimic-iv-demo/2.2/SHA256SUMS.txt) 比对原始文件。患者信息条用 `patients.csv.gz`、`admissions.csv.gz` 中的去标识显示字段。日期经过偏移，不从记录推断身份。医学数值输入使用 `labevents.csv.gz` 中独立的值、比较符与单位示例。切换候选单位不做医学换算。检验结果委托按项目代码关联 `d_labitems.csv.gz` 的项目名和 `labevents.csv.gz` 的原值、单位、旗标与偏移时刻。未读入人员、就诊、样本标识或自由附注到界面模型。跳号和补齐仅为 Demo 模拟交互。参考标尺也从上述两张表取原始范围，未声明开闭的端点单独表示。分段和移动指针使用与论文记录分开的无量纲几何示意。床位和远呼状态单元只取 `transfers.csv.gz` 中的科室名称，房间、床位编号、占用、设备、状态和计时由 Demo 模拟，原表不提供这些演示事件。仅进行本地筛选与排版，不分发原始库、查询结果或转换产物。

### 多回波功能磁共振

- **论文**　Mikl 等，[Complex multi-echo fMRI dataset: New strategies in processing of multi-echo data](https://www.nature.com/articles/s41597-026-06694-6)，*Scientific Data* (2026)。
- **数据**　[OpenNeuro ds006926 v1.0.0](https://openneuro.org/datasets/ds006926/versions/1.0.0)，[数据 DOI](https://doi.org/10.18112/openneuro.ds006926.v1.0.0)，CC0。Demo 的开发预览使用 `sub-a01/func/` 下 `sub-a01_task-rest_acq-tr1800_echo-{1,2,3}_part-mag_bold` 的三对原始 .nii.gz 与 .json，按原名保存在 `data/medical/openneuro/ds006926/1.0.0/sub-a01/func/`。文件在本机校验，只有用户主动打开下载页才会访问发布网站。
- **使用范围**　逐帧查看同层影像与同一采集的回波、时相、层位联动，仅展示来源提供的幅值和时间，不将静息态数据解释成临床结论。没有随项目分发数据或缩略图。

### 10.5 T 多回波脑部磁共振

- **论文**　Liu J 等，[Mesoscale Whole-Brain T2*-Weighted and Associated Quantitative MRI in Humans at 10.5 T](https://doi.org/10.1002/mrm.70366)，*Magnetic Resonance in Medicine* 96(2), 817–825 (2026)。
- **数据**　[OpenNeuro ds007418 v1.0.5](https://openneuro.org/datasets/ds007418/versions/1.0.5)，[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)。仅使用 `sub-01/ses-105t/anat/` 下 `sub-01_ses-105t_echo-{1,2,3,4}_part-mag_T2star` 的四对 .nii.gz 与 .json，按原名放入 `data/medical/openneuro/ds007418/sub-01/ses-105t/anat/`。
- **本地处理**　Demo 核验压缩文件、参数和解压文件的 SHA-256，在同目录的 `.preview/` 保存未重采样的 .nii。360 × 480 × 256，每组回波均保留发布方浮点值。空间单位标记为空，仅对以上原件按论文中的 0.5 mm 等体素说明解释 qform，回波时间来自对应参数文件。窗变换仅用于显示，切层不代表时间进展。原件、解压缓存和预览均不随项目分发。

### 100 微米离体脑磁共振

- **论文**　Edlow BL 等，[7 Tesla MRI of the ex vivo human brain at 100 micron resolution](https://www.nature.com/articles/s41597-019-0254-8)，*Scientific Data* 6, 244 (2019)。
- **公开数据**　[Dryad 数据集](https://doi.org/10.5061/dryad.119f80q)，[Zenodo 文件下载页](https://zenodo.org/records/5132897)，[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)。数据仅供本地开发预览，仓库不包含原件、帧缓存或截图。
- **三维原件**　[Acquired_FA25_100um.nii.gz](https://zenodo.org/records/5132897/files/Acquired_FA25_100um.nii.gz?download=1) 为 1,263 × 1,651 × 1,148 个 32 位浮点体素，三轴间距 0.1 mm。将原件放入 `data/medical/edlow/v2/`，在帧导航中选择「0.1 mm · 1148 层」。下载大小 8,271,212,245 字节，发布方 MD5 为 `1d37b439e663fe4971c91ed05605f7a2`。首次读取会在本机校验原件并按块解压，需另预留 9,575,298,448 字节。后续读取仍校验原件与缓存。空间层没有播放时间，示例显示对比度只适用于该原件。
- **视频**　可将原文件 `VIDEO_1_100_MICRON_MRI_ACQUIRED_FA25_AXIAL.mp4` 放入 `data/medical/edlow/v2/`。文件大小 146,587,234 字节，发布方 MD5 为 `c9f73fc7426f617ca3cb4a59c4c00215`。帧导航会先核对源文件并可直接使用本机解码器浏览。需要频繁逐帧定位时，可在仓库根目录运行 `uv run --no-sync python tools/prepare_medical_movie.py`，为索引预留约 3.63 GB。开发工具用 [Qt Multimedia 的开源版本](https://doc.qt.io/qt-6.11/qtmultimedia-index.html#licenses-and-attributions) 校验并解码本地无声原片，仅对色度中性的已核验画面保存原始 1760 × 1760 亮度平面及逐帧摘要，存入同级 `.preview/`。平台解码器不可用或输出不一致时停止，未使用网络流。
- **显示限制**　视频为 15 帧每秒的 1170 帧轴位浏览动画，播放时间不表示生理时间。视频经过有损编码，画面未授予空间标定、信号定量或物理测量。原研究的 100 微米分辨率只描述原始扫描。

### QIN 前列腺多参数磁共振与结构化测量

- **论文和数据**　Fedorov、Schwier、Clunie、Herz、Pieper、Kikinis、Tempany 与 Fennessy，[Scientific Data 5, 180281 (2018)](https://www.nature.com/articles/sdata2018281)。[TCIA 数据 DOI](https://doi.org/10.7937/K9/TCIA.2018.MR1CKGND) 和 [下载页](https://www.cancerimagingarchive.net/collection/qin-prostate-repeatability/)，以 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 提供。
- **本地预览**　从 TCIA 取得下列三个系列，分别解压至临时目录以防同名文件覆盖。仅将其中 DICOM 文件复制到 `data/medical/qin/mr-t2/`，报告命名为 `sr-00.dcm`，分割为 `seg-00.dcm`，原图使用 `mr-00.dcm` 至 `mr-33.dcm`。对 36 个原件分别计算 SHA-256，将二进制摘要排序、拼接后再次计算 SHA-256，结果为 `24d327d0dcd6c23fd9de59e21213e60333cdd51a38a25a0fc4ea92206a71b8d5`。仅选取一个检查的配套子集，不改写原始对象。手册按分割像素数选择初始预览层。仓库与发行包不附数据。

| 资源 | TCIA 原始系列下载 |
|---|---|
| T2 Weighted Axial | [34 张轴位 MR](https://services.cancerimagingarchive.net/nbia-api/services/v1/getImage?SeriesInstanceUID=1.3.6.1.4.1.14519.5.2.1.3671.4754.124813816937601110554342446480) |
| T2 Weighted Axial Segmentations | [SEG](https://services.cancerimagingarchive.net/nbia-api/services/v1/getImage?SeriesInstanceUID=1.2.276.0.7230010.3.1.3.1426846371.15788.1513205142.615) |
| T2 Weighted Axial Measurements | [SR](https://services.cancerimagingarchive.net/nbia-api/services/v1/getImage?SeriesInstanceUID=1.2.276.0.7230010.3.1.3.3166326398.17376.1513205143.350) |

### 牙科全景片

- **论文**　Mureșanu S, Hedeșiu M, Iacob L, Eftimie R, Olariu E, Dinu C, Jacobs R, Team Project Group. [Diagnostics 14(20), 2336 (2024)](https://doi.org/10.3390/diagnostics14202336)。
- **原始数据**　[Zenodo 15487430](https://zenodo.org/records/15487430)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。从 `panoramic_radiography_yolo_dataset_14_classes.zip`（发布方 MD5 `18d5acaea021f4f3b05b76e9a27fbd42`）提取 `test/images/v60.png`、`train/images/114.jpg`、`train/images/743.jpg`、`train/images/1323.jpg`，保留文件名放到 `data/medical/panoramic/15487430/`，无需重采样。Demo 按文件验证 SHA-256。原片宽度 2386 至 2775 像素，旋转、镜像、缩放仅影响显示。
- **使用边界**　牙片定位网格的全景模式。各张片独立，未与 DenPAR 口内片建立受试者映射。无患者平面校准或原始牙位关联，仅读取图像并使用像素间隔。仓库和安装包均不分发原片或标注。

### 多通道波形与卡尺的 EEGMMIDB 脑电记录

- **论文**　Schalk G, McFarland DJ, Hinterberger T, Birbaumer N, Wolpaw JR. [BCI2000: A General-Purpose Brain-Computer Interface (BCI) System](https://pubmed.ncbi.nlm.nih.gov/15188875/). *IEEE Transactions on Biomedical Engineering* 51(6), 1034–1043 (2004)。
- **数据**　Schalk G. [EEG Motor Movement/Imagery Dataset v1.0.0](https://doi.org/10.13026/C28G6P). PhysioNet (2009). RRID:SCR_007345。[数据页及文件下载](https://physionet.org/content/eegmmidb/1.0.0/S001/#files)，[Open Data Commons Attribution License v1.0](https://physionet.org/content/eegmmidb/view-license/1.0.0/)。
- **本地用法**　将 `S001R03.edf` 原样放入 `data/medical/eegmmidb/1.0.0/S001/`。发布方 SHA-256 为 `3427c8d01bff1380bc9ab9f27a35ece2af5dfadf3e291bbc05eb66e4dadbfe2e`。原始 64 通道按每路 160 Hz 回放，保留 EDF+ 事件、标记和时间轴。仅按视口分组，不插值或修改原记录。安装包与仓库不含本记录或其派生数据。

### 电极位置与接触状态示例

- **原始阻抗**　Lioi G 等，[Simultaneous EEG-fMRI during a neurofeedback task, a brain imaging dataset for multimodal data integration](https://doi.org/10.1038/s41597-020-0498-3)，*Scientific Data* (2020)。[XP1 · OpenNeuro ds002336 v2.0.2](https://openneuro.org/datasets/ds002336/versions/2.0.2)，CC0。将 `sub-xp101_task-eegNF_eeg.vhdr` 放入 `data/medical/openneuro/ds002336/2.0.2/sub-xp101/eeg/`。Demo 仅按标签提取表内 19 项原始阻抗与记录时刻，位置是示意坐标。
- **实测位置**　Gramann K, Hohlefeld FU, Gehrke L, Klug M. [Human cortical dynamics during full-body heading changes](https://doi.org/10.1038/s41598-021-97749-8)，*Scientific Reports* 11, 18186 (2021)。[OpenNeuro ds004460 v1.1.0](https://openneuro.org/datasets/ds004460/versions/1.1.0)，CC0。将 `sub-01_ses-body_electrodes.tsv` 和 `sub-01_ses-body_coordsystem.json` 放入 `data/medical/openneuro/ds004460/1.1.0/sub-01/ses-body/eeg/`。Demo 按原始 ALS 坐标将 128 个头皮点投影到单位圆，不含颈部点，不配用其他实验的读数。
- **用途**　来自两项独立研究，均由使用者自行下载。各文件校验 SHA-256。可选的接触状态动画由 Demo 独立生成，仅演示界面交互。UIKit、仓库和安装包均不提供这些数据。

### 设备数值单元的 BIDMC 记录

- **论文**　Pimentel M.A.F. 等，[Towards a Robust Estimation of Respiratory Rate from Pulse Oximeters](https://doi.org/10.1109/TBME.2016.2613124)，*IEEE Transactions on Biomedical Engineering* 64(8), 1914–1923。
- **数据**　Pimentel M, Johnson A, Charlton P, Clifton D. [BIDMC PPG and Respiration Dataset v1.0.0](https://doi.org/10.13026/C2208R)，PhysioNet。[文件下载](https://physionet.org/content/bidmc/1.0.0/bidmc_csv/#files)，[Open Data Commons Attribution License v1.0](https://physionet.org/content/bidmc/view-license/1.0.0/)。
- **本地预览**　将 `bidmc_01_Numerics.csv` 放到 `data/medical/bidmc/1.0.0/bidmc_csv/`。校验 SHA-256 `27d43794cf2e7150db10e8bfe61d2bfdb26873a8f1629ffc5fbee5c9a4eb6ef5`。读取 1 Hz 表中 HR、PULSE、RESP、SpO2，保留原文件 NaN 缺口。末两张卡复用同源字段演示冻结与模拟断流，颜色和输入时限由 Demo 设置。仓库与安装包不附记录，未对读数作医学判断。

### 曲面重建视口的 DentVoxel 牙科 CBCT

- **论文**　Zhou Y, Xu Y, Khalil B 等。[A dental cone-beam computed tomography dataset with instance-level annotations of 38 anatomical structures](https://www.nature.com/articles/s41597-026-08868-8)。*Scientific Data* (2026)。论文的数据记录部分说明数据采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。
- **原始数据**　[Figshare，DentVoxel v5](https://doi.org/10.6084/m9.figshare.31239889.v5)。只需从发布包中提取 `DentVoxel_Dataset/image/img0001.nii.gz` 并放在本地 `data/medical/dentvoxel/v5/`。文件大小 88,260,918 字节，SHA-256 为 `bfa4fa7620532fecfc613b4a5679f7acf2104b53e773f66f77a705277352db41`。解压后 266,393,952 字节，SHA-256 为 `acf0380b1400a40d245cbb2fb6217a17899bbc9a92ff8d02dd127a1a107f312b`。
- **处理与范围**　保留原始 440 × 440 × 344 网格、0.3 mm 等体素和 NIfTI 仿射。示例只在核验最小值与最大值后把原始整数无损存入 16 位显示缓冲。显示窗、手工示意路径与截面位置由 Demo 提供，不是原始分割标注。强度值未标为 HU。仓库和安装包不含扫描数据、解压缓存或渲染结果。

### 牙周记录图的 NHANES 2013–2014

- **研究背景**　[Scientific Reports，2025，基于 NHANES 2009–2014 的牙周研究](https://www.nature.com/articles/s41598-025-06416-9)。本例只展示该研究使用的公开调查中的一条检查记录，不复现其队列筛选或研究结论。
- **原始数据与字典**　美国 CDC / NCHS 的 [Oral Health – Periodontal，OHXPER_H](https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2013/DataFiles/OHXPER_H.htm)。示例仅读取牙位 02 至 15 和 18 至 31 的 OHXnnPCD、PCM、PCS、PCP、PCL、PCA 位点列。保留实测零，99 和缺值不绘制；未记录的牙位不补值。不读取个人标识，不进行关联或识别。
- **本地预览文件**　使用 [jamesjiadazhan/NHANES 转存说明](https://huggingface.co/datasets/jamesjiadazhan/NHANES)所列的原始编码转存版，仓库标记 CC0 1.0。下载 [2013–2014 / Examination / OHXPER_H.parquet](https://huggingface.co/datasets/jamesjiadazhan/NHANES/blob/main/data/2013-2014/Examination/OHXPER_H.parquet) 至 `data/medical/nhanes/2013-2014/`，1,141,764 字节，SHA-256 为 `92b86a827ac3cb4b0afb360d8377c7951f0569f8bbfbf90a219eadb278f35ac2`。Demo 仅按该摘要核对的单一版本解析，不是通用 Parquet 读取器。
- **用途**　样例以第 280 行公开检查为只读基准。第二条曲线是同一行的内存编辑稿，用于演示双期显示和原文回传；不代表第二次检查。原件和编辑稿均不随仓库或安装包分发。

### 身体部位选择图的公开术语

- **来源**　使用前述 [MIMIC-IV Demo 2.2](https://physionet.org/content/mimic-iv-demo/2.2/hosp/#files) 的公开诊断名称字典，论文为 [Johnson 等，Scientific Data (2023)](https://doi.org/10.1038/s41597-022-01899-x)，数据适用 [ODbL 1.0](https://physionet.org/content/mimic-iv-demo/view-license/2.2/)。
- **本地文件**　将 [d_icd_diagnoses.csv.gz](https://physionet.org/files/mimic-iv-demo/2.2/hosp/d_icd_diagnoses.csv.gz) 放入 `data/medical/mimic-iv-demo/2.2/hosp/`。SHA-256 为 `0f715a3c4c5e44400305d4deb86ff648e499a3bfcb946f353e8b030022d3ec06`。
- **用途**　仅用字典的名称字段核实右前臂、左小腿、左前胸和右肩胛区四个位置的英文词组。未使用个人诊断表，也未推断病情或把编码映射为医嘱。图上的轮廓为手册绘制的示意，选区和标记是交互演示。使用者自行提供实际模型。

<a id="spatial-demo"></a>
## 8. 空间视图（EXP）公开样本

### 三维扫描和实测位姿

- François Pomerleau、Ming Liu、Francis Colas、Roland Y. Siegwart，*Challenging data sets for point cloud registration algorithms*，ETH Zurich，2025。[数据目录](https://www.research-collection.ethz.ch/items/100a8c95-7d38-4e80-a3ce-0e211153a22b) · [数据集 DOI](https://doi.org/10.3929/ethz-b-000721626) · [配套论文](https://doi.org/10.3929/ethz-a-010148020) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。
- [下载 stairs_26-Aug-2011-14_26_14.zip](https://www.research-collection.ethz.ch/bitstreams/745b3beb-5294-4914-b7b6-b7a749d12634/download)（2,919,579,746 字节）。放入 `data/spatial/`，可保留原始 ZIP，也可将同名目录解压到此处。主楼、住宅、凉亭、林地和空旷区域等同格式序列可在数据目录另选。
- 预览使用作者的 `vtk/globalMap.vtk`、`leica/pose_scanner_leica.csv` 与 `csv_global/PointCloud*.csv`，按采集编号对应位置和扫描。Demo 将坐标分块、按高度或强度着色，并对视角适配范围做稳健估计，保留原始坐标。测站间的移动仅用于演示，不能作为连续定位真值。仓库、发行包与 UIKit 均不含这些数据。
- 数据只供本地按需读取。Demo 不主动联网，缺少文件时可自行下载并重新读取。测试使用独立构造的小型数据验证格式，发现本地样本时追加真实读取。

### 数字孪生模型

- ROBOTIS，TurtleBot3 Description。[模型包及许可证声明](https://github.com/ROBOTIS-GIT/turtlebot3/blob/main/turtlebot3_description/package.xml) · [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0) · [下载上游 ZIP](https://github.com/ROBOTIS-GIT/turtlebot3/archive/refs/heads/main.zip)。
- 原文件 `turtlebot3-main.zip` 保存在 `data/spatial/`。本地验证的上游版本为 `328f6c97d369e60ee237a49ee5362946e169954b`。Demo 读取 Burger 和 Waffle Pi 的 URDF 固定字段以及二进制 STL，按源模型的单位比例换算为米，采用主题配色、模拟关节运动和示意扇区。不运行上游脚本、宏或 ROS，不分发原文件。

### 三维高斯外观

- cfahlgren1，[The Met in 3D · met-splats-ply](https://huggingface.co/datasets/cfahlgren1/met-splats-ply/blob/main/README.md)，数据集标记为 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)。验证所用上游快照为 `20715946bd3db099180d3acf2a56513e64c22f8e`。本地预览可从 [360 件藏品目录](https://huggingface.co/datasets/cfahlgren1/met-splats-ply/tree/main/splats32k) 选择一件或多件，放在 `data/spatial/` 或其 `splats32k/` 子目录。
- 原始照片和藏品元数据来自[大都会艺术博物馆开放获取计划](https://www.metmuseum.org/hubs/open-access)（CC0 1.0）。cfahlgren1 使用 Speri Labs 的 Idol 和 AK 的 Idol Turbo 适配器，从每件藏品的一张照片重建三维高斯模型。照片中不可见的部分由模型推断，不能用于尺寸或碰撞判断。
- [首选示例 22860.ply](https://huggingface.co/datasets/cfahlgren1/met-splats-ply/resolve/main/splats32k/22860.ply)，SHA-256 为 `2d1baa73a2219cd00d4088f4c4315de47189b998d147a1a67daee9e6fdc4d499`。对应大都会艺术博物馆藏品 [Sallet in the Shape of a Lion’s Head](https://www.metmuseum.org/art/collection/search/22860)。
- Demo 只负责本地读取、坐标朝向转换、尺度和透明度解码，以及藏品的排列。原件、索引和衍生缓存均不进入仓库、组件包或安装包。算法背景可参阅 Kerbl 等的 [3D Gaussian Splatting](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/)，没有引入其代码或运行依赖。

<a id="demo-screenshots"></a>
### 文档截图中的公开样本

文档中的以下截图来自 PySide6 6.12.0 的完整 Demo 窗口。CC0 仅描述所列公开数据的许可，界面代码沿用本项目的许可。

| 界面 | 样本和处理 |
| --- | --- |
| [体绘制](docs/screenshots/medical_volume_dark.png)与[多平面重建](docs/screenshots/medical_mpr_light.png) | Kamminga 等发表于 *Scientific Data* 的[研究](https://doi.org/10.1038/sdata.2017.47)，Brazeau 等提供的 [RMNH.PISC.34025 鲨鱼扫描](https://springernature.figshare.com/articles/dataset/Full_body_CT_scan_of_a_Halaelurus_boesemani_RMNH_PISC_34025_/4540438)，CC0 1.0。Demo 读取 529 层并进行调窗、切面显示和三维投影。 |
| [三维高斯展墙](docs/screenshots/gallery_dark.png) | cfahlgren1 的 [The Met in 3D](https://huggingface.co/datasets/cfahlgren1/met-splats-ply/blob/main/README.md) 基于[大都会艺术博物馆开放获取计划](https://www.metmuseum.org/hubs/open-access)的照片制作。Demo 从 CC0 1.0 的公开模型中选取 225 件排列展示。 |

这些窗口图仅用于文档说明。复现时可按[鲨鱼 CT 读取步骤](docs/DEMO-DATA.md#ct)或[展墙批量下载步骤](docs/DEMO-DATA.md#gallery)取得原件。[225 件清单](docs/samples/spatial-gallery-225.txt)只列出固定版本的公开下载链接。仓库与组件包不分发可加载的医疗或空间样本、患者影像或本地缓存。

<a name="7-维护约定"></a>
## 9. 维护约定

- 新增图标、字体、示例代码或其他第三方资产时，在本文件补充来源、版本、许可证和用途。
- 若第三方资产要求保留版权声明，必须同时保留其完整许可证文本。
- 升级 Iconoir 时，请更新 `InstructionX_UIKit/iconoir_icons.py` 的版本号、SVG 资产和本文件对应章节。
- 本文件是致谢与许可证清单，不构成法律意见；发布前请按实际分发形态复核依赖许可证。
