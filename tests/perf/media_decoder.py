# -*- coding: utf-8 -*-
"""仅真实窗口测试使用的本地解码宿主。只接受经过逐帧 PTS 验证的恒定帧率测试文件。"""

from fractions import Fraction
from hashlib import file_digest
import json
from math import ceil
import os
from queue import Empty, Full, Queue
import subprocess
from threading import Event, Thread
from time import perf_counter_ns as now

from PySide6.QtGui import QImage

from InstructionX_UIKit.media import NV12
from tests.perf.media_video import Pace, Video
from tests.perf.medical_display import UHD


def validate(data, rate, count):
    stream, = data["streams"]
    if (stream["width"], stream["height"]) != UHD or stream.get("sample_aspect_ratio") != "1:1":
        raise ValueError("输入必须是 3840×2160 方形像素")
    if (stream.get("codec_name") != "h264" or stream.get("pix_fmt") != "yuv420p"
            or stream.get("color_range") != "tv" or stream.get("color_space") != "bt709"
            or stream.get("field_order") != "progressive"):
        raise ValueError("须为逐行 H.264、8 位 4:2:0、BT.709 有限范围")
    base = Fraction(stream["time_base"])
    frames = data["frames"]
    if len(frames) < count or Fraction(stream["avg_frame_rate"]) != rate:
        raise ValueError("本地测试片不足观察时长或帧率不匹配")
    for i, frame in enumerate(frames):
        if int(frame["pts"])*base*rate != i:
            raise ValueError(f"输入时刻不连续或非等时长，第 {i} 帧")
    return stream, len(frames)


def verify_clip(args):
    if args.scene not in ("A1", "A2") or not args.ffmpeg or not args.clip:
        raise ValueError("仅 A1 和 A2 可同时指定 --ffmpeg 与 --clip")
    clip = args.clip.resolve(strict=True)
    ffmpeg = args.ffmpeg.resolve(strict=True)
    probe = ffmpeg.with_name("ffprobe"+ffmpeg.suffix)
    if not all(p.is_file() for p in (ffmpeg, probe, clip)):
        raise ValueError("需提供测试文件与同目录的 ffmpeg、ffprobe")
    cmd = [str(probe), "-v", "error", "-protocol_whitelist", "file", "-threads", "6", "-select_streams", "v:0",
           "-show_entries", "stream=codec_name,width,height,sample_aspect_ratio,pix_fmt,color_range,"
           "color_space,field_order,avg_frame_rate,time_base:frame=pts", "-of", "json", str(clip)]
    stream, total = validate(json.loads(subprocess.check_output(cmd, timeout=180)), args.rate,
                             ceil((args.warmup+args.seconds+2)*args.rate))
    version = subprocess.check_output([str(ffmpeg), "-version"], timeout=20).decode("utf8").splitlines()[0]
    with clip.open("rb") as f:
        digest = file_digest(f, "sha256").hexdigest()
    return dict(stream=stream, frames=total, sha256=digest, decoder=version)


def _pipe():
    if os.name == "nt":
        import ctypes as ct
        import msvcrt
        read, write = ct.c_void_p(), ct.c_void_p()
        # 默认匿名管道过小，传输 4K RGBA8 会触发大量内核切换。
        if not ct.windll.kernel32.CreatePipe(ct.byref(read), ct.byref(write), None, 2*1024*1024):
            raise ct.WinError()
        r = msvcrt.open_osfhandle(read.value, os.O_RDONLY | os.O_BINARY)
        w = msvcrt.open_osfhandle(write.value, os.O_WRONLY | os.O_BINARY)
    else:
        r, w = os.pipe()
    return os.fdopen(r, "rb", buffering=0), os.fdopen(w, "wb", buffering=0)


def read_frame(stream, dst):
    view = memoryview(dst).cast("B")
    while view:
        count = stream.readinto(view)
        if not count:
            raise EOFError("解码在一帧结束前中断")
        view = view[count:]


class ImagePool:
    """预分配有限个槽。外部仍持有图像时，bits() 写入前由 Qt 分离旧帧。"""

    def __init__(self, width, height, count):
        self.slots = [QImage(width, height, QImage.Format_RGBA8888) for _ in range(count)]
        if not self.slots or any(image.isNull() for image in self.slots):
            raise MemoryError("RGBA8 帧分配失败")
        self.cursor = 0

    def read(self, stream):
        slot = self.slots[self.cursor]
        read_frame(stream, slot.bits())
        self.cursor = (self.cursor+1) % len(self.slots)
        return QImage(slot)


