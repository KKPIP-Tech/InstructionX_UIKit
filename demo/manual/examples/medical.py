# -*- coding: utf-8 -*-
"""医疗分类的外部来源与可选的本地预览。按需核验发布方原始文件。"""


def medical_sources(parent=None, *, root=None):
    """用 EcgView 预览本地十二导联心电，切换节律条并对照不同时间段。

    将配套文件放入指定目录后点击「重新读取」。运行独立脚本时，默认从当前工作目录查找。
    滚轮缩放，拖动平移。图表较高时用 Ctrl+滚轮缩放。切换预设后可用「自定义」返回上次查看的区间。

    示例仅核验指定的头文件和信号文件，不自动下载或上传数据。实际应用由开发者提供输入。
    """
    from pathlib import Path
    from PySide6.QtCore import Qt, QUrl
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QVBoxLayout, QWidget
    from InstructionX_UIKit.medical import EcgView
    from InstructionX_UIKit.components import Button, ComboBox, SegmentedControl
    from InstructionX_UIKit.theme import T, set_font, set_property

    url = "https://physionet.org/content/ptb-xl/1.0.3/records500/00000/#files"
    directory = "data/medical/ptb-xl/1.0.3/"

    class Preview(QWidget):
        """用 Preview(parent, root=项目根目录) 嵌入，独立运行时使用当前工作目录。"""

        def __init__(self, parent=None, *, root=None):
            super().__init__(parent)
            self.root = Path.cwd() if root is None else Path(root)
            self.setWindowTitle("WFDB 十二导联心电数据")
            self.body = QVBoxLayout(self)
            self.body.setSpacing(T("layout.gutter"))
            if parent is not None:
                self.body.setContentsMargins(0, 0, 0, 0)

            header = self.row()
            title = QLabel("本地心电预览", self)
            set_font(title, "title.lg", "semibold")
            header.addWidget(title)
            header.addStretch()
            reload_button = Button("重新读取", parent=self)
            reload_button.clicked.connect(self.refresh)
            header.addWidget(reload_button)
            self.line("十二导联心电图  ·  500 Hz  ·  每条 10 秒  ·  WFDB", "lg", "medium", "primary")

            selectors = self.row()
            self.lead = ComboBox(parent=self)
            self.lead.setAccessibleName("预览导联")
            self.lead.setMinimumWidth(T("space.16") * 2)
            self.period = SegmentedControl(["全程 10 秒", "前 5 秒", "后 5 秒"], parent=self)
            self.period.setAccessibleName("预览时间段")
            self.ranges = [(0, 10_000_000_000), (0, 5_000_000_000), (5_000_000_000, 10_000_000_000)]
            self.setting_period = False
            selectors.addWidget(self.lead)
            selectors.addWidget(self.period)
            selectors.addStretch()
            self.lead.currentIndexChanged.connect(self.change_lead)
            self.period.currentChanged.connect(self.plot)
            self.chart = None
            self.signal = None
            self.state = self.line("")
            self.line("从 Files 下载 00001_hr.hea 和 00001_hr.dat，保留文件名。", "lg", role="primary")
            self.line("本地目录  ·  " + directory)

            actions = self.row()
            browse = Button("打开下载目录", variant="primary", size="lg", parent=self)
            copy = Button("复制链接", size="lg", parent=self)
            actions.addWidget(browse)
            actions.addWidget(copy)
            actions.addStretch()
            self.status = self.line("数据由发布方提供，仓库和发行包不附带医疗数据。")
            browse.clicked.connect(self.open_directory)
            copy.clicked.connect(self.copy_link)
            self.refresh()
            if parent is None:
                self.body.addStretch()
                self.resize(924, self.body.heightForWidth(924))

        def row(self):
            row = QHBoxLayout()
            row.setSpacing(T("layout.inline.gap"))
            self.body.addLayout(row)
            return row

        def line(self, text, scale="md", weight="regular", role="secondary"):
            label = QLabel(text, self)
            label.setTextFormat(Qt.PlainText)
            label.setWordWrap(True)
            label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            set_font(label, scale, weight)
            set_property(label, "role", role)
            self.body.addWidget(label)
            return label

        def open_directory(self):
            if QDesktopServices.openUrl(QUrl(url)):
                self.status.setText("已请求系统浏览器打开下载目录。")
            else:
                self.status.setText("无法打开浏览器，请复制链接后手动访问。")

        def copy_link(self):
            QApplication.clipboard().setText(url)
            self.status.setText("已复制下载目录链接。")

        def refresh(self):
            self.signal = None
            try:
                record = _local_record(self.root)
                names = [c.key for c in record.channels]
            except FileNotFoundError:
                message = "未找到完整的本地记录。请按下方说明下载两个文件，再点击「重新读取」。"
            except OSError:
                message = "无法读取本地文件，请检查目录和访问权限。"
            except ValueError:
                message = "文件校验失败。请从下载目录重新获取配套的两个原始文件。"
            else:
                if self.chart is None:
                    self.chart = EcgView(self)
                    self.chart.set_paper_controls(speeds=(12.5, 25, 50), gains=(2.5, 5, 10, 20), pulse=(1, 200))
                    self.chart.set_source_label("心电 WFDB")
                    self.chart.visible_range_changed.connect(self.sync_period)
                    self.chart.setMinimumHeight(T("space.16") * 7)
                    self.body.insertWidget(self.body.indexOf(self.state), self.chart)
                if not self.lead.count():
                    self.lead.addItems(["导联 " + name for name in names])
                    self.lead.setCurrentIndex(names.index("II"))
                self.chart.set_document(record)
                self.signal = record
                message = "本地记录 00001_hr  ·  文件校验通过  ·  仅供开发预览"
                self.plot()
                self.change_lead()
            if self.signal is None and self.chart is not None:
                self.body.removeWidget(self.chart)
                self.chart.hide()
                self.chart.deleteLater()
                self.chart = None
            self.lead.setVisible(self.signal is not None)
            self.period.setVisible(self.signal is not None)
            self.state.setText(message)

        def change_lead(self):
            if self.signal is not None and self.lead.currentIndex() >= 0:
                self.chart.set_rhythm(self.signal.channels[self.lead.currentIndex()].key)
                self.describe()

        def plot(self):
            if self.signal is None:
                return
            start, end = self.ranges[self.period.current()]
            # 先改时长、再定位。中间产生的临时时窗不应覆盖用户保存的区间。
            self.setting_period = True
            try:
                self.chart.set_window((end-start) / 1e9)
                self.chart.seek(start)
            finally:
                self.setting_period = False
            self.describe()

        def sync_period(self, event):
            if self.signal is None or self.setting_period:
                return
            span = event["span"]
            if span not in self.ranges:
                if len(self.ranges) == 3:
                    self.period.add_item("自定义")
                self.ranges[3:] = [span]
            self.period.set_current(self.ranges.index(span), animate=False, emit=False)
            self.describe()

        def describe(self):
            start, end = self.chart.visible_range
            self.chart.setAccessibleName(
                f"十二导联心电，节律{self.lead.currentText()}，{start/1e9:g} 至 {end/1e9:g} 秒，单位毫伏")

    return Preview(parent, root=root)


def _local_record(root=None):
    """仅允许通过摘要核验的完整文件对，不拆分或分发原始记录。"""
    from hashlib import sha256
    from pathlib import Path
    from InstructionX_UIKit.medical import SourceSet, SourceToken, read_wfdb

    base = (Path.cwd() if root is None else Path(root)).resolve()
    directory = base / "data/medical/ptb-xl/1.0.3"

    def read(suffix, size, digest):
        path = directory / ("00001_hr." + suffix)
        if not path.is_file() or path.resolve() != path:
            raise FileNotFoundError(path.name)
        with path.open("rb") as stream:
            data = stream.read(size+1)
        if len(data) != size or sha256(data).hexdigest() != digest:
            raise ValueError("请核对数据版本与完整性")
        return data

    header = read("hea", 605, "c0ca9920530399329471389871e18828fb22f9eeea60932dccf077f33750c788")
    data = read("dat", 120000, "0797d0a8c43d5cc05bb0a73026a0f6d9f358b459849674ebd38abd9120241bcf")
    source = SourceSet({"00001_hr.hea": header, "00001_hr.dat": data}, primary="00001_hr.hea")
    return read_wfdb(source, SourceToken("ptb-xl", 1)).blocks[0]


def medical_waveform(parent=None, *, root=None):
    """查看多通道波形，按各自采样率对齐同一个时间窗。

    拖动底部选区回看，滚轮调时间窗，空格播放或冻结。点击扫线可观察回绕位置。

    脑电 EDF+ 按原速回放。选择心电 WFDB 可对照通道，在通道和事件列表中跳转。持续输入时请按来源代次调用 bind_source 和 push_block。
    """
    return _wave_sources(parent, root, measure=False)


def medical_ecg(parent=None, *, root=None):
    """以心电纸显示十二导联，核对标定脉冲、分栏时间与整行节律条。

    选择表头布局、走速与增益，点击底栏切换时间排列。上下键滚动长布局，点波形查看原始点。

    标签不决定采样列。示例仅回放已校验文件，监看模式按本地时钟分块发送。纸格不代表屏幕物理尺寸。
    """
    from time import monotonic_ns
    from PySide6.QtCore import QTimer, Qt
    from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel
    from InstructionX_UIKit.components import SegmentedControl
    from InstructionX_UIKit.medical import EcgView, SignalBlock, SourceToken
    from InstructionX_UIKit.theme import T, set_font, set_property

    class Example(QWidget):
        """宿主负责文件回放。流演示按墙钟分块重放这一条记录，结束时停止。"""

        def __init__(self, parent=None):
            super().__init__(parent)
            self.record = None
            self.epoch = 1
            self.clock = QTimer(self)
            self.clock.setTimerType(Qt.PreciseTimer)
            self.clock.setInterval(20)
            self.clock.timeout.connect(self.advance)
            content = QVBoxLayout(self)
            content.setContentsMargins(0, 0, 0, 0)
            content.setSpacing(T("layout.inline.gap"))
            self.view = EcgView(self)
            self.view.set_paper_controls(speeds=(12.5, 25, 50), gains=(2.5, 5, 10, 20), pulse=(1, 200))
            self.view.set_source_label("心电 WFDB")
            self.view.lead_selected.connect(self.describe)
            content.addWidget(self.view, 1)
            controls = QHBoxLayout()
            controls.setSpacing(T("layout.inline.gap"))
            content.addLayout(controls)
            self.mode = SegmentedControl(["心电纸", "同步回放"], parent=self)
            self.mode.currentChanged.connect(self.switch)
            controls.addWidget(self.mode)
            self.detail = QLabel(self)
            self.detail.setTextFormat(Qt.PlainText)
            self.detail.setWordWrap(True)
            set_font(self.detail, "sm")
            set_property(self.detail, "role", "secondary")
            controls.addWidget(self.detail, 1)
            try:
                self.record = _local_record(root)
            except (OSError, ValueError):
                self.view.set_texts({"empty": "请在十二导联心电数据页核对本地 WFDB 文件对"})
                self.mode.setEnabled(False)
            else:
                self.switch(0)

        def describe(self, info):
            point = info["sample"]
            if point is not None and not point.quality:
                self.detail.setText(f"{info['lead']}   ·   样本 {point.sequence}   ·   "
                                    f"{point.time_ns/1e9:g} s   ·   {point.value:.3f} mV")

        def switch(self, index):
            self.clock.stop()
            if not index:
                self.view.set_document(self.record)
                self.view.set_layout("3x4")
                self.view.set_arrangement("sequential")
                self.view.set_rhythm("II")
                self.view.set_speed(25)
                self.view.set_gain(10)
                self.view.set_window(10)
                self.detail.setText("点击波形查看导联、原始点序号和电压。")
                return
            self.epoch += 1
            self.token = SourceToken("ptb-xl", self.epoch)
            self.send = self.view.bind_source(self.token)
            self.view.set_layout("6x2")
            self.view.set_window(2.5)
            self.next_index = 0
            self.started = monotonic_ns()
            self.detail.setText("按原始速率回放本地文件，非实时设备输入。")
            self.clock.start()

        def advance(self):
            record = self.record
            end = min(len(record.raw), int((monotonic_ns()-self.started)*record.rate/1e9))
            start = self.next_index
            if end > start:
                self.send(SignalBlock(self.token, record.channels, record.raw[start:end], record.rate,
                                      start, record.time_ns(start), record.quality[start:end]))
                self.next_index = end
            if end >= len(record.raw):
                self.clock.stop()
                # 跟随时接收最后的样本，用户已冻结或回看时保持屏幕上的区间。
                self.view.disconnect_source()
                self.detail.setText("已到文件末尾。切换到心电纸后可再次回放。")

        def hideEvent(self, event):
            self.clock.stop()
            super().hideEvent(event)

        def showEvent(self, event):
            super().showEvent(event)
            if self.record is not None and self.mode.current() and self.next_index < len(self.record.raw):
                self.started = monotonic_ns()-int(self.next_index * 1e9 / self.record.rate)
                self.clock.start()

    return Example(parent)


def medical_caliper(parent=None, *, root=None):
    """在连续波形上安装卡尺层，直接读取原样本的时差与幅值差。

    选择 A 或 B 后拖动，方向键微调一个样本，Shift 加方向键移动十个点。Ctrl+Z 撤销。

    区间跨越缺测段时保留端点并停用差值。在脑电 EDF+ 和心电 WFDB 间切换，原始事件可直接定位。
    """
    return _wave_sources(parent, root, measure=True)


def _ct_samples(root=None):
    """优先预览全身鲨鱼扫描，也可选择规则体模。"""
    from pathlib import Path

    directory = "data/medical/shark/v1"
    name = "RMNH.PISC.34025 Halaelurus boesemani.zip"
    path = (Path.cwd() if root is None else Path(root)).resolve() / directory / name

    def source(cancel):
        return _ct_archive(path, cancel, size=143137417, count=529,
                           digest="82adfbdb734e0549175951ebd9df0d4c3d4e027ca10d6356582184e7379031f2",
                           prefix="RMNH.PISC.34025 Halaelurus boesemani/", instance=(479, 573))

    shark = dict(key="shark", path=path, load=source, directory=directory, name=name, title="鲨鱼全身 CT",
                 url="https://springernature.figshare.com/articles/dataset/Full_body_CT_scan_of_a_Halaelurus_boesemani_RMNH_PISC_34025_/4540438")
    return shark, _imsure(root)


