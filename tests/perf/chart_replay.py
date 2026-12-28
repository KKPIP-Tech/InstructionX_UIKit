# -*- coding: utf-8 -*-
"""跨线程的绝对时间回放。源时钟持续到达，消费过慢时只合并独立快照。"""

from threading import Lock, Thread
from time import perf_counter_ns as now, sleep

from PySide6.QtCore import QObject, Qt, Signal

from tests.perf.medical_display import NS


class Replay(QObject):
    """按预先冻结的绝对时刻到达。迟到的批次逐条记录，增量合批交给具体负载。"""

    wake = Signal()
    rates = {"data16":62.5,"data90":90.,"source":5.,"view":90.,"both":90.}

    def __init__(self, scene, profile):
        super().__init__(scene.window)
        self.scene = scene
        self.profile = profile
        self.rate = self.rates[profile]
        self.pending = None
        self.running = False
        self.thread = None
        self.lock = Lock()
        self.wake.connect(self.consume,Qt.QueuedConnection)

    def start(self,origin,start,stop):
        self.start_ns,self.stop_ns = start,stop
        self.running = True
        self.thread = Thread(target=self.produce,args=(origin,),name="chart-replay",daemon=True)
        self.thread.start()

    def produce(self,origin):
        sequence = 1
        while self.running:
            due = origin+round(NS*sequence/self.rate)
            sleep(max(0.,(due-now())/NS))
            with self.lock:
                if not self.running:
                    return
                sample = dict(data=sequence,sample=due,received=now(),merged=False)
                self.scene.samples.append(sample)
                notify = self.pending is None
                if not notify:
                    self.pending["merged"] = True
                self.pending = sample
            if notify:
                self.wake.emit()
            sequence += 1

    def consume(self):
        with self.lock:
            sample,self.pending = self.pending,None
        if sample is None or not self.running:
            return
        sample["dequeued"] = now()
        self.scene.consume(sample)
        sample["end"] = now()

    def stop(self):
        with self.lock:
            self.running = False
        if self.thread is not None:
            self.thread.join(timeout=2.)
            if self.thread.is_alive():
                raise RuntimeError("时间回放线程尚未停止")
        samples = [s for s in self.scene.samples if self.start_ns<=s["sample"]<self.stop_ns]
        self.scene.settings.update(expected_hz=self.rate, nominal=len(samples),
                                   merged=sum(s["merged"] for s in samples),
                                   dequeued=sum("dequeued" in s for s in samples),
                                   completed=sum("end" in s for s in samples),
                                   received=sum(self.start_ns<=s["received"]<self.stop_ns
                                                for s in self.scene.samples))
        if abs(len(samples)-self.rate*(self.stop_ns-self.start_ns)/NS)>1:
            self.scene.faults.append("回放样本数与绝对时间不符")
        if self.profile=="source" and self.scene.settings["merged"]:
            self.scene.faults.append("低频真实节奏发生合批")


class ReplayScene:
    """按显示的数据和视角分别编号。"""

    def setup(self,profile):
        self.timer = Replay(self,profile)
        self.samples,self.faults = [],[]
        self.fields = {"view":("view",),"both":("data","view")}.get(profile,("data",))
        self.settings.update(profile=profile)

    def high_rate(self,field):
        return field=="view" or self.timer.profile!="source"

    def launch(self,origin,start,stop):
        self.timer.start(origin,start,stop)

    def conclude(self):
        self.timer.stop()

    def after_data(self, number):
        """数据已应用且探针已记下版本。其他控件可能在调用栈内触发重绘。"""

    def consume(self,sample):
        number = sample["data"]
        if "data" in self.fields:
            self.write(number,sample["sample"])
            for probe in self.probes.values():
                probe.mark_data(number,sample["sample"],sample["received"])
            self.after_data(number)
        if "view" in self.fields:
            sample["input"] = now()
            self.move(number)
            for probe in self.probes.values():
                probe.mark_view(number,sample["input"])
