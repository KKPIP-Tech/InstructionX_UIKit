# -*- coding: utf-8 -*-
"""使用已安装的 PySide6 qsb 离线重建跨后端着色器包。"""

from pathlib import Path
import argparse
import os
import subprocess
import tempfile

import PySide6
from PySide6.QtGui import QShader, QShaderKey


_TARGETS = {"sections.vert", "sections.frag", "surface.vert", "surface.frag"}


def _with_bytecode(tool, source, options, target, existing, fxc):
    """追加同一着色器的 DXBC，始终保留 HLSL、SPIR-V、MSL 和 GLSL。"""
    data = target.read_bytes()
    shader = QShader.fromSerialized(data)
    if fxc is None:
        # 无 Windows SDK 的机器也能重建通用包。只在输入完全不变时复用已提交的字节码。
        if not existing.is_file():
            return data
        pack = QShader.fromSerialized(existing.read_bytes())
        if not pack.isValid() or pack.stage() != shader.stage():
            return data
        for key in shader.availableShaders():
            if (key not in pack.availableShaders() or pack.shader(key) != shader.shader(key)
                    or pack.nativeResourceBindingMap(key) != shader.nativeResourceBindingMap(key)):
                return data
    else:
        compiled = target.with_suffix(".compiled.qsb")
        work = str(target.parent.resolve())
        environment = dict(os.environ, TMP=work, TEMP=work,
                           PATH=str(fxc.parent)+os.pathsep+os.environ.get("PATH", ""))
        subprocess.run([str(tool), "--qt6", "--fxc", *options, "-o", str(compiled), str(source)],
                       check=True, timeout=60, env=environment)
        pack = QShader.fromSerialized(compiled.read_bytes())
    dxbc = [k for k in pack.availableShaders() if k.source() == QShader.Source.DxbcShader]
    if not dxbc and fxc is None:
        return data
    if len(dxbc) != 1:
        raise SystemExit(f"未得到唯一的 DXBC {target.name}")
    key = dxbc[0]
    hlsl = QShaderKey(QShader.Source.HlslShader, key.sourceVersion(), key.sourceVariant())
    code = pack.shader(key)
    if (pack.stage() != shader.stage() or hlsl not in shader.availableShaders()
            or shader.nativeResourceBindingMap(hlsl) != pack.nativeResourceBindingMap(key)
            or code.entryPoint() != shader.shader(hlsl).entryPoint()
            or not bytes(code.shader()).startswith(b"DXBC")):
        raise SystemExit(f"预编译阶段或资源绑定不符 {target.name}")
    shader.setShader(key, code)
    shader.setResourceBindingMap(key, pack.nativeResourceBindingMap(key))
    return bytes(shader.serialized())


def _compile(tool, source, target, options, fxc):
    # 计算阶段显式选择支持存储缓冲与可写纹理的版本，图形阶段沿用 Qt 通用目标。
    versions = (["--glsl", "310 es,430", "--hlsl", "50", "--msl", "12"]
                if source.suffix == ".comp" else ["--qt6"])
    subprocess.run([str(tool), *versions, *options, "-o", str(target), str(source)],
                   check=True, timeout=30)
    existing = source.parent / target.name
    data = (_with_bytecode(tool, source, options, target, existing, fxc)
            if source.name in _TARGETS else target.read_bytes())
    shader = QShader.fromSerialized(data)
    if not shader.isValid():
        raise SystemExit(f"无效的着色器包 {target.name}")
    if source.name in _TARGETS and not any(k.source() == QShader.Source.DxbcShader
                                           for k in shader.availableShaders()):
        print(f"{target.name} 已生成跨平台源码，发布前可用 --fxc 补充 Direct3D 预编译")
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=("line", "echo", "sonar", "medical", "spatial", "media"), default="line", nargs="?")
    parser.add_argument("--fxc", type=Path, help="可选的 Windows SDK fxc.exe 路径，仅在重建医疗三维着色器时使用")
    args = parser.parse_args()
    name = args.name
    fxc = args.fxc.resolve() if args.fxc else None
    if fxc and (name != "medical" or os.name != "nt" or not fxc.is_file() or fxc.name.lower() != "fxc.exe"):
        parser.error("--fxc 需要在 Windows 上为 medical 指定有效的 fxc.exe")
    folder = {"line": "charts", "media": "media", "medical": "medical", "spatial": "spatial"}.get(name, "_instruments")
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
        groups = {"spatial": ("cloud.vert", "cloud.frag", "grid.vert", "grid.frag", "entity.vert",
                              "project.comp", "prefix.comp", "scatter.comp", "order.comp", "merge.comp",
                              "splat.comp", "resolve.vert", "resolve.frag"),
                  "media": ("media.vert", "media.frag", "handles.vert", "handles.frag",
                            "overlay.vert", "overlay.frag", "scopes.comp"),
                  "sonar": ("sonar.frag",),
                  "medical": ("wave.vert", "wave.frag", "surface.vert", "surface.frag",
                              "sections.vert", "sections.frag",
                              "curved.vert", "curved.frag",
                              "mask.vert", "mask.frag",
                              "fusion.vert", "fusion.frag",
                              "plane.vert", "plane.frag", "volume.frag", "mesh.vert", "mesh.frag")}
        for filename in groups.get(name, (f"{name}.vert", f"{name}.frag")):
            source = directory / filename
            target = Path(temp) / f"{filename}.qsb"
            if filename == "cloud.vert":
                quad = Path(temp) / "quad.vert.qsb"
                outputs[directory / quad.name] = _compile(tool, source, quad, ["-D", "QUAD=1"], fxc)
            if filename == "sections.frag":
                for variant, flag in (("blocks", "BLOCK_INDEX=1"), ("spans", "SCREEN_SPANS=1")):
                    package_path = Path(temp) / f"sections_{variant}.frag.qsb"
                    outputs[directory / package_path.name] = _compile(
                        tool, source, package_path, ["-D", flag], fxc)
            outputs[directory / target.name] = _compile(tool, source, target, [], fxc)
    for path, data in outputs.items():
        path.write_bytes(data)
        print(f"已生成 {path.name}，共 {len(data)} 字节")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
