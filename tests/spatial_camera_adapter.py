# -*- coding: utf-8 -*-
"""为独立交接自检导入正式相机，禁止调用参考实现。"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from InstructionX_UIKit.spatial import Camera

__all__ = ["Camera"]
