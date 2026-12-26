# -*- coding: utf-8 -*-
"""离屏检查仪表画笔严格使用当前 Qt Canvas 的抗锯齿接口。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from unittest.mock import patch, create_autospec
from PySide6.QtCanvasPainter import QCanvasPainter
from PySide6.QtGui import QPainter
from InstructionX_UIKit._instruments.panel_canvas import _DialPainter

# 对真实绑定的接口做约束，即使没有原生窗口也可发现已移除的绘制调用。
ctx = create_autospec(QCanvasPainter, instance=True, spec_set=True)
with patch("InstructionX_UIKit._instruments.panel_canvas.window_labels"):
    bridge = _DialPainter(None, ctx)
    ctx.setAntialias.assert_called_once_with(1.)
    bridge.setRenderHints(QPainter.RenderHint.TextAntialiasing)
    ctx.setAntialias.assert_called_with(0.)
    bridge.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    ctx.setAntialias.assert_called_with(1.)
print("通过 仪表与医疗叠加层共用的 Canvas 画笔兼容性和抗锯齿切换")
