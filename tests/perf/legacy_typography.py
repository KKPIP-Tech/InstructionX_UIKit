# -*- coding: utf-8 -*-
"""将原始像素基线与新字体回归隔离。测试进程之外不切换字体或令牌。"""

from pathlib import Path
import subprocess
import sys

_FLAG = "--uikit-system-font-reference"


def local_baseline(path: Path, *, platform=None) -> Path:
    """旧的无后缀文件来自 Windows。共享检出目录时，各平台分别查找额外对照。"""
    system = sys.platform if platform is None else platform
    if system == "win32":
        return path
    return path.with_stem(f"{path.stem}_{system}")


def _system_font(px, weight=None):
    """取自 5faa914 的应用及坐标轴字形设置。"""
    from PySide6.QtGui import QFont

    font = QFont()
    font.setFamilies(["Segoe UI", "PingFang SC", "Microsoft YaHei",
                      "Noto Sans CJK SC", "WenQuanYi Micro Hei"])
    font.setStyleHint(QFont.SansSerif)
    font.setPixelSize(int(px))
    if weight is not None:
        font.setWeight(QFont.Weight(int(weight)))
    return font


def _use_historical_style():
    from InstructionX_UIKit import theme, tokens
    from InstructionX_UIKit.charts import axes

    theme.register_fonts = lambda app: None
    theme._ui_font = tokens._ui_font = axes._ui_font = _system_font
    tokens.LIGHT["color.text.tertiary"] = "#98A0AC"
    tokens.DARK["color.text.tertiary"] = "#6E7684"


def check_historical_typography(script):
    """历史字体在隔离子进程中复现，调用者在默认 MiSans 下再跑一遍。"""
    if _FLAG in sys.argv:
        sys.argv.remove(_FLAG)
        _use_historical_style()
        print("[对照] 5faa914 的系统字体和辅助文字色")
        return True
    if "--capture-baseline" not in sys.argv:
        subprocess.run([sys.executable, "-X", "faulthandler", "-u", str(Path(script).resolve()),
                        _FLAG], check=True, timeout=100)
    print("[对照] 当前 MiSans 字体和辅助文字色")
    return False
