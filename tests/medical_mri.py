# -*- coding: utf-8 -*-
"""帧导航与多维选择共用的实样选择及按需构造的时空斜坡。"""

from contextlib import contextmanager
import gzip
import json
from pathlib import Path
from struct import pack_into
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from InstructionX_UIKit.medical import FrameRef, SourceSet
from tests.medical_inputs import complete, sample_root


def _nifti_header(x, y, z, t=0):
    head = bytearray(352)
    pack_into("<i", head, 0, 348)
    pack_into("<8h", head, 40, 4 if t else 3, x, y, z, t or 1, 1, 1, 1)
    pack_into("<2h", head, 70, 16, 32)
    pack_into("<8f", head, 76, 1, .5, .5, .5, 1.8, 0, 0, 0)
    pack_into("<2f", head, 108, 352, 1)
    pack_into("<B", head, 123, 10 if t else 0)
    pack_into("<2h", head, 252, 1, 0)
    head[344:348] = b"n+1\0"
    return bytes(head)


class _Spatial:
    """保留四回波的原尺寸寻址，只按当前层生成浮点值。"""

    plane = 360*480*4
    size = 352+256*plane
    head = _nifti_header(360, 480, 256)

    def __init__(self, echo):
        self.echo = echo

    def read_at(self, offset, length):
        if offset < 352:
            return self.head[offset:offset+length]
        # 若测试路径试图读取整卷，直接揭示回归。
        assert length == self.plane and (offset-352) % self.plane == 0
        z = (offset-352)//self.plane
        values = np.arange(360*480, dtype="<f4")
        values += self.echo*1_000_000+z*1000
        return values.tobytes()


def _mesoscale(cancel):
    cancel.check()
    return [(SourceSet({"plane.nii": _Spatial(echo)}), ms)
            for echo, ms in enumerate((10.2, 15.1, 20., 24.9))]


def _functional(cancel):
    items = {}
    for i in range(3):
        cancel.check()
        values = np.arange(200*40*6*8, dtype="<f4") + i*1_000_000
        items[f"e{i}.nii.gz"] = gzip.compress(_nifti_header(8, 6, 40, 200)+values.tobytes(), compresslevel=1)
        items[f"e{i}.json"] = json.dumps(dict(RepetitionTime=1.8, EchoTime=(i+1)/100.)).encode()
    return SourceSet(items)


class _Film:
    shape = (1170, 48, 64)

    def __init__(self, cancel):
        cancel.check()

    def frame(self, point, cancel):
        cancel.check()
        data = ((np.arange(48*64).reshape(48, 64)+point.number) % 256).astype(np.uint8)
        return FrameRef(point.ref, data, dimensions=dict(lossy=True, quantitative=False),
                        timestamp_ns=point.timestamp_ns, window=(126., 221.))


def _paths(sample):
    if sample["key"] == "edlow-video":
        return sample["path"], sample["movie"]
    spatial = sample["key"] == "ds007418"
    stem = ("sub-01_ses-105t_echo-{}_part-mag_T2star" if spatial else
            "sub-a01_task-rest_acq-tr1800_echo-{}_part-mag_bold")
    return tuple(sample["path"].parent/(stem.format(i)+suffix)
                 for i in range(1, 5 if spatial else 4) for suffix in (".nii.gz", ".json"))


@contextmanager
def preview(ns, name, source):
    """只替换缺件数据的外部入口，保持解析、缩略图、异步请求、时间轴和视口代码不变。"""
    entry, generate = {"ds007418": ("_mesoscale", _mesoscale), "ds006926": ("_openneuro", _functional),
                       "edlow-video": ("_edlow_movie", _Film)}[source]
    root = sample_root()
    item = ns[entry](root)
    local = complete(*_paths(item))
    print("本机原件" if local else "测试生成", source)
    with TemporaryDirectory() as directory:
        replacements = {}
        if not local:
            marker = Path(directory)/"fixture"
            marker.touch()
            replacements[entry] = lambda root: dict(item, load=generate, path=marker)
        with patch.dict(ns, replacements):
            demo = ns[name](root=root)
            demo.picker.setCurrentIndex(next(i for i, row in enumerate(demo.samples) if row["key"] == source))
            if source == "edlow-video":
                demo.expected_frame_shape = (1760, 1760) if local else (48, 64)
            yield demo
