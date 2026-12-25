# -*- coding: utf-8 -*-
"""检查真实 Kit 和人为构造的错误文案，确保静态检查会报告具体行号。"""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.audit_i18n import audit, audit_source


def check_detection():
    fields = {"accept": set(), "count": {"n"}}
    path = "components/example.py"
    for code, expected in (
        ('self.setText("确认")', "移入目录"),
        ('QLabel("Action")', "固定文字"),
        ('self.setToolTip(f"Page {number}")', "固定文字"),
        ('def make(title="标签"): pass', "移入目录"),
        ('p.drawText(rect, f"已完成 {value}")', "移入目录"),
        ('tr(self, "missing")', "不存在"),
        ('bind_text(button, "unknown")', "不存在"),
        ('default_text("unknown")', "不存在"),
        ('tr(self, "count", value=1)', "模板字段"),
    ):
        errors = audit_source(path, "# 检查行号\n" + code, fields)
        assert len(errors) == 1 and errors[0].startswith(path + ":2 ") and expected in errors[0], errors
    assert not audit_source(path, '''
# 中文注释和异常说明均非界面文案
def make(title=default_text("accept")):
    """构造按钮。"""
    if not title:
        raise ValueError("无效输入")
    button = QPushButton(title)
    button.setToolTip(tr(button, "count", n=1))
    return button
''', fields)


def check_catalog():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "_messages.py").write_text(
            'MESSAGES = {"x": ("完成", "Done"), "x": ("结束", "Finish"), '
            '"y": ("标题",), "z": ("{name", "Name")}', encoding="utf-8")
        _, _, issues = audit(root)
        assert len(issues) == 3, issues
        for text in ("文案键重复", "缺少中英文默认值", "文案模板无效"):
            assert any(text in issue for issue in issues), issues


def main():
    check_detection()
    check_catalog()
    count, keys, issues = audit()
    assert count and keys and not issues, "\n".join(issues)
    print(f"界面文案静态检查通过，共 {count} 个文件、{keys} 个文案键")


if __name__ == "__main__":
    main()
