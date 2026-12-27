# -*- coding: utf-8 -*-
"""LaTeX 数学公式渲染（SPEC §5.2 markdown_view 的内部依赖）。

基于 matplotlib mathtext 引擎渲染 LaTeX 数学公式为透明底 ``QImage``
（SPEC 依赖例外：matplotlib 经用户批准引入，仅用于公式渲染）。

性能设计（面向流式输出场景）：

- **LRU 缓存**：以 ``(公式源码, 颜色, 字号)`` 为键缓存渲染产物（上限 512 条），
  流式追加导致的全文重渲染命中缓存时零耗时，已渲染公式不会重复渲染；
- **异步渲染**：按需启动一个本地进程，串行处理未命中的公式。渲染期间
  正文照常显示、公式以源码占位，完成后经 ``image_ready`` 通知视图重排；
- **2x 超采样**：渲染输出 2 倍像素并设置 ``devicePixelRatio=2``，
  QTextDocument 按逻辑尺寸排版，高 DPI 屏幕下保持清晰；
- **失败可见**：渲染异常经 sys.stderr 记录一次（按键去重），失败条目带
  时间戳，超过重试间隔后允许重新请求，也可经 ``clear_cache`` 立即清除。

公式解析、绘图与循环回收独立于 Qt 界面。退出时先关闭管道，再限时回收进程。

字形覆盖（本次修订）：mathtext 默认字体集 ``dejavusans`` **不含 CJK 字形**，
中文公式（``\\mathrm{速度}`` / ``\\text{...}``）会被替换成哑符号
（matplotlib 打印 ``Font 'rm' does not have a glyph for '速'``）。这里把
``mathtext.rm`` 指向主题正文字族中**自身覆盖 CJK** 的那一个（mathtext 对
多字族列表只取第一个可用项、不做逐字形回退，所以多字族回退链在这里无效），
中文与西文共用 UI 同一套字形，数学符号仍由 DejaVu 承担
（``it`` / ``bf`` / ``cal`` 不动），因此不影响常见纯数学公式的观感。
"""

import atexit
import base64
import json
from pathlib import Path
import sys
import threading
import time
from collections import OrderedDict, deque

from PySide6.QtCore import QCoreApplication, QObject, QProcess, QTimer, Signal
from PySide6.QtGui import QImage
from shiboken6 import isValid

from ..tokens import FONT_FAMILY
from ._math_worker import SCALE

__all__ = ["MathRenderHub"]

#: LRU 缓存容量（条）
_CACHE_CAP = 512
#: 渲染失败后的重试间隔（秒）
_FAIL_RETRY_TTL = 10.0
#: 失败日志去重集合容量上限
_FAIL_LOG_CAP = 256

#: 渲染失败占位（缓存中区别于 QImage 的哨兵）
_FAILED = object()


