# -*- coding: utf-8 -*-
"""独立选择两种 CT 输入。缺少发布包时只在临时目录构造小幅面的完整序列。"""

from contextlib import contextmanager
import gc
from hashlib import sha256
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np

from demo.manual.examples import lessons
from demo.manual.examples.medical import _ct_archive, _ct_samples
from tests.medical_inputs import complete, sample_root


def _element(tag, vr, data):
    if isinstance(data, int):
        data = pack("<H", data)
    if isinstance(data, str):
        data = data.encode("ascii")
    if len(data) % 2:
        data += b"\0" if vr == "UI" else b" "
    prefix = pack("<HH2s", tag >> 16, tag & 65535, vr.encode("ascii"))
    size = pack("<HI", 0, len(data)) if vr == "OW" else pack("<H", len(data))
    return prefix + size + data


def _ct_frame(z, n):
    e = _element
    values = (np.arange(12*16, dtype="<i2") + z).tobytes()
    return (bytes(128)+b"DICM"+e(0x00020010, "UI", "1.2.840.10008.1.2.1")
            + e(0x00080016, "UI", "1.2.840.10008.5.1.4.1.1.2")
            + e(0x00080018, "UI", f"2.25.9.{n}") + e(0x00080060, "CS", "CT")
            + e(0x0020000D, "UI", "2.25.1") + e(0x0020000E, "UI", "2.25.2")
            + e(0x00200013, "IS", str(n)) + e(0x00200032, "DS", f"0\\0\\{z*.5}")
            + e(0x00200037, "DS", "1\\0\\0\\0\\1\\0") + e(0x00200052, "UI", "2.25.3")
            + e(0x00280002, "US", 1) + e(0x00280004, "CS", "MONOCHROME2")
            + e(0x00280010, "US", 12) + e(0x00280011, "US", 16)
            + e(0x00280030, "DS", "0.39\\0.39") + e(0x00280100, "US", 16)
            + e(0x00280101, "US", 16) + e(0x00280102, "US", 15) + e(0x00280103, "US", 1)
            + e(0x00281052, "DS", "0") + e(0x00281053, "DS", "1") + e(0x00281054, "LO", "HU")
            + e(0x7FE00010, "OW", values))


def _generated(folder, item):
    shark = item["key"] == "shark"
    count = 529 if shark else 291
    path = folder/"generated.zip"
    with ZipFile(path, "w", compression=ZIP_DEFLATED, compresslevel=1) as archive:
        for i in range(count):
            # 一组文件名与空间位置相反，防止按文件名顺序显示也能通过。
            z = count-1-i if shark else i
            archive.writestr(f"ct/{i:04d}.dcm", _ct_frame(z, i+94))
        archive.writestr("ct/notes.txt", b"test")
    spec = dict(size=path.stat().st_size, count=count, digest=sha256(path.read_bytes()).hexdigest(),
                prefix="ct/", instance=(479, 573) if shark else None)
    return dict(item, path=path, load=lambda cancel: _ct_archive(path, cancel, **spec))


@contextmanager
def ct_sample(index):
    """不捕获现场原件的解析错误，异步和同步都使用同一份输入。"""
    root = sample_root()
    items = list(_ct_samples(root))
    local = complete(items[index]["path"])
    print("本机原件" if local else "测试生成", items[index]["key"])
    with TemporaryDirectory() as directory:
        if not local:
            items[index] = _generated(Path(directory).resolve(), items[index])
        scope = dict(__name__="independent")
        exec(compile(lessons()["medical_image"].source(runnable=True), "medical_image", "exec"), scope)
        scope["_ct_samples"] = lambda root: tuple(items)
        try:
            yield items[index], (512, 512) if local else (12, 16), lambda: scope["medical_image"](root=root)
        finally:
            # ZipFile 在最后一个延迟切片引用释放时关闭。Windows 清理目录前回收环。
            gc.collect()
