# -*- coding: utf-8 -*-
"""按页面需要的表选择真实文件。缺表时只在测试临时目录编写 CSV。"""

from contextlib import contextmanager
import csv
import gzip
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tests.medical_inputs import complete, sample_root


def _table(key):
    if key == "patients":
        return ["subject_id", "gender"], [["A", "X"], ["B", "Y"]]
    if key == "admissions":
        return (["subject_id", "hadm_id", "admittime", "admission_type", "admission_location"],
                [[letter, f"V{i}", f"2000-01-{i:02d}", "TYPE", "PLACE"] for i, letter in enumerate("ABAB", 1)])
    if key == "d_icd_diagnoses":
        return (["long_title"], [[s] for s in ("RIGHT FOREARM", "left lower leg", "left front wall of thorax",
                                                "right scapular region")])
    if key == "transfers":
        return ["careunit"], [[s] for s in ("", "Unknown", "A", "B", "B", "C", "D")]
    if key == "d_labitems":
        return ["itemid", "label"], [["51099", "Item A"], ["2", "Item B"]]
    assert key == "labevents"
    headers = "itemid,value,valueuom,ref_range_lower,ref_range_upper,flag,storetime,charttime".split(",")
    rows = []
    for i, val in enumerate(("1.20", "0", "0.000", "NEG", "<2", "", "", "", "7", "8", "9")):
        lo, hi = ("", "") if i >= 8 else ("0", "4")
        rows.append(["2" if i else "51099", val, "u", lo, hi, "abnormal" if i % 2 else "", "",
                     f"2000-01-01 00:{i:02d}:00"])
    return headers, rows


@contextmanager
def hospital(ns, *keys):
    """完整原件走原有校验。仅生成分支给独立示例注入读取测试表的回调。"""
    root = sample_root()
    folder = ns["_mimic"](root, tables=keys)["path"].parent
    if complete(*(folder/(k+".csv.gz") for k in keys)):
        print("本机原件", *keys)
        yield root
        return

    print("测试生成", *keys)
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        folder = ns["_mimic"](base, tables=keys)["path"].parent
        folder.mkdir(parents=True)
        files = {}
        for key in keys:
            headers, rows = _table(key)
            out = StringIO(newline="")
            writer = csv.writer(out)
            writer.writerows([headers, *rows])
            data = gzip.compress(out.getvalue().encode("utf8"), mtime=0)
            files[key] = data
            (folder/(key+".csv.gz")).write_bytes(data)

        def generated(source, key, cancel):
            compressed = source.read(key+".csv.gz", cancel=cancel)
            assert compressed == files[key]
            for row in csv.DictReader(StringIO(gzip.decompress(compressed).decode("utf8"))):
                cancel.check()
                yield row

        with patch.dict(ns, {"_hospital_rows": generated}):
            yield base
