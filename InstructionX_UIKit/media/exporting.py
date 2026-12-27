# -*- coding: utf-8 -*-
"""输出快照与任务回执。所有文件、编码器和队列操作由宿主执行。"""

from collections import deque
from dataclasses import dataclass, field, replace
from fractions import Fraction
from math import ceil, isfinite

from .edits import identity
from .sequence import EditConflict
from .timing import rational


def _positive(*values):
    return all(type(v) is int and v > 0 for v in values)


def _range(span):
    start, end = span
    if type(start) is not int or type(end) is not int or end <= start:
        raise EditConflict("range")
    return start, end


@dataclass(frozen=True, slots=True)
class ExportVideo:
    codec: str
    size: tuple
    frame_rate: Fraction
    color: str
    bitrate: int | None
    mode: str = "cbr"
    scan: str = ""

    def __post_init__(self):
        size, rate = tuple(self.size), rational(self.frame_rate)
        if (not self.codec or not self.color or len(size) != 2 or not _positive(*size) or rate <= 0
                or self.bitrate is not None and not _positive(self.bitrate)):
            raise EditConflict("video")
        object.__setattr__(self, "size", size)
        object.__setattr__(self, "frame_rate", rate)


@dataclass(frozen=True, slots=True)
class ExportAudio:
    codec: str
    sample_rate: int
    bitrate: int | None
    bus: str
    role: str
    channels: tuple
    layout: str = ""

    def __post_init__(self):
        ids = tuple(self.channels)
        if (not _positive(self.sample_rate) or not self.codec or not self.bus or not self.role or not ids
                or len(ids) != len(set(ids)) or not all(type(i) is int for i in ids)
                or self.bitrate is not None and not _positive(self.bitrate)):
            raise EditConflict("audio")
        object.__setattr__(self, "channels", ids)


def _subtitles(entries):
    pairs = tuple((lang, mode) for lang, mode in entries)
    if len({k for k, _ in pairs}) != len(pairs) or not all(
            lang and mode in ("burn", "embed", "sidecar", "off") for lang, mode in pairs):
        raise EditConflict("subtitles")
    return pairs


@dataclass(frozen=True, slots=True)
class ExportPreset:
    id: str
    title: str
    version: int
    container: str
    video: ExportVideo | None
    audio: ExportAudio | None
    subtitles: tuple = ()

    def __post_init__(self):
        if not self.id or not self.title or not self.container or type(self.version) is not int or self.version < 0:
            raise EditConflict("preset")
        if ((self.video is not None and not isinstance(self.video, ExportVideo)) or
                (self.audio is not None and not isinstance(self.audio, ExportAudio))):
            raise EditConflict("preset")
        object.__setattr__(self, "subtitles", _subtitles(self.subtitles))


@dataclass(frozen=True, slots=True)
class ExportCapability:
    """同一声明内的组合兼容，存在互斥条件时按设备或约束拆成多条。"""

    container: str
    video: tuple = ()
    audio: tuple = ()
    subtitles: tuple = ()
    device: str = ""

    def __post_init__(self):
        for key in ("video", "audio", "subtitles"):
            object.__setattr__(self, key, tuple(getattr(self, key)))
        if (not self.container or not all(isinstance(v, ExportVideo) for v in self.video)
                or not all(isinstance(a, ExportAudio) for a in self.audio)
                or not all(mode in ("burn", "embed", "sidecar", "off") for mode in self.subtitles)):
            raise EditConflict("capability")


@dataclass(frozen=True, slots=True)
class ExportSource:
    """原片引用与受影响的项目帧范围。不能把预览代理静默替换成母版。"""

    id: str
    revision: int
    span: tuple
    online: bool = True
    proxy: bool = False

    def __post_init__(self):
        if not self.id or type(self.revision) is not int or self.revision < 0:
            raise EditConflict("source")
        object.__setattr__(self, "span", _range(self.span))


