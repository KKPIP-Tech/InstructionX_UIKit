# -*- coding: utf-8 -*-
"""从小米官方 MiSans Global 完整包重建 UIKit 内嵌资源，不下载或修改字库。

先阅读 https://hyperos.mi.com/font/zh/download/ 上的许可协议。原始压缩包仅作本地
构建输入。更新来源时请核对许可、文件清单、字族名称与校验值，并同步第三方声明。
"""

import argparse
import hashlib
import os
from io import BytesIO
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from PySide6.QtCore import QFile, QIODevice, QLibraryInfo, QResource


_ROOT = Path(__file__).resolve().parents[1]
_TARGET = _ROOT / "InstructionX_UIKit" / "resources" / "uikit.rcc"
_SHA256 = "2322a01e3138661a3d76980cfd8167f704bbea60445df94a00c79d3d6ae85b57"
_FILES = (
    "misansvf", "misanslatinvf", "misanstcvf", "misansl3", "misanstibetanvf",
    "misansarabicvf", "misansdevanagarivf", "misansgurmukhivf", "misansgujarativf",
    "misansthaivf", "misanslaovf", "misansmyanmarvf", "misanskhmervf",
)
_PREFIX = "/InstructionX_UIKit/fonts"


def _source_fonts(source, folder):
    """只读取固定版本的顶层可变 TTF 和仅有常规字重的 L3，跳过重复格式。"""
    with source.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != _SHA256:
            raise ValueError("压缩包与已核验版本不一致，请先核对官方来源和版本")
        with ZipFile(stream) as archive:
            for item in archive.namelist():
                if item.startswith("__") or not item.endswith(".zip"):
                    continue
                with ZipFile(BytesIO(archive.read(item))) as group:
                    for entry in group.namelist():
                        if entry.count("/") != 1 or not entry.endswith(".ttf"):
                            continue
                        name = entry.split("/")[-1][:-4].replace(" ", "").lower()
                        if name in _FILES:
                            path = folder / (name + ".ttf")
                            with path.open("xb") as output:
                                output.write(group.read(entry))
                            # 固定资源元数据，避免构建时间改变二进制内容。
                            os.utime(path, (0, 0))
    if {p.stem for p in folder.glob("*.ttf")} != set(_FILES):
        raise ValueError("压缩包缺少所需的完整字库")


def _verify(resource, folder):
    """核对 Qt 读取到的字节与原始字体完全相同。"""
    if not QResource.registerResource(str(resource)):
        raise RuntimeError("Qt 无法注册新构建的资源")
    try:
        for name in _FILES:
            font = QFile(f":{_PREFIX}/{name}.ttf")
            if not font.open(QIODevice.ReadOnly):
                raise RuntimeError(f"Qt 无法读取 {name}")
            try:
                if bytes(font.readAll()) != (folder / (name + ".ttf")).read_bytes():
                    raise ValueError(f"字库字节不一致，已停止构建 {name}")
            finally:
                font.close()
    finally:
        QResource.unregisterResource(str(resource))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="官方 MiSans_Global_ALL.zip 的本地路径")
    args = parser.parse_args()
    tool_dir = Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.LibraryExecutablesPath))
    rcc = tool_dir / ("rcc.exe" if os.name == "nt" else "rcc")
    _TARGET.parent.mkdir(parents=True, exist_ok=True)
    staging = _ROOT / "temp"
    staging.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=staging) as tmp:
        folder = Path(tmp)
        _source_fonts(args.archive, folder)
        qrc = folder / "uikit.xml"
        files = "".join(f"<file>{name}.ttf</file>" for name in _FILES)
        qrc.write_text(f'<RCC><qresource prefix="{_PREFIX}">{files}</qresource></RCC>',
                       encoding="utf-8")
        resource = folder / _TARGET.name
        subprocess.run([str(rcc), "--binary", "--compress-algo", "zlib", "--compress", "9",
                        "--threshold", "0", "-o", str(resource), str(qrc)], check=True)
        _verify(resource, folder)
        resource.replace(_TARGET)
    print(f"已核验并嵌入 {len(_FILES)} 个完整字库，共 {_TARGET.stat().st_size} 字节")


if __name__ == "__main__":
    main()
