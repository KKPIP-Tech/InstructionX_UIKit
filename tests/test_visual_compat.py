# -*- coding: utf-8 -*-
"""逐页比较收窄 QSS 前后及恢复后的 RGBA，避免原生页面控件跨页堆积。"""

import argparse
import gc
import json
import os
import sys
import time
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit import theme as theme_module
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.components import BallastFlowDiagram
from InstructionX_UIKit.layouts.chat_conversation import ChatConversation
from InstructionX_UIKit.theme import ThemeManager, build_qss
from demo.main_window import MainWindow
from tests.perf.qt_window_check import gui_thread_gc, wait_for_scene, wait_for_worker
from tests._sample_roots import demo_sample_roots
from tests._page_checks import current_page, finish_page_process, page_keys, page_shard

app = QApplication.instance() or QApplication(sys.argv)
_RULE = 'QWidget[role="code"] QLabel { background-color: transparent; }'


def pump(ms):
    deadline = time.monotonic() + ms / 1000
    # 即使选择零等待，也须先处理页面首次布局排队的滚动条显隐。
    app.processEvents()
    while time.monotonic() < deadline:
        time.sleep(0.004)
        app.processEvents()


def _rgba(window, key):
    if key == "chat_conversation":
        _settle_chat(window)
    current_page(window, key)
    image = window.grab().toImage().convertToFormat(QImage.Format_RGBA8888)
    if image.isNull() or image.width() < 4 or image.height() < 4:
        raise AssertionError(f"{key} 抓取画面为空或尺寸异常")
    return image


def _settle_code(window):
    """代码区按实际折行高度延迟更新，必须等父布局消费尺寸变更再取第一帧。"""
    from demo.manual.code import CodeSample

    samples = [s for s in window.findChildren(CodeSample) if s.isVisible()]
    if not samples:
        return

    def ready():
        app.sendPostedEvents(None, QEvent.LayoutRequest)
        return all(not s.text._defer.isActive() and s.height() == s.sizeHint().height() for s in samples)

    wait_for_worker(ready, "代码示例及外层布局完成测量")
    app.sendPostedEvents(None, QEvent.LayoutRequest)


def _settle_elements(window):
    """等待本地 DICOM 加载或空态落定，再让树视图完成行布局与滚动条更新。"""
    from PySide6.QtWidgets import QTreeView
    from InstructionX_UIKit.medical import DicomElementView

    view = window.findChild(DicomElementView)
    assert view is not None and view.isVisible()
    example = view.parentWidget()
    wait_for_worker(lambda: not example.pending_example and example.task is None,
                    "DICOM 元素页示例读取结束", timeout_ms=35000)
    tree = view.findChild(QTreeView)
    assert tree is not None and tree.isVisible()
    # 模型重置与滚动条显隐分属不同事件轮次。首次抓图前完成 Qt 排队的布局。
    tree.doItemsLayout()
    app.sendPostedEvents(None, QEvent.LayoutRequest)
    app.processEvents()
    bar = tree.verticalScrollBar()
    wait_for_scene(lambda: bar.isVisible() == (bar.maximum() > bar.minimum()),
                   "DICOM 元素树滚动条就位")


def _settle_charts(window):
    """让响应式分栏和高清恢复先完成，三次换样式均比较同一个动画末帧。"""
    app.processEvents()
    charts = window.findChildren(ChartWidget)
    assert any(chart.isVisible() for chart in charts), "图表页没有可见图表"
    wait_for_scene(lambda: all(not chart._resize_preview.active for chart in charts),
                   "图表页缩放预览结束")
    for chart in charts:
        chart.anim.stop()
        chart.anim.set_progress(1.0)
    app.sendPostedEvents(None, QEvent.LayoutRequest)
    assert all(chart.anim.t == 1.0 and not chart.anim.is_running() for chart in charts)


def _settle_chat(window):
    """公式和图表替换占位图后还会改变上方气泡高度，等布局和滚动跟随都完成。"""
    chat = window.findChild(ChatConversation)
    assert chat is not None and chat.isVisible() and chat._bubbles
    views = [bubble.view for bubble in chat._bubbles]
    bar = chat._scroll.verticalScrollBar()

    def ready():
        for view in views:
            if view._pending_math:
                assert not any(view._math_hub.is_failed(k) for k in view._pending_math), "对话公式渲染失败"
                return False
            if view._pending_diagrams or view._overlay_sync_pending:
                return False
            # 命中缓存的图表也会在视口变宽后延迟重排，重排完成前滚动条可能已在旧底部。
            if view._fit_timer.isActive():
                return False
        return not chat._follow_pending and bar.value() == bar.maximum()

    wait_for_worker(ready, "对话公式、图表和末条消息就位", timeout_ms=35000)
    # 资源回调与布局请求可能分属相邻事件轮次，不能只检查初始滚动范围。
    app.sendPostedEvents(None, QEvent.LayoutRequest)
    app.processEvents()
    wait_for_scene(ready, "对话布局完成后滚动条停在底部")


def _close(window):
    window.close()
    window.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


