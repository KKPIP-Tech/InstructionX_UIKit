# -*- coding: utf-8 -*-
"""显式注册的本地扩展。插件只接收受控来源，不从数据文件导入代码。"""

from __future__ import annotations

from concurrent.futures import Executor
from dataclasses import dataclass, fields
from threading import Lock, RLock
from typing import Callable
from weakref import WeakSet

from .models import frozen
from .source import CancelToken, Limits, MedicalError, SourceSet


@dataclass(frozen=True, slots=True)
class Manifest:
    """声明数据语法、模型、适配版本及授权证明。实际许可由注册端单独授予。"""

    plugin_id: str
    version: str
    syntax: str
    editions: tuple[str, ...]
    model: str
    capabilities: tuple[str, ...]
    api_major: int = 1
    api_minor: int = 0
    schema: int = 1
    required: tuple[str, ...] = ()
    semantics: tuple[str, ...] = ()
    platforms: tuple[str, ...] = ()
    dependencies: tuple[str, ...] = ()
    firmware: tuple[str, ...] = ()
    decoder: str = ""
    dictionary: str = ""
    mapping: str = ""
    proof: str = ""
    license_ref: str = ""
    example_only: bool = False
    isolated: bool = False
    max_input: int = 1 << 30
    max_decoded: int = 1 << 30
    probe_limit: int = 4096

    def __post_init__(self):
        for field in fields(self):
            v = getattr(self, field.name)
            if field.type == "int":
                if type(v) is not int or v < (0 if field.name == "api_minor" else 1):
                    raise MedicalError("manifest", "register")
            elif field.type == "str":
                if not isinstance(v, str) or (not v.strip() and field.name in ("plugin_id", "version", "syntax", "model")):
                    raise MedicalError("manifest", "register")
            elif field.type == "bool":
                if type(v) is not bool:
                    raise MedicalError("manifest", "register")
            else:
                if (not isinstance(v, (tuple, list)) or not all(isinstance(s, str) and s.strip() for s in v)
                        or len(set(v)) != len(v) or not v and field.name in ("capabilities", "editions")):
                    raise MedicalError("manifest", "register")
                object.__setattr__(self, field.name, tuple(v))

    @classmethod
    def from_dict(cls, data):
        try:
            return cls(**data)
        except TypeError:
            raise MedicalError("manifest", "register") from None

    @classmethod
    def json_schema(cls):
        """生成与字段相同版本的机器可读声明约束。"""
        properties = {}
        for field in fields(cls):
            if field.type == "int":
                item = {"type": "integer", "minimum": int(field.name != "api_minor")}
            elif field.type == "str":
                item = {"type": "string"}
                if field.name in ("plugin_id", "version", "syntax", "model"):
                    item["pattern"] = r"\S"
            elif field.type == "bool":
                item = {"type": "boolean"}
            else:
                item = {"type": "array", "uniqueItems": True,
                        "items": {"type": "string", "pattern": r"\S"}}
                if field.name in ("capabilities", "editions"):
                    item["minItems"] = 1
            properties[field.name] = item
        return {"type": "object", "properties": properties, "additionalProperties": False,
                "required": ["plugin_id", "version", "syntax", "editions", "model", "capabilities"]}


@dataclass(frozen=True, slots=True)
class Probe:
    """只用前缀和提示探测，命中后的不支持版本不能被次选插件吞掉。"""

    score: int
    edition: str = ""
    required: tuple[str, ...] = ()
    missing: tuple[str, ...] = ()
    firmware: str = ""
    namespace: str = ""
    device_model: str = ""

    def __post_init__(self):
        if not all(isinstance(v,str) for v in (self.edition,self.firmware,self.namespace,self.device_model)):
            raise MedicalError("probe", "probe")
        for name in ("required", "missing"):
            values = getattr(self, name)
            if not isinstance(values,(tuple,list)) or not all(isinstance(v,str) for v in values):
                raise MedicalError("probe", "probe")
            object.__setattr__(self,name,tuple(values))
        if type(self.score) is not int or not 0 <= self.score <= 100:
            raise MedicalError("probe", "probe")


@dataclass(frozen=True, slots=True)
class Encoded:
    """独立写出结果，调用方负责选择目标，原件不被修改。"""

    payload: bytes
    references: tuple = ()
    losses: tuple[str, ...] = ()


