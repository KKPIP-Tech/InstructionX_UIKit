# -*- coding: utf-8 -*-
"""逐项验证医疗工厂、导航、语言和完整脚本。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtCore import Qt, QEvent, QPointF, QRectF
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from shiboken6 import delete
from InstructionX_UIKit import ThemeManager
app = QApplication.instance() or QApplication([])
theme = ThemeManager.instance()
theme.apply(app)
theme.set_mode('light')


def settle(ms=40):
    QTest.qWait(ms)
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


def expose(w, width=860, height=472):
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
    w.setWindowFlag(Qt.WindowTransparentForInput)
    w.resize(width, height)
    w.show()
    settle(120)


def dispose(w):
    w.close()
    delete(w)
    settle()


from tempfile import TemporaryDirectory
from demo.manual.catalog import topics
from demo.manual.examples import lessons
from demo.manual.reference import reference
from tools.audit_components import audit_widget
from tools.medical_factories import ENTRIES, build
from InstructionX_UIKit import medical, components
from InstructionX_UIKit.i18n import set_language

catalog = {k for k, t in topics().items() if t.group == "medical" and k != "medical_sources"}
assert catalog == {"medical_"+name for _, name, _ in ENTRIES.values()}
assert len(catalog) == len(ENTRIES) >= 17
original = sys.excepthook
exceptions = []
sys.excepthook = lambda t, e, tb: exceptions.append((t, str(e)))
try:
    with TemporaryDirectory() as directory:
        for identifier, (name, page, host) in ENTRIES.items():
            key = "medical_"+page
            cls = getattr(medical, name)
            assert name in medical.__all__
            assert any(row.owner == name for row in reference(key)), key
            w, unit = build(identifier)
            assert isinstance(unit, cls)
            if host:
                host_type = components.DataGrid if host == "DataGrid" else getattr(medical, host)
                assert isinstance(w, host_type) and w.findChild(cls) is unit, key
            expose(w, 962, 542)
            assert not audit_widget(w, name), name
            for lang, mode, width in (("en", "dark", 384), ("zh", "light", 950)):
                w.resize(width, 452)
                set_language(lang, root=w)
                theme.set_mode(mode)
                settle(30)
                assert not w.grab().isNull(), (key, lang, width)
                if getattr(w, "render_info", None):
                    assert not w.render_info()["failure"], (key, w.render_info())
            dispose(w)
            source = lessons()[key].source(runnable=True)
            ns = {"__name__":"example"}
            exec(compile(source, key, "exec"), ns)
            example = ns[key](root=directory)
            expose(example, 880, 552)
            assert isinstance(example, cls) or example.findChild(cls) is not None, key
            dispose(example)
            assert not exceptions, (key, exceptions[:2])
            print(identifier, name, "通过")
finally:
    sys.excepthook = original
print("通过 医疗真实工厂、附着层、亮暗与中英文、空目录和独立手册", len(ENTRIES))
