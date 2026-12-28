# -*- coding: utf-8 -*-
"""可直接调用的示例。复制时从同一函数提取代码，不在界面执行任意文本。"""

from ast import parse
from dataclasses import dataclass
from functools import lru_cache
from inspect import getdoc, getmembers, getsource, isfunction
from textwrap import dedent
from types import ModuleType
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from . import basics, data, desktop, display, editors, feedback, inputs, layouts, instruments, media, medical


def _frame(content):
    """给独立的小控件加一扇可调整大小的演示窗口。"""
    window = QWidget()
    layout = QVBoxLayout(window)
    layout.addStretch()
    if content.maximumWidth() < 440:
        layout.addWidget(content, 0, Qt.AlignHCenter)
    else:
        layout.addWidget(content)
    layout.addStretch()
    window.resize(440, max(220, content.sizeHint().height() + 48))
    return window


@dataclass(frozen=True)
class Lesson:
    """一个页面的示例函数和面向开发者的操作提示。"""

    build: Callable[[], QWidget]
    summary: str
    action: str
    note: str

    @property
    def framed(self) -> bool:
        if self.build.__name__ in {"floating_panel", "command_palette"}:
            return True
        return self.build.__module__.endswith((".inputs", ".display", ".feedback", ".basics")) and (
            self.build.__name__ not in {
                "anchor", "basic_widgets", "carousel", "drawer", "markdown_view", "message",
                "notification", "skeleton", "steps", "tabs", "tour",
            }
        )

    def window(self, **options) -> QWidget:
        example = self.build(**options)
        if self.build.__module__.endswith((".examples.instruments", ".instruments.overlay_examples")):
            from ...instruments.preview import window
            return window(self.build.__name__, example)
        return _frame(example) if self.framed else example

    def source(self, *, runnable: bool = False, **options) -> str:
        """展示核心逻辑，或在复制完整脚本时补上主题和窗口入口。"""
        source = dedent(getsource(self.build))
        if self.build is media.media_workbench:
            # 独立脚本在工厂后附上工作台类和工程模型，代码片段无需导入 Demo。
            source = source.replace("    from demo.media_workbench import MediaWorkbench\n\n", "")
        if self.build is desktop.showcase_workbench:
            # 可复制脚本在下方附带整个窗口的定义，核心代码与实际构造参数一致。
            source = source.replace("    from demo.workbench.window import ComponentWorkbench\n\n", "")
            source = source.replace("def showcase_workbench(*, english=False):", "def showcase_workbench():")
            source = source.replace("english=english", f"english={bool(options.get('english'))}")
        # 完整脚本附上外部图源及地理样本，不依赖 Demo 的包和资源文件。
        import_provider = "    from demo.instruments.map_provider import BayProvider\n"
        airport_import = "    from demo.instruments.airport_provider import AirportProvider\n"
        height_import = "    from demo.instruments.terrain import bay_heights\n"
        scene_import = "    from demo.instruments.scene_provider import SceneProvider\n"
        include_scene = scene_import in source
        if include_scene:
            source = source.replace(scene_import, "    # 复制完整脚本时附上示意视景服务和高程。\n")
        include_heights = height_import in source
        if include_heights:
            source = source.replace(height_import, "    # 复制完整脚本时附上旧金山湾高程样本。\n")
        include_airport = airport_import in source
        if include_airport:
            source = source.replace(airport_import, "    # 复制完整脚本时一并附上示意图源。\n")
        include_map = import_provider in source
        if include_map:
            source = source.replace(import_provider, "    # 复制完整脚本时一并附上 BayProvider 和湾区局部轮廓。\n")
        if self.build.__module__ == media.__name__:
            from textwrap import indent
            for helper in (media._media_still, media._fit_coast, media._coastal_project,
                           media._scope_values, media._scope_planes):
                if helper.__name__ + "(" in source:
                    code = indent(getsource(helper), "    ")
                    source = source.replace("    class ", code+"\n\n    class ", 1)
        if self.build is medical.medical_sources:
            from textwrap import indent
            helper = indent(getsource(medical._local_record), "    ")
            source = source.replace("    class Preview(", helper + "\n    class Preview(")
        function = parse(source).body[0]
        lines = source.splitlines(keepends=True)
        doc, first, last = function.body[0], function.body[1], function.body[-1]
        if not runnable:
            # 只展示完整的核心语句，最后的 return 由示例宿主接收。
            return dedent("".join(lines[first.lineno - 1:last.lineno - 1])).rstrip()
        code = "".join(lines[:doc.lineno - 1] + lines[first.lineno - 1:]).rstrip()
        imports = "from PySide6.QtWidgets import QApplication\nfrom InstructionX_UIKit.theme import ThemeManager\n"
        if self.build is media.media_workbench:
            from ... import media_project, media_workbench
            # 同一份宿主源码同时用于示例和复制，外部应用只需 UIKit 与约定依赖。
            helpers = "\n\n".join(getsource(fn) for fn in (media._coastal_project, media._fit_coast, media._media_still))
            project = getsource(media_project).replace("from demo.manual.examples.media import _coastal_project", helpers)
            ui = getsource(media_workbench).replace("from demo.manual.examples.media import _fit_coast, _media_still", "")
            ui = ui.replace("from demo.media_project import _LIGHTHOUSE, _Project, _Shot", "")
            code += "\n\n\n" + project + "\n\n" + ui
        if self.build is desktop.showcase_workbench:
            from ...workbench.standalone import definitions
            headers, components = definitions()
            imports = headers + "\n"
            code += "\n\n\n" + components
        if self.framed:
            imports = (
                "from PySide6.QtCore import Qt\n"
                "from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget\n"
                "from InstructionX_UIKit.theme import ThemeManager\n"
            )
            code += "\n\n\n" + getsource(_frame).rstrip()
        if include_scene:
            from ...instruments.scene_provider import scene_source
            code += "\n\n\n" + scene_source()
        if include_heights:
            from ...instruments.terrain import height_source
            code += "\n\n\n" + height_source()
        if include_map:
            from ...instruments.map_provider import provider_source
            code += "\n\n\n" + provider_source()
        if include_airport:
            from ...instruments.airport_provider import airport_source
            code += "\n\n\n" + airport_source()
        if self.build.__module__ == medical.__name__ and "_wave_sources(" in code:
            code += "\n\n\n" + getsource(medical._wave_sources).rstrip()
        if self.build.__module__ == medical.__name__ and "_local_record(" in code and "def _local_record(" not in code:
            code += "\n\n\n" + getsource(medical._local_record).rstrip()
        if self.build.__module__ == medical.__name__ and "_series_reader" in code:
            code += "\n\n\n" + getsource(medical._series_reader).rstrip()
        if self.build.__module__ == medical.__name__ and "_series_index" in code:
            code += "\n\n\n" + getsource(medical._series_index).rstrip()
        if self.build.__module__ == medical.__name__ and "_dicom_image" in code:
            code += "\n\n\n" + getsource(medical._dicom_image).rstrip()
        if self.build.__module__ == medical.__name__ and "_dicom_volume" in code:
            code += "\n\n\n" + getsource(medical._dicom_volume).rstrip()
        if self.build.__module__ == medical.__name__ and "_scan_only(" in code:
            code += "\n\n\n" + getsource(medical._scan_only).rstrip()
        if self.build.__module__ == medical.__name__ and "_ct_samples" in code:
            for helper in (medical._ct_samples, medical._imsure, medical._ct_archive):
                code += "\n\n\n" + getsource(helper).rstrip()
        if self.build.__module__ == medical.__name__ and "_scan_files" in code:
            code += "\n\n\n" + getsource(medical._scan_files).rstrip()
        if self.build.__module__ == medical.__name__ and "_tanner" in code:
            code += "\n\n\n" + getsource(medical._tanner).rstrip()
        if self.build.__module__ == medical.__name__ and "_denpar_pictures" in code:
            code += "\n\n\n" + getsource(medical._denpar_pictures).rstrip()
        if self.build.__module__ == medical.__name__ and "_denpar_records" in code:
            code += "\n\n\n" + getsource(medical._denpar_records).rstrip()
        if self.build.__module__ == medical.__name__ and "_tooth_masks" in code:
            code += "\n\n\n" + getsource(medical._tooth_masks).rstrip()
        if self.build.__module__ == medical.__name__ and "_denpar_bytes" in code:
            code += "\n\n\n" + getsource(medical._denpar_bytes).rstrip()
        if self.build.__module__ == medical.__name__ and "_denpar" in code:
            code += "\n\n\n" + getsource(medical._denpar).rstrip()
        if self.build.__module__ == medical.__name__ and "_lab_snapshot" in code:
            code += "\n\n\n" + getsource(medical._lab_snapshot).rstrip()
        if self.build.__module__ == medical.__name__ and "_mimic" in code:
            code += "\n\n\n" + getsource(medical._mimic).rstrip()
        if self.build.__module__ == medical.__name__ and "_hospital_rows" in code:
            code += "\n\n\n" + getsource(medical._hospital_rows).rstrip()
        if self.build.__module__ == medical.__name__ and "_openneuro" in code:
            code += "\n\n\n" + getsource(medical._openneuro).rstrip()
        if self.build.__module__ == medical.__name__ and "_paired_slice" in code:
            code += "\n\n\n" + getsource(medical._paired_slice).rstrip()
        if self.build.__module__ == medical.__name__ and "_pair_inputs" in code:
            code += "\n\n\n" + getsource(medical._pair_inputs).rstrip()
        if self.build.__module__ == medical.__name__ and "_functional_mr" in code:
            code += "\n\n\n" + getsource(medical._functional_mr).rstrip()
        if self.build.__module__ == medical.__name__ and "_functional_plane" in code:
            code += "\n\n\n" + getsource(medical._functional_plane).rstrip()
        if self.build.__module__ == medical.__name__ and "_plane_loader" in code:
            code += "\n\n\n" + getsource(medical._plane_loader).rstrip()
        if self.build.__module__ == medical.__name__ and "_mesoscale" in code:
            code += "\n\n\n" + getsource(medical._mesoscale).rstrip()
        if self.build.__module__ == medical.__name__ and "_edlow_volume" in code:
            code += "\n\n\n" + getsource(medical._edlow_volume).rstrip()
        if self.build.__module__ == medical.__name__ and "_research_cache" in code:
            code += "\n\n\n" + getsource(medical._research_cache).rstrip()
        if self.build.__module__ == medical.__name__ and "_edlow_movie" in code:
            code += "\n\n\n" + getsource(medical._edlow_movie).rstrip()
        if self.build.__module__ == medical.__name__ and "_periodontal_public" in code:
            code += "\n\n\n" + getsource(medical._periodontal_public).rstrip()
        if self.build.__module__ == medical.__name__ and "_file_example(" in code:
            code += "\n\n\n" + getsource(medical._file_example).rstrip()
        if self.build.__module__ == medical.__name__ and "_demo_reply(" in code:
            code += "\n\n\n" + getsource(medical._demo_reply).rstrip()
        view = f"{self.build.__name__}()"
        if self.framed:
            view = f"_frame({view})"
        elif self.build.__module__.endswith((".examples.instruments", ".instruments.overlay_examples")):
            from ...instruments.standalone import live_source
            if live := live_source(function):
                code += "\n\n\n" + live
                view = f"run_example({view})"
        return (
            imports + "\n\n"
            + code + "\n\n\n"
            'if __name__ == "__main__":\n'
            "    app = QApplication([])\n"
            "    ThemeManager.instance().apply(app)\n"
            f"    view = {view}\n"
            "    view.show()\n"
            "    app.exec()\n"
        )


def _entries(module: ModuleType):
    for key, factory in getmembers(module, isfunction):
        if not key.startswith("_") and factory.__module__ == module.__name__:
            summary, action, note = getdoc(factory).split("\n\n")
            yield key, Lesson(factory, summary, action, note)


@lru_cache(maxsize=1)
def lessons() -> dict[str, Lesson]:
    """索引不创建窗口。仅在点击运行时实例化示例。"""
    modules = (basics, data, desktop, display, editors, feedback, inputs, layouts, instruments, media, medical)
    return {key: entry for module in modules for key, entry in _entries(module)}
