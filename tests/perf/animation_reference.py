# -*- coding: utf-8 -*-
"""单独进程用缓存优化前的源码绘制六张参考帧，不切换分支、不读取候选绘制器。"""

from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from PySide6.QtCore import QEvent
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFrame, QLabel


ROOT = Path(__file__).resolve().parents[2]
REVISION = "59db27c4231491b4fbab2a347339f38f61e798fd"
# 仅从固定提交取下列五份文件，全部校验后再加载。没有历史时明确失败。
SOURCES = {
    "_draw": "f089fd91ed63ef7943d2ece6bff92c410933f2ea328ca8abce35df127c9457f4",
    "theme": "54c9aea1e4e3ea667001a1f9088d9bb0cb165b6c9309030e1e109ac86abc64d6",
    "tokens": "834c632db347d33d972d5d4e423f2b4f49c9978d9231ea5bc64ca144c892adce",
    "anim/property": "389e66bf68743c2ff267d19aff410fe6ed613cc836decbec3cd040e038daf199",
    "anim/painted": "ff582a69f35e777df7270f5ee4c6e85a0cd909af65ccb8042934b455f518d068",
}


def prepare(folder):
    """临时包名与当前 Kit 隔离，避免在同一进程复用候选代码的模块缓存。"""
    package = folder / "_reference_59db27c"
    (package / "anim").mkdir(parents=True)
    for directory in (package, package / "anim"):
        (directory / "__init__.py").touch()
    for name, digest in SOURCES.items():
        source = f"{REVISION}:InstructionX_UIKit/{name}.py"
        data = subprocess.check_output(["git", "show", source], cwd=ROOT, timeout=20)
        if sha256(data).hexdigest() != digest:
            raise AssertionError(f"动画历史文件校验失败 {source}")
        (package / f"{name}.py").write_bytes(data)


def set_reference_typography(app):
    """仅加载字体资源。字体栅格化配置独立构造，不导入当前组件、主题或动画。"""
    from importlib.util import module_from_spec, spec_from_file_location
    from PySide6.QtGui import QFont
    from _reference_59db27c import theme, tokens

    spec = spec_from_file_location("_reference_fonts", ROOT / "InstructionX_UIKit" / "_misans.py")
    fonts = module_from_spec(spec)
    spec.loader.exec_module(fonts)
    fonts.register_fonts(app)

    def build(settings):
        font = QFont()
        font.setFamilies([*fonts.FAMILIES, *theme._families(tokens.FONT_FAMILY)])
        font.setStyleHint(QFont.SansSerif, QFont.PreferAntialias)
        font.setHintingPreference(QFont.PreferNoHinting)
        font.setPixelSize(settings["font.md"])
        return font

    theme._build_font = build
    tokens.LIGHT["color.text.tertiary"] = "#616D7D"
    tokens.DARK["color.text.tertiary"] = "#909BAA"


def render(output):
    from _reference_59db27c.anim.painted import CardTilt, FlipCard, ScrollStoryArea
    from _reference_59db27c.anim.property import _SnapshotOverlay, _grab_pixmap
    from _reference_59db27c.theme import ThemeManager, apply_shadow

    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    if "--misans" in sys.argv:
        set_reference_typography(app)
    theme = ThemeManager.instance()
    theme.set_mode("light")
    theme.apply(app)

    def save(widget, name):
        frame = widget.grab().toImage().convertToFormat(QImage.Format_RGBA8888)
        if frame.isNull() or not frame.save(str(output / f"{name}.png")):
            raise AssertionError(f"无法写入历史帧 {name}")

    story = ScrollStoryArea()
    story.addStep("第一步", "隐藏时不得产生快照工作。")
    story.addStep("第二步", "恢复后重新抓取当前主题。")
    story.resize(380, 260)
    story.show()
    QTest.qWait(180)
    save(story, "story_visible")
    story.hide()
    theme.set_mode("dark")
    theme.set_mode("light")
    QTest.qWait(150)
    story.show()
    QTest.qWait(180)
    save(story, "story_restored")
    story.close()

    tilt = CardTilt(QLabel("倾斜内容"))
    tilt.resize(280, 190)
    tilt.show()
    tilt._set_tilt(4.0, -3.0)
    QTest.qWait(30)
    save(tilt, "tilt_fixed")
    tilt.close()

    frame = QFrame()
    frame.setProperty("role", "card")
    frame.resize(180, 90)
    frame.show()
    apply_shadow(frame, "sm")
    QTest.qWait(40)
    save(frame, "shadow")
    frame.close()

    label = QLabel("快照固定帧")
    label.resize(160, 80)
    label.show()
    QTest.qWait(20)
    overlay = _SnapshotOverlay(label, _grab_pixmap(label), margin=12)
    overlay.blur, overlay.opacity, overlay.scale = 3.5, 0.65, 1.04
    save(overlay, "snapshot_fixed")
    overlay.deleteLater()
    label.close()
    app.sendPostedEvents(None, QEvent.DeferredDelete)

    flip = FlipCard("问题面", "答案面")
    flip.resize(240, 150)
    flip.show()
    QTest.qWait(20)
    animation = flip.flip()
    animation.setCurrentTime(animation.duration() // 2)
    animation.stop()
    QTest.qWait(20)
    save(flip, "flip_fixed")
    flip.close()


if __name__ == "__main__":
    output = Path(sys.argv[1]).resolve()
    if not output.is_relative_to((ROOT / "temp").resolve()) or any(output.iterdir()):
        raise ValueError("请使用仓库 temp 内独立的空目录保存参考帧")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    with TemporaryDirectory(dir=ROOT / "temp") as temp:
        prepare(Path(temp))
        sys.path.insert(0, temp)
        render(output)
