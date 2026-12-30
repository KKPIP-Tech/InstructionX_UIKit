# -*- coding: utf-8 -*-
"""在测站切换和分块边界对照原始行，保证粗略显示和完整读取选中同一个源点。"""

from tempfile import TemporaryDirectory
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

from demo.pages.spatial_data import STAIRS, read_sequence
from demo.pages.spatial_pages import build


def station_folder(folder):
    """两个不连续的测站编号。首站跨过单页容量，末页只有三个点。"""
    root = folder / STAIRS
    (root / "leica").mkdir(parents=True)
    (root / "csv_global").mkdir()
    header = "poseId,timestamp,positions"
    table = {}
    for station, size in ((7, 65_539), (19, 5)):
        matrix = np.eye(4)
        matrix[0, 3] = station
        header += f"\n{station},{station * 2}," + ",".join(map(str, matrix.flat))
        i = np.arange(size)
        xyz = np.column_stack((900_000 + i / 8, -800_000 + i % 101, i % 13 - station))
        rows = np.column_stack((station + i / 8, xyz, i % 17, i % 23, i + 1))
        np.savetxt(root / "csv_global" / f"PointCloud{station}.csv", rows,
                   fmt="%.3f", delimiter=",", comments="",
                   header="Time_in_sec,x,y,z,Intensities,2DscanId,Points")
        table[station] = rows
    (root / "leica" / "pose_scanner_leica.csv").write_text(header, encoding="ascii")
    return root, table


class SpatialPages(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.rows = station_folder(Path(folder.name))

    def check_rows(self, blocks, station):
        rows = self.rows[station]
        offset = 0
        for block in blocks:
            end = offset + len(block.xyz)
            self.assertEqual(block.source_offset, offset)
            self.assertGreater(end, offset)
            ids = np.fromiter(map(block.source_id, range(len(block.xyz))), dtype=np.int64)
            np.testing.assert_array_equal(ids, np.arange(offset, end))
            for bad in (-1, len(block.xyz)):
                with self.assertRaises(IndexError):
                    block.source_id(bad)
            np.testing.assert_array_equal(block.world_xyz(), rows[offset:end, 1:4])
            np.testing.assert_array_equal(block.ring, rows[offset:end, 5])
            np.testing.assert_array_equal(block.time_offset_ns, np.arange(offset, end) * 125_000_000)
            np.testing.assert_array_equal(block.intensity, rows[offset:end, 4] / rows[:, 4].max())
            offset = end
        self.assertEqual(offset, len(rows))

    def check_pages(self, scene):
        self.assertEqual(scene.scans, tuple(self.rows))
        self.assertEqual(scene.count, sum(map(len, self.rows.values())))
        self.assertEqual(len(scene.index.roots), len(self.rows))
        for key, station in zip(scene.index.roots, scene.scans, strict=True):
            root = scene.read(scene.index.by_id[key])
            rows = self.rows[station]
            ids = root.source_ids
            self.assertIsNotNone(ids)
            self.assertGreater(len(ids), 0)
            self.assertTrue(np.all((ids >= 0) & (ids < len(rows))))
            self.assertEqual(len(set(ids)), len(ids))
            np.testing.assert_array_equal(root.world_xyz(), rows[ids, 1:4])
            np.testing.assert_array_equal(root.intensity, rows[ids, 4] / rows[:, 4].max())
            self.check_rows((scene.read(scene.index.by_id[k]) for k in scene.index.children[key]), station)

    def test_source_and_cached_rows(self):
        full = read_sequence(self.root, full=True)
        self.assertEqual(full.scans, tuple(self.rows))
        np.testing.assert_array_equal(full.times, [0., 24.])
        # 由源行数划分测站，避免使用生产代码生成的块名称或页数作判据。
        reader = iter(full.clouds)
        for station, rows in self.rows.items():
            group = []
            total = 0
            while total < len(rows):
                block = next(reader)
                total += len(block.xyz)
                group.append(block)
            if station == 7:
                self.assertGreater(len(group), 1, "至少跨越一次分块边界")
            self.check_rows(group, station)
        self.assertIsNone(next(reader, None))
        self.check_pages(build(self.root, cancelled=lambda: False))

    def test_resume_after_first_station(self):
        completed = []

        def progress(current, total):
            completed.append((current, total))

        with self.assertRaises(InterruptedError):
            build(self.root, cancelled=lambda: bool(completed), progress=progress)
        self.assertEqual(completed, [(1, 2)])
        cache = self.root.parent / ".spatial-cache" / self.root.stem
        self.assertTrue(any(cache.glob("*.npz")))
        self.assertFalse((cache / "index.json").exists())
        completed.clear()
        self.check_pages(build(self.root, cancelled=lambda: False, progress=progress))
        self.assertEqual(completed, [(1, 2), (2, 2)])
        completed.clear()
        self.check_pages(build(self.root, cancelled=lambda: False, progress=progress))
        self.assertEqual(completed, [])
        self.assertFalse(list(cache.glob("*.part")))


class TimelinePixels(unittest.TestCase):
    def test_repaint_edge_is_not_a_blanket_tolerance(self):
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QImage, QRegion
        from test_spatial_timeline import compare_refresh

        area = QRegion(QRect(2, 2, 5, 5))
        actual = QImage(16, 16, QImage.Format_RGBA8888)
        actual.fill(0)
        self.assertEqual(compare_refresh(actual, actual, actual, area, 1.), 0)

        def change(x, y, delta):
            image = actual.copy()
            values = np.frombuffer(image.bits(), np.uint8).reshape(16, 16, 4)
            values[y, x] = delta
            return image

        one = [1, 0, 0, 0]
        edge = change(10, 5, one)
        self.assertEqual(compare_refresh(actual, edge, actual, area, 1.5), 1)
        for reference, replay, scale in (
            (edge, edge, 1.5), (change(5, 5, one), actual, 1.5),
            (change(11, 5, one), actual, 1.5), (change(10, 5, [2, 0, 0, 0]), actual, 1.5),
            (change(10, 5, [0, 0, 0, 1]), actual, 1.5), (change(6, 5, one), actual, 1.),
        ):
            with self.subTest(dpr=scale), self.assertRaises(AssertionError):
                compare_refresh(actual, reference, replay, area, scale)


if __name__ == "__main__":
    unittest.main(verbosity=2)
