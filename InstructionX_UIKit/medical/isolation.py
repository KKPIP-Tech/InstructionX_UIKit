# -*- coding: utf-8 -*-
"""受信进程代理的单次二进制交接。进程启动、权限策略、有效许可和解释器均由宿主提供。"""

from struct import pack, unpack
from threading import Event, Thread, current_thread, main_thread
from time import monotonic

from .extensions import Adapter, Manifest
from .source import MedicalError


class IsolatedReader(Adapter):
    """宿主创建受限制的子进程，采用固定长度前缀，一次读取后回收。

    launch() 不接收源数据，返回仅重定向 stdin/stdout 的已启动进程。
    pack_request 选择必要的授权字节，unpack_result 验证受限模型与来源。
    """

    def __init__(self, manifest, *, launch, pack_request, unpack_result, timeout_ms):
        if (not isinstance(manifest, Manifest) or not manifest.isolated
                or any(not callable(fn) for fn in (launch, pack_request, unpack_result))
                or type(timeout_ms) is not int or not 0 < timeout_ms <= 2**31-1):
            raise MedicalError("isolation_required", "register")
        self._launch = launch
        self._pack = pack_request
        self._unpack = unpack_result
        self._timeout = timeout_ms
        self._manifest = manifest
        self._closed = Event()

    def close(self):
        self._closed.set()

    def read(self, source, selection, cancel):
        if current_thread() is main_thread():
            raise MedicalError("worker_required")
        deadline = monotonic()+min(self._timeout, source.limits.timeout_ms)/1000
        cap = min(self._manifest.max_decoded, source.limits.decoded_bytes)

        def check():
            cancel.check()
            if self._closed.is_set():
                raise MedicalError("revoked")
            if monotonic() >= deadline:
                raise MedicalError("timeout")

        check()
        try:
            payload = self._pack(source, selection, cancel)
        except Exception:
            raise MedicalError("isolation.request") from None
        if not isinstance(payload, bytes):
            raise MedicalError("isolation.request")
        if len(payload) > min(self._manifest.max_input, source.limits.max_bytes):
            raise MedicalError("limit")
        check()
        try:
            process = self._launch()
        except Exception:
            raise MedicalError("isolation.start") from None
        done = Event()
        answer = []
        error = []

        def exchange():
            try:
                process.stdin.write(pack("<Q", len(payload)))
                process.stdin.write(payload)
                process.stdin.close()
                header = process.stdout.read(8)
                if len(header) != 8:
                    error.append("isolation.exit")
                    return
                n, = unpack("<Q", header)
                if n > cap:
                    error.append("limit")
                    return
                # 不信任对端声明的长度，按块累加，拒绝额外载荷。
                data = bytearray()
                while len(data) < n:
                    piece = process.stdout.read(min(n-len(data), 65536))
                    if not piece:
                        error.append("isolation.short")
                        return
                    data.extend(piece)
                if process.stdout.read(1):
                    error.append("isolation.trailing")
                    return
                answer.append(bytes(data))
            except Exception:
                error.append("isolation.exit")
            finally:
                done.set()

        io = None
        try:
            check()
            if process.stdin is None or process.stdout is None or process.stderr is not None:
                raise MedicalError("isolation.pipes")
            io = Thread(target=exchange, name="medical-io", daemon=True)
            io.start()
            while not done.wait(.01):
                check()
            check()
            if error:
                raise MedicalError(error[0])
            while process.poll() is None:
                check()
                self._closed.wait(.005)
            if process.returncode != 0 or not answer:
                raise MedicalError("isolation.exit")
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
            if io is not None:
                io.join()
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream:
                    try:
                        stream.close()
                    except OSError:
                        pass
        check()
        try:
            result = self._unpack(answer[0], selection, cap)
        except Exception:
            raise MedicalError("isolation.payload") from None
        try:
            check()
        except MedicalError:
            if callable(getattr(result, "close", None)):
                result.close()
            raise
        return result
