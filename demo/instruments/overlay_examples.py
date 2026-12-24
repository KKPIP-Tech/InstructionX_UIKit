# -*- coding: utf-8 -*-
"""非窗口图层和变体的可复制宿主脚本。"""


def vessel_target_layer():
    """分开展示 AIS 与雷达跟踪目标，保留来源、编号和外部关联。

    点选目标或按上下键逐一选择，按回车查看详情，按 Esc 清空选择。

    每个来源都能独立清空或过期。目标同名不会自动关联。
    """
    from InstructionX_UIKit.components import MarineRadar, VesselTargetLayer

    view = MarineRadar()
    view.resize(720, 416)
    view.set_echo_frame({
        "scan_id": "S8", "range": 6, "heading": 84, "reference": "T",
        "own": (37.806, -122.377), "intensity": [[0]*3 for _ in range(8)],
        "valid": [[True]*3 for _ in range(8)],
    })
    layer = view.add_layer(VesselTargetLayer())
    layer.set_config(show_labels=True, vector_minutes=6)
    layer.set_targets({"source": "AIS", "tracks": [
        {"id": "V17", "pos": (37.851, -122.327), "course": 317, "speed": 12, "age": 3, "state": "live"},
        {"id": "V09", "pos": (37.749, -122.372), "course": 125, "speed": 9, "age": 4, "state": "live"},
    ]})
    layer.set_targets({"source": "TT", "tracks": [
        {"id": "T3", "pos": (37.860, -122.438), "course": 270, "speed": 10, "age": 5, "state": "live"},
        {"id": "T6", "pos": (37.772, -122.423), "age": 21, "state": "lost"},
    ]})
    return view


def bearing_range_tool():
    """在雷达视图中使用两组电子方位线和活动距圈，读取指定点相对测量原点的方向与距离。

    Tab 选择量测组，左右调角度、上下调距离，Home 复位原点。拖动手柄和键盘操作共享量测模型。

    两套量测可独立显隐。切换朝向后实际距离不变，原点可复位。
    """
    from InstructionX_UIKit.components import MarineRadar, BearingRangeTool

    view = MarineRadar()
    view.resize(720, 416)
    view.set_echo_frame({
        "scan_id": "S8", "range": 6, "heading": 84, "reference": "T",
        "own": (37.806, -122.377), "intensity": [[0]*3 for _ in range(8)],
        "valid": [[True]*3 for _ in range(8)],
    })
    tool = view.add_layer(BearingRangeTool())
    tool.set_config(angle_step=1, distance_step_nm=0.1, movable_origin=True)
    tool.set_data({"markers": [
        {"id": "01", "origin": (37.806, -122.377), "bearing": 42, "radius": 3.6, "ref": "T"},
        {"id": "02", "origin": (37.806, -122.377), "bearing": 252, "radius": 1.65, "ref": "T"},
    ]})
    return view


def flight_director():
    """在实测姿态上辨认飞行指引的俯仰与滚转指令，明确两轴修正方向。

    只读图层，指针事件传给下层姿态仪。外部取消指引时撤去双杆，保留姿态读数和停用标记。

    指引失效时仅隐藏指令杆，不改变实测姿态。
    """
    from InstructionX_UIKit.components import Attitude, FlightDirector

    view = Attitude()
    view.resize(700, 410)
    view.set_data({"pitch": 5, "roll": 15})
    guide = view.add_layer(FlightDirector())
    guide.set_config(style="crossbars", pitch_gain=4, roll_gain=2)
    guide.set_data({"pitch_cmd": 14, "roll_cmd": 10, "pitch": 5, "roll": 15,
                    "active": True, "mode": "FD1"})
    return view


