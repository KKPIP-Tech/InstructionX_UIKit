# -*- coding: utf-8 -*-
"""媒体手册的双语、双主题、三档密度和宽窄窗口检查。仅用于离屏，不能代替实机和手动验收。"""

from argparse import ArgumentParser
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QAbstractButton, QAbstractScrollArea, QAbstractSpinBox, QApplication,
                               QComboBox, QLabel, QLineEdit, QWidget)
from shiboken6 import isValid

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from InstructionX_UIKit import ThemeManager, components, set_language
from InstructionX_UIKit.density import DensityManager
from demo.manual.examples import lessons
from demo.pages.media import CLASSES


PAGES = (*CLASSES, "media_workbench")
LABELS = (QAbstractButton, QLineEdit, QComboBox, QAbstractSpinBox, QLabel)


def text_of(child):
    if isinstance(child, QComboBox):
        return child.currentText()
    if isinstance(child, QLineEdit):
        return child.text() or child.placeholderText()
    return child.text() if callable(getattr(child, "text", None)) else ""


def layout_issues(window):
    """只对相同父级下的可见控件检查互相遮挡。数值输入框的内部编辑器归父级管理。"""
    notes = []
    siblings = {}
    count = 0
    for child in window.findChildren(QWidget):
        if not isinstance(child, LABELS) or child.isWindow() or not child.isVisibleTo(window):
            continue
        parent = child.parentWidget()
        if isinstance(parent, QAbstractSpinBox):
            continue
        text = text_of(child)
        tag = f"{type(child).__name__} {text[:24]}"
        box = child.geometry()
        if not box.isValid():
            if child.isEnabled() and text.strip():
                notes.append(("空尺寸", tag, box.getRect()))
            continue
        count += 1
        if (not isinstance(parent, QAbstractScrollArea)
                and not parent.rect().adjusted(-1, -1, 1, 1).contains(box)):
            notes.append(("越界", tag, box.getRect(), parent.rect().getRect()))
        if isinstance(child, QLabel) and child.wordWrap():
            desired = child.heightForWidth(box.width())
            if desired > box.height()+2:
                notes.append(("换行高度", tag, box.height(), desired))
        if isinstance(child, QAbstractButton):
            if text and child.sizeHint().width() > box.width()+2:
                notes.append(("按钮", tag, box.width(), child.sizeHint().width()))
            if not text and not child.accessibleName() and not child.toolTip():
                notes.append(("图标按钮无名称", tag, child.objectName()))
        if isinstance(child, (QAbstractButton, QComboBox)) and text.strip():
            width = child.fontMetrics().horizontalAdvance(text)
            if width > box.width()+2 and not child.toolTip():
                notes.append(("文本", tag, box.width(), width))
            if isinstance(child, QComboBox) and width+40 > box.width()+1:
                notes.append(("下拉框", tag, box.width(), width+40))
        # 分段选择器中相邻选项共用一条边。控件本体仍须满足尺寸和边界要求。
        if type(child).__name__ == "_SegmentChoice":
            continue
        peers = siblings.setdefault(parent, [])
        for rect, label in peers:
            common = box.intersected(rect)
            if common.width() > 1 and common.height() > 1:
                notes.append(("遮挡", tag, label, common.size().toTuple()))
        peers.append((box, tag))
    return count, notes