class Adapter:
    """外部适配模板。派生类按实际能力提供 read、encode 与 close。"""

    def read(self, source, selection, cancel):
        raise MedicalError("unsupported", "read")

    def encode(self, document, profile):
        raise MedicalError("unsupported", "encode")

    def close(self):
        """释放适配器持有的资源。"""


class _ReadDeadline:
    """同时接受插件撤销与调用者主动取消。"""

    def __init__(self, session, caller):
        self._session = session
        self._caller = caller

    def check(self):
        self._session.check()
        self._caller.check()

    def cancel(self):
        self._caller.cancel()


class Session:
    """固定插件代次的会话。禁用会撤销交付权并通知在途读取。"""

    def __init__(self, registry, entry, source, probe=None):
        self._registry = registry
        self._entry = entry
        self._adapter = None
        self._source = source
        self._probe = probe
        self._mutex = Lock()
        self._closed = False
        self.cancel = CancelToken()

    @property
    def source(self):
        return self._source

    @property
    def probe(self):
        """打开本会话时选定的探测结果，包含实际版次与固件。"""
        return self._probe

    @property
    def decoded_limit(self):
        return min(self._registry.limits.decoded_bytes, self.source.limits.decoded_bytes,
                   self.manifest.max_decoded)

    @property
    def manifest(self):
        return self._entry[0]

    def check(self):
        if self._closed or not self._registry.is_current(self._entry):
            raise MedicalError("revoked")
        self.cancel.check()

    def _execute(self, operation, *args, isolated=False):
        if not self._mutex.acquire(blocking=False):
            raise MedicalError("busy")
        try:
            self.check()
            try:
                if self._adapter is None:
                    self._adapter = self._entry[2]()
                    self.check()
                if isolated:
                    from .isolation import IsolatedReader
                    if not isinstance(self._adapter, IsolatedReader):
                        raise MedicalError("isolation_required")
                result = getattr(self._adapter, operation)(*args)
                try:
                    self.check()
                    if operation=="read":
                        args[-1].check()
                except MedicalError:
                    if callable(getattr(result, "close", None)):
                        result.close()
                    raise
                return result
            except MedicalError:
                if self._closed:
                    raise MedicalError("revoked", operation) from None
                raise
            except Exception:
                raise MedicalError("adapter_error", operation) from None
        finally:
            self._mutex.release()
            if self._closed:
                self.close()

    def read(self, selection=None, *, cancel=None, require_isolation=False):
        """宿主在工作线程读取所需区间。"""
        if "read" not in self.manifest.capabilities:
            raise MedicalError("unsupported")
        self.check()
        if require_isolation and not self.manifest.isolated:
            raise MedicalError("isolation_required")
        active = self.cancel if cancel is None else _ReadDeadline(self.cancel, cancel)
        active.check()
        return self._execute("read", self.source, frozen(selection), active, isolated=require_isolation)

    def read_async(self, executor: Executor, selection=None, *, cancel=None, require_isolation=False):
        """使用宿主持有的有界工作池，返回可等待的 Future。"""
        self.check()
        return executor.submit(self.read, frozen(selection), cancel=cancel, require_isolation=require_isolation)

    def encode(self, document, profile):
        if "write" not in self.manifest.capabilities or profile not in self.manifest.editions:
            raise MedicalError("unsupported", "encode")
        result = self._execute("encode", document, profile)
        if not isinstance(result, Encoded) or not isinstance(result.payload, bytes):
            raise MedicalError("payload", "encode")
        if len(result.payload) > self.manifest.max_decoded:
            raise MedicalError("limit", "encode")
        return result

    def _release(self):
        adapter, self._adapter = self._adapter, None
        if adapter is not None:
            adapter.close()

    def close(self):
        self._closed = True
        self.cancel.cancel()
        if self._mutex.acquire(blocking=False):
            try:
                self._release()
            finally:
                self._mutex.release()

    def __enter__(self):
        self.check()
        return self

    def __exit__(self, *_):
        self.close()


