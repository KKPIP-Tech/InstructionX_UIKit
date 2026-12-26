# -*- coding: utf-8 -*-
"""受控本地字节源、分片重组、取消和资源预算。无网络或隐式寻址。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields
from pathlib import Path, PurePosixPath, PureWindowsPath
from threading import Event
from time import monotonic
from typing import Protocol


class MedicalError(ValueError):
    """稳定错误码与阶段，禁止包含源数据、原始路径和厂商异常文字。"""

    def __init__(self, code: str, stage="read", *, candidates=()):
        super().__init__(code)
        self.code, self.stage, self.candidates = code, stage, tuple(candidates)


@dataclass(frozen=True, slots=True)
class Limits:
    """可由宿主收紧的上界。解码体积与原始输入分别核算。"""

    max_files: int = 4096
    max_bytes: int = 1 << 30
    decoded_bytes: int = 1 << 30
    max_frames: int = 8192
    max_elements: int = 1_000_000
    max_depth: int = 32
    probe_bytes: int = 4096
    timeout_ms: int = 30_000

    def __post_init__(self):
        if any(type(v := getattr(self, f.name)) is not int or v < 1 for f in fields(self)):
            raise MedicalError("invalid_limit")

    def product(self, *shape: int, itemsize=1):
        size = itemsize
        if size < 1:
            raise MedicalError("dimension")
        for dimension in shape:
            if type(dimension) is not int or dimension < 1:
                raise MedicalError("dimension")
            size *= dimension
        if size > self.decoded_bytes:
            raise MedicalError("limit")
        return size


class CancelToken:
    """线程间可撤销的读取期限。"""

    def __init__(self, timeout_ms=None):
        self._event = Event()
        self._deadline = monotonic() + timeout_ms / 1000 if timeout_ms is not None else None

    def cancel(self):
        self._event.set()

    def check(self):
        if self._event.is_set():
            raise MedicalError("cancelled")
        if self._deadline is not None and monotonic() >= self._deadline:
            raise MedicalError("timeout")


class ByteSource(Protocol):
    """调用方管理的只读、有限长度资源。"""

    size: int

    def read_at(self, offset: int, length: int) -> bytes: ...


def resource_key(name: str) -> str:
    """资源名只表示同一授权集合内的相对路径。"""
    name = str(name).replace("\\", "/")
    if (not name or name.startswith("/") or ":" in name or "\x00" in name
            or PureWindowsPath(name).drive or any(p in ("", ".", "..") for p in name.split("/"))):
        raise MedicalError("resource_path")
    return name


class SourceSet:
    """调用方指定的文件、同组字节或只读句柄。相对引用限于授权根内。"""

    def __init__(self, resources: Mapping[str, bytes | ByteSource], *, primary=None, limits=None):
        self.limits = limits or Limits()
        self._items = {}
        self._sizes = {}
        self._root = None
        self._total = 0
        for key, item in resources.items():
            if isinstance(item, (bytearray, memoryview)):
                if memoryview(item).nbytes > self.limits.max_bytes:
                    raise MedicalError("limit")
                item = bytes(item)
            if not isinstance(item, bytes) and not callable(getattr(item, "read_at", None)):
                raise MedicalError("source_kind")
            self._add(resource_key(key), item, len(item) if isinstance(item, bytes) else item.size)
        self.primary = resource_key(primary) if primary is not None else next(iter(self._items), "")
        if primary is not None and self.primary not in self._items:
            raise MedicalError("missing_part")

    def _add(self, name, item, size):
        if name in self._items or type(size) is not int or size < 0:
            raise MedicalError("resource")
        if self._total + size > self.limits.max_bytes or len(self._items) >= self.limits.max_files:
            raise MedicalError("limit")
        self._items[name] = item
        self._sizes[name] = size
        self._total += size

    @classmethod
    def local(cls, path, *, limits=None):
        """显式指定单文件时仅允许同目录关联资源。指定目录时有界枚举。"""
        data = cls({}, limits=limits)
        try:
            chosen = Path(path).resolve(strict=True)
            data._root = chosen if chosen.is_dir() else chosen.parent
            if chosen.is_dir():
                import os
                pending = [(chosen, 0)]
                visited = 0
                while pending:
                    current, depth = pending.pop()
                    if depth > data.limits.max_depth:
                        raise MedicalError("depth")
                    with os.scandir(current) as listing:
                        for entry in listing:
                            visited += 1
                            if visited > data.limits.max_files:
                                raise MedicalError("limit")
                            local = Path(entry.path)
                            if entry.is_symlink() or local.is_junction():
                                continue
                            if entry.is_dir(follow_symlinks=False):
                                pending.append((local, depth + 1))
                            elif entry.is_file(follow_symlinks=False):
                                data._associate(local.relative_to(chosen).as_posix())
            else:
                data._associate(chosen.name)
            data.primary = next(iter(data._items), "")
            if not data.primary:
                raise MedicalError("empty")
            return data
        except OSError:
            raise MedicalError("unreadable") from None

    def _associate(self, key):
        key = resource_key(key)
        if key in self._items:
            return key
        if self._root is None:
            raise MedicalError("missing_part")
        try:
            path = (self._root / key).resolve()
            if not path.is_relative_to(self._root):
                raise MedicalError("resource_path")
            if not path.is_file():
                raise MedicalError("missing_part")
            self._add(key, path, path.stat().st_size)
        except OSError:
            raise MedicalError("unreadable") from None
        return key

    @property
    def names(self):
        return tuple(self._items)

    def related(self, name, *, relative_to=None):
        base = PurePosixPath(relative_to or self.primary).parent
        return self._associate((base / resource_key(name)).as_posix())

    def size(self, name=None):
        if name is None:
            name = self.primary
        if name not in self._items:
            raise MedicalError("missing_part")
        return self._sizes[name]

    def read(self, name=None, *, offset=0, length=None, cancel=None):
        """严格范围读取，短读视为截断，不补零或搜索其他目录。"""
        if cancel is not None:
            cancel.check()
        name = self.primary if name is None else name
        size = self.size(name)
        if length is None:
            length = size - offset
        if min(offset, length) < 0 or offset + length > size:
            raise MedicalError("truncated")
        item = self._items[name]
        try:
            if isinstance(item, bytes):
                result = item[offset:offset + length]
            elif isinstance(item, Path):
                if not item.resolve().is_relative_to(self._root) or not item.is_file():
                    raise MedicalError("resource_path")
                with item.open("rb") as f:
                    f.seek(offset)
                    result = f.read(length)
            else:
                result = item.read_at(offset, length)
        except OSError:
            raise MedicalError("unreadable") from None
        if not isinstance(result, bytes) or len(result) != length:
            raise MedicalError("truncated")
        if cancel is not None:
            cancel.check()
        return result

    def prefix(self, name=None):
        return self.read(name, length=min(self.limits.probe_bytes, self.size(name)))


class PacketBuffer:
    """有界分片重组。帧长回调在头部不足时返回 None，非法长度直接拒绝。"""

    def __init__(self, frame_size, *, capacity, max_pending=8):
        if min(capacity, max_pending) <= 0:
            raise MedicalError("invalid_limit")
        self.capacity = capacity
        self.max_pending = max_pending
        self._size = frame_size
        self._buffer = bytearray()
        self._epoch = -1
        self._next = 0
        self._pending = {}

    def reset(self, epoch, first=0):
        if epoch <= self._epoch or first < 0:
            raise MedicalError("stale")
        self._epoch = epoch
        self._next = first
        self._pending.clear()
        self._buffer.clear()

    def push(self, data, *, epoch, sequence=None, modulus=None):
        """以片序号去重。仅允许有限乱序，越界或回绕歧义要求重新同步。"""
        if self._epoch < 0 or epoch != self._epoch:
            raise MedicalError("stale")
        seq = self._next if sequence is None else sequence
        if modulus is not None:
            if not 0 <= seq < modulus or modulus <= 2 * self.max_pending:
                raise MedicalError("sequence")
            delta = (seq - self._next) % modulus
            if 2 * delta == modulus:
                raise MedicalError("sequence")
            seq = self._next + (delta - modulus if 2 * delta > modulus else delta)
        if seq < self._next:
            return ()
        if seq in self._pending:
            if self._pending[seq] != data:
                raise MedicalError("conflict")
            return ()
        if (seq - self._next >= self.max_pending or len(data) > self.capacity
                or sum(map(len, self._pending.values())) + len(data) > self.capacity):
            raise MedicalError("limit")
        self._pending[seq] = bytes(data)
        frames = []
        while self._next in self._pending:
            fragment = self._pending.pop(self._next)
            self._next += 1
            pos = 0
            while pos < len(fragment):
                n = min(self.capacity - len(self._buffer), len(fragment) - pos)
                if n <= 0:
                    raise MedicalError("limit")
                self._buffer.extend(fragment[pos:pos+n])
                pos += n
                while self._buffer:
                    length = self._size(bytes(self._buffer))
                    if length is None:
                        break
                    if not 0 < length <= self.capacity:
                        raise MedicalError("length")
                    if length > len(self._buffer):
                        break
                    frames.append(bytes(self._buffer[:length]))
                    del self._buffer[:length]
        return tuple(frames)

    def finish(self):
        if self._buffer or self._pending:
            raise MedicalError("truncated")
