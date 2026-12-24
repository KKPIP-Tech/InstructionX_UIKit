# -*- coding: utf-8 -*-
"""回归自测：MarkdownView 流式增量渲染一致性 + 流式对话滚动跟随状态机。

对应 dev 修复提交：
- ``fix(components): 修复 MarkdownView 流式增量渲染多项缺陷``
- ``fix(layouts): 修复流式对话滚动跟随状态机两处误判``

直接运行（无 pytest 依赖）::

    QT_QPA_PLATFORM=offscreen python tests/test_fix_mdstream.py

覆盖：
- 含空行的闭合围栏按单 chunk / 按行 / 逐字符流式追加后，与一次性
  ``set_markdown`` 的文档纯文本逐字符一致、块数一致；
- 未闭合块级公式（``$$`` 含空行）分片流式追加，降级显示与一次性渲染
  纯文本一致（空行不被吞）；
- 段落→列表流式后不残留空块（块数与一次性一致）；
- 增量渲染字族：流式渲染的正文 fragment 字体与一次性渲染一致；
- theme_changed 生命周期：视图 deleteLater 销毁后切换主题不抛
  RuntimeError；
- ChatConversation：clear_messages 后 _follow 复位，清空重填自动跟随到底；
- 滚动钳制不误判：用户上翻后主题切换（文档瞬态收缩）保持 _follow=False，
  追加消息不强拉到底。
"""

import os
import sys
import time
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_FAILURES = []


