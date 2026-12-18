# -*- coding: utf-8 -*-
"""可选的离线开发工具。只在修改折线着色器后用现有 PySide6 的 qsb 重建。"""

from pathlib import Path
import os
import subprocess
import tempfile

import PySide6
from PySide6.QtGui import QShader


def main() -> int:
    directory = Path(__file__).resolve().parents[1] / "InstructionX_UIKit/charts/shaders"
    package = Path(PySide6.__file__).resolve().parent
    executable = "qsb.exe" if os.name == "nt" else "qsb"
    tool = next((path for root in (package, package / "Qt/libexec", package / "Qt/bin")
                 if (path := root / executable).is_file()), None)
    if tool is None:
        raise SystemExit("当前 PySide6 未附带 qsb，可直接使用已提交的着色器包")
    outputs = {}
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        for filename in ("line.vert", "line.frag"):
            source = directory / filename
            target = Path(temp) / f"{filename}.qsb"
            subprocess.run([str(tool), "--qt6", "-o", str(target), str(source)],
                           check=True, timeout=30)
            data = target.read_bytes()
            shader = QShader.fromSerialized(data)
            if not shader.isValid():
                raise SystemExit(f"无效的着色器包 {filename}")
            outputs[directory / target.name] = data
    for path, data in outputs.items():
        path.write_bytes(data)
        print(f"已生成 {path.name}，共 {len(data)} 字节")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