class Registry:
    """显式安装、版本协商和撤销。加载代码与来源探测严格分开。"""

    def __init__(self, *, api=(1, 0), features=(), dependencies=(), platform="", limits=None):
        self.api = tuple(api)
        self.features = frozenset(features)
        self.dependencies = frozenset(dependencies)
        self.platform = platform
        self.limits = limits or Limits()
        self._lock = RLock()
        self._entries = {}
        self._views = {}
        self._sessions = WeakSet()
        self._version = 0

    def install(self, manifest: Manifest, probe: Callable, factory: Callable, *, approved=False,
                replace=False, isolation=None):
        """宿主须先独立确认来源与许可。隔离型插件只允许交由宿主提供的隔离工厂。"""
        m = manifest
        if not approved or m.example_only or not m.proof.strip() or not m.license_ref.strip():
            raise MedicalError("restricted", "register")
        if (m.api_major != self.api[0] or m.api_minor > self.api[1]
                or not self.features.issuperset(m.required)):
            raise MedicalError("incompatible", "register")
        if (m.platforms and self.platform not in m.platforms
                or not self.dependencies.issuperset(m.dependencies)):
            raise MedicalError("environment", "register")
        if m.isolated:
            if not callable(isolation):
                raise MedicalError("isolation_required", "register")
            def factory():
                from dataclasses import replace as bounded
                return isolation(bounded(m, max_input=min(self.limits.max_bytes, m.max_input),
                                         max_decoded=min(self.limits.decoded_bytes, m.max_decoded)))
        if not callable(factory) or not callable(probe):
            raise MedicalError("manifest", "register")
        with self._lock:
            if m.plugin_id in self._entries and not replace:
                raise MedicalError("conflict", "register")
            previous = self._entries.get(m.plugin_id)
            self._version += 1
            self._entries[m.plugin_id] = (m, probe, factory, self._version)
            sessions = [s for s in self._sessions if s._entry is previous]
        for session in sessions:
            session.close()

    def disable(self, key):
        with self._lock:
            old = self._entries.pop(key, None)
            sessions = [s for s in self._sessions if s._entry is old]
        for session in sessions:
            session.close()

    def is_current(self, entry):
        with self._lock:
            return self._entries.get(entry[0].plugin_id) is entry

    def open(self, source: SourceSet, *, hints=None, choose=None) -> Session:
        """探测不实例化读取器。同分仅允许显式选择，优先候选不兼容时不自动回退。"""
        prefix = source.prefix()[:self.limits.probe_bytes]
        options = frozen(hints or {})
        with self._lock:
            current = tuple(self._entries.values())
        matches = []
        for entry in current:
            m, probe = entry[:2]
            try:
                hit = probe(prefix[:m.probe_limit], options)
                if not isinstance(hit, Probe):
                    raise TypeError
            except Exception:
                raise MedicalError("probe", "probe") from None
            if hit.score:
                matches.append((hit, entry))
        if not matches:
            raise MedicalError("unsupported", "probe")
        top = max(h.score for h, _ in matches)
        candidates = [(h, e) for h, e in matches if h.score == top]
        if choose is not None:
            candidates = [(h, e) for h, e in candidates if e[0].plugin_id == choose]
        if len(candidates) != 1:
            raise MedicalError("ambiguous", "probe", candidates=(e[0].plugin_id for _, e in candidates))
        hit, entry = candidates[0]
        m = entry[0]
        if (hit.edition not in m.editions or not set(m.semantics).issuperset(hit.required)
                or m.firmware and hit.firmware not in m.firmware):
            raise MedicalError("unsupported_version", "probe")
        if hit.missing:
            raise MedicalError("missing_part", "probe")
        if source._total > min(m.max_input, self.limits.max_bytes):
            raise MedicalError("limit", "probe")
        with self._lock:
            if not self.is_current(entry):
                raise MedicalError("revoked")
            session = Session(self, entry, source, hit)
            self._sessions.add(session)
            return session

    def bind_view(self, kind, schema, factory, *, semantics=()):
        """独立注册模型工厂。未知语义不下载插件、不解释数据。"""
        if not callable(factory) or not kind or type(schema) is not int or schema < 1:
            raise MedicalError("factory")
        self._views[kind, schema] = (factory, frozenset(semantics))

    def view_for(self, manifest: Manifest):
        record = self._views.get((manifest.model, manifest.schema))
        if record is None or not record[1].issuperset(manifest.semantics):
            return None
        return record[0]

    @staticmethod
    def capabilities(manifest, *, granted, valid, verified, backend):
        """逐操作返回首个限制原因。调用方在授权或数据状态改变时重新计算。"""
        gates = (("restricted", granted), ("invalid", valid), ("unverified", verified), ("backend", backend))
        return {action: next((code for code, allowed in gates if action not in allowed), "")
                for action in manifest.capabilities}