def approach_deviation():
    """检查进近时的横向和垂直引导偏差，识别当前可用的轴与引导源。

    Page Up 查看横向，Page Down 查看垂直，Esc 恢复双轴。点击穿透到主飞行显示。

    分别标注仪表着陆下滑道和卫星下滑路径。单轴失效只撤该轴。
    """
    from InstructionX_UIKit.components import PrimaryFlightDisplay, FlightFrame, ApproachDeviation

    view = PrimaryFlightDisplay()
    view.resize(816, 462)
    view.set_frame(FlightFrame(
        airspeed={"ias": 116}, attitude={"pitch": 3, "roll": 0},
        baro_altitude={"altitude": 1380, "pressure_mode": "QNH", "pressure_setting": 1013},
        turn={"turn_indication": 0, "slip": .1, "turn_rate": 0},
        heading={"heading": 92, "reference": "M"}, climb={"vertical_speed": -400},
    ))
    layer = view.add_layer(ApproachDeviation())
    layer.set_config(step_dots=.5, positive="right_up")
    layer.set_data({"lat_source": "LOC", "vert_source": "GS", "lat_dots": -.5,
                    "vert_dots": 1, "full_dots": 2})
    return view


def approach_minimums():
    """在高度尺旁标出适用的最低标准和基准，并区分设定标记与已到达事件。

    只读图层。聚焦宿主高度带时并读标准与事件状态。仅在上游报告到达时点亮到达标识。

    按设定的高度基准定位标记。切换来源后不得沿用旧触发状态。
    """
    from InstructionX_UIKit.components import PrimaryFlightDisplay, FlightFrame, ApproachMinimums

    view = PrimaryFlightDisplay()
    view.resize(816, 462)
    view.set_frame(FlightFrame(
        airspeed={"ias": 116}, attitude={"pitch": 3, "roll": 0},
        baro_altitude={"altitude": 1380, "pressure_mode": "QNH", "pressure_setting": 1013},
        turn={"turn_indication": 0, "slip": .1, "turn_rate": 0},
        heading={"heading": 92, "reference": "M"}, climb={"vertical_speed": -400},
    ))
    layer = view.add_layer(ApproachMinimums())
    layer.set_config(tick_ft=100, edge_marker=True)
    layer.set_data({"kind": "DH", "source": "RA 1", "current": 380, "minimum": 200, "reached": False})
    return view


def resolution_advisory_layer():
    """将外部避撞系统给出的决断咨询投到垂直速度刻度，核对当前状态与数据时效。

    点状态标记或按 F2 查看来源、区间与剩余有效期。按 Esc 返回。示例使用暂停的回放时钟。

    只显示外部有效咨询，单独的交通提示 TA 不生成 RA 指引。
    """
    from datetime import datetime, timedelta, timezone
    from InstructionX_UIKit.components import ResolutionAdvisoryLayer, VerticalSpeed, DataMap, FrameMeta

    view = VerticalSpeed()
    view.resize(580, 340)
    view.set_data({"vertical_speed": 500, "selected_rate": None})
    now = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    layer = view.add_layer(ResolutionAdvisoryLayer(utc_now=lambda: now))
    layer.set_config(show_expiry=True, hatch_restricted=True)
    layer.set_data(DataMap(state="SIM", restricted=[(-2000,0)], indicated=[(1000,1500)],
                           expires=now+timedelta(seconds=8), meta=FrameMeta(source="TEST")))
    return view


def terrain_awareness():
    """对照本机位置与周边地形相对高差，核实图幅覆盖及地形告警系统状态。

    点击网格或用方向键选格，回车查看来源。切换缺测和告警抑制，隐藏地形后仍可读到告警。

    地形来自旧金山湾局部公开高程。参考高度、障碍物及设备状态均为模拟，禁止用于导航。
    """
    from InstructionX_UIKit.components import AviationMapView, TerrainAwareness, Reading
    from demo.instruments.map_provider import BayProvider

    view = AviationMapView()
    view.resize(664, 410)
    view.set_provider(BayProvider(view))
    view.set_config(orientation="north", range_nm=18)
    view.set_view_state(dict(surface_id="SF Bay", own=(37.775,-122.354), track=82, heading=86,
                             flight_plan=[(37.62,-122.655),(37.754,-122.533),
                                          (37.798,-122.151),(37.977,-122.06)],
                             active_leg=1, cycle="2022", fix="GNSS"))
    # 旧金山湾局部，Mapzen Terrain Tiles · USGS · NOAA。相对高度、缺测区与障碍物为演示设定。
    from demo.instruments.terrain import bay_heights
    meters = bay_heights()
    heights = [[round(v/0.3048)-1200 for v in row] for row in meters]
    mask = [[not (r<7 and c<14) for c in range(40)] for r in range(30)]
    layer = view.add_layer(TerrainAwareness())
    layer.set_data(dict(bounds=[(38,-122.8),(37.4,-122.0)],
                        relative_height=Reading(heights,unit="ft",reference="REL",source="USGS"),
                        covered=mask, obstacles=[(37.868,-122.26)], taws="TEST"))
    return view


