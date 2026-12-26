# Set up the Demo datasets

[简体中文](DEMO-DATA.md) · [Back to the README](../README.en.md#demo-data) · [Sources, licenses and checksums](../THIRD-PARTY.md#medical-data)

**Choose the examples you want.** The instruments, standard widgets, charts and node editor work out of the box. To check your directory layout, start with the two small ECG files. The two 3D scenes in the README need about **645 MB** in total. You can skip the full research datasets and laser scans.

[Start with the screenshots](#quick) · [SpatialView](#spatial) · [225 objects](#gallery) · [ECG and monitoring](#signals) · [CT](#ct) · [MRI and video](#mri) · [Measurement reports](#qin) · [Dental](#dental) · [HIS](#his) · [Troubleshooting](#check)

<a id="quick"></a>
## Start with the screenshots

1. Find the repository root containing `main.py` and `uv.lock`. Create `data/` and the subdirectories you need here. All paths below are relative to this root.
2. Follow a file link or right-click and choose **Save link as**. Preserve the original bytes, case, spaces and extensions. If your browser suggests `content`, `download` or a number, use the filename shown here.
3. Run `uv run --locked main.py` at the root. Search the sidebar for the terms below. The guide uses Chinese labels and accepts English class names. Use the buttons below to refresh an open page.

| Preview | Download | What to do in the guide |
| --- | --- | --- |
| [Primary flight display](screenshots/primary_light.png) and [radar](screenshots/radar_dark.png) | None. The Demo simulates live inputs and uses [local extracts for San Francisco Bay](../THIRD-PARTY.md#6-demo-地理数据) | Search for `B02` or `R02`. Open **飞行与航行仪表（EXP）** for the [live overview](screenshots/flight_dark.png) |
| Twelve-lead ECG | [00001_hr.hea](https://physionet.org/files/ptb-xl/1.0.3/records500/00000/00001_hr.hea) + [00001_hr.dat](https://physionet.org/files/ptb-xl/1.0.3/records500/00000/00001_hr.dat), about 121 KB total | Search for `PTB-XL` → **重新读取** (Reload). Expect a 500 Hz, 10-second record in a 3 × 4 layout with a rhythm strip |
| [Whole-body shark CT](screenshots/medical_volume_dark.png) and [multiplanar reconstruction](screenshots/medical_mpr_light.png) | [Original shark CT ZIP](https://ndownloader.figshare.com/files/7350949), about 143 MB. **Keep it zipped** | Search for `VolumeView` or `MprView` → **鲨鱼全身 CT** → **读取示例** (Load example). Both pages share the same 529 slices |
| [3D Gaussian gallery](screenshots/gallery_dark.png) | Try [22860.ply](https://huggingface.co/datasets/cfahlgren1/met-splats-ply/resolve/20715946bd3db099180d3acf2a56513e64c22f8e/splats32k/22860.ply) + [200.ply](https://huggingface.co/datasets/cfahlgren1/met-splats-ply/resolve/20715946bd3db099180d3acf2a56513e64c22f8e/splats32k/200.ply) first. The screenshot uses [all 225 objects](#gallery), about 501 MB | Search for `SpatialView` → **高斯外观** (Gaussian splats) → **重新读取** → **展墙** (Gallery) → **查看全部** (Show all) |

These examples use the following files relative to `main.py`.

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
<summary>Optional · Download the ECG and shark CT directly into the right folders</summary>

Run these commands at the repository root with curl 8.10.0 or newer. Use the first two lines together for the ECG or just the third for CT. On macOS and Linux replace `curl.exe` with `curl`. The commands create the directories and [skip existing files](https://github.com/curl/curl/blob/master/docs/cmdline-opts/skip-existing.md). Move incomplete files aside before retrying.

```powershell
curl.exe --disable --fail --location --retry 3 --skip-existing --remove-on-error --create-dirs --output "data/medical/ptb-xl/1.0.3/00001_hr.hea" "https://physionet.org/files/ptb-xl/1.0.3/records500/00000/00001_hr.hea"
curl.exe --disable --fail --location --retry 3 --skip-existing --remove-on-error --create-dirs --output "data/medical/ptb-xl/1.0.3/00001_hr.dat" "https://physionet.org/files/ptb-xl/1.0.3/records500/00000/00001_hr.dat"
curl.exe --disable --fail --location --retry 3 --skip-existing --remove-on-error --create-dirs --output "data/medical/shark/v1/RMNH.PISC.34025 Halaelurus boesemani.zip" "https://ndownloader.figshare.com/files/7350949"
```

The gallery has its own [batch download command](#gallery).

</details>

> The original publishers host the data and models. Review the notices for [medical data](../THIRD-PARTY.md#medical-data), [spatial assets](../THIRD-PARTY.md#spatial-demo) and [screenshot credits](../THIRD-PARTY.md#demo-screenshots) before use. Git ignores the top-level `data/` directory. The Demo and tests run without these files and never download them automatically. The examples are for UI development and demonstrations only.

<a id="spatial"></a>
## SpatialView

Open **高级组件 → 图形与节点 → SpatialView 空间视图（EXP）**. Select a scene and click **重新读取** (Reload). Each scene works independently. [SpatialView integration guide](SpatialView.en.md)

| Scene and download | Destination | What to expect |
| --- | --- | --- |
| 激光地图 (Laser map) · [ETH stairs](https://www.research-collection.ethz.ch/bitstreams/745b3beb-5294-4914-b7b6-b7a749d12634/download), about 2.92 GB | `data/spatial/stairs_26-Aug-2011-14_26_14.zip`. Keep the ZIP | In the inspector choose **室内楼梯**. **融合图** has 464,283 points. **逐站全量** loads 5,713,509 points from 31 stations. **分块** builds a local cache on first use |
| 数字孪生 (Digital twin) · [TurtleBot3](https://github.com/ROBOTIS-GIT/turtlebot3/archive/refs/heads/main.zip), about 8.9 MB | `data/spatial/turtlebot3-main.zip`. Keep the ZIP | Switch between `Burger` and `Waffle Pi`. The Demo simulates joints and sensors. No ROS installation is needed |
| 高斯外观 (Gaussian splats) · [Museum models](#gallery) | `data/spatial/splats32k/` with a numeric `.ply` filename per object | Rotate a model in **单件** (Single). Two distinct IDs enable **展墙** (Gallery) |

You can also extract the stairs archive. Check for `data/spatial/stairs_26-Aug-2011-14_26_14/vtk/globalMap.vtk` with `leica/`, `csv_global/` and `vtk/` side by side. Avoid nesting two folders with the same name. If both formats exist, the ZIP takes priority. The robot ZIP must contain `turtlebot3-main/turtlebot3_description/`. The upstream revision checked here is `328f6c97d369e60ee237a49ee5362946e169954b`.

<a id="gallery"></a>
### Reproduce the 225-object gallery

The [download list](samples/spatial-gallery-225.txt) contains one URL per line from a [fixed revision of The Met in 3D](https://huggingface.co/datasets/cfahlgren1/met-splats-ply/tree/20715946bd3db099180d3acf2a56513e64c22f8e/splats32k). Import the list into a download manager, set the destination to `data/spatial/splats32k/` and keep the original filenames. **The Demo reads the PLY files themselves.**

Alternatively, run the following command at the repository root with [curl 8.13.0 or newer](https://github.com/curl/curl/blob/master/docs/cmdline-opts/url.md). Use `curl.exe` in PowerShell. On macOS and Linux replace `curl.exe` with `curl`.

```powershell
curl.exe --disable --fail --location --retry 3 --skip-existing --remove-on-error --create-dirs --output-dir data/spatial/splats32k --url "@docs/samples/spatial-gallery-225.txt"
```

- The command creates the directory and [skips existing files](https://github.com/curl/curl/blob/master/docs/cmdline-opts/skip-existing.md). Each file in this list is 2,228,639 bytes, or 501,443,775 bytes in total. Move incomplete files aside before retrying an interrupted download.
- The Demo scans both `data/spatial/` and its `splats32k/` subdirectory. The parent wins for duplicate IDs. Extra IDs also appear in the gallery. To match the screenshot, use exactly the 225 distinct IDs on the list across these folders and keep the original binary 3DGS PLY files.
- Select **高斯外观** and reload. Switch to dark mode, collapse **检查器** (Inspector), then choose **展墙** and **查看全部**. After loading, open the inspector to check for **已显示 225 / 225 件**. The viewport aspect ratio determines the layout. Re-enter gallery mode after resizing to reflow the grid.

<a id="medical"></a>
## Medical data visualization and HIS

Search for class names in **医疗数据可视化与HIS系统（EXP）**. Save the files directly in the final directories shown below. On pages with several datasets the Demo selects the first available example. Use the dropdown to switch. **下载页** opens the source in your browser. **读取示例** checks the local files. [Widget guide](USAGE.md#medical-demo) · [Using your own data](USAGE.md#medical-contract)

<a id="signals"></a>
### ECG, EEG and device data

| Files to download | Destination | Where to open |
| --- | --- | --- |
| PTB-XL · [00001_hr.hea](https://physionet.org/files/ptb-xl/1.0.3/records500/00000/00001_hr.hea) + [00001_hr.dat](https://physionet.org/files/ptb-xl/1.0.3/records500/00000/00001_hr.dat) | `data/medical/ptb-xl/1.0.3/` | `EcgView`, `WaveformView` and `SignalCaliperLayer`. Choose **心电 WFDB** in the last two |
| EEGMMIDB · [S001R03.edf](https://physionet.org/files/eegmmidb/1.0.0/S001/S001R03.edf) | `data/medical/eegmmidb/1.0.0/S001/` | `WaveformView` or `SignalCaliperLayer` → **脑电 EDF+** for 64-channel playback |
| BIDMC · [bidmc_01_Numerics.csv](https://physionet.org/files/bidmc/1.0.0/bidmc_csv/bidmc_01_Numerics.csv) | `data/medical/bidmc/1.0.0/bidmc_csv/` | `MetricTile` and `VendorFieldView` read the same numeric table |
| OpenNeuro · [sub-xp101_task-eegNF_eeg.vhdr](https://s3.amazonaws.com/openneuro.org/ds002336/sub-xp101/eeg/sub-xp101_task-eegNF_eeg.vhdr) | `data/medical/openneuro/ds002336/2.0.2/sub-xp101/eeg/` | `ElectrodeMap` → **19 点阻抗** for 19 impedance readings at illustrative positions |
| OpenNeuro · [sub-01_ses-body_coordsystem.json](https://s3.amazonaws.com/openneuro.org/ds004460/sub-01/ses-body/eeg/sub-01_ses-body_coordsystem.json) + [sub-01_ses-body_electrodes.tsv](https://s3.amazonaws.com/openneuro.org/ds004460/sub-01/ses-body/eeg/sub-01_ses-body_electrodes.tsv) | `data/medical/openneuro/ds004460/1.1.0/sub-01/ses-body/eeg/` | `ElectrodeMap` → **128 点实测** for measured positions. Both files are required |

The ECG header is 605 bytes and the signal file is 120,000 bytes. The publisher uses `records500/00000/` on its server. Locally both files go directly in `1.0.3/`. Saving `.hea` in a text editor can change the line endings or append `.txt`. If you opened `EcgView` before adding the files, reload the `PTB-XL` data source page, then restart the Demo to refresh the separate ECG page.

<a id="ct"></a>
### CT and 3D reconstruction

Pick either dataset and **keep the original ZIP intact**. If your browser expands archives automatically, use **Save link as** to keep the original.

| Original file | Destination | What to expect |
| --- | --- | --- |
| [RMNH.PISC.34025 Halaelurus boesemani.zip](https://ndownloader.figshare.com/files/7350949) · 143 MB | `data/medical/shark/v1/` | **鲨鱼全身 CT** has 529 slices of 512 × 512 pixels. For the screenshots, reset `VolumeView` to the side view in dark mode and open `MprView` in light mode |
| [ImSURE_Anisotropic_Phantom.zip](https://ndownloader.figshare.com/files/31768106) · 5.6 MB | `data/medical/imsure/v1/` | **各向异性体模** has 291 slices. Try scrolling through slices and dragging with the right mouse button to adjust the window in `ImageViewport` |

Both datasets also work with `DicomElementView`, `SeriesStrip`, `OrientationLayer`, `WindowLevelEditor`, `AnnotationLayer`, `CrosshairLayer` and `CurvedReformatView`. The full 3D previews require a working QRhi device.

<a id="mri"></a>
### Multi-echo MRI and video

Download **both JSON and NIfTI** with the same filename prefix for every echo. Keep the `.nii.gz` files compressed. Use **Save link as** for individual JSON files. Each study works independently. Notice the different version directories.

**Resting state · OpenNeuro ds006926 v1.0.0** — 6 files, about 164 MB.

- Save to `data/medical/openneuro/ds006926/1.0.0/sub-a01/func/`.
- The filename prefix is `sub-a01_task-rest_acq-tr1800_echo-{1,2,3}_part-mag_bold`. The braces show the individual echo numbers.
- **1** [JSON](https://s3.amazonaws.com/openneuro.org/ds006926/sub-a01/func/sub-a01_task-rest_acq-tr1800_echo-1_part-mag_bold.json) + [NIfTI](https://s3.amazonaws.com/openneuro.org/ds006926/sub-a01/func/sub-a01_task-rest_acq-tr1800_echo-1_part-mag_bold.nii.gz) · **2** [JSON](https://s3.amazonaws.com/openneuro.org/ds006926/sub-a01/func/sub-a01_task-rest_acq-tr1800_echo-2_part-mag_bold.json) + [NIfTI](https://s3.amazonaws.com/openneuro.org/ds006926/sub-a01/func/sub-a01_task-rest_acq-tr1800_echo-2_part-mag_bold.nii.gz) · **3** [JSON](https://s3.amazonaws.com/openneuro.org/ds006926/sub-a01/func/sub-a01_task-rest_acq-tr1800_echo-3_part-mag_bold.json) + [NIfTI](https://s3.amazonaws.com/openneuro.org/ds006926/sub-a01/func/sub-a01_task-rest_acq-tr1800_echo-3_part-mag_bold.nii.gz)
- Open `DimensionSelector` or `FrameNavigator` and choose **静息态 · 200 帧** for the time series.

**Four echoes · OpenNeuro ds007418 v1.0.5** — 8 files, about 369 MB.

- Save to `data/medical/openneuro/ds007418/sub-01/ses-105t/anat/`. Omit the `1.0.5/` directory here.
- The filename prefix is `sub-01_ses-105t_echo-{1,2,3,4}_part-mag_T2star`.
- **1** [JSON](https://s3.amazonaws.com/openneuro.org/ds007418/sub-01/ses-105t/anat/sub-01_ses-105t_echo-1_part-mag_T2star.json) + [NIfTI](https://s3.amazonaws.com/openneuro.org/ds007418/sub-01/ses-105t/anat/sub-01_ses-105t_echo-1_part-mag_T2star.nii.gz) · **2** [JSON](https://s3.amazonaws.com/openneuro.org/ds007418/sub-01/ses-105t/anat/sub-01_ses-105t_echo-2_part-mag_T2star.json) + [NIfTI](https://s3.amazonaws.com/openneuro.org/ds007418/sub-01/ses-105t/anat/sub-01_ses-105t_echo-2_part-mag_T2star.nii.gz) · **3** [JSON](https://s3.amazonaws.com/openneuro.org/ds007418/sub-01/ses-105t/anat/sub-01_ses-105t_echo-3_part-mag_T2star.json) + [NIfTI](https://s3.amazonaws.com/openneuro.org/ds007418/sub-01/ses-105t/anat/sub-01_ses-105t_echo-3_part-mag_T2star.nii.gz) · **4** [JSON](https://s3.amazonaws.com/openneuro.org/ds007418/sub-01/ses-105t/anat/sub-01_ses-105t_echo-4_part-mag_T2star.json) + [NIfTI](https://s3.amazonaws.com/openneuro.org/ds007418/sub-01/ses-105t/anat/sub-01_ses-105t_echo-4_part-mag_T2star.nii.gz)
- Select **0.5 mm · 四回波** in `DimensionSelector` or **0.5 mm · 空间层** in `FrameNavigator`. `TransferFunctionEditor`, `FusionLayer` and `LandmarkLayer` use the same set.

**Edlow 7 T** — choose either file and save it in `data/medical/edlow/v2/`.

| File | `FrameNavigator` option | Size and use |
| --- | --- | --- |
| [VIDEO_1_100_MICRON_MRI_ACQUIRED_FA25_AXIAL.mp4](https://zenodo.org/api/records/5132897/files/VIDEO_1_100_MICRON_MRI_ACQUIRED_FA25_AXIAL.mp4/content) | 高清轴位视频 | About 147 MB with 1,170 frames. Play directly with a local decoder |
| [Acquired_FA25_100um.nii.gz](https://zenodo.org/api/records/5132897/files/Acquired_FA25_100um.nii.gz/content) | 0.1 mm · 1148 层 | About 8.27 GB to download plus 9.58 GB for the first load. Browse individual slices of the original volume |

For frequent frame seeking, optionally run `uv run --locked python tools/prepare_medical_movie.py` at the root. The [local tool](../tools/prepare_medical_movie.py) reads the MP4 and creates about 3.63 GB of indexes and luminance data in the adjacent `.preview/` directory. Restart the Demo afterwards. The MP4 alone is enough for video playback.

<a id="qin"></a>
### QIN measurement reports and DICOMweb

`MeasurementReportView` and `DicomWebPartsView` share **36 DICOM files** in `data/medical/qin/mr-t2/`. The Demo builds the DICOMweb example locally. No hospital server is required.

| Download and save as | Original name in ZIP | Final filename |
| --- | --- | --- |
| [mr.zip](https://services.cancerimagingarchive.net/nbia-api/services/v1/getImage?SeriesInstanceUID=1.3.6.1.4.1.14519.5.2.1.3671.4754.124813816937601110554342446480) | `00000001.dcm` through `00000034.dcm` | Keep the source order and renumber from zero, `mr-00.dcm` through `mr-33.dcm` |
| [seg.zip](https://services.cancerimagingarchive.net/nbia-api/services/v1/getImage?SeriesInstanceUID=1.2.276.0.7230010.3.1.3.1426846371.15788.1513205142.615) | `00000001.dcm` | `seg-00.dcm` |
| [sr.zip](https://services.cancerimagingarchive.net/nbia-api/services/v1/getImage?SeriesInstanceUID=1.2.276.0.7230010.3.1.3.3166326398.17376.1513205143.350) | `00000001.dcm` | `sr-00.dcm` |

All three ZIPs contain a file with the same name. Extract them into separate temporary folders, rename the files as shown and put all 36 files in the destination at the same level. Additional `.dcm` files will cause the integrity check to fail.

<details>
<summary>Optional · Extract the files directly from the three ZIPs using Python</summary>

Save the three ZIPs under the names above in `data/medical/qin/mr-t2/`. Start the interpreter with `uv run --locked python` at the repository root. Paste the code below, then enter a blank line. It reads only the specified files, skips identical copies and stops if the destination contains a different file with the same name.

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
### Dental images, meshes and records

Keep the DenPAR ZIP intact. For the other archives, extract just the specified files and place them directly in the destination, omitting the archive's parent folders. **For intraoral images or periodontal records, you can skip all three multi-gigabyte archives.**

| Download and preparation | Destination | Widgets |
| --- | --- | --- |
| [DenPAR Radiographs Dataset.zip](https://zenodo.org/api/records/16645076/files/DenPAR%20Radiographs%20Dataset.zip/content) · 141 MB. Keep the ZIP | `data/medical/denpar/v1/` | `Odontogram`, `SegmentationLayer`, `DentalFilmGrid` and the **高清牙片** option in `ImageViewport` |
| [OHXPER_H.parquet](https://huggingface.co/datasets/jamesjiadazhan/NHANES/resolve/dcf8aefe8e20a80e399583950c2fcc320a7ae824/data/2013-2014/Examination/OHXPER_H.parquet) · About 1.14 MB. Keep this version | `data/medical/nhanes/2013-2014/` | `PeriodontalChart` switches between the original and a practice copy |
| [3485_Clinical_Trial.zip](https://zenodo.org/api/records/11280343/files/3485_Clinical_Trial.zip/content) · 1.29 GB. Extract the two STL files below | `data/medical/tanner/v1/` | `MeshView` and `SurfaceMeasureLayer` for both jaws |
| [panoramic_radiography_yolo_dataset_14_classes.zip](https://zenodo.org/api/records/15487430/files/panoramic_radiography_yolo_dataset_14_classes.zip/content) · 1.40 GB. Extract the four images below | `data/medical/panoramic/15487430/` | `DentalFilmGrid` → **全景片原图** |
| [DentVoxel_Dataset.zip](https://ndownloader.figshare.com/files/72628483) · 8.80 GB. Extract the NIfTI below | `data/medical/dentvoxel/v5/` | `CurvedReformatView` → **牙科 CBCT** |

- **Jaw scans** — take `3485_OnyxCeph3_Export_OK.stl` and `3485_OnyxCeph3_Export_UK.stl` from `3485_Clinical_Trial/Sirona/T0/`.
- **Panoramic images** — take `test/images/v60.png`, `train/images/114.jpg`, `train/images/743.jpg` and `train/images/1323.jpg`. Preserve the original image encoding.
- **CBCT** — extract only `DentVoxel_Dataset/image/img0001.nii.gz` to `data/medical/dentvoxel/v5/img0001.nii.gz`, about 88 MB. Keep the gzip layer intact.

<a id="his"></a>
### HIS and message viewers

Choose the rows you need from MIMIC-IV Demo 2.2. All six files together are about 3.83 MB. Place them in `data/medical/mimic-iv-demo/2.2/hosp/` and keep the `.csv.gz` extension. Shared files only need to be downloaded once.

| Files | Widgets and examples |
| --- | --- |
| [patients.csv.gz](https://physionet.org/files/mimic-iv-demo/2.2/hosp/patients.csv.gz) + [admissions.csv.gz](https://physionet.org/files/mimic-iv-demo/2.2/hosp/admissions.csv.gz) | Visit summary in `PatientBanner` |
| [labevents.csv.gz](https://physionet.org/files/mimic-iv-demo/2.2/hosp/labevents.csv.gz) | Numeric editing in `ClinicalValueEdit` |
| [labevents.csv.gz](https://physionet.org/files/mimic-iv-demo/2.2/hosp/labevents.csv.gz) + [d_labitems.csv.gz](https://physionet.org/files/mimic-iv-demo/2.2/hosp/d_labitems.csv.gz) | Results, intervals and messages in `ResultCellDelegate`, `ReferenceBand`, `Hl7MessageView` and `FhirResourceView` |
| [transfers.csv.gz](https://physionet.org/files/mimic-iv-demo/2.2/hosp/transfers.csv.gz) | Beds, calls and messages in `BedTile`, `CallTile` and `Wst846MessageView` |
| [d_icd_diagnoses.csv.gz](https://physionet.org/files/mimic-iv-demo/2.2/hosp/d_icd_diagnoses.csv.gz) | Terminology in `BodySiteMap` |

<a id="check"></a>
## Troubleshooting

| Symptom | Check first |
| --- | --- |
| The guide still requests files | Confirm that `main.py` is in the current directory. Check for an extra `demo/`, `data/` or archive folder. Show file extensions and look for `(1)`, an added `.txt` or an automatically expanded `.gz`. Use regular local files. Some examples reject symbolic links |
| Version or integrity error | If a link returns a web page, select the matching version at the [original source](../THIRD-PARTY.md#medical-data). Compare file sizes and digests, and check for the echo JSON files, both ECG files or all 36 QIN files. Avoid resaving originals in an editor |
| A volume or mesh preview reports that QRhi is unavailable | Run in a desktop session and check the graphics driver and Qt graphics device. Offscreen tests cover only some previews. To check the CT file separately, open it in `ImageViewport` |
| Slow first load | Check free disk space and write access. The Demo generates `.preview/` and `.spatial-cache/` locally as needed. You can leave caches on the machine that created them |
| Gallery disabled or object count differs | Check names and sizes against the [list](#gallery) in both folders. Click **重新读取**, **展墙** and **查看全部**. Check the displayed count under **检查器 → 图层** |

[Back to examples](#quick) · [Third-party notices](../THIRD-PARTY.md) · [Back to the README](../README.en.md)
