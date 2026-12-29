# -*- coding: utf-8 -*-
"""折线动画与静态绘制回归（直接运行，不使用 pytest）。"""

import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.charts import ChartWidget
from tests.perf.legacy_typography import check_historical_typography, local_baseline
from InstructionX_UIKit.theme import ThemeManager

_FAILURES = []
_HISTORICAL = check_historical_typography(__file__)
app = QApplication.instance() or QApplication(sys.argv)
ThemeManager.instance().apply(app)


def check(name):
    def decorate(function):
        try:
            function()
            print(f"  [通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"  [失败] {name}")
            traceback.print_exc()
    return decorate


def make_chart():
    chart = ChartWidget()
    chart.resize(480, 320)
    chart.set_option({
        "xAxis": {"type": "value"},
        "yAxis": {"type": "value"},
        "series": [{"type": "line", "data": [1, 2, None, 4]}],
    })
    chart.anim.stop()
    chart.anim.set_progress(1.0)
    chart._layout_all(force=True)
    return chart


@check("动画停止时复用当前点列")
def _():
    chart = make_chart()
    renderer = chart.series_renderers[0]
    current = renderer._points
    renderer.prev_data = [1, 3, None, 5]
    assert renderer._animated_points(0.5) is current
    chart.close()


@check("动画完成时不再读取旧数据")
def _():
    chart = make_chart()
    renderer = chart.series_renderers[0]

    class InvalidPrevious:
        def __len__(self):
            raise AssertionError("完成态不应读取旧数据")

    renderer.prev_data = InvalidPrevious()
    assert renderer._animated_points(1.0) is renderer._points
    chart.close()


@check("真实等长更新仍插值并保留 None 断点")
def _():
    chart = make_chart()
    renderer = chart.series_renderers[0]
    renderer.prev_data = [1, 3, None, 5]
    chart.anim.start()
    result = renderer._animated_points(0.5)
    assert result is not renderer._points
    coord = chart.coord_for(renderer.opt)
    first = coord.map_point(1, 3)
    second = coord.map_point(1, 2)
    assert abs(result[1].x() - (first.x() + second.x()) / 2) < 1e-9
    assert abs(result[1].y() - (first.y() + second.y()) / 2) < 1e-9
    assert result[2] is None
    chart.anim.stop()
    chart.resize(520, 340)
    assert renderer._animated_points(1.0) is renderer._points
    chart.close()


@check("旧数据长度不一致时不构造插值点列")
def _():
    chart = make_chart()
    renderer = chart.series_renderers[0]
    renderer.prev_data = [1]
    chart.anim.start()
    assert renderer._animated_points(0.5) is renderer._points
    chart.anim.stop()
    chart.close()


def check_segments(chart, image, dpr):
    """在实际成图上检查 [1, 2, None, 4]。两次重绘同样漏线也要失败。"""
    renderer = chart.series_renderers[0]
    coord = chart.coord_for(renderer.opt)
    rgb = renderer.color().getRgb()[:3]

    def has_ink(x):
        point = (coord.map_point(x, x + 1) * dpr).toPoint()
        for px in range(point.x() - 2, point.x() + 3):
            for py in range(point.y() - 2, point.y() + 3):
                assert image.valid(px, py), (x, point, image.size())
                actual = image.pixelColor(px, py).getRgb()[:3]
                if max(abs(a - b) for a, b in zip(actual, rgb)) <= 40:
                    return True
        return False

    for x in (.25, .5, .75):
        assert has_ink(x), f"第一段折线缺失 {x}"
    for x in (1.5, 2, 2.5):
        assert not has_ink(x), f"错误跨越空值连线 {x}"


@check("稳定完成态像素基线")
def _():
    chart = make_chart()
    chart.show()
    assert QTest.qWaitForWindowExposed(chart, 3000), "折线窗口未显示"
    app.processEvents()
    captured = chart.grab().toImage()
    dpr = chart.devicePixelRatioF()
    check_segments(chart, captured, dpr)
    # 用与视口相同的像素格式混合抗锯齿边缘，再统一通道顺序逐像素比较。
    # 直接向非预乘的 RGBA8888 绘制会引入不同的舍入结果。
    reference = QImage(round(chart.width() * dpr), round(chart.height() * dpr),
                       captured.format())
    reference.setDevicePixelRatio(dpr)
    reference.fill(0)
    painter = QPainter(reference)
    chart._paint_contents(painter)
    painter.end()
    image = captured.convertToFormat(QImage.Format_RGBA8888)
    reference = reference.convertToFormat(QImage.Format_RGBA8888)
    assert image == reference, "完成态图像与同 DPR 的 QPainter 参考不一致"
    path = local_baseline(ROOT / "tests" / "shots" / "perf" / "line_stable_before.png")
    if _HISTORICAL and path.exists():
        baseline = QImage(str(path))
        assert not baseline.isNull(), f"不能读取折线基线 {path}"
        if baseline.devicePixelRatioF() == dpr:
            assert image == baseline.convertToFormat(QImage.Format_RGBA8888), (
                "完成态图像与优化前不一致")
    chart.close()


if __name__ == "__main__":
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
