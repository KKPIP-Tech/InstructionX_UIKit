# -*- coding: utf-8 -*-
"""代码编辑器演示页（CE_SPEC §5，E4）。

四个子页（``Tabs`` 切换）：

- **编辑器演示**：工具条（语言 / 字体族 / 字号 ± / 小地图 / 换行 /
  括号着色）+ ``CodeEditor``（载入语法丰富的 Python 示例，切语言换示例）
  + 演示按钮组（诊断 / 断点 / 查找 / 替换 / 跳行 / 补全 / 悬停 / 折叠）
  + 底部状态栏（行:列 / 选中字符数 / 语言 / 缩进 / UTF-8，
  由 ``cursor_position_changed`` / ``selection_changed`` 等信号实时驱动，
  演示「信号实时反馈主程序」的对接方式）；
- **Diff 对比演示**：左右两个可编辑 ``TextArea`` + 「更新对比」实时重算，
  ``DiffEditor`` 自带模式切换（并排 / 内联 / 自动，断点 900px）与
  hunk 导航 / 统计；
- **JSON 与 Markdown 演示**：分别展示结构化编辑和实时预览。

补全 provider 返回 Python 关键字 + 代码片段（kind / detail 齐全）；
悬停 provider 对示例中的函数名给出签名富文本气泡。
页面仅组合既有组件，主题切换由 CodeEditor / DiffEditor / 组件库各自保证。
"""

import re

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QPainter, QTextCursor
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout,
                               QWidget)

from InstructionX_UIKit.code_editor import (
    CodeEditor,
    DiffEditor,
    JsonEditor,
    MarkdownEditor,
)
from InstructionX_UIKit.components import (
    Button,
    ComboBox,
    Switch,
    Tabs,
    TextArea,
)
from InstructionX_UIKit.theme import T, set_font, set_property
from InstructionX_UIKit.tokens import MONO_FAMILY

from .common import Section, flow_row, hint_label, make_page

__all__ = [
    "create_page", "create_json_page", "create_markdown_page", "create_diff_page",
    "EditorDemoPage", "DiffDemoPage", "JsonEditorDemoPage", "MarkdownEditorDemoPage",
]

# ---------------------------------------------------------------------------
# 示例代码（切语言时载入）
# ---------------------------------------------------------------------------

PY_SAMPLE = '''#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""订单服务示例：演示 CodeEditor 的 Python 语法高亮。

覆盖：关键字 / 字符串（含三引号与 f-string）/ 注释 / 数字 /
装饰器 / 类型标注 / 运算符 / 内置函数。悬停 `calculate_total`
等函数名可见签名气泡；Ctrl+Space 触发补全（默认不自动弹出）。
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path
from typing import Iterable, Optional


TAX_RATE = 0.06          # 税率常量
MAX_RETRY = 3            # 重试上限
_DATA_DIR = Path("./data")


class OrderStatus(Enum):
    """订单状态机。"""

    PENDING = auto()
    PAID = auto()
    SHIPPED = auto()
    CANCELLED = auto()


@dataclass(order=True)
class OrderItem:
    """单个订单条目。"""

    name: str
    price: float
    quantity: int = 1
    tags: list[str] = field(default_factory=list)

    @property
    def subtotal(self) -> float:
        return round(self.price * self.quantity, 2)


def calculate_total(items: Iterable[OrderItem],
                    discount: float = 0.0) -> float:
    """计算订单总额（含折扣与税率）。"""
    if not 0.0 <= discount < 1.0:
        raise ValueError(f"折扣越界: {discount!r}")
    base = sum(item.subtotal for item in items)
    total = (base * (1 - discount)) * (1 + TAX_RATE)
    return math.floor(total * 100) / 100


async def load_orders(path: Path) -> list[dict]:
    """异步载入订单 JSON（示例占位）。"""
    text = path.read_text(encoding="utf-8")
    return json.loads(text)


def render_report(orders: list[dict]) -> str:
    """渲染文本报表，返回多行字符串。"""
    lines = ["=== 订单报表 ==="]
    for idx, order in enumerate(orders, start=1):
        status = OrderStatus[order.get("status", "PENDING")]
        mark = "√" if status is OrderStatus.PAID else "…"
        lines.append(f"{idx:>3}. [{mark}] {order['name']:<12}"
                     f" ¥{order['total']:>8.2f}")
    return "\\n".join(lines)


def main() -> None:
    items = [OrderItem("机械键盘", 399.0, 1, tags=["外设"]),
             OrderItem("腕托", 59.5, 2)]
    total = calculate_total(items, discount=0.1)
    print(f"应付总额: ¥{total:.2f}")
    assert total > 0, "总额必须为正"


if __name__ == "__main__":
    main()
'''

CPP_SAMPLE = '''// 最小线程池示例（C++17）
#include <atomic>
#include <condition_variable>
#include <functional>
#include <mutex>
#include <queue>
#include <thread>
#include <vector>

class ThreadPool {
public:
    explicit ThreadPool(size_t workers = 4) : stop_(false) {
        for (size_t i = 0; i < workers; ++i) {
            pool_.emplace_back([this] { run(); });
        }
    }

    ~ThreadPool() {
        stop_ = true;
        cv_.notify_all();
        for (auto& t : pool_) t.join();
    }

    void submit(std::function<void()> fn) {
        std::lock_guard<std::mutex> lk(mu_);
        tasks_.push(std::move(fn));
        cv_.notify_one();
    }

private:
    void run() {
        while (!stop_) {
            std::function<void()> task;
            {
                std::unique_lock<std::mutex> lk(mu_);
                cv_.wait(lk, [this] { return stop_ || !tasks_.empty(); });
                if (tasks_.empty()) return;
                task = std::move(tasks_.front());
                tasks_.pop();
            }
            task();
        }
    }

    std::vector<std::thread> pool_;
    std::queue<std::function<void()>> tasks_;
    std::mutex mu_;
    std::condition_variable cv_;
    std::atomic<bool> stop_;
};
'''

