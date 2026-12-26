# -*- coding: utf-8 -*-
"""视口的发布权。任务只持有不可变来源键，交付时按当前代次检查。"""

from dataclasses import dataclass
from threading import RLock


@dataclass(frozen=True, slots=True)
class SourceToken:
    """来源标识不得包含患者身份，epoch 是同一接收端严格递增的代次。"""

    source_id: str
    epoch: int

    def __post_init__(self):
        if not isinstance(self.source_id, str) or not self.source_id.strip():
            raise ValueError("source_id")
        if type(self.epoch) is not int or self.epoch < 0:
            raise ValueError("epoch")


class SourceGate:
    """绑定与安装结果互斥。持锁范围仅限短时发布，耗时处理须在交付前完成。"""

    def __init__(self):
        self._lock = RLock()
        self._current = None
        self._closed = False

    @property
    def current(self):
        with self._lock:
            return self._current

    def bind(self, source_id: str, *, epoch: int | None = None) -> SourceToken:
        with self._lock:
            if self._closed:
                raise RuntimeError("closed")
            old = self._current
            if epoch is None:
                epoch = old.epoch + 1 if old is not None else 1
            token = SourceToken(source_id, epoch)
            if old is not None and token.epoch <= old.epoch:
                raise ValueError("epoch")
            self._current = token
            return token

    def accepts(self, token: SourceToken) -> bool:
        with self._lock:
            return self._current is not None and self._current == token

    def deliver(self, token, value, install, discard) -> bool:
        """接收后由 install 接管所有权，拒收时在锁外归还缓冲。"""
        with self._lock:
            if self.accepts(token):
                install(value)
                return True
        discard(value)
        return False

    def close(self):
        with self._lock:
            self._closed = True
            self._current = None