class MathRenderHub(QObject):
    """公式渲染中枢（单例）：LRU 缓存与本地公式渲染进程。

    用法::

        hub = MathRenderHub.instance()
        img = hub.get(key)            # 命中返回 QImage，未命中返回 None
        if img is None:
            hub.request(key, latex, color_hex, pt)   # 后台渲染
        hub.image_ready.connect(...)  # 完成后再次 get 即命中

    全部公开方法须在 GUI 线程调用。进程仅传输公式参数和 PNG 字节流，
    ``QImage`` 的装载在 GUI 线程完成。
    """

    #: 某键渲染完成并写入缓存后发射（参数为缓存键）
    image_ready = Signal(str)

    _instance = None
    _lock = threading.Lock()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cache = OrderedDict()      # key -> QImage | _FAILED
        self._failed_ts = {}             # 失败键 -> 时间戳（供有限重试）
        self._logged_failures = set()    # 已记录异常的键（去重、有界）
        self._pending = set()            # 已入队未完成的 key
        self._queue = deque()
        self._current = None
        self._closed = False
        script = Path(__file__).with_name("_math_worker.py").resolve()
        interpreter = Path(sys.executable or "")
        if interpreter.name.casefold() == "pythonw.exe" and interpreter.with_name("python.exe").is_file():
            interpreter = interpreter.with_name("python.exe")
        self._embedded = (bool(getattr(sys, "frozen", False)) or "__compiled__" in globals()
                          or not interpreter.stem.casefold().startswith(("python", "pypy"))
                          or not script.is_file())
        self._dispatch = QTimer(self, singleShot=True)
        self._dispatch.timeout.connect(self._next)
        self._watchdog = QTimer(self, singleShot=True, interval=30000)
        self._watchdog.timeout.connect(self._on_timeout)
        self._worker = QProcess(self)
        self._worker.setProgram(str(interpreter))
        self._worker.setArguments(["-P", "-u", str(script)])
        self._worker.setProcessChannelMode(QProcess.ForwardedErrorChannel)
        self._worker.readyReadStandardOutput.connect(self._read)
        self._worker.finished.connect(self._on_finished)
        self._worker.errorOccurred.connect(self._on_error)
        app = QCoreApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.shutdown)

    @classmethod
    def instance(cls) -> "MathRenderHub":
        """返回全局唯一实例（须在 GUI 线程首次调用）。"""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
                    # 只调用 processEvents 的宿主退出时不会收到 aboutToQuit。
                    atexit.register(cls._instance.shutdown)
        return cls._instance

    # ------------------------------------------------------------------ 键
    @staticmethod
    def key_for(latex: str, color_hex: str, pt: float) -> str:
        """计算缓存键。"""
        return f"{color_hex}|{pt:.2f}|{latex}"

    # ------------------------------------------------------------------ 查询
    def get(self, key: str):
        """查缓存：命中返回 ``QImage``；渲染失败返回 None 且 ``is_failed`` 可查。"""
        if key in self._cache:
            self._cache.move_to_end(key)
            value = self._cache[key]
            return None if value is _FAILED else value
        return None

    def is_failed(self, key: str) -> bool:
        """该键是否已渲染失败（调用方应回退为源码文本显示）。"""
        return self._cache.get(key) is _FAILED

    def clear_cache(self) -> None:
        """清空全部缓存（含失败条目与失败日志去重集合）。

        清空后失败过的公式可立即重新请求渲染（无需等待重试间隔）。
        """
        self._cache.clear()
        self._failed_ts.clear()
        self._logged_failures.clear()

    # ------------------------------------------------------------------ 请求
    def request(self, key: str, latex: str, color_hex: str, pt: float,
                display: bool = False) -> None:
        """请求后台渲染（已缓存 / 已入队的请求自动去重）。

        失败条目超过重试间隔后允许重新入队（有限重试）。
        """
        if key in self._cache:
            if self._cache.get(key) is not _FAILED:
                return
            if time.time() - self._failed_ts.get(key, 0.0) < _FAIL_RETRY_TTL:
                return
        if key in self._pending or self._closed:
            return
        self._pending.add(key)
        self._queue.append((key, latex, color_hex, pt))
        if self._current is None and not self._dispatch.isActive():
            self._dispatch.start()

    def shutdown(self, timeout: float = 2.0) -> None:
        """停止调度并关闭本地进程。超时时仅终止当前实例拥有的渲染进程。"""
        if self._closed or not isValid(self) or not isValid(self._worker):
            return
        self._closed = True
        self._dispatch.stop()
        self._watchdog.stop()
        self._queue.clear()
        self._pending.clear()
        self._current = None
        if self._worker.state() != QProcess.NotRunning:
            self._worker.closeWriteChannel()
            if not self._worker.waitForFinished(max(0, int(timeout * 1000))):
                self._worker.kill()
                self._worker.waitForFinished(1000)

    def _next(self):
        if self._closed or self._current is not None or not self._queue:
            return
        key, latex, color, pt = self._queue.popleft()
        self._current = key
        if self._embedded:
            # 打包应用的 sys.executable 可能就是宿主，不能用它再开一份应用。
            # 在下一轮事件中处理单条公式，保留相同的透明图、缓存与错误语义。
            try:
                from ._math_worker import render_png
                data = render_png(latex, color, pt, FONT_FAMILY)
            except Exception as exc:
                self._fail(exc)
            else:
                self._complete(data)
            return
        # 一次只发一条请求。任意时刻最多有一张未读图片，不让管道充当任务队列。
        try:
            packet = json.dumps([latex, color, float(pt), FONT_FAMILY]).encode("ascii") + b"\n"
        except (TypeError, ValueError, OverflowError) as exc:
            self._fail(exc)
            return
        self._watchdog.start()
        if self._worker.state() == QProcess.NotRunning:
            self._worker.start()
        if self._current is not None and self._worker.write(packet) != len(packet):
            self._abort(self._worker.errorString())

    def _read(self):
        if not self._worker.canReadLine():
            return
        line = bytes(self._worker.readLine()).rstrip(b"\r\n")
        if self._current is None:
            return
        try:
            payload = base64.b64decode(line[1:], validate=True)
        except ValueError as exc:
            self._abort(exc)
            return
        if line.startswith(b"+") and payload.startswith(b"\x89PNG\r\n\x1a\n"):
            self._complete(payload)
        elif line.startswith(b"-"):
            self._fail(payload.decode("utf-8", errors="replace"))
        else:
            self._abort("invalid formula response")

    def _complete(self, data):
        self._watchdog.stop()
        key, self._current = self._current, None
        if key is None or self._closed:
            return
        if self._queue:
            self._dispatch.start()
        self._on_rendered(key, data)

    def _fail(self, reason):
        if self._current is not None:
            self._log_failure(self._current, reason)
            self._complete(None)

    def _abort(self, reason):
        if self._worker.state() == QProcess.NotRunning:
            self._fail(reason)
        else:
            # finished 统一结束当前请求，防止旧进程的迟到响应被分给下一条公式。
            self._worker.kill()

    def _on_timeout(self):
        self._abort("formula timeout")

    def _on_error(self, error):
        if error == QProcess.FailedToStart:
            self._fail(self._worker.errorString())
        elif error in (QProcess.WriteError, QProcess.ReadError):
            self._abort(self._worker.errorString())

    def _on_finished(self, code, status):
        self._worker.readAllStandardOutput()
        self._fail(f"formula process exited ({code})")

    def _log_failure(self, key: str, exc: Exception | str) -> None:
        """渲染异常记录一次（按键去重，sys.stderr）。"""
        if key in self._logged_failures:
            return
        self._logged_failures.add(key)
        while len(self._logged_failures) > _FAIL_LOG_CAP:
            self._logged_failures.pop()
        print(f"[MathRenderHub] 公式渲染失败（回退为源码占位）: "
              f"key={key!r} error={exc!r}", file=sys.stderr)

    def _on_rendered(self, key: str, data) -> None:
        """GUI 线程：装载 QImage 写缓存并广播完成信号。"""
        self._pending.discard(key)
        img = None
        if data:
            img = QImage()
            if img.loadFromData(data, "PNG"):
                img.setDevicePixelRatio(SCALE)
            else:
                img = None
        self._cache[key] = img if img is not None else _FAILED
        if img is None:
            self._failed_ts[key] = time.time()
        else:
            self._failed_ts.pop(key, None)
        while len(self._cache) > _CACHE_CAP:
            old_key, _ = self._cache.popitem(last=False)
            self._failed_ts.pop(old_key, None)
        self.image_ready.emit(key)
