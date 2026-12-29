# -*- coding: utf-8 -*-
"""独立核对原生图表证据。缺行、重行、错图或缺少预期截图均视为未完成。"""

from hashlib import sha256
import json

from tests._chart_selection import ENTRIES, expected_views


FILES = {
    "chart_atlas_native": "atlas", "chart_atlas_hover": "hover", "chart_atlas_motion": "motion",
    "chart_atlas_recovery": "recovery", "chart_gallery_native": "gallery",
    "chart_gallery_features_native": "controls", "chart_gallery_gradients_native": "gradients",
}
MOTION = "scatter3D surface3D line3D bar3D contour3D slice3D isosurface3D volume3D network3D line rangeArea".split()
MODES = ("light", "dark")


def expected(kind):
    keys = [e.key for e in ENTRIES]
    if not keys or len(set(keys)) != len(keys):
        raise ValueError("无有效图鉴目录")
    if kind == "motion":
        if not set(MOTION) <= set(keys):
            raise ValueError("动画检查图名未同步")
        return {(key, rate) for key in MOTION for rate in (30, 60)}
    if kind == "gradients":
        from demo.chart_lab.atlas.features.registry import options
        return {(e.key, mode, i) for e in ENTRIES if "@gradient" in (fields := options(e))
                for mode in MODES for i in range(1, len(fields["@gradient"][1].choices))}
    if kind == "recovery":
        return {(key, i) for key in keys for i in range(expected_views(key))}
    if kind in ("gallery", "hover"):
        return {(key, mode, i) for key in keys for mode in MODES for i in range(expected_views(key))}
    return {(key, mode) for key in keys for mode in MODES}


def image_record(image):
    """固化写盘前的实际 RGBA。文件名相同的错图和空画布均不能充当已验证的客户区。"""
    from PySide6.QtGui import QImage
    import numpy as np

    if image.isNull() or min(image.size().toTuple()) < 4:
        raise ValueError("缺少有效截图")
    rgba = image.convertToFormat(QImage.Format_RGBA8888)
    data = np.frombuffer(rgba.constBits(), np.uint8).reshape(-1, 4)
    if not np.any(data[:, 3]) or np.all(data.view(np.uint32) == data.view(np.uint32)[0]):
        raise ValueError("截图没有可见图形")
    return dict(size=[rgba.width(), rgba.height()], rgba_sha256=sha256(rgba.constBits()).hexdigest())


def check_image(folder, name, row):
    from PySide6.QtGui import QImage

    try:
        actual = image_record(QImage(str(folder / name)))
    except ValueError as error:
        raise ValueError(f"{name} {error}") from error
    if actual["size"] != row.get("size") or actual["rgba_sha256"] != row.get("rgba_sha256"):
        raise ValueError(f"截图与实际客户区不一致 {name}")


def verify_row(kind, row, folder, numbers):
    key = row[{"controls": "key", "gallery": "key", "hover": "key", "gradients": "chart"}.get(kind, "id")]
    number = numbers[key]
    if "number" in row and row["number"] != number:
        raise ValueError(f"图表编号不符 {key}")
    if kind == "motion":
        return (key, row["target"]), (row["updates"] == row["accepted"] == len(row["elapsed"])
                                       and 1 < row["distinct"] <= row["accepted"] and row["changed"] > 4)
    if kind == "recovery":
        return (key, row["panel"]), (row["ok"] is True and row["generation"] > 0
                                      and set(row["revisions"].values()) == {2} and row["color"] > 16)
    mode = row["theme" if kind in ("atlas", "gradients") else "mode"]
    if mode not in MODES:
        raise ValueError(f"未知主题 {mode}")
    if kind == "atlas":
        check_image(folder, f"{number:03d}-{key}-{mode}.png", row)
        return (key, mode), (row["accepted"] == 2 and row["ink"] > 100 and min(row["patch"], row["frame"]) > 4
                             and len(row["views"]) == expected_views(key))
    if kind == "controls":
        return (key, mode), (len(row["pixels"]) == expected_views(key) and sum(row["pixels"]) > 5)
    if kind == "gradients":
        return (key, mode, row["gradient"]), (row["pixels"] > 500 and 0 <= row["p90"] <= 8
                                              and 0 <= row["drift99"] <= 2)
    panel = row["panel"]
    if type(panel) is not int or panel not in range(expected_views(key)):
        raise ValueError(f"{key} 视口编号无效")
    if kind == "gallery":
        # 正实增益只改变幅值，对应相角图的像素应保持稳定。
        changed = row["ink"] < 5 if (key, panel) == ("bode", 1) else row["ink"] > 4
        return (key, mode, panel), (changed and row["ink"] >= 0 and min(row["size"]) > 0)
    suffix = f"-{panel}" if panel else ""
    image = f"hover-{number:03d}-{key}-{mode}{suffix}.png"
    check_image(folder, image, row)
    return (key, mode, panel), (row["file"] == image and row["ok"] is True and row["samples"] and row["pixels"]
                                and all(p["ink"] > 0 and 0 <= p.get("error", 0) <= 8 for p in row["pixels"]))


def audit_chart(name, folder):
    kind = FILES[name]
    wanted = expected(kind)
    seen = set()
    images = set()
    numbers = {e.key: e.number for e in ENTRIES}
    with (folder / f"{kind}.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            mark, valid = verify_row(kind, row, folder, numbers)
            if not valid or mark not in wanted or mark in seen:
                raise ValueError(f"{kind} 证据失败、重复或超出范围 {mark}")
            if kind in ("atlas", "hover"):
                if row["rgba_sha256"] in images:
                    raise ValueError(f"两个不同场景复用了同一张截图 {mark}")
                images.add(row["rgba_sha256"])
            seen.add(mark)
    if not wanted or seen != wanted:
        raise ValueError(f"{kind} 缺少 {len(wanted-seen)} 项 {sorted(wanted-seen)[:3]}")
    return len(seen)