@demo_sample_roots()
@gui_thread_gc()
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--settle", type=int, default=300)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--pages", nargs="*")
    selection.add_argument("--shard", nargs=2, type=int, metavar=("INDEX", "COUNT"),
                           help="按导航顺序交错选页，编号从 1 开始，只接受单主题")
    parser.add_argument("--modes", nargs="+", choices=["light", "dark"],
                        default=["light", "dark"])
    args = parser.parse_args()
    if len(args.modes) != len(set(args.modes)) or args.settle < 0:
        parser.error("主题不可重复，等待时间不能为负")
    if args.shard and len(args.modes) != 1:
        parser.error("分组执行时每次只能选择一个主题")
    tm = ThemeManager.instance()
    tm.set_mode("light")
    tm.apply(app)
    candidate = build_qss(tm.tokens)
    if _RULE in candidate:
        raise AssertionError("重复的代码容器 QLabel 透明背景规则仍未移除")
    legacy = candidate.replace("/* 顶部条：", _RULE + "\n/* 顶部条：", 1)
    if legacy == candidate:
        raise AssertionError("无法建立删除规则前的 QSS 对照")

    navigation = MainWindow()
    try:
        catalog = page_keys(navigation.nav_leaves(), args.pages)
        keys = page_shard(catalog, *args.shard) if args.shard else catalog
    finally:
        _close(navigation)

    compared = []
    mismatches = []
    output = ROOT / "tests" / "shots" / "visual_compat"
    output.mkdir(parents=True, exist_ok=True)
    window = None
    try:
        for mode in args.modes:
            tm.set_mode(mode)
            candidate = build_qss(tm.tokens)
            legacy = candidate.replace("/* 顶部条：", _RULE + "\n/* 顶部条：", 1)
            for key in keys:
                window = MainWindow()
                window.resize(1280, 800)
                window.show()
                window.navigate(key)
                if key == "chat_conversation":
                    # 格式示例现由用户按需插入。保留公式、图表与长会话的像素对照。
                    chat = window.findChild(ChatConversation)
                    for action in chat.examples.menu().actions()[:-2]:
                        action.trigger()
                    assert len(chat.messages()) == 12
                pump(args.settle)
                if key == "medical_elements":
                    _settle_elements(window)
                # 每个带代码示例的手册页都可能在折行后改变外层滚动范围。
                _settle_code(window)
                if key in ("charts", "dashboard_grid"):
                    _settle_charts(window)
                if key == "ballast_flow_diagram":
                    # 三次抓图必须在相同动画相位。保留管段与实测方向箭头的全部像素。
                    diagram = window.findChild(BallastFlowDiagram)
                    assert diagram is not None and diagram._pulse.isActive()
                    diagram._clock = lambda: 1.
                if tm.mode != mode:
                    raise AssertionError(f"{key} 主题未切换至 {mode}")
                after = _rgba(window, key)
                theme_module.build_qss = lambda _tokens: legacy
                try:
                    tm.apply(app)
                finally:
                    theme_module.build_qss = build_qss
                before = _rgba(window, key)
                tm.apply(app)
                restored = _rgba(window, key)
                if after.size() != before.size() or after != before:
                    before.save(str(output / f"{mode}_{key}_before.png"))
                    after.save(str(output / f"{mode}_{key}_after.png"))
                    mismatches.append(f"{mode}/{key}")
                if after != restored:
                    restored.save(str(output / f"{mode}_{key}_restored.png"))
                    after.save(str(output / f"{mode}_{key}_before_restore.png"))
                    mismatches.append(f"恢复/{mode}/{key}")
                compared.append({"mode": mode, "page": key})
                _close(window)
                window = None
                if key.startswith("medical_") or len(compared) % 16 == 0:
                    # 医疗页会连续启动读取任务，其余页面分批释放已销毁窗口的循环引用。
                    gc.collect()
                if len(compared) % 20 == 0:
                    print(f"  已逐像素比较 {len(compared)} 个页面状态", flush=True)
    finally:
        if window is not None:
            _close(window)
        from InstructionX_UIKit.components.math_render import MathRenderHub
        from InstructionX_UIKit.mermaid import MermaidRenderHub
        MathRenderHub.instance().shutdown(10)
        hub = MermaidRenderHub.instance()
        hub.shutdown()
        if getattr(hub, "_page", None) is not None:
            hub._page.deleteLater()
            hub._page = None
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        tm.set_mode("light")
        app.processEvents()
    report = {
        "comparison": "逐页独立控件树上删除一条冗余 QSS 前后及恢复后，非原始基线替代",
        "settle_ms": args.settle,
        "count": len(compared),
        "mismatches": mismatches,
        "pages": compared,
    }
    # 测试墙的分组结果互不覆盖，直接运行的报告名保持不变。
    filename = f"result_{args.modes[0]}.json" if len(args.modes) == 1 else "result.json"
    if args.shard:
        index, count = args.shard
        filename = f"result_{args.modes[0]}_{index}of{count}.json"
    (output / filename).write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    expected = {(key, mode) for key in keys for mode in args.modes}
    actual = {(row["page"], row["mode"]) for row in compared}
    if len(compared) != len(expected) or actual != expected:
        raise AssertionError(f"页面状态缺失、重复或错误，缺少 {expected - actual}，额外 {actual - expected}")
    if mismatches:
        raise AssertionError(f"QSS 对照存在像素差异: {mismatches}")
    if args.shard:
        evidence = dict(catalog=catalog, pages=compared, settle_ms=args.settle)
        print("[逐页对照] " + json.dumps(evidence, ensure_ascii=False), flush=True)
    print(f"  [通过] {len(compared)} 个页面状态的最终 RGBA 像素零差异", flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc()
        raise SystemExit(1)
    finally:
        finish_page_process(app)