JS_SAMPLE = '''// 防抖 + 简单事件总线（ES2022）
export function debounce(fn, delay = 200) {
  let timer = null;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), delay);
  };
}

export class EventBus {
  #handlers = new Map();

  on(name, fn) {
    const list = this.#handlers.get(name) ?? [];
    list.push(fn);
    this.#handlers.set(name, list);
    return () => this.off(name, fn);
  }

  off(name, fn) {
    const list = this.#handlers.get(name) ?? [];
    this.#handlers.set(name, list.filter((h) => h !== fn));
  }

  emit(name, payload) {
    for (const fn of this.#handlers.get(name) ?? []) {
      try {
        fn(payload);
      } catch (err) {
        console.error(`[bus] ${name} 处理失败`, err);
      }
    }
  }
}

const bus = new EventBus();
bus.on("save", debounce((doc) => console.log("saved", doc.id), 300));
'''

TS_SAMPLE = '''// 泛型仓库模式（TypeScript）
interface Entity {
  readonly id: string;
  createdAt: Date;
}

type Predicate<T> = (item: T) => boolean;

class Repository<T extends Entity> {
  private items = new Map<string, T>();

  add(item: T): void {
    if (this.items.has(item.id)) {
      throw new Error(`重复主键: ${item.id}`);
    }
    this.items.set(item.id, item);
  }

  find(where: Predicate<T>): T[] {
    return [...this.items.values()].filter(where);
  }

  async remove(id: string): Promise<boolean> {
    return this.items.delete(id);
  }
}

interface User extends Entity {
  name: string;
  age?: number;
}

const repo = new Repository<User>();
repo.add({ id: "u-1", name: "张三", createdAt: new Date() });
const adults = repo.find((u) => (u.age ?? 0) >= 18);
console.log(adults.length);
'''

JSON_SAMPLE = '''{
  "name": "instructionx-uikit",
  "version": "1.4.0",
  "private": true,
  "description": "纯 PySide6 桌面组件库",
  "keywords": ["pyside6", "ui-kit", "desktop"],
  "engines": { "python": ">=3.9" },
  "scripts": {
    "demo": "python main.py",
    "test": "python tests/test_gallery.py"
  },
  "dependencies": {
    "PySide6": ">=6.5",
    "qrcode": "^7.4"
  },
  "theme": {
    "light": { "primary": "#3F5E8C", "radius": 8 },
    "dark": { "primary": "#7FA6E0", "radius": 8 }
  },
  "features": {
    "editor": true,
    "charts": true,
    "blueprint": false
  },
  "counts": [28, 24, 9, null]
}
'''

HTML_SAMPLE = '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>代码编辑器 · 示例页</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 24px; }
    .badge { color: #3f5e8c; border: 1px solid currentColor; }
  </style>
</head>
<body>
  <!-- 主区域 -->
  <main id="app" class="layout" data-theme="light">
    <h1>InstructionX UIKit</h1>
    <p>纯 <strong>PySide6</strong> 实现的桌面组件库。</p>
    <ul class="toc">
      <li><a href="#editor">代码编辑器</a></li>
      <li><a href="#charts">图表引擎</a></li>
    </ul>
    <button type="button" disabled>加载中…</button>
    <img src="logo.png" alt="logo" width="96">
  </main>
  <script src="./app.js" defer></script>
</body>
</html>
'''

CSS_SAMPLE = '''/* 主题变量 + 卡片样式 */
:root {
  --primary: #3f5e8c;
  --radius-lg: 12px;
  --shadow: 0 4px 16px rgba(15, 23, 42, 0.12);
}

.card {
  display: grid;
  grid-template-rows: auto 1fr;
  gap: 8px;
  padding: 16px 20px;
  border: 1px solid color-mix(in srgb, var(--primary) 30%, transparent);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow);
  transition: transform 0.2s ease-in-out, opacity 0.2s;
}

.card:hover {
  transform: translateY(-2px);
}

.card > h3.title::before {
  content: "◆";
  margin-right: 6px;
  color: var(--primary);
}

@media (max-width: 768px) {
  .card { padding: 12px; }
}
'''

MARKDOWN_SAMPLE = '''# InstructionX UIKit 使用指南

> 纯 **PySide6** 桌面组件库，亮 / 暗主题一键切换。

## 快速开始

1. 安装依赖：`pip install -r requirements.txt`
2. 运行演示：`python main.py`
3. 在页面中查看每个组件的「用法」代码标签。

## 代码示例

```python
from InstructionX_UIKit.components import Button

btn = Button("确定", variant="primary", size="md")
btn.clicked.connect(lambda: print("clicked"))
```

## 功能清单

- [x] 设计令牌与主题系统
- [x] 组件亮暗主题
- [x] 原生图表引擎
- [x] Markdown 文档按需预览

