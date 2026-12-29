# -*- coding: utf-8 -*-
"""让 Qt 检查模型协议，独立核对代理映射、持久索引和整批失败的原子性。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


from PySide6.QtCore import (
    QCoreApplication, QItemSelectionModel, QModelIndex, QPersistentModelIndex, Qt,
    qInstallMessageHandler,
)
from PySide6.QtTest import QAbstractItemModelTester, QSignalSpy

from InstructionX_UIKit import DataColumn, DataFilterProxyModel, DataModel
from tests.perf.qt_window_check import checked_callbacks

APP = QCoreApplication.instance() or QCoreApplication([])


class DataContracts(unittest.TestCase):
    def setUp(self):
        self.enterContext(checked_callbacks())
        diagnostics = []

        def record(kind, context, message):
            if context.category == "qt.modeltest" or message.startswith("FAIL!"):
                diagnostics.append(message)
            elif previous is not None:
                previous(kind, context, message)
            else:
                print(message, file=sys.stderr)

        previous = qInstallMessageHandler(record)
        self.addCleanup(self.assertEqual, diagnostics, [])
        self.addCleanup(qInstallMessageHandler, previous)
        self.source = DataModel([
            "id", DataColumn("score", editable=True, validator=lambda n: n >= 0), "name",
        ], [
            ("a", 2, "西站"), {"id": "b", "score": 1, "name": "Straße"},
            ("c", 1, "STRASSE"), ("d", None, "南站"),
        ])
        self.proxy = DataFilterProxyModel()
        self.proxy.setSourceModel(self.source)
        mode = QAbstractItemModelTester.FailureReportingMode.Warning
        self.testers = [QAbstractItemModelTester(model, mode) for model in (self.source, self.proxy)]

    def check_rows(self, all_ids, shown):
        source, proxy = self.source, self.proxy
        self.assertEqual(source.rowCount(), len(all_ids))
        self.assertEqual(proxy.rowCount(), len(shown))
        for row, key in enumerate(all_ids):
            self.assertEqual(source.index(row, 0).data(), key)
            for col in range(3):
                original = source.index(row, col)
                visible = proxy.mapFromSource(original)
                self.assertEqual(visible.isValid(), key in shown)
                if key in shown:
                    self.assertEqual(visible, proxy.index(shown.index(key), col))
                    self.assertEqual(proxy.mapToSource(visible), original)
                    self.assertEqual(visible.data(Qt.EditRole), original.data(Qt.EditRole))

    def test_selected_record_survives_reordering_until_removed(self):
        """相同数值稳定排序，选中记录跨插入、筛选、编辑和删除邻居保持身份。"""
        source, proxy = self.source, self.proxy
        selection = QItemSelectionModel(proxy)
        selection.setCurrentIndex(proxy.index(1, 0), QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
        original = QPersistentModelIndex(source.index(1, 0))
        visible = QPersistentModelIndex(proxy.index(1, 0))

        def selected(all_ids, shown):
            self.check_rows(all_ids, shown)
            self.assertEqual([i.data() for i in selection.selectedRows()], ["b"])
            self.assertEqual(selection.currentIndex().data(), "b")
            self.assertEqual(original.row(), all_ids.index("b"))
            self.assertEqual(visible.row(), shown.index("b"))
            self.assertEqual((original.data(), visible.data()), ("b", "b"))

        selected("abcd", "abcd")
        source.insert_rows(-1, [("x", 3, "北站"), ("y", 1, "东站")])
        selected("xyabcd", "xyabcd")
        source.sort(1)
        selected("ybcaxd", "ybcaxd")
        proxy.set_filter_terms(["strasse", "1"])
        selected("ybcaxd", "bc")
        source.sort(1, Qt.DescendingOrder)
        selected("xaybcd", "bc")
        proxy.set_filter_terms(["strasse", "北站"], match_all=False)
        selected("xaybcd", "xbc")
        proxy.set_filter_columns([2])
        selected("xaybcd", "xbc")
        self.assertTrue(proxy.setData(proxy.index(1, 1), 4))
        source.sort(1, Qt.DescendingOrder)
        selected("bxaycd", "bxc")
        self.assertTrue(source.remove_rows(1, 3))
        selected("bcd", "bc")
        self.assertTrue(source.remove_rows(0))
        self.check_rows("cd", "c")
        self.assertFalse(original.isValid())
        self.assertFalse(visible.isValid())
        self.assertFalse(selection.hasSelection())

    def test_filtered_and_restored_rows_do_not_reuse_stale_indexes(self):
        """只保留名称列时两项筛选条件无法同时满足，旧代理索引应失效。"""
        proxy = self.proxy
        proxy.set_filter_terms(["strasse", "1"])
        old = QPersistentModelIndex(proxy.index(1, 0))
        original = QPersistentModelIndex(self.source.index(2, 0))
        self.assertEqual(old.data(), "c")
        proxy.set_filter_columns([2])
        self.check_rows("abcd", "")
        self.assertFalse(old.isValid())
        self.assertEqual(original.data(), "c")
        proxy.set_filter_columns(None)
        self.check_rows("abcd", "bc")
        self.assertFalse(old.isValid())
        self.assertEqual(proxy.index(1, 0).data(), "c")

    def test_interrupted_batch_is_invisible_then_retry_succeeds(self):
        """迭代器在最后一项失败时不暴露半批数据、失效索引或发出变更通知。"""
        def interrupted():
            yield ("e", 5, "新站")
            raise OSError("输入中断")

        source = self.source
        existing = QPersistentModelIndex(self.proxy.index(1, 0))
        signals = [QSignalSpy(signal) for signal in (
            source.rowsAboutToBeInserted, source.rowsInserted, source.modelAboutToBeReset,
            source.modelReset, source.dataChanged, self.proxy.modelReset, self.proxy.rowsInserted,
        )]
        before = source.rows()
        for action, args in ((source.append_rows, ()), (source.insert_rows, (1,)), (source.set_rows, ())):
            with self.subTest(action=action.__name__):
                with self.assertRaisesRegex(OSError, "输入中断"):
                    action(*args, interrupted())
                self.assertEqual(source.rows(), before)
                self.check_rows("abcd", "abcd")
                self.assertEqual(existing.data(), "b")
        self.assertFalse(source.setData(source.index(0, 1), -1))
        self.assertFalse(source.setData(QModelIndex(), 5))
        self.assertEqual(source.rows(), before)
        self.assertEqual([s.count() for s in signals], [0] * len(signals))
        source.append_rows([("e", 5, "新站"), ("f", 6, "终点")])
        self.check_rows("abcdef", "abcdef")
        self.assertEqual(signals[1].count(), 1)
        self.assertEqual(signals[1].at(0)[1:], [4, 5])
        source.set_rows([])
        self.check_rows("", "")
        self.assertFalse(existing.isValid())
        self.assertEqual(signals[3].count(), 1)
        source.set_rows(before)
        self.check_rows("abcd", "abcd")
        self.assertFalse(existing.isValid())


if __name__ == "__main__":
    unittest.main(verbosity=2)
