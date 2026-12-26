# -*- coding: utf-8 -*-
"""没有外部样本也验证全部压力输入的形状、随机访问、摘要和几何负载。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from hashlib import sha256
from tempfile import TemporaryDirectory
import numpy as np

from tests.perf.spatial_inputs import COUNTS, Inputs, ROWS, twin


def main():
    for case in COUNTS:
        data = Inputs(case, limit=ROWS+13)
        first, last = data.generate(0), data.generate(1)
        assert data.count == len(first)+len(last) and last.shape == (13, 59 if data.gs else 4)
        assert np.array_equal(first, Inputs(case, limit=ROWS).generate(0))
        if data.gs:
            block = data.block(1, last)
            assert block.nbytes == 236*13 and block.degree == 3
        else:
            block = data.block(1, last)
            assert block.source_id(7) == ROWS+7
        if data.paged:
            with TemporaryDirectory() as tmp:
                root, record = data.stage(tmp)
                assert not record["verified"] and record["sha256"] == sha256(first.tobytes()+last.tobytes()).hexdigest()
                assert np.array_equal(data.read(root, record["blocks"][1], 1), last)
                (root/"1.bin").write_bytes(b"bad")
                with np.testing.assert_raises(ValueError):
                    data.read(root, record["blocks"][1], 1)
    assets, entities = twin()
    counts = {m.mesh_id: len(m.faces) for m in assets}
    assert len(entities) == 112 and sum(counts[e.mesh_id] for e in entities[:12]) == 200_000
    assert all(counts[e.mesh_id] == 2000 for e in entities[12:])
    print("[通过] 全部点云和高斯输入的确定性、损坏检测、40 万三角形与 112 个实例")


if __name__ == "__main__":
    main()
