# -*- coding: utf-8 -*-
"""两份历史发布版与当前图表在相同主题、字体、Qt、输入和动画进度下逐像素对照。"""

import argparse
import ast
from datetime import datetime
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
BASES = {"104":"e6e169a71ea8f89fa40f0a0340e02b4fc84ef756",
         "105":"3457853d3e956e1785d801160458093b146e72f6"}
STEPS = (0, .25, .5, .75, 1)


def cards():
    from demo.pages import charts as d
    records = [*d._CARTESIAN_CARDS, *d._HIERARCHY_CARDS, *d._RELATION_CARDS, *d._COORD_CARDS,
               ("timeline",d._build_comprehensive,d._COMP_SPECS,"")]
    out = {}
    for label, build, specs, _ in records:
        key = "calendarHeatmap" if build is d._build_heatmap_calendar else label.split()[0]
        out[key] = build({v[1]:v[3] for v in specs})
    assert len(out)==27
    return out


def archive(path, ref):
    """只展开已知提交中的图表包，不检出其他分支，不覆盖当前源文件。"""
    source = subprocess.check_output(["git","archive","--format=zip",ref,"InstructionX_UIKit/charts"])
    with ZipFile(io.BytesIO(source)) as zip_file:
        for item in zip_file.infolist():
            if item.is_dir():
                continue
            dest = path/item.filename
            if not dest.resolve().is_relative_to(path.resolve()/"InstructionX_UIKit/charts"):
                raise ValueError("历史文件路径不在图表目录")
            dest.parent.mkdir(parents=True,exist_ok=True)
            with dest.open("xb") as f:
                f.write(zip_file.read(item))


def paint(w):
    from PySide6.QtGui import QImage, QPainter
    image = QImage(w.size(),QImage.Format_ARGB32_Premultiplied)
    image.fill(0)
    painter = QPainter(image)
    try:
        w._paint_contents(painter)
    finally:
        painter.end()
    return image


def capture(path, tag, native):
    import InstructionX_UIKit as kit
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from InstructionX_UIKit.theme import ThemeManager
    origin = path/tag if tag in BASES else ROOT
    kit.__path__.insert(0,str(origin/"InstructionX_UIKit"))
    from InstructionX_UIKit import charts
    assert Path(charts.__file__).resolve().parent == origin/"InstructionX_UIKit/charts"
    app = QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    samples = ast.literal_eval((path/"options.txt").read_text("utf8"))
    dest = path/tag/"pixels"
    dest.mkdir(parents=True)
    devices = {}
    if native:
        from tests.perf.native_screen import read_window_client
        from tests.perf.qt_workspace import passive, expose
        from tests.perf.qt_frame_probe import device_info
        from tests.perf.medical_capture import screen4k
        screen = screen4k(app)
    for mode in ("light","dark"):
        theme.set_mode(mode)
        for key, option in samples.items():
            w = charts.ChartWidget()
            w.resize(820,480)
            w.set_option(option)
            w.anim.stop()
            if native:
                passive(w)
                w.setWindowFlag(Qt.WindowStaysOnBottomHint)
                w.setWindowFlag(Qt.FramelessWindowHint)
                expose(w,screen,820,480)
                devices[key] = device_info(w._viewport)
                assert devices[key]["backend"]=="canvas-widget"
                for series in w.series_renderers:
                    if getattr(series,"_timer",None) is not None:
                        series._timer.stop()
                    if hasattr(series,"_phase"):
                        series._phase = 0.
            w._layout_all()
            for n, progress in enumerate(STEPS):
                w.anim.set_progress(progress)
                if native:
                    w._viewport.update()
                    QTest.qWait(65)
                    image = read_window_client(w)
                else:
                    image = paint(w)
                assert image.save(str(dest/f"{key}-{mode}-{n}.png"))
            w.close()
            w.deleteLater()
            QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
    (path/tag/"devices.json").write_text(json.dumps(devices),encoding="utf8")


def compare(path, size=(820,480)):
    import numpy as np
    from PySide6.QtGui import QImage

    def pixels(tag,name):
        image = QImage(str(path/tag/"pixels"/name)).convertToFormat(QImage.Format_RGBA8888)
        assert (image.width(),image.height())==size,(name,image.size(),size)
        return np.frombuffer(image.constBits(),np.uint8).reshape(size[1],size[0],4).copy()
    files = sorted((path/"current/pixels").glob("*.png"))
    if len(files)!=27*2*len(STEPS):
        raise AssertionError("要求包含全部旧示例和固定帧")
    for p in files:
        output = pixels("current",p.name)
        if not np.any(output[:,:,:3]!=output[0,0,:3]):
            raise AssertionError(f"{p.name} 空白")
        for tag in BASES:
            baseline = pixels(tag,p.name)
            mask = np.any(output!=baseline,axis=2)
            box = None
            delta = 0
            if mask.any():
                y,x = np.nonzero(mask)
                box = [int(x.min()),int(y.min()),int(x.max()),int(y.max())]
                delta = int(np.abs(output[mask].astype(int)-baseline[mask]).max())
            yield dict(name=p.name,baseline=tag,changed=int(mask.sum()),box=box,max_channel_delta=delta)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture",nargs=2)
    parser.add_argument("--canvas",action="store_true")
    parser.add_argument("--enforce",action="store_true")
    args = parser.parse_args()
    if args.canvas:
        if sys.platform != "win32":
            raise RuntimeError("实窗逐帧比较使用 Windows 客户区")
        os.environ.update(QT_QPA_PLATFORM="windows", UIKIT_CHART_BACKEND="canvas")
        os.environ.pop("QT_SCALE_FACTOR",None)
    else:
        os.environ.update(QT_QPA_PLATFORM="offscreen",UIKIT_CHART_BACKEND="raster",QT_SCALE_FACTOR="1")
    if args.capture:
        folder,tag = args.capture
        capture(Path(folder),tag,args.canvas)
        return
    from tests.perf.medical_capture import identity
    from PySide6 import __version__
    from PySide6.QtWidgets import QApplication
    from InstructionX_UIKit.theme import ThemeManager
    app = QApplication([])
    ThemeManager.instance().apply(app)
    info = identity()
    folder = ROOT/"temp/performance"/info["source_sha"]/"chart-compat"/datetime.now().strftime("%y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    print(folder.relative_to(ROOT),flush=True)
    data = cards()
    listing = repr(data)
    assert ast.literal_eval(listing)==data
    (folder/"options.txt").write_text(listing,encoding="utf8")
    for tag in [*BASES,"current"]:
        if tag in BASES:
            archive(folder/tag,BASES[tag])
        subprocess.run([sys.executable,__file__,"--capture",str(folder),tag]+
                       (["--canvas"] if args.canvas else []),check=True)
    size = (820,480)
    if args.canvas:
        from tests.perf.medical_capture import screen4k
        dpr = screen4k(app).devicePixelRatio()
        size = tuple(round(v*dpr) for v in size)
    rows = list(compare(folder,size))
    result = dict(info,releases=BASES,pyside=__version__,steps=STEPS,rows=rows,
                  method="相同宿主令牌及字体，逐像素 RGBA 比对",
                  size=size,backend="canvas-widget" if args.canvas else "raster")
    (folder/"report.json").write_text(json.dumps(result,ensure_ascii=False),encoding="utf8")
    for tag in BASES:
        changed = [r for r in rows if r["baseline"]==tag and r["changed"]]
        print(tag, len(changed),"差异帧",sorted(set(r["name"].split("-")[0] for r in changed)))
    if args.enforce and any(r["changed"] for r in rows if r["baseline"]=="105"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