def datalink_weather_layer():
    """查看经数据链分发的天气产品，辨别产品产生时间、覆盖范围与本机雷达扫描的区别。

    每两秒回放一个历史时次。点时间标签或按左右键暂停并选看。回车显示生成和截止时间。最早一个时次已过期。

    网格由 Demo 模拟，数据链产品年龄按回放时钟计算，不能作为机载实时回波或导航资料。
    """
    from datetime import datetime, timedelta, timezone
    from InstructionX_UIKit.components import AviationMapView, DatalinkWeatherLayer, DataMap, FrameMeta
    from demo.instruments.map_provider import BayProvider

    view = AviationMapView()
    view.resize(664, 410)
    view.set_provider(BayProvider(view))
    view.set_config(orientation="north", range_nm=18)
    view.set_view_state(dict(surface_id="SF Bay", own=(37.775,-122.354), track=82, heading=86,
                             flight_plan=[(37.62,-122.655),(37.754,-122.533),
                                          (37.798,-122.151),(37.977,-122.06)],
                             active_leg=1, cycle="2022", fix="GNSS"))
    now = datetime(2026,4,18,8,28,tzinfo=timezone.utc)
    layer = view.add_layer(DatalinkWeatherLayer(utc_now=lambda: now))
    # 仅演示不同生成时次的模拟网格，不是观测资料。
    for index,minutes in enumerate((32,23,15,8)):
        issued = now-timedelta(minutes=minutes)
        cells = []
        for r in range(32):
            row = []
            for c in range(48):
                distance = min((r-22+.43*c)**2+(c-9-index*2)**2*.36,
                               (r-1)**2*.5+(c-33-index)**2,(r-28)**2+(c-44)**2)
                row.append(sum(distance<d for d in (34,17,8,2)))
            cells.append(row)
        layer.set_data(DataMap(product="WX · SIM", issued_at=issued, valid_until=issued+timedelta(minutes=28),
                               bounds=[(38.08,-122.88),(37.46,-121.94)], bins=cells,
                               covered=[[not (r>23 and 14<c<29) for c in range(48)] for r in range(32)],
                               meta=FrameMeta(source="SIM", sequence=index)))
    # 按缓存时次回看，传入 None 可跟踪最新产品。
    layer.set_selected_time(None)
    return view


def target_trail_layer():
    """区分雷达回波余迹、历史目标点与当前目标，核对各自使用的时间窗和参考系。

    按方向键或点击查看历史位置，空格暂停本层或跳到最新路径。H 与 N 切换艏向与北向。

    全部轨迹和回波由 Demo 模拟。切换参考、原点跳变或数据过期后重建历史。
    """
    from InstructionX_UIKit.components import MarineRadar, TargetTrailLayer

    view = MarineRadar()
    view.resize(720, 416)
    view.set_echo_frame({
        "scan_id": "S8", "range": 6, "heading": 84, "reference": "T",
        "own": (37.806, -122.377), "intensity": [[0]*3 for _ in range(8)],
        "valid": [[True]*3 for _ in range(8)],
    })
    layer = view.add_layer(TargetTrailLayer())
    layer.set_config(window_s=360, interval_s=60)
    layer.set_data(dict(track_id="V17", mode="true", path_type="target", origin=(37.806,-122.377),
                        points=[(37.849,-122.324),(37.841,-122.339),(37.836,-122.354),(37.833,-122.372),
                                (37.834,-122.389),(37.839,-122.407),(37.847,-122.423)],
                        age=[0,60,120,180,240,300,360]))
    return view


