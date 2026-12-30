# -*- coding: utf-8 -*-
"""四路采样期间定格 5 秒，比较全量答案并用系统呈现事件核对恢复第一帧。"""

from array import array
from datetime import datetime
from pathlib import Path
import sys
from threading import Thread
from time import perf_counter_ns as now, sleep

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))

import numpy as np
from PySide6.QtTest import QTest
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.theme import ThemeManager


CAPACITY, BATCH = 20_000, 500


def source(steps=500):
    """四路不同频率的原始序列，每路 500 点一批。最后 2 万点包含跨批尖峰和缺测。"""
    ticks = np.arange(CAPACITY + steps * BATCH)
    values = np.array([i*3 + np.sin(ticks*(.04 + i*.003)) for i in range(4)])
    for i, row in enumerate(values):
        row[1999+i::20000] = i*3 + 1.28
        row[14500+i::20000] = np.nan
        row[499::5000] = i*3 + 1.22
        row[500::5000] = i*3 - 1.27
    values.setflags(write=False)
    return values


def setup(values):
    w = ChartWidget()
    w.resize(840, 510)
    w.set_option(dict(animation=False,brush={}, xAxis=dict(type="value",min=0,max=CAPACITY-1),
                      yAxis=dict(min=-1.5,max=10.5),series=[
        dict(name=f"通道{i}",type="line",showSymbol=False,data=row[:CAPACITY])
        for i,row in enumerate(values)]))
    w._layout_all()
    if not w.set_brush_range((1998,2003)):
        raise AssertionError("选区初始化失败")
    feeds = [w.data_channel(i,mode="append",capacity=CAPACITY,first_sequence=1,
                            max_bytes=2**20,max_batches=32) for i in range(4)]
    return w, feeds


def verify(w, values, offset):
    """从原序列直接截取，独立计算极值、缺口和选区。"""
    from InstructionX_UIKit.charts.interact import BrushComponent
    w._layout_all()
    data = w.export_data()["series"]
    brush = next(c for c in w.components if isinstance(c,BrushComponent))
    assert brush._domain == ((1998,2003),None)
    report = []
    for i, (s, r) in enumerate(zip(data,w.series_renderers,strict=True)):
        row = values[i,offset:offset+CAPACITY]
        np.testing.assert_equal(row,s["data"])
        assert s["sourceOffset"] == offset
        maximum = int(np.nanargmax(row))
        minimum = int(np.nanargmin(row))
        gaps = np.flatnonzero(~np.isfinite(row))
        assert all(r.value_at_index(int(j)) is None for j in gaps)
        assert maximum in r._data_indices and minimum in r._data_indices
        spike = w.primary_coord().map_point(maximum, float(row[maximum]))
        picked = w.item_at(spike)
        assert picked and picked["sourceIndex"] == offset+maximum and picked["seriesIndex"] == i
        assert picked["rawValue"] == row[maximum]
        report.append(dict(lane=i,offset=offset,revision=s["revision"],
                           minimum=[offset+minimum,float(row[minimum])],
                           maximum=[offset+maximum,float(row[maximum])],
                           gaps=(gaps+offset).tolist(),hit=int(picked["sourceIndex"]),
                           selected=brush._domain))
    return report


def post(feeds, values, seq, stamp):
    pos = CAPACITY + (seq-1)*BATCH
    for q,row in zip(feeds,values,strict=True):
        if not q.post(row[pos:pos+BATCH],sequence=seq,timestamp_ns=stamp):
            raise AssertionError((seq,q.status()))


