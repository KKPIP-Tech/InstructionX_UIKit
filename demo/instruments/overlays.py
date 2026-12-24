# -*- coding: utf-8 -*-
"""附属图层与变体的教程。每个示例在自己的真实宿主上操作并可独立运行。"""

from functools import lru_cache
from inspect import getdoc

from InstructionX_UIKit import components

from ..manual.examples import Lesson
from . import overlay_examples


# 条目编号、首选宿主页、示例函数、公开类、标题。
MOUNTS = {
    "M37": ("nautical_chart_view", "sailing_laylines", "SailingLaylines", "左右舷换舷线（Laylines）"),
    "C10": ("engine_cluster", "channel_comparison", "ChannelComparison", "多设备对比"),
    "C08": ("baro_altitude", "reference_badge", "ReferenceBadge", "单位与基准标记"),
    "R19": ("marine_radar", "radar_zone_layer", "RadarZoneLayer", "警戒区与捕获区"),
    "R18": ("marine_radar", "parallel_index_layer", "ParallelIndexLayer", "平行标绘线 PI"),
    "R16": ("nautical_chart_view", "depth_contour_layer", "DepthContourLayer", "安全等深线与水深标注"),
    "R11": ("aviation_map_view", "lightning_layer", "LightningLayer", "闪电活动"),
    "M16": ("nautical_chart_view", "man_overboard_marker", "ManOverboardMarker", "人员落水标记（MOB）"),
    "A13": ("airspeed", "mach_readout", "MachReadout", "马赫数与限制标记（M）"),
    "R17": ("marine_radar", "target_trail_layer", "TargetTrailLayer", "尾迹与历史位置"),
    "R10": ("aviation_map_view", "datalink_weather_layer", "DatalinkWeatherLayer", "数据链天气图层"),
    "R08": ("aviation_map_view", "terrain_awareness", "TerrainAwareness", "地形与障碍物"),
    "R07": ("vertical_speed", "resolution_advisory_layer", "ResolutionAdvisoryLayer", "避撞决断咨询 RA"),
    "A21": ("primary_flight_display", "approach_minimums", "ApproachMinimums", "进近最低标准标记（DA/DH/MDA）"),
    "A18": ("primary_flight_display", "approach_deviation", "ApproachDeviation", "进近双轴偏差（LOC/GS、GP）"),
    "A08": ("attitude", "flight_director", "FlightDirector", "飞行指引 FD"),
    "R04": ("marine_radar", "bearing_range_tool", "BearingRangeTool", "电子方位线与活动距圈"),
    "R03": ("marine_radar", "vessel_target_layer", "VesselTargetLayer", "AIS 与雷达跟踪目标"),
}


@lru_cache(maxsize=32)
def attached(key):
    result = []
    for code, (host, anchor, name, title) in sorted(MOUNTS.items()):
        if host == key:
            build = getattr(overlay_examples, anchor)
            lesson = Lesson(build, *getdoc(build).split("\n\n"))
            result.append((code, name, title, lesson))
    return tuple(result)


def types_for(key):
    return tuple(getattr(components, name) for _, name, _, _ in attached(key))


def _director_options(section, layer):
    from InstructionX_UIKit.components import CheckBox, DoubleSpinBox
    from ..pages.common import flow_row, hint_label

    active = CheckBox("启用指引", parent=section)
    active.setChecked(True)
    fields = [active]
    editors = {}
    for field, title in (("pitch_cmd", "俯仰指令"), ("roll_cmd", "滚转指令")):
        entry = DoubleSpinBox(-90, 90, decimals=1, parent=section)
        entry.setAccessibleName(title)
        entry.setSuffix("°")
        entry.setValue(layer.data()[field])
        editors[field] = entry
        fields.extend((hint_label(title), entry))

    def publish():
        layer.set_data(dict(layer.data()) | {"active": active.isChecked(),
                       **{key: entry.value() for key, entry in editors.items()}})

    active.toggled.connect(publish)
    for editor in editors.values():
        editor.valueChanged.connect(publish)
    section.layout().addWidget(flow_row(*fields))


def _layer_samples(section, layer, samples):
    from InstructionX_UIKit.components import ComboBox

    initial = layer.data()
    choice = ComboBox(["基础样本", *(name for name, _ in samples)], parent=section)
    choice.setAccessibleName("切换图层场景")

    live = getattr(section, "live", None)
    if live is not None:
        def resume():
            if choice.currentIndex():
                previous = choice.blockSignals(True)
                choice.setCurrentIndex(0)
                choice.blockSignals(previous)
                layer.set_data(initial)

        live.started.connect(resume)

    def publish(index):
        if live is not None:
            live.release()
        layer.set_data(initial if not index else dict(initial) | samples[index-1][1])

    choice.currentIndexChanged.connect(publish)
    section.layout().addWidget(choice)


def _contour_samples(section, layer):
    from InstructionX_UIKit.components import ComboBox

    original = dict(layer.data())
    choice = ComboBox(["请求 8 米", "等待上游更新", "收到 15 米线", "基准缺失"], parent=section)
    choice.setAccessibleName("切换等深线请求和回报")

    def publish(index):
        requested = 11 if index in (1, 2) else 8
        layer.set_requested(requested)
        if index != 1:
            layer.set_data(original | dict(requested=requested, effective=15 if index == 2 else 10,
                                           datum=None if index == 3 else original["datum"],
                                           revision=layer.parent().viewport_revision()))

    choice.currentIndexChanged.connect(publish)
    section.layout().addWidget(choice)


