# -*- coding: utf-8 -*-
"""核对既有 Windows 离屏图像的尺寸和完整 RGBA 字节摘要。"""

from hashlib import sha256
import json
from pathlib import Path
import sys

from PySide6.QtGui import QGuiApplication, QImage

_PATH = Path(__file__).parent / "fixtures" / "windows-offscreen-rgba.json"


def verify_windows_rgba(images):
    """基线来源为原有的固定 PNG，其他平台由各脚本核对同平台的参考绘制。"""
    if sys.platform != "win32" or QGuiApplication.platformName() != "offscreen":
        print("[说明] 当前平台没有 Windows 离屏像素基线，仅执行本平台参考绘制检查")
        return
    reference = json.loads(_PATH.read_text(encoding="utf-8"))
    for key, image in images.items():
        rgba = image.convertToFormat(QImage.Format_RGBA8888)
        expected = reference[key]
        assert [rgba.width(), rgba.height()] == expected["size"], f"尺寸差异：{key}"
        assert sha256(rgba.constBits()).hexdigest() == expected["sha256"], f"像素差异：{key}"
