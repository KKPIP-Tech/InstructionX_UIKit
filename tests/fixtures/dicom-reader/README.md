# DICOM 分割独立回读

测试使用 DCMTK 3.6.9 及 CMake 构建小型读片器。只输入 `test_medical_seg_output.py` 在临时目录生成的合成对象。UIKit 和 Demo 均不链接该工具，仓库不分发 DCMTK、二进制文件或医学数据。

请在仓库根目录使用与 DCMTK 相同的工具链。以下为 Windows 的单配置构建示例，`DCMTK_DIR` 指向本机含 `DCMTKConfig.cmake` 的目录，`UIKIT_DCMTK` 指向含 `dcm2json` 的目录。

```powershell
cmake -S tests/fixtures/dicom-reader -B temp/med-local-reader -G Ninja -DCMAKE_BUILD_TYPE=Release "-DDCMTK_DIR=$env:DCMTK_DIR"
cmake --build temp/med-local-reader --config Release
$env:UIKIT_SEG_READER = (Resolve-Path temp/med-local-reader).Path
.venv/Scripts/python.exe tests/test_medical_seg_output.py
```

多配置构建的可执行文件通常位于 `Release` 子目录，请将 `UIKIT_SEG_READER` 指向实际目录。显式设置后，工具缺失或读回失败均使测试失败。仅设置 `UIKIT_DCMTK` 时会尝试同目录的读片器，若缺失，测试日志只记载 `dcm2json` 证据。未配置外部工具时仅进行库内读写回归。

- 二值和分数对象通过 `dcmseg` 拆帧，再比较所有像素。
- 8 位及 16 位标签图通过 `dcmdata` 核对像素平面。此项未覆盖其他软件对标签图语义和业务操作的解释。
- 五组对象还通过 `dcm2json` 检查像素流、位宽、源帧引用和空间位置。测试中保留所有位对齐与末尾填充断言。
