# -*- coding: utf-8 -*-
"""逐图检查真实渐变填充、连续重绘与参考图的一致性。"""

import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest

from InstructionX_UIKit.theme import ThemeManager
from demo.chart_lab.atlas.catalog import ENTRIES
from demo.chart_lab.atlas.features.registry import options
from demo.main_window import MainWindow
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from tests.perf.qt_workspace import passive, dispose
from tests.test_chart_gallery_features_native import interact
from tests.test_chart_gallery_native import APP, client, pixels, ready


def rgb(image):
    # 客户区为 RGBA，参考图可能是预乘 ARGB。统一通道顺序并脱离临时图像。
    data = image.convertToFormat(QImage.Format.Format_RGBA8888)
    return pixels(data).astype(np.int16)


class GalleryGradients(unittest.TestCase):
    @unittest.skipIf(APP.platformName() in ("offscreen", "minimal"), "需要真实窗口和图形设备")
    def test_repaint(self):
        entries = [e for e in ENTRIES if "@gradient" in options(e)]
        self.assertTrue({"line", "filledArea", "bar", "rangeBar", "rangeArea",
                         "histogram", "waterfall"} <= {e.key for e in entries})
        out = Path(os.environ.get("IX_CHART_EVIDENCE", ROOT / "temp" / "charts"))
        out.mkdir(parents=True, exist_ok=True)
        window = MainWindow()
        passive(window)
        window.resize(1360, 864)
        window.show()
        self.addCleanup(dispose, window)
        with checked_callbacks(), (out / "gradients.jsonl").open("w", encoding="utf8") as log:
            window.navigate("charts")
            wait_for_scene(lambda: window.windowHandle().isExposed(), "开发手册")
            for mode in ("light", "dark"):
                ThemeManager.instance().set_mode(mode)
                for entry in entries:
                    window.navigate("charts#atlas/" + entry.key)
                    panel = window._stack._current.article.charts.panel
                    self.assertEqual(panel.entry.key, entry.key)
                    if panel.features.values:
                        panel.features.restore_all()
                    view = panel.player.widget
                    wait_for_scene(lambda: ready(view), entry.key, timeout_ms=6000)
                    QTest.qWait(220)
                    dpr = view.devicePixelRatioF()
                    plain = rgb(view.export_image(dpr=dpr))
                    field = options(entry)["@gradient"][1]
                    for k in range(1, len(field.choices)):
                        with self.subTest(theme=mode, chart=entry.key, gradient=k):
                            interact(panel, "@gradient", k)
                            QTest.qWait(180)
                            before = rgb(client(window, view))
                            view.update()
                            view._viewport.update()
                            QTest.qWait(180)
                            after = rgb(client(window, view))
                            ref = rgb(view.export_image(dpr=dpr))
                            # 分数缩放时原生窗口和导出图的尺寸舍入可差一个物理像素。
                            self.assertLessEqual(max(abs(x-y) for x, y in zip(ref.shape, after.shape)), 1)
                            h, w = map(min, ref.shape[:2], after.shape[:2])
                            mask = (np.abs(ref - plain).max(axis=2) > 8)[:h, :w]
                            self.assertGreater(int(mask.sum()), 500)
                            # 短柱三色渐变在一个物理像素内即可变色。允许色标与边缘因
                            # 采样中心、客户区原点取整产生一像素偏移，仍按相同像素检查帧间稳定性。
                            y, x = np.nonzero(mask)
                            samples = after[y, x]
                            error = np.abs(samples - ref[y, x]).max(axis=1)
                            direct = float(np.percentile(error, 90))
                            if direct > 8:
                                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                                    nearby = ref[np.clip(y + dy, 0, h-1), np.clip(x + dx, 0, w-1)]
                                    error = np.minimum(error, np.abs(samples - nearby).max(axis=1))
                            drift = np.abs(after - before).max(axis=2)[:h, :w][mask]
                            p90 = float(np.percentile(error, 90))
                            p99 = float(np.percentile(drift, 99))
                            print(json.dumps(dict(theme=mode, chart=entry.key, gradient=k,
                                                  pixels=int(mask.sum()), direct90=direct,
                                                  p90=p90, drift99=p99)),
                                  file=log, flush=True)
                            # 排除渲染器抗锯齿和文字边缘差异，检查实际渐变内部。
                            self.assertLessEqual(p90, 8)
                            self.assertLessEqual(p99, 2)


if __name__ == "__main__":
    unittest.main()
