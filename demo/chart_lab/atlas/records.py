# -*- coding: utf-8 -*-
"""按需读取当前图表的一个数据版本，不在演示时钟上构造表格。"""

from PySide6.QtWidgets import QAbstractItemView, QHBoxLayout, QSizePolicy, QWidget

from InstructionX_UIKit.components import Button, SegmentedControl
from InstructionX_UIKit.theme import T
from ...manual.primitives import column, label


class Records(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.table = self.player = None
        self.body = column(self,"layout.card.gap")
        header = QHBoxLayout()
        header.setSpacing(T("layout.inline.gap"))
        self.part = SegmentedControl(["上图","下图"],parent=self)
        self.part.setAccessibleName("数据来源视图")
        self.part.currentChanged.connect(self._load)
        self.scope = SegmentedControl(["原始数据","当前范围","摘要"],parent=self)
        self.scope.setAccessibleName("数据范围")
        self.scope.currentChanged.connect(self._load)
        self.title = label(self,"原始数据","lg","semibold")
        self.count = label(self,"","md",role="secondary")
        self.copy = Button("复制本行",parent=self)
        self.copy.clicked.connect(self._copy)
        for child in (self.part,self.scope,self.title):
            header.addWidget(child)
        header.addStretch()
        header.addWidget(self.count)
        header.addWidget(self.copy)
        self.body.addLayout(header)
        self.note = label(self,"","md",role="secondary",wrap=True)
        self.body.addWidget(self.note)

    def show_data(self, player):
        self.player = player
        names = {"fieldSlice":["原场","剖面"],"priceVolume":["价格","成交量"],"bode":["幅值","相位"]}
        self.part.set_items(names.get(player.entry.key,["原图"]),emit=False)
        self.part.setVisible(len(player.views)>1)
        self.scope.setVisible(not player.entry.spatial)
        self.scope.set_current(0,animate=False,emit=False)
        self.title.setVisible(player.entry.spatial)
        self._load()

    def release(self):
        if self.table is not None:
            table, self.table = self.table, None
            table.hide()
            self.body.removeWidget(table)
            table.deleteLater()
        self.player = None

    def _load(self,*_):
        player = self.player
        if not player:
            return
        self.release()
        self.player = player
        view = player.views[self.part.current()]
        scope = ("raw","visible","summary")[self.scope.current()]
        self.table = view.create_data_table(self,scope=scope)
        self.table.setAccessibleName(view.accessibleName()+"数据")
        self.table.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Expanding)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(T("layout.control.h.lg"))
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.body.insertWidget(1,self.table,1)
        self.table.show()
        n = self.table.model().rowCount()
        self.copy.setText("复制本行")
        self.copy.setEnabled(n>0)
        self.count.setText(f"{n:,} 行")
        self.count.setVisible(self.width()>=T("breakpoint.sm"))
        if n:
            self.table.selectRow(0)
        self.table.selectionModel().currentRowChanged.connect(self._changed)
        hints = {"raw":"原始数据保留缺测项与源位置。选择一行可复制到电子表格。",
                 "visible":"按当前视窗读取。未按坐标拆分的系列保留完整对象。",
                 "summary":"按系列查看统计量。分桶图列出每个桶的范围、来源与读数。"}
        self.note.setText(hints[scope] if n else "当前范围没有数据。可返回预览调整范围或查看原始数据。")
        self._fit()

    def _changed(self,*_):
        self.copy.setText("复制本行")

    def _copy(self):
        if not self.table:
            return
        row = self.table.currentIndex().row()
        if row<0:
            return
        from PySide6.QtWidgets import QApplication
        m = self.table.model()
        QApplication.clipboard().setText("\t".join(str(m.index(row,i).data() or "") for i in range(m.columnCount())))
        self.copy.setText("已复制")

    def _fit(self):
        if not self.table:
            return
        w = self.table.viewport().width()
        fm = self.table.fontMetrics()
        for i,ratio in enumerate((.2,.17,.33,.3)):
            lo = fm.horizontalAdvance(self.table.headers[i])+T("space.8")
            self.table.setColumnWidth(i,max(lo,int(w*ratio)))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.count.setVisible(self.width()>=T("breakpoint.sm"))
        self._fit()
