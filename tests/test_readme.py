# -*- coding: utf-8 -*-
"""验证中英文 README、示例数据指南的入口与可直接运行的组件示例。"""

import ast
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
    return ids | set(re.findall(r'<a\s+(?:id|name)="([^"]+)"', text))


def check_local_link(document, target):
    """按所在文档解析相对路径和页内锚点。"""
    path, _, anchor = unquote(target).partition("#")
    destination = (document.parent / path).resolve() if path else document
    assert destination.exists(), (document, path)
    if anchor:
        assert anchor in headings(destination), (document, target)
    return path


def check_links(name, text, counterpart, lang):
    """两种语言可有不同标题和本地化截图，指向的手册章节与共用图片须一致。"""
    targets = re.findall(r'(?:\]\(|(?:src|srcset|href)=")([^"\s)]+)', text)
    assert counterpart in targets, f"{name} 缺少语言切换入口"
    spatial_guide = "docs/SpatialView.en.md" if lang == "en" else "docs/SpatialView.md"
    assert spatial_guide in targets, f"{name} 缺少对应语言的空间视图手册"
    media = "docs/MEDIA.en.md" if lang == "en" else "docs/MEDIA.md"
    shot = "#try-one-shot" if lang == "en" else "#拿一段镜头试试"
    assert {media, media + shot} <= set(targets), f"{name} 缺少本语言的媒体手册或工作台教程"
    shared = set()
    for target in targets:
        if target.startswith("https://"):
            shared.add(target)
            continue
        if target == counterpart:
            continue
        path = check_local_link(ROOT / name, target)
        if path == spatial_guide:
            shared.add(target.replace(spatial_guide, "docs/SpatialView.md"))
        elif path in {"docs/MEDIA.md", "docs/MEDIA.en.md"}:
            # 先对本语言的完整相对链接逐条查验，再把两个对应的章节 ID 视作同一个入口。
            assert path == media, (name, target)
            shared.add("docs/MEDIA.md#拿一段镜头试试" if target == media + shot
                       else target.replace(media, "docs/MEDIA.md"))
        elif path:
            shared.add(target.replace(f"switch_{lang}_", "switch_"))
    return shared


def check_data_guides(readme_links):
    """只检查下载说明与公开链接，无需联网、创建缓存或准备真实数据。"""
    docs = ROOT / "docs"
    source = ROOT / "demo/manual/examples/medical.py"
    directories = {
        node.value.rstrip("/") + "/"
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8")))
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
        and re.fullmatch(r"data/medical/[\w./-]+", node.value)
    }
    assert directories
    names = {t.name for t in groups()["medical"].topics if t.key != "medical_sources"}
    manifest = "samples/spatial-gallery-225.txt"
    urls = (docs / manifest).read_text(encoding="ascii").splitlines()
    assert len(urls) == len(set(urls)) == 225
    base = "https://huggingface.co/datasets/cfahlgren1/met-splats-ply/resolve/"
    revision = urls[0].removeprefix(base).split("/")[0]
    assert re.fullmatch("[0-9a-f]{40}", revision)
    assert revision in (ROOT / "THIRD-PARTY.md").read_text(encoding="utf-8")
    prefix = re.escape(f"{base}{revision}/splats32k/")
    assert all(re.fullmatch(prefix + r"[0-9]+\.ply", url) for url in urls)
    examples = {f"{base}{revision}/splats32k/{key}.ply" for key in ("22860", "200")}
    assert examples <= set(urls) and examples <= readme_links

    guides = []
    for name in ("DEMO-DATA.md", "DEMO-DATA.en.md"):
        assert "docs/" + name in readme_links
        path = docs / name
        text = path.read_text(encoding="utf-8")
        targets = set(re.findall(r"\]\(([^)]+)\)", text))
        external = {target for target in targets if target.startswith("https://")}
        for target in targets - external:
            check_local_link(path, target)
        assert manifest in targets and examples <= external
        for token in names | directories | {"data/spatial/splats32k/"}:
            assert f"`{token}`" in text, (name, token)
        commands = re.findall(r"^```(powershell|python)\n(.+?)^```$", text, re.M | re.S)
        assert any("@docs/" + manifest in body and "data/spatial/splats32k" in body
                   for language, body in commands if language == "powershell")
        assert any(language == "python" for language, _ in commands)
        for language, body in commands:
            if language == "python":
                compile(body, name, "exec")
            for dest, url in re.findall(r'--output "([^"]+)" "(https://[^"]+)"', body):
                assert url in external and url in readme_links, (name, url)
                assert dest.rsplit("/", 1)[0] + "/" in directories, (name, dest)
        guides.append((external, commands))
    assert guides[0] == guides[1], "中英文数据下载入口或操作命令不一致"
    print(f"[通过] 双语示例数据指南覆盖 {len(names)} 个医疗组件和 {len(urls)} 件展墙链接")


def check_spatial_credits(name, text, title, museum):
    """分开核对原始照片与三维重建的署名，并要求各来源能在第三方清单中查到。"""
    section = text.partition(f"## {title}\n")[2].split("\n## ", 1)[0]
    assert "SpatialView" in section and "THIRD-PARTY.md#spatial-demo" in section, name
    notices = (ROOT / "THIRD-PARTY.md").read_text(encoding="utf-8")
    spatial = re.split(r'<a\s+(?:id|name)="spatial-demo"></a>\s*## ', notices, maxsplit=1)
    assert len(spatial) == 2, "第三方清单缺少空间视图章节"
    sources = set(re.findall(r'\]\((https://[^)]+)\)', spatial[1].split("\n## ", 1)[0]))
    urls = set(re.findall(r'\]\((https://[^)]+)\)', section))
    visible = re.sub(r'\]\(https://[^)]+\)', ']', section)
    for credit, source in (
        ("ETH Zurich", "https://www.research-collection.ethz.ch/items/"),
        ("ROBOTIS", "https://github.com/ROBOTIS-GIT/turtlebot3/"),
        ("cfahlgren1", "https://huggingface.co/datasets/cfahlgren1/met-splats-ply/"),
        (museum, "https://www.metmuseum.org/hubs/open-access"),
    ):
        assert credit in visible, (name, credit)
        assert any(url.startswith(source) for url in urls & sources), (name, source)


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
    check_data_guides(links_zh)
    check_spatial_credits("README.md", zh, "致谢与第三方", "大都会艺术博物馆")
    check_spatial_credits("README.en.md", en, "Acknowledgements", "The Metropolitan Museum of Art")
    print("[通过] 双语致谢中的点云、机器人、馆藏照片和三维重建来源")
    commands = r"^```bash\n(.+?)^```$"
    assert re.findall(commands, zh, re.M | re.S) == re.findall(commands, en, re.M | re.S)
    for name, text in (("README.md", zh), ("README.en.md", en)):
        assert __version__.replace("-v", " v", 1) in text
        check_sample(app, name, text)
    print("[通过] 双语入口、版本、目录、命令、图片、文档链接和字体声明")


if __name__ == "__main__":
    with checked_callbacks():
        main()
