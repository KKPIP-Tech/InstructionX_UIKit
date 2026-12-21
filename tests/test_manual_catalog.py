# -*- coding: utf-8 -*-
"""手册目录与原生演示页面一一对应。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ICONOIR_NAMES, components, layouts
from demo.manual.catalog import groups, related, topics
from demo.pages import NAV


def main():
    expected = {key for _, _, pages in NAV for key, _, _ in pages}
    entries = [item for group in groups().values() for item in group.topics]
    assert QApplication.instance() is None, "目录不能创建应用或窗口"
    assert len(groups()) == len(NAV)
    assert len(entries) == len(expected) == len(topics())
    assert set(topics()) == expected
    for section in groups().values():
        assert section.icon in ICONOIR_NAMES and section.summary and section.topics
        for item in section.topics:
            assert item.group == section.key and item.title and item.summary, item
            also = related(item.key)
            assert 0 < len(also) <= 3 and item not in also
            assert len({entry.key for entry in also}) == len(also)
            if item.group == "layouts":
                assert getattr(layouts, item.name) and getattr(layouts, "create_" + item.key)
            if item.group in {"display", "inputs", "feedback", "data_views", "activity"}:
                assert getattr(components, item.name), item
    print(f"[通过] {len(groups())} 个分类和 {len(entries)} 个条目，图标、名称和相关链接完整")


if __name__ == "__main__":
    main()
