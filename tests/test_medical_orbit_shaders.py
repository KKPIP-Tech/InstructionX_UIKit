# -*- coding: utf-8 -*-
"""三维体与曲面相机着色器的阶段和资源绑定。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")



from tempfile import TemporaryDirectory

from PySide6.QtGui import QShader, QShaderCode
from tools.build_line_shaders import _with_bytecode

folder = ROOT / "InstructionX_UIKit/medical/shaders"
for name in ("sections.vert", "sections.frag", "sections_blocks.frag", "sections_spans.frag",
             "surface.vert", "surface.frag"):
    packed = folder / (name+".qsb")
    original = packed.read_bytes()
    shader = QShader.fromSerialized(original)
    assert shader.isValid()
    stage = QShader.Stage.VertexStage if name.endswith(".vert") else QShader.Stage.FragmentStage
    assert shader.stage() == stage
    formats = {key.source().name for key in shader.availableShaders()}
    assert {"SpirvShader", "HlslShader", "MslShader", "GlslShader", "DxbcShader"} <= formats
    source, = [k for k in shader.availableShaders() if k.source() == QShader.Source.HlslShader]
    binary, = [k for k in shader.availableShaders() if k.source() == QShader.Source.DxbcShader]
    assert source.sourceVersion() == binary.sourceVersion() and source.sourceVersion().version() == 50
    assert shader.nativeResourceBindingMap(binary) == shader.nativeResourceBindingMap(source)
    assert shader.shader(binary).entryPoint() == shader.shader(source).entryPoint()
    assert bytes(shader.shader(binary).shader()).startswith(b"DXBC")
    with TemporaryDirectory() as directory:
        path = Path(directory)/packed.name
        shader.removeShader(binary)
        shader.removeResourceBindingMap(binary)
        path.write_bytes(bytes(shader.serialized()))
        reused = QShader.fromSerialized(_with_bytecode(None, None, [], path, packed, None))
        assert reused.shader(binary) == QShader.fromSerialized(original).shader(binary)
        assert reused.nativeResourceBindingMap(binary) == shader.nativeResourceBindingMap(source)
        for key in shader.availableShaders():
            assert reused.shader(key) == shader.shader(key)
        shader.setShader(source, QShaderCode(bytes(shader.shader(source).shader())+b"\n", b"main"))
        changed = bytes(shader.serialized())
        path.write_bytes(changed)
        assert _with_bytecode(None, None, [], path, packed, None) == changed
print("通过 六个三维着色器包的阶段、跨平台源码、预编译字节码、资源绑定与源码改变后拒绝复用")
