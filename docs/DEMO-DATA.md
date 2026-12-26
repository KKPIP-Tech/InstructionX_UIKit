# 复现 Demo 的示例数据

[English](DEMO-DATA.en.md) · [返回 README](../README.md#demo-示例数据) · [来源、许可与校验值](../THIRD-PARTY.md#medical-data)

**只下载想看的示例。** 飞行与航行仪表、常规组件、图表和蓝图打开就能用。想先确认目录放对了，下载两份心电文件即可。要复现 README 的两张三维截图，合计约 **645 MB**，无需先下载整套医学研究或激光扫描数据。

[从截图开始](#quick) · [空间视图](#spatial) · [225 件展墙](#gallery) · [心电与监护](#signals) · [CT](#ct) · [磁共振与视频](#mri) · [测量报告](#qin) · [口腔](#dental) · [HIS](#his) · [排错](#check)

<a id="quick"></a>
## 从截图开始

1. 找到包含 `main.py` 和 `uv.lock` 的仓库根目录。在这里新建 `data/` 和需要的子目录。下文所有路径都从这个位置算起。
2. 点击文件链接或右键选择「链接另存为」。保留原始字节、大小写、空格和全部扩展名。若浏览器保存成 `content`、`download` 或数字，请按表格改回文件名。
3. 在根目录运行 `uv run --locked main.py`。在侧栏按下表搜索并打开条目。已经打开的页面可以按表中按钮刷新。

| 想看到的效果 | 需要下载 | 在开发手册中操作 |
| --- | --- | --- |
| [主飞行显示](screenshots/primary_light.png)与[雷达](screenshots/radar_dark.png) | 无。Demo 自行生成动态输入，使用[旧金山湾局部资料](../THIRD-PARTY.md#6-demo-地理数据) | 搜索 `B02` 或 `R02`。从「飞行与航行仪表（EXP）」首页可看[实时联动](screenshots/flight_dark.png) |
| 十二导联心电 | [00001_hr.hea](https://physionet.org/files/ptb-xl/1.0.3/records500/00000/00001_hr.hea) + [00001_hr.dat](https://physionet.org/files/ptb-xl/1.0.3/records500/00000/00001_hr.dat)，合计约 121 KB | 搜索 `PTB-XL` →「重新读取」。应看到 500 Hz、10 秒、3 × 4 分栏和底部节律条 |
| [鲨鱼全身 CT](screenshots/medical_volume_dark.png)与[多平面重建](screenshots/medical_mpr_light.png) | [鲨鱼 CT 原始 ZIP](https://ndownloader.figshare.com/files/7350949)，约 143 MB，**不解压** | 搜索 `VolumeView` 或 `MprView` →「鲨鱼全身 CT」→「读取示例」。两页共用 529 层切片 |
| [三维高斯展墙](screenshots/gallery_dark.png) | [22860.ply](https://huggingface.co/datasets/cfahlgren1/met-splats-ply/resolve/20715946bd3db099180d3acf2a56513e64c22f8e/splats32k/22860.ply) + [200.ply](https://huggingface.co/datasets/cfahlgren1/met-splats-ply/resolve/20715946bd3db099180d3acf2a56513e64c22f8e/splats32k/200.ply) 可先试两件。截图使用[完整 225 件清单](#gallery)，约 501 MB | 搜索 `SpatialView` →「高斯外观」→「重新读取」→「展墙」→「查看全部」 |

文件与 `main.py` 的相对位置如下。

```text
main.py
data/
├── medical/
│   ├── ptb-xl/1.0.3/
│   │   ├── 00001_hr.hea
│   │   └── 00001_hr.dat
│   └── shark/v1/
│       └── RMNH.PISC.34025 Halaelurus boesemani.zip
└── spatial/
    └── splats32k/
        ├── 22860.ply
        └── 200.ply
```

<details>
<summary>可选做法 · 用命令把心电和鲨鱼 CT 下载到正确目录</summary>

在仓库根目录执行。前两行配套下载心电，第三行单独下载 CT。使用 curl 8.10.0 或更新版本，macOS 和 Linux 请将 `curl.exe` 换为 `curl`。命令会创建所需目录并[跳过同名文件](https://github.com/curl/curl/blob/master/docs/cmdline-opts/skip-existing.md)。若之前下载中断，先移走残缺文件再试。

```powershell
curl.exe --disable --fail --location --retry 3 --skip-existing --remove-on-error --create-dirs --output "data/medical/ptb-xl/1.0.3/00001_hr.hea" "https://physionet.org/files/ptb-xl/1.0.3/records500/00000/00001_hr.hea"
curl.exe --disable --fail --location --retry 3 --skip-existing --remove-on-error --create-dirs --output "data/medical/ptb-xl/1.0.3/00001_hr.dat" "https://physionet.org/files/ptb-xl/1.0.3/records500/00000/00001_hr.dat"
curl.exe --disable --fail --location --retry 3 --skip-existing --remove-on-error --create-dirs --output "data/medical/shark/v1/RMNH.PISC.34025 Halaelurus boesemani.zip" "https://ndownloader.figshare.com/files/7350949"
```

展墙有[单独的批量下载命令](#gallery)。

</details>

> 研究文件和模型由发布方托管，使用前请查阅[医疗数据](../THIRD-PARTY.md#medical-data)、[空间样本](../THIRD-PARTY.md#spatial-demo)和[截图来源](../THIRD-PARTY.md#demo-screenshots)。Git 已忽略根目录下的 `data/`。Demo 与测试不会自动下载这些文件，没有数据时仍可启动和测试。示例仅用于界面开发和演示。

<a id="spatial"></a>
## 空间视图

打开「高级组件 → 图形与节点 → SpatialView 空间视图（EXP）」。选好场景后点「重新读取」。三种场景相互独立。[空间视图接入手册](SpatialView.md)

| 场景与下载 | 文件放在哪里 | 如何确认 |
| --- | --- | --- |
| 激光地图 · [ETH 楼梯扫描](https://www.research-collection.ethz.ch/bitstreams/745b3beb-5294-4914-b7b6-b7a749d12634/download)，约 2.92 GB | `data/spatial/stairs_26-Aug-2011-14_26_14.zip`，可直接读 ZIP | 在检查器选择「室内楼梯」。「融合图」有 464,283 点，「逐站全量」有 31 个测站、5,713,509 点。「分块」首次读取会在本地建缓存 |
| 数字孪生 · [TurtleBot3](https://github.com/ROBOTIS-GIT/turtlebot3/archive/refs/heads/main.zip)，约 8.9 MB | `data/spatial/turtlebot3-main.zip`，保留 ZIP | 在「数字孪生」中切换 `Burger` 和 `Waffle Pi`。关节与传感器由 Demo 模拟，无需安装 ROS |
| 高斯外观 · [博物馆模型](#gallery) | `data/spatial/splats32k/`，每件一个数字命名的 `.ply` | 选择「单件」可旋转模型。两个不同编号才能启用「展墙」 |

楼梯扫描也可以解压。文件应位于 `data/spatial/stairs_26-Aug-2011-14_26_14/vtk/globalMap.vtk`，同层保留 `leica/`、`csv_global/` 与 `vtk/`。避免嵌套两层同名目录，同时存在时优先读 ZIP。机器人包内应有 `turtlebot3-main/turtlebot3_description/`，本次核对的上游提交为 `328f6c97d369e60ee237a49ee5362946e169954b`。

<a id="gallery"></a>
### 复现 225 件展墙

[下载链接清单](samples/spatial-gallery-225.txt)每行一个文件，锁定到 [The Met in 3D 的同一版本](https://huggingface.co/datasets/cfahlgren1/met-splats-ply/tree/20715946bd3db099180d3acf2a56513e64c22f8e/splats32k)。可将清单导入批量下载工具，目标目录选 `data/spatial/splats32k/`，保留原文件名。**只把清单放进目录不会加载模型。**

也可在仓库根目录手动运行以下命令。需要 [curl 8.13.0 或更新版本](https://github.com/curl/curl/blob/master/docs/cmdline-opts/url.md)。PowerShell 使用 `curl.exe`，macOS 和 Linux 把开头的 `curl.exe` 换成 `curl`。

```powershell
curl.exe --disable --fail --location --retry 3 --skip-existing --remove-on-error --create-dirs --output-dir data/spatial/splats32k --url "@docs/samples/spatial-gallery-225.txt"
```

- 命令会创建目录，[跳过已有的同名文件](https://github.com/curl/curl/blob/master/docs/cmdline-opts/skip-existing.md)。清单内每个文件应为 2,228,639 字节，共 501,443,775 字节。下载中断后，先移走不完整的文件再重试。
- Demo 同时扫描 `data/spatial/` 和其 `splats32k/` 子目录。相同编号优先读上层，额外编号也会进展墙。要与截图一致，请让这两个位置合计只有清单内的 225 个不同编号，使用原始二进制 3DGS PLY。
- 选「高斯外观」并重新读取。切到暗色主题，先收起「检查器」，再选「展墙」和「查看全部」。等藏品加载完，可展开检查器核对「已显示 225 / 225 件」。行列数随视口宽高比变化，调整窗口后重新进入展墙即可重排。

<a id="medical"></a>
## 医疗数据可视化与HIS系统

在「医疗数据可视化与HIS系统（EXP）」中按组件类名搜索。下面的目录都写到了最后一层，直接把文件放进去。多数据源页面会优先选择已有文件的示例，也可以在下拉框中切换。点「下载页」会打开浏览器，点「读取示例」会检查本地文件。[组件用法](USAGE.md#medical-demo) · [接入自有数据](USAGE.md#medical-contract)

<a id="signals"></a>
### 心电、脑电和设备数据

| 下载文件 | 保存目录 | 使用入口 |
| --- | --- | --- |
| PTB-XL · [00001_hr.hea](https://physionet.org/files/ptb-xl/1.0.3/records500/00000/00001_hr.hea) + [00001_hr.dat](https://physionet.org/files/ptb-xl/1.0.3/records500/00000/00001_hr.dat) | `data/medical/ptb-xl/1.0.3/` | `EcgView`、`WaveformView` 和 `SignalCaliperLayer`。后两页选「心电 WFDB」 |
| EEGMMIDB · [S001R03.edf](https://physionet.org/files/eegmmidb/1.0.0/S001/S001R03.edf) | `data/medical/eegmmidb/1.0.0/S001/` | `WaveformView` 或 `SignalCaliperLayer` →「脑电 EDF+」，64 通道回放 |
| BIDMC · [bidmc_01_Numerics.csv](https://physionet.org/files/bidmc/1.0.0/bidmc_csv/bidmc_01_Numerics.csv) | `data/medical/bidmc/1.0.0/bidmc_csv/` | `MetricTile` 和 `VendorFieldView`，读取同一份数值表 |
| OpenNeuro · [sub-xp101_task-eegNF_eeg.vhdr](https://s3.amazonaws.com/openneuro.org/ds002336/sub-xp101/eeg/sub-xp101_task-eegNF_eeg.vhdr) | `data/medical/openneuro/ds002336/2.0.2/sub-xp101/eeg/` | `ElectrodeMap` →「19 点阻抗」，位置为示意 |
| OpenNeuro · [sub-01_ses-body_coordsystem.json](https://s3.amazonaws.com/openneuro.org/ds004460/sub-01/ses-body/eeg/sub-01_ses-body_coordsystem.json) + [sub-01_ses-body_electrodes.tsv](https://s3.amazonaws.com/openneuro.org/ds004460/sub-01/ses-body/eeg/sub-01_ses-body_electrodes.tsv) | `data/medical/openneuro/ds004460/1.1.0/sub-01/ses-body/eeg/` | `ElectrodeMap` →「128 点实测」，两个文件配套使用 |

心电头文件为 605 字节，数据文件为 120,000 字节。原站的 `records500/00000/` 只用于下载，本地直接放在 `1.0.3/`。避免用文本编辑器另存 `.hea`，以免换行符变化或被追加 `.txt`。若 `EcgView` 已在文件放好前打开，先在 `PTB-XL` 数据来源页重新读取，再重启 Demo 让独立心电页重新载入。

<a id="ct"></a>
### 断层影像与三维重建

任选一套，**保持原 ZIP，不要解压或重新压缩**。如浏览器默认自动展开归档，请改用「链接另存为」保留原包。

| 原始文件 | 保存目录 | 打开后的结果 |
| --- | --- | --- |
| [RMNH.PISC.34025 Halaelurus boesemani.zip](https://ndownloader.figshare.com/files/7350949) · 143 MB | `data/medical/shark/v1/` | 「鲨鱼全身 CT」有 529 层，每层 512 × 512。`VolumeView` 用暗色主题复位至侧视，`MprView` 用亮色主题查看正交切面 |
| [ImSURE_Anisotropic_Phantom.zip](https://ndownloader.figshare.com/files/31768106) · 5.6 MB | `data/medical/imsure/v1/` | 「各向异性体模」有 291 层，适合用小文件先试 `ImageViewport` 的滚轮切层与右键调窗 |

两套数据还适用于 `DicomElementView`、`SeriesStrip`、`OrientationLayer`、`WindowLevelEditor`、`AnnotationLayer`、`CrosshairLayer` 和 `CurvedReformatView`。三维预览需要可用的 QRhi 设备。

<a id="mri"></a>
### 多回波磁共振与视频

每个回波都要保存同名前缀的 **JSON 和 NIfTI** 两个文件。保持 `.nii.gz` 压缩格式。下载单个 JSON 时使用「链接另存为」。以下两组可分别使用，路径中的版本层级不同。

**静息态 · OpenNeuro ds006926 v1.0.0**　共 6 个文件，约 164 MB。

- 目录为 `data/medical/openneuro/ds006926/1.0.0/sub-a01/func/`。
- 文件前缀为 `sub-a01_task-rest_acq-tr1800_echo-{1,2,3}_part-mag_bold`，花括号表示依次替换的回波编号。
- **1** [JSON](https://s3.amazonaws.com/openneuro.org/ds006926/sub-a01/func/sub-a01_task-rest_acq-tr1800_echo-1_part-mag_bold.json) + [NIfTI](https://s3.amazonaws.com/openneuro.org/ds006926/sub-a01/func/sub-a01_task-rest_acq-tr1800_echo-1_part-mag_bold.nii.gz) · **2** [JSON](https://s3.amazonaws.com/openneuro.org/ds006926/sub-a01/func/sub-a01_task-rest_acq-tr1800_echo-2_part-mag_bold.json) + [NIfTI](https://s3.amazonaws.com/openneuro.org/ds006926/sub-a01/func/sub-a01_task-rest_acq-tr1800_echo-2_part-mag_bold.nii.gz) · **3** [JSON](https://s3.amazonaws.com/openneuro.org/ds006926/sub-a01/func/sub-a01_task-rest_acq-tr1800_echo-3_part-mag_bold.json) + [NIfTI](https://s3.amazonaws.com/openneuro.org/ds006926/sub-a01/func/sub-a01_task-rest_acq-tr1800_echo-3_part-mag_bold.nii.gz)
- 打开 `DimensionSelector` 或 `FrameNavigator`，选「静息态 · 200 帧」查看时间序列。

**四回波 · OpenNeuro ds007418 v1.0.5**　共 8 个文件，约 369 MB。

- 目录为 `data/medical/openneuro/ds007418/sub-01/ses-105t/anat/`。这里不加 `1.0.5/`。
- 文件前缀为 `sub-01_ses-105t_echo-{1,2,3,4}_part-mag_T2star`。
- **1** [JSON](https://s3.amazonaws.com/openneuro.org/ds007418/sub-01/ses-105t/anat/sub-01_ses-105t_echo-1_part-mag_T2star.json) + [NIfTI](https://s3.amazonaws.com/openneuro.org/ds007418/sub-01/ses-105t/anat/sub-01_ses-105t_echo-1_part-mag_T2star.nii.gz) · **2** [JSON](https://s3.amazonaws.com/openneuro.org/ds007418/sub-01/ses-105t/anat/sub-01_ses-105t_echo-2_part-mag_T2star.json) + [NIfTI](https://s3.amazonaws.com/openneuro.org/ds007418/sub-01/ses-105t/anat/sub-01_ses-105t_echo-2_part-mag_T2star.nii.gz) · **3** [JSON](https://s3.amazonaws.com/openneuro.org/ds007418/sub-01/ses-105t/anat/sub-01_ses-105t_echo-3_part-mag_T2star.json) + [NIfTI](https://s3.amazonaws.com/openneuro.org/ds007418/sub-01/ses-105t/anat/sub-01_ses-105t_echo-3_part-mag_T2star.nii.gz) · **4** [JSON](https://s3.amazonaws.com/openneuro.org/ds007418/sub-01/ses-105t/anat/sub-01_ses-105t_echo-4_part-mag_T2star.json) + [NIfTI](https://s3.amazonaws.com/openneuro.org/ds007418/sub-01/ses-105t/anat/sub-01_ses-105t_echo-4_part-mag_T2star.nii.gz)
- `DimensionSelector` 选「0.5 mm · 四回波」，`FrameNavigator` 选「0.5 mm · 空间层」。`TransferFunctionEditor`、`FusionLayer` 和 `LandmarkLayer` 也使用这组文件。

**Edlow 7 T**　按需选择其中一个原件，放在 `data/medical/edlow/v2/`。

| 下载文件 | `FrameNavigator` 中的选项 | 空间与用途 |
| --- | --- | --- |
| [VIDEO_1_100_MICRON_MRI_ACQUIRED_FA25_AXIAL.mp4](https://zenodo.org/api/records/5132897/files/VIDEO_1_100_MICRON_MRI_ACQUIRED_FA25_AXIAL.mp4/content) | 高清轴位视频 | 约 147 MB，1,170 帧。可用本机解码器直接播放 |
| [Acquired_FA25_100um.nii.gz](https://zenodo.org/api/records/5132897/files/Acquired_FA25_100um.nii.gz/content) | 0.1 mm · 1148 层 | 下载约 8.27 GB，首次读取另需约 9.58 GB。用于逐层查看原始体数据 |

视频需要频繁逐帧定位时，可在根目录运行 `uv run --locked python tools/prepare_medical_movie.py`。这个[可选工具](../tools/prepare_medical_movie.py)会读取本地 MP4，在同目录的 `.preview/` 生成约 3.63 GB 的索引和亮度数据。完成后重新启动 Demo。只看视频无需下载体数据。

<a id="qin"></a>
### QIN 测量报告和 DICOMweb

`MeasurementReportView` 和 `DicomWebPartsView` 共用 `data/medical/qin/mr-t2/` 下的 **36 个 DICOM 文件**。Demo 在本地构建 DICOMweb 示例，无需配置医院服务器。

| 下载并另存为 | 包内原名 | 解压后的目标文件名 |
| --- | --- | --- |
| [mr.zip](https://services.cancerimagingarchive.net/nbia-api/services/v1/getImage?SeriesInstanceUID=1.3.6.1.4.1.14519.5.2.1.3671.4754.124813816937601110554342446480) | `00000001.dcm` 到 `00000034.dcm` | 按原编号顺序从零重排为 `mr-00.dcm` 到 `mr-33.dcm` |
| [seg.zip](https://services.cancerimagingarchive.net/nbia-api/services/v1/getImage?SeriesInstanceUID=1.2.276.0.7230010.3.1.3.1426846371.15788.1513205142.615) | `00000001.dcm` | `seg-00.dcm` |
| [sr.zip](https://services.cancerimagingarchive.net/nbia-api/services/v1/getImage?SeriesInstanceUID=1.2.276.0.7230010.3.1.3.3166326398.17376.1513205143.350) | `00000001.dcm` | `sr-00.dcm` |

三个包有同名文件。请分别解压到不同临时目录，按表重命名后把 36 个文件放在同一层。该目录中多余的 `.dcm` 会导致整组校验失败。

<details>
<summary>可选做法 · 用 Python 从三个 ZIP 直接生成目标文件</summary>

把三个包按上表命名，直接放进 `data/medical/qin/mr-t2/`。在仓库根目录用 `uv run --locked python` 启动解释器，粘贴下方代码并按空行结束。它只读取表中列出的文件，跳过内容相同的文件，遇到同名不同内容时停止，保留原件。

```python
from pathlib import Path
from zipfile import ZipFile

folder = Path("data/medical/qin/mr-t2")
for kind, count in (("mr", 34), ("seg", 1), ("sr", 1)):
    with ZipFile(folder / f"{kind}.zip") as archive:
        for index in range(count):
            target = folder / f"{kind}-{index:02d}.dcm"
            with archive.open(f"{index + 1:08d}.dcm") as source:
                data = source.read((4 << 20) + 1)
            if len(data) > 4 << 20:
                raise ValueError(target)
            if target.exists() and target.read_bytes() == data:
                continue
            with target.open("xb") as output:
                output.write(data)
```

</details>

<a id="dental"></a>
### 口腔影像、网格与记录

除 DenPAR 原包外，提取指定文件后直接放到目标目录，省去压缩包内的父目录。**只需看牙片或牙周记录时可以跳过三个 GB 级压缩包。**

| 下载与处理 | 保存目录 | 对应组件 |
| --- | --- | --- |
| [DenPAR Radiographs Dataset.zip](https://zenodo.org/api/records/16645076/files/DenPAR%20Radiographs%20Dataset.zip/content) · 141 MB，原样保留 ZIP | `data/medical/denpar/v1/` | `Odontogram`、`SegmentationLayer`、`DentalFilmGrid` 和 `ImageViewport` 的「高清牙片」 |
| [OHXPER_H.parquet](https://huggingface.co/datasets/jamesjiadazhan/NHANES/resolve/dcf8aefe8e20a80e399583950c2fcc320a7ae824/data/2013-2014/Examination/OHXPER_H.parquet) · 约 1.14 MB，保留此版本 | `data/medical/nhanes/2013-2014/` | `PeriodontalChart`，可切换原记录与练习稿 |
| [3485_Clinical_Trial.zip](https://zenodo.org/api/records/11280343/files/3485_Clinical_Trial.zip/content) · 1.29 GB，提取下列 2 个 STL | `data/medical/tanner/v1/` | `MeshView`、`SurfaceMeasureLayer`，查看上下颌 |
| [panoramic_radiography_yolo_dataset_14_classes.zip](https://zenodo.org/api/records/15487430/files/panoramic_radiography_yolo_dataset_14_classes.zip/content) · 1.40 GB，提取下列 4 张原图 | `data/medical/panoramic/15487430/` | `DentalFilmGrid` →「全景片原图」 |
| [DentVoxel_Dataset.zip](https://ndownloader.figshare.com/files/72628483) · 8.80 GB，提取下列 1 个 NIfTI | `data/medical/dentvoxel/v5/` | `CurvedReformatView` →「牙科 CBCT」 |

- **上下颌**　取 `3485_Clinical_Trial/Sirona/T0/` 下的 `3485_OnyxCeph3_Export_OK.stl` 和 `3485_OnyxCeph3_Export_UK.stl`。
- **全景片**　取 `test/images/v60.png`、`train/images/114.jpg`、`train/images/743.jpg`、`train/images/1323.jpg`。保留原图，勿重新编码。
- **CBCT**　仅取 `DentVoxel_Dataset/image/img0001.nii.gz`，目标文件为 `data/medical/dentvoxel/v5/img0001.nii.gz`，约 88 MB，保留 gzip 压缩。

<a id="his"></a>
### HIS 与交换消息

从 MIMIC-IV Demo 2.2 按行选取需要的文件。六份原件合计约 3.83 MB，全部放入 `data/medical/mimic-iv-demo/2.2/hosp/`，保留 `.csv.gz`。多行共用的文件只需下载一次。

| 文件 | 组件与效果 |
| --- | --- |
| [patients.csv.gz](https://physionet.org/files/mimic-iv-demo/2.2/hosp/patients.csv.gz) + [admissions.csv.gz](https://physionet.org/files/mimic-iv-demo/2.2/hosp/admissions.csv.gz) | `PatientBanner` 的就诊摘要 |
| [labevents.csv.gz](https://physionet.org/files/mimic-iv-demo/2.2/hosp/labevents.csv.gz) | `ClinicalValueEdit` 的数值编辑 |
| [labevents.csv.gz](https://physionet.org/files/mimic-iv-demo/2.2/hosp/labevents.csv.gz) + [d_labitems.csv.gz](https://physionet.org/files/mimic-iv-demo/2.2/hosp/d_labitems.csv.gz) | `ResultCellDelegate`、`ReferenceBand`、`Hl7MessageView`、`FhirResourceView` 的结果表、区间和消息示例 |
| [transfers.csv.gz](https://physionet.org/files/mimic-iv-demo/2.2/hosp/transfers.csv.gz) | `BedTile`、`CallTile`、`Wst846MessageView` 的床位、呼叫和消息示例 |
| [d_icd_diagnoses.csv.gz](https://physionet.org/files/mimic-iv-demo/2.2/hosp/d_icd_diagnoses.csv.gz) | `BodySiteMap` 的术语示例 |

<a id="check"></a>
## 没有看到预期画面时

| 现象 | 优先检查 |
| --- | --- |
| 仍提示缺少文件 | 核对当前目录中的 `main.py`，确认没有多放一层 `demo/`、`data/` 或压缩包目录。显示完整扩展名，检查浏览器是否加了 `(1)`、`.txt` 或自动解压了 `.gz`。使用本地普通文件，部分示例会拒绝符号链接 |
| 提示版本或完整性错误 | 文件链接若返回网页，请从[原始来源](../THIRD-PARTY.md#medical-data)选择相同版本。对照文件大小、摘要和配套文件，尤其是回波 JSON、心电文件对、QIN 的全部 36 份文件。不要用编辑器重存原件 |
| 三维体绘制或网格提示 QRhi 不可用 | 在正常桌面会话中启动，检查显卡驱动和 Qt 图形设备。离屏测试环境只能覆盖部分预览。先用 `ImageViewport` 打开 CT 即可单独确认文件是否可读 |
| 大文件首次加载较慢 | 检查磁盘余量和目录写入权限。`.preview/` 与 `.spatial-cache/` 由本机按需生成，无需下载或从其他机器复制 |
| 展墙按钮不可用或数量不对 | 按[清单](#gallery)核对文件名、大小和两个扫描目录。点「重新读取」，再选「展墙」与「查看全部」。在「检查器 → 图层」核对已显示数量 |

[回到示例入口](#quick) · [第三方说明](../THIRD-PARTY.md) · [返回 README](../README.md)
