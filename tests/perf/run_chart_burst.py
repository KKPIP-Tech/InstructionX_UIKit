# -*- coding: utf-8 -*-
"""在滑动视窗中重放四路递增样本。短时五倍速、积压和补发单列，不作为额定帧率。"""

from datetime import datetime
from pathlib import Path
import sys
from threading import Event, Thread
from time import perf_counter_ns as now, sleep

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, QTimer, Qt
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.run_chart_history import BATCH, CAPACITY, setup, source, verify
from tests.perf.medical_display import NS, save


def schedule():
    """源时钟绝对时刻，100 Hz 一秒、200 Hz 一秒、500 Hz 200 ms、100 Hz 一秒。"""
    offset = 0
    for rate, count in [(100,100),(200,200),(500,100),(100,100)]:
        for _ in range(count):
            yield offset,rate
            offset += NS//rate


def replay(app, folder, *, native, capacity):
    clock = list(schedule())
    values = source(len(clock))
    w, original = setup(values)
    for channel in original:
        channel.close()
    feeds = [w.data_channel(i,mode="append",capacity=CAPACITY,first_sequence=1,
                            max_bytes=2**20,max_batches=capacity) for i in range(4)]
    samples, motion, posted, faults = [], [], [], []
    observed = [[] for q in feeds]
    for index,q in enumerate(feeds):
        q.resync_requested.connect(lambda status,i=index:faults.append((i,status)))
        q.applied.connect(lambda status,i=index:observed[i].append(
            [now(),status["visible_sequence"],status["pending"],status["retired_rows"]]))
    done = Event()
    halt = Event()
    position = [1]*4
    high = [0]*4

    def offer(latest):
        for i,channel in enumerate(feeds):
            while position[i]<=latest and not halt.is_set():
                seq = position[i]
                start = CAPACITY+(seq-1)*BATCH
                stamp = origin+clock[seq-1][0]
                arrival = now()
                ok = channel.post(values[i,start:start+BATCH],sequence=seq,timestamp_ns=stamp)
                queued = channel.status()["pending"]
                posted.append((i,seq,ok,arrival,now(),queued))
                high[i] = max(high[i],queued)
                if not ok:
                    break
                position[i] += 1

    def produce():
        try:
            for n,(at,rate) in enumerate(clock,1):
                if halt.wait(max(0.,(origin+at-now())/NS)):
                    return
                samples.append([n,origin+at,rate,now()])
                offer(n)
            while min(position)<=len(clock) and not halt.is_set():
                sleep(.005)
                offer(len(clock))
        except Exception as exc:
            faults.append(str(exc))
        finally:
            done.set()

    def step():
        t = now()
        left = int((t-origin)*6000/NS)%7000
        if not w.set_view_range(left,left+11000):
            faults.append("无效的视窗范围")
        motion.append((t,left,now()))
        if done.is_set() and all(q.status()["visible_sequence"]==len(clock) for q in feeds):
            loop.quit()

    if native:
        from tests.perf.medical_capture import expose, screen4k
        expose(w,screen4k(app))
        QTest.qWait(240)
    else:
        w.on_ui_activated()
    loop = QEventLoop()
    timer = QTimer(loop)
    timer.setTimerType(Qt.PreciseTimer)
    timer.timeout.connect(step)
    stop = QTimer(loop)
    stop.setSingleShot(True)
    stop.timeout.connect(loop.quit)
    stop.start(15000)
    worker = Thread(target=produce, name="chart-burst")
    origin = now()
    timer.start(16)
    worker.start()
    try:
        loop.exec()
    finally:
        halt.set()
        worker.join(timeout=2)
        timer.stop()
        stop.stop()
    report = dict(origin=origin,elapsed_ns=now()-origin,max_batches=capacity,
                  samples=len(samples),attempts=len(posted),moves=len(motion),peak_queued=high,
                  faults=faults,channels=[q.status() for q in feeds],last_sent=[n-1 for n in position])
    try:
        if folder:
            folder.mkdir()
            save(folder/"stream.json",dict(source=samples,motion=motion,offers=posted,applied=observed))
            save(folder/"status.json",report)
        assert not worker.is_alive() and not faults and len(samples)==len(clock)
        assert len(motion)>1 and len({entry[1] for entry in motion})>1
        assert any(2*NS<=t-origin<2_200_000_000 for t,_,_ in motion)
        for lane,status in enumerate(report["channels"]):
            assert high[lane]<=capacity
            a = [row[1] for row in posted if row[0]==lane and row[2]]
            assert a == list(range(1,len(clock)+1))
            assert status["accepted"]==status["dequeued"]==status["visible_sequence"]==len(clock)
            assert status.get("rejected",0)==status.get("overBudget",0)==sum(
                row[0]==lane and not row[2] for row in posted)
            assert not any(status.get(k) for k in ("pending","discarded","missing","resync","merged"))
            assert status["retired_rows"]==BATCH*len(clock)
            applied = observed[lane]
            assert len(applied)==status["commits"]
            assert all(a[1]<b[1] for a,b in zip(applied,applied[1:]))
            assert all(entry[3]==entry[1]*BATCH for entry in applied)
        assert w.set_view_range(0,CAPACITY-1)
        report["values"] = verify(w,values,len(clock)*BATCH)
        if folder:
            save(folder/"report.json",report)
        return report
    finally:
        for q in feeds:
            q.close()
        w.close()
        w.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()


def main():
    from tests.perf.medical_capture import identity
    from tests.perf.qt_window_check import checked_callbacks
    info = identity()
    folder = ROOT/"temp/performance"/info["source_sha"]/"chart-burst"/datetime.now().strftime("%y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    save(folder/"environment.json",info)
    print(folder.relative_to(ROOT),flush=True)
    for capacity in (32,2):
        with checked_callbacks():
            r = replay(app,folder/str(capacity),native=True,capacity=capacity)
            print("队列容量",capacity,"原始批数",4*r["samples"],"发送次数",r["attempts"],
                  "峰值",r["peak_queued"],"滑动次数",r["moves"],"最终逐行核对一致",flush=True)


if __name__=="__main__":
    main()
