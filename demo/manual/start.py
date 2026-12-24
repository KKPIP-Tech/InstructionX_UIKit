# -*- coding: utf-8 -*-
"""从项目安装到第一个可交互的应用。"""

from PySide6.QtCore import Qt

from .code import CodeSample
from .examples import lessons
from .primitives import Document, Rule, label


class GettingStarted(Document):
    """使用与 Button 条目相同的示例，按步骤解释窗口、主题和信号。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.body.addWidget(label(self.paper, "教程", "md", "medium", "secondary"))
        self.body.addWidget(label(self.paper, "快速开始", "hero", "bold"))
        self._note("创建一个可运行的桌面窗口。点击保存后，按钮在等待结果时暂停接收点击，完成后恢复。")
        self.body.addWidget(Rule(self.paper))
        self.section("1. 准备环境")
        self._note("使用 Python 3.14 或更高版本。在项目根目录使用虚拟环境，"
                   "执行以下命令安装依赖并启动本手册。")
        self.body.addWidget(CodeSample(
            self.paper, "python -m pip install -r requirements.txt\npython main.py",
            title="终端", python=False,
        ))
        self._note("已有 uv 环境时，可以在根目录直接执行 uv run --no-sync main.py。")
        self.section("2. 运行第一个示例")
        self._note("点击运行示例即可试用。也可以将完整脚本复制为项目根目录下的 first_button.py，"
                   "然后执行 python first_button.py。")
        example = CodeSample(self.paper, lessons()["button"], name="Button")
        example.toggle.setChecked(True)
        self.body.addWidget(example)
        self.section("3. 理解程序的执行顺序")
        for heading, text in (
            ("创建应用和主题", "每个进程只需要一个 QApplication。先调用 ThemeManager.instance().apply(app)，"
                        "再创建控件，确保字体、颜色和尺寸使用同一套令牌。"),
            ("连接信号", "把 clicked 连接到 submit。调用 set_loading(True) 后，按钮会显示等待状态。"
                      "示例用定时器模拟一次异步返回，应用可以在任务结束时调用 finish。"),
            ("显示与退出", "在主线程调用 show()，再用 app.exec() 启动事件循环。"
                      "界面对象在主线程更新，耗时的读写和计算不要阻塞事件循环。"),
        ):
            self.body.addWidget(label(self.paper, heading, "title.sm", "semibold"))
            self._note(text)
        self.section("接下来")
        for title, key in [
            ("为按钮设置样式与禁用状态", "button"), ("应用亮暗主题与设计令牌", "tokens"),
            ("用布局组织多个控件", "group/layouts"), ("查看表单校验示例", "form"),
            ("自定义组件文案", "i18n"), ("按用途浏览高级组件", "group/advanced"),
        ]:
            self.body.addWidget(self.link(title, key, after="nav-arrow-right"), 0, Qt.AlignLeft)
        self.body.addStretch()

    def _note(self, text):
        self.body.addWidget(label(self.paper, text, "lg", role="secondary", wrap=True))