def mach_readout():
    """从同一条马赫刻度比较当前读数和机型给出的最大使用马赫数。

    只读。聚焦时按小数位读出马赫数和限制标记。移入限值线可查看其机型配置来源。

    无量纲马赫数独立格式化。切换空速单位时读数不变。
    """
    from InstructionX_UIKit.components import Airspeed, MachReadout

    view = Airspeed()
    view.resize(580, 232)
    view.set_data(dict(ias=252))
    mach: MachReadout = view.set_variant("mach_readout")
    mach.set_config(digits=3, scale=(.5, .9))
    mach.set_data(dict(mach=.764, limit=.82, source="ADC 1"))
    return view


def man_overboard_marker():
    """识别人员落水事件的初始记录点与后续外部定位，核对时间和来源。

    点击标记或按 M 进入记录，方向键切换位置，回车展开坐标和时间，Esc 返回底图。仅用于浏览，不发送消息。

    保留初始标记和后续定位。点选标记只查看详情，不触发求救发射。
    """
    from datetime import datetime, timedelta, timezone
    from InstructionX_UIKit.components import NauticalChartView, ManOverboardMarker
    from demo.instruments.map_provider import BayProvider

    view = NauticalChartView()
    view.resize(672, 390)
    view.set_provider(BayProvider(view))
    view.set_config(orientation="north", follow=False)
    view.set_view_state(dict(surface_id="SF Bay", center=(37.805, -122.366), scale=510000,
                             projection="Mercator", revision=8, own=(37.789, -122.354), heading=41, track=48))
    stamp = datetime(2026, 6, 12, 14, 32, 8, tzinfo=timezone.utc)
    layer = view.add_layer(ManOverboardMarker())
    layer.set_config(show_link=True, time_zone="UTC")
    layer.set_data(dict(event_id="M07", initial=(37.785, -122.419), at=stamp,
                        latest=(37.873, -122.35), updated_at=stamp+timedelta(minutes=24), source="Beacon"))
    return view


def lightning_layer():
    """按发生时间呈现闪电活动，在同一视图内分辨近期观测和较早观测。

    选择时间窗或用加减键调整，聚焦点位读取来源与年龄。筛选只影响显示，原始事件仍可回看。

    不同时间窗分级显示。只有方向时不虚构距离。
    """
    from InstructionX_UIKit.components import AviationMapView, LightningLayer
    from demo.instruments.map_provider import BayProvider

    view = AviationMapView()
    view.resize(664, 410)
    view.set_provider(BayProvider(view))
    view.set_config(orientation="track", range_nm=18)
    view.set_view_state(dict(surface_id="SF Bay", own=(37.775,-122.354), track=82, heading=86,
                             flight_plan=[(37.62,-122.655),(37.754,-122.533),
                                          (37.798,-122.151),(37.977,-122.06)],
                             active_leg=1, cycle="2022", fix="GNSS"))
    events = [
        dict(id="L1", bearing=42, range=12, age=37, source="WX"),
        dict(id="L2", bearing=145, range=9, age=295, source="WX"),
        dict(id="L3", bearing=325, range=None, age=63, source="DF"),
        dict(id="L4", bearing=281, range=14, age=560, source="WX"),
        dict(id="L5", bearing=31, range=8, age=90, source="WX"),
    ]
    layer = view.add_layer(LightningLayer())
    layer.set_config(window_s=600, recent_s=120)
    layer.set_data(dict(events=events))
    return view


