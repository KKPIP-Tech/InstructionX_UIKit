# -*- coding: utf-8 -*-
"""固定规模的关系快照、层级移动及平面分区。用采样时间构造改动，不据此推算帧率。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.theme import ThemeManager

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)

# 16 ms 连续修订，跨过第 1 秒，改用 200 ms 数据并再跨过一次拓扑变更。
TIMES = (960, 976, 992, 1008, 1208, 1408, 1608, 1808, 2008)


def weights(n, t):
    return {(t + 17 * i) % n: 1 + t * 32 + i for i in range(32)}


class Scale(unittest.TestCase):
    def view(self, series, **opt):
        w = ChartWidget()
        self.addCleanup(delete, w)
        w.resize(1344, 872)
        w.set_option(dict(animation=False, series=[dict(series, name="T")], **opt))
        w._layout_all()
        return w

    def patch(self, w, seq, patch):
        self.assertTrue(w.patch_series_data("T", patch, base_revision=seq - 1, revision=seq))
        self.assertFalse(w.patch_series_data("T", patch, base_revision=seq - 1, revision=seq + 1))
        w._layout_all()
        row, = w.export_data()["series"]
        self.assertEqual(row["revision"], seq)
        return row["data"]

    def test_network(self):
        nodes = [dict(id=i, name=str(i), position=[(i % 40) / 39, (i // 40) / 24]) for i in range(1000)]
        links = [dict(id=i, source=i % 1000, target=(i + 1 + 40 * (i // 1000)) % 1000, value=i + 1)
                 for i in range(2000)]
        w = self.view(dict(type="graph", chartMode="network", layout="fixed", relationFrame=True,
                           label=dict(show=False), data=dict(nodes=nodes, links=links)))
        r, = w.series_renderers
        r.activate_item(next(info for _, info in r._hits if info.get("edgeId") == 0))
        expected = {v["id"]: dict(v) for v in links}
        prev = 0
        for seq, ms in enumerate(TIMES, 1):
            edits = {i: dict(value=v) for i, v in weights(2000, ms).items()}
            self.assertEqual(len(edits), 32)
            if ms // 1000 != prev:
                prev = ms // 1000
                edits.setdefault(0, {})["target"] = 100 + prev
            for i, update in edits.items():
                expected[i].update(update)
            current = self.patch(w, seq, dict(links=edits))
            self.assertEqual(current["links"], list(expected.values()))
            hit, = [info for _, info in r._hits if info.get("edgeId") == 0]
            self.assertTrue(hit["selected"])
            self.assertEqual((hit["source"], hit["target"], hit["weight"]),
                             (0, expected[0]["target"], expected[0]["value"]))
            incoming = [0] * 1000
            outgoing = [0] * 1000
            for row in expected.values():
                outgoing[row["source"]] += row["value"]
                incoming[row["target"]] += row["value"]
            self.assertEqual(r.income, incoming)
            self.assertEqual(r.outcome, outgoing)
        with self.assertRaises(ValueError):
            w.patch_series_data("T", dict(links={0: dict(target=1000)}), base_revision=seq, revision=seq+1)
        self.assertEqual(w.export_data()["series"][0]["data"], current)

    def test_branches(self):
        # 二十个父级与九百八十个子级，移动的叶子在新父级下仍有唯一标识。
        roots = [dict(id=i, children=[dict(id=j, value=j + 1) for j in range(i * 49, i * 49 + 49)])
                 for i in range(20)]
        w = self.view(dict(type="treemap", chartMode="branches", selectedPath=[0, 0],
                           label=dict(show=False), data=roots))
        r, = w.series_renderers
        parents = {i: i // 49 for i in range(980)}
        values = {i: i + 1 for i in parents}
        prev = 0
        for seq, ms in enumerate(TIMES, 1):
            edits = weights(980, ms)
            self.assertEqual(len(edits), 32)
            values.update(edits)
            changes = [dict(path=[parents[i], i], set=dict(value=v)) for i, v in edits.items()]
            if ms // 1000 != prev:
                prev = ms // 1000
                changes += [dict(path=[parents[979], 979], remove=True),
                            dict(path=[prev], append=dict(id=979, value=values[979]))]
                parents[979] = prev
            data = self.patch(w, seq, dict(paths=changes))
            self.assertEqual(len(r.nodes), 1000)
            self.assertEqual(r.active, (0, 0))
            self.assertEqual({c["id"]: p["id"] for p in data for c in p["children"]}, parents)
            totals = [0] * 20
            for i, v in values.items():
                totals[parents[i]] += v
            self.assertEqual([r.nodes[(j,)]["value"] for j in range(20)], totals)
            self.assertEqual(r.nodes[(parents[979], 979)]["value"], values[979])

    def test_regions(self):
        regions = {}
        for i in range(256):
            x, y = i % 16, i // 16
            regions[str(i)] = [[x, y], [x + 1, y], [x + 1, y + 1], [x, y + 1]]
        initial = [dict(id=i, name=str(i), value=i) for i in reversed(range(256))]
        w = self.view(dict(type="map", data=initial), geo=dict(regions=regions))
        r, = w.series_renderers
        expected = dict(enumerate(range(256)))
        for seq, ms in enumerate(TIMES, 1):
            edits = weights(256, ms)
            self.assertEqual(len(edits), 32)
            expected.update(edits)
            data = self.patch(w, seq, dict(items={i: dict(value=v) for i, v in edits.items()}))
            self.assertEqual({v["id"]: v["value"] for v in data}, expected)
            self.assertEqual(len(r._polys), 256)
            for key, shape in r._polys:
                if int(key) in edits:
                    hit = w.item_at(shape.boundingRect().center())
                    self.assertEqual((hit["name"], hit["value"]), (key, edits[int(key)]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
