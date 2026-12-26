# -*- coding: utf-8 -*-
"""使用已安装的 PySide6 qsb 离线重建跨后端着色器包。"""

from pathlib import Path
import argparse
import os
import subprocess
import tempfile

import PySide6
from PySide6.QtGui import QShader


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=("line", "echo", "sonar", "medical"), default="line", nargs="?")
    name = parser.parse_args().name
    folder = {"line": "charts", "medical": "medical"}.get(name, "_instruments")
    directory = Path(__file__).resolve().parents[1] / "InstructionX_UIKit" / folder / "shaders"
    package = Path(PySide6.__file__).resolve().parent
    executable = "qsb.exe" if os.name == "nt" else "qsb"
    tool = next((path for root in (package, package / "Qt/libexec", package / "Qt/bin")
                 if (path := root / executable).is_file()), None)
    if tool is None:
        raise SystemExit("当前 PySide6 未附带 qsb，可直接使用已提交的着色器包")
    outputs = {}
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        # 声呐和雷达共用 echo.vert，声呐只替换片段着色器。
        groups = {"sonar": ("sonar.frag",),
                  "medical": ("wave.vert", "wave.frag", "surface.vert", "surface.frag",
                              "sections.vert", "sections.frag",
                              "curved.vert", "curved.frag",
                              "mask.vert", "mask.frag",
                              "fusion.vert", "fusion.frag",
                              "plane.vert", "plane.frag", "volume.frag", "mesh.vert", "mesh.frag")}
        for filename in groups.get(name, (f"{name}.vert", f"{name}.frag")):
            source = directory / filename
            target = Path(temp) / f"{filename}.qsb"
            if filename == "sections.frag":
                for variant, flag in (("blocks", "BLOCK_INDEX=1"), ("spans", "SCREEN_SPANS=1")):
                    package_path = Path(temp) / f"sections_{variant}.frag.qsb"
                    subprocess.run([str(tool), "--qt6", "-D", flag, "-o", str(package_path), str(source)],
                                   check=True, timeout=30)
                    blob = package_path.read_bytes()
                    if not QShader.fromSerialized(blob).isValid():
                        raise SystemExit(f"无效的三维投影着色器 {variant}")
                    outputs[directory / package_path.name] = blob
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