@dataclass(frozen=True, slots=True)
class ExportProject:
    id: str
    revision: int
    rate: Fraction
    sequence: tuple
    sources: tuple
    marked: tuple | None = None
    selection: tuple | None = None
    languages: tuple = ()

    def __post_init__(self):
        if not self.id or type(self.revision) is not int or self.revision < 0 or rational(self.rate) <= 0:
            raise EditConflict("project")
        object.__setattr__(self, "rate", rational(self.rate))
        object.__setattr__(self, "sequence", _range(self.sequence) if self.sequence else ())
        for k in ("marked", "selection"):
            if span := getattr(self, k):
                a, b = _range(span)
                if not self.sequence or a < self.sequence[0] or b > self.sequence[1]:
                    raise EditConflict("range")
                object.__setattr__(self, k, (a, b))
            else:
                object.__setattr__(self, k, None)
        object.__setattr__(self, "sources", tuple(self.sources))
        object.__setattr__(self, "languages", tuple(dict.fromkeys(self.languages)))
        if not all(isinstance(s, ExportSource) for s in self.sources):
            raise EditConflict("source")

    def range_sources(self, span):
        a, b = span
        return tuple(s for s in self.sources if s.span[0] < b and a < s.span[1])


@dataclass(frozen=True, slots=True)
class ExportSpec:
    """不可变请求。码率均以每秒比特计，区间单位为项目帧，代理尺寸不参与输出计算。"""

    project: str
    revision: int
    project_rate: Fraction
    span: tuple
    sources: tuple
    preset: ExportPreset
    directory: str
    filename: str
    overwrite: bool = False
    policy: str = "queue"
    device: str = ""

    def __post_init__(self):
        if (not self.project or type(self.revision) is not int or self.revision < 0 or rational(self.project_rate) <= 0
                or self.policy not in ("queue", "now") or not isinstance(self.preset, ExportPreset)):
            raise EditConflict("project")
        object.__setattr__(self, "project_rate", rational(self.project_rate))
        object.__setattr__(self, "span", _range(self.span))
        object.__setattr__(self, "sources", tuple(self.sources))
        if not all(isinstance(s, ExportSource) for s in self.sources):
            raise EditConflict("source")

    @property
    def duration(self):
        a, b = self.span
        return (b-a)/self.project_rate

    @property
    def frames(self):
        return ceil(self.duration*self.preset.video.frame_rate) if self.preset.video else 0

    @property
    def estimate_mb(self):
        rates = [m.bitrate for m in (self.preset.video, self.preset.audio) if m is not None]
        if not rates or None in rates:
            return None
        return self.duration*sum(rates)/8_000_000

    def problems(self, capabilities, *, allow_overwrite=False):
        """返回字段名和附带参数。不会打开目录、检查网络或启动外部服务。"""
        p, errors = self.preset, []
        if (not self.filename.strip() or self.filename in (".", "..") or
                any(ch in self.filename for ch in ("/", "\\", "\0"))):
            errors.append(("filename", None))
        if not self.directory.strip() or "\0" in self.directory:
            errors.append(("directory", None))
        if self.overwrite and not allow_overwrite:
            errors.append(("overwrite", None))
        if p.video is None and p.audio is None:
            errors.append(("streams", None))
        options = tuple(c for c in capabilities if c.container == p.container and c.device == self.device)
        if not options:
            errors.append(("service", p.container))
        if p.video:
            valid = tuple(c for c in options if p.video in c.video)
            if not valid:
                errors.append(("video", p.video.codec))
            options = valid
        if p.audio:
            valid = tuple(c for c in options if p.audio in c.audio)
            if not valid:
                errors.append(("audio", p.audio.codec))
            options = valid
        for language, mode in p.subtitles:
            if mode == "off":
                continue
            options = tuple(c for c in options if mode in c.subtitles)
            if not options or mode == "burn" and not p.video:
                errors.append(("subtitles", language))
        for source in self.sources:
            if source.proxy or not source.online:
                errors.append(("proxy" if source.proxy else "offline", source))
        return tuple(errors)


@dataclass(frozen=True, slots=True)
class ExportRequest:
    spec: ExportSpec
    retry_of: int | None = None
    operation_id: str = field(default_factory=identity)


@dataclass(frozen=True, slots=True)
class ExportPreview:
    project: str
    revision: int
    frame: int
    size: tuple
    request_id: str = field(default_factory=identity)


