# -*- coding: utf-8 -*-
"""动效手册用语和代码。输入值一律序列化为 Python 字面量，界面不执行示例文本。"""

from inspect import getdoc, signature
import re
from textwrap import dedent, indent

from InstructionX_UIKit import anim


# 便于按任务查找。每组的顺序也与参数演示卡一一对应。
SECTIONS = {
    "anim_property": (
        ("进入与离开", (
            ("fade_in", "淡入"), ("fade_out", "淡出"), ("slide_in", "滑入"),
            ("zoom_in", "缩放进入"), ("spring_pop", "弹性弹出"), ("badge_pop", "角标弹入"),
            ("stagger_in", "交错入场"), ("blur_in", "模糊进入"), ("mask_reveal", "遮罩揭示"),
        )),
        ("交互反馈", (
            ("hover_lift", "悬停上浮"), ("button_morph_loading", "按钮变形"),
            ("ripple", "涟漪"), ("switch_toggle", "开关切换"),
        )),
        ("强调与循环", (
            ("pulse", "脉冲"), ("bounce", "弹跳"), ("swing", "摇摆"), ("shake", "抖动"),
            ("flash_highlight", "高亮闪烁"), ("float_loop", "漂浮循环"), ("pulse_glow", "辉光呼吸"),
            ("breathing", "呼吸"), ("gradient_flow", "背景渐变"), ("gradient_text_flow", "文字渐变"),
        )),
        ("页面与容器过渡", (
            ("cross_fade", "交叉淡化"), ("page_transition", "页面切换"),
            ("slide_transition", "滑动过渡"), ("container_morph", "容器变形"),
            ("shared_element", "共享元素"),
        )),
    ),
    "anim_painted": (
        ("加载与交互", (
            ("SpinnerArc", "旋转圈"), ("BouncingDots", "跳动的点"), ("CheckDraw", "对勾描绘"),
            ("LikeBurstButton", "点赞爆裂"), ("MagneticButton", "磁吸按钮"),
            ("SkeletonShimmer", "骨架微光"), ("Shimmer", "区域微光"), ("ProgressStriped", "条纹进度"),
        )),
        ("滚动内容", (
            ("ParallaxArea", "视差滚动"), ("ScrollReveal", "滚动渐显"),
            ("HorizontalScrollStrip", "横滚条带"), ("StickyHeader", "粘性固定头"),
            ("ScrollProgressBar", "滚动进度"), ("ScrollStoryArea", "滚动叙事"),
        )),
        ("文字与背景", (
            ("MarqueeLabel", "跑马灯"), ("FluidBackground", "流体背景"),
            ("TypewriterLabel", "打字机"), ("TextDecodeLabel", "文字解码"),
            ("NumberRollLabel", "数字滚动"), ("LetterStaggerLabel", "逐字进场"),
        )),
        ("卡片与透视", (
            ("CardTilt", "卡片倾斜"), ("CubeRotator", "立方体旋转"),
            ("FlipCard", "翻转卡片"), ("CoverFlow", "立体轮播"),
        )),
    ),
}


def description(name):
    """读取对外参数段，不把实现记录和旧的示例参数混入手册。"""
    target = getattr(anim, name)
    doc = (getdoc(target) or "").replace("`", "")
    doc = re.split(r"\n(?:示例|说明|实现说明|实现细节|注意事项)[：:]", doc, maxsplit=1)[0]
    parts = re.split(r"\n(?:用途|主要参数|参数|返回)[：:]", doc)
    title = parts[1].strip() if len(parts) > 1 else parts[0]
    terms = [dedent(text.rstrip("\n")).strip() for text in parts[2:]]
    detail = terms[0] if terms else ""
    if len(terms) > 1:
        detail += "\n\n返回值\n" + terms[1]
    detail = detail.replace("_SnapAnimation，", "").replace("**", "").replace("，见实现说明", "")
    return title.replace("\n", " "), name + str(signature(target)), detail.replace("；", "。")


def _args(options):
    return ", ".join(f"{key}={value!r}" for key, value in options.items())


