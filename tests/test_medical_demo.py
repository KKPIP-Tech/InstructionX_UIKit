# -*- coding: utf-8 -*-
"""验证实验分类、医疗数据来源和只由用户触发的外部操作。"""

import os
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtCore import QEvent, QPoint, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFontMetrics, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel
from shiboken6 import delete, isValid

from InstructionX_UIKit.medical import EcgView
from InstructionX_UIKit.components import Button
from InstructionX_UIKit.theme import T, ThemeManager
from demo.main_window import MainWindow
from demo.manual.catalog import groups
from demo.manual.examples import lessons
from demo.manual.examples.medical import medical_sources
from demo.manual.overview import _TopicRow
from demo.pages import NEW_COMPONENTS
from tests.perf.qt_window_check import checked_callbacks
from tests.medical_inputs import complete, ecg_files, make_ecg, sample_root
from tests._sample_roots import demo_sample_roots


TITLES = {
    "advanced_media": "媒体组件（EXP）",
    "flight_instruments": "飞行与航行仪表（EXP）",
    "medical": "医疗数据可视化与HIS系统（EXP）",
}
URL = "https://physionet.org/content/ptb-xl/1.0.3/records500/00000/#files"
DIRECTORY = Path("data/medical/ptb-xl/1.0.3")


def settle():
    QApplication.processEvents()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QApplication.processEvents()


def check_navigation(window):
    sidebar = window._sidebar
    search = sidebar._search
    assert {k: g.title for k, g in groups().items() if g.title.endswith("（EXP）")} == TITLES
    assert "medical_sources" not in NEW_COMPONENTS
    rows = {row.target: row for row in window._page_cache["home"].findChildren(_TopicRow)}
    for key, title in TITLES.items():
        assert rows[groups()[key].route].accessibleName() == title
        header = sidebar._headers[key]
        assert header.link.text() == header.link.accessibleName() == title
        assert title in header.fold.accessibleName()
        lines = header.link._text_lines()
        assert "".join(lines) == title and lines[-1].endswith("（EXP）")
        fm = QFontMetrics(header.link._font())
        available = header.link.width() - 2 * T("space.2") - T("space.4") - T("layout.icon.gap")
        assert max(map(fm.horizontalAdvance, lines)) <= available
        assert len(lines) * fm.height() <= header.link.height()
    for query in ("EXP", "（exp）", "实验性"):
        search.setText(query)
        assert {item.topic.group for item in sidebar._results} == set(TITLES)
        assert {k for k, h in sidebar._headers.items() if not h.isHidden()} == set(TITLES)
    assert list(window._page_cache) == ["home"]
    for key, title in TITLES.items():
        for query in (title, title.removesuffix("（EXP）"), key):
            search.setText(query)
            assert tuple(item.topic for item in sidebar._results) == groups()[key].topics
            QTest.keyClick(search, Qt.Key_Return)
            settle()
            assert window._current == groups()[key].route
            assert window._path.title.text() == title
            assert title in {label.text() for label in window._stack._current.findChildren(QLabel)}
    for query, target in (("A01", "airspeed"), ("his", "group/medical"),
                          ("WFDB", "medical_sources"), ("PTB-XL", "medical_sources")):
        search.setText(query)
        QTest.keyClick(search, Qt.Key_Return)
        settle()
        assert window._current == target, query
    assert window._path.group.text() == TITLES["medical"]
    print("[通过] 实验分类的完整标题、搜索过滤、旧名称与仪表编号")


