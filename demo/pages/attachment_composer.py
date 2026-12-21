# -*- coding: utf-8 -*-
"""附件编辑示例。附件、缩略图、模型选项和模拟提交均由页面提供。"""

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPolygonF
from PySide6.QtWidgets import QFileDialog

from InstructionX_UIKit.components import (
    Attachment, AttachmentComposer, Button, CheckBox, ComboBox, SegmentedControl,
)
from InstructionX_UIKit.theme import T
from InstructionX_UIKit.tokens import LIGHT

from .common import ExamplePair, Section, col, flow_row, hint_label, make_page


def _thumbnail():
    """示例图片由 Demo 在内存中绘制，模拟用户提供的固定色彩图片。"""
    image = QImage(480, 288, QImage.Format_ARGB32_Premultiplied)
    image.fill(QColor(LIGHT["color.primary.subtle"]))
    with QPainter(image) as p:
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(LIGHT["color.warning"]))
        p.drawEllipse(QPointF(350, 78), 34, 34)
        p.setBrush(QColor(LIGHT["color.success"]))
        p.drawPolygon(QPolygonF([QPointF(0, 174), QPointF(94, 96), QPointF(210, 174),
                                 QPointF(292, 120), QPointF(480, 208), QPointF(0, 208)]))
        p.fillRect(QRectF(0, 178, 480, 110), QColor(LIGHT["color.primary"]))
        p.setBrush(QColor(LIGHT["color.bg.base"]))
        p.drawPolygon(QPolygonF([QPointF(200, 42), QPointF(200, 188), QPointF(114, 188)]))
        p.drawPolygon(QPolygonF([QPointF(212, 94), QPointF(212, 188), QPointF(272, 188)]))
        p.drawPolygon(QPolygonF([QPointF(102, 198), QPointF(294, 198), QPointF(266, 224),
                                 QPointF(128, 224)]))
    return image


def _examples():
    return (
        Attachment("guide", "海岸导览.pdf", title="海岸步道与城市展馆导览", detail="共 12 页",
                   tag="PDF", color="danger"),
        Attachment("image", "港湾预览.png", icon="media-image", thumbnail=_thumbnail()),
        Attachment("folder", "现场资料", icon="folder", detail="28 个文件\n3 个子目录",
                   tag="文件夹", color="warning"),
        Attachment("sheet", "路线清单", detail="24 行\n8 列", icon="database", tag="数据表",
                   color="success"),
        Attachment("notes", "访谈记录.txt", title="讲解员访谈记录", detail="54 行", tag="文本"),
        Attachment("extra", "参考图片", icon="folder", detail="17 个文件", tag="文件夹",
                   color="warning"),
    )


def create_page():
    files = _examples()
    local = CheckBox("选择本地文件")
    custom = CheckBox("替换工具栏控件")
    reduced = CheckBox("减少动效")
    restore = Button("恢复示例")
    options = Section("附件和提交", description=(
        "点击加号或「添加附件」加入示例，也可拖入或粘贴本地文件。这里仅显示文件名，不读取内容或联网。"))
    status = hint_label("提交由本页模拟，提交后清空当前正文并保留附件。")
    status.setTextFormat(Qt.PlainText)
    status.setAccessibleName("附件操作结果")
    options.layout().addWidget(flow_row(custom, local, reduced, restore))
    options.layout().addWidget(status)
    examples = []

    def build(kind, label):
        editor = AttachmentComposer(
            files[:4], presentation=kind, placeholder="描述需要如何处理这些资料…",
            modes=["问答", "编辑"], models=["通用模型", "快速校对", "长文分析"], show_assist=True,
        )
        editor.setAccessibleName(label)
        examples.append(editor)

        def include(paths):
            known = {a.attachment_id for a in editor.attachments()}
            batch = []
            for path in paths:
                name = Path(path).name
                if name and path not in known:
                    batch.append(Attachment(path, name, detail="本地文件名", tag="本地"))
                    known.add(path)
            if batch:
                editor.add_attachments(batch)
            status.setText(f"{label} · 已加入 {len(batch)} 个本地文件名。")

        def add():
            if local.isChecked():
                paths, _ = QFileDialog.getOpenFileNames(editor, "选择附件")
                if paths:
                    include(paths)
                return
            known = {a.attachment_id for a in editor.attachments()}
            item = next((item for item in files if item.attachment_id not in known), None)
            if item:
                editor.add_attachment(item)
                status.setText(f"{label} · 已加入 {item.name}")
            else:
                status.setText("示例附件已全部加入，移除一项后可再次添加。")

        def submit(draft):
            modifier = " · 辅助已开启" if draft.assist else ""
            status.setText(f"{label} · 模拟提交 {len(draft.text)} 字、{len(draft.attachments)} 个附件"
                           f" · {draft.mode} · {draft.model}{modifier}")
            editor.show_sent()
            editor.set_text("")

        def describe(key):
            file = next((a for a in editor.attachments() if a.attachment_id == key), None)
            if file:
                status.setText(" · ".join(s for s in (label, file.name, file.title, file.detail) if s)
                               .replace("\n", " · "))

        editor.attachment_activated.connect(describe)
        editor.attachment_removed.connect(lambda _: status.setText(f"{label} · 已从草稿移除附件。"))
        editor.add_requested.connect(add)
        editor.files_received.connect(include)
        editor.submitted.connect(submit)
        reduced.toggled.connect(editor.set_reduced_motion)
        caption = hint_label(label)
        return col(caption, editor, spacing=T("layout.card.gap"))

    def reset():
        custom.setChecked(False)
        for editor in examples:
            editor.set_attachments(files[:4])
            editor.set_text("")
            editor.set_model("通用模型")
            editor.set_mode("问答")
            editor.set_assist(False)
        local.setChecked(False)
        reduced.setChecked(False)
        status.setText("两个编辑器均已恢复初始内容。")

    def switch_tools(enabled):
        for editor in examples:
            for slot, label, control in (
                ("add", "添加附件", Button("添加附件", parent=editor) if enabled else None),
                ("mode", "编辑模式", ComboBox(parent=editor) if enabled else None),
                ("model", "选择模型", SegmentedControl(parent=editor) if enabled else None),
            ):
                if control is not None:
                    control.setAccessibleName(label)
                previous = editor.set_tool_widget(slot, control)
                if previous is not None:
                    previous.deleteLater()
        status.setText("已换用普通按钮、模式下拉框和模型分段选择器。正文、附件和选项保持不变。"
                       if enabled else "已恢复默认工具栏，草稿保持不变。")

    custom.toggled.connect(switch_tools)
    restore.clicked.connect(reset)
    pair = ExamplePair(build("chips", "顶部标签"), build("cards", "底部预览卡"),
                       breakpoint="xl")
    return make_page(
        "AttachmentComposer 附件编辑器",
        "两个草稿互相独立。回车换行，Ctrl 或 Command 加回车提交。聚焦附件列表后，可用左右键选择、Delete 移除。",
        [pair, options],
    )
