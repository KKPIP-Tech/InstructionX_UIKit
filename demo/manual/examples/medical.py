# -*- coding: utf-8 -*-
"""医疗分类的公开数据来源。手册和独立脚本只提供外部链接。"""


def medical_sources(parent=None):
    """使用原生按钮打开 PhysioNet 下载目录，或复制同一链接。

    在 Files 中选择主文件名相同的头文件和信号文件，保存在本地同一目录。

    下载由系统浏览器处理。示例不自动联网，也不上传医疗数据。
    """
    from PySide6.QtCore import Qt, QUrl
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QVBoxLayout, QWidget
    from InstructionX_UIKit.components import Button
    from InstructionX_UIKit.theme import T, set_font, set_property

    url = "https://physionet.org/content/ptb-xl/1.0.3/records500/00000/#files"
    view = QWidget(parent)
    view.setWindowTitle("PTB-XL 十二导联心电数据")
    layout = QVBoxLayout(view)
    layout.setSpacing(T("space.3"))
    if parent is not None:
        layout.setContentsMargins(0, 0, 0, 0)

    def line(text, scale="lg", weight="regular", role="primary"):
        label = QLabel(text, view)
        label.setTextFormat(Qt.PlainText)
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        set_font(label, scale, weight)
        set_property(label, "role", role)
        layout.addWidget(label)
        return label

    line("PTB-XL  v1.0.3", "title.lg", "semibold")
    line("十二导联心电图  ·  500 Hz  ·  每条 10 秒  ·  WFDB", "lg", "medium")
    line("Wagner 等，Scientific Data 7, 154 (2020)  ·  PhysioNet  ·  CC BY 4.0",
         "md", role="secondary")
    line("从 Files 下载 00001_hr.hea 和 00001_hr.dat，保留文件名。")
    line("本地目录  ·  data/medical/ptb-xl/1.0.3/", "md", role="secondary")

    actions = QHBoxLayout()
    actions.setSpacing(T("space.2"))
    browse = Button("打开 PhysioNet 下载目录", variant="primary", size="lg", parent=view)
    copy = Button("复制链接", size="lg", parent=view)
    actions.addWidget(browse)
    actions.addWidget(copy)
    actions.addStretch()
    layout.addLayout(actions)
    status = line("数据由发布方提供，仓库和发行包不附带医疗数据。", "md", role="secondary")

    def open_directory():
        if QDesktopServices.openUrl(QUrl(url)):
            status.setText("已请求系统浏览器打开下载目录。")
        else:
            status.setText("无法打开浏览器，请复制链接后手动访问。")

    def copy_link():
        QApplication.clipboard().setText(url)
        status.setText("已复制 PhysioNet 下载目录链接。")

    browse.clicked.connect(open_directory)
    copy.clicked.connect(copy_link)
    return view
