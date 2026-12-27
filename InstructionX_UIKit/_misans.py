# -*- coding: utf-8 -*-
"""应用内 MiSans Global 资源。字体按小米原许可使用，详见 THIRD-PARTY.md。"""

from pathlib import Path
import warnings

from PySide6.QtCore import QResource
from PySide6.QtGui import QFontDatabase

MISANS_NOTICE = "本软件使用了 MiSans 字体。"

# 按 Qt 从官方 TTF 读取的字族名称排列。繁体和 L3 用于补充默认简体字形。
FAMILIES = (
    "MiSans VF", "MiSans Latin VF", "Misans TC VF", "MiSans L3",
    "MiSans Tibetan VF", "MiSans Arabic VF", "MiSans Devanagari VF",
    "MiSans Gurmukhi VF", "MiSans Gujarati VF", "MiSans Thai VF",
    "MiSans Lao VF", "MiSans Myanmar VF", "MiSans Khmer VF",
)
_RESOURCE = Path(__file__).resolve().parent / "resources" / "uikit.rcc"


def register_fonts(app):
    """每个应用只加载一次。Qt 保存字节，延迟创建字形时也不再依赖资源文件。"""
    if hasattr(app, "_instructionx_misans_ids"):
        return
    loaded = {}
    # 字库变更可能触发应用重设主题，先记录此次注册以免重入。
    app._instructionx_misans_ids = loaded
    if QResource.registerResource(str(_RESOURCE)):
        try:
            for family in FAMILIES:
                name = family.replace(" ", "").lower()
                data = QResource(f":/InstructionX_UIKit/fonts/{name}.ttf").uncompressedData()
                if not data.isEmpty():
                    index = QFontDatabase.addApplicationFontFromData(data)
                    if index >= 0:
                        loaded[family] = index
        finally:
            QResource.unregisterResource(str(_RESOURCE))
    missing = [name for name in FAMILIES if name not in loaded]
    if missing:
        warnings.warn(f"MiSans 字体资源未完整加载，将使用备用字族。缺少 {', '.join(missing)}。",
                      RuntimeWarning, stacklevel=2)
