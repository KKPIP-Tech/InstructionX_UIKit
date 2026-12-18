# -*- coding: utf-8 -*-
"""原生窗口回归必须传播异步回调异常，且不能污染其他脚本的异常处理。"""

from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QCoreApplication, QTimer
from tests.perf.qt_window_check import checked_callbacks


def main():
    app = QCoreApplication([])
    previous = sys.excepthook
    diagnostic = StringIO()
    watchdog = QTimer(app)
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(app.quit)
    watchdog.start(3000)

    def broken():
        raise RuntimeError("模拟原生窗口激活失败")

    trigger = QTimer(app)
    trigger.setSingleShot(True)
    trigger.timeout.connect(broken)
    try:
        with redirect_stderr(diagnostic), checked_callbacks():
            trigger.start(0)
            app.exec()
    except AssertionError as error:
        assert "模拟原生窗口激活失败" in str(error)
        assert "RuntimeError" in diagnostic.getvalue()
    else:
        raise AssertionError("未传播 Qt 回调异常")
    assert watchdog.isActive(), "未在回调异常后主动退出"
    assert sys.excepthook is previous
    with checked_callbacks():
        QTimer.singleShot(0, app, app.quit)
        assert app.exec() == 0
    assert sys.excepthook is previous
    print("[通过] Qt 回调失败立即退出、保留异常并恢复原异常处理器")


if __name__ == "__main__":
    main()