def _ct_archive(path, cancel, *, size, count, digest, prefix, instance=None):
    """从校验过的同一只读句柄按需读取影像。忽略非影像成员，不提取到磁盘。"""
    from hashlib import sha256
    from zipfile import ZipFile
    from weakref import finalize
    from InstructionX_UIKit.medical import SourceSet, read_dicom

    if path.resolve(strict=True) != path or path.stat().st_size != size:
        raise ValueError("请核对原始压缩包")
    stream = path.open("rb")
    try:
        checksum = sha256()
        remaining = size
        while remaining:
            cancel.check()
            block = stream.read(min(1 << 20, remaining))
            if not block:
                raise ValueError("文件不完整")
            checksum.update(block)
            remaining -= len(block)
        if stream.read(1) or checksum.hexdigest() != digest:
            raise ValueError("示例摘要不符")
        stream.seek(0)
        archive = ZipFile(stream)
        finalize(archive, stream.close)

        class Slice:
            def __init__(self, item):
                self.item = item
                self.size = item.file_size

            def read_at(self, offset, length):
                with archive.open(self.item) as part:
                    if offset:
                        part.seek(offset)
                    return part.read(length)

        frames = {item.filename.rsplit("/", 1)[1]: Slice(item) for item in archive.infolist()
                  if item.filename.startswith(prefix) and item.filename.endswith(".dcm")}
        if len(frames) != count:
            raise ValueError("切片数异常")
        primary = sorted(frames)[count//2]
        if instance is not None:
            # 仅在摘要完全相同的发布包中按文件名排序定位，再核验实例号。
            index, number = instance
            primary = sorted(frames)[index]
            doc = read_dicom(SourceSet(frames), name=primary, cancel=cancel)
            if doc.number(0x00200013, integer=True) != number:
                raise ValueError("切片实例不符")
        return SourceSet(frames, primary=primary)
    except Exception:
        stream.close()
        raise


def _imsure(root=None):
    """可独立加载的 Figshare 各向异性体模。"""
    from pathlib import Path

    directory = "data/medical/imsure/v1"
    name = "ImSURE_Anisotropic_Phantom.zip"
    path = (Path.cwd() if root is None else Path(root)).resolve() / directory / name

    def source(cancel):
        return _ct_archive(path, cancel, size=5_582_042, count=291,
                           digest="f0bd769665c26d01bb5628b07ffa30336023d978084114a8a5c002cb84c19038",
                           prefix="Anisotropic Phantom/DICOM/IMAGE/")

    return dict(key="imsure", path=path, load=source, directory=directory, name=name, title="各向异性体模",
                url="https://figshare.com/articles/dataset/ImSURE_Anisotropic_Phantom/16669222")


def _demo_reply(callback):
    """后台读取只保留弱引用，窗口可在任务完成前关闭。"""
    from functools import partial
    from weakref import WeakMethod
    from PySide6.QtCore import QCoreApplication, QTimer
    from shiboken6 import isValid

    method = WeakMethod(callback)

    def deliver(args):
        slot = method()
        if slot is not None and isValid(slot.__self__):
            slot(*args)

    def post(*args):
        app = QCoreApplication.instance()
        if app is not None and not QCoreApplication.closingDown():
            QTimer.singleShot(0, app, partial(deliver, args))

    return post


def _file_example(parent, build, load, apply, *, directory=False, prompt="选择本地文件",
                  sample=None, gpu=False):
    """Demo 管理文件选择与在途读取。关窗时撤销任务，不记录本地路径或原文。"""
    from PySide6.QtCore import QRunnable, QThreadPool, Qt
    from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget
    from InstructionX_UIKit.components import Button
    from InstructionX_UIKit.medical import CancelToken, SourceSet, SourceToken
    from InstructionX_UIKit.theme import T, set_font, set_property

    class Job(QRunnable):
        def __init__(self, path, token, cancel, bridge, selected):
            super().__init__()
            self.path, self.token = path, token
            self.cancel, self.bridge, self.selected = cancel, bridge, selected

        def run(self):
            try:
                self.cancel.check()
                source = self.selected["load"](self.cancel) if self.path is None else SourceSet.local(self.path)
                result = load(source, self.token, self.cancel)
                self.cancel.check()
            except Exception:
                message = ("示例文件校验或解析失败，请重新获取发布方原始文件。" if self.path is None else
                           "无法读取。请核对文件格式、完整性及访问权限。")
                self.bridge(self.token, None, message)
            else:
                self.bridge(self.token, result, "")

    class Example(QWidget):
        def __init__(self, parent):
            super().__init__(parent)
            self.epoch = 0
            self.task = None
            self.bridge = _demo_reply(self.finish)
            self.view = build(self)
            body = QVBoxLayout(self)
            body.setContentsMargins(0, 0, 0, 0)
            body.setSpacing(T("layout.inline.gap"))
            body.addWidget(self.view, 1)
            actions = QHBoxLayout()
            actions.setSpacing(T("layout.inline.gap"))
            body.addLayout(actions)
            self.open = Button(prompt, parent=self)
            self.open.clicked.connect(self.choose)
            actions.addWidget(self.open)
            self.status = QLabel("仅打开已授权的本地数据，仓库不提供样本。", self)
            self.status.setTextFormat(Qt.PlainText)
            set_font(self.status, "sm")
            set_property(self.status, "role", "secondary")
            self.status.setWordWrap(True)
            actions.addWidget(self.status, 1)
            self.samples = sample if isinstance(sample, tuple) else (sample,)
            self.sample = next((s for s in self.samples if s and s["path"].is_file()), self.samples[0])
            self.pending_example = bool(sample)
            if sample:
                source = QHBoxLayout()
                source.setSpacing(T("layout.inline.gap"))
                if len(self.samples) > 1:
                    from InstructionX_UIKit.components import ComboBox
                    self.picker = ComboBox(parent=self)
                    self.picker.setAccessibleName("本地预览数据集")
                    self.picker.addItems([item["title"] for item in self.samples])
                    self.picker.setCurrentIndex(self.samples.index(self.sample))
                    self.picker.currentIndexChanged.connect(self.select_sample)
                    source.addWidget(self.picker)
                source.addStretch()
                for text, handle in (("下载页", self.visit), ("读取示例", self.example)):
                    button = Button(text, parent=self)
                    button.clicked.connect(handle)
                    source.addWidget(button)
                body.addLayout(source)
            self.resize(940, 564)

        def select_sample(self, index):
            if 0 <= index < len(self.samples):
                self.sample = self.samples[index]
                self.example()

        def visit(self):
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            if not QDesktopServices.openUrl(QUrl(self.sample["url"])):
                self.status.setText("无法打开下载页，请检查系统浏览器设置。")

        def showEvent(self, event):
            super().showEvent(event)
            if self.pending_example:
                self.pending_example = False
                self.example()

        def example(self):
            sample = self.sample
            if not sample["path"].is_file():
                self.stop()
                apply(self.view, None)
                self.status.setText(sample.get("hint") or f'将 {sample["name"]} 放入 {sample["directory"]}/ 后读取示例。')
            elif gpu and getattr(self.view, "backend", None) == "raster":
                self.stop()
                apply(self.view, None)
                self.status.setText("此示例需要可用的 QRhi 设备。可打开小型本地文件。")
            else:
                self.read(None)

        def choose(self):
            path = (QFileDialog.getExistingDirectory(self, prompt) if directory else
                    QFileDialog.getOpenFileName(self, prompt)[0])
            if path:
                self.read(path)

        def read(self, path):
            self.stop()
            self.pending_example = False
            apply(self.view, None)
            token = SourceToken(self.sample["key"] if path is None else "manual", self.epoch)
            self.status.setText("正在校验并读取本地示例…" if path is None else "正在读取自选数据…")
            self.loading_sample = path is None
            self.task = CancelToken(self.sample.get("timeout_ms", 30000) if path is None else 30000)
            self.destroyed.connect(self.task.cancel)
            QThreadPool.globalInstance().start(Job(path, token, self.task, self.bridge, self.sample))

        def finish(self, token, result, problem):
            if token.epoch != self.epoch:
                return
            self.stop()
            try:
                hint = apply(self.view, result)
            except (ValueError, TypeError, IndexError):
                apply(self.view, None)
                problem = "无法展示，缺少当前视图所需的数据。"
                hint = ""
            label = "示例已校验" if token.source_id != "manual" else "自选文件"
            self.status.setText(problem or label + "  ·  " + (hint or "仅供本地开发预览。"))

        def stop(self):
            if self.task is not None:
                self.destroyed.disconnect(self.task.cancel)
                self.task.cancel()
                self.task = None
            self.epoch += 1

        def hideEvent(self, event):
            if self.task is not None:
                self.pending_example = bool(self.sample and self.loading_sample)
                self.stop()
                self.status.setText("已取消读取。")
            super().hideEvent(event)

    return Example(parent)


def medical_elements(parent=None, *, root=None):
    """浏览获准显示的 DICOM 元素，按标签、名称或可见值查找。

    选择本地文件，搜索 0020,0032 查看位置向量。展开序列项可定位嵌套路径。

    默认仅开放位置、方向、像素间距和采样参数。显示私有元素不会解除原值限制。
    """
    from InstructionX_UIKit.medical import DicomElementView, read_dicom

    def load(source, token, cancel):
        doc = read_dicom(source, cancel=cancel)
        allowed = (0x00080060, 0x00200032, 0x00200037, 0x00280030, 0x00280010, 0x00280011,
                   0x00280008, 0x003A001A, 0x003A0005, 0x003A0010)
        return doc.field_tree(allowed)

    def apply(view, tree):
        view.set_document(tree)

    return _file_example(parent, DicomElementView, load, apply, prompt="打开 DICOM 文件",
                         sample=_ct_samples(root))


def medical_series(parent=None, *, root=None):
    """浏览本地影像目录内的序列，选择要联动的稳定键。

    使用滚轮横向移动，按住 Ctrl 逐个选择，Shift 选取连续范围。

    目录索引和可见缩略图分开在工作线程读取，切换时会取消旧任务。
    """
    from InstructionX_UIKit.medical import SeriesStrip, read_dicom_frame, frame_image

    class Strip(SeriesStrip):
        def __init__(self, parent):
            super().__init__(parent)
            self.display = _series_reader(self, controls=False)
            self.set_preview(self.display)
            self.groups = {}
            self.names = {}
            self.selection_changed.connect(self.follow)

        def follow(self, selection):
            key = selection["current"]
            if key is None:
                self.display.install()
            else:
                self.display.install(self.groups[key], self.token, self.names[key])

    def apply(view, result):
        if not result:
            view.groups = view.names = {}
            view.display.install()
            view.set_entries(())
            return
        token, rows, docs, skipped = result

        def thumb(entry, size, cancel):
            group = docs[entry.key]
            doc, index = group[49 if token.source_id == "shark" else len(group)//2]
            return frame_image(read_dicom_frame(doc, token, index=index, cancel=cancel))

        view.token, view.groups = token, docs
        view.names = {r.key: r.title for r in rows}
        view.set_entries(rows, provider=thumb)
        view.select(rows[0].key)
        return f"已索引 {len(rows)} 个序列。{skipped} 项无法载入。"

    return _file_example(parent, Strip, _series_index, apply, directory=True,
                         prompt="选择 DICOM 目录", sample=_ct_samples(root))


def _series_reader(parent, *, controls=True):
    """Demo 按最新图像请求解码，最多一个任务在途，等待队列只保留末项。"""
    from PySide6.QtCore import QRunnable, QThreadPool
    from InstructionX_UIKit.medical import (
        CancelToken, DocumentRef, ImageViewport, read_dicom_frame,
    )

    class Read(QRunnable):
        def __init__(self, request, doc, cancel, results):
            super().__init__()
            self.request, self.doc, self.cancel, self.results = request, doc, cancel, results

        def run(self):
            ref = self.request["ref"]
            try:
                frame = read_dicom_frame(self.doc, ref.token, index=ref.fields[0]-1, cancel=self.cancel)
            except Exception:
                frame = None
            self.results(self.request["ticket"], frame)

    class Preview(ImageViewport):
        def __init__(self, parent):
            super().__init__(parent, controls=controls)
            self.results = _demo_reply(self.done)
            self.frame_requested.connect(self.request)
            self.sources = ()
            self.pending = self.current = None

        def install(self, sources=(), token=None, title=""):
            self.reset_reader()
            self.sources = tuple(sources)
            refs = [DocumentRef(token, d.value(0x00080018), parser="DICOM", fields=(n+1,))
                    for d, n in self.sources]
            shark = token and token.source_id == "shark"
            self.set_sequence(refs, title=title, index=49 if shark else len(refs)//2)
            if shark:
                self.set_view(zoom=1.38)

        def reset_reader(self):
            self.pending = None
            if self.current:
                self.current.cancel()

        def request(self, request):
            self.reset_reader()
            self.pending = request
            self.dispatch()

        def dispatch(self):
            if self.pending and self.current is None and self.isVisible():
                request, self.pending = self.pending, None
                self.current = CancelToken(30000)
                self.destroyed.connect(self.current.cancel)
                doc = self.sources[request["index"]][0]
                QThreadPool.globalInstance().start(Read(request, doc, self.current, self.results))

        def showEvent(self, event):
            super().showEvent(event)
            self.dispatch()

        def hideEvent(self, event):
            if self.current:
                self.current.cancel()
                if self.frame_count and self.frame is None:
                    self.set_frame_index(self.frame_index)
            super().hideEvent(event)

        def done(self, ticket, frame):
            self.destroyed.disconnect(self.current.cancel)
            self.current = None
            self.present_frame(ticket, frame)
            self.dispatch()

    return Preview(parent)


def _scan_only(doc, token):
    """自选 DICOM 只预览扫描影像，排除可见光摄影、内镜和二次截屏。"""
    if token.source_id != "manual":
        return
    modality = doc.value(0x00080060, "")
    storage = doc.value(0x00080016, "")
    if (modality not in ("CT", "MR", "DX", "CR", "IO", "PX", "US", "XA", "RF", "MG", "PT", "NM")
            or not isinstance(storage, str)
            or storage.startswith(("1.2.840.10008.5.1.4.1.1.77.", "1.2.840.10008.5.1.4.1.1.7."))
            or storage == "1.2.840.10008.5.1.4.1.1.7"):
        raise ValueError("示例仅支持扫描影像")


def _series_index(source, token, cancel):
    """仅在授权目录内按序列整理引用，不把整套像素预先放入内存。"""
    from InstructionX_UIKit.medical import SeriesEntry, dicom_index

    index = dicom_index(source, cancel=cancel)
    rows, docs = [], {}
    for n, group in enumerate(index.series, 1):
        key = str(n)
        modality = group.datasets[0].value(0x00080060, "")
        selection = []
        for doc in group.datasets:
            _scan_only(doc, token)
            count = doc.number(0x00280008, 1, integer=True)
            if count < 1 or len(selection)+count > source.limits.max_frames:
                raise ValueError("frames")
            selection.extend((doc, i) for i in range(count))
        rows.append(SeriesEntry(key, f"{n:02d} {modality}", len(selection)))
        docs[key] = tuple(selection)
    if not rows:
        raise ValueError("series")
    return token, rows, docs, len(index.failures)


def medical_image(parent=None, *, root=None):
    """以原始帧和逐帧几何驱动二维阅片，默认使用系统自动选择的 QRhi 设备。

    打开本地目录，点按图像使用探针，右键拖动调窗，滚轮翻层，按住 Ctrl 滚动缩放。

    在下方切换公开牙片或 CT。按 I 反相，H、V 镜像，R 旋转，0 复位。牙片仅供浏览，未授予量测。
    """
    def load(source, token, cancel):
        if token.source_id == "denpar":
            return _denpar_pictures(source, token, cancel)
        return _series_index(source, token, cancel)

    def apply(view, result):
        if not result:
            view.install()
            return
        if isinstance(result, list):
            view.install()
            view.set_interpolation(True)
            view.set_document(result, title="口内牙片")
            return "4 张原始牙片 · 滚轮切图 · Ctrl + 滚轮缩放 · 无物理标定"
        token, rows, docs, skipped = result
        row = rows[0]
        view.set_interpolation(False)
        view.install(docs[row.key], token, row.title)
        return f"首组 {row.count} 帧。{skipped} 项无法载入。仅供开发预览。"

    pictures = dict(_denpar(root), title="高清牙片")
    return _file_example(parent, _series_reader, load, apply, directory=True,
                         prompt="选择 DICOM 目录", sample=(*_ct_samples(root), pictures))


def _dicom_image(source, token, cancel):
    """在后台读取一个本地文件的首帧。"""
    from InstructionX_UIKit.medical import read_dicom, read_dicom_frame
    doc = read_dicom(source, cancel=cancel)
    _scan_only(doc, token)
    return read_dicom_frame(doc, token, cancel=cancel)


def medical_orientation(parent=None, *, root=None):
    """用同一帧的左右视口演示图像镜像、方向标记和固定长度标尺。

    改变右侧镜像，缩放或按 R 旋转。两侧标尺各自按当前变换计算。

    未知标定时隐藏物理标尺，缺失可靠方向时同时隐藏左右和上下角标。
    """
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget, QLabel
    from InstructionX_UIKit.components import Button, CheckBox, SegmentedControl
    from InstructionX_UIKit.medical import ImageViewport, OrientationLayer
    from InstructionX_UIKit.theme import T, set_font, set_property

    class Pair(QWidget):
        def __init__(self, parent):
            super().__init__(parent)
            body = QVBoxLayout(self)
            body.setContentsMargins(0, 0, 0, 0)
            body.setSpacing(T("layout.inline.gap"))
            top, panels, bottom = QHBoxLayout(), QHBoxLayout(), QHBoxLayout()
            panels.setSpacing(2)
            body.addLayout(top)
            body.addLayout(panels, 1)
            body.addLayout(bottom)
            title = QLabel("方向与标尺", self)
            set_font(title, "title.sm", "semibold")
            top.addWidget(title)
            top.addStretch()
            self.modes = ("原始", "水平镜像", "垂直镜像")
            self.switch = SegmentedControl(self.modes, current=1, parent=self)
            top.addWidget(self.switch)
            reset = Button("复位", parent=self)
            top.addWidget(reset)
            self.views = [ImageViewport(self, controls=False) for _ in range(2)]
            self.axes = []
            for view in self.views:
                view.set_controls(False, captions=False)
                view.set_tool("pan")
                self.axes.append(OrientationLayer(view, badges=True))
                panels.addWidget(view, 1)
            self.direction = CheckBox("显示方向", checked=True, parent=self)
            self.ruler = CheckBox("显示标尺", checked=True, parent=self)
            bottom.addWidget(self.direction)
            bottom.addWidget(self.ruler)
            bottom.addStretch()
            self.status = QLabel(self)
            self.status.setTextFormat(Qt.PlainText)
            self.status.setWordWrap(True)
            set_font(self.status, "sm")
            set_property(self.status, "role", "secondary")
            bottom.addWidget(self.status, 2, Qt.AlignRight | Qt.AlignVCenter)
            self.switch.currentChanged.connect(self.mirror)
            self.direction.toggled.connect(self.update_parts)
            self.ruler.toggled.connect(self.update_parts)
            reset.clicked.connect(self.reset)

        def update_parts(self):
            for axis in self.axes:
                axis.set_parts(directions=self.direction.isChecked(), ruler=self.ruler.isChecked())

        def mirror(self, i):
            self.views[1].set_view(flip=(i == 1, i == 2))
            self.axes[1].set_caption("B / "+self.modes[i])

        def reset(self):
            for view in self.views:
                view.reset_view()
            self.axes[0].set_caption("A / 原始")
            self.switch.set_current(1)
            self.views[1].set_view(zoom=1.5)
            self.mirror(1)

    def apply(panel, frame):
        from numpy.linalg import norm
        for view in panel.views:
            view.set_document(frame)
        panel.reset()
        if not frame:
            panel.status.clear()
        elif frame.geometry.calibrated:
            geo = frame.geometry
            x, y = norm(geo.affine[:3, :2], axis=0)
            panel.status.setText(f"已标定    Pixel Spacing  {x:g} × {y:g} {geo.unit} / 同一帧")
            panel.axes[0].set_length(None)
            length = panel.axes[0].state()["length"]
            for axis in panel.axes:
                axis.set_length(length)
        else:
            panel.status.setText("未标定")

    return _file_example(parent, Pair, _dicom_image, apply, prompt="打开 DICOM 文件",
                         sample=_ct_samples(root))


def medical_window_level(parent=None, *, root=None):
    """将当前影像和窗宽窗位编辑器并排放置，观察显示域与原始像素的关系。

    在直方图中拖动上下限或中点。数值输入和滑块可精调窗宽、窗位。

    直方图排除填充值。反相及窗口变化仅影响显示，左侧探针仍读取原值。
    """
    from PySide6.QtWidgets import QWidget, QHBoxLayout
    from InstructionX_UIKit.medical import ImageViewport, WindowLevelEditor

    class Pair(QWidget):
        def __init__(self, parent):
            super().__init__(parent)
            row = QHBoxLayout(self)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(0)
            self.image = ImageViewport(self, controls=False)
            self.editor = WindowLevelEditor(self)
            row.addWidget(self.image, 46)
            row.addWidget(self.editor, 54)
            self.editor.window_changed.connect(self.adjust)
            self.image.window_changed.connect(self.sync)

        def adjust(self, values):
            if values and self.image.window_level() != {k: values[k] for k in ("center", "width", "invert")}:
                self.image.set_window(values["center"], values["width"], invert=values["invert"])

        def sync(self, values):
            state = self.editor.state()
            if state and values and any(state[k] != value for k, value in values.items()):
                self.editor.set_window(**values)

    def apply(view, frame):
        view.image.set_document(frame)
        view.editor.set_document(frame, scope="当前影像")

    return _file_example(parent, Pair, _dicom_image, apply, prompt="打开 DICOM 文件",
                         sample=_ct_samples(root))


def medical_annotations(parent=None, *, root=None):
    """使用影像视口的标注侧栏编辑点、线、角度、文本和区域。

    载入单帧后拖动测距或椭圆。角度依次点击三点，多边形按回车结束，选取后拖动手柄。

    导出到新文件并在同一来源上重开。仅在授权环境保存。也可载入同一影像的 GSPS，显示图文不参与量测。
    """
    from pathlib import Path
    from PySide6.QtWidgets import QFileDialog, QInputDialog, QVBoxLayout, QWidget, QHBoxLayout, QLabel
    from InstructionX_UIKit.components import Button
    from InstructionX_UIKit.medical import (
        AnnotationLayer, ImageViewport, MedicalError, Limits, SourceSet, read_dicom, read_gsps,
    )
    from PySide6.QtCore import QRunnable, QThreadPool
    from InstructionX_UIKit.theme import T, set_font

    class ReadDisplay(QRunnable):
        def __init__(self, path, frame, ready):
            super().__init__()
            self.path, self.frame, self.ready = path, frame, ready

        def run(self):
            try:
                data = SourceSet.local(self.path, limits=Limits(max_bytes=16 << 20, max_elements=100_000))
                state = read_gsps(read_dicom(data), self.frame.ref.token, self.frame)
            except Exception:
                state = None
            self.ready(self.frame.ref, state)

    class Editor(QWidget):
        def __init__(self, parent):
            super().__init__(parent)
            body = QVBoxLayout(self)
            body.setContentsMargins(0, 0, 0, 0)
            body.setSpacing(T("layout.inline.gap"))
            self.view = ImageViewport(self)
            self.ready = _demo_reply(self.accept_state)
            self.layer = AnnotationLayer(self.view)
            self.layer.text_requested.connect(self.annotate)
            self.layer.edit_rejected.connect(self.failed)
            body.addWidget(self.view, 1)
            bar = QHBoxLayout()
            body.addLayout(bar)
            for title, action in (("重开标注", self.open_marks), ("另存标注", self.save_marks)):
                button = Button(title, parent=self)
                button.clicked.connect(action)
                bar.addWidget(button)
            self.gsps = Button("呈现状态", parent=self)
            self.gsps.clicked.connect(self.choose_display)
            bar.addWidget(self.gsps)
            self.hint = QLabel(self)
            set_font(self.hint, "sm")
            self.hint.setWordWrap(True)
            bar.addWidget(self.hint, 1)

        def choose_display(self):
            if self.view.presentation:
                self.view.set_presentation()
                self.hint.setText("已恢复原显示。")
                return
            if self.view.frame is None:
                self.hint.setText("先打开该呈现状态所引用的灰阶原片。")
                return
            path = QFileDialog.getOpenFileName(self, "载入 GSPS")[0]
            if path:
                self.gsps.setEnabled(False)
                self.hint.setText("正在核对引用…")
                QThreadPool.globalInstance().start(ReadDisplay(path, self.view.frame, self.ready))

        def accept_state(self, ref, state):
            self.gsps.setEnabled(True)
            if self.view.frame is None or self.view.frame.ref != ref:
                return
            if state and state.mode != "TRUE SIZE":
                self.view.set_presentation(state)
                self.hint.setText("只读图文。再次点击恢复。")
            else:
                self.hint.setText("引用不匹配、需屏幕校准或超出呈现子集。")

        def annotate(self, request):
            text, ok = QInputDialog.getText(self, "添加标注", "文字")
            if not ok or not text or not self.view.frame or request["ref"] != self.view.frame.ref:
                return
            try:
                self.layer.add("text", [request["point"]], text=text)
            except MedicalError:
                self.failed()

        def failed(self, *_):
            self.hint.setText("无法执行，请检查图元、来源和锁定状态。")

        def open_marks(self):
            name = QFileDialog.getOpenFileName(self, "重开标注", "", "JSON (*.json)")[0]
            if name:
                try:
                    with Path(name).open("rb") as f:
                        self.layer.import_json(f.read((8 << 20)+1))
                    n = len(self.layer.unresolved())
                    self.hint.setText(f"有 {n} 项来源待核对。" if n else "已核对并载入标注。")
                except (OSError, ValueError):
                    self.failed()

        def save_marks(self):
            name = QFileDialog.getSaveFileName(self, "另存标注", "", "JSON (*.json)")[0]
            if name:
                try:
                    data = self.layer.export_json()
                    with Path(name).open("xb") as f:
                        f.write(data)
                    self.hint.setText("已另存到新文件。")
                except FileExistsError:
                    self.hint.setText("已保留原文件，请另取文件名。")
                except (OSError, ValueError):
                    self.failed()

    def apply(panel, frame):
        panel.hint.clear()
        panel.view.set_document(frame)
        if panel.layer.unresolved():
            return "已有标注与此来源不匹配，已停止显示。"

    return _file_example(parent, Editor, _dicom_image, apply, prompt="打开 DICOM 文件",
                         sample=_ct_samples(root))


def _dicom_volume(source, token, cancel):
    """Demo 在宿主工作线程构建首组规则体，无规则层序时保留失败状态。"""
    from InstructionX_UIKit.medical import dicom_index, enhanced_series, read_cbct
    index = dicom_index(source, cancel=cancel)
    if not index.series:
        raise ValueError("volume")
    series = index.series[0]
    for doc in series.datasets:
        _scan_only(doc, token)
    if len(series.datasets) == 1:
        doc = series.datasets[0]
        if doc.value(0x00080016) == "1.2.840.10008.5.1.4.1.1.13.1.2":
            return read_cbct(doc, token, cancel=cancel)
        if doc.items(0x52009230):
            study = enhanced_series(doc, token, cancel=cancel)
            fixed = {a.key: 0 for a in study.index.axes if not a.spatial and len(a.labels) == 1}
            return study.volume(fixed, cancel=cancel)
    return series.volume(token, cancel=cancel)


def medical_mpr(parent=None, *, root=None):
    """在同一空间坐标系查看三个切面和三维投影，检查切面交点是否一致。

    在切片上用左键定位，中键平移，Shift 加左键拖动旋转斜切面。右下三维区用中键或左键旋转，Shift 或 Ctrl 加中键平移，滚轮围绕光标缩放，左键单击定位交点。

    确保选择授权的规则 DICOM 目录。滚轮步进，Ctrl 加滚轮缩放，Shift 加滚轮调节厚度。
    """
    from InstructionX_UIKit.medical import MprView

    def apply(view, volume):
        view.set_document(volume)
        if volume and volume.ref.token.source_id == "imsure":
            view.set_position((196, 254, 145), space="index")
            view.set_zoom(1.48)
        elif volume and volume.ref.token.source_id == "shark":
            view.set_position((196, 242, 49), space="index")
            view.set_window(130, 650)
            view.set_preview(angles=(-21., 80., 184.), mode="mip")

    return _file_example(parent, MprView, _dicom_volume, apply, directory=True, gpu=True,
                         prompt="选择 DICOM 目录", sample=_ct_samples(root))


def medical_crosshair(parent=None, *, root=None):
    """通过同一空间点联动三个切面，显示世界位置以及体素索引。

    用鼠标拖动十字线，用方向键和翻页键逐体素调整，点击锁定可固定当前交点。

    多窗口可显式共用 ViewLink。参考空间或单位不一致时拒绝同步。
    """
    from InstructionX_UIKit.medical import CrosshairLayer, MprView

    def build(parent):
        view = MprView(parent, layout="linked")
        CrosshairLayer(view, mode="snap")
        return view

    def apply(view, volume):
        view.set_document(volume)
        if volume and volume.ref.token.source_id == "imsure":
            view.set_position((196, 254, 145), space="index")
            view.set_zoom(1.48)
        elif volume and volume.ref.token.source_id == "shark":
            view.set_position((196, 242, 49), space="index")
            view.set_window(130, 650)
            view.set_preview(angles=(-21., 80., 184.), mode="mip")

    return _file_example(parent, build, _dicom_volume, apply, directory=True, gpu=True,
                         prompt="选择 DICOM 目录", sample=_ct_samples(root))


def medical_volume(parent=None, *, root=None):
    """三维显示一个已标定体，联动相机、裁剪和传递函数。

    左键或中键拖动旋转，Shift 或 Ctrl 加中键平移，滚轮围绕光标缩放，右键调窗。拖动裁剪角点或右侧双滑块。Shift 拖动角点控制深度。

    单击查询当前射线的采样值。透明射线不报告深度。导入时只使用获准的规则体。
    """
    from PySide6.QtWidgets import QDialog, QVBoxLayout, QGridLayout, QLabel, QColorDialog
    from PySide6.QtGui import QColor
    from InstructionX_UIKit.components import Button, DoubleSpinBox
    from InstructionX_UIKit.medical import VolumeView
    from InstructionX_UIKit.theme import T

    class Viewer(VolumeView):
        def reset_view(self):
            super().reset_view()
            if self.volume and self.volume.ref.token.source_id == "shark":
                self.set_box_visible(False)
                self.set_camera(angles=(-21., 80., 184.), zoom=1.40, perspective=False,
                                focus=self.volume.geometry.to_world((297., 245., 240.)))
                self.set_window(165, 480)
            elif self.volume and self.volume.ref.token.source_id == "imsure":
                self.set_camera(zoom=1.56, perspective=False)

        def __init__(self, parent):
            super().__init__(parent)
            self.transfer_requested.connect(self.adjust)

        def adjust(self):
            transfer = self.transfer()
            dialog = QDialog(self)
            dialog.setWindowTitle("编辑传递函数")
            body = QVBoxLayout(dialog)
            body.setSpacing(T("layout.inline.gap"))
            grid = QGridLayout()
            body.addLayout(grid)
            for col, title in enumerate(("位置", "颜色", "不透明度")):
                grid.addWidget(QLabel(title, dialog), 0, col)
            rows = []

            def color(button):
                value = QColorDialog.getColor(QColor(button.text()), dialog)
                if value.isValid():
                    button.setText(value.name())

            for i, (x, c, a) in enumerate(transfer["points"], 1):
                button = Button(c, parent=dialog)
                button.clicked.connect(lambda checked=False, owner=button: color(owner))
                field = DoubleSpinBox(0., 1., a, .01, 3, parent=dialog)
                grid.addWidget(QLabel(f"{x:g}", dialog), i, 0)
                grid.addWidget(button, i, 1)
                grid.addWidget(field, i, 2)
                rows.append((x, button, field))
            ok = Button("应用", variant="primary", parent=dialog)
            ok.clicked.connect(dialog.accept)
            body.addWidget(ok)
            if dialog.exec():
                self.set_transfer([(x, button.text(), field.value()) for x, button, field in rows],
                                  interpolation=transfer["interpolation"])
            dialog.deleteLater()

    def apply(view, volume):
        view.set_document(volume)
        if volume:
            view.reset_view()
        if volume and volume.ref.token.source_id == "shark":
            return "鲨鱼全身 CT  ·  529 层  ·  0.39 × 0.39 × 0.50 mm"

    return _file_example(parent, Viewer, _dicom_volume, apply, directory=True, gpu=True,
                         prompt="选择 DICOM 目录", sample=_ct_samples(root))


def _tanner(root=None):
    """读取基线原始扫描。文件标识只用于本地版本核验。"""
    from hashlib import sha256
    from pathlib import Path
    from InstructionX_UIKit.medical import SourceSet

    directory = "data/medical/tanner/v1"
    folder = (Path.cwd() if root is None else Path(root)).resolve() / directory
    files = (("OK", 26942334, "febdc42d5e587b7835a2d3d330a0f54007757bdeda9f278cbdcae11b109f507e"),
             ("UK", 19475734, "6434d02325878a1844eb75dc36e33e375affa1d913161802ff1d1e5c47f1fbdd"))

    def source(cancel):
        parts = {}
        for suffix, size, digest in files:
            cancel.check()
            path = folder / f"3485_OnyxCeph3_Export_{suffix}.stl"
            if path.resolve(strict=True) != path:
                raise ValueError("目录不符")
            with path.open("rb") as stream:
                data = stream.read(size+1)
            if len(data) != size or sha256(data).hexdigest() != digest:
                raise ValueError("请核对原始网格")
            parts[suffix] = data
        return SourceSet(parts)

    return dict(key="tanner", path=folder / "3485_OnyxCeph3_Export_OK.stl", load=source,
                directory=directory, name="Sirona/T0 下原始 OK、UK 两份 STL",
                url="https://zenodo.org/records/11280343")


def _scan_files(source, token, cancel):
    """用稳定键代替文件名，未知标尺保持模型单位。"""
    from InstructionX_UIKit.medical import read_mesh
    if token.source_id == "tanner":
        return tuple(read_mesh(source, token, name=key, key=key, partition=key, cancel=cancel)
                     for key in source.names)
    if source.size()>=132:
        from InstructionX_UIKit.medical import read_encapsulated_model, read_dicom, is_dicom
        if is_dicom(source.read(length=132,cancel=cancel)):
            doc = read_dicom(source,cancel=cancel)
            return (read_encapsulated_model(doc,token,cancel=cancel).mesh,)
    # 示例只展示几何与顶点颜色，避免读取模型引用的外部照片。
    return (read_mesh(source, token, cancel=cancel),)


def medical_mesh(parent=None, *, root=None):
    """查看可分别隐藏、选择或调节不透明度的表面及点云。

    中键拖动旋转，Shift 或 Ctrl 加中键平移，滚轮围绕光标缩放。旋转工具也可用左键，右键始终平移。着色加网格只在所选层叠加线框。剖切模式下左键左右拖动改变位置。

    上下颌的间距只为展示方便，未声明共同标定。自选文件支持 STL、PLY、OBJ 和 DICOM 封装 STL / OBJ。示例只展示几何与顶点颜色，不加载模型引用的外部贴图。
    """
    from InstructionX_UIKit.medical import MeshView

    def apply(view, meshes):
        if meshes and meshes[0].ref.token.source_id == "tanner":
            view.set_document(meshes, names={"OK": "上颌", "UK": "下颌"},
                              offsets={"OK": (0., 0., -8.), "UK": (0., 0., 8.)},
                              angles=(89., 7., 180.))
            view.set_clip((1., 0., 0., 15.), guide_only=True)
        else:
            view.set_document(meshes)

    return _file_example(parent, MeshView, _scan_files, apply, prompt="打开模型",
                         sample=_tanner(root), gpu=True)


def medical_surface_measure(parent=None, *, root=None):
    """在原始三角面上选取端点，比较三维直线与沿网格边的近似路径。

    点选两处创建路径，拖动端点调整。角度和剖面各需三点，点云只支持顶点量测。中键拖动旋转，Shift 或 Ctrl 加中键平移，右键也可平移。

    Shift 加方向键移动键盘光标，回车选点。按 Esc 取消，Ctrl 加 Z 撤销，翻页键切换记录。模型未提供标尺时只显示模型单位。示例只载入几何与顶点颜色，不加载外部贴图。
    """
    from InstructionX_UIKit.medical import MeshView, SurfaceMeasureLayer

    def build(parent):
        view = MeshView(parent)
        view.measure = SurfaceMeasureLayer(view, mode="path")
        return view

    def apply(view, meshes):
        if meshes and meshes[0].ref.token.source_id == "tanner":
            upper = next(part for part in meshes if part.partition == "OK")
            view.set_document(upper, names={"OK": "上颌 · 咬合面"}, angles=(180., 0., -11.))
            view.measure.set_mode("path")
            # 从当前上颌包围盒的两侧发射拾取射线。示例不保存原始面号、坐标或量测结果。
            low = upper.vertices.min(axis=0)
            extent = upper.vertices.max(axis=0)-low
            hits = [view.pick(view.project("OK", low+extent*(x, y, .5)))
                    for x, y in ((.15, .4), (.74, .32))]
            if all(hits):
                for hit in hits:
                    view.measure.add_pick(hit)
            return "沿网格边求近似路径，原始 STL 未提供物理标尺。"
        view.set_document(meshes)

    return _file_example(parent, build, _scan_files, apply, prompt="打开模型",
                         sample=_tanner(root), gpu=True)


def _denpar(root=None):
    """仅打开摘要完全匹配的原始压缩包。"""
    from pathlib import Path
    from InstructionX_UIKit.medical import SourceSet

    directory = "data/medical/denpar/v1"
    name = "DenPAR Radiographs Dataset.zip"
    path = (Path.cwd() if root is None else Path(root)).resolve() / directory / name

    def source(cancel):
        cancel.check()
        if path.resolve(strict=True) != path:
            raise ValueError("目录不符")
        return SourceSet.local(path)

    return dict(key="denpar", path=path, load=source, directory=directory, name=name,
                url="https://zenodo.org/records/16645076")


def _denpar_bytes(source, cancel):
    """按公开发行文件复核整个本地 ZIP。"""
    from hashlib import sha256

    if source.size() != 141022635:
        raise ValueError("请使用原始发布包")
    raw = source.read(cancel=cancel)
    if sha256(raw).hexdigest() != "b9edb55020f2cb971ba771b4cf5e4b65c4abb4df957310bd2eccc83d5a08b072":
        raise ValueError("数据版本不符")
    return raw


def _denpar_pictures(source, token, cancel):
    """只从唯一受信发布包读取四张原始高分辨率 JPEG，不写回原文件。"""
    from io import BytesIO
    from zipfile import ZipFile
    from InstructionX_UIKit.medical import SourceSet, read_photo

    selected = (("Training", 503), ("Testing", 504), ("Validation", 500), ("Training", 501))
    result = []
    with ZipFile(BytesIO(_denpar_bytes(source, cancel))) as archive:
        for group, number in selected:
            cancel.check()
            data = archive.read(f"Dataset/{group}/Images/{number}.jpg")
            frame = read_photo(SourceSet({"image": data}), token, key=str(number), cancel=cancel)
            result.append(frame)
    return result


def _denpar_records(source, cancel):
    """从已核对的原始表按单张牙片读取可见 FDI 编号，异常编码保留为不可展示。"""
    from io import BytesIO
    from xml.etree import ElementTree
    from zipfile import ZipFile

    with ZipFile(BytesIO(_denpar_bytes(source, cancel))) as archive:
        sheet = archive.read("Dataset/Characteristics of radiographs included.xlsx")
    with ZipFile(BytesIO(sheet)) as book:
        names = ["".join(v.itertext()) for v in ElementTree.fromstring(book.read("xl/sharedStrings.xml"))]
        xml = ElementTree.fromstring(book.read("xl/worksheets/sheet1.xml"))
    entries = []
    for row in xml.findall(".//{*}row")[1:]:
        cancel.check()
        values = [names[int(c.findtext("{*}v"))] if c.get("t") == "s" else c.findtext("{*}v") for c in row]
        ident, arch, site, codes = values
        raw_codes = codes.removesuffix(".0").split(",")
        valid = tuple(c.strip() for c in raw_codes)
        if (len(valid) != len(set(valid)) or any(len(k) != 2 or k[0] not in "12345678" or
                k[1] not in ("12345" if k[0] in "5678" else "12345678") for k in valid)):
            valid = ()
        if any((k[0] in "1256") != (arch == "Upper") for k in valid):
            valid = ()
        if site in ("Left", "Right") and not any((k[0] in "1458") == (site == "Right") for k in valid):
            valid = ()
        entries.append((ident.removesuffix(".0"), arch, site, valid))
    if len(entries) != 1000:
        raise ValueError("表格结构不符")
    return tuple(entries)


def medical_odontogram(parent=None, *, root=None):
    """按单张牙片查看可见牙位，切换乳恒牙列、牙根、原码与患者视向。

    点击牙冠选择牙位，点击中央或外围选牙面。按住 Ctrl 多选，Shift 拖动框选。方向键定位，数字 1 至 5 切换上、右、下、左和中央牙面。

    不同片号独立显示，未出现的牙位无记录。选中牙面只演示操作，不代表检查结果。
    """
    from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel
    from InstructionX_UIKit.components import Button, SpinBox
    from InstructionX_UIKit.medical import DocumentRef, Odontogram
    from InstructionX_UIKit.theme import T, set_font

    class Reader(QWidget):
        def __init__(self, parent):
            super().__init__(parent)
            self.entries = ()
            self.chart = Odontogram(self)
            self.info = QLabel(self)
            set_font(self.info, "sm")
            self.index = SpinBox(parent=self)
            self.index.setRange(1, 1000)
            self.index.setAccessibleName("原始表中的行序号")
            self.index.valueChanged.connect(self.show_record)
            self.next_mixed = Button("下一张混合牙列", parent=self)
            self.next_mixed.clicked.connect(self.mixed)
            body = QVBoxLayout(self)
            body.setContentsMargins(0, 0, 0, 0)
            body.setSpacing(T("layout.inline.gap"))
            nav = QHBoxLayout()
            nav.setSpacing(T("layout.inline.gap"))
            nav.addWidget(self.index)
            nav.addWidget(self.next_mixed)
            nav.addWidget(self.info, 1)
            body.addLayout(nav)
            body.addWidget(self.chart, 1)

        def mixed(self):
            if self.entries:
                for i in range(len(self.entries)):
                    row = (i+self.index.value()) % len(self.entries)
                    numbers = self.entries[row][3]
                    if any(k[0] in "5678" for k in numbers) and any(k[0] in "1234" for k in numbers):
                        self.chart.set_view(dentition="mixed")
                        self.index.setValue(row+1)
                        break

        def show_record(self):
            if self.entries:
                ident, arch, site, numbers = self.entries[self.index.value()-1]
                self.chart.set_document(DocumentRef(self.token, ident), numbers)
                if not numbers:
                    self.info.setText(f"片号 {ident}  ·  原表编号或方向需核对")
                    return
                arch = {"Upper": "上颌", "Lower": "下颌"}[arch]
                site = {"Anterior": "前牙区", "Left": "左侧", "Right": "右侧"}[site]
                self.info.setText(f"片号 {ident}  ·  {arch}{site}  ·  仅列出原表可见牙位")
                chosen = [k for k in numbers if k[0] in "5678"] or numbers[:2]
                self.chart.set_selection({k: () for k in chosen})

    def load(source, token, cancel):
        return token, _denpar_records(source, cancel)

    def apply(view, data):
        view.index.setEnabled(bool(data))
        view.next_mixed.setEnabled(bool(data))
        if not data:
            view.entries = ()
            view.info.clear()
            view.chart.set_document(None)
            return
        view.token, view.entries = data
        view.index.setValue(len(view.entries))
        view.mixed()
        view.show_record()
        flagged = sum(not row[3] for row in view.entries)
        return f"1,000 条记录，其中有 {flagged} 条编号或方向需核对，已暂停展示。"

    result = _file_example(parent, Reader, load, apply, prompt="打开牙片原包", sample=_denpar(root))
    apply(result.view, None)
    return result


def _mimic(root=None, *, tables=("patients", "admissions")):
    """仅对指定的演示表核对原始压缩文件摘要。"""
    from pathlib import Path
    from InstructionX_UIKit.medical import SourceSet

    directory = "data/medical/mimic-iv-demo/2.2/hosp"
    folder = (Path.cwd() if root is None else Path(root)).resolve() / directory
    names = tuple(k+".csv.gz" for k in tables)

    def source(cancel):
        docs = {}
        for name in names:
            cancel.check()
            path = folder/name
            if path.resolve(strict=True) != path or path.stat().st_size > 3 << 20:
                raise ValueError("文件不符")
            with path.open("rb") as stream:
                docs[name] = stream.read((3 << 20)+1)
        return SourceSet(docs)

    return dict(key="mimic-demo", path=folder/names[0], load=source, name="、".join(names),
                directory=directory, url="https://physionet.org/content/mimic-iv-demo/2.2/hosp/#files")


def _hospital_rows(source, key, cancel):
    """只读经过原始文件摘要验证的演示表，不读取开放目录中的无关文件。"""
    import csv
    import gzip
    from hashlib import sha256
    from io import BytesIO, TextIOWrapper

    hashes = {
        "d_icd_diagnoses": "0f715a3c4c5e44400305d4deb86ff648e499a3bfcb946f353e8b030022d3ec06",
        "patients": "59dcc6cd8450ddf03ad32cc7d76e41caa4c9633541715987f590c74835cf6fae",
        "admissions": "910b9f160ffdf1e08ea673585393f347c773ccc87d66875c627584a903ae8493",
        "transfers": "41151539886d12d57159b65ffe4d7df5a7ef8ceb7cd113ea9a56fbfbfd78a87c",
        "labevents": "d51a4cf1ea63245abe7d544b0d50a928e9ee2ec5eb9a5ce85500aed0bd6c6dfc",
        "d_labitems": "72ea5f020469fd24543bd98ab3bd0a4f645a5a4b7802d9d52af20d736f9d76db",
    }
    name = key+".csv.gz"
    if source.size(name) > 3 << 20:
        raise ValueError("文件大小异常")
    data = source.read(name, cancel=cancel)
    if sha256(data).hexdigest() != hashes[key]:
        raise ValueError("版本不符")
    with gzip.GzipFile(fileobj=BytesIO(data)) as compressed:
        with TextIOWrapper(compressed, encoding="utf8", newline="") as stream:
            for row in csv.DictReader(stream):
                cancel.check()
                yield row


def medical_patient_banner(parent=None, *, root=None):
    """用去标识的公开入院记录对照展开、紧凑、窄屏和遮蔽显示。

    切换就诊行，观察四个实例同步更新。点击遮蔽按钮同时遮蔽全部字段，再次点击可返回对照模式。

    只在本地读取指定的两张表，日期采用发布方偏移后的值。不推断姓名、出生日期或临床提示。
    """
    from PySide6.QtWidgets import QVBoxLayout, QHBoxLayout, QWidget, QScrollArea, QLabel
    from InstructionX_UIKit.components import Button, SpinBox
    from InstructionX_UIKit.medical import DocumentRef, DisplayEvent, PatientBanner
    from InstructionX_UIKit.theme import T, set_font

    class Cases(QWidget):
        def __init__(self, parent):
            super().__init__(parent)
            self.entries = ()
            self.mask = Button("全部遮蔽", parent=self)
            self.mask.setCheckable(True)
            self.mask.toggled.connect(self.render_mask)
            self.index = SpinBox(parent=self)
            self.index.setAccessibleName("公开就诊记录行号")
            self.index.valueChanged.connect(self.render_row)
            body = QVBoxLayout(self)
            body.setContentsMargins(0, 0, 0, 0)
            body.setSpacing(T("layout.inline.gap"))
            nav = QHBoxLayout()
            nav.addWidget(QLabel("就诊记录", self))
            nav.addWidget(self.index)
            nav.addStretch()
            nav.addWidget(self.mask)
            body.addLayout(nav)
            scroll = QScrollArea(self)
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.NoFrame)
            frame = QWidget(scroll)
            content = QVBoxLayout(frame)
            content.setContentsMargins(0, 0, 0, 0)
            content.setSpacing(T("layout.gutter"))
            self.banners = []
            self.pair = QHBoxLayout()
            for i, title in enumerate(("展开", "紧凑", "窄屏", "窄屏 · 隐私遮蔽")):
                panel = QWidget(frame)
                inner = QVBoxLayout(panel)
                inner.setContentsMargins(0, 0, 0, 0)
                inner.setSpacing(T("layout.inline.gap"))
                text = QLabel(title, panel)
                set_font(text, "md", "semibold")
                inner.addWidget(text)
                widget = PatientBanner(panel, compact=i == 1, masked=i == 3)
                self.banners.append(widget)
                inner.addWidget(widget)
                if i < 2:
                    content.addWidget(panel)
                else:
                    self.pair.addWidget(panel)
            content.addLayout(self.pair)
            content.addStretch()
            scroll.setWidget(frame)
            body.addWidget(scroll, 1)

        def resizeEvent(self, event):
            from PySide6.QtWidgets import QBoxLayout
            self.pair.setDirection(QBoxLayout.LeftToRight if self.width() >= 660 else QBoxLayout.TopToBottom)
            super().resizeEvent(event)

        def render_mask(self, enabled):
            self.mask.setText("返回对照" if enabled else "全部遮蔽")
            for widget in self.banners[:3]:
                widget.set_masked(enabled)

        def render_row(self):
            for widget in self.banners:
                widget.set_document(self.entries[self.index.value()-1] if self.entries else None)

    def load(source, token, cancel):
        ids = {r["subject_id"]:r["gender"] for r in _hospital_rows(source, "patients", cancel)}
        items = []
        for i, row in enumerate(_hospital_rows(source, "admissions", cancel)):
            identity = row["subject_id"]
            slots = [dict(key="subject", label="去标识编号", kind="identity", value=identity),
                     dict(key="sex", label="性别字段", value=ids[identity], kind="detail"),
                     dict(key="visit", label="就诊编号", value=row["hadm_id"]),
                     dict(key="start", label="入院日期（已偏移）", value=row["admittime"][:10]),
                     dict(key="type", label="入院方式", value=row["admission_type"], kind="flag"),
                     dict(key="origin", label="入院来源", value=row["admission_location"], kind="note")]
            items.append(DisplayEvent(DocumentRef(token, f"row-{i}"), dict(fields=slots)))
        return tuple(items)

    def apply(view, entries):
        view.entries = entries or ()
        view.index.setEnabled(bool(entries))
        view.mask.setEnabled(bool(entries))
        view.index.setRange(1, len(view.entries) or 1)
        view.render_row()
        if entries:
            return f"{len(entries)} 条去标识就诊记录，日期已偏移。"

    example = _file_example(parent, Cases, load, apply, directory=True, prompt="打开 hosp 目录",
                            sample=_mimic(root))
    apply(example.view, None)
    return example


def medical_call_tile(parent=None, *, root=None):
    """对照同一单元的呼叫状态和通话状态。只有科室名称取自公开表，其余来自本次本地交互。

    点击开始演练后接听、挂断或结束呼叫。断开来源后保留末次状态和等待值，恢复快照才解除限制。

    此页面不接入医院系统，不建立音视频通话。演练计时从本机点击开始，公开表不含远呼事件。
    """
    from time import monotonic
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QWidget, QGridLayout, QHBoxLayout, QVBoxLayout, QLabel, QScrollArea
    from InstructionX_UIKit.components import Button
    from InstructionX_UIKit.medical import DocumentRef, DisplayEvent, CallTile
    from InstructionX_UIKit.theme import T, set_font

    class Practice(QWidget):
        def __init__(self, parent):
            super().__init__(parent)
            self.token, self.units, self.states = None, (), []
            self.timer = QTimer(self)
            self.timer.setInterval(250)
            self.timer.timeout.connect(self.tick)
            self.begin = Button("开始本地演练", parent=self)
            self.begin.clicked.connect(self.start)
            self.online = Button("模拟失联", parent=self)
            self.online.setCheckable(True)
            self.online.toggled.connect(self.set_offline)
            self.hint = QLabel("科室来自公开表，呼叫与计时只反映本地操作。", self)
            self.hint.setWordWrap(True)
            set_font(self.hint, "sm")
            body = QVBoxLayout(self)
            body.setContentsMargins(0, 0, 0, 0)
            body.setSpacing(T("layout.inline.gap"))
            nav = QHBoxLayout()
            nav.addWidget(self.begin)
            nav.addWidget(self.online)
            nav.addWidget(self.hint, 1)
            body.addLayout(nav)
            scroll = QScrollArea(self)
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.NoFrame)
            frame = QWidget(scroll)
            self.grid = QGridLayout(frame)
            self.grid.setContentsMargins(0, 0, 0, 0)
            self.grid.setSpacing(T("layout.gutter"))
            self.tiles = [CallTile(frame) for _ in range(4)]
            for tile in self.tiles:
                tile.action_requested.connect(self.handle)
            self.columns = 0
            self.arrange()
            scroll.setWidget(frame)
            body.addWidget(scroll, 1)

        def arrange(self):
            cols = 2 if self.width() >= 678 else 1
            if self.columns != cols:
                self.columns = cols
                for i, tile in enumerate(self.tiles):
                    self.grid.addWidget(tile, i//cols, i%cols)

        def resizeEvent(self, event):
            self.arrange()
            super().resizeEvent(event)

        def hideEvent(self, event):
            self.timer.stop()
            super().hideEvent(event)

        def showEvent(self, event):
            super().showEvent(event)
            self.tick()
            self.run_clock()

        def run_clock(self):
            if self.isVisible() and not self.online.isChecked() and any(s["waiting"] for s in self.states):
                self.timer.start()
            else:
                self.timer.stop()

        def install(self, data):
            self.timer.stop()
            self.states = []
            self.online.setChecked(False)
            self.online.setEnabled(False)
            self.begin.setEnabled(bool(data))
            self.begin.setText("开始本地演练")
            for tile in self.tiles:
                tile.set_document(None)
            self.units = ()
            if data:
                self.token, self.units = data
                for i, tile in enumerate(self.tiles):
                    ref = DocumentRef(self.token, f"practice-{i}")
                    tile.set_document(DisplayEvent(ref, dict(
                        location=self.units[i], category="本地操作练习", icon="hospital",
                        call=dict(text="演练未开始"), talk=dict(text="无通话"),
                        actions=[dict(text="发起演练", key="start", variant="primary")])))

        def start(self):
            self.states = []
            self.online.setChecked(False)
            self.online.setEnabled(True)
            self.begin.setText("重新开始演练")
            now = monotonic()
            for i in range(len(self.tiles)):
                self.states.append(dict(waiting=True, talk="idle", closed=False, start=now, wait=0))
                self.publish(i)
            self.run_clock()

        def handle(self, request):
            if request["key"] == "start":
                self.start()
                return
            if not self.states or self.online.isChecked():
                return
            i = self.tiles.index(self.sender())
            if request["ref"] != self.tiles[i].source_status()["ref"]:
                return
            state = self.states[i]
            key = request["key"]
            if key == "answer":
                state.update(waiting=False, talk="connected")
            elif key == "hangup":
                state.update(talk="ended")
            elif key == "close":
                state.update(closed=True, waiting=False)
            elif key == "open":
                state.update(waiting=True, closed=False, start=monotonic(), wait=0)
            self.publish(i)
            self.run_clock()

        def tick(self):
            if not self.online.isChecked():
                for i, s in enumerate(self.states):
                    if s["waiting"] and s["wait"] != int(monotonic()-s["start"]):
                        s["wait"] = int(monotonic()-s["start"])
                        self.publish(i)

        def publish(self, i):
            state = self.states[i]
            tile = self.tiles[i]
            current = tile.source_status()["ref"]
            ref = DocumentRef(self.token, current.key, current.revision+1)
            connected = state["talk"] == "connected"
            call = (dict(text="已关闭") if state["closed"] else dict(text="等待响应", tone="warning")
                    if state["waiting"] else dict(text="处理中", tone="primary"))
            talk = dict(text={"idle":"未接通", "connected":"通话中", "ended":"已结束"}[state["talk"]],
                        tone="success" if connected else "muted", active=connected)
            actions = [dict(key="open", text="重新呼叫") if state["closed"] else
                       dict(key="close", text="结束呼叫")]
            if connected:
                actions.append(dict(key="hangup", text="挂断", variant="danger"))
            elif not state["closed"]:
                actions.append(dict(key="answer", text="接听" if state["waiting"] else "回呼", variant="primary"))
            minutes, seconds = divmod(state["wait"], 60)
            tile.apply_event(DisplayEvent(ref, dict(location=self.units[i], category="本地操作练习",
                             icon="hospital", wait=f"{minutes:02d}:{seconds:02d}", call=call, talk=talk,
                             actions=actions, stamp=f"本地版本 {ref.revision}")))

        def set_offline(self, offline):
            self.online.setText("恢复全量快照" if offline else "模拟失联")
            if self.states:
                for i, tile in enumerate(self.tiles):
                    if offline:
                        tile.set_disconnected()
                    else:
                        self.publish(i)
                self.tick()
                self.run_clock()

    def load(source, token, cancel):
        names = {row["careunit"] for row in _hospital_rows(source, "transfers", cancel) if row["careunit"] and row["careunit"] != "Unknown"}
        return token, tuple(sorted(names, key=lambda s: (len(s), s))[:4])

    def apply(view, data):
        view.install(data)
        if data:
            return "仅使用公开科室名。点击开始后，操作和计时均在本地。"

    result = _file_example(parent, Practice, load, apply, directory=True, prompt="打开 hosp 目录",
                           sample=_mimic(root, tables=("transfers",)))
    apply(result.view, None)
    return result


def _plane_loader(owner, done):
    """读盘与显示分离。只保留一项在途和一项最新请求，换源或离页撤销。"""
    from PySide6.QtCore import QObject, QRunnable, QThreadPool
    from InstructionX_UIKit.medical import CancelToken

    class Job(QRunnable):
        def __init__(self, mail, cancel, request, read):
            super().__init__()
            self.mail, self.cancel, self.request, self.read = mail, cancel, request, read

        def run(self):
            try:
                self.cancel.check()
                frame = self.read(self.cancel)
                self.cancel.check()
            except Exception:
                frame = None
            self.mail(self.cancel, self.request, frame)

    class Loader(QObject):
        def __init__(self):
            super().__init__(owner)
            self.current = self.pending = self.latest = None
            self.mail = _demo_reply(self.finish)

        def clear(self):
            self.pending = self.latest = None
            if self.current:
                self.current.cancel()

        def submit(self, request, read):
            self.clear()
            self.pending = self.latest = request, read
            self.dispatch()

        def dispatch(self):
            if self.current is not None or not self.pending or not owner.isVisible():
                return
            self.current = CancelToken(30000)
            self.destroyed.connect(self.current.cancel)
            QThreadPool.globalInstance().start(Job(self.mail, self.current, *self.pending))
            self.pending = None

        def suspend(self):
            if self.current:
                self.current.cancel()
                self.pending = self.latest

        def finish(self, cancel, request, frame):
            if self.current is not cancel:
                return
            self.destroyed.disconnect(self.current.cancel)
            self.current = None
            if self.latest and not self.pending and request is self.latest[0]:
                self.latest = None
                done(request, frame)
            self.dispatch()

    return Loader()


def _research_cache(folder, name, size, digest, raw_size, raw_digest, cancel, *, decoded_bytes=16 << 20):
    """仅为已核验的指定版本建立原尺寸本地索引文件。完整解压和复核后原子发布。"""
    from gzip import GzipFile
    from pathlib import Path
    from hashlib import sha256
    from tempfile import NamedTemporaryFile
    from InstructionX_UIKit.medical import Limits, SourceSet

    def check(path, length, code):
        if path.resolve(strict=True) != path or path.stat().st_size != length:
            raise ValueError("文件范围")
        sha = sha256()
        with path.open("rb") as src:
            while block := src.read(2 << 20):
                cancel.check()
                sha.update(block)
        if sha.hexdigest() != code:
            raise ValueError("数据版本")

    cancel.check()
    archive = folder/name
    check(archive, size, digest)
    directory = folder/".preview"
    if directory.resolve() != directory:
        raise ValueError("缓存范围")
    directory.mkdir(exist_ok=True)
    path = directory/(raw_digest+".nii")
    if path.exists():
        check(path, raw_size, raw_digest)
    else:
        part = NamedTemporaryFile(dir=directory, suffix=".partial", delete=False)
        sha = sha256()
        try:
            with part, GzipFile(archive, mode="rb") as stream:
                while chunk := stream.read(2 << 20):
                    cancel.check()
                    if part.tell()+len(chunk) > raw_size:
                        raise ValueError("解压容量")
                    sha.update(chunk)
                    part.write(chunk)
                if part.tell() != raw_size or sha.hexdigest() != raw_digest:
                    raise ValueError("缓存校验")
            cancel.check()
            if not path.exists():
                part_path = Path(part.name)
                part_path.replace(path)
            else:
                check(path, raw_size, raw_digest)
        finally:
            (directory/part.name).unlink(missing_ok=True)
    cancel.check()
    return SourceSet.local(path, limits=Limits(max_bytes=raw_size, decoded_bytes=decoded_bytes))


def _edlow_volume(root=None):
    """仅在本机校验原始三维浮点文件，逐层访问，不创建整卷数组。"""
    from pathlib import Path

    directory = "data/medical/edlow/v2"
    folder = (Path.cwd() if root is None else Path(root)).resolve()/directory
    name = "Acquired_FA25_100um.nii.gz"

    def source(cancel):
        return _research_cache(folder, name, 8271212245,
                               "4668f0a5a73982f7bb65e14ff55d06b7009cc2e00de8f250fb8e93d18b715051",
                               9575298448,
                               "250a9dd11d8a8305b8a0fc8e92e39107261bbe1d4c09a89b47bbfaf5f8f8f710", cancel)

    return dict(key="axial-100um", path=folder/name, load=source, directory=directory, timeout_ms=300000,
                name=name, title="0.1 mm · 1148 层", url="https://zenodo.org/records/5132897",
                hint=f"将 {name} 放入 {directory}/，首次读取需约 9.6 GB 缓存空间。")


def _edlow_movie(root=None):
    """对已核验的原视频使用逐帧时间与亮度摘要，保留无插值的原始像素网格。"""
    from hashlib import sha256
    from pathlib import Path
    import numpy as np
    from InstructionX_UIKit.medical import FrameRef, Limits, SourceSet

    directory = "data/medical/edlow/v2"
    name = "VIDEO_1_100_MICRON_MRI_ACQUIRED_FA25_AXIAL.mp4"
    folder = (Path.cwd() if root is None else Path(root)).resolve()/directory
    movie = folder/name
    path = folder/".preview"/"axial-1760-y8.bin"
    count = 1170
    plane = 1760*1760
    size = (plane+32)*count
    index_sha = "ae109a28a5261c237905afc25a26284cc2ffc8171b0fd952ade3848adad7a681"

    original_size = 146587234
    original_sha = "2ac394a45d91afb2b4216c6f8fbf34c098a7c06ee34c8ba30852847335ff9a7f"

    def verify(cancel=None):
        if movie.resolve(strict=True) != movie or movie.stat().st_size != original_size:
            raise ValueError("原件大小")
        h = sha256()
        with movie.open("rb") as source:
            while data := source.read(2 << 20):
                if cancel:
                    cancel.check()
                h.update(data)
        if h.hexdigest() != original_sha:
            raise ValueError("原件版本")

    class Movie:
        shape = (count, 1760, 1760)

        def __init__(self, cancel):
            verify(cancel)
            if path.resolve(strict=True) != path or path.stat().st_size != size:
                raise ValueError("缓存大小")
            self.source = SourceSet.local(path, limits=Limits(max_bytes=size, decoded_bytes=plane))
            self.hashes = self.source.read(offset=count*plane, length=count*32, cancel=cancel)
            if sha256(self.hashes).hexdigest() != index_sha:
                raise ValueError("缓存索引")

        def frame(self, point, cancel):
            i = point.number-1
            if not 0 <= i < count or point.ref.fields != (i,):
                raise ValueError("帧号")
            data = self.source.read(offset=i*plane, length=plane, cancel=cancel)
            if sha256(data).digest() != self.hashes[i*32:i*32+32]:
                raise ValueError("帧摘要")
            return FrameRef(point.ref, np.frombuffer(data, np.uint8).reshape(1760, 1760),
                            dimensions=dict(lossy=True, quantitative=False, frame=i+1, modality="MR"),
                            window=(126., 221.), timestamp_ns=point.timestamp_ns)

    return dict(key="edlow-video", path=path, load=Movie, verify=verify, movie=movie, directory=directory,
                original_size=original_size, original_sha=original_sha,
                name=name, count=count, index_sha=index_sha, title="高清轴位视频",
                hint="放入原始视频后运行 tools/prepare_medical_movie.py 生成本地索引。",
                url="https://zenodo.org/records/5132897")


def _mesoscale(root=None):
    """发行方的同一受试者、同一场强、四个回波。保留原始浮点信号和逐回波参数。"""
    import json
    from hashlib import sha256
    from pathlib import Path

    directory = "data/medical/openneuro/ds007418/sub-01/ses-105t/anat"
    folder = (Path.cwd() if root is None else Path(root)).resolve() / directory
    checks = (
        (92241606, "ad3f5b84945080bce5e7938da573820928816932495772b1dd6c166ce6b53691",
         "bd19ffc0a9e041498458c2840571bd0a4da64abdc61d7ec3047174e7741cacfb",
         "5ae26e0584670385e7cbc268fd7f5d20c8a4f1a476e7b2a05098de405a9abe2f"),
        (92246080, "07720970fc56c2a2e6a903324b70ae504cd0c2fd9cdc4fbba5a6cbae1a34b6fb",
         "13935e675142b56d68cf1ef94c83697f982231e877b414ebed4b962d5e09156a",
         "d06cd174c49f2770918f9b0c85b7484640bbc441b351da84e23bcc2fd7bd88d6"),
        (92428880, "6bdd55f6251778ad8ec5d2f41c0f54651fdc09777d75032dd4582e5e6c6a44be",
         "79e4aff5cf6ae656c4519e24f03618344494d2e6229284799ade9c4a783ae914",
         "886b765f91a3587426ed095cdf1507fc4c54c1cd0266c763f7a10600a47e6642"),
        (92178605, "425e800013359a57f0841673f35870ef646914d4bfc062f020edfd3a9f3c6675",
         "bfd38f4cc827546e1579e4901601ce404be286b9294e75de34cebf11d9222723",
         "bcae9f9157bd34da050d48ae5f104cc1746208244def72d3fe9ab10e8f2263d5"),
    )
    keys = [f"sub-01_ses-105t_echo-{n}_part-mag_T2star" for n in range(1, len(checks)+1)]

    def source(cancel):
        echoes = []
        for key, (size, param, digest, raw) in zip(keys, checks):
            cancel.check()
            meta = folder/(key+".json")
            if meta.resolve(strict=True) != meta or meta.stat().st_size > 4096:
                raise ValueError("参数范围")
            data = meta.read_bytes()
            if sha256(data).hexdigest() != param:
                raise ValueError("参数版本")
            source = _research_cache(folder, key+".nii.gz", size, digest, 352+360*480*256*4,
                                     raw, cancel, decoded_bytes=360*480*256*4)
            echoes.append((source, float(json.loads(data)["EchoTime"])*1000))
        return echoes

    return dict(key="ds007418", path=folder/(keys[-1]+".nii.gz"), load=source, directory=directory,
                name="10.5 T 四组原始幅度 .nii.gz 和 .json", title="0.5 mm · 四回波",
                url="https://openneuro.org/datasets/ds007418/versions/1.0.5")


def _openneuro(root=None):
    """按发布版本和摘要读取同一次静息态扫描，只从本地打开。"""
    from hashlib import sha256
    from pathlib import Path
    from InstructionX_UIKit.medical import SourceSet

    directory = "data/medical/openneuro/ds006926/1.0.0/sub-a01/func"
    folder = (Path.cwd() if root is None else Path(root)).resolve() / directory
    checks = (
        ("2f52e980a705d2ccb23a278e1e068dbfc459930115bccc853d45dfba6bf58daa",
         "20ceffb13b1857953dbe0388365f9b0e0cef390bd477f1ac173a928b83a8332d"),
        ("400878ee30a9328a0075b99d94d97cf4e28cc2e040921d2dd2d8f80e9345a8e1",
         "f520c50d633a82213eeeb81c3b63a2d6f26627cba484775295ee7397cebedaf8"),
        ("8012aedeb6f6e2fa8bb3f3bbd756f0c58175294b7f1707366d1b52df344c9d73",
         "a6909c6974eaaed3b0c9f91ead028b05fd8bdbff828541a2a9c7f545adf8be9a"),
    )
    keys = [f"sub-a01_task-rest_acq-tr1800_echo-{n}_part-mag_bold" for n in range(1, len(checks)+1)]

    def source(cancel):
        verified = {}
        for key, digests in zip(keys, checks):
            for suffix, digest in zip((".json", ".nii.gz"), digests):
                cancel.check()
                path = folder / (key+suffix)
                if path.resolve(strict=True) != path or path.stat().st_size > 64 << 20:
                    raise ValueError("文件范围")
                data = path.read_bytes()
                if sha256(data).hexdigest() != digest:
                    raise ValueError("版本不符")
                verified[key+suffix] = data
        return SourceSet(verified)

    return dict(key="ds006926", title="静息态 · 200 帧", path=folder/(keys[0]+".nii.gz"), load=source, directory=directory,
                name="静息态 3 组回波的 .nii.gz 与 .json",
                url="https://openneuro.org/datasets/ds006926/versions/1.0.0")


def _functional_mr(source, token, cancel):
    """核实同次记录内的影像尺寸、空间、采样周期和回波标签。自选数据只读单文件。"""
    import json
    import numpy as np
    from InstructionX_UIKit.medical import read_nifti

    if token.source_id == "ds007418":
        from dataclasses import replace
        from InstructionX_UIKit.medical import open_nifti
        study = []
        for i, (item, echo) in enumerate(source):
            scan = open_nifti(item, token, key=f"echo-{i+1}", cancel=cancel)
            # 这组文件的空间单位标志缺失。仅对已逐份核验的原件采用其 0.5 mm 采样说明。
            matrix = scan.geometry.affine
            if (scan.shape != (256, 480, 360) or scan.dimensions["selected"] != "qform"
                    or scan.dimensions["units"] != 0 or matrix is None
                    or not np.allclose(np.linalg.norm(matrix[:3, :3], axis=0), .5)
                    or study and not np.allclose(matrix, study[0][0].geometry.affine, atol=.0001)):
                raise ValueError("采样空间")
            space = replace(scan.geometry, unit="mm", calibration="OpenNeuro ds007418 1.0.5")
            scan = replace(scan, geometry=space)
            study.append((scan, echo, None))
        return study

    study = []
    names = [n for n in source.names if n.endswith(".nii.gz")] if token.source_id == "ds006926" else [source.primary]
    for i, name in enumerate(names):
        cancel.check()
        vol = read_nifti(source, token, name=name, key=f"series-{i}", cancel=cancel)
        if vol.voxels.ndim != 4 or vol.dimensions["conflict"]:
            raise ValueError("需要明确空间的四维体")
        interval = vol.dimensions.get("interval_ns")
        echo = None
        if token.source_id == "ds006926":
            sidecar = json.loads(source.read(name[:-7]+".json", cancel=cancel))
            echo = float(sidecar["EchoTime"])*1000
            period = round(float(sidecar["RepetitionTime"])*1.e9)
            if not interval or abs(interval-period) > 1000 or not vol.geometry.calibrated:
                raise ValueError("时基或空间不明")
            interval = period
        if study and (study[0][0].voxels.shape != vol.voxels.shape or study[0][2] != interval or
                      not np.allclose(study[0][0].geometry.affine, vol.geometry.affine, atol=.0001)):
            raise ValueError("序列不一致")
        study.append((vol, echo, interval))
    return study


def _functional_plane(volume, index, z, interval, *, cancel=None):
    """取一张真实切片，零基列行坐标以本层的原始位置为原点。"""
    from dataclasses import replace
    from InstructionX_UIKit.medical import FrameRef, NiftiSlices

    if isinstance(volume, NiftiSlices):
        import numpy as np
        frame = volume.frame(z, cancel=cancel)
        if volume.ref.token.source_id == "axial-100um":
            # 只设置这份已校验示例的显示对比度，换层期间保持固定，不改动原始浮点值。
            return replace(frame, dimensions=dict(frame.dimensions, modality="MR"), window=(2625000., 3650000.))
        if volume.ref.token.source_id != "ds007418":
            return frame
        high = float(np.percentile(frame.pixels, 99.85))
        return replace(frame, dimensions=dict(frame.dimensions, modality="MR"),
                       window=((high+1.)*.5, high+1.) if high > 0 else None)

    plane = volume.geometry
    if plane.calibrated:
        transform = plane.affine.copy()
        transform[:3, 3] = plane.to_world((0, 0, z))
        plane = replace(plane, affine=transform)
    ref = replace(volume.ref, fields=(index, z))
    return FrameRef(ref, volume.voxels[index, z], plane, dict(frame=index+1, layer=z+1, modality="MR" if volume.ref.token.source_id == "ds006926" else ""),
                    slope=volume.slope, intercept=volume.intercept, unit=volume.unit,
                    timestamp_ns=index*interval if interval else None)


def medical_frame_navigator(parent=None, *, root=None):
    """浏览高清轴位视频、按层号查看结构像，或选择静息态数据播放同层时间序列。

    拖动缩略条或按左右键逐帧定位，在时间序列中按 I 和 O 设置循环两端，空格播放或暂停。

    视频仅限校验通过的轴位 MR 示例或 DICOM 超声。也可打开三维 .nii 或四维 NIfTI。空间层只读取当前切片及缩略图，切换文件会关闭旧解码器。
    """
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from InstructionX_UIKit.medical import (
        FrameNavigator, FramePoint, ImageViewport, OrientationLayer, VideoTrack, frame_image,
    )
    from InstructionX_UIKit.theme import T

    class Panel(QWidget):
        def __init__(self, owner):
            super().__init__(owner)
            self.image = ImageViewport(self, controls=False)
            self.image.set_controls(False, captions=True)
            self.orientation = OrientationLayer(self.image, ruler=False)
            self.image.set_interpolation(True)
            self.nav = FrameNavigator(self)
            self.nav.setAccessibleName("影像时间轴")
            self.nav.frame_requested.connect(self.select)
            self.nav.cursor_changed.connect(self.align)
            self.nav.playback_changed.connect(self.playback)
            self.loader = _plane_loader(self, self.display)
            self.volume = self.initial = None
            self.points = []
            self.image.frame_requested.connect(self.get_frame)
            self.image.frame_changed.connect(self.sync)
            self.frames = []
            self.video = self.waiting = None
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(T("layout.inline.gap"))
            layout.addWidget(self.image, 1)
            layout.addWidget(self.nav)

        def close_video(self):
            self.waiting = None
            if self.video is not None:
                self.video.close()
                self.video.deleteLater()
                self.video = None

        def read_video(self, request):
            self.waiting = request
            if self.isVisible():
                self.video.request(request)

        def decoded(self, ticket, frame):
            req = self.waiting
            if (self.sender() is not self.video or req is None or ticket != req["ticket"]
                    or frame.ref != req["ref"]):
                return
            self.waiting = None
            self.display(req, frame)
            if self.image.frame is frame and req["index"] % max(1, (len(self.points)+31)//32) == 0:
                from PySide6.QtCore import Qt
                thumb = frame_image(frame).scaled(256, 192, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self.nav.set_thumbnail(frame.ref, thumb)

        def failed(self, ticket, reason):
            req = self.waiting
            if self.sender() is not self.video or req is None or ticket != req["ticket"]:
                return
            self.waiting = None
            self.nav.clear()
            self.image.clear()
            self.image.set_texts({"empty": "此设备无法解码所选视频，请检查媒体格式或切换文件。"})
            self.close_video()
            self.volume = None
            self.points = []

        def select(self, request):
            index = request["index"]
            if self.video and (self.image.frame_index != index or self.image.frame is None):
                self.read_video(request)
                return
            if self.volume and request["ref"].token.source_id == "edlow-video" and (
                    self.image.frame_index != index or self.image.frame is None):
                movie, point = self.volume, self.points[index]
                self.loader.submit(request, lambda cancel: movie.frame(point, cancel))
                return
            if self.image.frame_index != index or self.image.frame is None:
                self.image.set_frame_index(index)
            if self.image.frame:
                self.nav.present_frame(request["ticket"], self.image.frame.ref)

        def playback(self, state):
            if self.points and (self.video or self.points[0].ref.token.source_id == "edlow-video"):
                if state["mode"] == "file" and state["displayed"] and not state["pending"]:
                    self.loader.clear()
                    if self.video:
                        self.video.cancel()
                        self.waiting = None
                    if state["cursor"] != state["displayed"].number:
                        self.nav.seek(state["displayed"].number)

        def align(self, event):
            state = self.nav.state()
            if ((self.volume or self.video) and not state["pending"] and state["displayed"] and
                    self.image.frame_index != state["displayed"].number-1):
                self.image.set_frame_index(state["displayed"].number-1)

        def sync(self, event):
            if not self.nav.state()["newest"]:
                return
            if event["ref"] and self.nav.state()["cursor"] != event["index"]+1:
                self.nav.seek(event["index"]+1)
            req = self.nav.state()["pending"]
            if req and req["index"] == event["index"] and event["state"] != "reading":
                self.nav.present_frame(req["ticket"], event["ref"])

        def get_frame(self, request):
            i = request["index"]
            if self.video:
                self.read_video(request)
                return
            if not self.volume:
                self.image.present_frame(request["ticket"], self.frames[i])
                return
            if self.initial and self.initial.ref == request["ref"]:
                frame, self.initial = self.initial, None
                self.display(request, frame)
                return
            source = self.volume
            if request["ref"].token.source_id == "edlow-video":
                point = self.points[i]
                self.loader.submit(request, lambda cancel: source.frame(point, cancel))
            else:
                self.loader.submit(request, lambda cancel: _functional_plane(source, 0, i, None, cancel=cancel))

        def display(self, request, frame):
            if "point" in request:
                pending = self.nav.state()["pending"]
                if not pending or pending["ticket"] != request["ticket"] or pending["ref"] != request["ref"]:
                    return
                if frame is None:
                    self.nav.present_frame(request["ticket"], None)
                    self.nav.freeze()
                    self.image.clear()
                    self.image.set_texts({"empty": "帧校验失败，请检查本地索引并重新读取。"})
                    self.nav.clear()
                    return
                self.image.set_frame_index(request["index"], prepared=frame)
            else:
                self.image.present_frame(request["ticket"], frame)

        def hideEvent(self, event):
            if self.video:
                self.video.cancel()
            self.loader.suspend()
            super().hideEvent(event)

        def showEvent(self, event):
            super().showEvent(event)
            if self.video and self.waiting:
                self.read_video(self.waiting)
            self.loader.dispatch()

    def filmstrip(movie, token, cancel):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QImage
        from InstructionX_UIKit.medical import DocumentRef

        def point(i):
            # 该原片的 stts 为 1170 × 1024 / 15360，逐帧 PTS 已核对。时间表示视频播放。
            ref = DocumentRef(token, "axial", parser="H.264", fields=(i,))
            start = round(i*1_000_000_000/15)
            return FramePoint(ref, i+1, start, round((i+1)*1_000_000_000/15)-start)

        points = [point(i) for i in range(movie.shape[0])]
        middle = len(points)//2
        initial = movie.frame(points[middle], cancel)
        previews = {}
        for i in range(0, len(points), (len(points)+31)//32):
            f = movie.frame(points[i], cancel)
            a = f.pixels
            previews[i] = QImage(a.data, a.shape[1], a.shape[0], a.strides[0], QImage.Format_Grayscale8).scaled(
                256, 192, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        return points, movie, initial, previews, None, []

    def load(source, token, cancel):
        if token.source_id in ("manual", "axial-video"):
            from hashlib import sha256
            from InstructionX_UIKit.medical import SourceSet, is_dicom, open_dicom_video, open_video, read_dicom
            header = source.prefix()
            if is_dicom(header):
                doc = read_dicom(source, cancel=cancel)
                if doc.value(0x00080060) != "US":
                    raise ValueError("帧导航只接受超声视频")
                return open_dicom_video(doc, token, cancel=cancel)
            if header[4:8] == b"ftyp" or token.source_id == "axial-video":
                if source.size() != movie["original_size"]:
                    raise ValueError("示例视频大小不符")
                raw = source.read(cancel=cancel)
                if sha256(raw).hexdigest() != movie["original_sha"]:
                    raise ValueError("示例视频版本不符")
                # 解码已核验的同一批字节，防止路径被替换后再次读取。
                return open_video(SourceSet({"axial": raw}), token, key="local-video", cancel=cancel)
        if token.source_id == "edlow-video":
            return filmstrip(source, token, cancel)
        volume = echo = None
        if token.source_id == "ds007418":
            volume, echo, _ = _functional_mr(source, token, cancel)[0]
        elif token.source_id == "axial-100um" or (
                token.source_id == "manual" and source.primary.lower().endswith(".nii")):
            from InstructionX_UIKit.medical import open_nifti
            volume = open_nifti(source, token, cancel=cancel)
            if volume.dimensions["conflict"]:
                raise ValueError("空间定义不一致")
            if len(volume.shape) != 3:
                volume = None
        if volume is not None:
            from dataclasses import replace
            from PySide6.QtCore import Qt
            count = volume.shape[0]
            initial = count//2
            points = [FramePoint(replace(volume.ref, fields=(i,)), i+1) for i in range(count)]
            start = _functional_plane(volume, 0, initial, None, cancel=cancel)
            previews = {}
            for i in range(0, count, max(1, (count+31)//32)):
                cancel.check()
                frame = start if i == initial else _functional_plane(volume, 0, i, None, cancel=cancel)
                previews[i] = frame_image(frame).scaled(256, 192, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            return points, volume, start, previews, echo, []
        volume, echo, interval = _functional_mr(source, token, cancel)[0]
        z = volume.voxels.shape[1]//2
        count = len(volume.voxels)
        if count*volume.voxels[0, z].nbytes > 128 << 20:
            raise ValueError("预览容量")
        frames = []
        previews = {}
        for i in range(count):
            cancel.check()
            frame = _functional_plane(volume, i, z, interval)
            frames.append(frame)
            if i % max(1, count//32) == 0:
                previews[i] = frame_image(frame)
        points = [FramePoint(f.ref, i+1, f.timestamp_ns, interval) for i, f in enumerate(frames)]
        return points, None, None, previews, echo, frames

    def apply(panel, data):
        panel.close_video()
        panel.loader.clear()
        panel.nav.clear()
        panel.image.clear()
        panel.frames = []
        panel.volume = panel.initial = None
        panel.points = []
        panel.image.set_texts({})
        if not data:
            return
        if isinstance(data, VideoTrack):
            from InstructionX_UIKit.medical import VideoFrameReader
            panel.video = VideoFrameReader(data, panel)
            panel.points = data.points
            panel.video.frame_ready.connect(panel.decoded)
            panel.video.failed.connect(panel.failed)
            panel.nav.set_texts({})
            panel.nav.setAccessibleName("影像时间轴")
            title = "DICOM 视频" if data.points[0].ref.parser == "DICOM" else "MP4"
            panel.image.set_sequence([p.ref for p in data.points], title=title)
            if panel.video is not None:
                panel.nav.set_document(data.points)
            return f"{title} · {data.codec} · {data.width} × {data.height} · {len(data.points)} 帧 · 仅供浏览"
        points, panel.volume, panel.initial, previews, echo, panel.frames = data
        panel.points = points
        movie = points[0].ref.token.source_id == "edlow-video"
        spatial = panel.volume is not None and not movie
        panel.nav.set_texts({"navTitle": "空间层", "navOrdinal": "按层号", "frameIndex": "层 {number}",
                             "frames": "{count} 层", "navPrev": "上一层", "navNext": "下一层"}
                            if spatial else {})
        panel.nav.setAccessibleName("空间切层" if spatial else "影像时间轴")
        initial = len(points)//2 if panel.volume else len(points)//3
        title = f"MR  /  TE {echo:g} ms" if echo else "NIfTI"
        panel.image.set_sequence([p.ref for p in points], index=initial, title="7 T MR  /  轴位视频" if movie else title)
        panel.nav.set_document(points, current=initial+1)
        if len(points) > 4 and panel.nav.state()["timed"]:
            panel.nav.set_loop(1+len(points)//5, len(points)*4//5)
        for i, image in previews.items():
            panel.nav.set_thumbnail(points[i].ref, image)
        if movie:
            return "1760 × 1760 · 15 帧/秒 · 空格播放 · 时间为轴位浏览进度"
        if panel.volume:
            nz, ny, nx = panel.volume.shape
            return f"{nx} × {ny} · {nz} 个空间层 · 滚轮换层 · Ctrl + 滚轮缩放"
        if len(points) <= 64:
            return f"{len(points)} 帧 · 方向键逐帧检查"
        if panel.nav.state()["timed"]:
            return f"{len(points)} 帧 · 空格播放 · I 和 O 设置循环区间"
        return "无可靠时基，仅按编号定位。"

    movie = _edlow_movie(root)
    if not movie["path"].is_file():
        def original(cancel):
            from InstructionX_UIKit.medical import SourceSet
            cancel.check()
            path = movie["movie"]
            if path.resolve(strict=True) != path:
                raise ValueError("目录不符")
            return SourceSet.local(path)
        movie = dict(movie, key="axial-video", path=movie["movie"], load=original,
                     hint="请放入轴位 MR 原始 MP4 文件，或选择超声与 NIfTI 数据。")

    return _file_example(parent, Panel, load, apply, prompt="打开轴位 MR、超声或 NIfTI",
                         sample=(movie, _edlow_volume(root), dict(_mesoscale(root), title="0.5 mm · 空间层"),
                                 _openneuro(root)))


def medical_dimension_selector(parent=None, *, root=None):
    """用同次采集的不同回波和切层选择原始影像，四维数据还可切换时相。

    拖动空间层，切换回波。矩阵可交换行列，点击可用格同时改变两项。

    宿主先核对索引修订和帧引用，再把读回的切片交给左侧视口，未提供的维度不补值。
    """
    from PySide6.QtWidgets import QBoxLayout, QWidget
    from InstructionX_UIKit.medical import (
        DimensionAxis, DimensionIndex, DimensionSelector, ImageViewport, OrientationLayer,
    )
    from InstructionX_UIKit.theme import T

    class Panel(QWidget):
        def __init__(self, owner):
            super().__init__(owner)
            self.image = ImageViewport(self, controls=False)
            self.image.set_controls(False, captions=True)
            self.image.set_interpolation(True)
            self.orientation = OrientationLayer(self.image, ruler=True)
            self.selector = DimensionSelector(self)
            self.loader = _plane_loader(self, self.display)
            self.selector.index_changed.connect(self.locate)
            self.study = None
            self.body = QBoxLayout(QBoxLayout.LeftToRight, self)
            self.body.setContentsMargins(0, 0, 0, 0)
            self.body.setSpacing(T("layout.inline.gap"))
            self.body.addWidget(self.image, 1)
            self.body.addWidget(self.selector, 1)

        def resizeEvent(self, event):
            self.body.setDirection(QBoxLayout.TopToBottom if self.width() < T("breakpoint.sm")
                                   else QBoxLayout.LeftToRight)
            super().resizeEvent(event)

        def locate(self, event):
            pos = event["indices"]
            volume, echo, period = self.study[pos.get("echo", 0)]
            if volume.ref.token.source_id == "ds007418":
                self.image.clear()
                self.loader.submit(event, lambda cancel: _functional_plane(
                    volume, 0, pos["layer"], period, cancel=cancel))
            else:
                self.display(event, _functional_plane(volume, pos["time"], pos["layer"], period))

        def display(self, event, frame):
            if not self.selector.accepts(event):
                return
            if frame is None or frame.ref != event["ref"]:
                self.image.clear()
                self.image.set_texts({"empty": "无法读取所选层，请核对文件。"})
                return
            echo = self.study[event["indices"].get("echo", 0)][1]
            title = f"MR  /  TE {echo:g} ms" if echo else "NIfTI"
            self.image.set_document(frame, title=title)

        def hideEvent(self, event):
            self.loader.suspend()
            super().hideEvent(event)

        def showEvent(self, event):
            super().showEvent(event)
            self.loader.dispatch()

    def load(source, token, cancel):
        from dataclasses import replace
        study = _functional_mr(source, token, cancel)
        volume, _, dt = study[0]
        timed = token.source_id != "ds007418"
        nt, nz = volume.voxels.shape[:2] if timed else (1, volume.shape[0])
        axes = []
        if timed:
            time = [f"{t*dt/1e9:g}" if dt else str(t+1) for t in range(nt)]
            axes.append(DimensionAxis("time", time, "采集时间" if dt else "时相", "s" if dt else ""))
        if len(study) > 1:
            axes.append(DimensionAxis("echo", [f"{te:g}" for _, te, _ in study], "回波时间", "ms"))
        axes.append(DimensionAxis("layer", [str(z+1) for z in range(nz)], "空间层", spatial=True))
        records = {}
        for e, (vol, _, _) in enumerate(study):
            for t in range(nt):
                cancel.check()
                for z in range(nz):
                    key = ((t,) if timed else ()) + ((e,) if len(study) > 1 else ()) + (z,)
                    records[key] = replace(vol.ref, fields=(t, z) if timed else (z,))
        return study, DimensionIndex(axes, records, revision=1)

    def apply(panel, data):
        panel.loader.clear()
        panel.study = None
        panel.selector.clear()
        panel.image.clear()
        if not data:
            return
        panel.study, index = data
        start = {a.key: len(a.labels)//2 for a in index.axes}
        name = "多回波 MR" if len(panel.study) > 1 else "NIfTI"
        panel.selector.set_document(index, current=start, title=name)
        if panel.study[0][0].ref.token.source_id == "ds007418":
            return "10.5 T · 360 × 480 原始像素 · 256 层 × 4 回波 · 0.5 mm 等体素"
        return f"{len(index.records):,} 个可用组合 · 矩阵方向键跳过不可用位置"

    return _file_example(parent, Panel, load, apply, prompt="打开四维 NIfTI",
                         sample=(_mesoscale(root), _openneuro(root)))


def medical_transfer_function(parent=None, *, root=None):
    """在直方图上调整不透明度和颜色，实时观察三维体绘制。

    双击曲线区或颜色条添加节点，拖动已有手柄，按 Delete 删除内点。翻页键选择前后节点。按 Ctrl+Z 撤销一次完整拖动。三维预览可用中键旋转、Shift 或 Ctrl 加中键平移，滚轮围绕光标缩放。

    示例使用首回波原始体，直方图显示非零信号。也可选择自有三维标量 NIfTI、NRRD 或 MetaImage 文件。
    """
    from dataclasses import replace
    import numpy as np
    from InstructionX_UIKit.medical import (
        TransferFunctionEditor, TransferCurve, read_nifti, read_nrrd, read_metaimage,
    )
    from InstructionX_UIKit.theme import T

    def load(source, token, cancel):
        if token.source_id == "ds007418":
            scan = _functional_mr(source, token, cancel)[0][0]
            raw = read_nifti(source[0][0], token, key="echo-1", cancel=cancel)
            vol = replace(raw, geometry=scan.geometry)
        else:
            name = source.primary.lower()
            read = read_nrrd if name.endswith((".nrrd", ".nhdr")) else (
                read_metaimage if name.endswith((".mha", ".mhd")) else read_nifti)
            vol = read(source, token, cancel=cancel)
        if vol.voxels.ndim != 3:
            raise ValueError("请指定三维标量体")
        domain = None
        for layer in vol.voxels:
            cancel.check()
            values = layer[np.isfinite(layer)]
            if values.size:
                lo, hi = float(values.min()), float(values.max())
                domain = (lo, hi) if domain is None else (min(domain[0], lo), max(domain[1], hi))
        if not domain or domain[0] >= domain[1]:
            raise ValueError("没有可浏览的输入域")
        low, high = sorted(v*vol.slope+vol.intercept for v in domain)
        if token.source_id == "ds007418":
            # 只改变初始显示域，饱和信号计入末桶；体和原始采样均不改写。
            low, high = 0., .0022
        counts = np.zeros(4096, dtype=np.int64)
        for layer in vol.voxels:
            cancel.check()
            values = layer.astype(float)*vol.slope+vol.intercept
            values = values[(values != 0.) & np.isfinite(values)]
            counts += np.histogram(np.clip(values, low, high), bins=len(counts), range=(low, high))[0]
        return vol, counts, (low, high)

    def apply(view, result):
        if not result:
            view.clear()
            return
        volume, counts, domain = result
        example = volume.ref.token.source_id == "ds007418"
        curve = None
        if example:
            curve = TransferCurve(tuple((x, T("color.medical."+role), opacity)
                                        for x, role, opacity in (
                (0., "image", 0.), (.108, "scope", 0.), (.244, "volumeLow", .014),
                (.50, "volumeMid", .16), (.75, "volumeHigh", .65), (1., "enamel", 1.))))
        view.set_histogram(counts, domain, volume=volume, curve=curve,
                           title="MR · 10.5 T" if example else "", selected=3)
        if example:
            view.preview().set_camera(angles=(-22, 0, 36), perspective=False, zoom=1.26)
            view.preview().set_sampling(shading=False)
            view.preview().set_opacity(.58)
        shape = " × ".join(map(str, volume.voxels.shape[::-1]))
        return shape+"  ·  4096 桶非零信号"+("  ·  末桶含超出显示域的值" if example else "")

    return _file_example(parent, TransferFunctionEditor, load, apply, gpu=True,
                         prompt="选择体数据", sample=_mesoscale(root))


def _pair_inputs(source, token, cancel):
    """从核实的多回波取首、末两个回波，或从用户明确选择的文件夹独立读取两份影像。"""
    from InstructionX_UIKit.medical import read_nifti
    if token.source_id == "ds007418":
        study = _functional_mr(source, token, cancel)
        return study[0], study[-1], True
    names = sorted(n for n in source.names if n.lower().endswith((".nii", ".nii.gz")))
    if len(names) != 2:
        raise ValueError("请在授权目录内只放两份 NIfTI")
    result = []
    for i, name in enumerate(names):
        volume = read_nifti(source, token, key=f"image-{i}", name=name, cancel=cancel)
        if volume.voxels.ndim != 3:
            raise ValueError("需要三维标量体")
        result.append((volume, None, None))
    return *result, False


def _paired_slice(data, index, cancel):
    """两张图作为同一次请求发布，用户目录中的两份体仅并排浏览。"""
    from dataclasses import replace
    from InstructionX_UIKit.medical import FrameRef

    result = []
    for volume, echo, _ in data[:2]:
        cancel.check()
        if data[2]:
            frame = _functional_plane(volume, 0, index, None, cancel=cancel)
        else:
            z = min(index, volume.voxels.shape[0]-1)
            plane = volume.geometry
            if plane.affine is not None:
                aff = plane.affine.copy()
                aff[:3, 3] += aff[:3, 2]*z
                plane = replace(plane, affine=aff)
            ref = replace(volume.ref, fields=(z,))
            frame = FrameRef(ref, volume.voxels[z], plane, volume.dimensions, unit=volume.unit,
                             slope=volume.slope, intercept=volume.intercept)
        result.append(frame)
    return tuple(result)


def medical_fusion(parent=None, *, root=None):
    """用两组回波核对融合、棋盘、叠色和局部透镜。

    拖动圆内移动透镜，拖动圈边改变半径。滑块逐层异步读取原始幅度。中键拖动平移，滚轮缩放。

    示例由宿主核对四个原文件和采样矩阵后指定同一网格。取消勾选只并排展示。用户目录内两份 NIfTI 未提供变换时只独立查看。
    """
    import numpy as np
    from PySide6.QtCore import Qt, QSignalBlocker
    from PySide6.QtGui import QPixmap
    from PySide6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QLabel, QBoxLayout
    from InstructionX_UIKit.components import Button, SegmentedControl, Slider, CheckBox
    from InstructionX_UIKit.medical import ImageViewport, FusionLayer, SpatialMapping, frame_image
    from InstructionX_UIKit.theme import T, set_font, set_property

    class Panel(QWidget):
        def __init__(self, owner):
            super().__init__(owner)
            self.study = self.pair = None
            self.loader = _plane_loader(self, self.receive)
            self.serial = 0
            body = QVBoxLayout(self)
            body.setContentsMargins(0, 0, 0, 0)
            body.setSpacing(T("layout.inline.gap"))
            top = QHBoxLayout()
            body.addLayout(top)
            self.head = QLabel("双序列融合", self)
            set_font(self.head, "title.md", "bold")
            top.addWidget(self.head)
            self.state = QLabel(self)
            set_property(self.state, "role", "secondary")
            top.addWidget(self.state)
            top.addStretch()
            self.modes = SegmentedControl(["叠色", "混合", "棋盘格", "局部透镜"], current=3, size="sm", parent=self)
            top.addWidget(self.modes)
            reset = Button("复位", size="sm", parent=self)
            top.addWidget(reset)
            self.body = QHBoxLayout()
            self.body.setSpacing(T("layout.inline.gap"))
            body.addLayout(self.body, 1)
            self.images = QHBoxLayout()
            self.images.setSpacing(T("space.1"))
            self.body.addLayout(self.images, 1)
            self.views = [ImageViewport(self, controls=False) for _ in range(2)]
            for image in self.views:
                image.set_interpolation(True)
                self.images.addWidget(image, 1)
            self.layer = FusionLayer(self.views[0], mode="lens", opacity=1.)
            self.layer.set_lens((.58, .48), radius=104)
            self.side = QWidget(self)
            self.body.addWidget(self.side)
            options = QVBoxLayout(self.side)
            gap = T("layout.inline.gap")
            options.setContentsMargins(gap, gap, gap, gap)
            options.setSpacing(gap)
            title = QLabel("叠加图层", self.side)
            set_font(title, "md", "semibold")
            options.addWidget(title)
            self.cards, self.names, self.pictures = [], [], []
            for key in ("A", "B"):
                card = QWidget(self.side)
                row = QHBoxLayout(card)
                row.setContentsMargins(0, 0, 0, 0)
                photo = QLabel(card)
                photo.setFixedSize(56, 62)
                row.addWidget(photo)
                text = QLabel(key, card)
                row.addWidget(text, 1)
                self.pictures.append(photo)
                self.names.append(text)
                self.cards.append(card)
                options.addWidget(card)
            options.addStretch()
            self.details = []
            self.sliders = []
            for name, a, b, value in (("B 层不透明度", 0, 100, 100), ("透镜半径", 12, 260, 104),
                                      ("层号", 1, 256, 118)):
                detail = QLabel(name, self.side)
                slider = Slider(minimum=a, maximum=b, value=value, parent=self.side)
                slider.setAccessibleName(name)
                self.details.append(detail)
                self.sliders.append(slider)
                options.addWidget(detail)
                options.addWidget(slider)
            self.lock = CheckBox("锁定已核对的采样网格", parent=self.side)
            options.addWidget(self.lock)
            self.lock.toggled.connect(self.link)
            self.modes.currentChanged.connect(self.blend)
            self.sliders[0].valueChanged.connect(self.blend)
            self.sliders[1].valueChanged.connect(self.radius)
            self.sliders[2].valueChanged.connect(self.request)
            self.layer.blend_changed.connect(self.describe)
            reset.clicked.connect(self.reset)
            self.install(None)

        def resizeEvent(self, event):
            super().resizeEvent(event)
            w = self.width()
            self.head.setVisible(w >= 576)
            self.state.setVisible(w >= 690)
            compact = w < 646
            self.body.setDirection(QBoxLayout.TopToBottom if compact else QBoxLayout.LeftToRight)
            self.images.setDirection(QBoxLayout.TopToBottom if w < 570 else QBoxLayout.LeftToRight)
            for card in self.cards:
                card.setVisible(not compact)
            self.side.setMinimumWidth(0 if compact else 222)

        def clear(self):
            self.install(None)

        def install(self, study):
            self.loader.clear()
            self.serial += 1
            self.study, self.pair = study, None
            self.layer.clear()
            for i, view in enumerate(self.views):
                view.clear()
                self.pictures[i].clear()
                self.names[i].setText(("A", "B")[i])
            self.lock.setEnabled(bool(study and study[2]))
            with QSignalBlocker(self.lock):
                self.lock.setChecked(bool(study and study[2]))
            self.sliders[2].setEnabled(bool(study))
            self.details[2].setText("层号")
            self.link()
            if study:
                depth = 256 if study[2] else max(s[0].voxels.shape[0] for s in study[:2])
                with QSignalBlocker(self.sliders[2]):
                    self.sliders[2].setMaximum(depth)
                    self.sliders[2].setValue(118 if study[2] else max(1, depth//2))
                self.request()
                return "四回波原始采样网格  ·  拖动透镜或边缘手柄" if study[2] else "未提供配准变换，只并排显示。"

        def request(self, *_):
            if self.study:
                n, study = self.sliders[2].value()-1, self.study
                self.loader.submit((n, self.serial), lambda cancel: _paired_slice(study, n, cancel))

        def receive(self, request, pair):
            n, generation = request
            if generation != self.serial or not self.study:
                return
            if pair is None:
                self.install(None)
                self.state.setText("读取失败")
                return
            self.pair = pair
            for i, (f, view) in enumerate(zip(pair, self.views)):
                title = "AB"[i]
                if self.study[2]:
                    title += f"  ·  TE {self.study[i][1]:.2f} ms"
                last = view.view_state() if view.frame else None
                view.set_document(f, title=title)
                if last:
                    view.set_view(**{k: last[k] for k in ("pan", "rotation", "flip", "zoom")})
                self.names[i].setText(title+"\n"+("基准序列" if i == 0 else "叠加序列"))
                ratio = self.pictures[i].devicePixelRatioF()
                thumb = QPixmap.fromImage(frame_image(f)).scaled(
                    self.pictures[i].size()*ratio, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                thumb.setDevicePixelRatio(ratio)
                self.pictures[i].setPixmap(thumb)
            self.details[2].setText(f"已显示层    {n+1} / {self.sliders[2].maximum()}")
            self.link()

        def link(self, *_):
            ok = bool(self.pair and self.study[2] and self.lock.isChecked())
            mapping = None
            if ok:
                a, b = self.pair
                mapping = SpatialMapping(a.ref, b.ref, np.eye(4), self.serial, confirmed=True)
                self.layer.set_document(b, mapping, title="B  ·  TE "+f"{self.study[1][1]:.2f} ms")
                ok = self.layer.available
            else:
                self.layer.clear()
            self.views[1].setVisible(bool(self.pair and not ok))
            self.modes.setEnabled(ok)
            self.sliders[0].setEnabled(ok)
            self.state.setText("已核对同次采样网格" if ok else "独立查看" if self.pair else "")
            self.blend()

        def blend(self, *_):
            mode = ("tint", "blend", "checker", "lens")[self.modes.current()]
            self.layer.set_blend(mode, opacity=self.sliders[0].value()/100)
            self.sliders[1].setEnabled(self.layer.available and mode == "lens")

        def radius(self, value):
            self.layer.set_lens(radius=value)

        def describe(self, state):
            self.details[0].setText(f"B 层不透明度    {state['opacity']*100:.0f}%")
            self.details[1].setText(f"透镜半径    {state['radius']:.0f} px")
            with QSignalBlocker(self.sliders[1]):
                self.sliders[1].setValue(round(state["radius"]))

        def reset(self):
            self.modes.set_current(3)
            self.sliders[0].setValue(100)
            self.layer.set_lens((.58, .48), radius=104)
            for view in self.views:
                view.reset_view()

        def showEvent(self, event):
            super().showEvent(event)
            self.loader.dispatch()

        def hideEvent(self, event):
            self.loader.suspend()
            super().hideEvent(event)

    return _file_example(parent, Panel, _pair_inputs, Panel.install, directory=True,
                         prompt="选择双体目录", sample=_mesoscale(root))


def _tooth_masks(source, token, cancel):
    """只从校验通过的牙片发布包读取同一版本的原片和标注。"""
    from io import BytesIO
    from zipfile import ZipFile
    import numpy as np
    from InstructionX_UIKit.medical import (
        SourceSet, FrameRef, Segment, Segmentation, DocumentRef, read_photo,
    )

    with ZipFile(BytesIO(_denpar_bytes(source, cancel))) as archive:
        files = {"image.jpg": archive.read("Dataset/Training/Images/503.jpg")}
        for i in range(1, 6):
            name = f"mask{i}.png"
            files[name] = archive.read("Dataset/Training/Masks (Tooth-wise)/503/"+name)
    source = SourceSet(files)
    frame = read_photo(source, token, key="image", name="image.jpg", cancel=cancel)
    shape = frame.pixels.shape[:2]
    source.limits.product(*shape, itemsize=4)
    labels = np.zeros(shape, np.uint8)
    segments = []
    for i in range(1, 6):
        key = f"mask{i}.png"
        plane = read_photo(source, token, key=key, name=key, cancel=cancel)
        a = plane.pixels
        if (a.shape != shape or plane.dimensions["lossy"] or
                not np.all((a == 0) | (a == 255)) or np.any((a > 0) & (labels > 0))):
            raise ValueError("需要与影像同向等大且互不重叠的二值掩膜")
        labels[a > 0] = i
        segments.append(Segment(i, f"掩膜 {i:02}"))
    mask = FrameRef(DocumentRef(token, "labels"), labels)
    return frame, Segmentation(mask, tuple(segments), pixel_reference=frame.ref)


def medical_segmentation(parent=None, *, root=None):
    """在单张牙片上查看原作者的五个逐牙掩膜，可选择分段、填充、轮廓和局部笔刷。

    复选框控制显隐，按钮选择编辑目标。拖动落笔，Ctrl+Z 撤销。画笔直径按屏幕逻辑像素，写入在原图的像素坐标中进行。

    所有修改都留在内存。示例只读取校验通过的牙片原包，选用其中一组牙片和五份二值掩膜。
    """
    from PySide6.QtCore import QSignalBlocker
    from PySide6.QtWidgets import QWidget, QLabel, QVBoxLayout, QHBoxLayout, QBoxLayout
    from InstructionX_UIKit.components import (
        Button, SegmentedControl, Slider, CheckBox, ColorPicker,
    )
    from InstructionX_UIKit.medical import ImageViewport, SegmentationLayer
    from InstructionX_UIKit.theme import T, set_font, set_property

    class Panel(QWidget):
        def __init__(self, parent):
            super().__init__(parent)
            self.original = None
            self.groups = []
            self.controls = []
            body = QVBoxLayout(self)
            body.setContentsMargins(0, 0, 0, 0)
            body.setSpacing(T("layout.inline.gap"))
            top = QHBoxLayout()
            body.addLayout(top)
            self.head = QLabel("分割与轮廓", self)
            set_font(self.head, "title.md", "bold")
            top.addWidget(self.head)
            self.status = QLabel(self)
            set_property(self.status, "role", "secondary")
            top.addWidget(self.status)
            top.addStretch()
            self.style = SegmentedControl(["填充", "轮廓", "填充与轮廓"], current=2, parent=self, size="sm")
            top.addWidget(self.style)
            self.reset = Button("复位", size="sm", parent=self)
            top.addWidget(self.reset)
            self.content = QHBoxLayout()
            self.content.setSpacing(T("layout.inline.gap"))
            body.addLayout(self.content, 1)
            self.image = ImageViewport(self, controls=False)
            self.image.set_interpolation(True)
            self.content.addWidget(self.image, 1)
            self.layer = SegmentationLayer(self.image)
            self.layer.mask_patch_created.connect(self.edited)
            self.layer.edit_rejected.connect(self.failed)
            self.panel = QWidget(self)
            self.content.addWidget(self.panel)
            bar = QVBoxLayout(self.panel)
            gap = T("layout.inline.gap")
            bar.setContentsMargins(gap, gap, gap, gap)
            bar.setSpacing(gap)
            self.counter = QLabel(self.panel)
            set_font(self.counter, "md", "semibold")
            bar.addWidget(self.counter)
            for _ in range(5):
                group = QWidget(self.panel)
                row = QHBoxLayout(group)
                row.setContentsMargins(0, 0, 0, 0)
                check = CheckBox(checked=True, parent=group, size="sm")
                color = ColorPicker(T("color.primary"), size="sm", parent=group, show_text=False)
                button = Button(parent=group, size="sm")
                row.addWidget(check)
                row.addWidget(color)
                row.addWidget(button, 1)
                self.groups.append(group)
                self.controls.append((check, color, button))
                button.clicked.connect(self.select)
                check.toggled.connect(self.toggle)
                color.colorChanged.connect(self.update_color)
                bar.addWidget(group)
            bar.addStretch()
            self.alpha_text = QLabel(self.panel)
            self.alpha = Slider(value=43, parent=self.panel)
            self.alpha.setAccessibleName("填充不透明度")
            bar.addWidget(self.alpha_text)
            bar.addWidget(self.alpha)
            self.tools = SegmentedControl(["画笔", "擦除", "仅查看"], current=2, size="sm", parent=self.panel)
            bar.addWidget(self.tools)
            self.size_text = QLabel(self.panel)
            self.brush = Slider(minimum=2, maximum=144, value=36, parent=self.panel)
            self.brush.setAccessibleName("笔刷直径")
            bar.addWidget(self.size_text)
            bar.addWidget(self.brush)
            buttons = QHBoxLayout()
            bar.addLayout(buttons)
            self.undo, self.redo = (Button(t, size="sm", parent=self.panel) for t in ("撤销", "重做"))
            buttons.addWidget(self.undo)
            buttons.addWidget(self.redo)
            self.undo.clicked.connect(self.layer.undo)
            self.redo.clicked.connect(self.layer.redo)
            self.style.currentChanged.connect(self.display)
            self.tools.currentChanged.connect(self.tool)
            self.brush.valueChanged.connect(self.tool)
            self.alpha.valueChanged.connect(self.display)
            self.reset.clicked.connect(self.restore)
            self.install(None)

        def resizeEvent(self, event):
            super().resizeEvent(event)
            width = self.width()
            self.head.setVisible(width >= 454)
            self.status.setVisible(width >= 616)
            self.content.setDirection(QBoxLayout.TopToBottom if width < 580 else QBoxLayout.LeftToRight)
            self.panel.setMinimumWidth(0 if width < 580 else 248)

        def install(self, data):
            self.original = data
            self.restore()
            if data:
                w, h = data[0].pixels.shape[:2][::-1]
                return f"{w} × {h}  ·  像素对齐  ·  仅在内存编辑，不推断物理尺寸"

        def restore(self):
            self.layer.clear()
            self.image.clear()
            self.status.clear()
            active = self.original is not None
            for w in (self.panel, self.style, self.reset):
                w.setEnabled(active)
            self.style.set_current(2, emit=False)
            self.tools.set_current(2, emit=False)
            self.alpha.setValue(43)
            self.brush.setValue(36)
            self.numbers = []
            if active:
                frame, mask = self.original
                self.layer.set_document(mask)
                self.image.set_document(frame, title="口内片  ·  503" if frame.ref.token.source_id == "denpar" else "")
                self.numbers = [s.number for s in mask.segments]
                for s, (check, color, button) in zip(mask.segments, self.controls):
                    with QSignalBlocker(check), QSignalBlocker(color):
                        check.setChecked(True)
                        check.setAccessibleName("显示"+s.label)
                        color.set_color(self.layer.state()["colors"][s.number])
                        color.setAccessibleName(s.label+"颜色")
                        button.setText(s.label)
            for i, group in enumerate(self.groups):
                group.setVisible(i < len(self.numbers))
            self.display()
            self.tool()
            self.edited()

        def number(self):
            return next(number for number, controls in zip(self.numbers, self.controls) if self.sender() in controls)

        def select(self):
            self.layer.select_segment(self.number())
            self.edited()

        def toggle(self, checked):
            self.layer.set_segment_visible(self.number(), checked)
            self.edited()

        def update_color(self, color):
            self.layer.set_color(self.number(), color)

        def display(self, *_):
            self.layer.set_display(("fill", "outline", "both")[self.style.current()], opacity=self.alpha.value()/100)
            self.alpha_text.setText(f"填充不透明度    {self.alpha.value()}%")
            self.alpha.setEnabled(self.style.current() != 1)

        def tool(self, *_):
            mode = ("paint", "erase", "view")[self.tools.current()]
            self.layer.set_brush(mode, diameter=self.brush.value())
            self.size_text.setText(f"笔刷直径    {self.brush.value()} px")
            self.brush.setEnabled(mode != "view")

        def edited(self, *_):
            state = self.layer.state()
            for n, (_, _, button) in zip(self.numbers, self.controls):
                button.set_variant("primary" if n == state["selected"] else "default")
            self.counter.setText(f"分割标签    {len(state['visible'])} / {len(self.numbers)} 可见")
            history = self.layer.edits.state() if self.layer.edits else {}
            self.undo.setEnabled(bool(history.get("undo")))
            self.redo.setEnabled(bool(history.get("redo")))
            if history:
                self.status.setText("当前标签已隐藏" if state["selected"] not in state["visible"]
                                    else f"编辑修订  {state['revision']}")

        def failed(self, reason):
            self.status.setText("无法应用这一笔，请核对编辑范围。")

    return _file_example(parent, Panel, _tooth_masks, Panel.install, prompt="打开牙片原包", sample=_denpar(root))


def medical_landmarks(parent=None, *, root=None):
    """在两个真实回波中复核对应点，检查右侧的实际毫米残差与箭头放大倍率。

    拖动点修订位置，点击表格选中点对，Delete 移除当前端，再单击补齐。只有提供来源和确认过的映射才计算残差。

    演示点在局部窗口内分别取原始信号峰值，仅演示交互，未做人工标注或配准判定。自选两份 NIfTI 仅供并排查看。
    """
    import numpy as np
    from PySide6.QtCore import Qt, QSignalBlocker
    from PySide6.QtGui import QStandardItemModel, QStandardItem
    from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QHeaderView, QAbstractItemView, QLabel
    from InstructionX_UIKit.components import Button, DataGrid, SegmentedControl, SpinBox
    from InstructionX_UIKit.medical import (
        ImageViewport, LandmarkLayer, LandmarkReview, LandmarkPair, SpatialMapping,
    )
    from InstructionX_UIKit.theme import T, set_font, set_property

    def load(source, token, cancel):
        study = _pair_inputs(source, token, cancel)
        index = 117 if study[2] else min(x[0].voxels.shape[0] for x in study[:2])//2
        a, b = _paired_slice(study, index, cancel)
        if not study[2]:
            return (a, b), (), None
        mapping = SpatialMapping(a.ref, b.ref, np.eye(4), 1, confirmed=True)
        points = []
        for i, (v, u) in enumerate(((.30, .30), (.38, .67), (.60, .37)), 1):
            y, x = (int(i*j) for i, j in zip(a.pixels.shape, (v, u)))
            first = a.pixels[y-18:y+18, x-17:x+17]
            dy, dx = np.unravel_index(np.argmax(first), first.shape)
            x, y = x+dx-17, y+dy-18
            second = b.pixels[y-3:y+4, x-3:x+4]
            dy, dx = np.unravel_index(np.argmax(second), second.shape)
            points.append(LandmarkPair(f"{i:02}", a.geometry.to_world((x, y, 0)),
                                       b.geometry.to_world((x+dx-3, y+dy-3, 0))))
        return (a, b), points, mapping

    class Panel(QWidget):
        def __init__(self, parent):
            super().__init__(parent)
            self.original = None
            self.review = LandmarkReview(self)
            body = QVBoxLayout(self)
            body.setContentsMargins(0, 0, 0, 0)
            body.setSpacing(T("layout.inline.gap"))
            top = QHBoxLayout()
            body.addLayout(top)
            self.head = QLabel("对应点复核", self)
            set_font(self.head, "title.md", "bold")
            top.addWidget(self.head)
            self.status = QLabel(self)
            set_property(self.status, "role", "secondary")
            top.addWidget(self.status)
            top.addStretch()
            self.mode = SegmentedControl(("点对", "误差向量", "叠加"), current=1, parent=self, size="sm")
            top.addWidget(self.mode)
            self.factor = SpinBox(minimum=1, maximum=50, value=10, size="sm", parent=self)
            self.factor.setPrefix("× ")
            self.factor.setAccessibleName("向量显示倍率")
            top.addWidget(self.factor)
            self.more = Button("新增点对", parent=self, size="sm")
            top.addWidget(self.more)
            self.reset = Button("重置", parent=self, size="sm")
            top.addWidget(self.reset)
            images = QHBoxLayout()
            images.setSpacing(T("space.1"))
            body.addLayout(images, 1)
            self.layers, self.views = [], []
            for side in ("left", "right"):
                image = ImageViewport(self, controls=False)
                image.set_interpolation(True)
                self.views.append(image)
                self.layers.append(LandmarkLayer(image, side=side, review=self.review))
                images.addWidget(image, 1)
            self.rows = QStandardItemModel(0, 5, self)
            self.rows.setHorizontalHeaderLabels(["点对", "A   参考点 / mm", "B   目标点 / mm", "残差 / mm", "向量倍率"])
            self.grid = DataGrid(self.rows, row_height=32, empty_text="暂无对应点", parent=self)
            self.grid.verticalHeader().hide()
            self.grid.setSelectionMode(QAbstractItemView.SingleSelection)
            self.grid.setEditTriggers(QAbstractItemView.NoEditTriggers)
            header = self.grid.horizontalHeader()
            header.setStretchLastSection(False)
            header.setSectionResizeMode(1, QHeaderView.Stretch)
            header.setSectionResizeMode(2, QHeaderView.Stretch)
            self.grid.setColumnWidth(0, 70)
            self.grid.setColumnWidth(3, 108)
            self.grid.setColumnWidth(4, 96)
            self.grid.setFixedHeight(136)
            body.addWidget(self.grid)
            self.grid.selectionModel().currentChanged.connect(self.pick)
            self.mode.currentChanged.connect(self.display)
            self.factor.valueChanged.connect(self.display)
            self.more.clicked.connect(self.add)
            self.reset.clicked.connect(self.restore)
            self.review.pair_changed.connect(self.update_row)
            self.review.selection_changed.connect(self.highlight)
            self.install(None)

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self.head.setVisible(self.width() >= 610)
            self.status.setVisible(self.width() >= 746)
            self.more.setVisible(self.width() >= 492)

        def install(self, data):
            self.original = data
            self.restore()
            if data:
                return ("演示点来自局部信号峰值，仅供手动复核。拖动任一端可查看变化。"
                        if data[2] else "未提供点对及配准变换，仅供独立查看。")

        def restore(self):
            self.review.clear()
            self.rows.setRowCount(0)
            self.status.setText("")
            self.reset.setEnabled(bool(self.original))
            for view in self.views:
                view.clear()
            self.more.setEnabled(False)
            if self.original:
                frames, pairs, matrix = self.original
                for i, view in enumerate(self.views):
                    title = "A  /  参考序列" if not i else "B  /  目标序列"
                    view.set_document(frames[i], title=title)
                if matrix:
                    self.review.set_document(*frames, pairs, matrix)
                    self.status.setText("映射方向  A → B")
                    self.more.setEnabled(True)
                    self.review.select("02")
                else:
                    self.status.setText("独立查看")
            self.display()

        def display(self, *_):
            idx = self.mode.current()
            for layer in self.layers:
                layer.set_display(("points", "vectors", "overlay")[idx], factor=self.factor.value())
            self.mode.setEnabled(self.review.available)
            self.factor.setEnabled(self.review.available and idx == 1)
            for p in self.review.pairs():
                self.update_row(self.review.result(p.key))
            self.highlight(self.review.selected)

        def add(self):
            n = len(self.review.pairs())
            if n < 4096:
                self.review.add(LandmarkPair(f"{n+1:02}"))
            self.more.setEnabled(n+1 < 4096)
            self.display()

        def update_row(self, event):
            def xyz(p):
                return "—" if p is None else ", ".join(f"{v:.2f}" for v in p)
            r = int(event["key"])-1
            res = event["residual"]
            values = (event["key"], xyz(event["left"]), xyz(event["right"]),
                      f"{res['distance']:.2f}" if res else "—",
                      f"× {self.factor.value()}" if res and self.mode.current() == 1 else "—")
            if r >= self.rows.rowCount():
                self.rows.appendRow([QStandardItem(text) for text in values])
            else:
                for col, text in enumerate(values):
                    self.rows.item(r, col).setText(text)

        def pick(self, current, _):
            if current.isValid() and self.review.pairs():
                self.review.select(self.rows.item(current.row(), 0).text())

        def highlight(self, key):
            if key and int(key) <= self.rows.rowCount():
                with QSignalBlocker(self.grid.selectionModel()):
                    self.grid.selectRow(int(key)-1)

    return _file_example(parent, Panel, load, Panel.install, directory=True,
                         prompt="选择双体目录", sample=_mesoscale(root))


def medical_report(parent=None, *, root=None):
    """浏览一份结构化报告，检查原始数值、单位、跟踪标识和逐帧分割。

    选择测量组的数值，切换不同源帧，点击定位按钮把目标引用传给宿主。手册默认预览分割面积最大的对应层。

    仅打开本机已授权的单份报告目录。损坏、缺失或无法定位的引用不使用相似图像补齐。
    """
    from hashlib import sha256
    from pathlib import Path
    import numpy as np
    from PySide6.QtWidgets import QWidget, QStackedLayout, QVBoxLayout
    from InstructionX_UIKit.components import Button
    from InstructionX_UIKit.theme import T
    from InstructionX_UIKit.medical import (
        ImageViewport, MeasurementReportView, ReportReferences, SourceSet,
        read_dicom, read_sr, read_seg, read_dicom_frame,
    )

    base = Path.cwd() if root is None else Path(root)
    folder = base / "data/medical/qin/mr-t2"

    def sample(cancel):
        files = SourceSet.local(folder)
        verified = {}
        for name in files.names:
            if name.lower().endswith(".dcm"):
                cancel.check()
                if files.size(name) > 4 << 20 or len(verified) >= 36:
                    raise ValueError("source")
                verified[name] = files.read(name, cancel=cancel)
        digest = sha256(b"".join(sorted(sha256(b).digest() for b in verified.values())))
        if digest.hexdigest() != "24d327d0dcd6c23fd9de59e21213e60333cdd51a38a25a0fc4ea92206a71b8d5":
            raise ValueError("checksum")
        return SourceSet(verified)

    def load(source, token, cancel):
        reports, frames, segments = [], [], []
        budget = 256 << 20
        for name in source.names:
            cancel.check()
            if not name.lower().endswith((".dcm", ".dicom", ".sr")):
                continue
            doc = read_dicom(source, name=name, cancel=cancel)
            modality = doc.value(0x00080060)
            if modality == "SR":
                reports.append(read_sr(doc, token, cancel=cancel))
            elif modality == "SEG" or 0x7FE00010 in doc.elements:
                n = doc.number(0x00280008, 1, integer=True)
                w = doc.number(0x00280011, 0, integer=True)
                h = doc.number(0x00280010, 0, integer=True)
                budget -= 4*w*h*n
                if min(w, h, n) < 1 or budget < 0 or n > 4096:
                    raise ValueError("limit")
                if modality == "SEG":
                    segments.append(read_seg(doc, token, cancel=cancel))
                else:
                    _scan_only(doc, token)
                    for i in range(n):
                        frames.append(read_dicom_frame(doc, token, index=i, cancel=cancel))
        if len(reports) != 1:
            raise ValueError("report")
        r, index = reports[0], ReportReferences(frames, segments)
        keys = [p for group in r.groups for p in r.children(group) if r.items[p].kind == "NUM"]
        selected = keys[-1] if keys else (1,)
        positions = {}
        if token.source_id == "qin-t2":
            layers = {s.number: s.layer for s in segments[0].frames}
            for group in r.groups:
                cancel.check()
                locations = index.locations(r, group)
                positions[group] = max(range(len(locations)), key=lambda i: np.count_nonzero(
                    locations[i].mask.grid.voxels[layers[locations[i].number]]))
        return r, index, selected, positions

    class Panel(QWidget):
        def __init__(self, parent):
            super().__init__(parent)
            self.stack = QStackedLayout(self)
            self.report = MeasurementReportView(self)
            self.stack.addWidget(self.report)
            self.full = QWidget(self)
            body = QVBoxLayout(self.full)
            body.setContentsMargins(0, 0, 0, 0)
            body.setSpacing(T("layout.inline.gap"))
            self.back = Button("返回测量报告", parent=self.full)
            body.addWidget(self.back)
            self.image = ImageViewport(self.full)
            body.addWidget(self.image, 1)
            self.stack.addWidget(self.full)
            self.back.clicked.connect(self.restore)
            self.report.reference_activated.connect(self.locate)
            self.report.selection_changed.connect(self.highlight)
            self.data = None

        def restore(self):
            self.stack.setCurrentIndex(0)
            self.image.clear()

        def locate(self, event):
            current = self.report.location
            if current and event["target"] == current.frame.ref:
                title = f'原始分割帧 {current.number}' if current.number else "源图像"
                self.image.set_document(current.frame, title=title)
                self.stack.setCurrentIndex(1)

        def highlight(self, event):
            doc, _, _, positions = self.data
            group = doc.group_of(event["path"])
            if group in positions and self.report.location_count > positions[group]:
                self.report.set_location(positions[group])

        def apply(self, data):
            self.restore()
            self.data = data
            if not data:
                self.report.clear()
                return
            report, index, path, positions = data
            self.report.set_document(report, index, path=path, grouped=True)
            self.highlight(dict(path=path))
            return f"{len(report.items)} 个内容项  ·  {len(report.groups)} 个测量组  ·  仅供查看"

    source = dict(key="qin-t2", load=sample, path=folder/"sr-00.dcm",
                  url="https://www.cancerimagingarchive.net/collection/qin-prostate-repeatability/",
                  hint="请从下载页获取配套的 T2、SEG 和 SR 文件。")
    return _file_example(parent, Panel, load, Panel.apply, directory=True,
                         prompt="选择报告目录", sample=source)


def medical_dental_grid(parent=None, *, root=None):
    """浏览口内片与全景片的网格，在右侧查看原图，旋转、镜像和测量像素间隔。

    单击切换，拖动换位，滚轮缩放，中键平移。选区工具显示原始标注框。按 R 旋转、H 镜像、0 适配、Esc 清除。

    口内片取自不同记录，牙位和局部框分别来自表格及标注，不能按序互认。全景片独立展示。示例不授予患者标尺。
    """
    from hashlib import sha256
    from io import BytesIO
    import json
    from pathlib import Path
    from zipfile import ZipFile
    from InstructionX_UIKit.medical import (
        DentalFilm, DentalFilmGrid, SourceSet, read_photo, read_dicom, read_projection, projection_info,
    )

    home = (Path.cwd() if root is None else Path(root)).resolve()
    pan = home / "data/medical/panoramic/15487430"
    originals = {
        "v60.png": "25b4aa654c758a7e72697e7d3175d71e76a726f304249577038f031bc561cf1d",
        "114.jpg": "96785274c22b134cd13c3e5979892da4cf971f14027fe69a164f38c1ed8c1eac",
        "743.jpg": "ef3faacd87aed808a662a9f5a84a4a912b29bee84fc7fba59958b3768e8c0cd6",
        "1323.jpg": "c32b6104fbc8ef5fc6cecb5488fda3857de892d4b29e2d837978af28c3776ad8",
    }

    def panoramic(cancel):
        cancel.check()
        return SourceSet.local(pan)

    def wide(source, token, cancel):
        output = []
        for n, (name, digest) in enumerate(originals.items(), 1):
            if name not in source.names:
                continue
            if source.size(name) > 3 << 20:
                raise ValueError("source")
            data = source.read(name, cancel=cancel)
            if sha256(data).hexdigest() != digest:
                raise ValueError("checksum")
            frame = read_photo(SourceSet({"image": data}), token, key=name, cancel=cancel)
            output.append(DentalFilm(f"P{n}", frame, mode="panoramic", title=f"{name}"))
        return output

    def intraoral(source, token, cancel):
        table = {key: (arch.lower(), side.lower(), teeth)
                 for key, arch, side, teeth in _denpar_records(source, cancel)}
        order = ((503, 971, 71, 601, 27, 249, 239, 237), (500, 501, 945, 936, 779, 70, 391, 1286),
                 (972, 957, 895, 894, 837, 825, 744, 644), (504, 814, 554, 506, 494, 464, 43, 424))
        output = []
        with ZipFile(BytesIO(_denpar_bytes(source, cancel))) as archive:
            paths = {Path(n).stem: n for n in archive.namelist() if "/Images/" in n and n.endswith(".jpg")}
            for offset in range(0, 8, 2):
                for group in order:
                    for i in group[offset:offset+2]:
                        cancel.check()
                        key = str(i)
                        name = paths[key]
                        arch, side, teeth = table[key]
                        frame = read_photo(SourceSet({"image": archive.read(name)}), token, key=key, cancel=cancel)
                        annotation = name.replace("Images", "Key Points Annotations")[:-3]+"json"
                        record = json.loads(archive.read(annotation))
                        height, width = frame.pixels.shape[:2]
                        regions = [(a, b, c-a, d-b) for a, b, c, d in record.get("bboxes", ())
                                   if 0 <= a < c <= width and 0 <= b < d <= height]
                        if record["Image_id"] != key+".jpg":
                            raise ValueError("identity")
                        output.append(DentalFilm(f"{len(output)+1:02}", frame, teeth,
                                                 arch=arch, side=side, regions=regions))
        return output

    def load(source, token, cancel):
        if token.source_id == "denpar":
            items = intraoral(source, token, cancel)
            if (pan/"v60.png").is_file():
                from InstructionX_UIKit.medical import SourceToken
                items += wide(panoramic(cancel), SourceToken("panoramic", token.epoch), cancel)
            return items, 0
        if token.source_id == "panoramic":
            return wide(source, token, cancel), 0
        items, rejected = [], 0
        budget = 384 << 20
        for name in sorted(source.names):
            cancel.check()
            if not name.lower().endswith((".dcm", ".dicom")):
                continue
            doc = read_dicom(source, name=name, cancel=cancel)
            info = projection_info(doc)
            if not info or not info.displayable:
                rejected += 1
                continue
            budget -= 8*doc.number(0x00280010, 0)*doc.number(0x00280011, 0)
            if budget < 0 or len(items) >= 256:
                raise ValueError("limit")
            frame = read_projection(doc, token, cancel=cancel)
            mode = "panoramic" if info.kind == "panoramic" else "intraoral"
            items.append(DentalFilm(f"{len(items)+1:02}", frame, mode=mode))
        return items, rejected

    def apply(view, data):
        if not data:
            view.clear()
            return
        items, rejected = data
        view.set_document(items)
        if rejected:
            return f"已载入 {len(items)} 张，另有 {rejected} 张为处理用途或不支持的类型。"
        if not items:
            return "未发现可用的投照片。"
        if items[0].frame.ref.token.source_id == "manual":
            return "自选数据未核对适用的测量平面，仅显示像素间隔。"
        return f"共 {len(items)} 张独立样本，不代表同一患者。滚轮放大，中键平移。"

    both = (pan/"v60.png").is_file()
    source = _denpar(root)
    wide_sample = dict(title="全景片原图", key="panoramic", path=pan/"v60.png", load=panoramic,
                       url="https://zenodo.org/records/15487430",
                       hint="原片置于 data/medical/panoramic/15487430/。")
    return _file_example(parent, DentalFilmGrid, load, apply, directory=True, prompt="选择投照片目录",
                         sample=(dict(source, title="口内片与全景片" if both else "口内片"), wide_sample))


def _wave_sources(parent, root, *, measure):
    """示例只展示校验过的记录或使用者主动选择的本地文件。"""
    from hashlib import sha256
    from pathlib import Path
    from dataclasses import replace
    from PySide6.QtWidgets import QHBoxLayout
    from InstructionX_UIKit.components import ComboBox
    from InstructionX_UIKit.medical import (
        WaveformView, SignalCaliperLayer, SignalWindow, SourceSet, read_edf, read_wfdb,
    )
    from InstructionX_UIKit.theme import T

    base = (Path.cwd() if root is None else Path(root)).resolve()
    directory = "data/medical/eegmmidb/1.0.0/S001"
    path = base/directory/"S001R03.edf"

    def research(cancel):
        if path.resolve() != path or path.stat().st_size != 2596896:
            raise ValueError
        source = SourceSet.local(path)
        raw = source.read(cancel=cancel)
        if sha256(raw).hexdigest() != "3427c8d01bff1380bc9ab9f27a35ece2af5dfadf3e291bbc05eb66e4dadbfe2e":
            raise ValueError
        return SourceSet({path.name:raw})

    eeg = dict(key="eegmmi", title="脑电 EDF+", path=path, name=path.name, directory=directory, load=research,
               url="https://physionet.org/content/eegmmidb/1.0.0/S001/#files")
    folder = "data/medical/ptb-xl/1.0.3"
    ecg = dict(key="ptb-xl", title="心电 WFDB", path=base/folder/"00001_hr.hea",
               name="00001_hr.hea 和 00001_hr.dat", directory=folder, load=lambda _: _local_record(root),
               url="https://physionet.org/content/ptb-xl/1.0.3/records500/00000/#files")

    def load(source, token, cancel):
        if token.source_id == "ptb-xl":
            return SignalWindow((replace(source, token=token),))
        if token.source_id == "manual" and source.primary.lower().endswith(".hea"):
            return read_wfdb(source, token, cancel=cancel)
        return read_edf(source, token, cancel=cancel)

    def build(parent):
        view = WaveformView(parent)
        if measure:
            view.tool = SignalCaliperLayer(view)
        return view

    def select_group(index):
        if index < 0 or not panel.view.document:
            return
        group = panel.groups[index]
        view = panel.view
        view.set_channels(group)
        if measure:
            view.tool.reset()

    def select_event(index):
        view = panel.view
        if index >= 0 and view.seek_event(index) and measure:
            view.tool.reset()

    def apply(view, doc):
        panel.groups = []
        panel.channels.clear()
        panel.events.clear()
        panel.events.setVisible(False)
        panel.channels.setEnabled(False)
        view.clear()
        if doc is None:
            return
        names = tuple(dict.fromkeys(c.key for b in doc.blocks for c in b.channels))
        source = doc.token.source_id
        width = 3 if measure else 6
        panel.groups = [names[i:i+width] for i in range(0,len(names),width)]
        view.set_source_label({"eegmmi":"脑电 EDF+", "ptb-xl":"心电 WFDB"}.get(source, "本地记录"))
        view.set_window((2.5 if measure else 10.) if source != "ptb-xl" else (1.2 if measure else 5.))
        view.set_channels(panel.groups[0])
        view.set_document(doc)
        panel.channels.addItems([f"{i*width+1}–{i*width+len(g)}  {g[0]} … {g[-1]}" for i,g in enumerate(panel.groups)])
        panel.channels.setEnabled(len(panel.groups)>1)
        panel.events.blockSignals(True)
        for event in doc.annotations[:2048]:
            panel.events.addItem(f"{event.time_ns/1e9:g} s  ·  {event.label[:32]}")
        panel.events.setCurrentIndex(-1)
        panel.events.setPlaceholderText("定位原始事件")
        panel.events.blockSignals(False)
        panel.events.setVisible(bool(doc.annotations))
        if source == "eegmmi" and not measure:
            view.play()
        return f"{len(names)} 路  ·  {(doc.end_ns-doc.start_ns)/1e9:g} 秒  ·  {len(doc.annotations)} 个事件  ·  {len(doc.gaps)} 段中断"

    panel = _file_example(parent, build, load, apply, prompt="打开 EDF 或 HEA", sample=(eeg,ecg))
    control = QHBoxLayout()
    control.setSpacing(T("layout.inline.gap"))
    panel.channels = ComboBox(parent=panel)
    panel.channels.setAccessibleName("切换可见通道")
    panel.channels.currentIndexChanged.connect(select_group)
    panel.events = ComboBox(parent=panel)
    panel.events.setAccessibleName("定位原始事件")
    panel.events.setVisible(False)
    panel.events.currentIndexChanged.connect(select_event)
    control.addWidget(panel.channels, 1)
    control.addWidget(panel.events, 1)
    panel.layout().insertLayout(1, control)
    return panel


def medical_electrodes(parent=None, *, root=None):
    """按电极编号更新阻抗和接触状态，在头顶示意图中选择或定位电极。

    滚轮放大到密集区域，拖动平移。点击电极或使用方向键选择，Home 复位。上方可切换阻抗值和标签。

    两组数据相互独立。第一组只有阻抗，位置由 Demo 示意。第二组只有实测位置。接触状态需手动开启模拟。
    """
    import csv
    import io
    import json
    from hashlib import sha256
    from math import atan2, hypot, isfinite
    from pathlib import Path
    from time import monotonic_ns
    from PySide6.QtCore import QTimer
    from InstructionX_UIKit.components import Button
    from InstructionX_UIKit.medical import ElectrodeMap, Electrode, DisplayEvent, DocumentRef, SourceSet

    base = (Path.cwd() if root is None else Path(root)).resolve()
    folder = "data/medical/openneuro/ds002336/2.0.2/sub-xp101/eeg"
    path = base/folder/"sub-xp101_task-eegNF_eeg.vhdr"
    other = "data/medical/openneuro/ds004460/1.1.0/sub-01/ses-body/eeg"
    layout = base/other/"sub-01_ses-body_electrodes.tsv"
    axes = base/other/"sub-01_ses-body_coordsystem.json"

    def verified(file, size, digest, cancel):
        if file.resolve() != file or file.stat().st_size != size:
            raise ValueError
        raw = SourceSet.local(file).read(cancel=cancel)
        if sha256(raw).hexdigest() != digest:
            raise ValueError
        return raw

    def original(cancel):
        code = "00ac16f8354e13c46a77569ed82dfd417fc2ad50f5f0508e359321b046c292cb"
        return SourceSet({path.name: verified(path, 11673, code, cancel)})

    def locations(cancel):
        code = "079390c7ecdc166deb05c49bcc3c807617b5513285e98a55d3152bbb343c0c09"
        description = json.loads(verified(axes, 152, code, cancel))
        if not description["EEGCoordinateSystemDescription"].startswith("ALS with origin between ears"):
            raise ValueError
        code = "ac3843696f1cb61cfb706ae2f11ae1ca1bf4beba4067e586699a58cd5d5790f8"
        return SourceSet({layout.name: verified(layout, 4217, code, cancel)})

    samples = (dict(key="xp1", title="19 点阻抗", path=path, directory=folder, name=path.name,
                    load=original,
                    url="https://openneuro.org/datasets/ds002336/versions/2.0.2"),
               dict(key="als", title="128 点实测", path=layout, directory=other,
                    name=layout.name + " 和 " + axes.name, load=locations,
                    url="https://openneuro.org/datasets/ds004460/versions/1.1.0"))

    def load(source, token, cancel):
        if source.size() > 1 << 20:
            raise ValueError
        raw = source.read(cancel=cancel)
        if token.source_id == "manual":
            rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), delimiter="\t")
            points = tuple(Electrode(r["key"], r["label"], float(r["x"]), float(r["y"])) for r in rows)
            if not 0 < len(points) <= 512 or len({e.key for e in points}) != len(points):
                raise ValueError
            return token, points, {}, "本地坐标", "自选归一化布局"
        if token.source_id == "als":
            rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), delimiter="\t")
            pos = {}
            for row in rows:
                key = row["name"]
                if key[0] not in "gyrw":
                    continue
                x, y, z = (float(row[k]) for k in ("x", "y", "z"))
                norm = hypot(x, y)
                pos[key] = (-y/norm, x/norm, atan2(norm, z))
            if len(pos) != 128:
                raise ValueError
            scale = .92/max(angle for _, _, angle in pos.values())
            points = tuple(Electrode(k, k, x*a*scale, y*a*scale) for k, (x, y, a) in pos.items())
            return token, points, {}, "128 点实测", "ALS 坐标投影  ·  无阻抗记录"
        # 原件不含电极位置。Demo 仅按标签选取 19 点并示意其位置。
        coords = (("Fp1", -.26, .80), ("Fp2", .26, .80),
                  ("F7", -.68, .49), ("F3", -.39, .44), ("Fz", 0., .44), ("F4", .39, .44), ("F8", .68, .49),
                  ("T7", -.84, 0.), ("C3", -.43, 0.), ("Cz", 0., 0.), ("C4", .43, 0.), ("T8", .84, 0.),
                  ("P7", -.68, -.49), ("P3", -.39, -.44), ("Pz", 0., -.44), ("P4", .39, -.44), ("P8", .68, -.49),
                  ("O1", -.26, -.8), ("O2", .26, -.8))
        table = raw.split(b"Impedance [kOhm] at ")[1].decode("ascii").splitlines()
        stamp = table[0].split()[0]
        values = {}
        for line in table[1:]:
            key, _, val = line.partition(":")
            if key in {t[0] for t in coords}:
                value = float(val)
                if not isfinite(value):
                    raise ValueError
                values[key] = dict(value=f"{value:g}", unit="kΩ", stamp=stamp)
        if len(values) != len(coords):
            raise ValueError
        points = tuple(Electrode(k, k, x, y) for k, x, y in coords)
        return token, points, values, "19 点阻抗", "原始阻抗  ·  示意位置"

    class Preview(ElectrodeMap):
        def __init__(self, parent):
            super().__init__(parent)
            self.data = None
            self.simulation = False
            self.timer = QTimer(self)
            self.timer.setInterval(1800)
            self.timer.timeout.connect(self.advance)

        def simulation_changed(self, enabled):
            self.simulation = enabled
            self.timer.stop()
            if self.data:
                self.install()
                if enabled and self.isVisible():
                    self.timer.start()

        def on_ui_deactivated(self):
            self.timer.stop()
            super().on_ui_deactivated()

        def on_ui_activated(self):
            super().on_ui_activated()
            if self.simulation and self.data:
                self.timer.start()

        def install(self):
            token, points, values, name, note = self.data
            self.rev = 0
            self.set_document(token, points, source=name, subtitle="EEG / 头顶视图",
                              caption=("模拟接触状态  ·  " if self.simulation else "") + note,
                              selected=self.selected if self.selected in {e.key for e in points}
                              else "F4" if values else None)
            self.advance()

        def advance(self):
            token, points, values, name, note = self.data
            now = monotonic_ns()
            data = []
            for i, point in enumerate(points):
                key = point.key
                fields = dict(values.get(key, {}))
                if self.simulation:
                    offset = (i-self.rev) % len(points)
                    fields["contact"] = "poor" if offset == 5 else "unknown" if offset == 12 else "good"
                if fields:
                    data.append(DisplayEvent(DocumentRef(token, key, self.rev), fields,
                                             now if self.simulation else None))
            self.apply_events(data)
            self.rev += 1

    def apply(view, data):
        panel.sim.setChecked(False)
        panel.sim.setEnabled(data is not None)
        view.clear()
        view.data = data
        if data:
            view.install()
            return f"{len(data[1])} 个电极  ·  仅模拟模式显示接触等级。"

    panel = _file_example(parent, Preview, load, apply, prompt="打开布局 TSV", sample=samples)
    panel.sim = Button("模拟接触", parent=panel)
    panel.sim.setCheckable(True)
    panel.sim.setEnabled(False)
    panel.sim.toggled.connect(panel.view.simulation_changed)
    panel.layout().itemAt(1).layout().insertWidget(1, panel.sim)
    return panel


def medical_metric(parent=None, *, root=None):
    """用设备数值单元按秒回放四列公开读数，检查状态、来源和最近一分钟趋势。

    点击任意卡片冻结或恢复它。第一排展示原始记录，第二排末两张复用同一记录，演示冻结和模拟断流。

    用「跳到缺测」观察原始缺口。示例的颜色、单位映射和输入时限由 Demo 提供，不生成测量值或医学判断。
    """
    import csv
    import io
    from hashlib import sha256
    from pathlib import Path
    from time import monotonic_ns
    from PySide6.QtCore import QTimer, Qt
    from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QScrollArea, QLabel
    from InstructionX_UIKit.components import Button
    from InstructionX_UIKit.medical import DisplayEvent, DocumentRef, MetricTile, SourceSet
    from InstructionX_UIKit.theme import T, set_font

    base = (Path.cwd() if root is None else Path(root)).resolve()
    folder = "data/medical/bidmc/1.0.0/bidmc_csv"
    path = base/folder/"bidmc_01_Numerics.csv"
    # 源字段、标签、显示名、单位、颜色、来源、曲线模式均由示例定义。
    items = (("HR", "HR", "心率", "bpm", "mint", "ECG", "line"),
             ("SpO2", "SpO₂", "血氧饱和度", "%", "cyan", "PPG", "step"),
             ("RESP", "RR", "呼吸频率", "次/分", "amber", "阻抗", "step"),
             ("PULSE", "PR", "脉率", "bpm", "violet", "PPG", "line"),
             ("HR", "HR", "冻结示例", "bpm", "cyan", "ECG", "line"),
             ("PULSE", "PR", "断流模拟", "bpm", "muted", "PPG", "line"))

    def original(cancel):
        if path.resolve() != path or path.stat().st_size != 7644:
            raise ValueError
        raw = SourceSet.local(path).read(cancel=cancel)
        if sha256(raw).hexdigest() != "27d43794cf2e7150db10e8bfe61d2bfdb26873a8f1629ffc5fbee5c9a4eb6ef5":
            raise ValueError
        return SourceSet({path.name:raw})

    sample = dict(key="bidmc", title="监护读数", path=path, directory=folder, name=path.name, load=original,
                  url="https://physionet.org/content/bidmc/1.0.0/bidmc_csv/#files")

    def load(source, token, cancel):
        if source.size() > 2 << 20:
            raise ValueError
        text = source.read(cancel=cancel).decode("utf-8-sig")
        rows = csv.DictReader(io.StringIO(text), skipinitialspace=True, strict=True)
        if rows.fieldnames != ["Time [s]", "HR", "PULSE", "RESP", "SpO2"]:
            raise ValueError
        values = []
        for i, row in enumerate(rows):
            if i % 1024 == 0:
                cancel.check()
            if row.get("Time [s]") != str(i) or None in row:
                raise ValueError
            result = {}
            for key in rows.fieldnames[1:]:
                cell = row[key]
                if cell == "NaN":
                    result[key] = None
                elif cell.isascii() and cell.isdecimal() and len(cell) <= 8:
                    result[key] = int(cell)
                else:
                    raise ValueError
            values.append(result)
        if not values:
            raise ValueError
        return token, values

    def stamp(i):
        return f"{i//60:02d}:{i%60:02d}"

    class Monitor(QWidget):
        def paintEvent(self, event):
            from PySide6.QtGui import QColor, QPainter
            with QPainter(self) as painter:
                painter.fillRect(self.rect(), QColor(T("color.medical.scope")))

    class Grid(QWidget):
        def __init__(self, parent):
            super().__init__(parent)
            self.values = []
            self.columns = 0
            self.timer = QTimer(self)
            self.timer.setTimerType(Qt.PreciseTimer)
            self.timer.setInterval(1000)
            self.timer.timeout.connect(self.tick)
            self.time = QLabel(self)
            set_font(self.time, "md", "semibold")
            self.skip = Button("跳到缺测", parent=self)
            self.skip.clicked.connect(self.jump)
            self.gap = Button("恢复末卡", parent=self)
            self.gap.clicked.connect(self.toggle_gap)
            nav = QHBoxLayout()
            nav.addWidget(self.time, 1)
            nav.addWidget(self.skip)
            nav.addWidget(self.gap)
            body = QVBoxLayout(self)
            body.setContentsMargins(0, 0, 0, 0)
            body.setSpacing(T("layout.inline.gap"))
            body.addLayout(nav)
            scroll = QScrollArea(self)
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.NoFrame)
            frame = Monitor(scroll)
            self.grid = QGridLayout(frame)
            self.grid.setContentsMargins(*[T("layout.inline.gap")]*4)
            self.grid.setSpacing(T("layout.inline.gap"))
            self.tiles = [MetricTile(frame) for _ in items]
            for tile, row in zip(self.tiles, items):
                tile.set_accent(row[4])
                tile.metric_activated.connect(self.toggle)
                tile.setMinimumHeight(T("space.16")*3)
            self.arrange()
            scroll.setWidget(frame)
            body.addWidget(scroll, 1)
            self.install(None)

        def arrange(self):
            columns = 3 if self.width() >= T("breakpoint.md") else 2 if self.width() >= 498 else 1
            if columns != self.columns:
                self.columns = columns
                for i, tile in enumerate(self.tiles):
                    self.grid.removeWidget(tile)
                    self.grid.addWidget(tile, i//columns, i%columns)

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self.arrange()

        def install(self, data):
            self.timer.stop()
            self.skip.setEnabled(False)
            self.gap.setEnabled(bool(data))
            self.gap.setText("恢复末卡")
            self.lost = True
            self.rev = self.i = 0
            self.values = []
            self.time.setText("监护参数")
            for tile in self.tiles:
                tile.clear()
            if data:
                self.token, self.values = data
                self.missing = next((i for i,row in enumerate(self.values) if None in row.values()), None)
                self.skip.setEnabled(self.missing is not None)
                self.i = min(60, len(self.values)-1)
                self.restart()

        def restart(self):
            for j, tile in enumerate(self.tiles):
                tile.set_source(self.token, str(j))
            self.push(initial=True)
            self.tiles[4].freeze()
            if self.lost:
                self.tiles[5].disconnect_source()
            if self.isVisible():
                self.timer.start()

        def jump(self):
            if self.missing is not None:
                self.i = self.missing
                self.restart()

        def toggle_gap(self):
            if not self.values:
                return
            self.lost = not self.lost
            self.gap.setText("恢复末卡" if self.lost else "模拟断流")
            if self.lost:
                self.tiles[5].disconnect_source()
            else:
                self.push()

        def toggle(self, status):
            card = self.sender()
            if status["frozen"]:
                card.follow_latest()
            elif status["state"] == "valid":
                card.freeze()

        def tick(self):
            if not self.values:
                return
            self.i += 1
            if self.i == len(self.values):
                self.i = 0
                self.restart()
            else:
                self.push()

        def push(self, *, initial=False):
            i = self.i
            name = "监护记录 01" if self.token.source_id == "bidmc" else "本地回放"
            self.time.setText(f"{name}  ·  {stamp(i)}")
            self.rev += 1
            now = monotonic_ns()
            for j, (key, title, label, unit, _, source, mode) in enumerate(items):
                if self.lost and j == 5 and not initial:
                    continue
                value = self.values[i][key]
                history = [(n, self.values[n][key]) for n in range(max(0, i-59), i+1)]
                data = dict(label=title, name=label, value=value, unit=unit, stamp=stamp(i),
                            source=source, trend=history, mode=mode)
                event = DisplayEvent(DocumentRef(self.token, str(j), self.rev), data, now,
                                     now+3000000000, "valid" if value is not None else "missing")
                self.tiles[j].apply_event(event)

        def hideEvent(self, event):
            self.timer.stop()
            super().hideEvent(event)

        def showEvent(self, event):
            super().showEvent(event)
            if self.values:
                self.push()
                self.timer.start()

    def apply(grid, data):
        grid.install(data)
        if data:
            return f"原始 {len(data[1])} 个时刻  ·  末两卡复用记录演示冻结和断流，可点卡切换冻结。"

    return _file_example(parent, Grid, load, apply, prompt="打开监护 CSV", sample=sample)


def medical_clinical_edit(parent=None, *, root=None):
    """编辑原始数值、比较符和单位，查看保留末尾零的规范结果。

    上方为定量编辑，下方为定性输入。右栏依次对照零值、保留精度、比较符和空值。按回车确认，Esc 撤销。

    案例从已校验的公开表选出。编辑和切换单位只改变本地草稿，不换算读数，不保存到原始文件。
    """
    import re
    from PySide6.QtCore import Qt, QLocale
    from PySide6.QtWidgets import QWidget, QGridLayout, QVBoxLayout, QLabel, QScrollArea
    from InstructionX_UIKit.components import Card
    from InstructionX_UIKit.medical import ClinicalValueEdit
    from InstructionX_UIKit.theme import T, set_font, set_property

    def load(source, token, cancel):
        units = {}
        examples = [None]*6
        words = {}
        for r in _hospital_rows(source, "labevents", cancel):
            val, unit, key = r["value"], r["valueuom"], r["itemid"]
            if unit:
                units.setdefault(key, set()).add(unit)
            if key == "51099" and re.fullmatch(r"[0-9]+\.[0-9]+", val):
                i = 0
            elif val in ("NEG", "NONE", "DONE"):
                i = 1
                words[val] = None
            elif val == "0" and unit:
                i = 2
            elif re.fullmatch(r"0\.0{2,}", val):
                i = 3
            elif re.fullmatch(r"<[0-9]+", val):
                i = 4
            elif not val and unit and unit != "N/A":
                i = 5
            else:
                continue
            if examples[i] is None:
                examples[i] = key, unit, val
        if None in examples:
            raise ValueError
        return [(val, u, sorted(units.get(k, [])), tuple(words)) for k, u, val in examples]

    class Form(QWidget):
        def __init__(self, parent):
            super().__init__(parent)
            self.narrow = None
            self.edits = []
            self.labels = []
            self.cards = []
            root_box = QVBoxLayout(self)
            root_box.setContentsMargins(0,0,0,0)
            scroll = QScrollArea(self)
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.NoFrame)
            root_box.addWidget(scroll)
            holder = QWidget(scroll)
            self.grid = QGridLayout(holder)
            self.grid.setContentsMargins(0,0,0,0)
            self.grid.setSpacing(T("layout.gutter"))
            scroll.setWidget(holder)
            for title in ("定量结果", "定性结果", "输入状态"):
                card = Card(title, parent=holder)
                self.cards.append(card)
            for i in range(6):
                card = self.cards[min(i, 2)]
                body = card.body_layout()
                if i >= 2:
                    head = QLabel(("数值零", "保留精度", "比较符", "空值")[i-2],card)
                    set_font(head,"sm")
                    set_property(head,"role","secondary")
                    body.addWidget(head)
                editor = ClinicalValueEdit(card, compact=i>=2)
                body.addWidget(editor)
                self.edits.append(editor)
                if i < 2:
                    body.addStretch(1)
                    original = QLabel(card)
                    original.setTextFormat(Qt.PlainText)
                    original.setWordWrap(True)
                    set_property(original, "role", "secondary")
                    set_font(original, "sm")
                    self.labels.append((original, result := QLabel(card)))
                    result.setWordWrap(True)
                    result.setTextFormat(Qt.PlainText)
                    set_font(result,"lg","semibold")
                    body.addWidget(original)
                    body.addWidget(result)
                    editor.value_edited.connect(self.refresh)
                    editor.edit_cancelled.connect(self.refresh)
                    editor.value_submitted.connect(self.refresh)
                    body.addStretch(1)
            self.arrange()

        def refresh(self, *_):
            for editor, (_, result) in zip(self.edits,self.labels):
                v = editor.value()
                raw = " ".join(x for x in (v["comparator"],v["body"],v["unit"]) if x)
                detail = {"text":"原始文本", "empty":"未输入", "incomplete":"尚未完成",
                          "precision":"超出允许精度", "invalid":"格式不明确", "composing":"组词中"}
                state = detail.get(v["state"], f'{v["precision"]} 位小数')
                result.setText(f"{raw or '—'}    ·    {state}")

        def arrange(self):
            narrow = self.width() < T("breakpoint.md")
            if self.narrow == narrow:
                return
            self.narrow = narrow
            for i, card in enumerate(self.cards):
                self.grid.removeWidget(card)
                if i==2 and not narrow:
                    self.grid.addWidget(card,0,1,2,1)
                else:
                    self.grid.addWidget(card,i,0)
            self.grid.setColumnStretch(0,5)
            self.grid.setColumnStretch(1,0 if narrow else 3)

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self.arrange()

    def apply(view, data):
        for i, editor in enumerate(view.edits):
            editor.setEnabled(bool(data))
            if not data:
                if i < 2:
                    view.labels[i][0].clear()
                editor.configure(mode="text" if i==1 else "number")
                continue
            raw, unit, candidates, terms = data[i]
            if i < 2:
                view.labels[i][0].setText(f"原始记录    {raw} {unit}")
            if i==1:
                editor.configure(mode="text", terms=terms, units=[unit] if unit else [])
            else:
                editor.configure(precision=6, units=candidates, comparators=("", "=", "<", "≤", ">", "≥") if i==0 else ("", "<") if i==4 else (),
                                 locale=QLocale.c())
            if i == 4:
                editor.set_value(raw[1:], comparator=raw[0], unit=unit)
            else:
                editor.set_value(raw, unit=unit)
        view.refresh()
        return "独立原文片段  ·  单位候选来自同项目。选择不换算，编辑不保存。"

    panel = _file_example(parent, Form, load, apply, directory=True, prompt="打开 hosp 目录",
                          sample=_mimic(root, tables=("labevents",)))
    apply(panel.view, None)
    return panel


def _lab_snapshot(source, token, cancel, *, full=False):
    """只保留显示所需字段，原文和旗标按同一来源行提取，不带患者键或自由附注。"""
    from InstructionX_UIKit.medical import DisplayEvent, DocumentRef
    names = {row["itemid"]:row["label"] for row in _hospital_rows(source,"d_labitems",cancel)}
    for i, row in enumerate(_hospital_rows(source,"labevents",cancel)):
        code = row["itemid"]
        if not full:
            yield (names[code],row["value"],row["valueuom"],row["ref_range_lower"],row["ref_range_upper"])
            continue
        flag = row["flag"]
        fields = dict(name=names[code], code=code, value=row["value"], unit=row["valueuom"], flag=flag,
                      source="labevents", stamp=row["storetime"] or row["charttime"],
                      tone="critical" if flag=="abnormal" else "plain")
        yield DisplayEvent(DocumentRef(token,str(i)),fields)


def medical_results(parent=None, *, root=None):
    """把检验结果委托安装到 DataGrid，按原文与稳定行键查看同源结果。

    拖动列标题重排，按表头做文本排序。选中行时下方显示来源表、原文、更新时间和版本。

    只使用公开表中的上游旗标，不计算异常。模拟跳号和补齐仅操作本地副本，原始文件保持不变。
    """
    from dataclasses import replace
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel
    from InstructionX_UIKit.components import Button, Card, DataGrid
    from InstructionX_UIKit.medical import ResultCellDelegate, ResultTableModel
    from InstructionX_UIKit.theme import T, set_font

    class Results(Card):
        def __init__(self, parent):
            super().__init__("检验结果", parent=parent)
            self.model = ResultTableModel(self)
            self.model.set_columns([("name","项目"), ("code","项目代码"), ("value","结果"), ("unit","单位"),
                                    ("flag","上游标志"), ("stamp","更新时间"), ("source","来源")])
            self.grid = DataGrid(model=self.model, parent=self, row_height=T("space.10"))
            self.grid.setAccessibleName("检验记录")
            self.delegate = ResultCellDelegate(self.grid)
            self.grid.verticalHeader().hide()
            self.grid.setAlternatingRowColors(False)
            self.grid.setSelectionMode(DataGrid.SingleSelection)
            self.grid.horizontalHeader().setSortIndicator(-1, Qt.AscendingOrder)
            self.grid.set_sorting_enabled(True)
            for i, width in enumerate((184,90,114,86,110,166,114)):
                self.grid.setColumnWidth(i,width)
            self.body_layout().addWidget(self.grid)
            self.detail = QLabel(self)
            self.detail.setWordWrap(True)
            self.detail.setTextFormat(Qt.PlainText)
            self.detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
            set_font(self.detail,"sm")
            self.body_layout().addWidget(self.detail)
            self.action = Button("模拟跳号",size="sm",parent=self)
            self.action.clicked.connect(self.gap)
            self.set_extra(self.action)
            self.grid.selectionModel().currentChanged.connect(self.refresh)
            self.model.dataChanged.connect(self.refresh)
            self.delegate.cell_activated.connect(self.refresh)

        def current(self):
            idx = self.grid.currentIndex()
            return idx.data(Qt.UserRole) if idx.isValid() else None

        def refresh(self, *_):
            row = self.current()
            self.action.setEnabled(row is not None)
            if row is None:
                self.detail.clear()
                self.action.setText("模拟跳号")
                return
            state = self.model.status(row.ref.key)
            self.action.setText("补齐快照" if state["awaiting"] else "模拟跳号")
            v = row.values
            if state["awaiting"]:
                text = f'版本不连续  ·  当前 v{row.ref.revision}  ·  等待 v{state["awaiting"]} 的完整快照'
            else:
                text = f'原始值  {v["value"] or "—"} {v["unit"]}    ·    {v["name"]}    ·    {v["stamp"]}'
            self.detail.setText(f'{text}    ·    labevents / {v["code"]}    ·    v{row.ref.revision}')

        def gap(self):
            row = self.current()
            if row:
                waiting = self.model.status(row.ref.key)["awaiting"]
                self.model.apply_event(replace(row, ref=replace(row.ref, revision=waiting or row.ref.revision+2),
                                               full=waiting is not None))

        def install(self, data):
            self.model.clear()
            self.refresh()
            if data:
                token, events = data
                self.model.set_document(token,events)
                self.grid.horizontalHeader().setSortIndicator(-1, Qt.AscendingOrder)
                self.grid.setCurrentIndex(self.model.index_for("0","value"))
                self.grid.scrollToTop()
                self.set_title(f"检验结果    {len(events):,} 项")
                self.refresh()
            else:
                self.set_title("检验结果")

    def load(source, token, cancel):
        return token, tuple(_lab_snapshot(source,token,cancel,full=True))

    def apply(view, data):
        view.install(data)
        return "多条去标识记录  ·  日期已偏移  ·  旗标来自原表，表头按原文排序。"

    panel = _file_example(parent, Results, load, apply, directory=True, prompt="打开 hosp 目录",
                          sample=_mimic(root,tables=("labevents","d_labitems")))
    apply(panel.view,None)
    return panel


def medical_reference_band(parent=None, *, root=None):
    """从真实检验表读取原值和参考边界，观察缺失区间与测量点的区别。

    选择「区间交互示意」查看开放端点、缺少上界和分段间隙。「多列标尺」用方向键定位，Home 和 End 跳到首末项。

    公开记录未明确端点是否包含，使用圈内小点表示未知。动画使用独立的无量纲坐标，仅演示几何关系。
    """
    from dataclasses import replace
    from decimal import Decimal, InvalidOperation
    from PySide6.QtCore import QTimer, Qt
    from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel
    from InstructionX_UIKit.components import ComboBox
    from InstructionX_UIKit.medical import (BandRow, DocumentRef, ReferenceBand,
                                           ReferenceInterval, SourceToken)
    from InstructionX_UIKit.theme import T, set_font

    def load(source, token, cancel):
        groups = [[],[],[]]
        for name, raw, unit, low, high in _lab_snapshot(source,token,cancel):
            try:
                if raw and not Decimal(raw).is_finite():
                    continue
                if low and high and Decimal(low) >= Decimal(high):
                    continue
            except InvalidOperation:
                continue
            which = 2 if not (low or high) else 1 if not raw else 0
            if len(groups[which])<3 and (raw or low or high):
                groups[which].append((name,raw,unit,low,high))
            if all(len(g)==3 for g in groups):
                break
        rows = []
        for i, (name,raw,unit,low,high) in enumerate(groups[0]+[groups[1][0],groups[2][0]]):
            bands = (ReferenceInterval("source",low or None,high or None,unit),) if low or high else ()
            note = f"{low} – {high}" if bands else "未提供参考区间"
            rows.append(BandRow(DocumentRef(token,str(i)),name,raw,unit,bands,raw or None,note))
        return rows

    class Panel(QWidget):
        def __init__(self, parent):
            super().__init__(parent)
            self.rows = []
            self.epoch = 0
            self.view = ReferenceBand(self)
            self.view.marker_activated.connect(self.detail)
            self.mode = ComboBox(("原文与参考范围","区间交互示意","多列标尺"),parent=self)
            self.mode.currentIndexChanged.connect(self.render_mode)
            self.note = QLabel(self)
            self.note.setWordWrap(True)
            self.note.setTextFormat(Qt.PlainText)
            set_font(self.note,"sm")
            self.play = QTimer(self)
            self.play.setInterval(120)
            self.play.timeout.connect(self.advance)
            bar = QHBoxLayout()
            bar.addWidget(self.mode)
            bar.addWidget(self.note,1)
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0,0,0,0)
            layout.setSpacing(T("layout.inline.gap"))
            layout.addLayout(bar)
            layout.addWidget(self.view,1)
            self.render_mode()

        def detail(self, data):
            self.note.setText(f'{data["raw"] or "未提供"} {data["unit"]}    ·    ' +
                              ("演示坐标，非检验数据" if self.mode.currentIndex() else "来源未声明是否包含端点"))

        def render_mode(self, *_):
            self.play.stop()
            columns = self.mode.currentIndex() == 2
            self.view.set_columns(3 if columns else 1)
            if not self.mode.currentIndex():
                self.view.set_heading("参考区间")
                self.view.set_document(self.rows)
                self.note.setText("圈内小点表示原表未声明开闭，空结果保留标尺。")
                return
            self.epoch += 1
            token = SourceToken("geometry",self.epoch)
            closed = ReferenceInterval("mid","30","60","",True,True)
            low = ReferenceInterval("left",None,"50","",None,False)
            high = ReferenceInterval("right","60",None,"",False,None)
            split = (ReferenceInterval("a","15","40","",True,True),
                     ReferenceInterval("b","60","85","",True,False))
            self.i = 0
            self.demo = []
            for i,(name,caption,intervals) in enumerate((
                    ("双侧边界","30 ≤ x ≤ 60",(closed,)), ("开放上界","x < 50",(low,)),
                    ("无上限","x > 60",(high,)), ("多段区间","[15, 40] ∪ [60, 85)",split),
                    ("结果缺失","30 ≤ x ≤ 60",(closed,)))):
                self.demo.append(BandRow(DocumentRef(token,str(i)),name,"","",intervals,None,caption,(0,100)))
            if columns:
                self.demo.append(BandRow(DocumentRef(token, "5"), "区间缺失", "42", "", (), "42"))
            self.view.set_heading("几何示意")
            self.view.set_document(self.demo)
            self.note.setText("无量纲模拟坐标，演示区间内外和端点移动。")
            self.advance()
            if self.isVisible():
                self.play.start()

        def advance(self):
            self.i += 1
            for i, row in enumerate(self.demo[:4]):
                raw = str(abs((self.i+32*i+24)%200-100))
                self.view.apply_row(replace(row,ref=replace(row.ref,revision=self.i),raw=raw,marker=raw))

        def hideEvent(self,event):
            self.play.stop()
            super().hideEvent(event)

        def showEvent(self,event):
            super().showEvent(event)
            if self.mode.currentIndex():
                self.play.start()

    def apply(panel, rows):
        panel.rows = rows or []
        panel.mode.setCurrentIndex(0)
        panel.render_mode()
        return "结论由上游提供，标尺只展示给定的原始范围。"

    return _file_example(parent,Panel,load,apply,directory=True,prompt="打开 hosp 目录",
                         sample=_mimic(root,tables=("labevents","d_labitems")))


def medical_bed(parent=None, *, root=None):
    """用独立床位单元对照占用、设备关联、选中、失联与待同步。

    选择一个床位，点击「模拟跳号」后可看到保留的末次状态。补齐或重排后，选中位置仍按原键追踪。

    公开表只提供科室名。床位编号、设备、关联和状态变化都由本地 Demo 模拟，不代表真实病区。
    """
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import QWidget, QGridLayout, QVBoxLayout, QHBoxLayout, QScrollArea, QLabel
    from InstructionX_UIKit.components import Button
    from InstructionX_UIKit.medical import BedTile, DisplayEvent, DocumentRef
    from InstructionX_UIKit.theme import T, set_font

    class Ward(QWidget):
        def __init__(self,parent):
            super().__init__(parent)
            self.names = ()
            self.selected = 1
            self.columns = 0
            self.reverse = False
            self.timer = QTimer(self)
            self.timer.setInterval(2400)
            self.timer.timeout.connect(self.advance)
            self.status = QLabel(self)
            self.status.setTextFormat(Qt.PlainText)
            self.status.setWordWrap(True)
            set_font(self.status,"sm")
            self.reverse_button = Button("重排",size="sm",parent=self)
            self.gap = Button("模拟跳号",size="sm",parent=self)
            self.disconnect_button = Button("失联",size="sm",parent=self)
            self.reverse_button.clicked.connect(self.reorder)
            self.gap.clicked.connect(self.skip)
            self.disconnect_button.clicked.connect(self.disconnect_selected)
            bar = QHBoxLayout()
            bar.addWidget(self.status,1)
            for b in (self.gap,self.disconnect_button,self.reverse_button):
                bar.addWidget(b)
            body = QVBoxLayout(self)
            body.setContentsMargins(0,0,0,0)
            body.setSpacing(T("layout.inline.gap"))
            body.addLayout(bar)
            scroll = QScrollArea(self)
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.NoFrame)
            frame = QWidget(scroll)
            self.grid = QGridLayout(frame)
            self.grid.setContentsMargins(0,0,0,0)
            self.grid.setSpacing(T("layout.inline.gap"))
            self.tiles = [BedTile(frame) for _ in range(9)]
            for tile in self.tiles:
                tile.activated.connect(self.clicked)
                tile.snapshot_requested.connect(self.update_state)
            self.arrange()
            scroll.setWidget(frame)
            body.addWidget(scroll,1)
            self.install(None)

        def reorder(self):
            self.reverse = not self.reverse
            self.columns = 0
            self.arrange()

        def arrange(self):
            cols = 3 if self.width()>=710 else 2 if self.width()>=438 else 1
            if self.columns == cols:
                return
            self.columns = cols
            for index, tile in enumerate(self.tiles[::-1] if self.reverse else self.tiles):
                self.grid.removeWidget(tile)
                self.grid.addWidget(tile,index//cols,index%cols)

        def resizeEvent(self,event):
            super().resizeEvent(event)
            self.arrange()

        def showEvent(self,event):
            super().showEvent(event)
            if self.names:
                self.timer.start()

        def hideEvent(self,event):
            self.timer.stop()
            super().hideEvent(event)

        def install(self,data):
            self.timer.stop()
            self.names = ()
            self.selected = 1
            self.revs = [1]*9
            self.states = [0,0,1,0,2,0,1,0,3]
            self.cursor = 0
            for b in (self.gap,self.disconnect_button,self.reverse_button):
                b.setEnabled(bool(data))
            for tile in self.tiles:
                tile.set_document(None)
            if data:
                self.token,self.names = data
                for i, tile in enumerate(self.tiles):
                    tile.set_document(self.packet(i))
                if self.isVisible():
                    self.timer.start()
            self.update_state()

        def packet(self,i,*,full=True):
            status = self.states[i]
            occ = (("占用","teal","bed"),("空床","muted","bed"),("保留","notice","lock"),
                   ("未知","muted","minus"))[status]
            linked = i in (0,1,5,7)
            link = ("设备已关联","accent","link") if linked else ("设备未关联","muted","link-slash")
            values = dict(room=f"{self.names[(i//3)%len(self.names)]} / {301+i//3}",
                          label=f"{i+1:02d}",suffix="床",
                          occupancy=dict(text=occ[0],tone=occ[1],icon=occ[2]))
            if status != 3:
                values["link"] = dict(text=link[0],tone=link[1],icon=link[2])
            if linked:
                values["device"] = f"DV-{230+i}"
            return DisplayEvent(DocumentRef(self.token,str(i),self.revs[i]),values,full=full)

        def clicked(self,status):
            self.selected = int(status["key"])
            self.update_state()

        def update_state(self,*_):
            if not self.names:
                self.status.setText("科室未加载")
                return
            for i,tile in enumerate(self.tiles):
                tile.set_selected(i==self.selected)
            state = self.tiles[self.selected].source_status()
            self.gap.setText("补齐快照" if state["state"]!="valid" else "模拟跳号")
            self.disconnect_button.setText("重连" if state["state"]=="offline" else "失联")
            text = f'模拟床位 {self.selected+1:02d}  ·  v{state["ref"].revision}'
            if state["awaiting"]:
                text += f'  ·  等待 v{state["awaiting"]}'
            self.status.setText(text)

        def skip(self):
            i = self.selected
            recover = self.tiles[i].source_status()["state"] != "valid"
            self.revs[i] += 1 if recover else 2
            self.tiles[i].apply_event(self.packet(i,full=recover))
            self.update_state()

        def disconnect_selected(self):
            i = self.selected
            if self.tiles[i].source_status()["state"]=="offline":
                self.revs[i] += 1
                self.tiles[i].apply_event(self.packet(i))
            else:
                self.tiles[i].set_disconnected()
            self.update_state()

        def advance(self):
            self.cursor = (self.cursor+1)%len(self.tiles)
            i = self.cursor
            if i != self.selected and self.tiles[i].source_status()["state"]=="valid":
                self.revs[i] += 1
                self.states[i] = (self.states[i]+1)%4
                self.tiles[i].apply_event(self.packet(i))

    def load(source,token,cancel):
        names = {r["careunit"] for r in _hospital_rows(source,"transfers",cancel)
                 if r["careunit"] and r["careunit"]!="Unknown"}
        return token,tuple(sorted(names,key=lambda s:(len(s),s))[:3])

    def apply(ward,data):
        ward.install(data)
        return "仅科室名来自原表。位置、设备和占用状态均为本地模拟。"

    return _file_example(parent,Ward,load,apply,directory=True,prompt="打开 hosp 目录",
                         sample=_mimic(root,tables=("transfers",)))


def medical_web_parts(parent=None, *, root=None):
    """按响应类型查看 DICOMweb 本地查询、原始实例和逐条存储回执。

    切换资源树、响应头和原始载荷，选择不同的实例查看 UID、分段位置、状态及原因码。可另选本地查询 JSON。

    示例文件仅包含 MR 图像。Demo 抽取实例标识，在本地模拟乱序取回及部分失败的存储响应。不会联网收发医疗信息。
    """
    from hashlib import sha256
    import json
    from pathlib import Path
    from InstructionX_UIKit.medical import (
        DicomWebPartsView, SourceSet, DocumentRef, read_dicom, read_dicomweb,
    )

    folder = (Path.cwd() if root is None else Path(root))/"data/medical/qin/mr-t2"

    def sample(cancel):
        files = SourceSet.local(folder)
        verified = {}
        for name in files.names:
            if name.lower().endswith(".dcm"):
                cancel.check()
                if files.size(name)>4<<20 or len(verified)>=36:
                    raise ValueError("source")
                verified[name] = files.read(name, cancel=cancel)
        digest = sha256(b"".join(sorted(sha256(b).digest() for b in verified.values())))
        if digest.hexdigest() != "24d327d0dcd6c23fd9de59e21213e60333cdd51a38a25a0fc4ea92206a71b8d5":
            raise ValueError("checksum")
        return SourceSet(verified)

    def load(source, token, cancel):
        if token.source_id == "manual":
            return read_dicomweb(source, DocumentRef(token,"local"), "QIDO-RS", cancel=cancel), {}, None

        def attr(vr, *values):
            return dict(vr=vr,Value=values)

        def response(key, service, data, status):
            raw = SourceSet({"r":json.dumps(data).encode()})
            return read_dicomweb(raw, DocumentRef(token,key), service, http=status, cancel=cancel,
                                 tags=("00080060",), preview=True)

        query, replies, wado, classes = [], [], [], {}
        for name in sorted(source.names):
            doc = read_dicom(source, name=name, cancel=cancel)
            if doc.value(0x00080060) != "MR":
                continue
            uid, storage = doc.value(0x00080018), doc.value(0x00080016)
            classes[storage] = "MR Image"
            query.append({"00080016":attr("UI",storage), "00080018":attr("UI",uid),
                          "00080060":attr("CS",doc.value(0x00080060))})
            replies.append({"00081150":attr("UI",storage), "00081155":attr("UI",uid)})
            wado.append(b"--QIN\r\nContent-Type: application/dicom\r\nContent-Location: /instances/"
                        +uid.encode()+b"\r\n\r\n"+source.read(name, cancel=cancel)+b"\r\n")
            if len(query)==5:
                break
        replies[-2]["00081196"] = attr("US",0xB000)
        replies[-1]["00081197"] = attr("US",0xC122)
        q = response("query","QIDO-RS",query,200)
        w = read_dicomweb(SourceSet({"r":b"".join(reversed(wado))+b"--QIN--\r\n"}),
                          DocumentRef(token,"instances"), "WADO-RS", http=200, cancel=cancel,
                          content_type='multipart/related; type="application/dicom"; boundary="QIN"',
                          tags=("00080060",))
        s = response("receipt","STOW-RS",{"00081199":attr("SQ",*replies[:-1]),
                                         "00081198":attr("SQ",replies[-1])},202)
        return q+w+s, classes, s[-1].ref.key

    def apply(view, data):
        if data is None:
            view.clear()
            return
        parts, classes, current = data
        view.set_document(parts, classes=classes, selected=current, reasons={
            ("warning",0xB000):"模拟存储时调整了部分数据元素。",
            ("failed",0xC122):"模拟接收端无法解析部分数据元素。",
        })
        return "本地 MR 实例，Demo 模拟乱序取回和存储回执，未发送请求。" if current else f"{len(parts)} 个本地查询结果"

    sample_data = dict(key="qin-t2", load=sample, path=folder/"sr-00.dcm",
                       url="https://www.cancerimagingarchive.net/collection/qin-prostate-repeatability/",
                       hint="请从下载页获取配套的 T2、SEG 和 SR 文件。")
    return _file_example(parent, DicomWebPartsView, load, apply, prompt="选择查询 JSON", sample=sample_data)


def medical_hl7(parent=None, *, root=None):
    """在 ER7 原文和下方字段、分量之间双向定位，比较转义前后的值。

    选择原文中的项目名，在结构区查看对应段与分量，再点击另一字段。顶部可切换联动、原文或结构。

    Demo 把公开检验表的部分字段写入本地模拟 ORU 信封，排除患者编号、日期及备注。也可选择一条授权的本地 ER7 消息。
    """
    from itertools import islice
    from InstructionX_UIKit.medical import Hl7MessageView, DocumentRef, SourceSet, read_hl7

    def load(source, token, cancel):
        if token.source_id != "manual":
            def encode(value):
                codes = dict(zip("|^~\\&","FSRET"))
                return "".join("\\"+codes[c]+"\\" if c in codes else c for c in value)
            records = _lab_snapshot(source,token,cancel,full=True)
            lines = ["MSH|^~\\&|DEMO|LOCAL|UIKIT|LOCAL|||ORU^R01|SIM|T|2.5.1||||||UNICODE UTF-8"]
            for n,item in enumerate(islice(records,6),1):
                v = item.values
                lines.append(f"OBX|{n}|ST|{encode(v['code'])}^{encode(v['name'])}^labevents||"
                             f"{encode(v['value'])}|{encode(v['unit'])}")
            source = SourceSet({"message":("\r".join(lines)+"\r").encode()})
        return read_hl7(source, DocumentRef(token,"message"), cancel=cancel)

    def apply(view, doc):
        if doc is None:
            view.clear()
            return
        demo = doc.ref.token.source_id!="manual"
        names = {"OBX-1":"段内序号","OBX-2":"值类型","OBX-3":"检验项目","OBX-5":"原始值","OBX-6":"单位",
                 "OBX-3.1":"项目编码","OBX-3.2":"项目名","OBX-3.3":"来源表"}
        view.set_document(doc,names=names if demo else None,
                          selected=(2,3,1,2,1) if demo and doc.at((2,3,1,2,1)) else None)
        if doc.issue:
            return "仅查看原文，请核对错误位置。"
        return "实验室表原始列，由 Demo 模拟封装，未投递或发送 ACK。" if demo else f"本地消息，{len(doc.segments)} 段"

    return _file_example(parent,Hl7MessageView,load,apply,prompt="选择 ER7 文件",
                         sample=_mimic(root,tables=("labevents","d_labitems")))


def medical_fhir(parent=None, *, root=None):
    """从 Bundle 展开检验项目、未知扩展及本地引用，对照 JSON 或 XML 原文中的实际位置。

    从右侧核对目标类型和标识，再按定位引用目标。切换下方示例可以用两种序列化查看同一组字段。

    来源是公开的检验表。资源、扩展及引用由 Demo 在内存中构造，用于演示定位，未执行临床业务或访问远端。
    """
    from itertools import islice
    import json
    import xml.etree.ElementTree as ET
    from InstructionX_UIKit.medical import FhirResourceView, DocumentRef, SourceSet, read_fhir

    def load(source,token,cancel):
        if token.source_id=="manual":
            fmt = "xml" if source.prefix().removeprefix(bytes.fromhex("efbbbf")).lstrip().startswith(b"<") else "json"
        else:
            fmt = token.source_id
            items = []
            for n,event in enumerate(islice(_lab_snapshot(source,token,cancel,full=True),4),1):
                v = event.values
                resource = dict(resourceType="Observation",id=f"row-{n}",
                                extension=[dict(url="urn:demo:source",valueString=v["source"])],
                                status="unknown",code=dict(text=v["name"]),valueString=v["value"])
                if v["unit"]:
                    resource["extension"].append(dict(url="urn:demo:unit",valueString=v["unit"]))
                items.append(resource)
            refs = [dict(reference="Observation/"+obj["id"]) for obj in items]
            items.append(dict(resourceType="DiagnosticReport",id="local",status="unknown",
                              code=dict(text="Demo"),result=refs))
            entries = [dict(resource=v) for v in items]
            if fmt=="json":
                raw=json.dumps(dict(resourceType="Bundle",type="collection",entry=entries),
                               ensure_ascii=False,indent=2).encode()
            else:
                def pack(parent, fields):
                    for key,obj in fields.items():
                        if key=="resourceType":
                            continue
                        for v in obj if isinstance(obj,list) else [obj]:
                            if key=="url":
                                parent.set("url",v)
                            elif isinstance(v,dict):
                                child=ET.SubElement(parent,key)
                                if key=="resource":
                                    child=ET.SubElement(child,v["resourceType"])
                                pack(child,v)
                            else:
                                ET.SubElement(parent,key,value=v)
                element=ET.Element("Bundle",xmlns="http://hl7.org/fhir")
                pack(element,dict(type="collection",entry=entries))
                ET.indent(element)
                raw=ET.tostring(element,encoding="utf-8")
            source=SourceSet({"r":raw})
        return read_fhir(source,DocumentRef(token,"bundle"),format=fmt,cancel=cancel)

    def apply(view,doc):
        if doc is None:
            view.clear()
            return
        view.set_document(doc,selected=next(iter(doc.links),None))
        n = len(doc.resources)
        return (f"{n} 项资源  ·  Demo 模拟封装，扩展和引用仅供本地演示。"
                if doc.ref.token.source_id!="manual" else f"{n} 项本地资源")

    base = _mimic(root,tables=("labevents","d_labitems"))
    samples = tuple(dict(base,key=k,title=k.upper()) for k in ("json","xml"))
    return _file_example(parent,FhirResourceView,load,apply,prompt="选择 R4 文档",sample=samples)


def medical_wst(parent=None, *, root=None):
    """查看 WS/T 846.3—2024 科室信息注册请求的代表结构及 XML 原始位置。

    选择消息体内的编号或科室名称，查看底部的说明、原始值与约束。展开本地扩展比较没有映射的属性。

    科室名称取自公开转科表。标识、消息头和扩展由 Demo 模拟，不执行注册，手动打开仅采用第 3 册对应模板。
    """
    import xml.etree.ElementTree as ET
    from InstructionX_UIKit.medical import (
        DocumentRef, Wst846MessageView, SourceSet, wst_template, read_wst846,
    )

    def load(source,token,cancel):
        path = "controlActProcess/subject/registrationRequest/subject1/assignedEntity/"
        template = wst_template(3,revision="Demo-1",fields={
            path+"id/item/@extension":dict(label="医疗卫生机构科室号",cardinality="1..1",constraint="R · 必填",
                                            type="字符串 · 最长 50",source="WS/T 846.3"),
            path+"name/item/part/@value":dict(label="科室名称",cardinality="0..1",constraint="O · 可选",
                                              type="DE08.10.026.00",source="WS/T 846.3"),
        })
        if token.source_id!="manual":
            rows = _hospital_rows(source,"transfers",cancel)
            unit = next(r["careunit"] for r in rows if r["careunit"] and r["careunit"]!="Unknown")
            msg = ET.Element(template.root,xmlns=template.namespace,ITSVersion="XML_1.0")
            ET.SubElement(msg,"id",extension="SIM")
            ET.SubElement(msg,"interactionId",extension=template.root)
            ET.SubElement(msg,"processingCode",code="T")
            act = ET.SubElement(msg,"controlActProcess",classCode="CACT",moodCode="EVN")
            def branch(node, path, **attrs):
                for key in path.split("/"):
                    node = ET.SubElement(node,key)
                node.attrib.update(attrs)
                return node
            entity = branch(act,"subject/registrationRequest/subject1/assignedEntity")
            branch(entity,"id/item",root="2.16.156.10011.1.26",extension="SIM-UNIT")
            branch(entity,"name/item/part",value=unit)
            branch(act,"extension/component/observation/value",value="transfers")
            ET.indent(msg)
            source=SourceSet({"xml":ET.tostring(msg,encoding="utf8",xml_declaration=False)})
        return read_wst846(source, DocumentRef(token,"wst"),part=3,edition="2024",template=template,cancel=cancel)

    def apply(view,doc):
        if doc is None:
            view.clear()
            return
        view.set_document(doc)
        if doc.issue:
            return "分册或模板不符，仅显示原文。"
        return ("公开科室名，消息及扩展为 Demo 模拟，未发送。"
                if doc.ref.token.source_id!="manual" else "第 3 册本地文档")

    return _file_example(parent,Wst846MessageView,load,apply,prompt="选择第 3 册 XML",
                         sample=_mimic(root,tables=("transfers",)))


def medical_vendor(parent=None, *,root=None):
    """逐列查看已授权值、单位和显示字段的对应关系，左右选区同步。

    可按字段筛选，切换全部、已映射与未映射。点击撤销会移除当前对照，再按读取示例重新授权。

    监护记录只提供数据，时间映射到毫秒和未映射列由 Demo 设定。也可打开相同列名的本地 CSV。
    """
    from hashlib import sha256
    from pathlib import Path
    from InstructionX_UIKit.components import Button
    from InstructionX_UIKit.medical import (
        SourceSet, FieldTree, VendorIdentity, VendorRule, VendorDictionary, VendorFieldView,
        DocumentRef, vendor_fields,
    )

    directory="data/medical/bidmc/1.0.0/bidmc_csv"
    path=(Path.cwd() if root is None else Path(root)).resolve()/directory/"bidmc_01_Numerics.csv"

    def original(cancel):
        if path.resolve()!=path or path.stat().st_size!=7644:
            raise ValueError
        raw=SourceSet.local(path).read(cancel=cancel)
        if sha256(raw).hexdigest()!="27d43794cf2e7150db10e8bfe61d2bfdb26873a8f1629ffc5fbee5c9a4eb6ef5":
            raise ValueError
        return SourceSet({"n":raw})

    def load(source,token,cancel):
        if source.size()>2<<20:
            raise ValueError
        schema=("Time [s]","HR","PULSE","RESP","SpO2")
        units=("s","bpm","bpm","次/分","%")
        raw=source.read(cancel=cancel)
        lines=raw.splitlines(keepends=True)
        if tuple(key.strip() for key in lines[0].decode("utf-8-sig").split(","))!=schema:
            raise ValueError
        ident=VendorIdentity("demo","监护 CSV" if token.source_id!="manual" else "CSV","Demo","1")
        table=VendorDictionary(ident,"Demo 1.0",(
            VendorRule(schema[0],"sample.time",units[0],"ms",scale="1000"),
            VendorRule(schema[1],"display.hr",units[1]),
            VendorRule(schema[2],"display.pulse",units[2]),
            VendorRule(schema[4],"display.spo2",units[4]),
        ))
        pos,rows=len(lines[0]),[]
        for n,line in enumerate(lines[1:]):
            if n%64==0:
                cancel.check()
            values=line.rstrip(b"\r\n").split(b",")
            if len(values)!=len(schema) or n>=10000 or any(len(v)>128 for v in values):
                raise ValueError
            offset=pos
            for k,v,u in zip(schema,values,units):
                rows.append(FieldTree(k,v.decode("ascii"),span=(offset,offset+len(v)),metadata={"unit":u}))
                offset+=len(v)+1
            pos+=len(line)
        tree=FieldTree("csv",children=tuple(rows))
        return vendor_fields(tree,DocumentRef(token,"table"),ident,dictionary=table,reveal=schema,cancel=cancel)

    def apply(view,data):
        if data is None:
            view.revoke()
            return
        generation=view.authorize(data.ref.token,data.revision)
        view.set_document(data,generation=generation,selected="15" if len(data.rows)>15 else "0")
        return f"{len(data.rows)} 个字段，映射规则由 Demo 定义，未授权复制。"

    sample=dict(key="bidmc",load=original,path=path,directory=directory,name=path.name,
                url="https://physionet.org/content/bidmc/1.0.0/bidmc_csv/#files")
    page=_file_example(parent,VendorFieldView,load,apply,prompt="打开同格式 CSV",sample=sample)
    cancel_button=Button("撤销",parent=page)
    def revoke():
        page.stop()
        page.view.revoke()
        page.status.setText("已撤销，重新选择数据可再次查看。")
    cancel_button.clicked.connect(revoke)
    page.layout().itemAt(1).layout().addWidget(cancel_button)
    return page


def medical_curved(parent=None, *, root=None):
    """沿宿主给出的控制点展开已标定的规则体，并同步相邻截面。

    在路径编辑模式下拖动控制点，或用方向键选点、Ctrl 加方向键微调。滚轮切换截面，单击展开图改变高度。

    点击定位到原图查看原空间十字线。路径与显示窗由 Demo 指定，仅用于演示几何关系。
    """
    import numpy as np
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDialog, QVBoxLayout
    from InstructionX_UIKit.medical import ArchPath, CrosshairLayer, CurvedReformatView, MprView

    class View(CurvedReformatView):
        def __init__(self, parent):
            super().__init__(parent)
            self.set_texts({"archRoute":"重建路径", "archUnfold":"曲面展开"})
            self.locate_requested.connect(self.original)
            self.dialog = None

        def release(self):
            if self.dialog is not None:
                self.dialog.close()
                self.dialog = None
            self.clear()

        def original(self, state):
            if state["ref"] != self.volume.ref or state["revision"] != self.path.revision:
                return
            if self.dialog is not None:
                self.dialog.close()
            dlg = self.dialog = QDialog(self)
            dlg.setAttribute(Qt.WA_DeleteOnClose)
            dlg.setWindowTitle("原图定位  ·  " + " / ".join(str(i) for i in state["voxel"]))
            layout = QVBoxLayout(dlg)
            self.source_view = MprView(dlg, layout="linked")
            layout.addWidget(self.source_view)
            CrosshairLayer(self.source_view, mode="snap")
            self.source_view.set_document(self.volume)
            self.source_view.set_window(*self.display_window)
            self.source_view.set_position(state["voxel"], space="index")
            dlg.finished.connect(self.closed)
            dlg.resize(900, 564)
            dlg.open()

        def closed(self, result):
            self.dialog = None
            self.source_view = None

    from dataclasses import replace
    from pathlib import Path
    from InstructionX_UIKit.medical import read_nifti

    directory = "data/medical/dentvoxel/v5"
    folder = (Path.cwd() if root is None else Path(root)).resolve()/directory
    name = "img0001.nii.gz"

    def original_file(cancel):
        return _research_cache(folder, name, 88260918,
            "bfa4fa7620532fecfc613b4a5679f7acf2104b53e773f66f77a705277352db41",
            266393952, "acf0380b1400a40d245cbb2fb6217a17899bbc9a92ff8d02dd127a1a107f312b",
            cancel, decoded_bytes=256 << 20)

    dental = dict(key="dentvoxel", title="牙科 CBCT", directory=directory, path=folder/name,
                  name=name, load=original_file, url="https://doi.org/10.6084/m9.figshare.31239889.v5")

    def load(source, token, cancel):
        if token.source_id == "dentvoxel":
            v = read_nifti(source,token,key="dentvoxel-1",cancel=cancel)
            # 仅对这份已校验原片使用手工路径。强度范围核对后无损压紧存储。
            if (v.voxels.shape != (344,440,440) or v.voxels.dtype.kind != "i" or
                    v.voxels.min() < -32768 or v.voxels.max() > 32767 or v.dimensions["conflict"]):
                raise ValueError("扫描不匹配")
            volume = replace(v, voxels=v.voxels.astype(np.int16))
            cancel.check()
            xy = [(122,195),(133,176),(148,141),(159,113),(166,89),(178,68),(195,62),(210,55),
                  (225,55),(242,56),(260,64),(277,82),(285,109),(294,137),(307,171),(317,190)]
            xyz = [(x,y,137) for x,y in xy]
            path = ArchPath(volume.ref,volume.geometry.to_world(xyz),(0,0,1),0)
            return volume,path,(1100,3500)
        volume = _dicom_volume(source, token, cancel)
        nz,ny,nx = volume.voxels.shape
        if token.source_id == "shark":
            points = np.array([[.26,.55],[.3,.46],[.41,.395],[.54,.395],[.65,.46],[.7,.55]])
            z = 49
            window = (130,650)
        else:
            points = np.array([[.18,.71],[.23,.4],[.38,.23],[.62,.23],[.77,.4],[.82,.71]])
            z = (nz-1)//2
            low,high = np.percentile(volume.voxels[z], (.2,99.9))*volume.slope+volume.intercept
            window = ((low+high)*.5,max(1.,abs(high-low)))
        coords = np.column_stack((points*[nx-1,ny-1], np.full(len(points),z)))
        geo = volume.geometry
        up = np.cross(geo.affine[:3,0],geo.affine[:3,1])
        if up@geo.affine[:3,2] < 0:
            up = -up
        path = ArchPath(volume.ref,geo.to_world(coords),up,0)
        return volume,path,window

    def apply(view, data):
        view.release()
        if not data:
            return
        volume,path,window = data
        view.display_window = window
        if volume.ref.token.source_id == "dentvoxel":
            view.set_texts({"archRoute":"牙弓路径","archUnfold":"牙弓展开"})
            view.set_document(volume,path,fractions=path.distances[1:-1]/path.length,visible=5,
                              height=28.,span=19.,thickness=1.2,projection="mean",selected=8,
                              window=window,title="CBCT / 下颌")
            return "0.3 mm  ·  440 × 440 × 344  ·  拖动路径控制点或点击截面，定位到原图。"
        view.set_texts({"archRoute":"重建路径", "archUnfold":"曲面展开"})
        view.set_document(volume,path,fractions=(np.arange(14)+.5)/14,visible=5,selected=8,
                          height=path.length*.27,span=path.length*.19,thickness=0.,projection="plane",
                          window=window,title="CT" if volume.ref.token.source_id == "shark" else "DICOM")
        return "滚轮切换截面，选择路径编辑后可拖动控制点。路径仅为示意。"

    return _file_example(parent, View, load, apply, directory=True, gpu=True,
                         prompt="选择 DICOM 目录", sample=(dental,*_ct_samples(root)))


def _periodontal_public(source, cancel):
    """只读一份已核验的牙周记录转存文件。只解开 168 列位点，不取身份或其他记录字段。"""
    from compression import zstd
    from hashlib import sha256
    from re import finditer, escape
    from struct import iter_unpack

    if source.size() != 1141764:
        raise ValueError("文件大小")
    data = source.read(cancel=cancel)
    if sha256(data).hexdigest() != "92b86a827ac3cb4b0afb360d8377c7951f0569f8bbfbf90a219eadb278f35ac2":
        raise ValueError("文件版本")

    # 该版本每列一页字典和一页带可空位图的字典索引。无效文件在进入这里前已经拒绝。
    positions = [m.start() for m in finditer(escape(bytes.fromhex("28b52ffd")),data)]
    if len(positions) != 1016:
        raise ValueError("页结构")

    def page(i):
        decoder = zstd.ZstdDecompressor()
        block = decoder.decompress(data[positions[i]:positions[i+1]],max_length=65536)
        if not decoder.eof:
            raise ValueError("数据页")
        return block

    def expand(data, bits, count):
        cursor = 0
        mask = (1<<bits)-1
        values = []
        while len(values)<count:
            run, shift = 0,0
            while True:
                b = data[cursor]
                cursor += 1
                run |= (b&127)<<shift
                if b<128:
                    break
                shift += 7
            if run & 1:
                for _ in range(run>>1):
                    word = int.from_bytes(data[cursor:cursor+bits],"little")
                    values.extend((word>>(j*bits))&mask for j in range(8))
                    cursor += bits
            else:
                values.extend([data[cursor]]*(run>>1))
                cursor += 1
        return values[:count]

    def column(k):
        dictionary = [int(n) for n, in iter_unpack("<d",page(k*2))]
        block = page(k*2+1)
        split = 4+int.from_bytes(block[:4],"little")
        defined = expand(block[4:split],1,4669)
        ids = iter(expand(block[split+1:],block[split],sum(defined)))
        return [dictionary[next(ids)] if flag else None for flag in defined]

    matrix = {}
    for i,code in enumerate((*range(2,16),*range(18,32))):
        cancel.check()
        for j,site in enumerate("DMSPLA"):
            matrix[code,site] = column(4+i*18+6+j)
    return matrix


def medical_periodontal(parent=None, *, root=None):
    """沿患者方向查看每牙六个位点，用同一份原始记录建立可重置的本地草稿。

    顶部切换上下颌；点击数据格切换位点与期次，方向键移动，空格切换原始记录与练习稿。

    原数据只有一次检查。练习稿的初始值复制自原始记录，确认编辑只改本机内存，重新读取即可恢复。
    """
    from pathlib import Path
    from InstructionX_UIKit.medical import PeriodontalChart, DocumentRef, SourceSet

    directory = "data/medical/nhanes/2013-2014"
    path = (Path.cwd() if root is None else Path(root))/directory/"OHXPER_H.parquet"
    file = dict(key="nhanes-perio", title="牙周位点", path=path, name=path.name,
                directory=directory, load=lambda _:SourceSet.local(path),
                url="https://huggingface.co/datasets/jamesjiadazhan/NHANES/blob/main/data/2013-2014/Examination/OHXPER_H.parquet")
    sites = ("近中颊侧","中央颊侧","远中颊侧","近中舌侧","中央舌侧","远中舌侧")
    codes = [str(q*10+i) for q in (1,2,4,3) for i in (range(8,0,-1) if q in (1,4) else range(1,9))]
    periods = ("练习稿","原记录")

    def load(source,token,cancel):
        matrix = _periodontal_public(source,cancel)
        by_tooth = {}
        for code in codes:
            q, n = map(int,code)
            u = {1:9-n,2:8+n,3:25-n,4:24+n}[q]
            measurements = {}
            for site,suffix in zip(sites,"SMDALP"):
                column = matrix.get((u,suffix))
                raw = None if column is None else column[279]
                measurements[site] = None if raw == 99 else raw
            by_tooth[code] = measurements
        return DocumentRef(token,"sites"),by_tooth

    class Example(PeriodontalChart):
        def __init__(self,parent):
            super().__init__(parent)
            self.site_selected.connect(self.select)
            self.site_edited.connect(self.edit)

        def select(self,location):
            self.set_read_only(location["period"] == periods[1])

        def edit(self,result):
            if result["period"] == periods[0] and result["state"] in ("empty","number"):
                self.set_measurement(result["ref"],result["tooth"],result["site"],
                                     result["period"],result["raw"])

    def apply(view,data):
        if not data:
            view.clear()
            return
        ref,measurements = data
        view.set_document(ref,codes,sites=sites,periods=periods,
                          values={period:measurements for period in periods},
                          short_labels={s:s[0] for s in sites}, faces=("颊 / 唇侧","腭 / 舌侧"),
                          metric="探诊深度 PD",unit="mm",ticks=(0,2,4,6,8),
                          hint="近、中、远依次表示近中、中央、远中",precision=1)
        view.set_plot_editing(1)
        view.select_site("16",sites[0])
        return "原记录仅一次。可在练习稿上拖动描点，短横线为未测，重读恢复。"

    return _file_example(parent,Example,load,apply,prompt="选择位点文件",sample=file)


def medical_body_site(parent=None, *, root=None):
    """并排查看正面与背面，按患者侧别选择部位。列表中的序号和图上相同。

    单击着色，拖动平移，滚轮缩放，按 M 镜像。窄窗口点击列表可复核当前选择。

    本例仅从公开字典确认部位名称。轮廓、已有标记和初始选择均为 Demo 绘制的交互示意。
    """
    from math import cos, sin, pi
    from InstructionX_UIKit.medical import BodyMarker, BodyRegion, BodySiteMap, DocumentRef

    def artwork():
        regions, lines = [], []

        def points(poly, flip=False, smooth=True):
            seq = [((180-x if flip else x)/180,y/380) for x,y in poly]
            if smooth:
                for _ in range(2):
                    seq = [(a[0]*t+b[0]*(1-t),a[1]*t+b[1]*(1-t))
                           for a,b in zip(seq,seq[1:]+seq[:1]) for t in (.82,.18)]
            return tuple(seq)

        def symmetric(poly):
            return poly+[(180-x,y) for x,y in poly[::-1]]

        for view in ("front","back"):
            front = view=="front"

            def zone(key,title,poly,side="center",flip=False,anchor=None,smooth=True):
                anchor = points([anchor],flip,False)[0] if anchor else None
                regions.append(BodyRegion(view+"-"+side+"-"+key,title,view,side,
                                          points(poly,flip,smooth),anchor))

            def detail(poly,flip=False):
                lines.append((view,points(poly,flip,False)))

            zone("neck","颈部",symmetric([(79,35),(79,50),(72,54),(85,66)]))
            zone("head","头部",symmetric([(86,3),(78,6),(73,13),(73,23),(70,23),(71,30),
                                         (74,32),(77,40),(86,47)]))
            zone("trunk","腹部" if front else "下背部",symmetric([(52,89),(59,118),(59,132),
                 (52,160),(66,155),(82,162),(89,169)]))
            zone("pelvis","骨盆区" if front else "骶部",symmetric([(53,155),(73,156),(89,166),
                 (89,175),(77,184),(56,185),(52,177)]))
            for flip in (False,True):
                side = "right" if front!=flip else "left"
                prefix = "右" if side=="right" else "左"
                zone("pectoral",prefix+("胸部" if front else "肩胛区"),[(89,65),(76,51),(61,56),
                     (49,60),(49,84),(53,96),(74,100),(89,96)],side,flip,(69,80))
                zone("arm",prefix+"上臂",[(53,59),(45,62),(41,72),(35,91),(30,110),(38,119),
                     (47,100),(54,87),(55,74)],side,flip)
                zone("forearm",prefix+"前臂",[(31,109),(25,116),(21,131),(13,164),(24,166),
                     (32,146),(40,124),(40,116)],side,flip,(29,132))
                zone("hand",prefix+"手部",[(13,163),(7,170),(1,181),(3,184),(9,178),(8,190),
                     (10,193),(13,181),(12,196),(15,196),(17,182),(17,197),(20,196),(21,183),
                     (22,193),(24,192),(26,174),(24,165)],side,flip,smooth=False)
                zone("thigh",prefix+"大腿",[(52,159),(65,160),(86,171),(90,183),(85,208),
                     (82,239),(79,259),(59,259),(57,233),(52,204),(50,177)],side,flip)
                zone("knee",prefix+"膝部",[(59,251),(78,250),(79,266),(76,278),(59,275),(58,261)],
                     side,flip)
                zone("calf",prefix+"小腿",[(59,273),(76,274),(79,289),(77,315),(73,338),
                     (73,354),(61,355),(61,339),(56,310),(55,289)],side,flip,(67,305))
                zone("foot",prefix+"足部",[(61,351),(73,351),(75,360),(72,374),(55,375),
                     (50,372),(53,365),(58,358)],side,flip)
                if front:
                    detail([(76,24),(79,23),(84,24)],flip)
                    detail([(90,66),(79,64),(64,62),(59,65)],flip)
                    detail([(86,69),(86,92),(76,94),(58,92)],flip)
                    detail([(84,101),(72,104),(66,111),(59,126),(66,133),(71,140)],flip)
                    detail([(60,197),(64,209),(67,233),(71,247)],flip)
                    detail([(62,259),(67,257),(74,258),(75,265),(71,270),(65,269),(62,259)],flip)
                    detail([(66,279),(64,301),(68,325),(68,350)],flip)
                    detail([(54,367),(61,365),(72,366)],flip)
                else:
                    detail([(76,56),(84,62),(88,80),(89,127),(87,142)],flip)
                    detail([(60,80),(70,75),(81,76),(78,90),(72,100),(64,92),(60,80)],flip)
                    detail([(55,104),(69,115),(84,132),(87,147)],flip)
                    detail([(59,120),(70,129),(80,143)],flip)
                    detail([(58,163),(64,172),(76,175),(88,170)],flip)
                    detail([(66,244),(72,226),(73,206),(80,190)],flip)
                    detail([(60,280),(64,284),(68,295),(67,327),(70,347)],flip)
                    detail([(76,280),(72,284),(68,295)],flip)
                detail([(46,91),(42,102),(39,113)],flip)
                detail([(35,120),(31,131),(23,150),(20,161)],flip)
            if front:
                detail([(87,30),(89,31),(92,31),(93,30)])
                detail([(85,35),(89,36),(91,36),(95,35)])
                detail([(90+1.1*cos(i*pi/6),131+1.1*sin(i*pi/6)) for i in range(13)])
            else:
                detail([(90,53),(90,139)])
                detail([(90,155),(90,171)])
        return regions,lines

    def load(source,token,cancel):
        targets = {"right forearm","left lower leg","left front wall of thorax","right scapular region"}
        for row in _hospital_rows(source,"d_icd_diagnoses",cancel):
            text = row["long_title"].lower()
            targets = {s for s in targets if s not in text}
            if not targets:
                break
        if targets:
            raise ValueError("术语未找到")
        return DocumentRef(token,"regions")

    def apply(view,ref):
        view.clear()
        if not ref:
            return
        regions,lines = artwork()
        marks = (BodyMarker("one","front-left-pectoral",(111/180,80/380)),
                 BodyMarker("two","back-right-pectoral",(111/180,80/380)))
        view.set_document(ref,regions,aspect=180/380,markers=marks,lines=lines,multiple=True,
                          selected=("front-right-forearm","back-left-calf"))
        return "轮廓和标记为示意。滚轮缩放，拖动平移，按 M 切换镜像。"

    return _file_example(parent,BodySiteMap,load,apply,directory=True,prompt="选择字典目录",
                         sample=_mimic(root,tables=("d_icd_diagnoses",)))
