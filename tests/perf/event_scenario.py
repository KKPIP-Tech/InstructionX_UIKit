# -*- coding: utf-8 -*-
"""在真实 QApplication 循环内逐步执行窗口测试，保留非零退出和中途中断。"""

import sys
import traceback

from PySide6.QtCore import QTimer

if __package__:
    from .qt_window_check import checked_callbacks
else:
    from qt_window_check import checked_callbacks


def run_event_scenario(app, scenario):
    """生成器每次给出等待毫秒数。只有完整结束且事件循环正常退出才可返回 0。"""
    iterator = iter(scenario)
    completed = False
    status = 1
    timer = QTimer()
    timer.setSingleShot(True)

    def advance():
        nonlocal completed, status
        if completed:
            app.exit(status)
            return
        try:
            delay = next(iterator)
            timer.start(max(0, int(delay)))
        except StopIteration as stop:
            completed = True
            status = 0 if stop.value is None else int(stop.value)
            # 生成器最后一步可能已调用 app.exit(非零)。等下一轮事件再结束，
            # 让先前已请求的退出正常返回，避免覆盖真实结果。
            timer.start(0)
        except Exception:
            traceback.print_exc()
            app.exit(1)

    connection = timer.timeout.connect(advance)
    auto_quit = app.quitOnLastWindowClosed()
    try:
        app.setQuitOnLastWindowClosed(False)
        with checked_callbacks():
            timer.start(0)
            try:
                code = app.exec()
            finally:
                # 中断时撤掉尚未投递的下一步，执行生成器的 finally。
                timer.stop()
                timer.timeout.disconnect(connection)
                timer.deleteLater()
                if not completed and hasattr(iterator, "close"):
                    iterator.close()
        if not completed and not code:
            print("[失败] 窗口事件循环在场景结束前退出", file=sys.stderr)
        return code or status
    except Exception:
        traceback.print_exc()
        return 1
    finally:
        app.setQuitOnLastWindowClosed(auto_quit)