def main():
    from PySide6.QtCore import QEventLoop, QObject, Qt, QTimer, Signal
    from tests.perf.chart_capture import ChartRecorder
    from tests.perf.chart_probes import ChartProbe
    from tests.perf.medical_capture import expose, identity, screen4k
    from tests.perf.medical_display import match, save
    from tests.perf.media_capture import session_count, lost_events
    from tests.perf.presentmon_service import trace
    from tests.perf.qt_window_check import checked_callbacks

    app = ChartRecorder([])
    ThemeManager.instance().apply(app)
    info = identity()
    path = (ROOT/"temp/performance"/info["source_sha"]/"chart-history"/
            datetime.now().strftime("%y%m%d-%H%M%S-%f"))
    path.mkdir(parents=True)
    print(path.relative_to(ROOT),flush=True)
    values = source()
    w, feeds = setup(values)
    arrivals, results = [], dict(info)
    class Acquisition(QObject):
        finished = Signal()

    done = Acquisition(w)
    faults = []
    def acquire():
        try:
            produce()
        except Exception as error:
            faults.append(str(error))
        finally:
            done.finished.emit()

    def produce():
        for seq in range(1,501):
            due = start + seq*10_000_000
            sleep(max(0.,(due-now())/1e9))
            begin = now()
            post(feeds,values,seq,due)
            arrivals.append((seq,due,begin,now()))

    with checked_callbacks():
        expose(w,screen4k(app))
        QTest.qWait(220)
        results["initial"] = verify(w,values,0)
        w.grab().save(str(path/"frozen.png"))
        app.slow, app.tasks, app.errors = [], array("Q"), []
        app.window, app.scene = w, None
        probe = ChartProbe(app,"history",w)
        try:
            results["device"] = probe.info
            before = session_count()
            with trace() as query:
                # 在定格前启动跟踪，建立交换链历史，正式测量区间内不补刷。
                for _ in range(7):
                    w.update()
                    w._viewport.update()
                    QTest.qWait(70)
                for q in feeds:
                    q.set_paused(True)
                # QTest.qWait 短循环会争用 Python 执行权，使用与宿主相同的事件循环。
                loop = QEventLoop()
                deadline = QTimer(loop)
                deadline.setSingleShot(True)
                deadline.timeout.connect(loop.quit)
                done.finished.connect(loop.quit,Qt.QueuedConnection)
                worker = Thread(target=acquire,name="four-channel-producer",daemon=True)
                deadline.start(9000)
                start = now()
                worker.start()
                loop.exec()
                deadline.stop()
                worker.join(timeout=1.)
                app.processEvents()
                save(path/"source.json",arrivals)
                results.update(producer_faults=faults,batches=len(arrivals),
                               lateness_ms=max(((r[2]-r[1])/1e6 for r in arrivals),default=None),
                               post_ms=max(((r[3]-r[2])/1e6 for r in arrivals),default=None))
                save(path/"acquisition.json",dict(results,channels=[q.status() for q in feeds]))
                assert not faults and len(arrivals)==500, faults
                results.update(elapsed_ns=now()-start, frozen=verify(w,values,0),
                               sampled=[q.status() for q in feeds])
                assert results["initial"]==results["frozen"]
                assert all(s["history_expired"] and s["pending_retired_rows"]==250000
                           and s["commits"]==s["pending"]==s.get("rejected",0)==0 for s in results["sampled"])
                rows = []
                app.rows = rows
                resume = now()
                for q in feeds:
                    q.set_paused(False)
                applied = now()
                probe.mark_data(500,arrivals[-1][1],arrivals[-1][2])
                QTest.qWait(560)
                stop = now()
                app.rows = None
                query.finish(w,stop)
                events, issues = match(rows,list(query.frames()),query.frequency,resume,stop,path/"display.csv")
            issues += app.errors
            loss = lost_events(before,session_count(),dict(qpc_hz=query.frequency,start_ns=resume,stop_ns=stop))
            if loss != 0:
                issues.append(f"系统记录丢失 {loss}")
            shown = [(t,row) for t,i in events if (row:=rows[i]["targets"].get("history"))]
            save(path/"updates.json",rows)
            save(path/"events.json",dict(events=events,issues=issues,resume=resume,stop=stop,loss=loss))
            assert shown and all(r["data"]==500 and not r["stale"] and
                                 r["revisions"]==[(i,500) for i in range(4)] for _,r in shown)
            results.update(resumed=verify(w,values,250000),resume_ns=resume,applied_ns=applied,
                           first_visible_ns=shown[0][0],resume_to_display_ms=(shown[0][0]-resume)/1e6,
                           issues=issues,events=events,final=[q.status() for q in feeds])
            assert all(s["commits"]==1 and s["retired_rows"]==250000 for s in results["final"])
            w.grab().save(str(path/"latest.png"))
            save(path/"report.json",results)
            print("恢复实显",results["resume_to_display_ms"],"ms",issues)
            assert not issues
        finally:
            app.rows = None
            probe.close()
            w.close()


if __name__=="__main__":
    main()
