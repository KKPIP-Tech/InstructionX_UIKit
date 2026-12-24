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
