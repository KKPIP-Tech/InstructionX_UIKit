# -*- coding: utf-8 -*-
"""图形视口与文档编辑器，只使用组件的公开接口。"""


def charts():
    """用 ChartWidget 将坐标轴、系列和交互组合在同一张图中。

    在左侧选择「折线图」，在图下把「标记」设为「仅首尾」，或切换到「全部测点」调整形状。点「特性」可以直接搜索 showSymbol。切换到「脚本」可复制带有当前设置的程序。

    set_option() 建立完整配置。更新时 series 列表整体替换，单系列可用 update_series() 或 set_stream_data()。多条曲线需要同时换数时，用 frameGroup 分组后调用 submit_frame()。通过 data_channel() 持续采集时，可调用通道的 set_paused(True) 定格画面，再用 set_paused(False) 追到最新。
    """
    from InstructionX_UIKit.charts import ChartWidget

    chart = ChartWidget()
    chart.set_option({
        "tooltip": {"trigger": "axis"},
        "xAxis": {"type": "category", "data": ["周一", "周二", "周三", "周四", "周五"]},
        "yAxis": {"type": "value"},
        "series": [{"type": "line", "name": "完成数", "data": [3, 7, 5, 8, 11]}],
    })
    chart.resize(620, 360)
    return chart


def line_primitive():
    """直接把一维数据绘制为折线，并指定可见范围。

    查看折线变化，调整 update_data() 的起点与数值，检查其余部分是否保持原样。

    传入原始下标，set_visible_range() 的右端不包含在范围内。update_data() 等长替换，数据长度改变时用 set_data()。
    """
    from InstructionX_UIKit.charts.line_primitive import LinePrimitiveView

    line = LinePrimitiveView(stroke_width=2)
    values = [2, 6, 3, 9, 4, 6, 7, 4]
    line.set_data(values)
    line.set_visible_range(0, len(values))
    line.update_data(3, [8, 5])
    line.resize(520, 260)
    return line


def blueprint():
    """将可编辑的节点图和显示它的画布分开维护。

    拖动两个节点，观察连线随引脚移动。使用滚轮缩放，再框选节点。

    先为节点定义输入与输出，再将节点加入图并用 ID 连接。add_edge() 会校验方向和类型，失败时返回 None。
    """
    from PySide6.QtCore import QPointF
    from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph, BlueprintNode

    graph = BlueprintGraph()
    source = BlueprintNode("input", "输入")
    source.add_output("out", "结果")
    source.pos = QPointF(40, 84)
    target = BlueprintNode("output", "输出")
    target.add_input("in", "内容")
    target.pos = QPointF(330, 136)
    graph.add_node(source)
    graph.add_node(target)
    graph.add_edge(source.id, "out", target.id, "in")
    canvas = BlueprintCanvas(graph)
    canvas.resize(620, 340)
    return canvas


def spatial_view():
    """用 SpatialView 浏览三维点云、SLAM 轨迹和数字孪生，当前处于实验性阶段。

    下载公开数据后重新读取，拖动中键旋转，滚轮定点缩放，切到测距后点击两个可见点。

    通过 CloudBlock.from_xyz 传入米制坐标，set_scene 替换整幅地图。跟随部件时先调用 set_follow_target，再用 set_camera 切到跟随视角。分层索引可用 PagingPolicy 的 prefetch_bytes 预取粗层。切换图层后等 diagnostics()["pages"] 中的 plan_pending 变为 False 再读取可见数量。同次更新含地图与位姿时可用 inbox.publish(frame, delta=change) 一起入队。未传数据时显示空态，示例代码不访问网络。
    """
    from InstructionX_UIKit.components import SpatialView
    from InstructionX_UIKit.spatial import CloudBlock, SpatialScene

    view = SpatialView()
    view.resize(800, 500)
    view.set_config(point_size=2, color_mode="height", read_only=True)
    view.set_texts({"empty": "等待应用提供点云"})
    # 将宿主读取的 N×3 数组传给此函数。
    def load_points(xyz):
        block = CloudBlock.from_xyz("map", xyz, revision=1)
        view.set_scene(SpatialScene(revision=1, clouds=(block,)))
        view.fit_scene()

    view.selection_changed.connect(print)
    return view


def code_editor():
    """为源代码提供语法高亮、行号、查找和编辑能力。

    修改函数里的内容，选中符号后使用编辑器的查找入口，再撤销更改。

    用 set_language() 选择语言，set_text() 载入文本。大文件可使用 set_text_async() 并监听 load_finished。
    """
    from InstructionX_UIKit.code_editor import CodeEditor

    editor = CodeEditor()
    editor.set_language("python")
    editor.set_text('def greet(name):\n    return f"你好，{name}"\n\nprint(greet("林岚"))\n')
    editor.resize(640, 380)
    return editor


def json_editor():
    """编辑结构化 JSON 数据，并即时检查语法。

    删除一个双引号，再把它补回，观察校验反馈。

    传 Python 对象用 set_json()，需要保留原始输入用 set_text()。确认 validate() 通过后再读取 json_value()。
    """
    from InstructionX_UIKit.code_editor import JsonEditor

    editor = JsonEditor({"title": "概览", "items": [1, 2, 3]}, indent=2)
    editor.resize(560, 320)
    return editor


def markdown_editor():
    """把 Markdown 源码和实时预览放在同一个编辑器内。

    在左侧追加一个列表项或修改标题，查看右侧排版更新。

    用 set_mode() 在编辑、预览和分栏之间切换。要保存原始文本时读取 markdown()，不要从查看器反推源码。
    """
    from InstructionX_UIKit.code_editor import MarkdownEditor

    editor = MarkdownEditor("# 交付说明\n\n- 准备材料\n- 复核版本", mode="split")
    editor.resize(720, 400)
    return editor


def diff_editor():
    """按差异块比较一份文档的前后版本。

    改变示例窗口宽度，比较并排和行内两种模式下的增删标记。

    set_documents() 先接收原文再接收新文本。使用 next_hunk() 与 prev_hunk() 定位差异，new_text() 读取新版本。
    """
    from InstructionX_UIKit.code_editor import DiffEditor

    diff = DiffEditor()
    diff.set_documents("count = 2\n", "count = 3\nprint(count)\n", language="python")
    diff.set_view_mode("auto")
    diff.resize(900, 360)
    return diff
