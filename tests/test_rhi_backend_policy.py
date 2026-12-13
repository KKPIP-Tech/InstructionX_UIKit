# -*- coding: utf-8 -*-
"""跨平台 RHI 后端策略回归（直接运行）。"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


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

    realtime = ROOT / "tests" / "perf" / "run_realtime.py"
    realtime_text = realtime.read_text(encoding="utf-8")
    check("真实性能脚本默认走 Canvas", 'default="canvas"' in realtime_text)


if __name__ == "__main__":
    raise SystemExit(main())
