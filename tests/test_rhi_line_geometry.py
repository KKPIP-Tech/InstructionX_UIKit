# -*- coding: utf-8 -*-
"""独立验证专用折线的原始索引、像素几何与有界顶点批次。"""

from pathlib import Path
import sys
import traceback

import numpy as np
from PySide6.QtGui import QShader

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from InstructionX_UIKit.charts._line_geometry import (
    changed_segments, line_geometry, line_values, line_vertices,
)


def edge_cases() -> None:
    values = np.array([0.0, 10.0, 5.0, 6.0])
    data = line_values(values)
    values[1] = -1
    assert data[1] == 10 and not data.flags.writeable
    visible = line_geometry(data, 104, 54, 2, 1, 3)
    assert visible.indices.tolist() == [1, 2]
    assert visible.points.tolist() == [[2.0, 2.0], [102.0, 52.0]]
    for count in (0, 1, 2):
        geometry = line_geometry(line_values([1] * count), 100, 80, 2)
        vertices = line_vertices(geometry)
        assert vertices.shape == (6 if count else 0, 6)
        assert np.isfinite(vertices).all()
        if count == 1:
            assert geometry.points.tolist() == [[50.0, 40.0]]
            assert np.all(vertices[:, 4] == 0)
    for values in ([1e308, 0, -1e308], [3, 3], [-1e-316, 0]):
        assert np.isfinite(line_geometry(line_values(values), 1, 1, 3).points).all()
    for invalid in ([1, np.nan], [np.inf], [[1], [2]], [1j]):
        try:
            line_values(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("不应接受缺失、无穷、多维或复数数据")


def bounded_geometry() -> None:
    for n in (1500000, 5000000):
        values = np.sin(np.arange(n) * 0.034)
        values[1123], values[-342] = -100, 120
        geometry = line_geometry(line_values(values), 1000, 300, 2)
        assert geometry.indices[0] == 0 and geometry.indices[-1] == n - 1
        assert 1123 in geometry.indices and n - 342 in geometry.indices
        assert np.all(np.diff(geometry.indices) > 0)
        assert np.all(np.diff(geometry.points[:, 0]) > 0)
        assert geometry.points[:, 1].min() == 2 and geometry.points[:, 1].max() == 298
        vertices = line_vertices(geometry)
        assert len(vertices) == 6 * (len(geometry.indices) - 1) <= 12012
        assert vertices.flags.c_contiguous and vertices.dtype == np.float32
        assert vertices.nbytes == len(vertices) * 24
        assert np.isfinite(vertices).all() and np.all(vertices[:, 5] == 1)


def segment_updates() -> None:
    rng = np.random.default_rng(953)
    prior = None
    for n in (0, 1, 2, 3, 450, 1024, 2400, 20000, 214, 3, 1, 0):
        data = rng.integers(-5, 5, n).astype(float)
        for count in (0, 1, 5, 80, 300):
            if n:
                data[rng.integers(n, size=count)] = rng.integers(-5, 5, count)
            current = line_geometry(data, 1024, 460, 2)
            expected = line_vertices(current)
            actual = np.zeros_like(expected)
            if prior is not None:
                old = line_vertices(prior)
                shared = min(len(actual), len(old))
                actual[:shared] = old[:shared]
            ranges = changed_segments(current, prior)
            assert len(ranges) <= 32
            for start, stop in ranges:
                actual[start*6:stop*6] = line_vertices(current, start, stop)
            assert np.array_equal(actual, expected)
            prior = current


def shaders() -> None:
    directory = Path(__file__).resolve().parents[1] / "InstructionX_UIKit/charts/shaders"
    for name, stage in (("vert", QShader.Stage.VertexStage), ("frag", QShader.Stage.FragmentStage)):
        shader = QShader.fromSerialized((directory / f"line.{name}.qsb").read_bytes())
        assert shader.isValid() and shader.stage() == stage
        formats = {key.source().name for key in shader.availableShaders()}
        assert {"SpirvShader", "HlslShader", "MslShader", "GlslShader"} <= formats


def main() -> int:
    failures = []
    for label, callback in (("离线着色器阶段和跨后端格式", shaders),
                            ("变化范围分批重建与完整顶点序列等价", segment_updates),
                            ("可见区间、所有权和边界输入", edge_cases),
                            ("百万点索引、极值与有界三角形批次", bounded_geometry)):
        try:
            callback()
        except Exception:
            traceback.print_exc()
            failures.append(label)
            print(f"[失败] {label}")
        else:
            print(f"[通过] {label}")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
