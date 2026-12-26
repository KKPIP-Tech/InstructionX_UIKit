# -*- coding: utf-8 -*-
"""新文件写出授权、编码和原子创建边界。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


from pathlib import Path
from tempfile import TemporaryDirectory
from dataclasses import replace
from hashlib import sha256
import numpy as np
from InstructionX_UIKit.medical import (
    SourceSet, Limits, CancelToken, MedicalError, SourceToken, DocumentRef, read_dicom,
    DicomOutput, DicomExport,
)


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


token = SourceToken("out",2)


def output(**kw):
    return replace(DicomOutput(study="1.2.777.1",series="1.2.777.2",instance="1.2.777.3",
                               implementation="1.2.777.4",series_number=3,instance_number=2,
                               date="20261225",time="090432.123",manufacturer="Fixture",
                               model="A",serial="fixture1",software="1.0"),**kw)


def read(out):
    return read_dicom(SourceSet({"obj":out.payload}))


from InstructionX_UIKit.medical.dicom._output import _Writer, _decimal
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor


def make(x=None, *, authorized=True, limits=None, cancel=None):
    enc = _Writer(x or output(),authorized,limits,cancel)
    storage = "1.2.777.5"
    rows = enc.common(storage,"PR")
    enc.reference(DocumentRef(token,"1.2.777.6"))
    enc.losses.append("unsupported")
    rows.append((0x00081115,"SQ", [[(0x0020000E,"UI","1.2.777.7")]]))
    return enc.finish("fixture",storage,rows)[0]


for edit, code in ((dict(study="1.02"),"uid"),(dict(instance="1.2.777.2"),"identity"),
                   (dict(instance="1.2.777.6"),"identity"),(dict(date="20260229"),"date"),
                   (dict(time="240000"),"date"),(dict(patient_name="A\\B"),"text"),
                   (dict(manufacturer=""),"text"),(dict(accession="a"*18),"text")):
    rejects(lambda:make(output(**edit)), "export."+code)
assert _decimal("10.00") == "10.00"
rejects(lambda:_decimal("1e999"),"export.number")
rejects(lambda:_decimal(1.2345678901234567),"export.precision")
rejects(lambda:make(authorized=1),"export.permission")
rejects(lambda:make(limits=Limits(max_bytes=64)),"export.limit")
rejects(lambda:make(limits=Limits(max_elements=3)),"export.limit")
cancel = CancelToken()
cancel.cancel()
rejects(lambda:make(cancel=cancel),"cancelled")
ctx = output(patient_name="模拟^甲",patient_id="HIDDEN_ID")
assert "HIDDEN_ID" not in repr(ctx)
out = make(ctx)
assert "HIDDEN_ID" not in repr(out)
ds = read(out)
assert ds.value(0x00100010) == ctx.patient_name and ds.value(0x00100020) == ctx.patient_id
assert ds.value(0x00020003) == ds.value(0x00080018) == out.instance == ctx.instance
assert ds.value(0x00020002) == ds.value(0x00080016)
assert ds.items(0x00081115)[0].value(0x0020000E) == "1.2.777.7"
assert ds.value(0x00020000) + 144 == ds.offset
with TemporaryDirectory() as directory:
    path = Path(directory)/"new.dcm"
    args = dict(authorized=True, accept_losses=out.losses)
    rejects(lambda:out.write_new(path), "export.permission")
    rejects(lambda:out.write_new(path,authorized=True), "export.losses")
    rejects(lambda:out.write_new(path,**args,cancel=cancel), "cancelled")
    with patch("os.link",side_effect=OSError("sensitive")):
        rejects(lambda:out.write_new(path,**args),"export.target")
    assert not list(path.parent.iterdir())
    seen = []
    def attempt(i):
        try:
            return out.write_new(path,**args)
        except MedicalError as e:
            return e.code
    with ThreadPoolExecutor(4) as ex:
        seen = list(ex.map(attempt,range(8)))
    assert seen.count("export.exists") == 7 and seen.count(out.digest)==1,seen
    assert path.read_bytes() == out.payload and list(path.parent.iterdir()) == [path]
    rejects(lambda:make().write_new(path,**args),"export.exists")
    assert sha256(path.read_bytes()).hexdigest() == out.digest
print("通过写出授权、显式小端 Part 10、原值、取消、错误清理和八路并发新建保护")
