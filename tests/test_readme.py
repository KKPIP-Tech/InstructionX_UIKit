# -*- coding: utf-8 -*-
"""验证中英文 README 的入口、相对链接和可直接运行的组件示例。"""

from functools import cache
import os
from pathlib import Path
import re
import sys
from unittest.mock import patch
from urllib.parse import unquote

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6 import QtWidgets
from shiboken6 import delete

from demo.manual.catalog import groups, topics
from InstructionX_UIKit import MISANS_NOTICE, ThemeManager, __version__
from InstructionX_UIKit.components import HoldToButton
from tests.perf.qt_window_check import checked_callbacks


@cache
def headings(path):
    """处理当前链接目标中包含的中英文标题、节号和显式页内锚点。"""
    text = path.read_text(encoding="utf-8")
    titles = re.findall(r"^#+ (.+)$", text, re.M)
    ids = {re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-") for title in titles}
    return ids | set(re.findall(r'<a name="([^"]+)">', text))


def check_links(name, text, counterpart, lang):
    """两种语言可有不同标题和本地化截图，指向的手册章节与共用图片须一致。"""
    targets = re.findall(r'(?:\]\(|(?:src|srcset|href)=")([^"\s)]+)', text)
    assert counterpart in targets, f"{name} 缺少语言切换入口"
    shared = set()
    for target in targets:
        if target.startswith("https://"):
            shared.add(target)
            continue
        if target == counterpart:
            continue
        path, _, anchor = unquote(target).partition("#")
        destination = ROOT / (path or name)
        assert destination.exists(), (name, path)
        if anchor:
            assert anchor in headings(destination), (name, target)
        if path:
            shared.add(target.replace(f"switch_{lang}_", "switch_"))
    return shared


def check_sample(app, name, text):
    """在同一个测试进程中复用应用和事件循环，执行读者复制的完整代码。"""
    samples = re.findall(r"^```python\n(.+?)^```$", text, re.M | re.S)
    assert samples, f"{name} 缺少 Python 示例"
    theme = ThemeManager.instance()
    theme.set_mode("light")
    namespace = {}
    with (
        patch.object(QtWidgets, "QApplication", return_value=app),
        patch.object(app, "exec", return_value=0) as event_loop,
    ):
        exec(compile(samples[0], name, "exec"), namespace)
        event_loop.assert_called_once()
    control = namespace["button"]
    try:
        app.processEvents()
        assert isinstance(control, HoldToButton) and control.isVisible()
        assert control.duration() == 1000 and theme.effective_mode == "light"
        control.canceled.emit()
        assert theme.effective_mode == "light"
        control.confirmed.emit()
        assert theme.effective_mode == "dark"
    finally:
        control.close()
        delete(control)
        app.processEvents()
    print(f"[通过] {name} 首个示例可运行，取消保持亮色，确认切换暗色")


def main():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    zh = (ROOT / "README.md").read_text(encoding="utf-8")
    en = (ROOT / "README.en.md").read_text(encoding="utf-8")
    assert MISANS_NOTICE in zh and "This software uses the MiSans font." in en
    assert f"{len(groups())} 个分类" in zh and f"{len(groups())} categories" in en
    assert f"{len(topics())} 个主条目" in zh and f"{len(topics())} topics" in en
    links_zh = check_links("README.md", zh, "README.en.md", "zh")
    links_en = check_links("README.en.md", en, "README.md", "en")
    assert links_zh == links_en, links_zh ^ links_en
    commands = r"^```bash\n(.+?)^```$"
    assert re.findall(commands, zh, re.M | re.S) == re.findall(commands, en, re.M | re.S)
    for name, text in (("README.md", zh), ("README.en.md", en)):
        assert __version__.replace("-v", " v", 1) in text
        check_sample(app, name, text)
    print("[通过] 双语入口、版本、目录、命令、图片、文档链接和字体声明")


if __name__ == "__main__":
    with checked_callbacks():
        main()