| 模块 | 说明 |
| ---- | ---- |
| `theme` | 主题管理 |
| `code_editor` | 代码编辑器 |

详见 [USAGE.md](../docs/USAGE.md)。
'''

QSS_SAMPLE = '''/* Qt 样式表示例（UIKit 主题 QSS 片段） */
QWidget {
    font-family: "Noto Sans CJK SC", "Microsoft YaHei", sans-serif;
    font-size: 14px;
    color: #1f2430;
}

QPushButton[variant="primary"] {
    background-color: #3f5e8c;
    color: #ffffff;
    border: none;
    border-radius: 8px;
    padding: 6px 16px;
}

QPushButton[variant="primary"]:hover {
    background-color: #4a6ca3;
}

QPushButton[variant="primary"]:pressed {
    background-color: #354c73;
}

QPushButton:disabled {
    background-color: rgba(63, 94, 140, 0.4);
    color: rgba(255, 255, 255, 0.7);
}

QLineEdit:focus {
    border: 1px solid #3f5e8c;
}
'''

#: 语言名 -> (下拉显示名, 示例代码)
LANG_SAMPLES = {
    "python": ("Python", PY_SAMPLE),
    "cpp": ("C++", CPP_SAMPLE),
    "js": ("JavaScript", JS_SAMPLE),
    "ts": ("TypeScript", TS_SAMPLE),
    "json": ("JSON", JSON_SAMPLE),
    "html": ("HTML", HTML_SAMPLE),
    "css": ("CSS", CSS_SAMPLE),
    "markdown": ("Markdown", MARKDOWN_SAMPLE),
    "qss": ("QSS", QSS_SAMPLE),
}

#: 字体族下拉：显示名 -> set_font_family 参数（≥4 种等宽字体）
FONT_OPTIONS = [
    ("Cascadia Code", "Cascadia Code, Consolas, monospace"),
    ("JetBrains Mono", "JetBrains Mono, Cascadia Code, monospace"),
    ("Consolas", "Consolas, Courier New, monospace"),
    ("Fira Code", "Fira Code, Cascadia Code, monospace"),
    ("Courier New", "Courier New, monospace"),
    ("系统等宽", MONO_FAMILY),
]

# ---------------------------------------------------------------------------
# 补全 / 悬停 provider 演示数据
# ---------------------------------------------------------------------------

_HOVER_DOCS = {
    "calculate_total": (
        "<b>def</b> calculate_total(items: Iterable[OrderItem], "
        "discount: float = 0.0) -&gt; float"
        "<br><i>计算订单总额（含折扣与税率）。</i>"),
    "render_report": (
        "<b>def</b> render_report(orders: list[dict]) -&gt; str"
        "<br><i>渲染文本报表，返回多行字符串。</i>"),
    "load_orders": (
        "<b>async def</b> load_orders(path: Path) -&gt; list[dict]"
        "<br><i>异步载入订单 JSON（示例占位）。</i>"),
    "main": "<b>def</b> main() -&gt; None<br><i>演示入口函数。</i>",
    "OrderItem": (
        "<b>@dataclass</b> class OrderItem"
        "<br><i>单个订单条目：name / price / quantity / tags。</i>"),
}

_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _apply_mono(widget, scale: str = "sm") -> None:
    """用实例级 QSS 设置等宽字阶（不直接用 setFont）。"""
    set_font(widget, scale)
    widget.setStyleSheet(widget.styleSheet()
                         + f"font-family: {MONO_FAMILY};")


# ---------------------------------------------------------------------------
# 子页 A：编辑器演示
# ---------------------------------------------------------------------------

class _ElideLabel(QLabel):
    """可收缩的状态栏标签。

    ``QLabel.minimumSizeHint()`` 的宽度等于文字宽度。一行状态栏里六段文本
    （含可变的诊断信息）累加后把整页最小宽度顶到 971px，再叠加 Card /
    Tabs / 页面自身的边距，内容控件就比视口宽出十几像素，窄窗口下直接
    逼出一条横向滚动条。

    这里把最小宽度塌成 0（高度照旧），绘制时按实际可用宽度省略：
    空间紧张时缩短的是诊断文本，而不是把整页撑宽。
    """

    def __init__(self, text: str = "", mode=Qt.ElideRight, parent=None):
        super().__init__(text, parent)
        self._mode = mode
        self._tone = None
        # 先按内容分配宽度，再把剩余空间给伸缩项。Ignored 会让所有标签宽度为零。
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        self.setMinimumWidth(0)

    def show_status(self, text: str, tone: str | None = None):
        """保留等宽字体，绘制时按当前主题解析状态颜色。"""
        self._tone = tone
        self.setText(text)
        self.update()

    def minimumSizeHint(self):  # noqa: N802 - Qt 回调
        hint = super().minimumSizeHint()
        return QSize(0, hint.height())

    def display_text(self) -> str:
        """布局已经预留标签间距，只有实际内容区不足时才省略。"""
        return self.fontMetrics().elidedText(self.text(), self._mode, self.contentsRect().width())

    def paintEvent(self, event):  # noqa: N802 - Qt 回调
        p = QPainter(self)
        p.setPen(QColor(T(self._tone)) if self._tone else self.palette().color(self.foregroundRole()))
        p.drawText(self.contentsRect(), int(self.alignment()), self.display_text())
        p.end()


class EditorDemoPage(QWidget):
    """编辑器演示子页：工具条 + CodeEditor + 演示按钮 + 实时状态栏。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._font_size = 13

        # -- 编辑器 -------------------------------------------------------
        self.editor = CodeEditor()
        self.editor.setMinimumHeight(460)
        self.editor.set_language("python")
        self.editor.set_text(PY_SAMPLE)

        # -- 工具条 -------------------------------------------------------
        self.lang_combo = ComboBox(
            [label for label, _s in LANG_SAMPLES.values()], size="sm")
        self.lang_combo.setCurrentText("Python")
        self.lang_combo.currentTextChanged.connect(self._on_lang_changed)

        self.font_combo = ComboBox([n for n, _f in FONT_OPTIONS], size="sm")
        self.font_combo.currentTextChanged.connect(self._on_font_changed)

        self.btn_font_down = Button("A-", variant="default", size="sm")
        self.btn_font_up = Button("A+", variant="default", size="sm")
        self.font_size_label = QLabel(f"{self._font_size}px")
        self.btn_font_down.clicked.connect(lambda: self._bump_font(-1))
        self.btn_font_up.clicked.connect(lambda: self._bump_font(+1))

        self.sw_minimap = Switch(checked=True, size="sm")
        self.sw_minimap.toggled.connect(self.editor.set_minimap_visible)
        self.sw_wrap = Switch(checked=False, size="sm")
        self.sw_wrap.toggled.connect(self.editor.set_word_wrap)
        self.sw_bracket = Switch(checked=True, size="sm")
        self.sw_bracket.toggled.connect(self.editor.set_bracket_colorization)
        # 快捷键系统演示：总开关 + 自动补全开关
        self.sw_shortcuts = Switch(checked=True, size="sm")
        self.sw_shortcuts.setToolTip(
            "关闭后编辑器不安装任何自定义快捷键（Ctrl+F/H/G/D/Space/Y）")
        self.sw_shortcuts.toggled.connect(self.editor.set_shortcuts_enabled)
        self.sw_autocomplete = Switch(checked=True, size="sm")
        self.sw_autocomplete.setToolTip(
            "默认开启：输入标识符自动弹出；关闭后仅 Ctrl+Space 触发")
        self.sw_autocomplete.toggled.connect(
            self.editor.set_completion_auto_trigger)

        # 用可折行的 flow_row：这一行控件多且单个都窄，固定单行会在
        # 窄窗口下把整页最小宽度顶到 971px，撑出一条横向滚动条
        toolbar = flow_row(
            QLabel("语言"), self.lang_combo,
            QLabel("字体"), self.font_combo,
            QLabel("字号"), self.btn_font_down, self.font_size_label,
            self.btn_font_up,
            QLabel("小地图"), self.sw_minimap,
            QLabel("换行"), self.sw_wrap,
            QLabel("括号着色"), self.sw_bracket,
            QLabel("快捷键"), self.sw_shortcuts,
            QLabel("自动补全"), self.sw_autocomplete,
            spacing=6,
        )

        # -- 演示按钮组 ----------------------------------------------------
        self.btn_diag = Button("注入诊断", size="sm")
        self.btn_diag_clear = Button("清除诊断", size="sm")
        self.btn_bp = Button("切换断点(当前行)", size="sm")
        self.btn_find = Button("查找 (Ctrl+F)", size="sm")
        self.btn_replace = Button("替换 (Ctrl+H)", size="sm")
        self.btn_goto = Button("跳到第 42 行", size="sm")
        self.btn_cursors = Button("多光标示例", size="sm")
        self.btn_cursors.setToolTip("在前三行末尾放置光标，直接输入即可同步编辑")
        self.btn_cursors.clicked.connect(self._place_cursors)
        self.btn_completion = Button("补全演示: 开", size="sm")
        self.btn_hover = Button("悬停演示: 开", size="sm")
        self.btn_fold = Button("折叠全部", size="sm")
        self.btn_unfold = Button("展开全部", size="sm")
        # 自定义快捷键演示：trigger_completion 改绑 Ctrl+J（再点还原）
        self.btn_remap = Button("补全键→Ctrl+J", size="sm")
        self.btn_remap.setToolTip(
            "set_shortcut('trigger_completion', 'Ctrl+J') 示例；再点还原 Ctrl+Space")
        self.btn_remap.clicked.connect(self._toggle_completion_remap)

        self.btn_diag.clicked.connect(self.inject_diagnostics)
        self.btn_diag_clear.clicked.connect(self.clear_diagnostics)
        self.btn_bp.clicked.connect(self._toggle_bp_at_cursor)
        self.btn_find.clicked.connect(lambda: self.editor.open_find_bar(False))
        self.btn_replace.clicked.connect(lambda: self.editor.open_find_bar(True))
        self.btn_goto.clicked.connect(lambda: self.editor.goto_line(42))
        self.btn_completion.clicked.connect(self._toggle_completion)
        self.btn_hover.clicked.connect(self._toggle_hover)
        self.btn_fold.clicked.connect(self.editor.fold_all)
        self.btn_unfold.clicked.connect(self.editor.unfold_all)

        actions1 = flow_row(self.btn_diag, self.btn_diag_clear, self.btn_bp,
                            self.btn_find, self.btn_replace, self.btn_goto,
                            self.btn_cursors,
                            spacing=6)
        actions2 = flow_row(self.btn_completion, self.btn_hover,
                            self.btn_fold, self.btn_unfold, self.btn_remap,
                            spacing=6)

        # -- 状态栏（信号实时反馈主程序示例） --------------------------------
        self.status_pos = _ElideLabel()
        self.status_sel = _ElideLabel("未选择")
        self.status_lang = _ElideLabel()
        self.status_indent = _ElideLabel()
        self.status_enc = _ElideLabel("UTF-8")
        self.status_diag = _ElideLabel()
        for lab in (self.status_pos, self.status_sel, self.status_lang,
                    self.status_indent, self.status_enc, self.status_diag):
            _apply_mono(lab)
            set_property(lab, "role", "secondary")
        status_bar = QWidget(self)
        status_lay = QHBoxLayout(status_bar)
        x, y = T("space.1"), T("space.05")
        status_lay.setContentsMargins(x, y, x, y)
        status_lay.setSpacing(T("layout.inline.gap"))
        for lab in (self.status_pos, self.status_sel, self.status_diag):
            status_lay.addWidget(lab)
        status_lay.addStretch(1)
        for lab in (self.status_enc, self.status_indent, self.status_lang):
            status_lay.addWidget(lab)

        # provider 默认注册（演示开箱即用）
        self._completion_on = True
        self._hover_on = True
        self.editor.set_hover_provider(self._hover_provider)

        # 信号驱动状态栏
        self.editor.cursor_position_changed.connect(self._on_cursor)
        self.editor.selection_changed.connect(self._on_selection)
        self.editor.language_changed.connect(self._on_language)
        self.editor.breakpoint_toggled.connect(self._on_breakpoint)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(toolbar)
        lay.addWidget(self.editor, 1)
        lay.addWidget(actions1)
        lay.addWidget(actions2)
        lay.addWidget(hint_label(
            "按住 Alt（macOS 为 Option）单击增减光标，Ctrl+D 逐个选择相同文本，"
            "Esc 退出。可用“多光标示例”在前三行末尾同步输入。"
            "按 Ctrl+Space 触发补全，单击行号槽左侧切换断点。"))
        lay.addWidget(status_bar)

        self._on_cursor(*self.editor.cursor_position())
        self._on_language("python")
        self._update_diag_status()

    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # 工具条回调
    # ------------------------------------------------------------------
    def _on_lang_changed(self, label: str) -> None:
        for name, (disp, sample) in LANG_SAMPLES.items():
            if disp == label:
                self.editor.set_language(name)
                self.editor.set_text(sample)
                self.clear_diagnostics()
                break

    def _on_font_changed(self, label: str) -> None:
        for name, family in FONT_OPTIONS:
            if name == label:
                self.editor.set_font_family(family)
                break

    def _bump_font(self, delta: int) -> None:
        self._font_size = max(8, min(32, self._font_size + delta))
        self.editor.set_font_size(self._font_size)
        self.font_size_label.setText(f"{self._font_size}px")

    # ------------------------------------------------------------------
    # 演示动作
    # ------------------------------------------------------------------
    def inject_diagnostics(self) -> None:
        """注入 error / warning / info 各若干条（对应当前示例文本）。"""
        self.editor.set_diagnostics([
            {"line": 47, "column": 5, "length": 14, "severity": "error",
             "message": "示例错误：discount 未做边界检查（演示）"},
            {"line": 68, "column": 9, "length": 8, "severity": "warning",
             "message": "示例警告：get() 缺省值可能为 None（演示）"},
            {"line": 20, "column": 1, "length": 10, "severity": "info",
             "message": "示例提示：TAX_RATE 建议放入配置（演示）"},
        ])
        self._update_diag_status()

    def clear_diagnostics(self) -> None:
        self.editor.set_diagnostics([])
        self._update_diag_status()

    def _toggle_bp_at_cursor(self) -> None:
        line, _col = self.editor.cursor_position()
        self.editor.toggle_breakpoint(line)

    def _toggle_completion(self) -> None:
        self._completion_on = not self._completion_on
        self.editor.set_completion_enabled(self._completion_on)
        self.btn_completion.setText(
            "补全演示: 开" if self._completion_on else "补全演示: 关")

    def _toggle_hover(self) -> None:
        self._hover_on = not self._hover_on
        self.editor.set_hover_provider(
            self._hover_provider if self._hover_on else None)
        self.btn_hover.setText(
            "悬停演示: 开" if self._hover_on else "悬停演示: 关")

    def _toggle_completion_remap(self) -> None:
        """自定义快捷键示例：trigger_completion 在 Ctrl+J / Ctrl+Space 间切换。"""
        current = self.editor.shortcut("trigger_completion")
        if current == "Ctrl+J":
            self.editor.set_shortcut("trigger_completion", "Ctrl+Space")
            self.btn_remap.setText("补全键→Ctrl+J")
        else:
            self.editor.set_shortcut("trigger_completion", "Ctrl+J")
            self.btn_remap.setText("补全键→Ctrl+Space(还原)")

    # ------------------------------------------------------------------
    # provider 实现（演示）
    # ------------------------------------------------------------------
    def _hover_provider(self, line: int, col: int):
        """悬停 provider：函数名 / 类名悬停显示签名富文本。"""
        lines = self.editor.text().split("\n")
        if not 1 <= line <= len(lines):
            return None
        src = lines[line - 1]
        for m in _WORD_RE.finditer(src):
            if m.start() < col <= m.end():
                return _HOVER_DOCS.get(m.group(0))
        return None

    # ------------------------------------------------------------------
    # 状态栏刷新（信号实时反馈）
    # ------------------------------------------------------------------
    def _place_cursors(self):
        area = self.editor.text_area()
        doc = area.document()
        positions = []
        block = doc.firstBlock()
        while block.isValid() and len(positions) < 3:
            if block.isVisible():
                positions.append(block.position() + block.length() - 1)
            block = block.next()
        self.editor.set_cursors(positions)
        area.setFocus(Qt.OtherFocusReason)
        area.centerCursor()

    def _on_cursor(self, line: int, col: int) -> None:
        self.status_pos.setText(f"行 {line}, 列 {col}")

    def _on_selection(self, text: str) -> None:
        n = len(text.replace(" ", "\n"))
        self.status_sel.setText(f"已选 {n} 字符" if n else "未选择")

    def _on_language(self, name: str) -> None:
        disp = LANG_SAMPLES.get(name, (name, ""))[0]
        self.status_lang.setText(disp)
        self.status_indent.setText(f"空格: {self.editor.tab_size()}")

    def _on_breakpoint(self, line: int, on: bool) -> None:
        self.status_diag.show_status(
            f"断点 {'+' if on else '-'} 第 {line} 行")

    def _update_diag_status(self) -> None:
        counts = {"error": 0, "warning": 0, "info": 0}
        for d in self.editor.diagnostics():
            sev = d.get("severity", "info")
            counts[sev] = counts.get(sev, 0) + 1
        total = sum(counts.values())
        if total == 0:
            self.status_diag.show_status("无诊断")
            return
        color_key = ("color.danger" if counts["error"]
                     else "color.warning" if counts["warning"]
                     else "color.primary")
        self.status_diag.show_status(
            f"诊断: {counts['error']} 错误 / "
            f"{counts['warning']} 警告 / {counts['info']} 提示", color_key)


# ---------------------------------------------------------------------------
# 子页 B：Diff 对比演示
# ---------------------------------------------------------------------------

DIFF_OLD = '''"""库存服务 v1"""


