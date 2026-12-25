# -*- coding: utf-8 -*-
"""附件编辑器的快照、提交回填、模式切换与窗口生命周期。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, QMimeData, QPoint, QPointF, QUrl, Qt
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete

from InstructionX_UIKit.density import DensityManager
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from InstructionX_UIKit.components.attachment_composer import Attachment, AttachmentComposer


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    w = AttachmentComposer(text="预填草稿", placeholder="清空后才能看到的占位提示")
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.resize(390, w.sizeHint().height())
    w.show()
    w.editor().setReadOnly(True)
    app.processEvents()
    before = w.editor().viewport().grab().toImage()
    w.set_placeholder("")
    assert before == w.editor().viewport().grab().toImage() and not w.editor().fade.value
    w.editor().setReadOnly(False)
    w.set_placeholder("描述附件")
    w.set_text("")
    assert w.editor().fade.target == 1
    QTest.qWait(60)
    assert not w.attachments() and not w.text() and not w.submit()
    assert not w.mode() and not w.model() and not w.assist()
    assert not w._assist.isVisible() and not w._mode.isVisible() and not w._model.isVisible()
    added, files, submitted, removed = [], [], [], []
    w.add_requested.connect(lambda: added.append(1))
    w.files_received.connect(files.append)
    w.attachment_removed.connect(removed.append)
    w.submitted.connect(submitted.append)
    w._add.click()
    assert added == [1] and not w.attachments()
    data = QMimeData()
    path = str(Path(__file__).with_name("仅用于测试的不存在文件.pdf"))
    data.setUrls([QUrl.fromLocalFile(path)])
    app.sendEvent(w, QDragEnterEvent(QPoint(2, 2), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier))
    app.sendEvent(w, QDropEvent(QPointF(2, 2), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier))
    assert len(files) == 1 and tuple(map(Path, files[0])) == (Path(path),)
    assert not w.attachments()
    w.add_attachment(Attachment("a", "草稿.pdf", color="warning"))
    w.add_attachment(dict(attachment_id="b", name="备注.txt"))
    assert not w.submit()
    w.set_text("   \n")
    assert not w.submit()
    w.set_text("示例正文")
    w.set_assist_visible(True)
    w.set_assist(True)
    w.set_modes(["默认", "审阅"], current="审阅")
    w.set_models(["名称一", "名称二"])
    w.set_model("名称二")
    snap = w.draft()
    assert snap.text == w.text() and snap.mode == "审阅" and snap.model == "名称二" and snap.assist
    w.set_presentation("cards")
    assert w.presentation() == "cards" and w.draft() == snap
    w.set_presentation("chips")
    assert w.draft() == snap
    assert w.remove_attachment("a") and removed == ["a"]
    assert len(snap.attachments) == 2
    assert not w.remove_attachment("a")
    reentrant = []
    w.submitted.connect(lambda _draft: reentrant.append(w.submit()))
    QTest.keyClick(w.editor(), Qt.Key_Return, Qt.ControlModifier)
    assert len(submitted) == 1 and submitted[-1] == w.draft() and reentrant == [False]
    assert len(submitted[-1].attachments) == 1
    assert w.text() == "示例正文"
    w.set_submitting(True)
    w.set_text("下一条消息")
    assert not w.submit()
    w.show_sent()
    assert not w.submit() and w.text() == "下一条消息"
    wait_for_scene(lambda: w._send._check.value > 0.85, "提交回执")
    w.hide()
    assert not w._frame_timer.isActive() and not w._row._frame_timer.isActive()
    w.show()
    wait_for_scene(lambda: w._send.isEnabled() and not w._frame_timer.isActive(), "恢复编辑", 5000)
    assert w.text() == "下一条消息"
    print("[通过] 拖放只传路径、附件切换、提交快照、防重入和回执期间保留新正文")

    w.set_modes(["普通模式", "段落核对", "改写说明", "对比材料", "批量修订"])
    w.resize(382, w.height())
    QTest.qWait(40)
    assert w._mode_list.isVisible() and not w._mode.isVisible()
    w._mode_list.setCurrentIndex(2)
    assert w.mode() == "改写说明"
    w.resize(986, w.height())
    QTest.qWait(60)
    assert w._mode.isVisible() and w.mode() == "改写说明"
    before = w.editor().height()
    w.set_text("这是一行正文\n" * 75)
    wait_for_scene(lambda: w.editor().height() > before and not w._frame_timer.isActive(), "多行自适应")
    assert w.editor().height() <= w.editor().fontMetrics().lineSpacing() * 9
    w.set_reduced_motion(True)
    w.clear()
    assert not w.text() and not w.attachments() and w.mode() == "改写说明"
    assert w.editor().fade.value == 1
    for method, args in ((w.set_mode, "未知"), (w.set_model, "未知"), (w.set_presentation, "无效"),
                         (w.set_models, ["同名", "同名"]), (w.set_modes, [""])):
        try:
            method(args)
        except ValueError:
            pass
        else:
            raise AssertionError(args)
    assert w.mode() == "改写说明" and w.model() == "名称二" and w.presentation() == "chips"
    density = DensityManager(w)
    w.set_attachments(Attachment(str(i), f"文档 {i}") for i in range(6))
    w.resize(392, w.sizeHint().height())
    for layout in ("cards", "chips"):
        w.set_presentation(layout)
        for mode in ("standard", "touch", "compact", "touch"):
            density.apply(mode)
            app.processEvents()
            w.resize(392, w.sizeHint().height())
            app.processEvents()
            tools = [*w._tools, w._mode_list]
            for i, tool in enumerate(tools):
                assert tool.height() == density.spec.control_height and tool.isVisible()
                assert w._panel.rect().contains(tool.geometry())
                assert all(not tool.geometry().intersects(t.geometry()) for t in tools[i + 1:])
            box = w._row._rect(w._row._tiles[0])
            close = w._row._close_rect(box)
            assert box.contains(close) and w._row._rail == close.width()
            if mode == "touch":
                assert close.width() == close.height() == density.spec.hit_target
                assert w._row._hit(close.center()) == ("0", "remove")
            assert w.mode() == "改写说明" and len(w.attachments()) == 6
    print("[通过] 附件双布局的触控移除区域、工具尺寸和模式保留")
    changes = []
    w.attachments_changed.connect(lambda: changes.append(len(w.attachments())))
    w.add_attachments(Attachment(str(i), f"文档 {i}") for i in range(6, 262))
    assert changes == [262] and w._row._current == "261"
    assert w._row._offset.value == w._row._maximum > 0
    w.add_attachments([])
    snapshot = w.draft()
    try:
        w.add_attachments([Attachment("新增", "新文档"), Attachment("0", "重复")])
    except ValueError:
        pass
    else:
        raise AssertionError("重复标识未拒绝")
    assert changes == [262] and snapshot == w.draft()
    print("[通过] 批量追加仅变更一次，拒绝无效批次且不影响旧草稿")
    w.set_text("输入")
    w.setDisabled(True)
    assert not w.submit()
    theme.toggle()
    w.grab()
    delete(w)
    app.processEvents()
    print("[通过] 响应式工具栏、换行高度、无效输入、禁用和销毁")


if __name__ == "__main__":
    with checked_callbacks():
        main()
