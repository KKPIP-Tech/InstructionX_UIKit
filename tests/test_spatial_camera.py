# -*- coding: utf-8 -*-
"""对照独立导出的原型操作序列，检查转台、投影、缩放和适配。"""

import json
import math
from pathlib import Path

import numpy as np
from spatial_camera_adapter import Camera


def main():
    vectors = json.loads(Path(__file__).with_name("spatial_vectors.json").read_text(encoding="utf-8"))
    count = 0
    for case in vectors["cases"]:
        w, h = case["viewport"]
        cam = Camera(w, h).follow_xy(*case["robot_xy"])
        for step, expected in zip(case["ops"], case["expected"], strict=True):
            op, *args = step
            fn = {"orbit": cam.orbit, "view": cam.view, "pin": cam.with_pin,
                  "pan": cam.pan, "zoom_at": cam.zoom_at, "drag_zoom": cam.drag_zoom}[op]
            cam = fn(*args)
            results = {k: getattr(cam, k) for k in ("basis", "target", "center", "zoom", "scale", "pin", "camera")}
            results.update(projected=[cam.project(p) for p in vectors["probes"]],
                           ground=cam.ground(w*.36, h*.69))
            for key, val in results.items():
                if val is None or expected[key] is None:
                    assert val is expected[key], (case["name"], key)
                else:
                    np.testing.assert_allclose(val, expected[key], atol=1e-7, rtol=0,
                                               err_msg=f"{case['name']} {op} {key}")
            count += 1
    assert (len(vectors["cases"]), count, count*len(vectors["probes"])) == (14, 36, 180)
    c = Camera(900, 600)
    pivot = 3., -2., 5.
    p = c.project(pivot)
    assert math.dist(c.with_pin(pivot).orbit(47, 1000).project(pivot), p) < 1e-9
    assert math.dist(c.wheel(-100, *p).project(pivot), p) < 1e-9
    assert c.wheel(-100, *p, reverse=True).zoom < c.zoom
    c = c.fitted((1e9, 0, 0), (1e9+100, 10, 2))
    for point in [(1e9, 0, 0), (1e9+100, 10, 2)]:
        x, y = c.project(point)
        assert 0 <= x <= c.width and 0 <= y <= c.height
        assert math.dist(c.ground(x, y, point[2]), point) < 1e-6
    for args in [dict(width=0), dict(zoom=float("nan")), dict(pin=(1, 2)),
                 dict(basis=((1, 0, 0), (1, 0, 0), (0, 0, 1)))]:
        try:
            Camera(**({"width": 400, "height": 200} | args))
        except ValueError:
            continue
        raise AssertionError(args)
    print("[通过] 14 组转台操作、36 个状态、180 次投影及大坐标适配")


if __name__ == "__main__":
    main()
