# -*- coding: utf-8 -*-
"""用 Demo 的真实入口确认样本选择不会越过本轮测试的目标目录。"""

from tempfile import TemporaryDirectory
from unittest.mock import patch
import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication, QWidget

from InstructionX_UIKit import ThemeManager
from demo.manual.examples import medical as examples
from demo.pages import medical, spatial_data, spatial_view
from tests._sample_roots import demo_sample_roots
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose
from tests.medical_inputs import ecg_files

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class SampleRoots(unittest.TestCase):
    def setUp(self):
        self.enterContext(checked_callbacks())
        self.enterContext(patch.dict(os.environ))
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.medical = root / "preview"
        self.spatial = root / "world"
        self.medical.mkdir()
        self.spatial.mkdir()
        self.defaults = (medical.__file__, spatial_data.DATA, Path.cwd())
        os.environ.update(UIKIT_MEDICAL_SAMPLE_ROOT=str(self.medical), UIKIT_SPATIAL_DATA=str(self.spatial))

    def test_empty_and_invalid_lookups(self):
        # 先走真正的缺件分支。再在目标目录放错件，确认确实从那里读到，且没有回到默认路径。
        with demo_sample_roots():
            host = QWidget()
            self.addCleanup(dispose, host)
            panel = medical.source_panel(host)
            self.assertEqual(panel.root, self.medical)
            self.assertIsNone(panel.signal)
            self.assertIn("未找到", panel.state.text())
            paths = ecg_files(self.medical)
            paths[0].parent.mkdir(parents=True)
            for path in paths:
                path.write_bytes(b"broken")
            panel.refresh()
            self.assertIn("校验失败", panel.state.text())
            self.assertIsNone(panel.signal)
            with patch.object(examples, "_local_record", wraps=examples._local_record) as load:
                widget = medical.page("medical_ecg")()
                self.addCleanup(dispose, widget)
                load.assert_called_once_with(self.medical)
            page = spatial_view.create_page()
            self.addCleanup(dispose, page)
            board = page.findChild(spatial_view.SpatialWorkbench)
            self.assertIsNotNone(board)
            self.assertEqual(board.root, self.spatial)
            self.assertFalse(board.paths)
            self.assertIsNone(board._job)
            self.assertEqual(list(self.spatial.iterdir()), [])
        self.assertEqual((medical.__file__, spatial_data.DATA, Path.cwd()), self.defaults)

    def test_restore_after_error_and_unset(self):
        with self.assertRaisesRegex(RuntimeError, "中断"), demo_sample_roots():
            self.assertEqual(spatial_data.DATA, self.spatial)
            raise RuntimeError("中断")
        self.assertEqual((medical.__file__, spatial_data.DATA, Path.cwd()), self.defaults)
        os.environ.pop("UIKIT_MEDICAL_SAMPLE_ROOT")
        os.environ.pop("UIKIT_SPATIAL_DATA")
        with demo_sample_roots():
            self.assertEqual((medical.__file__, spatial_data.DATA, Path.cwd()), self.defaults)


if __name__ == "__main__":
    unittest.main(verbosity=2)