def check_links(window, opened, clipboard):
    for mode in ("light", "dark"):
        ThemeManager.instance().set_mode(mode)
        for route in ("group/medical", "medical_sources"):
            window.navigate(route)
            settle()
            page = window._stack._current
            assert not page.horizontalScrollBar().maximum()
            labels = [w.text() for w in page.findChildren(QLabel)]
            assert any("00001_hr.hea" in line for line in labels)
            for name in ("CC BY", "Wagner", "PhysioNet", "PTB-XL", "论文"):
                assert not any(name in line for line in labels), (route, name)
    opened.assert_not_called()
    clipboard.assert_not_called()
    for route in ("group/medical", "medical_sources"):
        window.navigate(route)
        settle()
        page = window._stack._current
        buttons = {b.text(): b for b in page.findChildren(Button)}
        link = buttons["打开下载目录"]
        opened.return_value = False
        link.click()
        opened.assert_called_once_with(QUrl(URL))
        assert any("无法打开浏览器" in w.text() for w in page.findChildren(QLabel))
        buttons["复制链接"].click()
        clipboard.return_value.setText.assert_called_once_with(URL)
        opened.assert_called_once()
        opened.reset_mock()
        clipboard.reset_mock()
        opened.return_value = True
        link.click()
        opened.assert_called_once_with(QUrl(URL))
        assert any("已请求系统浏览器" in w.text() for w in page.findChildren(QLabel))
        opened.reset_mock()
    source = lessons()["medical_sources"].source(runnable=True)
    assert source.count("https://") == 1 and URL in source
    notices = (ROOT / "THIRD-PARTY.md").read_text(encoding="utf-8")
    for text in (URL, "10.1038/s41597-020-0495-6", "10.13026/kfzx-aw45",
                 "10.1038/s44360-026-00096-z", "CC BY 4.0"):
        assert text in notices
    assert URL in (ROOT / "docs/USAGE.md").read_text(encoding="utf-8")
    for term in ("Schalk", "Wagner", "IEEE Transactions on Biomedical Engineering", "Scientific Data",
                 "Open Data Commons Attribution License", "CC BY 4.0", "CC0", "ODbL", "PTB-XL",
                 "EEGMMIDB", "PhysioNet", "BIDMC", "MIMIC-IV", "NHANES", "DenPAR", "ImSURE"):
        assert term in notices, term
    for key, lesson in lessons().items():
        if key.startswith("medical_"):
            code = lesson.source(runnable=True)
            for term in ("Schalk", "Wagner", "IEEE TBME", "Scientific Data", "ODC-By", "CC BY", "CC0", "ODbL", "等，",
                         "PTB-XL", "EEGMMIDB", "PhysioNet", "BIDMC", "MIMIC-IV", "论文", "第三方说明"):
                assert term not in code, (key, term)
    print("[通过] 无自动打开、单一外链、失败提示、复制及第三方文件集中署名")


def check_distribution():
    if (ROOT / ".git").exists():
        for suffix in ("hea", "dat"):
            path = DIRECTORY / ("00001_hr." + suffix)
            subprocess.run(["git", "check-ignore", "-q", "--", str(path)], cwd=ROOT, check=True)
        files = subprocess.check_output(
            ["git", "ls-files", "--", "data/", "*.hea", "*.dat"], cwd=ROOT,
        )
        assert not files, "本地医疗样例不得进入受跟踪文件"
    for filename in ("README.md", "README.en.md"):
        assert "THIRD-PARTY.md#medical-data" in (ROOT / filename).read_text(encoding="utf-8")
    print("[通过] 本地目录忽略规则和双语来源链接")


def check_no_record():
    """只用空目录与无效文件模拟下载缺件，不写入任何记录。"""
    for full in (False, True):
        scope = {"__name__": "copied_example"}
        code = lessons()["medical_sources"].source(runnable=full)
        exec(compile(code, "<心电预览用法>", "exec"), scope)
        with TemporaryDirectory() as root:
            panel = scope["medical_sources" if full else "Preview"](root=root)
            try:
                panel.show()
                settle()
                assert "未找到" in panel.state.text()
                assert not (Path(root) / DIRECTORY).exists()
                assert not panel.findChildren(EcgView)
                assert panel.lead.isHidden() and panel.period.isHidden()
                folder = Path(root) / DIRECTORY
                folder.mkdir(parents=True)
                (folder / "00001_hr.hea").write_bytes(bytes(605))
                reload_button = next(b for b in panel.findChildren(Button) if b.text() == "重新读取")
                reload_button.click()
                assert "校验失败" in panel.state.text()
                assert not panel.findChildren(EcgView)
                with patch.object(Path, "open", side_effect=PermissionError):
                    reload_button.click()
                assert "权限" in panel.state.text() and panel.signal is None
            finally:
                panel.close()
                delete(panel)
                settle()
    print("[通过] 核心代码和完整脚本在无数据、文件损坏与无权限时保持空态")


def check_local_record():
    """本机有完整原件时校验真实记录。缺件时在临时目录构造等长的标准输入。"""
    root = sample_root()
    paths = ecg_files(root)
    if complete(*paths):
        print("本机原件 双文件心电记录")
        check_leads(root, paths)
        return
    from InstructionX_UIKit.medical import SourceSet, SourceToken, read_wfdb
    with TemporaryDirectory() as directory:
        base = Path(directory).resolve()
        paths = make_ecg(base)

        def generated(folder):
            if not complete(*paths):
                raise FileNotFoundError
            return read_wfdb(SourceSet.local(paths[0]), SourceToken("generated", 1)).blocks[0]

        print("测试生成 双文件心电记录")
        with patch("demo.manual.examples.medical._local_record", generated):
            check_leads(base, paths)