def check_stock(sku, warehouse):
    qty = query_db(sku, warehouse)
    if qty > 0:
        return True
    return False


def reserve(sku, warehouse, count):
    if check_stock(sku, warehouse):
        update_db(sku, warehouse, -count)
        return "ok"
    return "out_of_stock"


def main():
    print(reserve("KB-87", "华东仓", 2))
'''

DIFF_NEW = '''"""库存服务 v2：增加日志与预占返回结构"""

import logging

log = logging.getLogger("stock")


def check_stock(sku, warehouse):
    qty = query_db(sku, warehouse)
    log.info("查询库存 %s@%s = %s", sku, warehouse, qty)
    return qty > 0


def reserve(sku, warehouse, count):
    if not check_stock(sku, warehouse):
        log.warning("库存不足: %s", sku)
        return {"status": "out_of_stock", "sku": sku}
    update_db(sku, warehouse, -count)
    log.info("预占成功: %s x%d", sku, count)
    return {"status": "ok", "reserved": count}


def main():
    result = reserve("KB-87", "华东仓", 2)
    print(result["status"])
'''


class DiffDemoPage(QWidget):
    """Diff 对比演示子页：可编辑双文本框 + DiffEditor + 统计。"""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.old_edit = TextArea(placeholder="原始代码", min_rows=8, parent=self)
        self.new_edit = TextArea(placeholder="修改后代码", min_rows=8, parent=self)
        for edit, text in ((self.old_edit, DIFF_OLD),
                           (self.new_edit, DIFF_NEW)):
            edit.setPlainText(text)
            _apply_mono(edit)
            edit.setMinimumHeight(T("layout.control.h.md") * 6)

        self.btn_update = Button("更新对比", variant="primary", size="sm")
        self.btn_reset = Button("还原示例", size="sm")
        self.btn_large = Button("对比 2 万行", size="sm")
        self.btn_update.clicked.connect(self.update_diff)
        self.btn_reset.clicked.connect(self._reset_samples)
        self.btn_large.clicked.connect(self._toggle_large)

        edits_row = QWidget(self)
        self._inputs = edits_row
        edits_lay = QHBoxLayout(edits_row)
        edits_lay.setContentsMargins(0, 0, 0, 0)
        edits_lay.setSpacing(T("layout.inline.gap"))
        edits_lay.addWidget(self._labeled("原始（旧）", self.old_edit), 1)
        edits_lay.addWidget(self._labeled("修改后（新）", self.new_edit), 1)

        self.stats_label = QLabel()
        set_property(self.stats_label, "role", "secondary")
        _apply_mono(self.stats_label)

        self.diff = DiffEditor(parent=self)
        self.diff.setMinimumHeight(T("layout.control.h.md") * 15)
        self.diff.hunk_changed.connect(self._on_hunk)
        self.diff.hunk_reverted.connect(self._on_revert)
        self.diff.load_finished.connect(self._large_ready)
        self.diff.load_cancelled.connect(self._large_cancelled)
        self.diff.load_failed.connect(self._large_failed)
        self._large_active = False
        self._syncing_input = False
        self._pending_changes = False
        self.old_edit.textChanged.connect(self._mark_pending)
        self.new_edit.textChanged.connect(self._mark_pending)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(T("layout.card.gap"))
        self._hint = hint_label(
            "修改左右文本后点击「更新对比」，或试用 2 万行示例。下方可切换并排、内联或自动模式。")
        lay.addWidget(self._hint)
        lay.addWidget(edits_row)
        lay.addWidget(flow_row(self.btn_update, self.btn_reset, self.btn_large, self.stats_label))
        lay.addWidget(self.diff, 1)

        self.update_diff()

    # ------------------------------------------------------------------
    @staticmethod
    def _labeled(title: str, widget: QWidget) -> QWidget:
        host = QWidget(widget.parentWidget())
        v = QVBoxLayout(host)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(T("space.1"))
        lab = QLabel(title, host)
        set_property(lab, "role", "secondary")
        v.addWidget(lab)
        v.addWidget(widget)
        return host

    # ------------------------------------------------------------------
    def update_diff(self) -> None:
        """读取左右文本框，实时重算差异。"""
        self.diff.cancel_load()
        self._large_active = False
        self._set_large_controls()
        self.diff.set_documents(
            self.old_edit.toPlainText(),
            self.new_edit.toPlainText(),
            "python", old_title="库存服务 v1", new_title="库存服务 v2")
        self._pending_changes = False
        self.diff.set_revert_enabled(True)
        self._refresh_stats()

    def _toggle_large(self) -> None:
        """大文档只在用户点击后生成，不覆盖输入框中的草稿。"""
        if self.diff.cancel_load():
            return
        if self._large_active:
            self.update_diff()
            return
        old = [f"记录 {i:05d}    数量 {i % 173:03d}" for i in range(1, 20001)]
        new = old.copy()
        for index in range(499, len(old), 1000):
            new[index] = old[index].replace("数量", "可用数量")
        del new[900]
        new.insert(18000, "新增记录    数量 015")
        self.diff.set_documents_async("\n".join(old), "\n".join(new),
                                      old_title="原始记录", new_title="修订记录")
        self.diff.set_revert_enabled(False)
        self._set_large_controls()
        self._refresh_stats()

    def _set_large_controls(self) -> None:
        loading = self.diff.is_loading()
        if loading:
            label, tip = "取消对比", "取消载入，保留原对比"
        elif self._large_active:
            label, tip = "返回输入对比", "按保留的输入重新对比"
        else:
            label, tip = "对比 2 万行", "分批对比两份纯文本文档，可随时取消。原输入保留。"
        self.btn_large.setText(label)
        self.btn_large.setToolTip(tip)
        self._inputs.setVisible(not self._large_active)
        self._hint.setVisible(not self._large_active)
        self.btn_update.setVisible(not self._large_active)
        self.btn_reset.setVisible(not self._large_active)

    def _large_ready(self) -> None:
        self._large_active = True
        self._set_large_controls()
        self.diff.set_revert_enabled(True)
        self._refresh_stats()

    def _large_cancelled(self) -> None:
        self._set_large_controls()
        self.diff.set_revert_enabled(not self._pending_changes)
        self._refresh_stats()

    def _large_failed(self, message: str) -> None:
        self._large_cancelled()
        self.stats_label.setText(f"对比失败，{message}")

    def _mark_pending(self) -> None:
        if not self._syncing_input:
            self.diff.cancel_load()
        if not self._syncing_input and not self._pending_changes:
            self._pending_changes = True
            self.diff.set_revert_enabled(False)
            self._refresh_stats()

    def _on_revert(self, _index: int) -> None:
        """示例负责将回滚结果写回输入区，保留用户尚未用于对比的草稿。"""
        if not self._large_active and not self._pending_changes:
            self._syncing_input = True
            try:
                cursor = self.new_edit.textCursor()
                cursor.select(QTextCursor.Document)
                cursor.insertText(self.diff.new_text())
            finally:
                self._syncing_input = False
        self._refresh_stats()

    def _reset_samples(self) -> None:
        self.old_edit.setPlainText(DIFF_OLD)
        self.new_edit.setPlainText(DIFF_NEW)
        self.update_diff()

    def _on_hunk(self, index: int, total: int) -> None:
        self._refresh_stats(current=index)

    def _refresh_stats(self, current: int = None) -> None:
        n = self.diff.hunk_count()
        if current is None:
            current = self.diff.current_hunk()
        pos = f"，当前 {current + 1}/{n}" if 0 <= current < n else ""
        if self.diff.is_loading():
            self.stats_label.setText("正在准备 2 万行示例，原输入已保留")
        elif self._large_active:
            self.stats_label.setText(f"2 万行示例，共 {n} 处差异块{pos}")
        elif self._pending_changes:
            self.stats_label.setText("文本已更改，请更新对比")
        else:
            self.stats_label.setText(f"共 {n} 处差异块{pos}")


class JsonEditorDemoPage(QWidget):
    """JSON 编辑器演示页，数据和校验状态均由 Demo 提供。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.editor = JsonEditor(self._sample(), indent=2, parent=self)
        self.editor.setMinimumHeight(T("layout.control.h.md") * 15)
        self.status = QLabel("JSON 校验通过", self)
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        set_property(self.status, "role", "secondary")
        self.validate_button = Button("校验 JSON", size="sm", parent=self)
        self.indent = ComboBox(["缩进 2 格", "缩进 4 格"], size="sm", parent=self)
        self.indent.setAccessibleName("JSON 格式化缩进")
        self.format_button = Button("格式化", size="sm", variant="primary", parent=self)
        self.reset_button = Button("恢复示例", size="sm", parent=self)
        self.validate_button.clicked.connect(self._validate)
        self.format_button.clicked.connect(self._format)
        self.reset_button.clicked.connect(self._reset)
        self.editor.validation_changed.connect(self._on_validation)

        actions = flow_row(self.indent, self.format_button, self.validate_button, self.reset_button)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(T("layout.card.gap"))
        lay.addWidget(actions)
        lay.addWidget(self.editor, 1)
        lay.addWidget(self.status)

    @staticmethod
    def _sample():
        return {
            "workspace": "showcase",
            "enabled": True,
            "panels": ["navigator", "inspector", "log"],
        }

    def _validate(self) -> None:
        self.editor.validate()

    def _format(self) -> None:
        try:
            value = self.editor.json_value()
        except ValueError:
            return  # 校验信号已将错误显示在状态栏，保留原始输入。
        self.editor.set_indent(4 if self.indent.currentIndex() == 1 else 2)
        self.editor.set_json(value)

    def _reset(self) -> None:
        self.indent.setCurrentIndex(0)
        self.editor.set_indent(2)
        self.editor.set_json(self._sample())

    def _on_validation(self, valid: bool, message: str) -> None:
        self.status.setText("JSON 校验通过" if valid else f"JSON 无效：{message}")


class MarkdownEditorDemoPage(QWidget):
    """Markdown 源码、预览和分栏模式示例，文本由 Demo 提供。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.editor = MarkdownEditor(MARKDOWN_SAMPLE, mode="split", parent=self)
        self.editor.setMinimumHeight(T("layout.control.h.md") * 15)
        self.mode = ComboBox(["源码", "预览", "分栏"], size="sm", parent=self)
        self.mode.setAccessibleName("Markdown 显示模式")
        self.mode.setCurrentText("分栏")
        self.mode.currentTextChanged.connect(self._on_mode)
        self.reset = Button("恢复示例", size="sm", parent=self)
        self.reset.clicked.connect(self._reset)
        self.status = QLabel(self)
        set_property(self.status, "role", "secondary")
        self.editor.markdown_changed.connect(self._update_count)
        self._update_count(self.editor.markdown())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(T("layout.card.gap"))
        lay.addWidget(flow_row(QLabel("模式", self), self.mode, self.reset, self.status))
        lay.addWidget(self.editor, 1)

    def _reset(self):
        self.editor.set_markdown(MARKDOWN_SAMPLE)
        self._update_count(MARKDOWN_SAMPLE)

    def _update_count(self, text):
        lines = text.count("\n") + 1
        self.status.setText(f"{lines} 行    {len(text)} 个字符")

    def _on_mode(self, label: str) -> None:
        self.editor.set_mode({"源码": "source", "预览": "preview", "分栏": "split"}[label])


# ---------------------------------------------------------------------------
# 页面组装
# ---------------------------------------------------------------------------

def _single_editor(title, description, section_title, example):
    section = Section(section_title)
    section.layout().addWidget(example(parent=section))
    return make_page(title, description, [section])


def create_json_page():
    """单独加载 JSON 编辑器。"""
    return _single_editor(
        "JsonEditor 结构化编辑", "修改下方内容，选择缩进后点击「格式化」。"
        "可删除一个引号观察错误提示，校验失败时保留原文。",
        "JSON 校验与格式化", JsonEditorDemoPage,
    )


def create_markdown_page():
    """单独加载 Markdown 编辑器。"""
    return _single_editor(
        "MarkdownEditor 文档编辑", "在左侧修改标题、代码或表格，右侧同步预览。"
        "拖动中间的分隔线调整比例。切换到源码模式后暂停预览更新。",
        "源码与预览", MarkdownEditorDemoPage,
    )


def create_diff_page():
    """单独加载文档差异对比。"""
    return _single_editor(
        "DiffEditor 差异对比", "使用上一个和下一个按钮逐块查看差异。"
        "在自动模式下，宽度不足 900 像素时切换到内联显示。",
        "文档对比", DiffDemoPage,
    )


def create_page():
    """构建「代码编辑器」演示页（CE_SPEC §5）。"""
    editor_demo = EditorDemoPage()
    diff_demo = DiffDemoPage()
    json_demo = JsonEditorDemoPage()
    markdown_demo = MarkdownEditorDemoPage()

    tabs = Tabs(variant="line")
    tabs.addTab(editor_demo, "编辑器演示")
    tabs.addTab(diff_demo, "Diff 对比")
    tabs.addTab(json_demo, "JSON 编辑器")
    tabs.addTab(markdown_demo, "Markdown 编辑器")
    tabs.setMinimumHeight(720)

    sec = Section("CodeEditor / DiffEditor")
    sec.layout().addWidget(tabs)

    page = make_page(
        "代码编辑器",
        "支持多语言高亮、小地图、查找替换、诊断、断点和折叠。"
        "宿主可以统一注册语法高亮、补全和悬停提示。支持 "
        "Alt 单击多光标、Ctrl+D 同文编辑。Diff 子页提供并排和内联对比。",
        [sec],
    )
    # 供测试与集成的句柄
    page.tabs = tabs
    page.editor_demo = editor_demo
    page.diff_demo = diff_demo
    page.json_demo = json_demo
    page.markdown_demo = markdown_demo
    page.editor = editor_demo.editor
    page.diff = diff_demo.diff
    return page
