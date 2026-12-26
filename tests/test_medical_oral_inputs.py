# -*- coding: utf-8 -*-
"""上下颌原始 STL 和全景片在离线环境下使用现场编码的几何和图像。"""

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


from struct import pack
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch

from demo.manual.examples import lessons
from tests.medical_dental import _jpeg
from tests.medical_inputs import complete, sample_root
from InstructionX_UIKit.medical import CancelToken, SourceToken, SourceSet

base = sample_root()


def script(key):
    ns = dict(__name__="independent")
    exec(compile(lessons()[key].source(runnable=True), key, "exec"), ns)
    return ns


def loaded(w):
    end = monotonic()+35
    while w.task and monotonic() < end:
        sleep(.01)
        settle(12)
    assert not w.task and "已校验" in w.status.text(), w.status.text()


ns = script("medical_mesh")
item = ns["_tanner"](base)
local = complete(item["path"], item["path"].with_name("3485_OnyxCeph3_Export_UK.stl"))
if local:
    source = item["load"](CancelToken(30000))
    expected = {"OK": 538845, "UK": 389513}
else:
    # 两个单位三角形分别平移，真实 STL 读取器按法线、顶点和属性位解析。
    parts = {}
    for n, name in enumerate(("OK", "UK")):
        parts[name] = bytes(80)+pack("<I12fH", 1, 0, 0, 1, 0, 0, n, 1, 0, n, 0, 1, n, 0)
    source = SourceSet(parts)
    expected = {"OK": 1, "UK": 1}
meshes = ns["_scan_files"](source, SourceToken("tanner", 1), CancelToken(30000))
assert {m.ref.key:len(m.faces) for m in meshes} == expected
assert all(not m.calibration for m in meshes)
print("本机原件" if local else "测试生成", "上下颌分区分别读取", expected)

# 离屏时大模型只进行文件与几何核对，避免改动手册的 GPU 限制。
if not local or app.platformName() not in ("offscreen", "minimal", "minimalegl"):
    with patch.dict(ns, {"_file_example": lambda parent, build, load, apply, **kw: (build, apply)}):
        build, apply = ns["medical_mesh"](root=base)
    view = build()
    apply(view, meshes)
    expose(view, 960, 610)
    assert set(view.partitions()) == {"OK", "UK"}
    view.set_opacity("OK", .4)
    view.set_visible("UK", False)
    settle()
    assert not view.grab().isNull() and not view.render_info()["failure"]
    dispose(view)
del meshes, source

key = "medical_dental_grid"
ns = script(key)
with TemporaryDirectory() as tmp:
    folder = base/"data/medical/panoramic/15487430"
    names = ("v60.png", "114.jpg", "743.jpg", "1323.jpg")
    local = complete(*(folder/n for n in names))
    w = ns[key](root=base if local else tmp)
    if not local:
        # 替换独立脚本中的外部图像来源，使用同一组片位和查看器的原生照片路径。
        from InstructionX_UIKit.medical import DentalFilm, read_photo
        images = [_jpeg(52+n, 131+n) for n in range(4)]
        token = SourceToken("panoramic", 1)
        films = [DentalFilm(f"P{i}", read_photo(SourceSet({"image":data}), token, key=names[i-1]),
                            mode="panoramic", title=names[i-1]) for i, data in enumerate(images, 1)]
        w.pending_example = False
        w.view.set_document(films)
    else:
        w.picker.setCurrentIndex(1)
    expose(w, 982, 646)
    if local:
        loaded(w)
    assert len(w.view.films()) == 4
    for i, film in enumerate(w.view.films(), 1):
        assert film.frame.ref.key == names[i-1] and film.mode == "panoramic"
        w.view.select(f"P{i}")
        assert w.view.current.key == film.key
    assert not w.view.grab().isNull()
    print("本机原件" if local else "测试生成", "全景片原尺寸、片位和选择")
    dispose(w)
