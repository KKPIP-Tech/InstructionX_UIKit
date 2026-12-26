# -*- coding: utf-8 -*-
"""逐项核对公开的 UIKit 声明、继承信号和手册索引。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from collections import Counter
from dataclasses import fields, is_dataclass
import ast
import inspect

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QApplication

import InstructionX_UIKit as kit
from InstructionX_UIKit import anim, blueprint, charts, code_editor, components, layouts, spatial
from demo.manual.catalog import topics
from demo.manual.reference import import_line, reference, targets


def instance_fields(cls):
    tree = ast.parse(inspect.getsource(cls))
    return {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
            and isinstance(n.ctx, ast.Store) and isinstance(n.value, ast.Name)
            and n.value.id == "self" and not n.attr.startswith("_")}


def main():
    counts = Counter()
    for key in topics():
        refs = reference(key)
        if key == "basic_widgets":
            continue
        assert refs, key
        classes = {cls.__name__: cls for cls in targets(key)}
        assert len({item.anchor for item in refs}) == len(refs)
        for item in refs:
            counts[item.kind] += 1
            assert item.summary and "SPEC" not in item.summary, item
            assert item.summary.count("（") == item.summary.count("）"), item.summary
            assert item.signature.startswith(item.name), item.signature
            assert " at 0x" not in item.signature and "(self," not in item.signature
            cls = classes[item.owner]
            if item.kind == "数据字段":
                assert is_dataclass(cls) and ": " in item.signature
                assert item.name in inspect.signature(cls).parameters
                continue
            if item.kind == "实例属性":
                assert item.name in instance_fields(cls) and ": " in item.signature
                continue
            raw = cls if item.name == item.owner else getattr(cls, item.name)
            if item.kind == "枚举":
                assert raw is blueprint.PinDirection
                assert all(f"PinDirection.{entry.name}" in item.signature for entry in raw)
            elif isinstance(raw, Signal):
                assert item.kind.endswith("信号")
            elif item.kind == "属性":
                assert isinstance(raw, property)
            elif not item.kind.startswith("Qt"):
                for parameter in inspect.signature(raw).parameters:
                    if parameter not in ("self", "cls"):
                        assert parameter in item.signature, item
        for cls in classes.values():
            scope = {}
            source = import_line(key, cls.__name__)
            assert source.startswith("from InstructionX_UIKit")
            exec(source, scope)
            assert scope[cls.__name__] is cls, (key, source)
            entries = {item.name for item in refs if item.owner == cls.__name__}
            if is_dataclass(cls):
                expected = {f.name for f in fields(cls) if f.init and not f.name.startswith("_")}
                found = {m.name for m in refs if m.kind == "数据字段" and m.owner == cls.__name__}
                assert expected == found, (cls.__name__, expected ^ found)
            for name, attr in vars(cls).items():
                if not name.startswith("_") and (
                    isinstance(attr, (property, Signal, staticmethod, classmethod))
                    or (inspect.isfunction(attr) and "_" in name)
                ):
                    assert name in entries, (key, name)
    documented = {cls for key in topics() for cls in targets(key)}
    for module in (kit, components, layouts, blueprint, charts, code_editor, anim, spatial):
        for name in getattr(module, "__all__", vars(module)):
            target = getattr(module, name)
            if not name.startswith("_") and (inspect.isclass(target) or inspect.isfunction(target)):
                assert target in documented, (module.__name__, name)
    assert counts["数据字段"] >= 254
    assert counts["实例属性"] >= 37
    assert QApplication.instance() is None
    assert counts["信号"] >= 140 and counts["方法"] >= 960
    for key, names in {
        "button": {"clicked", "set_loading", "set_variant"},
        "top_nav_bar": {"menu_buttons", "user_button", "search_field"},
        "chat_conversation": {"input_edit", "send_button"},
        "attachment_composer": {"set_tool_widget", "submitted", "ComposerDraft"},
        "dot_flow": {"set_progress", "set_presentation", "advance"},
        "charts": {"set_stream_data", "set_option", "register_series", "ChartOptionModel", "paint"},
        "blueprint": {"selection_settled", "add_edge", "add_input", "ExecutionController", "NodeRegistry"},
        "trace_waterfall": {"append_spans", "reveal_span", "detail_closed"},
        "spatial_view": {"set_camera", "source_state_changed", "activate_session", "submit_gaussian_blocks",
                         "BlockRequest", "pose_requested", "scene_index", "SpatialFrame", "synchronized",
                         "min_transmittance", "scan_stamp_ns", "source_id", "Sensor", "upright"},
        "task_panel": {"task_changed", "upsert_task"},
        "code_editor": {"set_text_async", "load_cancelled", "register_language_provider"},
    }.items():
        assert names <= {member.name for member in reference(key)}, key
    for key, name, terms in (
        ("attachment_composer", "set_tool_widget", ("bind=False", "deleteLater", "model")),
        ("dot_flow", "set_progress", ("elapsed", "advance", "RuntimeError")),
        ("button", "set_variant", ("dashed", "link", "primary")),
        ("charts", "set_stream_data", ("series", "False")),
        ("blueprint", "add_edge", ("multi", "自连")),
        ("trace_waterfall", "append_spans", ("follow", "标尺")),
    ):
        entry = next(item for item in reference(key) if item.name == name)
        assert all(term in entry.detail for term in terms), entry
        assert "**" not in entry.summary
    print(f"[通过] {sum(counts.values())} 条声明及说明，未创建 QApplication 或示例窗口")


if __name__ == "__main__":
    main()
