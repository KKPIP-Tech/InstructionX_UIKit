# -*- coding: utf-8 -*-
"""医疗分类的外部来源与可选的本地预览。只接受发布方原始文件对。"""


def medical_sources(parent=None, *, root=None):
    """用 ChartWidget 预览本地心电记录，切换导联并对照不同时间段。

    将配套文件放入指定目录后点击「重新读取」。运行独立脚本时，默认从当前工作目录查找。

    示例仅核验 PTB-XL v1.0.3 的一对文件，不自动下载或上传数据。实际应用由开发者提供输入。
    """
    from hashlib import sha256
    from pathlib import Path
    import numpy as np
    from PySide6.QtCore import Qt, QUrl
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QVBoxLayout, QWidget
    from InstructionX_UIKit.charts import ChartWidget
    from InstructionX_UIKit.components import Button, ComboBox, SegmentedControl
    from InstructionX_UIKit.theme import T, set_font, set_property

    url = "https://physionet.org/content/ptb-xl/1.0.3/records500/00000/#files"
    directory = "data/medical/ptb-xl/1.0.3/"

    def read_file(folder, suffix, size, digest):
        path = folder / ("00001_hr." + suffix)
        if not path.is_file():
            raise FileNotFoundError(path.name)
        with path.open("rb") as stream:
            content = stream.read(size + 1)
        if len(content) != size or sha256(content).hexdigest() != digest:
            raise ValueError(path.name)
        return content

    def read_record(folder):
        # 两个摘要均来自 PhysioNet 的 SHA256SUMS.txt。仅在原件一致时解释该记录的布局。
        header = read_file(folder, "hea", 605, "c0ca9920530399329471389871e18828fb22f9eeea60932dccf077f33750c788")
        data = read_file(folder, "dat", 120000, "0797d0a8c43d5cc05bb0a73026a0f6d9f358b459849674ebd38abd9120241bcf")
        first, *channels = header.decode("ascii").splitlines()
        count, rate, length = map(int, first.split()[1:])
        # 此记录是小端交错 16 位，12 路均为 1000(0)/mV，原始整数单位恰为微伏。
        signal = np.frombuffer(data, dtype="<i2").reshape(length, count)
        return [row.split()[-1] for row in channels], rate, signal

    class Preview(QWidget):
        """用 Preview(parent, root=项目根目录) 嵌入，独立运行时使用当前工作目录。"""

        def __init__(self, parent=None, *, root=None):
            super().__init__(parent)
            self.folder = (Path.cwd() if root is None else Path(root)) / directory
            self.setWindowTitle("PTB-XL 十二导联心电数据")
            self.body = QVBoxLayout(self)
            self.body.setSpacing(T("layout.gutter"))
            if parent is not None:
                self.body.setContentsMargins(0, 0, 0, 0)

            header = self.row()
            title = QLabel("PTB-XL  v1.0.3", self)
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
            selectors.addWidget(self.lead)
            selectors.addWidget(self.period)
            selectors.addStretch()
            self.lead.currentIndexChanged.connect(self.plot)
            self.period.currentChanged.connect(self.plot)
            self.chart = None
            self.signal = None
            self.state = self.line("")
            self.line("Wagner 等，Scientific Data 7, 154 (2020)  ·  PhysioNet  ·  CC BY 4.0")
            self.line("从 Files 下载 00001_hr.hea 和 00001_hr.dat，保留文件名。", "lg", role="primary")
            self.line("本地目录  ·  " + directory)

            actions = self.row()
            browse = Button("打开 PhysioNet 下载目录", variant="primary", size="lg", parent=self)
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
                self.resize(720, self.body.heightForWidth(720))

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
            self.status.setText("已复制 PhysioNet 下载目录链接。")

        def refresh(self):
            self.signal = None
            try:
                names, self.rate, samples = read_record(self.folder)
            except FileNotFoundError:
                message = "未找到完整的本地记录。请按下方说明下载两个文件，再点击「重新读取」。"
            except OSError:
                message = "无法读取本地文件，请检查目录和访问权限。"
            except ValueError:
                message = "文件校验失败。请重新下载 PTB-XL v1.0.3 的原始文件对。"
            else:
                if self.chart is None:
                    self.chart = ChartWidget(self)
                    self.chart.setMinimumHeight(T("space.16") * 4)
                    self.body.insertWidget(self.body.indexOf(self.state), self.chart)
                if not self.lead.count():
                    self.lead.addItems(["导联 " + name for name in names])
                    self.lead.setCurrentIndex(names.index("II"))
                self.signal = samples
                message = "本地记录 00001_hr  ·  文件校验通过  ·  仅供开发预览"
                self.plot()
            if self.signal is None and self.chart is not None:
                self.body.removeWidget(self.chart)
                self.chart.hide()
                self.chart.deleteLater()
                self.chart = None
            self.lead.setVisible(self.signal is not None)
            self.period.setVisible(self.signal is not None)
            self.state.setText(message)

        def plot(self):
            if self.signal is None or self.lead.currentIndex() < 0:
                return
            start, end = ((0, 10), (0, 5), (5, 10))[self.period.current()]
            rows = np.arange(start * self.rate, end * self.rate)
            values = np.column_stack((rows * 1000 // self.rate, self.signal[rows, self.lead.currentIndex()]))
            self.chart.setAccessibleName(f"{self.lead.currentText()}，{start} 至 {end} 秒，电压单位微伏")
            self.chart.set_option({
                "animation": False, "legend": {"show": False}, "tooltip": {"trigger": "axis"},
                "grid": {"left": T("space.16"), "right": T("space.8"),
                         "top": T("space.8"), "bottom": T("space.10")},
                "xAxis": {"type": "value", "name": "时间 (ms)", "min": start * 1000, "max": end * 1000},
                "yAxis": {"type": "value", "name": "电压 (µV)"},
                "series": [{"type": "line", "name": self.lead.currentText() + " (µV)",
                            "data": values, "showSymbol": False, "smooth": False}],
            })

    return Preview(parent, root=root)


def _local_record(root=None):
    """仅允许经 PhysioNet 摘要核对的完整文件对，不拆分或分发原始记录。"""
    from hashlib import sha256
    from pathlib import Path
    import numpy as np
    from InstructionX_UIKit.medical import Channel, SignalBlock, SourceToken

    base = Path.cwd() if root is None else Path(root)
    directory = base / "data/medical/ptb-xl/1.0.3"

    def read(suffix, size, digest):
        with (directory / ("00001_hr." + suffix)).open("rb") as stream:
            data = stream.read(size+1)
        if len(data) != size or sha256(data).hexdigest() != digest:
            raise ValueError("请核对数据版本与完整性")
        return data

    header = read("hea", 605, "c0ca9920530399329471389871e18828fb22f9eeea60932dccf077f33750c788")
    data = read("dat", 120000, "0797d0a8c43d5cc05bb0a73026a0f6d9f358b459849674ebd38abd9120241bcf")
    first, *rows = header.decode("ascii").splitlines()
    count, rate, n = map(int, first.split()[1:])
    keys = [line.split()[-1] for line in rows]
    channels = tuple(Channel(key, "mV", .001, calibration="WFDB") for key in keys)
    return SignalBlock(SourceToken("ptb-xl", 1), channels, np.frombuffer(data, "<i2").reshape(n, count), rate)


def medical_waveform(parent=None, *, root=None):
    """查看多通道波形，按各自采样率对齐同一个时间窗。

    拖动底部选区回看，滚轮调时间窗，空格播放或冻结。点击扫线可观察回绕位置。

    本例仅读取本地 PTB-XL 文件对。持续输入时请按来源代次调用 bind_source 和 push_block。
    """
    from InstructionX_UIKit.medical import WaveformView

    view = WaveformView(parent)
    view.set_channels(("I", "II", "III", "V1", "V2"))
    view.set_source_label("PTB-XL")
    view.set_window(5)
    try:
        view.set_document(_local_record(root))
    except (OSError, ValueError):
        view.set_texts({"empty": "请在数据来源页核对本地 PTB-XL 文件对"})
    return view