def capture(window, component, info, root, keep_all):
    count, notes = layout_issues(window)
    image = window.grab().toImage().convertToFormat(QImage.Format_RGBA8888)
    size = image.size()
    dpr = image.devicePixelRatio()
    if image.isNull() or size != window.size()*dpr or abs(dpr-window.devicePixelRatioF()) > .001:
        raise ValueError(f"物理图像尺寸异常 {size} {window.size()} {dpr}")
    rgb = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(size.height(), size.width(), 4)[::8, ::8, :3]
    dev = float(rgb.std())
    if dev < 3 or not component.isVisible() or component.size().isEmpty():
        notes.append(("内容空白或组件未显示", dev, component.size().toTuple()))
    if info["layout"] == "narrow" and window.width() > info["width"]:
        notes.append(("超过目标宽度", window.width(), info["width"]))
    pos = component.mapTo(window, QPoint())
    if not window.rect().intersects(component.rect().translated(pos)):
        notes.append(("组件位于窗口外", pos.toTuple()))
    name, mode = info["name"], info["theme"]
    suffix = "-".join(info[k] for k in ("language", "theme", "density", "layout"))
    file = None
    if keep_all or notes:
        file = f"{name}-{suffix}.png"
    elif (info["layout"], info["language"], info["density"]) == ("regular", "zh", "standard"):
        file = f"{name}-{mode}.png"
    elif (info["layout"], info["language"], mode) == ("narrow", "en", "dark"):
        file = f"{name}-{info['density']}-narrow.png"
    if file and not image.save(str(root/file)):
        raise OSError(f"截图写入失败 {file}")
    return dict(**info, size=window.size().toTuple(), logical=component.size().toTuple(), dpr=dpr,
                dev=round(dev, 2), white=round(float((rgb.min(axis=2) > 247).mean()), 4),
                elements=count, notes=notes, image=file)


def check_page(app, page, output, result, keep_all):
    set_language("zh")
    theme = ThemeManager.instance()
    theme.set_mode("light")
    window = lessons()[page].window()
    window.setAttribute(Qt.WA_ShowWithoutActivating)
    try:
        bench = page == "media_workbench"
        cls = QWidget if bench else getattr(components, CLASSES[page])
        component = window if isinstance(window, cls) else window.findChild(cls)
        if component is None:
            raise LookupError(f"{page} 未包含 {cls.__name__}")
        density = DensityManager(window)
        window.show()
        QTest.qWait(210 if bench else 90)
        for language, layout, mode in product(("zh", "en"), ("regular", "narrow"), ("light", "dark")):
            set_language(language)
            theme.set_mode(mode)
            normal = layout == "regular"
            for profile in ("standard", "compact", "touch"):
                density.apply(profile)
                if bench:
                    width, height = (1450, 1280) if normal else (980, 760)
                else:
                    width = 1120 if normal else 480
                    height = max(488, window.minimumSizeHint().height()+36,
                                 min(936, window.sizeHint().height()+32))
                window.resize(width, height)
                app.processEvents()
                QTest.qWait(55)
                app.processEvents()
                info = dict(name=page, language=language, theme=mode, density=profile, layout=layout, width=width)
                row = capture(window, component, info, output, keep_all)
                result["records"].append(row)
                if row["notes"]:
                    result["failures"].append(len(result["records"])-1)
                    print(page, language, layout, mode, profile, row["notes"][:2], flush=True)
    finally:
        window.hide()
        QTest.qWait(30)
        window.close()
        window.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()
        if isValid(window):
            raise RuntimeError(f"{page} 窗口未销毁")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--page", action="append", choices=PAGES)
    parser.add_argument("--all-images", action="store_true", help="另存所有组合，默认保留代表性截图和异常项")
    args = parser.parse_args()
    pages = args.page or PAGES
    if len(set(pages)) != len(pages):
        parser.error("不能重复指定页面")
    app = QApplication([])
    if app.platformName() != "offscreen":
        parser.error("请在独立进程设置 QT_QPA_PLATFORM=offscreen")
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    dpr = app.primaryScreen().devicePixelRatio()
    output = args.output/str(dpr)
    output.mkdir(parents=True, exist_ok=False)
    result = dict(scale=dpr, records=[], errors=[], failures=[])
    old_hook = sys.excepthook

    def error(kind, value, traceback):
        result["errors"].append((kind.__name__, str(value)))
        old_hook(kind, value, traceback)

    sys.excepthook = error
    try:
        for page in pages:
            check_page(app, page, output, result, args.all_images)
            print("完成", page, len(result["records"]), flush=True)
    finally:
        sys.excepthook = old_hook
        (output/"inspect.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf8")
    print("截图检查", len(result["records"]), "排版异常", len(result["failures"]), "回调异常", len(result["errors"]))
    return int(bool(result["errors"] or result["failures"] or len(result["records"]) != 24*len(pages)))


if __name__ == "__main__":
    raise SystemExit(main())
