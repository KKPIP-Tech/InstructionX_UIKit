# 医疗界面的离线测试

在仓库根目录、`uniform_test` 分支执行。测试进程和 Demo 都使用 PySide6 6.12.0。安装 Python 依赖后，测试不需要联网获取医疗样本。

```powershell
uv sync --locked --no-install-project
uv run --no-sync python tools/check_qt_lock.py
uv run --no-sync python tools/run_test_wall.py --pattern "test_medical_*.py" --platform offscreen --font-dir "C:/Windows/Fonts" --timeout 300
```

## 输入选择

默认按仓库根目录下 `data/medical/` 的布局检查文件。每组输入单独选择。设置 `UIKIT_MEDICAL_SAMPLE_ROOT` 时，测试从该目录的 `data/medical/` 查找，目录结构和 [第三方说明](../THIRD-PARTY.md#medical-data) 一致。变量只用于独立测试的输入选择，实际启动 Demo 时仍由 Demo 决定文件位置。

- 文件齐全时走原始校验、解析和显示。原始文件的摘要、权限或内容错误会导致检查失败。
- 没有目录、文件缺失或缺少配套文件时，测试在内存或临时目录构造小型数据。不会在目标目录补写缺件，也不要求下载文件。已有完整输入的其他组仍使用原件。
- 额外的错误文件、空状态和边界检查始终执行。测试生成的格式样本、模拟字段、临时路径和读取回调仅存在于测试分支。Demo 没有数据时仍提供空态和由使用者触发的外链。
- JPEG-LS 的独立对照文件按同一个测试根目录下的 `temp/med-codecs/` 查找。没有这些文件时仍逐帧验证内置测试码流。
- 有原始 MP4 时直接解码，若同时有配套索引，还校验原尺寸的逐帧数据。没有视频时，使用按需生成的时间轴和可用的 Qt 本地编解码器。没有原生设备的执行器检查软件路径、文件内容和小型几何数据。
- 文件组的输入来源在日志中标记为“本机原件”或“测试生成”。使用生成输入只能验证对应功能，不能替代第三方互操作性、受限格式原件、真实设备显示帧率或端到端延迟的验收。

在已保存真实数据的开发机上，可在进程范围内用空路径复查。命令结束后恢复原设置。

```powershell
$previous = $env:UIKIT_MEDICAL_SAMPLE_ROOT
try {
    $env:UIKIT_MEDICAL_SAMPLE_ROOT = Join-Path $PWD ("temp/empty-" + [guid]::NewGuid().ToString("N"))
    uv run --no-sync python tools/run_test_wall.py --pattern "test_medical_*.py" --platform offscreen --font-dir "C:/Windows/Fonts" --timeout 300
} finally {
    $env:UIKIT_MEDICAL_SAMPLE_ROOT = $previous
}
```

`test_medical_adaptive_inputs.py` 还会分别验证目录不存在、缺件、同尺寸坏文件和无权限。使用真实数据时，Demo 原有的校验缓存仍保留在被忽略的本地目录。请勿提交任何原件、解码缓存或测试截图。

## 独立原件与外部读回

这些检查使用本机已有的测试资料或工具。只对当前进程设置相应路径。日常无数据运行无需获取它们，也不会自动下载。为避免误用其他数据，请先核对各脚本规定的文件名、内容和校验值。

| 环境变量 | 目录与核验范围 |
| --- | --- |
| `UIKIT_WST_REFERENCES` | [检验目录](test_medical_wst_catalog.py)读取 `references.json`，核对 11 组附录。机构变体独立计数。如需强制核对本地变体，另设 `UIKIT_WST_REQUIRE_LOCAL=1`，缺失时应失败。 |
| `UIKIT_ECG_REFERENCES` | [心电对照](test_medical_scp.py)检查 `Example.dcm`、`Example.scp` 和 `Example.xml` 的校验值、导联与逐点结果。 |
| `UIKIT_VIDEO_REFERENCES` | [外部影片](test_medical_dicom_video.py)使用 `clip4.1.mp4`、`clip4.2.mp4`、`clip5.1.mp4`，对照规定的颜色与时序。设 `UIKIT_VIDEO_REQUIRED=1` 时，[解码检查](test_medical_video_reader.py)要求相应编解码能力。 |
| `UIKIT_DCMTK` | 指向含 `dcm2json` 的工具目录，分别运行 [SR](test_medical_sr_output.py)、[SEG](test_medical_seg_output.py) 和 [GSPS](test_medical_gsps_output.py) 回读。 |
| `UIKIT_SEG_READER` | 与 `UIKIT_DCMTK` 配合，指定含独立分割读片器的目录，见[构建说明](fixtures/dicom-reader/README.md)。 |

各脚本可以单独运行，也可配置好环境后执行 `python tests/run_invariants.py --full`。在日志中区分生成输入、本机原件和独立工具读回。单项通过不能补齐没有提供的原件、硬件或机构变体。