class PlanePool:
    """按顺序读取原始 Y、UV 字节。持有旧帧时由 Qt 负责写时分离。"""

    def __init__(self, width, height, count):
        if width % 4 or height % 2 or min(width, height, count) <= 0:
            raise ValueError("测试片须使用四字节对齐且无行尾填充的 NV12")
        self.slots = [(QImage(width, height, QImage.Format_Grayscale8),
                       QImage(width//2, height//2, QImage.Format_Grayscale16)) for _ in range(count)]
        if any(p.isNull() or p.bytesPerLine() != width for pair in self.slots for p in pair):
            raise MemoryError("NV12 平面分配失败")
        self.cursor = 0

    def read(self, stream):
        y, uv = self.slots[self.cursor]
        read_frame(stream, y.bits())
        read_frame(stream, uv.bits())
        self.cursor = (self.cursor+1) % len(self.slots)
        return NV12.from_images(y, uv)


class Decoder:
    """解码与界面异步，最多预取三帧。严格按帧到达顺序取出，不丢弃、重复或补帧。"""

    def __init__(self, args):
        self.frames = Queue(3)
        self.closing = Event()
        self.failure = None
        self.nv12 = args.scene == "A1"
        self.work, self.peak = [], 0
        self.reader, writer = _pipe()
        cmd = [str(args.ffmpeg.resolve()), "-nostdin", "-hide_banner", "-xerror", "-loglevel", "error",
               "-protocol_whitelist", "file", "-filter_threads", "8", "-threads", "6",
               "-noautorotate", "-i", str(args.clip.resolve()), "-map", "0:v:0", "-an", "-sn", "-dn",
               "-fps_mode", "passthrough", "-pix_fmt", "nv12" if self.nv12 else "rgba",
               "-threads:v", "1", "-f", "rawvideo", "pipe:1"]
        try:
            with writer:
                self.process = subprocess.Popen(cmd, stdout=writer, stdin=subprocess.DEVNULL, bufsize=0)
        except Exception:
            self.reader.close()
            raise
        self.thread = Thread(target=self.run, name="media-decode")
        self.thread.start()

    def run(self):
        w, h = UHD
        try:
            pool = (PlanePool if self.nv12 else ImagePool)(w, h, self.frames.maxsize+3)
            while not self.closing.is_set():
                begin = now()
                data = pool.read(self.reader)
                ready = now()
                i = len(self.work)
                while not self.closing.is_set():
                    try:
                        self.frames.put((i, data), timeout=.1)
                    except Full:
                        continue
                    size = self.frames.qsize()
                    self.peak = max(self.peak, size)
                    self.work.append((i, begin, ready, now(), size))
                    break
        except Exception as exc:
            if not self.closing.is_set():
                self.failure = repr(exc)

    def frame(self, n):
        try:
            index, data = self.frames.get(timeout=3 if n else 12)
        except Empty as error:
            raise RuntimeError(self.failure or "解码没有按时交付") from error
        if n != index:
            raise ValueError("解码帧号不连续")
        return data

    def close(self):
        self.closing.set()
        if self.process.poll() is None:
            self.process.terminate()
        try:
            self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=3)
        self.thread.join(timeout=4)
        self.reader.close()
        while not self.frames.empty():
            self.frames.get_nowait()
        if self.thread.is_alive():
            raise RuntimeError("解码线程未退出")


class Decoded(Video):
    def __init__(self, app, args):
        from InstructionX_UIKit.components import VideoViewer
        self.app, self.scene, self.rate = app, args.scene, args.rate
        self.window = self.viewer = VideoViewer(controls=False)
        self.samples = []
        self.origin = self.arrival = None
        self.source = Decoder(args)
        try:
            self.initial = self.source.frame(0)
            self.viewer.set_frame(self.initial, source_id=self.scene, frame_id=0)
            self.timer = Pace(self.window, self.next_frame, self.advance)
            self.viewer.frame_drawn.connect(self.painted)
        except Exception:
            self.source.close()
            raise

    def next_frame(self, n):
        if n:
            return self.source.frame(n)
        image, self.initial = self.initial, None
        return image

    def result(self):
        data = super().result()
        data.update(source="decoded", queue_capacity=3, queue_peak=self.source.peak,
                    decoded=len(self.source.work), decoder_error=self.source.failure)
        return data
