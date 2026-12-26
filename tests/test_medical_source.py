# -*- coding: utf-8 -*-
"""医疗视口的来源代次、迟到交付和缓冲释放。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtWidgets import QApplication
from dataclasses import FrozenInstanceError
from InstructionX_UIKit.medical._source import SourceGate, SourceToken


def main():
    assert QApplication.instance() is None
    assert "demo" not in sys.modules
    assert "InstructionX_UIKit.medical.formats" not in sys.modules
    gate = SourceGate()
    a1 = gate.bind("A")
    assert a1 == SourceToken("A", 1)
    try:
        a1.epoch = 22
    except FrozenInstanceError:
        pass
    else:
        raise AssertionError("来源令牌必须只读")
    seen, released = [], []
    b = gate.bind("B")
    assert b == SourceToken("B", 2)
    assert not gate.deliver(a1, 10, seen.append, released.append)
    a3 = gate.bind("A")
    assert a3 == SourceToken("A", 3)
    assert not gate.deliver(a1, 11, seen.append, released.append)
    assert not gate.deliver(b, 12, seen.append, released.append)
    assert gate.deliver(a3, 13, seen.append, released.append)
    assert not SourceGate().accepts(a3)
    try:
        gate.bind("A", epoch=1)
    except ValueError:
        pass
    else:
        raise AssertionError("禁止复用旧代次")
    gate.close()
    gate.close()
    assert not gate.deliver(a3, 14, seen.append, released.append)
    assert seen == [13] and released == [10, 11, 12, 14]
    try:
        gate.bind("B")
    except RuntimeError:
        pass
    else:
        raise AssertionError("销毁后不得重新发布")
    print("[通过] A/1 → B/2 → A/3、销毁、拒收释放及导入边界")


if __name__ == "__main__":
    main()