def _zone_controls(section, layer):
    from InstructionX_UIKit.components import Button
    from ..pages.common import flow_row, hint_label

    accept = Button("模拟采用", parent=section)
    reject = Button("模拟拒绝", parent=section)
    status = hint_label("拖动方形手柄，回车提交给本页模拟器。")
    pending = []

    def refresh():
        accept.setEnabled(bool(pending))
        reject.setEnabled(bool(pending))

    def receive(key, vertices, version):
        pending[:] = [(key, vertices, version)]
        status.setText(f"等待本页模拟器响应 {key} 的版本 {version} 请求。")
        refresh()

    def finish(applied):
        if not pending:
            return
        key, vertices, version = pending.pop()
        refresh()
        if not layer.is_pending() or layer.data()["version"] != version:
            status.setText("请求已失效。")
            return
        if applied:
            zones = [dict(row, vertices=vertices) if row["id"] == key else row for row in layer.data()["zones"]]
            layer.set_data(dict(layer.data()) | {"zones": zones, "version": version+1})
            status.setText(f"模拟器已回报版本 {version+1}。")
        else:
            layer.reject_request(key, version)
            status.setText("模拟器拒绝本次修改。可继续编辑，或按 Esc 撤销草稿。")

    layer.zone_requested.connect(receive)
    accept.clicked.connect(lambda: finish(True))
    reject.clicked.connect(lambda: finish(False))
    refresh()
    section.layout().addWidget(flow_row(accept, reject, status))


def sections_for(key):
    from InstructionX_UIKit.components import CheckBox
    from ..manual.code import CodeSample
    from .live_layers import attach
    from ..pages.common import Section, hint_label
    sections = []
    for code, name, title, lesson in attached(key):
        section = Section(name + " · " + title, description=lesson.action)
        section.instrument_anchor = name
        view = lesson.build()
        view.setParent(section)
        view.setMinimumHeight(max(232, min(view.height(), 440)))
        section.layout().addWidget(view)
        layer = view.layers()[-1]
        attach(section, code, view, layer)
        if code == "A08":
            _director_options(section, layer)
        elif code == "M16":
            _layer_samples(section, layer, (
                ("仅有初始位置", {"latest": None, "updated_at": None}),
                ("迟到的定位", {"updated_at": layer.data()["at"].replace(hour=13)}),
                ("无覆盖位置", {"latest": (37.08, -122.63)})))
        elif code == "R11":
            _layer_samples(section, layer, (
                ("仅有方位", {"events": [dict(row, range=None) for row in layer.data()["events"]]}),
                ("清空放电记录", {"events": []})))
        elif code == "R16":
            _contour_samples(section, layer)
        elif code == "R18":
            _layer_samples(section, layer, (
                ("仅一条标绘线", {"lines": layer.data()["lines"][:1]}), ("基准丢失", {"reference": None})))
        elif code == "R19":
            _zone_controls(section, layer)
        elif code == "C08":
            _layer_samples(section, layer, (
                ("切换基准但未更新主表", {"reference": "QFE"}),
                ("单位不一致", {"unit": "m"}), ("来源缺失", {"source": None})))
        elif code == "C10":
            _layer_samples(section, layer, (
                ("设备重排", {"channels": tuple(reversed(layer.data()["channels"]))}),
                ("独立单位和越界", {"channels": [
                    dict(id="C", value=860, state="valid", unit="rpm"),
                    dict(id="B", value=103, state="valid"),
                    dict(id="D", value=33, state="stale")]})))
        elif code == "M37":
            _layer_samples(section, layer, (
                ("仅左舷预测", {"starboard": []}),
                ("模型过期", {"model_at": components.Reading(layer.data()["model_at"], ttl_s=0)}),
                ("换舷时刻待定", {"port_at": None, "starboard_at": None})))
        elif code == "A13":
            _layer_samples(section, layer, (
                ("接近机型限制", {"mach": .817}), ("没有限制输入", {"limit": None}),
                ("缺少马赫数", {"mach": None})))
        elif code == "R17":
            _layer_samples(section,layer,(
                ("相对余迹", {"mode":"relative","path_type":"echo","origin":(37.798,-122.393)}),
                ("定位跳变", {"origin":(37.808,-122.418),"points":[(37.781,-122.426)],"age":[0]}),
                ("历史缺口", {"age":[0,60,120,None,240,None,360]})))
        elif code == "R08":
            _layer_samples(section, layer, (
                ("上游抑制", {"taws": "INHIBIT"}),
                ("全区缺测", {"covered": [[False]*40 for _ in range(30)]}),
                ("无告警输入", {"taws": None})))
        elif code == "R07":
            _layer_samples(section, layer, (
                ("仅交通提示", {"state": "TA"}), ("已过期", {"expires": layer.data()["expires"].replace(second=0)}),
                ("限制区冲突", {"restricted": [(0,1300)]})))
        elif code == "A21":
            _layer_samples(section, layer, (
                ("低于标记但未报告事件", {"current": 170}),
                ("上游报告到达", {"current": 198, "reached": True}),
                ("切至气压标准", {"kind": "DA", "source": "BARO", "current": 1380, "minimum": 1230,
                             "reached": None})))
        elif code == "A18":
            _layer_samples(section, layer, (
                ("卫星引导", {"lat_source": "LNAV", "vert_source": "GP", "vert_dots": -.5}),
                ("横向失效", {"lat_dots": None}), ("垂直失效", {"vert_dots": None}),
                ("右偏越界", {"lat_dots": 3})))
        toggle = CheckBox("显示 " + title, parent=section)
        toggle.setChecked(True)
        toggle.toggled.connect(layer.set_visible)
        section.layout().addWidget(toggle)
        section.layout().addWidget(hint_label(lesson.note))
        section.layout().addWidget(CodeSample(section, lesson, name=name))
        sections.append(section)
    return sections