@dataclass(frozen=True, slots=True)
class ExportJob:
    """状态由宿主报告，不因进度达 100% 或本地取消意图提前推断终态。"""

    id: int
    version: int
    spec: ExportSpec
    state: str
    phase: str = ""
    progress: float | None = None
    remaining: float | None = None
    operation_id: str | None = None
    file: str = ""
    reason: str = ""
    log: str = ""

    def __post_init__(self):
        if (type(self.id) is not int or self.id < 0 or type(self.version) is not int or self.version < 0
                or self.state not in ("queued", "running", "completed", "failed", "cancelled")
                or self.progress is not None and not 0 <= self.progress <= 1
                or self.remaining is not None and (not isfinite(self.remaining) or self.remaining < 0)
                or self.operation_id is not None and (not isinstance(self.operation_id, str) or not self.operation_id)
                or not isinstance(self.spec, ExportSpec)):
            raise EditConflict("job", self.id)

    @property
    def terminal(self):
        return self.state in ("completed", "failed", "cancelled")


class ExportQueue:
    """在 UI 端保留有限任务行。历史归宿主持有，满载时显式移除已归档任务。"""

    def __init__(self, capacity=512):
        if not _positive(capacity):
            raise EditConflict("capacity")
        self.capacity = capacity
        self.jobs, self.cancelling = {}, set()
        self.checking = self.pending = None
        self._bound = {}
        # 只保留最近被拒绝或归档的凭证。永久历史由宿主保存。
        self._closed_operations = deque(maxlen=capacity)
        self._archived = deque(maxlen=capacity)

    def check(self, spec, *, retry_of=None):
        if self.checking or self.pending or len(self.jobs) >= self.capacity:
            raise EditConflict("pending" if self.checking or self.pending else "capacity")
        if retry_of is not None:
            old = self.jobs.get(retry_of)
            if not old or old.state != "failed" or spec != old.spec:
                raise EditConflict("retry")
        self.checking = ExportRequest(spec, retry_of)
        return self.checking

    def checked(self, request, *, writable, exists, available, services, allow_overwrite=False):
        if not request or request != self.checking:
            raise EditConflict("stale")
        for failed, code in ((not available, "unavailable"), (not services, "service"),
                             (not writable, "directory"),
                             (exists and not (request.spec.overwrite and allow_overwrite), "exists")):
            if failed:
                self.reject(request.operation_id)
                raise EditConflict(code)
        self.checking = None
        self.pending = request
        return request

    def reject(self, operation_id):
        for key in ("checking", "pending"):
            current = getattr(self, key)
            if current and current.operation_id == operation_id:
                setattr(self, key, None)
                self._closed_operations.append(operation_id)
                return True
        return False

    def put(self, job):
        """允许导入外部任务。预检中的操作不能被当成已经启动的导出。"""
        operation = job.operation_id
        previous = self.jobs.get(job.id)
        if operation and (operation in self._closed_operations
                          or self.checking and operation == self.checking.operation_id
                          or self._bound.get(operation, job.id) != job.id):
            return False
        if previous and previous.operation_id:
            if operation is not None and operation != previous.operation_id:
                return False
            if operation is None:
                job = replace(job, operation_id=previous.operation_id)
        if job.id in self._archived:
            return False
        if previous and (previous.terminal or job.version <= previous.version or previous.spec != job.spec
                         or previous.state == "running" and job.state == "queued"):
            return False
        request = self.pending
        if request and request.operation_id == operation:
            if previous or request.spec != job.spec or request.retry_of == job.id:
                return False
            self.pending = None
        elif not previous:
            # 外部队列刷新不能拿走已通过或正在等待预检的最后一个名额。
            reserved = int(bool(self.pending or self.checking))
            if len(self.jobs)+reserved >= self.capacity:
                raise EditConflict("capacity")
        if operation:
            self._bound[operation] = job.id
        self.jobs[job.id] = job
        if job.terminal:
            self.cancelling.discard(job.id)
        return True

    def cancel(self, job_id):
        job = self.jobs[job_id]
        if job.terminal or job_id in self.cancelling:
            return None
        self.cancelling.add(job_id)
        return job.version

    def forget(self, job_id):
        request = self.pending or self.checking
        if request and request.retry_of == job_id:
            return False
        if job_id in self.jobs and self.jobs[job_id].terminal:
            job = self.jobs.pop(job_id)
            self._archived.append(job_id)
            if job.operation_id:
                self._bound.pop(job.operation_id, None)
                self._closed_operations.append(job.operation_id)
            return True
        return False