def check(name):
    """装饰器：登记一项检查，异常即记为失败。"""

    def deco(fn):
        try:
            fn()
            print(f"  [通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"  [失败] {name}")
            traceback.print_exc()

    return deco


def assert_true(cond, msg=""):
    if not cond:
        raise AssertionError(msg or "断言失败")


def assert_eq(actual, expected, msg=""):
    if actual != expected:
        raise AssertionError(f"{msg} 期望 {expected!r}，实际 {actual!r}")


from PySide6.QtCore import QCoreApplication, QElapsedTimer, QEvent, QProcess  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from InstructionX_UIKit.theme import ThemeManager  # noqa: E402
from InstructionX_UIKit.components.markdown_view import MarkdownView  # noqa: E402
from InstructionX_UIKit.components.math_render import MathRenderHub  # noqa: E402
from InstructionX_UIKit.layouts.chat_conversation import ChatConversation  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
ThemeManager.instance().apply(app)
ThemeManager.instance().set_mode("light")


def pump(ms):
    """推进事件循环 ms 毫秒（布局 / 延迟信号落定）。"""
    t = QElapsedTimer()
    t.start()
    while t.elapsed() < ms:
        QCoreApplication.processEvents()


# ---------------------------------------------------------------------------
# MarkdownView 流式一致性辅助
# ---------------------------------------------------------------------------

def render_oneshot(src):
    """一次性 set_markdown，返回 (纯文本, 块数, 视图)。"""
    v = MarkdownView()
    v.set_markdown(src)
    return v.document().toPlainText(), v.document().blockCount(), v


def render_streamed(src, chunks):
    """按给定分片流式追加，返回 (纯文本, 块数, 视图)。"""
    v = MarkdownView()
    for c in chunks:
        v.append_markdown(c)
    return v.document().toPlainText(), v.document().blockCount(), v


def assert_stream_consistent(name, src, chunkings):
    """每种分片方案的流式结果与一次性渲染逐字符一致、块数一致。"""
    text0, blocks0, v0 = render_oneshot(src)
    for label, chunks in chunkings:
        assert_eq("".join(chunks), src, f"{name}/{label} 分片拼接≠原文")
        text1, blocks1, v1 = render_streamed(src, chunks)
        assert_eq(text1, text0, f"{name}/{label} 流式纯文本与一次性不一致")
        assert_eq(blocks1, blocks0, f"{name}/{label} 流式块数与一次性不一致")
        v1.deleteLater()
    v0.deleteLater()


# ---------------------------------------------------------------------------
# 1. 含空行的闭合围栏：单 chunk / 按行 / 逐字符
# ---------------------------------------------------------------------------

FENCE_SRC = "```py\na=1\n\nb=2\n```\n\ntail"


@check("围栏含空行：单 chunk / 按行 / 逐字符流式与一次性一致")
def _():
    assert_stream_consistent("围栏含空行", FENCE_SRC, [
        ("单chunk", [FENCE_SRC]),
        ("按行", FENCE_SRC.splitlines(keepends=True)),
        ("逐字符", list(FENCE_SRC)),
    ])


# ---------------------------------------------------------------------------
# 2. 未闭合块级公式（$$ 含空行）：降级显示不吞空行
# ---------------------------------------------------------------------------

MATH_SRC = "$$\nx=1\n\ny=2"


@check("未闭合块级公式含空行：分片流式与一次性纯文本一致")
def _():
    assert_stream_consistent("未闭合$$", MATH_SRC, [
        ("单chunk", [MATH_SRC]),
        ("空行随前文", ["$$\nx=1\n\n", "y=2"]),
        ("空行独立chunk", ["$$\nx=1", "\n\n", "y=2"]),
        ("开启行独立", ["$$", "\nx=1\n\ny=2"]),
        ("逐字符", list(MATH_SRC)),
    ])
    # 空行不被吞：Qt Markdown 语义下空行是段落分隔符（toPlainText 块间为
    # 单个 \n），x=1 与 y=2 必须分属不同块，而非折叠进同一行
    text0, blocks0, v = render_oneshot(MATH_SRC)
    assert_true("x=1\ny=2" in text0,
                f"一次性渲染空行未分段（被吞或折叠）: {text0!r}")
    assert_true(blocks0 >= 2, f"一次性渲染块数异常: {blocks0}")
    v.deleteLater()


# ---------------------------------------------------------------------------
# 3. 段落→列表：流式后不残留空块
# ---------------------------------------------------------------------------

LIST_SRC = "# 标题\n\n正文 **加粗** 与 `代码`\n\n- 列表一\n- 列表二\n"


@check("段落→列表：流式块数与一次性一致（无残留空块）")
def _():
    assert_stream_consistent("段落→列表", LIST_SRC, [
        ("单chunk", [LIST_SRC]),
        ("按行", LIST_SRC.splitlines(keepends=True)),
        ("逐字符", list(LIST_SRC)),
    ])


# ---------------------------------------------------------------------------
# 4. 增量渲染字族：流式 fragment 字体与一次性一致
# ---------------------------------------------------------------------------

def _fragment_families(doc):
    """文档全部非空 fragment 的 (文本, 字体族元组) 列表。"""
    out = []
    block = doc.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            if frag.isValid() and frag.text().strip():
                out.append((frag.text(),
                            tuple(frag.charFormat().font().families())))
            it += 1
        block = block.next()
    return out


#: CSS generic 字族（一次性渲染经 CSS 声明保留 generic 兜底名，增量路径
#: 经 QFont.setFamilies 按 _families() 约定剔除——归一化后两者可比）
_GENERIC_FAMILIES = {"sans-serif", "serif", "monospace", "cursive", "fantasy"}


def _norm_families(fams):
    """字体族元组剔除 generic 族（两条渲染管线的固有表示差异）。"""
    return tuple(f for f in fams if f.lower() not in _GENERIC_FAMILIES)


@check("增量渲染字族：流式 fragment 字体与一次性渲染一致")
def _():
    text0, _, v0 = render_oneshot(LIST_SRC)
    text1, _, v1 = render_streamed(LIST_SRC, list(LIST_SRC))
    fams0 = [(t, _norm_families(f)) for t, f in _fragment_families(v0.document())]
    fams1 = [(t, _norm_families(f)) for t, f in _fragment_families(v1.document())]
    set0 = {f for _, f in fams0}
    set1 = {f for _, f in fams1}
    assert_eq(set1, set0, "流式与一次性的字体族集合（归一化后）不一致")
    # 正文 fragment 逐字对比（「正文」起首的段落 fragment），且族非空
    # （非空证明走令牌字族而非 Qt 默认字体）
    body0 = [f for t, f in fams0 if t.startswith("正文")]
    body1 = [f for t, f in fams1 if t.startswith("正文")]
    assert_true(bool(body0) and bool(body1),
                f"未找到正文 fragment: 一次性={body0} 流式={body1}")
    assert_eq(body1, body0, "正文 fragment 字体族不一致")
    assert_true(all(body1), f"流式正文 fragment 字体族为空: {body1}")
    v0.deleteLater()
    v1.deleteLater()


# ---------------------------------------------------------------------------
# 5. theme_changed 生命周期：视图销毁后切换主题不抛 RuntimeError
# ---------------------------------------------------------------------------

@check("theme_changed 生命周期：deleteLater 销毁后切换主题无 RuntimeError")
def _():
    tm = ThemeManager.instance()
    views = [MarkdownView(LIST_SRC) for _ in range(3)]
    survivor = MarkdownView(FENCE_SRC)
    pump(50)
    for v in views:
        v.deleteLater()
    # 冲刷 DeferredDelete，确保 C++ 侧对象真正销毁后再发射 theme_changed
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    pump(50)
    try:
        tm.set_mode("dark")
        pump(100)
        tm.set_mode("light")
        pump(100)
    except RuntimeError:
        raise AssertionError("视图销毁后切换主题抛出 RuntimeError")
    # 幸存视图在两次主题切换后渲染内容不变
    assert_eq(survivor.document().toPlainText(),
              render_oneshot(FENCE_SRC)[0], "幸存视图主题切换后纯文本变化")
    survivor.deleteLater()


# ---------------------------------------------------------------------------
# 6. ChatConversation：clear_messages 后 _follow 复位
# ---------------------------------------------------------------------------

LONG_MSG = "# 长消息\n\n" + "这是一段用于撑高文档的中文内容。\n\n" * 60


@check("clear_messages 后 _follow 复位：清空重填自动跟随到底")
def _():
    conv = ChatConversation(
        messages=[{"role": "assistant", "content": LONG_MSG}],
        show_input=False)
    conv.resize(500, 300)
    conv.show()
    pump(400)
    bar = conv._scroll.verticalScrollBar()
    assert_true(bar.maximum() > 0, f"内容未撑出滚动范围 max={bar.maximum()}")
    # 用户上翻到顶部
    bar.setValue(0)
    pump(50)
    assert_true(not conv._follow, "上翻后 _follow 应为 False")
    # 清空 → _follow 复位
    conv.clear_messages()
    pump(200)
    assert_true(conv._follow, "clear_messages 后 _follow 应复位为 True")
    assert_eq(len(conv._rows), 0, "clear 后行布局未全部摘除")
    # 重新填充 → 自动跟随到底
    for i in range(3):
        conv.add_message("assistant", f"清空后的第 {i + 1} 条消息。" + "行\n\n" * 20)
        pump(100)
    pump(300)
    assert_true(bar.value() >= bar.maximum() - 4,
                f"清空重填后未跟随到底 value={bar.value()} max={bar.maximum()}")
    conv.deleteLater()


# ---------------------------------------------------------------------------
# 7. ChatConversation：滚动钳制不误判（主题切换瞬态收缩）
# ---------------------------------------------------------------------------

@check("滚动钳制不误判：上翻后主题切换保持 _follow=False，追加不强拉")
def _():
    tm = ThemeManager.instance()
    conv = ChatConversation(
        messages=[{"role": "assistant", "content": LONG_MSG}],
        show_input=False)
    conv.resize(500, 300)
    conv.show()
    pump(400)
    bar = conv._scroll.verticalScrollBar()
    assert_true(bar.maximum() > 0, f"内容未撑出滚动范围 max={bar.maximum()}")
    # 用户翻到中部阅读
    mid = bar.maximum() // 2
    bar.setValue(mid)
    pump(50)
    assert_true(not conv._follow, "翻页后 _follow 应为 False")
    try:
        # 主题切换 → MarkdownView 全量重渲染，占位期文档瞬态收缩，
        # Qt 会把 value 钳到新 maximum——这是布局变化而非用户回到底部
        tm.set_mode("dark")
        pump(600)
        assert_true(not conv._follow,
                    f"主题切换后 _follow 被误判为 True"
                    f"（value={bar.value()} max={bar.maximum()}）")
        # 追加消息不应强拉到底
        conv.add_message("assistant", "主题切换后的追加消息。" + "行\n\n" * 30)
        pump(400)
        assert_true(not conv._follow, "追加消息后 _follow 应保持 False")
        assert_true(bar.value() < bar.maximum() - 4,
                    f"追加消息后阅读位置被强拉到底"
                    f"（value={bar.value()} max={bar.maximum()}）")
    finally:
        tm.set_mode("light")
        pump(100)
        conv.deleteLater()


@check("完整加粗分片局部追加且亮暗最终像素一致")
def _():
    tm = ThemeManager.instance()
    source = "前置 **加粗**"
    chunks = [f" 第 {index} 个 **Markdown 分片**" for index in range(8)]
    try:
        for mode in ("light", "dark"):
            tm.set_mode(mode)
            pump(50)
            streamed = MarkdownView(variant="plain")
            streamed.append_markdown(source)
            original = streamed._render_paragraph
            original_parse = streamed._parse_html
            original_viewport_update = streamed.viewport().update
            calls = []
            parse_calls = []
            paint_calls = []

            def counted(*args, **kwargs):
                calls.append(args)
                return original(*args, **kwargs)

            def counted_parse(*args, **kwargs):
                parse_calls.append(args)
                return original_parse(*args, **kwargs)

            def counted_viewport_update(*args, **kwargs):
                paint_calls.append(args)
                return original_viewport_update(*args, **kwargs)

            streamed._render_paragraph = counted
            streamed._parse_html = counted_parse
            streamed.viewport().update = counted_viewport_update
            for chunk in chunks:
                streamed.append_markdown(chunk)
            assert_eq(len(calls), 0, f"{mode} 完整加粗分片不应重排整个段落")
            assert_eq(len(parse_calls), 0, f"{mode} 完整加粗分片不应重复导入 HTML")
            assert_eq(len(paint_calls), 0, f"{mode} 增量文档应由 Qt 局部失效而非整幅重绘")
            reference = MarkdownView(source + "".join(chunks), variant="plain")
            assert_eq(streamed.toPlainText(), reference.toPlainText(), f"{mode} 纯文本不一致")
            assert_eq(streamed.document().blockCount(), reference.document().blockCount(),
                      f"{mode} 块数不一致")
            streamed.resize(760, 180)
            reference.resize(760, 180)
            streamed.show()
            reference.show()
            pump(80)
            actual = streamed.grab().toImage()
            expected = reference.grab().toImage()
            if actual != expected:
                actual.save(str(ROOT / "temp" / f"md_inline_{mode}_actual.png"))
                expected.save(str(ROOT / "temp" / f"md_inline_{mode}_expected.png"))
                raise AssertionError(f"{mode} 局部追加与一次性渲染存在像素差异")
            streamed.close()
            reference.close()
    finally:
        tm.set_mode("light")
        pump(50)


@check("正文变化回调中的替换、追加与清空以最新源文本为准")
def _():
    from shiboken6 import isValid

    for operation in ("追加", "整体更新", "清空", "多次替换", "立即回收", "新的分片", "嵌套追加", "同值"):
        view = MarkdownView("原文")
        calls = []

        def change():
            calls.append(view.markdown())
            if len(calls) == 1:
                if operation == "嵌套追加":
                    view.append_markdown(" **新内容**")
                else:
                    view.set_markdown("替换")
            elif (operation in ("多次替换", "立即回收", "新的分片")
                  and view.markdown() == "替换" and view.toPlainText() == "替换"):
                view.set_markdown("再次写入")
            elif operation == "同值":
                view.set_markdown(view.markdown())

        view.textChanged.connect(change)
        if operation == "整体更新":
            view.set_markdown("待覆盖")
        elif operation == "清空":
            view.clear()
        else:
            view.append_markdown(" 待覆盖")
        if operation == "立即回收":
            view.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            pump(20)
            assert_true(not isValid(view))
            continue
        if operation == "新的分片":
            view.append_markdown(" 末尾")
        pump(25)
        expected = {"多次替换": "再次写入", "新的分片": "再次写入 末尾",
                    "嵌套追加": "原文 待覆盖 **新内容**"}.get(operation, "替换")
        reference = MarkdownView(expected)
        try:
            assert_eq(view.markdown(), expected, operation)
            assert_eq(view.toPlainText(), reference.toPlainText(), operation)
            assert_true(not view._rendering and not view._render_pending)
            assert_true(len(calls) < 20, f"{operation} 重入未收敛")
        finally:
            view.deleteLater()
            reference.deleteLater()


def list_items(view):
    """无序列表外观相同也可能分属不同对象，核对可见编号、类型、级别和组内条数。"""
    result = []
    block = view.document().firstBlock()
    while block.isValid():
        group = block.textList()
        if group is not None:
            result.append((block.blockNumber(), group.itemText(block), group.count(),
                           group.format().style(), group.format().indent()))
        block = block.next()
    return result


def check_stream_images(cases):
    """同时核对 Markdown 源文、Qt 文档、块数量与实际视口。"""
    tm = ThemeManager.instance()
    try:
        for mode in ("light", "dark"):
            tm.set_mode(mode)
            pump(30)
            for start, chunks in cases:
                source = start + "".join(chunks)
                streamed = MarkdownView(start, variant="plain")
                reference = MarkdownView(source, variant="plain")
                name = f"{mode} {start!r} 续写 {chunks!r}"
                try:
                    for chunk in chunks:
                        streamed.append_markdown(chunk)
                    assert_eq(streamed.markdown(), source, name)
                    assert_eq(streamed.toPlainText(), reference.toPlainText(), name)
                    assert_eq(streamed.document().blockCount(), reference.document().blockCount(), name)
                    assert_eq(list_items(streamed), list_items(reference), name)
                    for view in (streamed, reference):
                        view.resize(590, 205)
                        view.show()
                    if reference._math_hub is not None:
                        timer = QElapsedTimer()
                        timer.start()
                        while (streamed._pending_math or reference._pending_math) and timer.elapsed() < 35000:
                            pending = streamed._pending_math | reference._pending_math
                            assert_true(not any(reference._math_hub.is_failed(key) for key in pending),
                                        f"{name} 公式渲染失败")
                            app.processEvents()
                            time.sleep(0.01)
                        assert_true(not streamed._pending_math and not reference._pending_math,
                                    f"{name} 未取得公式最终图像")
                    app.processEvents()
                    assert_true(streamed.grab().toImage() == reference.grab().toImage(),
                                f"{name} 流式与一次性渲染像素不同")
                finally:
                    streamed.close()
                    reference.close()
                    streamed.deleteLater()
                    reference.deleteLater()
                    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    finally:
        tm.set_mode("light")
        pump(30)


@check("标题、代码块、列表与表格后追加正文的亮暗间距和像素与一次性相同")
def _():
    check_stream_images([
        ("", ["# 标题\n\n正文"]),
        ("", ["标题\n\n## 次标题", "\n\n正文"]),
        ("", ["```py\na=1\n```\n\n正文"]),
        ("", ["| 列 |\n|---|\n|值|", "\n\n正文"]),
        ("", ["# 标题\n\n**正文**"]),
        ("", ["# 标题\n\n第一句话", " 第二句 **加粗**"]),
        ("", ["# 标题\n\n普通", "\n\n第二句"]),
        ("", ["- 一\n- 二\n\n最后"]),
        ("", ["# 标题\n\n第一句话\n\n第二句"]),
        ("", ["前段\n\n```py\n1\n\n2\n```", "\n\n正文"]),
    ])


@check("非空内容转流式后保留原始换行、代码首行、末段样式与跨片段结构")
def _():
    check_stream_images([
        ("开头", ["继续", "测试"]),
        ("开头", [" 继续", " 第 3 个 **分片**"]),
        ("最初", [" **后续**", " 第 4 个 **分片**"]),
        ("**最初**", [" 更长", " 结尾"]),
        ("前段\n\n", ["新段"]),
        ("姓名\n", ["下一行"]),
        ("姓名\n", ["\n第二段"]),
        ("标题\n\n正文", [" 续写", " **后续**"]),
        ("# 标题\n\n正文", [" 续写", " **后续**"]),
        ("前段\n\n- 清单甲", ["\n- 清单乙", "\n\n完成"]),
        ("前段\n\n**已有", ["内容** 之后", " 续写"]),
        ("# 标题", ["延续", "\n\n正文"]),
        ("前段\n\n```py\nprint(1)", ["\nprint(2)", "\n```", "\n\n结束"]),
        ("|列|另|\n|---|---|\n|甲|一|", ["\n|乙|二|", "\n\n完毕"]),
        ("标题\n第一行", [" 继续", "\n第二行"]),
        ("文字\n\n- a\n- b\n\n后续", ["下半段", " **分片**"]),
        ("文字\n\n```py\nx=1\n```\n\n后续", [" 继续", " **分片**"]),
        ("**加粗** 前段", [" **测试**", " 继续"]),
        ("前面 **加粗** ", ["接着", " 继续"]),
        ("前缀 ", ["拼接", " 继续"]),
        ("前缀 ", [" **加粗**", " 继续"]),
        ("", ["第一段"]),
        ("一二\n\n三 **加粗**", [" 继续", " 第 1 个 **文本**"]),
        ("简体中文 𠀀", ["后缀", " **强调**"]),
        ("前面 **加粗**", [" 继续", "\n下一行"]),
        ("前言\n\n1. 一\n2. 二", ["\n3. 三", "\n\n正文"]),
        ("\n\n", ["段落", " 追记"]),
        ("一\n\n\n", ["段落", " 追记"]),
        ("前\n\n结束\n", ["下一行", " **更多**"]),
        ("前\n\n正文 ", ["普通分片", " **更多**"]),
        ("**边界**", ["**相邻**", " 更新"]),
        ("a  ", ["b  ", "c"]),
        ("正文\n\n后段", ["\n\n新段", " 追加"]),
        ("正文\n\n后段", ["\n- 清单", "\n- 第二", "\n\n新段"]),
        ("正文", ["\n", "下一行", " **加粗**"]),
        ("正文", ["\n", "\n下一段"]),
        ("正文", ["\n\n", "下一段"]),
        ("\n", ["\n正文"]),
        ("*斜体*", [" 继续", " **加粗**"]),
        ("[链接](https://example.org)", [" 继续", " **加粗**"]),
        ("1. 项目", ["二", "\n2. 第二项"]),
        ("\n### 头", [" 签", "、文字"]),
        ("\n```\nabc\n\n", ["def", "\n```", "\n\n文本"]),
        ("\n```\nabc\n\nxyz", ["续接", "\n```", "\n\n文本"]),
        ("\n```\nabc\n```", ["\n追加", " 部分"]),
        ("\n```\nabc\n```\n\n", ["段落", " 部分"]),
        ("\n> 引用", ["内追加", "\n> 原文", "\n\n其他"]),
        ("中文与 **英文**\n续行", [" 追加", "，测试"]),
        ("前段\n\n内容", [" **加粗**", "。", " **继续**"]),
        ("前段\n\n- 甲\n- 乙", ["\n- 丙\n- 丁", " 续写"]),
        ("参考\n\n\n末尾", ["，追加"]),
        ("测试\r\n", ["另一行"]),
        ("第一。\r\n\r\n", ["第二。"]),
        ("一个中文标题", ["\n---", "\n正文"]),
        ("上一行\n\n正文", ["\n\n## 下一标题", "\n\n正文"]),
        ("前一段\n\n正文", ["\n\n| 列一 | 列二 |\n|---|---|\n|甲|乙|", "\n\n最后"]),
        ("文本", ["\n\n```py\nprint(1)", "\n```", "\n\n结尾"]),
        ("甲乙", ["A", "B", "C", "**变化**"]),
        ("带 CR\r", ["\n继续"]),
        ("段落", ["\r", "\n", "\r", "\n下一段"]),
        ("前文\n\n```\nabc\n\nxyz", [" **粗体**", "\n```", "\n\n正文"]),
        ("前文\n\n```\nabc\n\nxyz", ["续写 **粗体**", "\n```", "\n\n正文"]),
        ("前文\n\n~~~\n\nxyz", [" **粗体**", "\n~~~", "\n\n正文"]),
        ("段落\n\n收尾", ["\n=", "=", "\n正文"]),
        ("尾行", ["\n----", "\n\n第二段"]),
        ("**片段**", [" **加粗**", "  两个空格", " **再见**"]),
        ("**前段**", ["\n`代码`", " **更多**"]),
        ("前文\n\n```py\n\nx=1", ["\n```", "\n\n正文"]),
        ("前文\n\n```\n\n", ["```", "\n\n正文"]),
        ("前文\n\n```\n\n", ["```"]),
        ("前文\n\n```\n\nabc", ["\n\nx", "\n```\n\n下文"]),
        ("前文\n\n```py", ["\n\n\nx=1\n```", "\n\n最后"]),
        ("前文\n\n```py", ["\n\n```", "\n\n最后"]),
        ("```\n\nabc", ["\n```", "\n\n正文"]),
        ("前文\n\n~~~sh", ["\n\nabc\n~~~\n\n正文"]),
        ("既有\n\n$$\ny=2\n\nx", ["+ 1\n$$\n\n结束"]),
        ("前文\n\n\\[\ny=2\n\nx", ["+ 1\n\\]\n\n结束"]),
        ("前文\n\n\\begin{align}\ny=2\n\nx", ["+ 1\n\\end{align}\n\n结束"]),
        ("前文\n\n\\begin{equation}\ny=\\sin\n\nx", ["+ 1\n\\end{equation}\n\n结束"]),
        ("既有\n\n$$\n\nx", ["+ 1\n$$\n\n结束"]),
        ("前文\n\n\\[\n\nx", ["+ 1\n\\]\n\n结束"]),
        ("前文\n\n\\begin{align}\n\nx", ["+ 1\n\\end{align}\n\n结束"]),
    ])


@check("长文切换主题后续写仍保留阅读位置，复杂结构只在开始时恢复一次上下文")
def _():
    from unittest.mock import patch

    tm = ThemeManager.instance()
    prefix = "段落内容。\n\n" * 80
    for end, more, resets in (
        ("正文", [], 0),
        ("**小节**", [], 0),
        ("### 标题", ["\n\n开始"], 1),
        ("- 甲\n- 乙", ["\n\n开始"], 1),
        ("```py\nx=1", ["\nprint(x)", "\n```\n\n完成"], 1),
    ):
        source = prefix + end
        chunks = more + [f" 第 {i} 个 **分片**" for i in range(36)]
        view = MarkdownView(source, variant="plain")
        ref = MarkdownView(source + "".join(chunks), variant="plain")
        try:
            view.resize(750, 260)
            view.show()
            tm.set_mode("dark")
            pump(30)
            bar = view.verticalScrollBar()
            bar.setValue(bar.maximum() // 3)
            before = bar.value()
            assert_true(0 < before < bar.maximum(), end)
            with (patch.object(view, "_render_full", wraps=view._render_full) as full,
                  patch.object(view, "_reset_document", wraps=view._reset_document) as reset):
                for chunk in chunks:
                    view.append_markdown(chunk)
                pump(30)
                assert_eq(full.call_count, 0, end)
                assert_eq(reset.call_count, resets, end)
            assert_eq(bar.value(), before, end)
            assert_eq(view.markdown(), ref.markdown(), end)
            assert_eq(view.toPlainText(), ref.toPlainText(), end)
            assert_eq(view.document().blockCount(), ref.document().blockCount(), end)
        finally:
            view.close()
            view.deleteLater()
            ref.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            tm.set_mode("light")
            pump(30)


@check("跨行数学命令不与后续变量粘连，代码块保留原文")
def _():
    from InstructionX_UIKit.components.markdown_view import _extract_math

    for start, end in (("$$", "$$"), (r"\[", r"\]"),
                       (r"\begin{equation}", r"\end{equation}"),
                       (r"\begin{align*}", r"\end{align*}")):
        code = start + "\ny=\\sin\n\nx + 1\n" + end
        latex, display = _extract_math(code, "tmp{}")[1][0]
        assert_true(display, start)
        assert_eq(latex.split(), [r"y=\sin", "x", "+", "1"], start)
        fenced = "```\n" + code + "\n```"
        assert_eq(_extract_math(fenced, "tmp{}"), (fenced, [], []), start)


@check("逐字符到达的行内闭合符不会被误当成下一行的块标记")
def _():
    samples = (
        "正文 `print(1)`",
        "正文`x`更多",
        "正文``x `y` z``",
        "正文 ~~删除~~",
        "正文 $E=mc^2$",
        "正文 $x$，完成",
        "先有正文\n下一行有`代码`",
        "正文\n```py\nx=1\n```\n\n新段",
        "正文\n\n```py\na\n\nb\n```\n\n新段",
        "正文\n\n~~~\n\na\n~~~\n\n新段",
        "正文\n\n$$\nx=1\n\n+y\n$$\n\n正文",
        "正文\n\n|列一|列二|\n|---|---|\n|甲|乙|",
        "正文\n\n- 甲\n- 乙",
        "正文\n\n> 引用\n\n最后",
    )
    for source in samples:
        reference = MarkdownView(source, variant="plain")
        try:
            # 模拟任意时点从既有回答切换为逐字符追加，含独立成片的闭合标记。
            for index in range(len(source) + 1):
                view = MarkdownView(source[:index], variant="plain")
                try:
                    for char in source[index:]:
                        view.append_markdown(char)
                    msg = f"前缀长度 {index}，正文 {source!r}"
                    assert_eq(view.markdown(), source, msg)
                    assert_eq(view.toPlainText(), reference.toPlainText(), msg)
                    assert_eq(view.document().blockCount(), reference.document().blockCount(), msg)
                finally:
                    view.deleteLater()
        finally:
            reference.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    check_stream_images([(source[:2], list(source[2:])) for source in samples])


@check("逐字追加时引用、分隔线、公式和表格保留间距、缩进与首块格式")
def _():
    blocks = (
        "# 标题",
        "## 标题",
        "### 标题",
        "中文\n---",
        "中文\n===",
        "**强调**",
        "~~删除线~~",
        "`行内`",
        "[链接](https://example.org)",
        "___",
        "---",
        "***",
        "> 引用",
        "> 引用\n> 多行",
        "> 引用\n> **多行**",
        "|甲|乙|\n|-|-|\n|丙|丁|",
        "- 项目1\n- 项目2",
        "1. 项目\n2. 另一项",
        "- [ ] 清单",
        "$$x=1$$",
        "\\[x=1\\]",
        "内容 $$x=1$$ 完毕",
        "> $$x=1$$",
        "```py\n1\n```",
    )
    cases = [(head, list(block + "\n\n最后")) for head in ("", "正文\n\n") for block in blocks]
    cases.extend([
        ("正文", ["\n\n---", "\n\n---", "\n\n最后"]),
        ("正文", ["\n\n> 引用\n\n第二段\n\n> 下一段\n\n最后"]),
        ("正文", ["\n\n> 引用\n> \n> 分段", "\n\n最后"]),
    ])
    check_stream_images(cases)


@check("跨空行的松散列表不合并文字，保留多级编号与独立段落")
def _():
    samples = (
        "- 甲\n\n* 乙",
        "- 甲\n\n+ 乙",
        "* 甲\n\n- 乙",
        "- 甲\n\n1. 乙",
        "1. 甲\n\n3. 乙",
        "1. 甲\n\n1) 乙",
        "1. 甲\n\n1. 乙",
        "3. 甲\n\n4. 乙",
        "- 甲\n\n- 乙\n- 丙",
        "- 甲\n\n- 乙\n\n正文",
        "- 甲\n\n- 乙\n\n# 标题",
        "- 甲\n\n- 乙\n\n1. 光",
        "- 甲\n\n---",
        "- 甲\n\n```py\nprint(1)\n```",
        "- 甲\n\n|列|另|\n|---|---|\n|甲|一|",
        "- 甲\n\n- [ ] 乙",
        "- [ ] 甲\n\n- [x] 乙",
        "- 甲\n  - 子\n\n- 乙",
        "- 甲\n  - 子\n\n  - 次",
        "1. 甲\n\n    2. 列",
        "1. 甲\n\n|列|\n|-|\n|甲|",
        "- 第一\n\n- 第二\n\n- 第三",
        "列项\n- 甲\n\n- 乙",
        "- 甲\n\n- 乙\n\n普通段落\n\n- 另起",
        "- 甲\n\n\n- 乙",
        "- 甲\n\n123 普通数字\n\n后续",
        "- 甲\n\n# 小节\n\n- 乙",
        "- 甲\n\n第一段\n\n# 标题",
        "- 甲\n\n---\n\n- 乙",
        "- 甲\n\n***\n\n- 乙",
        "- 甲\n\n- - -\n\n- 乙",
        "- 甲\n\n```py\nx=1\n```\n\n- 乙",
        "- 甲\n\n> 备注\n\n- 乙",
        "1. 甲\n\n1. 乙\n\n1. 丙",
        "3. 甲\n\n1. 乙\n\n3. 丙",
        "3. 甲\n\n4. 乙\n\n```py\nx=1\n```",
        "1. 甲\n\n2. 乙\n\n3. 丙\n\n其他",
        "正文\n\n- 甲\n  - 子\n\n  - 次\n\n- 乙",
        "前文\n\n- 甲\n\n    说明\n\n- 乙",
        "前文\n\n- 甲\n\n  说明\n\n- 乙",
        "- 甲\n\n页 1",
        "---\n\n- 甲\n\n- 乙",
        "***\n\n- 甲",
        "- 甲\n\n**重点**\n\n最后",
        "### 标头\n- 甲\n\n- 乙",
        "- [x] 选中\n\n- [ ] 未选中",
        "- 甲\n\n2",
        "1. 甲\n\n2. ",
        "- 甲\n\n-",
        "- 甲\n\n- 第二\n\n\n",
        "1. 甲\n\n    第二行\n\n1. 乙",
        "5. 甲\n\n   续行\n\n6. 乙",
        "正文\n- 甲\n\n  第二行\n\n- 乙",
        "- 甲\n\n  第二行\n\n- 乙",
        "1. 甲\n\n2. 乙\n\n3. 丙\n\n4. 丁",
        "- 甲\n\n- 乙\n\n- 丙\n\n段落\n\n- 新",
        "- 甲\n\n一句\n\n- 乙",
        "- 甲\n\n1\n\n- 乙",
    )
    cases = []
    for text in samples:
        cases.append(("", list(text)))
        cases.append(("正文\n\n", [text]))
        cases.append(("", text.splitlines(keepends=True)))
        head, more = text.split("\n", 1)
        cases.append(("正文\n\n" + head, list("\n" + more)))
    check_stream_images(cases)


@check("独立加粗片段与跨行、邻接标点、部分代码和未闭合标记遵循一致的解析规则")
def _():
    check_stream_images([
        ("# ", ["**标题**"]),
        ("#", [" **标题**"]),
        ("# 标题", [" **后续**"]),
        ("-", [" **条目**"]),
        ("1.", [" **数字**"]),
        ("", ["#", " **标题**"]),
        ("- 清单", [" **条目**"]),
        ("**正文**", [" 追加 额外", " **中文**"]),
        ("**正文**", [" **追加** **更多**", " **补充**"]),
        ("**正文**", [" **未终止", " **追加**", "结束**"]),
        ("**正文**", [" 未闭合`", " **加粗**", "`"]),
        ("**正文**", [" [链接", " **移动**", "](https://example.org)"]),
        ("**正文**", ["\n\n文字", " **粗体**"]),
        ("**正文**", ["\n\n*下段", " **粗体**", "*"]),
        ("**正文**", ["\n\n- 甲", " **列表**"]),
        ("**正文**", ["\n\n1.", " **列表**"]),
        ("标题\n\n*", [" **列表**"]),
        ("**前面**", [" **this**new**more**", " **后面**"]),
        ("**测试**", [" ****", " **粗体**"]),
        ("**测试**", [" **中文 **", " **粗体**"]),
        ("**测试**", [" \n", " **粗体**"]),
        ("**正文**", [" ", " **粗体**"]),
        ("**正文**", ["。**加粗** ", " **接着**"]),
        ("**正文**", [" **一个****两个**"]),
        ("**正文**", [" **一个** **另一个**"]),
        ("**正文**", [" **x **a** b**"]),
        ("**正文**", [" **a**b**c**d"]),
        ("**正文**", [" **a**: **b**"]),
        ("**正文**", [" **(a)**, **(b)**"]),
        ("标题\n\n正文", [" **项**", "普通", " **附**"]),
        ("正文\n\n1.", [" **项**"]),
        ("**正文**", [" ****", " **粗体**", "结束"]),
        ("**正文**", [" **空格**word**,**"]),
        ("**正文**", [" **：**末尾"]),
        ("**正文**", [" **a**-**b**"]),
        ("**正文**", [" **a**\nb**c**"]),
        ("**正文**", [" **a\nb**"]),
        ("**正文**", [" **测试**，**下一**"]),
        ("**正文**", [" **!**", " **后面**"]),
        ("**正文**", [" **中文****中文**", " **最后**"]),
    ])


@check("连续追加 512 个加粗分片时旧正文只检查一次，混合语法时废弃前次判定")
def _():
    from unittest.mock import patch
    from InstructionX_UIKit.components import markdown_view

    start = "新一轮实时 Markdown 负载"
    chunks = [f" 第 {index} 个 **Markdown 分片**" for index in range(512)]
    text = start + "".join(chunks)
    original = markdown_view._safe_strong_fragment
    lengths = []

    def check_fragment(source):
        lengths.append(len(source))
        return original(source)

    view = MarkdownView(start, variant="plain")
    reference = MarkdownView(text, variant="plain")
    try:
        with patch.object(markdown_view, "_safe_strong_fragment", check_fragment):
            for piece in chunks:
                view.append_markdown(piece)
        assert_true(sum(lengths) <= len(text), f"共扫描 {sum(lengths)} 字符，最终正文 {len(text)}")
        assert_eq(view.markdown(), text)
        assert_eq(view.toPlainText(), reference.toPlainText())
        for item in (view, reference):
            item.resize(590, 205)
            item.show()
            item.verticalScrollBar().setValue(item.verticalScrollBar().maximum())
        app.processEvents()
        assert_true(view.grab().toImage() == reference.grab().toImage(), "长段尾部像素不一致")
    finally:
        for item in (view, reference):
            item.close()
            item.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    check_stream_images([
        ("已确认", [" **第一段**", " `未闭合", " **代码内**", "`", " **代码外**"]),
        ("**正文**", [" **继续**", "\n\n- 清单", " **项内**", "\n- 下一项"]),
        ("开头", [" **确认**", "\n\n```py", "\n1\n```", "\n\n正文", " **继续**"]),
        ("起始", [" **第一批**", " 常规文字", " **下一批**", " **再次**"]),
    ])


@check("独立脚本退出前等待公式进程停止")
def _():
    hub = MathRenderHub._instance
    assert_true(hub is not None, "闭合公式应当使用公式服务")
    hub.shutdown(10)
    assert_true(hub._worker.state() == QProcess.NotRunning, "公式进程在测试结束后仍存活")


print("\n==== test_fix_mdstream ====")

if _FAILURES:
    print(f"\n失败 {len(_FAILURES)} 项: {_FAILURES}")
    sys.exit(1)
print("\n全部通过")
sys.exit(0)