def depth_contour_layer():
    """在海图中区分用户设定的安全等深线数值、引擎实际采用的线和图上水深注记。

    点击或 Tab 聚焦线段查看出处。设置变化先显示待更新状态，收到同版本图层后才替换线。

    船位沿示例区域加速移动。等深线只呈现图源选取结果，与换能器瞬时测深分列，禁止用于导航。
    """
    from InstructionX_UIKit.components import DepthContourLayer, NauticalChartView
    from demo.instruments.map_provider import BayProvider

    view = NauticalChartView()
    view.resize(694, 436)
    view.set_provider(BayProvider(view))
    view.set_config(follow=False, orientation="north")
    view.set_view_state(dict(surface_id="SF Bay", center=(37.853, -122.387), scale=56000,
                             projection="Mercator", revision=8, own=(37.847, -122.371), heading=35))
    # 旧金山湾 Mapzen N37W123 粗网格负高程截线，示意参考面，不是海图水深。
    contours = [
        dict(depth=6, path=[
            (37.87, -122.391111), (37.866667, -122.389722), (37.863333, -122.385556),
            (37.86, -122.382222), (37.856667, -122.381667), (37.853333, -122.378611),
            (37.85, -122.371944), (37.846667, -122.365), (37.843333, -122.360556),
            (37.84, -122.358056), (37.836667, -122.354722),
        ]),
        dict(depth=10, path=[
            (37.87, -122.395556), (37.866667, -122.394722), (37.863333, -122.394167),
            (37.86, -122.393889), (37.856667, -122.393056), (37.853333, -122.391389),
            (37.85, -122.391944), (37.846667, -122.3925), (37.843333, -122.392778),
            (37.84, -122.393333), (37.836667, -122.392222),
        ]),
        dict(depth=15, path=[
            (37.87, -122.401667), (37.866667, -122.399444), (37.863333, -122.398056),
            (37.86, -122.396944), (37.856667, -122.396944), (37.853333, -122.3975),
            (37.85, -122.398333), (37.846667, -122.399722), (37.843333, -122.401111),
            (37.84, -122.401667), (37.836667, -122.4025),
        ]),
    ]
    marks = [dict(pos=(37.866667, -122.381667), depth=4), dict(pos=(37.850278, -122.359722), depth=3),
             dict(pos=(37.837778, -122.410278), depth=22), dict(pos=(37.861944, -122.401111), depth=21),
             dict(pos=(37.840278, -122.388056), depth=8)]
    layer = view.add_layer(DepthContourLayer())
    layer.set_config(show_soundings=True, label_step_px=96)
    layer.set_data(dict(requested=8, effective=10, datum="DEMO", contours=contours, soundings=marks,
                        revision=8, surface_id="SF Bay", source="Mapzen · 示意，禁止导航"))

    def align(revision, center, scale):
        if layer.data():
            layer.set_data(dict(layer.data()) | {"revision": revision})

    view.viewport_changed.connect(align)
    return view


def parallel_index_layer():
    """在雷达图上放置带方位与偏置值的平行标绘线，为目视比对提供固定参照。

    选择线后以左右键调整偏置，上下键改变方位，Esc 撤销当前编辑。只保存在本地标绘中。

    切换朝向仍维持真实方位与偏置，参考丢失时禁用。
    """
    from InstructionX_UIKit.components import MarineRadar, ParallelIndexLayer

    view = MarineRadar()
    view.resize(720, 416)
    view.set_echo_frame({
        "scan_id": "S8", "range": 6, "heading": 84, "reference": "T",
        "own": (37.806, -122.377), "intensity": [[0]*3 for _ in range(8)],
        "valid": [[True]*3 for _ in range(8)],
    })
    layer = view.add_layer(ParallelIndexLayer())
    layer.set_config(offset_step_nm=.1, angle_step=1)
    layer.set_data(dict(reference="T", lines=[
        dict(id="PI-1", angle=37, offset=1.76, side="starboard"),
        dict(id="PI-2", angle=37, offset=2.85, side="port"),
    ]))
    return view