def _property_source(name, title, options):
    opts = dict(options)
    imports = [f"from InstructionX_UIKit.anim import {name}"]
    setup = f'target = Button({title!r}, variant="primary", parent=view)'
    before = ""
    extra = ""
    geometry = "target.setGeometry(144, 84, 152, 52)"
    if name in ("cross_fade", "page_transition", "slide_transition"):
        imports.append("from PySide6.QtWidgets import QStackedWidget")
        setup = ('target = QStackedWidget(view)\n'
                 'target.addWidget(Button("第一步", variant="primary"))\n'
                 'target.addWidget(Button("第二步"))')
        extra = "index=1, "
    elif name == "switch_toggle":
        imports.append("from InstructionX_UIKit.components import Switch")
        setup = "target = Switch(parent=view)"
        geometry = "target.move(200, 96)"
    elif name == "stagger_in":
        setup = ('target = QWidget(view)\n'
                 'target.setGeometry(24, 70, 392, 96)\n'
                 'items = []\n'
                 'for i, text in enumerate(["创建", "校验", "完成"]):\n'
                 '    item = Button(text, variant="primary", parent=target)\n'
                 '    item.setGeometry(6 + 130 * i, 28, 120, 40)\n'
                 '    items.append(item)')
        geometry = ""
        extra = "children=items, "
    elif name == "shared_element":
        imports.append("from PySide6.QtCore import QRect")
        geometry = "target.setGeometry(32, 84, 112, 52)"
        extra = "to=QRect(296, 84, 112, 52), "
    elif name == "container_morph":
        imports.extend(("from PySide6.QtWidgets import QFrame", "from InstructionX_UIKit.theme import T"))
        setup = ('target = QFrame(view)\n'
                 'target.setStyleSheet("background: " + T("color.primary") + ";")')
        extra = "size=(170, 90), from_radius=0, "
    elif name == "flash_highlight":
        imports.extend(("from PySide6.QtGui import QColor", "from InstructionX_UIKit.theme import T"))
        extra = f'color=QColor(T("color.{opts.pop("color")}")), '
    elif name == "gradient_flow":
        imports.extend(("from PySide6.QtWidgets import QFrame", "from InstructionX_UIKit.theme import T"))
        setup = "target = QFrame(view)"
        a, b = {"theme": ("primary", "success"), "warm": ("warning", "danger"),
                "contrast": ("primary", "danger")}[opts.pop("palette")]
        before = f'colors = [T("color.{a}"), T("color.{b}")]\n'
        extra = "colors=colors, "
    elif name == "gradient_text_flow":
        imports.append("from PySide6.QtWidgets import QLabel")
        setup = 'target = QLabel("文字渐变", view)'
        geometry = "target.setGeometry(40, 84, 360, 52)"
    if "Button(" in setup:
        imports.append("from InstructionX_UIKit.components import Button")
    play = f"{before}handle = {name}(target, {extra}{_args(opts)})"
    if name == "ripple":
        play += "\nhandle.start(target.rect().center())"
    elif name == "hover_lift":
        play += "\n# 移入或移出按钮即可预览。结束使用时调用 handle.uninstall()。"
    elif name in ("button_morph_loading", "container_morph"):
        play += "\nQTimer.singleShot(1600, target, handle.restore)"
    core = "\n".join(imports) + "\n\n" + setup + ("\n" + geometry if geometry else "")
    body = "def play():\n" + indent(play + "\nview.handle = handle", "    ")
    body += "\n\n\nQTimer.singleShot(250, view, play)"
    return core + "\n\n" + body


