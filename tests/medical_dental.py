# -*- coding: utf-8 -*-
"""牙片及牙位测试共用现场原包或临时 JPEG 和工作表。"""

from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImage

from tests.medical_inputs import complete, sample_root


PICTURES = (("Training", "503", (1370, 1542)), ("Testing", "504", (1370, 1542)),
            ("Validation", "500", (1533, 1366)), ("Training", "501", (1537, 1362)))


def _jpeg(height, width):
    image = QImage(width, height, QImage.Format.Format_RGB888)
    image.fill(0)
    for i in range(min(width, height)):
        image.setPixel(i, i, 0xffffff)
    out = QBuffer()
    assert out.open(QIODevice.OpenModeFlag.WriteOnly)
    assert image.save(out, "JPEG")
    return bytes(out.data())


def _worksheet():
    rows = []
    for i in range(1000):
        entry = (2, 3, 4, 5)[i % 4]
        rows.append(f'<row><c><v>{i+1}</v></c><c t="s"><v>0</v></c><c t="s"><v>1</v></c>'
                    f'<c t="s"><v>{entry}</v></c></row>')
    out = BytesIO()
    with ZipFile(out, "w", compression=ZIP_DEFLATED) as book:
        names = ("Upper", "Right", "11,12", "13,51", "11,11", "33")
        book.writestr("xl/sharedStrings.xml", "<sst>"+"".join(f"<si><t>{s}</t></si>" for s in names)+"</sst>")
        book.writestr("xl/worksheets/sheet1.xml", "<worksheet><row/>"+"".join(rows)+"</worksheet>")
    return out.getvalue()


@contextmanager
def dental_archive(ns):
    root = sample_root()
    if complete(ns["_denpar"](root)["path"]):
        print("本机原件 denpar")
        yield root, [(number, shape) for _, number, shape in PICTURES]
        return
    print("测试生成 denpar")
    with TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        path = ns["_denpar"](root)["path"]
        path.parent.mkdir(parents=True)
        shapes = []
        with ZipFile(path, "w") as archive:
            for group, number, (height, width) in PICTURES:
                shape = height//16, width//16
                archive.writestr(f"Dataset/{group}/Images/{number}.jpg", _jpeg(*shape))
                shapes.append((number, shape))
            archive.writestr("Dataset/Characteristics of radiographs included.xlsx", _worksheet())
        # 仅对本测试刚生成的压缩包替换发布件摘要入口，继续走手册的解析和显示。
        def generated(source, cancel):
            raw = source.read(cancel=cancel)
            assert raw == path.read_bytes()
            return raw

        with patch.dict(ns, {"_denpar_bytes": generated}):
            yield root, shapes
