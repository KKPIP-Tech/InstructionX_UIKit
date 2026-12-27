# -*- coding: utf-8 -*-
"""工作线程只持有弱引用，接收者的存活检查和调用均在应用线程完成。"""

from functools import partial
from weakref import WeakMethod

from PySide6.QtCore import QCoreApplication, QTimer
from shiboken6 import isValid


def _deliver(method, args):
    callback = method()
    if callback is not None and isValid(callback.__self__):
        callback(*args)


def ui_reply(callback):
    """在主线程用接收者的绑定方法创建一次回送入口，工作单不能延长控件寿命。"""
    method = WeakMethod(callback)

    def post(*args):
        app = QCoreApplication.instance()
        if app is not None and not QCoreApplication.closingDown():
            QTimer.singleShot(0, app, partial(_deliver, method, args))

    return post