def check_preview_zoom(panel):
    """初次打开就滚轮缩小，四栏都应保留原始采样。"""
    view = panel.chart
    point = view._plots[1].rect.center()

    def roll(delta, mods=Qt.NoModifier):
        QApplication.sendEvent(view, QWheelEvent(point, view.mapToGlobal(point), QPoint(),
                               QPoint(0, delta), Qt.NoButton, mods, Qt.NoScrollPhase, False))

    for _ in range(7):
        roll(-120)
    settle()
    assert view.visible_range == (0, 10**10) and panel.period.current() == 0
    assert [x.span for x in view._plots[:4]] == [(i*2_500_000_000, (i+1)*2_500_000_000) for i in range(4)]
    roll(120, Qt.ControlModifier)
    span = view.visible_range
    assert span[1]-span[0] == 8_000_000_000
    assert panel.period.current_text() == "自定义"
    panel.lead.setCurrentIndex(10)
    assert view.visible_range == span and panel.lead.currentText() in view.accessibleName()
    for choice, expected in ((2, (5*10**9, 10**10)), (3, span), (0, (0, 10**10))):
        panel.period.set_current(choice, animate=False)
        assert view.visible_range == expected
    view.set_window(5)
    assert panel.period.current() == 1
    view.seek(5_000_000_000)
    assert panel.period.current() == 2
    view.seek(1_000_000_000)
    assert panel.period.current() == 3 and panel.period.count() == 4
    assert "1 至 6 秒" in view.accessibleName()
    panel.refresh()
    assert view.visible_range == (1_000_000_000, 6_000_000_000)
    panel.period.set_current(0, animate=False)
    print("[通过] 心电初始连续缩小、分栏、换导联、预设区间与重读保持手动窗口")


def check_leads(root, paths):
    panel = medical_sources(root=root)
    try:
        panel.show()
        settle()
        assert panel.chart and panel.chart.isVisible() and "校验通过" in panel.state.text()
        header = paths[0].read_text(encoding="ascii").splitlines()
        assert header[0].split() == ["00001_hr", "12", "500", "5000"]
        rows = [line.split() for line in header[1:]]
        assert len(rows) == panel.lead.count() == 12
        assert panel.lead.currentText() == "导联 II"
        check_preview_zoom(panel)
        # 独立使用 struct 解交错。再与头文件中的初值、增益及逐路校验和核对。
        raw = np.array(list(struct.iter_unpack("<12h", paths[1].read_bytes())))
        assert raw.shape == (5000, 12)
        for index, row in enumerate(rows):
            assert row[1:3] == ["16", "1000.0(0)/mV"]
            assert int(row[5]) == raw[0, index]
            assert int(row[6]) == int(raw[:, index].sum()) % 65536
            panel.lead.setCurrentIndex(index)
            assert panel.lead.currentText() == "导联 " + row[-1]
            for choice, (first, last) in enumerate(((0, 5000), (0, 2500), (2500, 5000))):
                panel.period.set_current(choice, animate=False)
                key = row[-1]
                assert panel.chart.rhythm == key
                assert panel.chart.visible_range == (first*2_000_000, last*2_000_000)
                series = panel.chart._series[key]
                assert np.array_equal(series.raw[first:last], raw[first:last, index])
                assert np.array_equal(series.times[first:last], np.arange(first, last) * 2_000_000)
                assert np.allclose(series.values[first:last], raw[first:last, index] / 1000.)
                assert panel.lead.currentText() in panel.chart.accessibleName()
        old = panel.chart
        with patch.object(Path, "is_file", return_value=False):
            panel.refresh()
        settle()
        assert panel.signal is panel.chart is None and not isValid(old)
        assert not panel.findChildren(EcgView)
        panel.refresh()
        settle()
        assert len(panel.findChildren(EcgView)) == 1 and panel.chart.isVisible()
        assert panel.period.current() == 2 and panel.lead.currentIndex() == 11
        assert panel.chart.visible_range == (5_000_000_000, 10_000_000_000)
        assert np.array_equal(panel.chart._series["V6"].raw[2500:], raw[2500:, 11])
    finally:
        panel.close()
        delete(panel)
        settle()
    print("[通过] 12 导联共 60000 个样本、3 种时间范围、移除与重新加载")


def main():
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    check_distribution()
    with patch.object(QDesktopServices, "openUrl") as opened, patch.object(QApplication, "clipboard") as clip:
        check_no_record()
        check_local_record()
        window = MainWindow()
        try:
            window.setAttribute(Qt.WA_ShowWithoutActivating)
            window.resize(1080, 680)
            window.show()
            settle()
            check_navigation(window)
            check_links(window, opened, clip)
        finally:
            window.close()
            delete(window)
            settle()


if __name__ == "__main__":
    with demo_sample_roots(), checked_callbacks():
        main()
