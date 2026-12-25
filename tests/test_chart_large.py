# -*- coding: utf-8 -*-
"""150 万和 500 万点图表的采样保真与有界绘制回归。"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "perf"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.theme import ThemeManager
from run_large_chart_baseline import run_case


def check(name, callback):
    try:
        callback()
    except Exception as exc:
        print(f"[失败] {name}: {exc}")
        return False
    print(f"[通过] {name}")
    return True


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    ThemeManager.instance().apply(app)
    passed = True

    def large_cases() -> None:
        for count in (1_500_000, 5_000_000):
            result = run_case(app, count, frames=1)
            geometry = result["geometry"]
            rendered = int(geometry["rendered_points"])
            expected_limit = 1400 * 2 + 32
            if rendered <= 0 or rendered > expected_limit:
                raise AssertionError(
                    f"{count} 点采样后点数越界: {rendered} > {expected_limit}")
            if float(geometry["x_span"]) < float(geometry["plot_width"]) * 0.8:
                raise AssertionError(f"{count} 点 x 几何跨度不足")
            if float(geometry["y_span"]) < float(geometry["plot_height"]) * 0.4:
                raise AssertionError(f"{count} 点 y 几何跨度不足")
            if result["snapshot"]["raw_points"] != count:
                raise AssertionError(f"{count} 点原始数量丢失")
            print(f"  {count} 点：原始 {count}，采样后 {rendered}，帧耗时 {result['frame_ms']}")

    passed &= check("150 万和 500 万点采样、有界绘制和几何跨度", large_cases)
    app.quit()
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
