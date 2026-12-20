# -*- coding: utf-8 -*-
"""跨平台 RHI 后端策略回归（直接运行）。"""

import ast
import os
from types import SimpleNamespace
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.perf.backend_policy import backend_name, backend_supported, verify_rhi


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    print(f"[通过] {name}")


def python_files(*roots):
    for root in roots:
        yield from Path(root).rglob("*.py")


def main():
    files = list(python_files(
        ROOT / "InstructionX_UIKit", ROOT / "demo", ROOT / "tools"))
    texts = {path: path.read_text(encoding="utf-8") for path in files}
    forbidden = ("QQuickWindow.setGraphicsApi(", "setGraphicsApi(")
    offenders = [str(path.relative_to(ROOT)) for path, text in texts.items()
                 if any(token in text for token in forbidden)]
    check("运行时、Demo 和工具不强制选择图形 API", not offenders)

    viewport = (ROOT / "InstructionX_UIKit" / "charts" / "viewport.py")
    viewport_text = viewport.read_text(encoding="utf-8")
    check("图表默认后端为 Canvas", 'get("UIKIT_CHART_BACKEND", "canvas")'
          in viewport_text)
    check("图表视口保留软件回退", "_RasterViewport" in viewport_text
          and 'requested == "raster"' in viewport_text)

    perf_files = list(python_files(ROOT / "tests" / "perf"))
    perf_texts = {path: path.read_text(encoding="utf-8")
                  for path in perf_files}
    old_switches = ("UIKIT_CHART_GL", "UIKIT_BLUEPRINT_GL", "legacy\"]")
    perf_offenders = [str(path.relative_to(ROOT)) for path, text in perf_texts.items()
                      if any(token in text for token in old_switches)]
    check("性能脚本不使用旧 GL 开关或 legacy 后端", not perf_offenders)
    forced_api = [str(path.relative_to(ROOT)) for path, text in perf_texts.items()
                  if "setGraphicsApi(" in text]
    check("性能脚本不强制选择图形 API", not forced_api)
    imports = []
    for path, source in {**texts, **perf_texts}.items():
        for node in ast.walk(ast.parse(source)):
            modules = []
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
                if node.module == "PySide6":
                    modules += ["PySide6." + alias.name for alias in node.names]
            if any(name.startswith(("PySide6.QtOpenGL", "OpenGL")) for name in modules):
                imports.append(str(path.relative_to(ROOT)))
    check("源码、Demo、工具和性能脚本不直接导入 OpenGL 库", not imports)

    check("Windows 接受 Qt 自动选择的 Direct3D 11",
          backend_supported("Direct3D11", "Windows"))
    check("QRhi 与 Qt Quick 的两种 D3D 后端名称一致",
          backend_supported("D3D11", "Windows") and backend_supported("D3D12", "Windows"))
    check("Linux 接受 Qt 自动选择的 Vulkan",
          backend_supported("Vulkan", "Linux"))
    device_api = SimpleNamespace(name="OpenGLES2")
    check("Qt 视口与 QRhi 对同一设备的不同名称可比较，平台限制保持不变",
          backend_name(device_api) == backend_name("OpenGL")
          and backend_supported(device_api, "Linux")
          and not backend_supported(device_api, "Darwin"))
    check("macOS 接受 Qt 自动选择的 Metal",
          backend_supported("Metal", "Darwin"))
    check("macOS 不把 OpenGL 作为预期后端",
          not backend_supported("OpenGL", "Darwin"))
    check("未知后端不会通过平台策略",
          not backend_supported("Unknown", "Linux"))
    rejected = []
    for name, backend in (("Null", None), ("Software", "Software"), ("Unknown", "Unknown"),
                          ("Vulkan", None), ("Vulkan", "Metal"), ("Vulkan", device_api)):
        try:
            device = SimpleNamespace(backend=lambda: backend) if backend is not None else None
            verify_rhi(SimpleNamespace(rhi=lambda: device), name)
        except AssertionError:
            rejected.append(name)
    check("真实 RHI 路径拒绝缺失、软件和不匹配的后端", len(rejected) == 6)

    realtime = ROOT / "tests" / "perf" / "run_realtime.py"
    realtime_text = realtime.read_text(encoding="utf-8")
    check("真实性能脚本默认走 Canvas", 'default="canvas"' in realtime_text)

    env = os.environ.copy()
    env.pop("QSG_RENDER_LOOP", None)
    probe = (
        "import os; os.environ.pop('QSG_RENDER_LOOP', None); "
        "import InstructionX_UIKit._rhi_texture; "
        "assert 'QSG_RENDER_LOOP' not in os.environ; "
        "from InstructionX_UIKit._rhi_texture import configure_rhi_render_loop; "
        "configure_rhi_render_loop(); "
        "assert os.environ.get('QSG_RENDER_LOOP') == 'basic'"
    )
    result = subprocess.run(
        [sys.executable, "-c", probe], cwd=ROOT, env=env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    check("RHI 纹理模块导入不改变全局调度，显式工厂才启用 basic",
          result.returncode == 0)

    for relative in (
            Path("InstructionX_UIKit/charts/rhi_viewport.py"),
            Path("InstructionX_UIKit/blueprint/rhi_viewport.py")):
        text = (ROOT / relative).read_text(encoding="utf-8")
        check(f"{relative} 显式工厂配置 RHI 调度",
              "configure_rhi_render_loop()" in text)

    probe_text = (ROOT / "tests" / "perf" / "probe_rhi_backend.py").read_text(
        encoding="utf-8")
    check("真实 RHI 探针校验平台允许后端",
          "backend_supported(enum_name(api))" in probe_text)


if __name__ == "__main__":
    raise SystemExit(main())