def radar_zone_layer():
    """对照雷达设备已采用区域与本地编辑草稿，检查启用状态和区域来源。

    拖动或用方向键微调手柄，Esc 取消，确认后提交编辑意图。外部确认前保持原区域。

    草稿与设备已采用区域区分。切换图层不确认设备告警。
    """
    from InstructionX_UIKit.components import MarineRadar, RadarZoneLayer

    view = MarineRadar()
    view.resize(720, 416)
    view.set_echo_frame({
        "scan_id": "S8", "range": 6, "heading": 84, "reference": "T",
        "own": (37.806, -122.377), "intensity": [[0]*3 for _ in range(8)],
        "valid": [[True]*3 for _ in range(8)],
    })
    zones = [
        dict(id="Z1", enabled=True, vertices=[
            (37.875, -122.366), (37.858, -122.309), (37.816, -122.29),
            (37.789, -122.294), (37.8, -122.338), (37.83, -122.347), (37.836, -122.371),
        ]),
        dict(id="Z2", enabled=False, vertices=[
            (37.78, -122.425), (37.756, -122.417), (37.754, -122.353),
            (37.777, -122.34), (37.786, -122.363), (37.78, -122.392),
        ]),
    ]
    layer = view.add_layer(RadarZoneLayer())
    layer.set_config(handle_step_nm=.1, show_draft=True)
    layer.set_data(dict(zones=zones, version=17, editable=True))
    return view


def reference_badge():
    """在读数旁标明单位、方向或垂向基准和设备来源，使相同单位下的不同测量语义可辨。

    默认随主表只读。主表获得焦点时同步展示基准全称与来源。标记不截获指针事件，也不改变读数。

    缩小面板时仍保留关键基准，禁止仅改单位文字而不换算。
    """
    from InstructionX_UIKit.components import BaroAltitude, ReferenceBadge

    view = BaroAltitude()
    view.resize(550, 312)
    view.set_data(dict(altitude=4500, pressure_mode="QNH", pressure_setting=1013))
    layer = view.add_layer(ReferenceBadge())
    layer.set_config(compact=False, show_source=True, anchor="value_end")
    layer.set_data(dict(unit="ft", reference="QNH", source="ADC 1", label="修正海平面气压"))
    return view


def channel_comparison():
    """把同一物理量的多路读数放在统一尺度上比较，观察设备间差异及各通道有效性。

    用上下键逐行浏览，点击设备可突出该行便于对照。切换列表次序后仍以设备编号保留选择。

    沿用现有条图或表格。不同量纲分开呈现，不能用缺值补零比较。
    """
    from InstructionX_UIKit.components import EngineCluster, ChannelComparison

    view = EngineCluster()
    view.resize(652, 296)
    view.set_frame(dict(ids=["A", "B"], n1=[68, 72], egt=[420, 404], oil=[66, 61], phase="示例"))
    layer: ChannelComparison = view.set_variant("channel_comparison")
    layer.set_config(scale_min=0, scale_max=100, layout="bars")
    channels = [dict(id=name, value=value, state="valid" if value is not None else "missing")
                for name, value in (("A", 68), ("B", 72), ("C", None), ("D", 0))]
    layer.set_data(dict(metric="发动机转速比", unit="%", channels=channels))
    layer.set_selected_id("B")
    return view


def sailing_laylines():
    """比较左右舷受风时到达目标点的预测路径，识别换舷位置和预计时刻。

    点击线段或按左右键选受风舷，突出对应折点和时刻。模型过期后撤下预测线，不改变航路点。

    两侧分别标明受风舷。预测过期后隐藏延伸线，保留原目标点。
    """
    from datetime import datetime, timedelta, timezone
    from InstructionX_UIKit.components import NauticalChartView, SailingLaylines
    from demo.instruments.map_provider import BayProvider

    view = NauticalChartView()
    view.resize(672, 390)
    view.set_provider(BayProvider(view))
    view.set_config(orientation="north", follow=False)
    view.set_view_state(dict(surface_id="SF Bay", center=(37.832, -122.395), scale=154000,
                             projection="Mercator", revision=8, own=(37.815, -122.395), heading=41, track=48))
    stamp = datetime(2026, 6, 12, 14, 32, 8, tzinfo=timezone.utc)
    layer = view.add_layer(SailingLaylines())
    layer.set_config(show_tacks=True, time_zone="UTC")
    boat = view.view_state()["own"]
    layer.set_data(dict(target=(37.850, -122.395), port=[boat, (37.831, -122.419)],
                        starboard=[boat, (37.831, -122.374)], model_at=stamp,
                        port_at=stamp+timedelta(minutes=6), starboard_at=stamp+timedelta(minutes=9)))
    return view