def _painted_source(name, options):
    opts = dict(options)
    uses = set()
    setup = finish = ""
    if name == "ProgressStriped":
        finish = f'item.animateTo({opts.pop("target")!r})'
        opts["value"] = 30
    elif name == "NumberRollLabel":
        finish = f'item.rollTo({opts.pop("target")!r})'
    elif name == "TypewriterLabel":
        finish = f'item.start({opts.pop("text")!r})'
    elif name in ("TextDecodeLabel", "LetterStaggerLabel", "CheckDraw"):
        finish = "item.start()"
    elif name == "HorizontalScrollStrip":
        opts["items"] = ["设计", "令牌", "组件", "动画", "布局", "主题", "图表"]
    elif name == "CubeRotator":
        finish = "item.startAuto()" if opts.pop("auto") else "QTimer.singleShot(450, item, item.rotate)"
    elif name == "CoverFlow":
        opts["items"] = ["设计", "组件", "动画", "布局", "主题", "令牌", "图表"][:opts["items"]]
        finish = "QTimer.singleShot(450, item, item.next)"
    elif name == "CardTilt":
        uses.add("QLabel")
        finish = f'item.set_shadow({opts.pop("shadow")!r})'
    elif name == "ParallaxArea":
        uses.add("QLabel")
        n, height = opts.pop("layers"), opts.pop("layer_height")
        finish = (f"for i in range({n}):\n"
                  f"    factor = 0.2 + 0.7 * i / {max(n - 1, 1)}\n"
                  '    layer = QLabel(f"图层 {i + 1}")\n'
                  f"    item.addLayer(layer, factor=factor, height={height})")
    elif name == "ScrollStoryArea":
        count, step = opts.pop("steps"), opts.pop("delta")
        finish = (f'for i in range({count}):\n'
                  '    item.addStep(f"步骤 {i + 1}", "向下滚动查看下一项。" * 6)\n'
                  'bar = item.verticalScrollBar()\n'
                  f'QTimer.singleShot(600, item, lambda: bar.setValue({step}))')
    elif name in ("ScrollReveal", "StickyHeader", "ScrollProgressBar"):
        uses.add("QLabel")
        rows = opts.pop("blocks" if name == "ScrollReveal" else "rows")
        setup = ('body = QWidget()\n'
                 'column = QVBoxLayout(body)\n'
                 f'for i in range({rows}):\n'
                 '    row = QLabel(f"条目 {i + 1}")\n'
                 '    row.setMinimumHeight(56)\n'
                 '    column.addWidget(row)\n')
        if name == "StickyHeader":
            height = opts.pop("cover_height")
            finish = ('item.setHeaderWidget(QLabel("目录"))\n'
                      f'item.setBody(body, cover_height={height})')
        elif name == "ScrollProgressBar":
            uses.add("QScrollArea")
            setup += "scroll = QScrollArea()\nscroll.setWidgetResizable(True)\nscroll.setWidget(body)\n"
            finish = "layout.addWidget(scroll, 1)"
    imports = f"from InstructionX_UIKit.anim import {name}\n"
    if uses:
        imports += "from PySide6.QtWidgets import " + ", ".join(sorted(uses)) + "\n"
    first = {"CardTilt": 'QLabel("封面内容")', "ScrollReveal": "body", "ScrollProgressBar": "scroll"}
    args = ", ".join(filter(None, (first.get(name), _args(opts))))
    core = imports + "\nlayout = QVBoxLayout(view)\n" + setup
    core += f"item = {name}({args})\nlayout.addWidget(item)"
    if name in ("SkeletonShimmer", "Shimmer", "FluidBackground", "CardTilt"):
        core += "\nitem.setMinimumSize(240, 132)"
    return core + ("\n" + finish if finish else "")


def source(name, title, options, *, runnable=False):
    """根据演示参数生成一份能脱离 Demo 运行的代码。"""
    painter = name[0].isupper()
    core = _painted_source(name, options) if painter else _property_source(name, title, options)
    imports, body = core.split("\n\n", 1) if not painter else core.split("\nlayout =", 1)
    if painter:
        body = "layout =" + body
    base = ["QWidget"]
    if painter:
        base.insert(0, "QVBoxLayout")
    if runnable:
        base.insert(0, "QApplication")
    prefix = "from PySide6.QtCore import QTimer\n" if "QTimer." in core else ""
    prefix += "from PySide6.QtWidgets import " + ", ".join(base) + "\n" + imports + "\n"
    if not runnable:
        return prefix + "\nview = QWidget()\nview.resize(440, 220)\n" + body
    return (prefix + "from InstructionX_UIKit.theme import ThemeManager\n\n"
            "app = QApplication([])\n"
            "ThemeManager.instance().apply(app)\n"
            "view = QWidget()\n"
            f"view.setWindowTitle({title!r})\n"
            "view.resize(440, 220)\n\n"
            + body + "\n\nview.show()\napp.exec()\n")
