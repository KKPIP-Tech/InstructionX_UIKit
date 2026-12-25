# -*- coding: utf-8 -*-
"""可单独复制的飞行与航行仪表用法，所有数据由示例创建。"""


def attitude():
    """借固定机身参照和可转动的地平线，判断机头俯仰与左右坡度。

    逐帧切换平飞、抬头、右倾和单轴失效。按回车检查来源，按 Esc 返回。

    右坡度时地平线逆时针转。单轴失效时撤下姿态背景。
    """
    from InstructionX_UIKit.components import Attitude, Reading

    view = Attitude()
    view.resize(580, 340)
    view.set_config(ladder_step=5, show_bank_scale=True)
    view.set_data({
        "pitch": Reading(5, "deg", source="AHRS 1"),
        "roll": Reading(15, "deg", source="AHRS 1"),
    })
    return view


def heading():
    """同时读取当前机头朝向、所用北向基准和选定航向的相对位置。

    只读。悬停选定标记或键盘聚焦后显示同基准最短角差与方向。离开后收起角差。

    359° 到 001° 走短弧，选定航向变化不移动实测值。
    """
    from InstructionX_UIKit.components import Heading

    view = Heading()
    view.resize(580, 340)
    view.set_config(face="rose", tick_deg=5, pad_digits=3)
    view.set_data({"heading": 82, "selected_heading": 100, "reference": "M"})
    return view


def marine_heading():
    """对照船首所指与船舶实际移动方向，读出两者的角度差和偏离侧。

    点击读数或聚焦后按左右键查看对应来源，基准不同则隐藏夹角。操作不切换主罗经。

    相同基准时允许叠加。真北磁北不一致时分列显示。
    """
    from InstructionX_UIKit.components import MarineHeading, Reading

    view = MarineHeading()
    view.resize(580, 340)
    view.set_config(show_gap=True, card_up="heading")
    view.set_data({
        "heading": Reading(84, "deg", source="HDG 1"),
        "course_over_ground": Reading(97, "deg", source="GNSS 2"),
        "heading_ref": "T", "course_ref": "T",
    })
    return view


def rudder_angle():
    """比较当前舵令与实舵位置，识别舵机反馈滞后和两者方向相反的情况。

    以左右键或点击舵号切换查看通道，始终显示当前舵号。拖动刻度不会改变舵令。

    只改变舵令时实舵保持，左右舵通道可分开显示。
    """
    from InstructionX_UIKit.components import Reading, RudderAngle

    view = RudderAngle()
    view.resize(580, 240)
    view.set_config(port_limit=35, starboard_limit=35, rudder_ids=("R1", "R2"))
    samples = {
        "R1": {"actual": Reading(6, "deg", source="sensor-1"),
               "ordered": Reading(10, "deg", source="pilot-1")},
        "R2": {"actual": Reading(-4, "deg", source="sensor-2")},
    }
    def show_channel(key):
        view.set_data({"rudder_id": key, **samples[key]})

    view.rudder_changed.connect(show_channel)
    show_channel("R1")
    return view


def weather_radar():
    """从机头前方的降水回波读出距离、覆盖边界与强度，同时检查雷达当前工作状态。

    逐帧观察零强度、遮蔽、缺测与待机。点击扇面或用方向键量测，H 与 V 切换水平和垂直切片。

    无回波、遮蔽和待机明确有别。垂直扫描和水平扫描标轴不同。
    """
    from InstructionX_UIKit.components import WeatherRadar

    view = WeatherRadar()
    view.resize(700, 440)
    view.set_config(projection="horizontal", ring_step_nm=20)
    frame = {
        "scan_id": "W7", "range": 80, "sector": [-60, 60],
        "intensity": [[0, 1, 0, 0], [0, 3, 2, 0], [1, 2, 0, 0]],
        "valid": [[True] * 4 for _ in range(3)],
        "tilt": 1.5, "gain": "AUTO", "mode": "WX",
    }
    view.set_echo_frame(frame)
    view.set_slice("vertical", {**frame, "scan_id": "V1", "sector": [-15, 18],
                                "intensity": [[0, 0, 0, 1], [0, 2, 0, 0], [1, 1, 0, 0]]})
    return view


def marine_radar():
    """以本船为量测原点，对照雷达回波、船首方向以及独立的船舶目标。

    按 N 或 H 切换北向上与艏向上，滚轮和加减键改变视口。更新朝向时重新投影所有可见图层。

    失去回波时撤下旧图，仍有效的目标保留来源标识。
    """
    from InstructionX_UIKit.components import MarineRadar

    view = MarineRadar()
    view.resize(700, 454)
    view.set_config(orientation="north", motion="relative", ring_step_nm=2)
    view.set_echo_frame({
        "scan_id": "S8", "range": 6, "heading": 84, "reference": "T",
        "own": (37.806, -122.377), "intensity": [[0, 2, 0], [0, 0, 1], [0, 0, 0], [1, 0, 0]],
        "valid": [[True] * 3 for _ in range(4)],
    })
    view.set_cursor(42, 3.6)
    return view


def airspeed():
    """读出指示空速和当前所处的机型速度区间，观察接近区间边界的过程。

    只读。悬停或聚焦某段色弧时显示机型给出的区间名称和端点，移开即收起，指针继续更新。

    低速与无数据分开。禁用地速或真空速填空，缺机型配置不画限速弧。
    """
    from InstructionX_UIKit.components import Airspeed

    view = Airspeed()
    view.resize(580, 340)
    bands = [
        {"name": "襟翼范围", "low": 40, "high": 90, "role": "text.primary"},
        {"name": "正常范围", "low": 50, "high": 140, "role": "success"},
        {"name": "谨慎范围", "low": 140, "high": 175, "role": "warning"},
        {"name": "上限", "low": 175, "high": 175, "role": "danger"},
    ]
    view.set_config(speed_bands=bands, max_kt=200, face="dial")
    view.set_data({"ias": 112})
    return view


def baro_altitude():
    """同时核对气压高度、压力基准模式和设定值，便于比较同一段回放。

    点击压力单位或聚焦后按空格，在公制与英制间切换显示。保留原始高度及设定压力。

    允许负高度。气压设定与来源均可读，禁止重复修正。
    """
    from InstructionX_UIKit.components import BaroAltitude

    view = BaroAltitude()
    view.resize(580, 340)
    view.set_config(tick_ft=100, pressure_unit="hPa")
    view.set_data({"altitude": 3420, "pressure_mode": "QNH", "pressure_setting": 1016})
    return view


def vertical_speed():
    """看清爬升或下降方向，比较带符号的实测升降率与选定升降率。

    按空格或点单位切换英尺每分和米每秒。同步重排刻度及目标标记，两个原始量保持不变。

    零刻度居中，正负方向清楚。超量程仍保留原始读数。
    """
    from InstructionX_UIKit.components import VerticalSpeed

    view = VerticalSpeed()
    view.resize(580, 340)
    view.set_config(span=2000, display_unit="ft/min", tick=500)
    view.set_data({"vertical_speed": 650, "selected_rate": 1000})
    return view


def turn_coordinator():
    """对照协调仪指示量、转弯率与侧滑球位置，识别转弯方向和偏滑。

    只读。聚焦后报告指示量来源及偏滑方向。无协调仪指示量时自动改为左右速率刻度。

    只有转弯率时切到速率样式，侧滑通道独立失效。
    """
    from InstructionX_UIKit.components import TurnCoordinator

    view = TurnCoordinator()
    view.resize(580, 340)
    view.set_config(face="auto", slip_span=1.0, turn_span=1.0)
    view.set_data({"turn_indication": 0.6, "slip": -0.2, "turn_rate": 1.8})
    return view


def air_traffic_display():
    """查看本机附近的交通报告、相对高度与垂直趋势，区分方位已知与方位缺失的目标。

    点选目标或在列表用方向键选择，回车查来源。切换高度过滤后仍保留外部告警提示。

    无方位目标转为文字。交通与气象回波分开，禁止由距离臆造冲突。
    """
    from InstructionX_UIKit.components import AirTrafficDisplay

    view = AirTrafficDisplay()
    view.resize(680, 416)
    view.set_config(range_nm=6, alt_filter="all", orientation="heading")
    view.set_targets({"source": "TCAS", "traffic": [
        {"id": "301", "bearing": 34, "range": 3.2, "relative_alt": 1200, "trend": "up", "state": "TRK"},
        {"id": "208", "bearing": 122, "range": 3.5, "relative_alt": 200, "trend": "up", "state": "TA"},
        {"id": "114", "bearing": 275, "range": 4.1, "relative_alt": -600, "trend": "down", "state": "TRK"},
        {"id": "402", "relative_alt": 800, "trend": "level", "state": "TRK"},
    ]})
    return view


def marine_speed():
    """在同一刻度上比较船舶相对海底和周围水体的速度，核对各自来源。

    只读。点击或用上下键聚焦任一行，展开数据源和采样时间。另一行失效时保留有效读数。

    定位断流时有效的计程仪读数保留，零速和缺测有区别。
    """
    from InstructionX_UIKit.components import MarineSpeed

    view = MarineSpeed()
    view.resize(600, 230)
    view.set_config(max_kn=15, digits=1)
    view.set_data({"speed_over_ground": 8.4, "speed_through_water": 7.1,
                   "sog_source": "GNSS", "stw_source": "LOG"})
    return view


def rate_of_turn():
    """观察船首正在向哪一舷转动、每分钟改变多少度以及数据如何取得。

    只读。聚焦后按回车或点击来源标签查看采样时刻及推算标志，关闭详情不影响转向率更新。

    左负右正，校验分钟与秒换算，禁止以舵角大小代替。
    """
    from InstructionX_UIKit.components import RateOfTurn

    view = RateOfTurn()
    view.resize(580, 340)
    view.set_config(limit=30, major_step=10)
    view.set_data({"rate_of_turn": 12, "derived": False})
    return view


def depth():
    """确认水深数值的测量起点，辨别船底、水线与换能器位置之间的差异。

    点击单位或聚焦后用左右键在米和英尺间切换，同步换算刻度和数值，测深基准始终不变。

    已修正到龙骨的读数不再扣除偏移，始终标明基准。
    """
    from InstructionX_UIKit.components import Depth

    view = Depth()
    view.resize(580, 340)
    view.set_config(unit="m", digits=1)
    view.set_data({"depth": 3.2, "reference": "transducer", "transducer_id": "TX1"})
    return view


def steering_mode():
    """辨认当前操舵方式、掌握控制权的站位以及设备已经接受的目标。

    模式栏只读。点击或回车展开最近一次反馈详情，状态未回报时显示未知，键盘不能切换模式。

    未知模式不默认为手操。设定值、反馈值与权限互不替代。
    """
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import SteeringMode

    view = SteeringMode()
    view.resize(670, 260)
    view.set_config(show_station=True, time_zone="UTC")
    view.set_data({"mode": "heading", "control_source": "bridge",
                   "active_target": 90, "target_type": "HDG_T",
                   "feedback_at": datetime(2026, 1, 1, 14, 32, 8, tzinfo=timezone.utc)})
    return view


def vessel_target_card():
    """查看一艘选中船舶的来源、距离及外部提供的最近会遇数据，识别陈旧报告。

    点击或用左右键在同一目标的来源间切换，Esc 返回。新目标未带预测时立即清除旧预测区。

    CPA/TCPA 仅展示上游结果。无预测、已过最近点、零值分开。
    """
    from InstructionX_UIKit.components import VesselTargetCard

    view = VesselTargetCard()
    view.resize(580, 250)
    view.set_config(time_unit="min", bearing_ref="T", digits=2, sources=("AIS", "TT"))
    def display(track_id, source):
        data = {"source": source, "track_id": track_id, "bearing": 42, "distance": 3.6, "age": 3}
        if source == "AIS":
            data.update(cpa=0.8, tcpa=720)
        view.set_data(data)

    view.source_selected.connect(display)
    display("V17", "AIS")
    return view


def six_pack():
    """让读者用固定表位扫读飞行状态，并在同一时刻核对姿态、速度和转弯。

    默认只读。按方向键移动表位焦点，回车放大当前表，按 Esc 返回原位。放大前后共用时间戳。

    固定相对表位。任一控件失效不挤占相邻位置。
    """
    from InstructionX_UIKit.components import FlightFrame, SixPack

    view = SixPack()
    view.resize(960, 600)
    view.set_config(show_labels=True, zoomable=True)
    frame = FlightFrame(
        airspeed={"ias": 120},
        attitude={"pitch": 5, "roll": 15},
        baro_altitude={"altitude": 4500, "pressure_mode": "QNH", "pressure_setting": 1013},
        turn={"turn_indication": 0.6, "slip": 0.2, "turn_rate": 1.8},
        heading={"heading": 82, "selected_heading": 100, "reference": "M"},
        climb={"vertical_speed": 500, "selected_rate": 1000},
    )
    view.set_frame(frame)
    return view


def conning_display():
    """同时比较船首向、实际航迹和保持目标，结合双航速、转向率、舵角与水深观察船体响应。

    只读。点选罗盘标记或按左右键轮换查看方向来源，焦点随标记移动。点击模式栏只查看控制来源。

    同屏同时看清实测、选定值和指令。定位断流仅撤受影响通道。
    """
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import ConningDisplay, VesselFrame

    view = ConningDisplay()
    view.resize(960, 600)
    view.set_config(orientation="heading_up", show_order=True)
    view.set_frame(VesselFrame(
        heading={"heading": 84, "course_over_ground": 97, "heading_ref": "T", "course_ref": "T"},
        speed={"speed_over_ground": 8.4, "speed_through_water": 7.1,
               "sog_source": "GNSS", "stw_source": "LOG"},
        turn={"rate_of_turn": 12, "derived": False},
        rudder={"actual": 6, "ordered": 10, "rudder_id": "R1"},
        depth={"depth": 3.2, "reference": "transducer", "transducer_id": "TX1"},
        steering={"mode": "heading", "control_source": "驾驶台", "active_target": 90,
                  "target_type": "HDG_T", "feedback_at": datetime(2026, 1, 1, 14, 32, 8, tzinfo=timezone.utc)},
    ))
    return view


def primary_flight_display():
    """将姿态、空速、高度、升降率和方向合在一个视野内，便于对照同一帧的变化。

    只读。聚焦带尺可查看原始读数和质量。切换到六联表时保留回放位置，不允许拖动指针修改目标。

    回放暂停与六联表交叉比对。可选进近与模式栏不冒充基础数据。
    """
    from InstructionX_UIKit.components import FlightFrame, PrimaryFlightDisplay

    view = PrimaryFlightDisplay()
    view.resize(960, 600)
    view.set_config(show_slip=True, heading_span=100, show_pressure=True)
    frame = FlightFrame(
        airspeed={"ias": 120},
        attitude={"pitch": 5, "roll": 15},
        baro_altitude={"altitude": 4500, "pressure_mode": "QNH", "pressure_setting": 1013},
        turn={"turn_indication": 0.6, "slip": 0.2, "turn_rate": 1.8},
        heading={"heading": 82, "selected_heading": 100, "reference": "M"},
        climb={"vertical_speed": 500, "selected_rate": 1000},
    )
    view.set_frame(frame)
    return view


def hsi():
    """从航向、航道线和偏差杆之间的相对位置看清导航源给出的偏离量。

    只读。聚焦航道或悬停偏差杆时展开满偏量、单位及导航源。切回简图保留当前数据源。

    切换来源同步刷新标识和灵敏度。偏差失效时仍可保留有效航向。
    """
    from InstructionX_UIKit.components import HSI

    view = HSI()
    view.resize(600, 310)
    view.set_config(dot_count=2, show_course_tail=True)
    view.set_data({"heading": 82, "course": 100, "source": "VOR1", "deviation": 2,
                   "full": 10, "unit": "deg", "flag": "TO", "reference": "M"})
    return view


def flight_mode_annunciator():
    """逐轴区分正在引导飞机的模式和等待截获的模式，核对自动驾驶接通状态。

    只读。外部模式切换时短暂框选变化的单元格，减少动态效果时保留静态边框。聚焦可读全称。

    同一轴生效与预位可并列，事件更新不借按钮颜色推测。
    """
    from InstructionX_UIKit.components import FlightModeAnnunciator

    view = FlightModeAnnunciator()
    view.resize(630, 186)
    view.set_config(highlight_ms=2500, show_armed=True)
    view.set_data({"thrust": "SPD", "lateral": "HDG", "vertical": "VS", "ap": "AP1",
                   "lat_arm": "LOC", "vert_arm": "GS"})
    return view


def engine_cluster():
    """并排比较多台发动机在相同阶段的转速、排气温度和滑油压力。

    点击发动机编号或用左右键选列。框线跟随选择，回车显示该台的限制区间与传感器状态。

    不同发动机通道不交换，单台传感器失效不影响邻组。
    """
    from InstructionX_UIKit.components import EngineCluster

    view = EngineCluster()
    view.resize(590, 310)
    view.set_config(limits={"n1": (0, 100), "egt": (0, 775), "oil": (35, 85)}, columns=2)
    view.set_frame({"ids": ["L", "R"], "n1": [83.2, 82.8], "egt": [642, 639],
                    "oil": [58, 57], "phase": "CLB"})
    return view


def wind():
    """同时读出风从何处吹来、风速大小，以及读数所依据的风型和参照系。

    点击风型或用左右键选择已有的真风、视风通道。未接入的选项禁用并解释缺少的来源。

    切换真风和视风时同步换标签及数据。标明对地或对水。
    """
    from InstructionX_UIKit.components import Wind

    view = Wind()
    view.resize(520, 282)
    view.set_config(kind="true", digits=1)
    view.set_data({"winds": [
        {"kind": "true", "speed": 14.2, "from_angle": 315, "angle_ref": "T", "speed_ref": "water"},
        {"kind": "apparent", "speed": 17, "from_angle": 0, "angle_ref": "R", "speed_ref": "ground"},
    ]})
    return view


def current():
    """从水流去向和速度判断流动方向，核对测量来源及方位所用的北向基准。

    点击流向读数或按回车查看来源和方位基准。静流时收起方向箭头并保留零速。

    同屏风标来向、流标去向，不能仅靠颜色区分。
    """
    from InstructionX_UIKit.components import Current

    view = Current()
    view.resize(520, 282)
    view.set_config(show_streamlines=True, digits=1)
    view.set_data({"set_angle": 62, "drift": 1.8, "reference": "T", "source": "ADCP"})
    return view


def leg_progress():
    """核对当前航段的起终点、剩余航程和预计抵达时间，并区分两种方位。

    点击目标点或按回车预览航段详情。切换预览只改变选中项，活动航段以外部回报为准。

    换段清理旧预测，区分计划航向和当前位置到目标点的方位。
    """
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import LegProgress

    view = LegProgress()
    view.resize(606, 304)
    view.set_config(time_zone="UTC", distance_digits=1)
    arrival = datetime(2026, 1, 1, 15, 2, tzinfo=timezone.utc)
    view.set_data({"leg_id": "L03", "origin": "WP03", "target": "WP04",
                   "remaining": 4.2, "eta": arrival, "planned": 80, "bearing": 84,
                   "ref": "T", "fraction": .47})
    return view


def cross_track_error():
    """沿计划航行方向看清本船在航线哪一侧，以及横向距离占量程的比例。

    点击量程或用加减键调整显示范围。超出量程时船标停在边缘并显示实际偏距，航线保持不动。

    显示本船偏离航线的方向，避免读成需要转舵的方向。
    """
    from InstructionX_UIKit.components import CrossTrackError

    view = CrossTrackError()
    view.resize(580, 340)
    view.set_config(half_span=.5, unit="NM")
    view.set_data({"distance": .18, "side": "starboard", "leg_id": "L03"})
    return view


def propulsion_monitor():
    """对照各推进器接收的车令、实际转速与旋向，快速找出反馈异常的轴系。

    点击桨图或用左右键选择轴系，突出对应车令和反馈。回车查看详情，不改变车钟档位。

    独立监视各轴或吊舱，停转与传感器失效清楚分开。
    """
    from InstructionX_UIKit.components import PropulsionMonitor

    view = PropulsionMonitor()
    view.resize(644, 292)
    view.set_config(rpm_max=150, show_rotation=True)
    view.set_frame({"shafts": [
        {"id": "P1", "order": "前进半速", "speed": 94, "rotation": "ccw", "valid": True},
        {"id": "S1", "order": "前进半速", "speed": 96, "rotation": "cw", "valid": True},
    ]})
    return view


def target_selector():
    """在提交目标前对照实测、当前生效值与编辑草稿，追踪请求是否已经收到回执。

    方向键或拖拽调整本地草稿，Esc 取消。回车或点击提交后等候同一请求号的外部回执。单独运行时，示例宿主拒绝请求。

    取消不发请求。超时结果未知，过期回执不改实测或生效值。
    """
    from InstructionX_UIKit.components import TargetSelector

    view = TargetSelector()
    view.resize(600, 316)
    view.set_config(minimum=0, maximum=359, step=1, wrap=True, display_span=180)
    view.set_data({"active": 90, "draft": 105, "measured": 84, "unit": "deg",
                   "reference": "T", "state": "editing", "revision": 1, "mode": "HDG"})

    def receive(value, request_id):
        print("离线意图", value, request_id)
        report = dict(view.data())
        report.update(request_id=request_id, state="rejected", reason="离线示例")
        view.set_data(report)

    view.target_requested.connect(receive)
    return view


def alert_list():
    """按事件和来源查看告警优先级、出现顺序以及确认和解除进度，保留每次状态变化。

    上下键选事件，回车展开记录。选中确认按钮后只发出确认意图，收到宿主反馈才更新确认时间。

    确认与解除分列。失联不自动结案，快速恢复不吞事件。
    """
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import AlertList

    view = AlertList()
    view.resize(674, 326)
    view.set_config(sort_by="priority", show_cleared=True)
    def moment(minute, second):
        return datetime(2026, 1, 1, 14, minute, second, tzinfo=timezone.utc)

    view.set_data({"events": [
        {"id": "E27", "source": "GYRO 2", "level": "warning", "title": "航向数据过期",
         "raised": moment(26, 3), "state": "active"},
        {"id": "E18", "source": "GNSS 1", "level": "caution", "title": "定位精度降低",
         "raised": moment(23, 10), "ack": moment(23, 18), "state": "active"},
        {"id": "E11", "source": "BUS A", "level": "info", "title": "总线数据延迟",
         "raised": moment(11, 4), "ack": moment(11, 12), "cleared": moment(12, 30), "state": "cleared"},
    ]})

    def acknowledge(event_id):
        updated = [dict(row, ack=moment(27, 5)) if row["id"] == event_id else row
                   for row in view.data()["events"]]
        view.set_data({"events": updated})

    view.ack_requested.connect(acknowledge)
    return view


def gnss_status():
    """对照卫星几何分布、参与解算数量和精度，判断当前定位方式与外部完整性状态。

    只读。点选卫星或按方向键循环定位，突出其编号和参与状态。选择只改变详情，不调整接收机。

    低精度、推算定位与无定位有别。不可用坐标不回退到原点。
    """
    from InstructionX_UIKit.components import GnssStatus

    view = GnssStatus()
    view.resize(630, 344)
    view.set_config(show_sky=True, show_unused=True)
    sky = [{"id": k, "az": a, "el": e, "used": used} for k, a, e, used in (
        ("03", 51, 56, True), ("05", 310, 18, True), ("08", 345, 39, True),
        ("11", 90, 16, True), ("15", 160, 15, False), ("16", 129, 29, True),
        ("19", 260, 50, True), ("20", 187, 61, True), ("23", 331, 60, False),
        ("32", 242, 15, True),
    )]
    view.set_data({"fix": "3D", "used": 8, "accuracy": 1.8, "correction": "DGPS",
                   "integrity": "valid", "satellites": sky})
    return view


def source_status():
    """对照多个通道的来源、最后更新时间与失效原因，定位某项读数停止刷新的环节。

    点击一行或按上下键查看来源切换记录，回车展开异常原因。选择仅定位问题，不改变当前数据源。

    切换数据源时重建时序，迟到旧包不得重置有效期。
    """
    from InstructionX_UIKit.components import SourceStatus

    view = SourceStatus()
    view.resize(676, 320)
    view.set_config(age_span=6, show_previous=True)
    view.set_data({"channels": [
        {"key": "HDG", "device": "GYRO 2", "age": 3.8, "ttl": 2, "state": "stale",
         "reason": "未收到新样本", "previous": "GYRO 1"},
        {"key": "COG", "device": "GNSS 1", "age": .7, "ttl": 3, "state": "valid"},
        {"key": "STW", "device": "LOG 1", "age": 1.6, "ttl": 4, "state": "valid"},
        {"key": "DEPTH", "device": "ECHO 1", "age": .4, "ttl": 2, "state": "valid"},
    ]})
    return view


def replay_timeline():
    """让多组遥测沿同一时间轴同步回放，定位缺测段和事件，并确认游标时刻与播放速度。

    拖动先预览，松开只发送一次定位请求。左右键逐帧移动，空格请求暂停或继续，最终位置以宿主为准。

    所有面板共享一份回放时钟，跳转重置插值，离屏停止重绘。
    """
    from InstructionX_UIKit.components import ReplayTimeline

    view = ReplayTimeline()
    view.resize(690, 264)
    view.set_config(snap_to_events=True, show_gaps=True)
    view.set_data({"duration": 120, "cursor": 72, "rate": 1., "paused": True,
                   "tracks": ["HDG", "IAS", "ALT"], "markers": [20, 72, 102],
                   "gaps": [{"track": "HDG", "start": 32, "end": 43},
                            {"track": "IAS", "start": 87, "end": 105},
                            {"track": "ALT", "start": 14, "end": 22}]})
    view.playback_requested.connect(lambda action, value: print("回放意图", action, value))
    return view


def angle_of_attack():
    """结合当前襟翼构型和探头标定区间，检查迎角所在区段和剩余刻度。

    只读。悬停分段条或按 Tab 聚焦时显示当前标定单位及各段端点。无标定时读出原始量。

    角度与归一化比例分别设刻度。缺少机型标定时不绘制临界区。
    """
    from InstructionX_UIKit.components import AngleOfAttack

    view = AngleOfAttack()
    view.resize(534, 274)
    bands = [
        {"low": 0, "high": 9, "role": "success", "name": "区段一"},
        {"low": 9, "high": 13, "role": "warning", "name": "区段二"},
        {"low": 13, "high": 16, "role": "danger", "name": "区段三"},
    ]
    view.set_config(scale="degrees", calibration_id="FLAP 10", bands=bands)
    view.set_data({"angle": 7.5, "config_id": "FLAP 10", "probe": "AOA 1"})
    return view


def radio_altimeter():
    """读取无线电测高源给出的地表上方高度，确认读数是否落在可测范围内。

    只读。聚焦时附报测高源、量程及信号状态。超量程后隐藏测距端点，明确显示范围外。

    超出探测范围与零英尺明确区分。气压高度不可代填。
    """
    from InstructionX_UIKit.components import RadioAltimeter

    view = RadioAltimeter()
    view.resize(544, 258)
    view.set_config(range_ft=2500, show_ground=True)
    view.set_data({"height": 380, "sensor": "RA 1", "in_range": True})
    return view


def air_data_vector():
    """比较相同时间点的真空速、地速和风来向，读出逆风或侧风的影响。

    只读。聚焦风矢量时读出来向、北向基准和风速。无风且方向未定义时撤下方向箭头。

    同一侧风场景允许空速与地速不同。风向箭头明确来向约定。
    """
    from InstructionX_UIKit.components import AirDataVector

    view = AirDataVector()
    view.resize(570, 320)
    view.set_config(orientation="north_up", draw_aircraft=True)
    view.set_frame({"tas": 152, "gs": 141, "wind_from": 35, "wind_speed": 18,
                    "reference": "T", "heading": 82})
    return view


def course_deviation():
    """读取相对选定航道的横向偏差，区分向台、背台和无有效指示。

    只读。悬停偏差针或按 Tab 聚焦时展开每点偏差及当前单位。越界时在对应侧保留箭头。

    切换 VOR 和卫星导航源时同步更换偏差单位、满偏量和标志。
    """
    from InstructionX_UIKit.components import CourseDeviation

    view = CourseDeviation()
    view.resize(550, 216)
    view.set_config(dots_each_side=5, show_flag=True)
    view.set_data({"source": "VOR1", "course": 100, "deviation": 2, "full": 10, "unit": "deg", "flag": "TO"})
    return view


def dme_readout():
    """确认测距台的身份与斜距保持状态，并读取相对台站的接近率。

    只读。聚焦保持徽标时显示实际测距来源，识别码失效时不沿用上一台站的名称。

    选台变化时标注保留的测距源。不得将航路点水平距离标作斜距。
    """
    from InstructionX_UIKit.components import DmeReadout

    view = DmeReadout()
    view.resize(552, 254)
    view.set_config(distance_digits=1, show_closing=True)
    view.set_data({"station": "JEN", "slant": 12.4, "closing": 103, "hold": True, "source": "DME1"})
    return view


def com_tuner():
    """区分通信电台正在使用的信道和待用信道，辨认收听与发话状态。

    点击待用信道或用方向键预览。回车仅提交模拟交换意图，显示待确认。按 Esc 撤销编辑。

    保留信道标识末尾零。交换请求须等外部确认才改变使用中信道。
    """
    from InstructionX_UIKit.components import ComTuner

    view = ComTuner()
    view.resize(590, 236)
    view.set_config(channel_plan=["118.000", "118.025", "118.050", "123.450"], show_swap=True)
    view.set_data({"radio": "COM1", "active": "123.450", "standby": "118.000", "spacing": 25, "activity": "RX"})
    view.swap_requested.connect(lambda radio, value: print("交换意图", radio, value))
    return view


def nav_tuner():
    """核对导航接收机主备频率、收到的台站识别码和当前信号状态。

    点备频或用方向键逐档预览，回车发出模拟调谐请求。未获确认时，主用频率和台标均保持原样。

    主用频率变化后清除旧台标。调谐完成与有效识别分别表示。
    """
    from InstructionX_UIKit.components import NavTuner

    view = NavTuner()
    view.resize(608, 236)
    view.set_config(step_khz=50, decimals=2, range_mhz=(108., 117.95))
    view.set_data({"receiver": "NAV1", "active": 113.7, "standby": 110.3, "ident": "JEN", "status": "IDENT"})
    view.tune_requested.connect(lambda receiver, value: print("模拟调谐", receiver, value))
    return view


def transponder_panel():
    """检查应答机四位代码、工作模式和报告高度，识别临时识别指示状态。

    点数位或用左右键定位，输入零至七。回车只发出模拟代码请求，按 Esc 恢复最近的确认值。

    保留前导零并拒绝数字八和九。识别状态只跟随外部回报。
    """
    from InstructionX_UIKit.components import TransponderPanel

    view = TransponderPanel()
    view.resize(566, 226)
    view.set_config(show_reported=True, allow_preview=True)
    view.set_frame({"code": "0423", "mode": "ALT", "ident": False, "reported": 3400})
    view.code_requested.connect(lambda code: print("模拟应答代码", code))
    return view


def autoflight_selector():
    """在同一面板核对自动飞行各轴的实测量、已接受目标和编辑中的新数值。

    左右键选轴，上下键预览，或点击某列目标两侧。回车发送一次模拟意图，Esc 取消草稿。选择下方回执查看生效或拒绝。

    编辑值、系统已接受值和当前实测值分列。拒绝请求后撤销预览。
    """
    from InstructionX_UIKit.components import AutoflightSelector

    view = AutoflightSelector()
    view.resize(714, 288)
    view.set_config(alt_step_ft=100, heading_step=1, vs_step=100)
    view.set_frame({"ias": 112, "heading": 82, "alt": 3420, "vs": 650,
                    "sel_ias": 120, "sel_hdg": 100, "sel_alt": 5000, "sel_vs": 1000})
    view.target_requested.connect(lambda axis, value: print("目标意图", axis, value))
    return view


def flight_leg_progress():
    """核对活动航段的起止航路点、目标航迹、未飞距离和预计到达日期。

    点击终点或聚焦后按回车展开完整到达日期和时区。按 Esc 收起详情，航段选择保持不变。

    航段切换时同步刷新目标和距离。跨日到达标出日期变化。
    """
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import FlightLegProgress, Reading

    view = FlightLegProgress()
    view.resize(624, 236)
    view.set_config(time_zone="UTC", show_progress=True)
    eta = Reading(datetime(2026, 12, 25, 0, 8, tzinfo=timezone.utc),
                  sampled_at=datetime(2026, 12, 24, 23, 46, tzinfo=timezone.utc))
    view.set_data({"start": "AZURE", "end": "BIRCH", "track": 104, "remaining": 18.2,
                   "total": 52, "eta": eta, "reference": "M"})
    return view


def flight_trim():
    """按机型给出的中立点读取俯仰、横滚与偏航配平位置和偏移方向。

    只读。用上下键聚焦各轴，突出该轴的中立点及读数。悬停显示端点名称和量程，不可拖动调节。

    按机型标明抬头低头与左右方向。零刻度和中立区允许不同。
    """
    from InstructionX_UIKit.components import FlightTrim

    view = FlightTrim()
    view.resize(604, 252)
    view.set_config(axis_order=("pitch", "roll", "yaw"), span=100)
    view.set_data({"pitch": 24, "roll": -8, "yaw": 5, "neutral": [10, 0, 0]})
    return view


def turbine_speed():
    """按发动机和转子类型比较每根轴的转速百分比，识别各自的限值位置。

    只读。悬停限值或键盘聚焦转子时展开对应轴的参考转速与限制。重复选择可收起详情。

    按机型列出有效转子。允许超过百分之百且不裁掉超限数值。
    """
    from InstructionX_UIKit.components import TurbineSpeed

    view = TurbineSpeed()
    view.resize(564, 262)
    view.set_config(max_pct=110, decimals=1)
    view.set_data({"engine": "L", "rotors": ["N1", "N2"], "speeds": [83.2, 91.4],
                   "limits": [101, 103], "refs": [5000, 15000]})
    return view


def turbine_temperature():
    """查看选定发动机的测温位置、实时温度和当前运行阶段对应的允许上限。

    只读。聚焦限制线时显示对应运行阶段和测点。更换测点后重新载入适用量程及限制标记。

    不同测点单独标注。阶段改变时只更新适用限值和对应标记。
    """
    from InstructionX_UIKit.components import TurbineTemperature

    view = TurbineTemperature()
    view.resize(546, 294)
    view.set_config(max_c=1000, step_c=100, probe_ranges={"ITT": (900, 100)})
    view.set_data({"engine": "L", "probe": "EGT", "temperature": 642, "phase": "CLB", "limit": 860})
    return view


def engine_oil():
    """从同一发动机的两条尺度读取滑油压力和温度，核对各自的工作区间。

    点击压力单位或按空格切换压力显示。温度通道不受影响，聚焦任一刻度可查看工作区间。

    压力和温度独立越限或失效。更换压力单位同步转换区间端点。
    """
    from InstructionX_UIKit.components import EngineOil

    view = EngineOil()
    view.resize(594, 234)
    view.set_config(pressure_unit="psi", oil_bands={"pressure": (38, 82), "temperature": (56, 112)})
    view.set_frame({"engine": "L", "pressure": 58, "temperature": 87})
    return view


def fuel_consumption():
    """对比各发动机当前耗油率与同一计量起点以来的累计用油量。

    点发动机编号或按上下键选行，突出该台的流量与累计耗量。按 Esc 回到全机汇总，计量不中断。

    质量与体积换算须有密度。累计耗量不能直接替代油箱实测量。
    """
    from InstructionX_UIKit.components import FuelConsumption

    view = FuelConsumption()
    view.resize(616, 248)
    view.set_config(flow_max=1200, show_total=True)
    view.set_data({"ids": ["L", "R"], "flow": [840, 815], "used": [630, 615],
                   "unit": "kg", "elapsed": 2700})
    return view


def aircraft_fuel_system():
    """结合各油箱余量、可用燃油、泵和阀门反馈，检查当前供油路径。

    点击油箱或方向键聚焦节点，高亮相连管线并展开可用量。泵和阀符号只提供状态详情。

    单箱失效时总量注明不完整。阀门开启不自动判定燃油在流动。
    """
    from InstructionX_UIKit.components import AircraftFuelSystem

    view = AircraftFuelSystem()
    view.resize(636, 312)
    view.set_config(tank_capacity=(1600, 1600), layout="twin")
    view.set_frame({"ids": ["L", "R"], "fuel": [1180, 1120], "usable": [1160, 1100],
                    "pumps": [True, True], "crossfeed": "CLOSED", "flow": [True, True]})
    return view


def high_lift_devices():
    """对照手柄挡位和左右翼面行程，区分襟翼与缝翼正在移动或已到位。

    悬停翼面或按方向键选择位置，显示该侧实际角与运动状态。手柄只读，切换焦点不触发收放。

    指令挡位与实际位置分别绘制。左右不同步时保留两侧读数。
    """
    from InstructionX_UIKit.components import HighLiftDevices

    view = HighLiftDevices()
    view.resize(606, 308)
    view.set_config(sides=("L", "R"), unit="deg")
    view.set_data({"handle": "10", "flaps": [9, 8], "slats": [12, 12],
                   "moving": [True, True, False, False]})
    return view


def landing_gear():
    """在机体轮廓上核对各支起落架的锁定状态和舱门位置，找出过渡中的部件。

    只读。点击支柱或用方向键查看对应锁定反馈及舱门状态。未知或冲突时保留文字提示和编号。

    区分收上锁定、放下锁定、过渡和未知。未反馈时不显示已锁定。
    """
    from InstructionX_UIKit.components import LandingGear

    view = LandingGear()
    view.resize(648, 312)
    view.set_config(layout="tricycle", show_doors=True)
    view.set_data({"gear": ["N", "L", "R"], "locks": ["DOWN", "DOWN", "TRANSIT"],
                   "doors": ["SHUT", "SHUT", "OPEN"], "handle": "DOWN"})
    return view


def voyage_leg_table():
    """逐段核对航路点位置、计划航向和航程，区分正在执行与待审的航线版本。

    上下键或点击选择航路点，回车查看坐标和版本差异。浏览其他行时仍标明当前航段。

    编辑草稿时保持活动航段高亮。仅在宿主切换航线后更新生效版本。
    """
    from InstructionX_UIKit.components import VoyageLegTable

    view = VoyageLegTable()
    view.resize(694, 312)
    view.set_config(coord_format="dm", course_ref="T")
    view.set_data({"revision": "R07", "active": "WP04", "draft": "R08", "legs": [
        {"id": "WP03", "end": (37.791, -122.583), "course": 41, "length": 3.8},
        {"id": "WP04", "end": (37.8077, -122.4617), "course": 80, "length": 5.8},
        {"id": "WP05", "end": (37.7943, -122.3965), "course": 105, "length": 3.2},
        {"id": "WP06", "end": (37.7493, -122.3233), "course": 128, "length": 4.4},
    ]})
    return view


def wheel_over_indicator():
    """在进入弯道前区分转舵线与航路点，读出距转舵线的距离和剩余时间。

    点击或回车查看本次转向的计划半径和方向。过线后改为已通过，操作不会认可或执行转向。

    转舵线与航路点分别计距。过线后标明已通过，禁止倒计时回绕。
    """
    from InstructionX_UIKit.components import WheelOverIndicator

    view = WheelOverIndicator()
    view.resize(602, 294)
    view.set_config(show_tangent=True, unit="NM")
    view.set_data({"to_line": .08, "remaining": 24, "radius": 320, "turn": 60,
                   "passed": False, "waypoint": "WP04"})
    return view


def anchor_watch_plot():
    """查看船位相对已记录锚位的摆动范围，核对最近位置和外部越界状态。

    点击轨迹或用左右键查看历史点，按 Esc 返回最新位置。缩放只改视野，不能拖移锚位。

    定位中断时标记最后有效船位，保持原锚位，禁止自动重设圆心。
    """
    from datetime import datetime, timedelta, timezone
    from math import cos, radians, sin
    from InstructionX_UIKit.components import AnchorWatchPlot

    view = AnchorWatchPlot()
    view.resize(622, 346)
    view.set_config(north_up=True, trail_minutes=30)
    start = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)
    track = []
    for i in range(25):
        angle = radians(-106+6*i)
        scale = .00049+.00004*sin(i)
        track.append({"pos": (37.807+scale*cos(angle), -122.379+scale*1.27*sin(angle)),
                      "at": start+timedelta(minutes=i)})
    view.set_data({"anchor": (37.807, -122.379), "radius": 80, "track": track, "outside": False})
    return view


def docking_velocity():
    """分辨船舶整体的进退方向，以及船艏和船艉是否在向同一侧横移。

    点击测点或用上下键依次聚焦，突出对应箭头及测点名称。各通道只读，切换不影响速度基准。

    艏艉可向相反方向移动。缺失单个测点时仅隐藏对应箭头。
    """
    from InstructionX_UIKit.components import DockingVelocity

    view = DockingVelocity()
    view.resize(598, 314)
    view.set_config(positive="ahead_starboard", vector_scale=3)
    view.set_data({"surge": 18, "bow": 9, "stern": -5, "reference": "ground"})
    return view


def tunnel_thruster():
    """查看各侧推器的指令推力和实际反馈，判断推力方向是否一致以及设备是否可用。

    按上下键或点击设备编号查看单机状态，选中行突出显示。推力条只读，拖动不会发送指令。

    指令与反馈可异向。零推力、停机、故障与反馈丢失分别显示。
    """
    from InstructionX_UIKit.components import TunnelThruster

    view = TunnelThruster()
    view.resize(620, 256)
    view.set_config(positive="starboard", show_order=True)
    view.set_data({"units": [
        {"id": "B1", "ordered": 55, "actual": 42, "state": "READY"},
        {"id": "S1", "ordered": -40, "actual": -30, "state": "READY"},
    ]})
    return view


def engine_order_telegraph():
    """核对来自驾驶台的车令与机舱最近一次回令是否一致，并看清各自的发生时刻。

    只读。点击车令或回令，或按左右键切换详情，显示控制站与时间。选择档位不会发出应答。

    新车令到达时旧回令保留原时间。应答不代表主机已达到目标转速。
    """
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import EngineOrderTelegraph

    view = EngineOrderTelegraph()
    view.resize(624, 296)
    view.set_config(steps=("FULL", "HALF", "SLOW", "STOP", "ASTERN"), time_zone="UTC")
    view.set_texts({"step.FULL": "前进全速", "step.HALF": "前进半速", "step.SLOW": "前进慢速",
                    "step.STOP": "停车", "step.ASTERN": "倒车"})
    view.set_data({"station": "驾驶台", "order": "HALF", "ordered_at": datetime(2026, 12, 1, 14, 32, 8, tzinfo=timezone.utc),
                   "reply": "SLOW", "replied_at": datetime(2026, 12, 1, 14, 31, 49, tzinfo=timezone.utc)})
    return view


def marine_engine_vitals():
    """快速比较同一台主机的滑油压力、油温与冷却液温度，识别接近限值的项目。

    点击或用上下键逐行查看上下限与测量来源，选中行高亮。切换主机后旧机组详情自动收起。

    切换主机时同步更换限值和读数，单个传感器异常不影响其他通道。
    """
    from InstructionX_UIKit.components import MarineEngineVitals, Reading

    view = MarineEngineVitals()
    view.resize(622, 300)
    view.set_config(show_bounds=True, show_units=True)
    view.set_frame({"engine_id": "ME1", "channels": [
        {"name": "滑油压力", "value": Reading(380, unit="kPa", source="P1"), "unit": "kPa", "low": 250, "high": 500},
        {"name": "滑油温度", "value": 73, "unit": "°C", "low": 50, "high": 90},
        {"name": "冷却液温度", "value": 93, "unit": "°C", "low": 70, "high": 95},
    ]})
    return view


def tank_level_bank():
    """按油、水等介质分别核对每个舱柜的液位、实际容积和可用容量。

    点击舱号或用左右键选择舱柜，详情列出标定容量与来源。只有液位的舱柜隐藏容积填充。

    非规则舱体不可按高度线性换算容积。水舱与油舱分组汇总。
    """
    from InstructionX_UIKit.components import TankLevelBank

    view = TankLevelBank()
    view.resize(692, 320)
    view.set_config(group_by="fluid", show_level=True)
    view.set_data({"tanks": [
        dict(id="F01", fluid="燃油", level=1.8, volume=18, capacity=30, source="LT01"),
        dict(id="F02", fluid="燃油", level=1.35, volume=14, capacity=30, source="LT02"),
        dict(id="FW1", fluid="淡水", level=2.16, volume=21, capacity=25, source="LT03"),
        dict(id="FW2", fluid="淡水", level=.98, volume=10, capacity=25, source="LT04")]})
    return view


def marine_inclinometer():
    """查看当前船体向哪一舷倾斜，比较观测窗内两侧最大横摇幅度和横摇周期。

    点击峰值或用左右键选择舷侧，显示观测时段和对应峰值。切换焦点不会清除峰值或重置零点。

    瞬时角与两侧峰值分别标记。周期缺失时保留有效横倾角。
    """
    from InstructionX_UIKit.components import MarineInclinometer

    view = MarineInclinometer()
    view.resize(566, 308)
    view.set_config(positive="starboard", span=30)
    view.set_data(dict(heel=8, port_peak=11, starboard_peak=14, period=9.6, window=300))
    return view


def sailing_vmg():
    """查看航速投影到风轴或目标方向后的有效分量，判断是在接近还是远离目标。

    点击模式或用左右键选择向风与向标视图。缺失相应目标时禁用该选项，切换不改变导航目标。

    切换向风与向标模式时同步变更标签和数值，保留负值表示远离。
    """
    from InstructionX_UIKit.components import SailingVmg

    view = SailingVmg()
    view.resize(568, 324)
    view.set_config(kind="waypoint", show_projection=True)
    view.set_data({"modes": [
        dict(kind="waypoint", vmg=6.4, speed=8, delta=36.9, target="WP4", source="SOG"),
        dict(kind="wind", vmg=-4, speed=8, delta=-120, target="TWD", source="STW")]})
    return view


def heading_source_monitor():
    """查看主用和备用罗经的航向读数，判断哪些来源能够对齐比较以及相差多少。

    点击或用上下键选择来源查看采样时刻和质量。更换查看行不会切换主用罗经，不可比时列明原因。

    仅在基准一致且时间对齐时显示角差。主用源失效不擅自切换。
    """
    from InstructionX_UIKit.components import HeadingSourceMonitor

    view = HeadingSourceMonitor()
    view.resize(656, 334)
    from datetime import datetime, timezone
    at = datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc)
    view.set_config(span=5, max_skew_ms=500)
    view.set_data(dict(primary="GYRO1", sources=[
        dict(id="GYRO1", heading=359, ref="T", at=at, quality="valid"),
        dict(id="GYRO2", heading=1, ref="T", at=at.replace(microsecond=350000), quality="valid"),
        dict(id="GNSS", heading=358, ref="T", at=at, quality="valid"),
        dict(id="MAG", heading=352, ref="M", at=at, quality="valid")]))
    return view


def vertical_profile():
    """沿活动航路或当前航迹查看前方地形、飞机高度与航路点约束在垂直方向上的关系。

    拖动或左右键平移剖面游标，联动航图中的对应点。切换航路和航迹时重置距离起点。

    标明剖面基线，缺口保持空白，不跨空白拼接地形。
    """
    from InstructionX_UIKit.components import VerticalProfile

    view = VerticalProfile()
    view.resize(680, 324)
    view.set_config(range_nm=40, show_path=True)
    view.set_data(dict(distance=list(range(0,41,2)),
        terrain=[2300,1750,2100,1900,2880,3200,4100,3840,4200,3150,None,1950,2580,
                 2840,4030,3800,4490,3300,3080,1840,2300],
        path=[6200]*9+[6100,6030,5950,5900,5820,5760,5700,5450,5200,4960,4800,4600],
        own_alt=6200, constraints=[dict(at=16,alt=6200),dict(at=30,alt=5700)],
        datum="MSL", basis="route"))
    return view


def aviation_map_view():
    """在航空移动地图上核对本机位置、活动航段、目标点和数据库周期，作为导航显示的底图。

    拖动或方向键平移，Home 跟随本机。按 N、H、T 切朝向，点击航段或用翻页键检查。图面为离线旧金山湾统计区示意。

    示意图源为美国人口普查局 2022 年公开数据。飞行轨迹由 Demo 模拟，实际使用请注入自己的图源。
    """
    from InstructionX_UIKit.components import AviationMapView
    from demo.instruments.map_provider import BayProvider

    view = AviationMapView()
    view.resize(664, 410)
    view.set_provider(BayProvider(view))
    view.set_config(orientation="track", range_nm=18)
    view.set_view_state(dict(surface_id="SF Bay", own=(37.775,-122.354), track=82, heading=86,
                             flight_plan=[(37.62,-122.655),(37.754,-122.533),
                                          (37.798,-122.151),(37.977,-122.06)],
                             active_leg=1, cycle="2022", fix="GNSS"))
    return view


def nautical_chart_view():
    """承载海图引擎的视图，将本船、活动航线和外部标绘对象放在统一地理参考下。

    聚焦后用方向键或拖动平移，滚轮或加减键缩放，Home 恢复跟船。点击查坐标，Esc 取消查看，回车查看字段。

    示例用旧金山湾的公开统计区外环展示视口配准。本船及航线为模拟，图面不是航海资料，禁止用于导航。
    """
    from InstructionX_UIKit.components import NauticalChartView
    from demo.instruments.map_provider import BayProvider

    view = NauticalChartView()
    view.resize(684, 420)
    view.set_provider(BayProvider(view))
    view.set_config(orientation="north",follow=True)
    view.set_view_state(dict(surface_id="SF Bay", center=(37.789,-122.428), scale=510000,
                             projection="Mercator",revision=8, own=(37.789,-122.354),heading=41,track=48,
                             route=[(37.695,-122.412),(37.789,-122.354),(37.846,-122.329),
                                    (37.898,-122.402),(37.82,-122.493),(37.818,-122.62)]))
    return view


def chart_coverage():
    """对照当前视口与可用海图的编绘比例尺、版本、更新日期和覆盖范围。

    点当前图幅或回车查看来源和更新日期。按方向键切换光标，回车请求新图幅。用下方场景模拟图源回填。

    版次与图幅号均为模拟元数据，空白斜纹表示无覆盖。切换比例不增加资料精度。
    """
    from datetime import datetime,timezone
    from InstructionX_UIKit.components import ChartCoverage,DataMap,FrameMeta

    view = ChartCoverage()
    view.resize(624,282)
    view.set_data(DataMap(cell_id="D-24", edition="03", updated=datetime(2026,4,18,8,tzinfo=timezone.utc),
                          compiled_scale=500000, view_scale=250000, coverage="partial",
                          cells=[["D-23","D-24"],["D-35",""]],meta=FrameMeta(source="SIM")))
    return view


def radar_status_bar():
    """把雷达设备的模式和参数回读集中显示，区分画面缩放与设备采集量程。

    在交互示例勾选允许模拟编辑。Tab 切换参数，方向键或鼠标编辑，回车提交，Esc 取消草稿。选择模拟回执查看结果。

    右侧为设备回读，底部为待确认值。接收仅表示收到请求。所有设置只在 Demo 内模拟。
    """
    from InstructionX_UIKit.components import RadarStatusBar

    view = RadarStatusBar()
    view.resize(628, 278)
    view.set_config(profile="marine", editable=False)
    view.set_data(dict(device="RAD-2",mode="SIM",range=6,gain="AUTO",sea=28,rain=12,revision=9))
    view.setting_requested.connect(lambda key,value,rev: print("本地设置请求",key,value,rev))
    return view


def echo_sounder():
    """按采样时间查看水下回波随深度的分布，辨别底部回波、悬浮反射和数据中断。

    点击或拖动查列，左右键查时间，上下键查深度。空格冻结本地画面，再切换同源样本并按空格跳至最新。

    时间向右、深度向下，斜纹为无覆盖。趋势场景只接收单值水深，不推算水底位置。
    """
    from datetime import datetime, timedelta, timezone
    from math import sin
    from random import Random
    from InstructionX_UIKit.components import EchoSounder

    view = EchoSounder()
    view.resize(692, 346)
    view.set_config(window_s=60, auto_range=True)
    start = datetime(2026,4,18,8,20,tzinfo=timezone.utc)
    at = [start+timedelta(seconds=i/4) for i in range(241)]
    depth = [r/8 for r in range(121)]
    rng = Random(13)
    bottom = [9.2+1.9*sin(i/17)+.5*sin(i/5) for i in range(len(at))]
    echo = []
    for d in depth:
        row = []
        for v in bottom:
            level = 4 if d>v+.7 else 3 if d>v else 2 if d>v-.3 else int(rng.random()<.036 or d<.6)
            row.append(level)
        echo.append(row)
    view.set_echo_frame(dict(sensor="TX-1",at=at,depth=depth,strength=echo,
                             valid=[not 86<i<102 for i in range(len(at))],datum="TX"))
    return view


def navigation_display():
    """在自机周围核对当前航段、下一航点、航向和量程，识别气象与交通叠加信息。

    点地图或用方向键查看航点，回车显示坐标。滚轮或加减键改量程，H、N、T 切航向、北向与航迹向上。

    海湾轮廓仅作示意，航线、回波和目标由 Demo 模拟。查看航点不改变活动航段。
    """
    from datetime import datetime,timezone
    from InstructionX_UIKit.components import NavigationDisplay, FrameMeta, EchoFrame, ViewState
    from demo.instruments.map_provider import BayProvider

    view = NavigationDisplay()
    view.resize(890,444)
    view.set_provider(BayProvider(view))
    view.set_config(orientation="heading_up", range_nm=18, show_traffic=True)
    nav = ViewState(surface_id="SF Bay", own=(37.775,-122.388), track=82, heading=70,
                    flight_plan=[(37.753,-122.427),(37.795,-122.224),(37.89,-122.089)],
                    active_leg=0, cycle="2022",fix="GNSS",meta=FrameMeta(source="FMS 1"))
    leg = dict(start="AZURE", end="BIRCH",track=82,remaining=7.9,total=10,reference="T",
               eta=datetime(2026,4,18,8,31,tzinfo=timezone.utc))
    echo = [[sum(min((b-11)**2+(g-37)**2,(b-51)**2+(g-35)**2)<r for r in (48,22,7))
             for g in range(48)] for b in range(64)]
    wx = EchoFrame(scan_id="W1",range=18,sector=[-65,65],intensity=echo,
                   valid=[[True]*48 for _ in echo],mode="WX",tilt=1,gain="AUTO",meta=FrameMeta(source="WX 1"))
    reports = dict(source="ADS-B",traffic=[
        dict(id="T20",bearing=43,range=9,relative_alt=800,trend="up",state="TA"),
        dict(id="T24",bearing=None,range=12,relative_alt=-400,trend="level",state="TA")])
    view.set_frame(dict(map_data=nav,leg=leg,heading=dict(heading=70,reference="T"),radar=wx,
                        traffic=reports,waypoint_ids=["AZURE","BIRCH","CEDAR"]))
    return view


def engine_alert_display():
    """按发动机编号比较推力相关转速和温度，结合运行阶段查看外部告警及确认情况。

    点表盘或用左右键选发动机，空格看限制。用上下键选择告警，回车打开记录，Esc 收起。

    首行固定最高优先事件。打开记录不代表确认或解除。限制与告警均由 Demo 输入。
    """
    from datetime import datetime, timezone, timedelta
    from InstructionX_UIKit.components import EngineAlertDisplay

    view = EngineAlertDisplay()
    view.resize(864,368)
    view.set_config(engine_count=2,primary="N1",secondary="EGT",
                    limits={"n1":(0,96),"egt":(0,780),"oil":(38,88)})
    at = datetime(2026,4,18,8,20,tzinfo=timezone.utc)
    pair = dict(ids=["L","R"],n1=[82.5,81.7],egt=[684,692],oil=[58,56],phase="CLB")
    events = [
        dict(id="A24",source="PACK 1",level="caution",title="一号引气通道",raised=at,
             ack=at+timedelta(seconds=5),state="active"),
        dict(id="W13",source="ENG 2",level="warning",title="二号滑油压力信号",
             raised=at+timedelta(seconds=10),state="active"),
        dict(id="I07",source="ICE",level="info",title="防冰已接通",raised=at,
             ack=at,cleared=at+timedelta(seconds=21),state="cleared")]
    view.set_frame(dict(engines=pair,phase="CLB",alerts=dict(events=events)))
    return view


def bridge_display():
    """把同一目标在雷达、海图和目标卡中的位置联动起来，同时保留本船操纵数据与告警。

    点击任一图中的目标，或按上下键遍历。左右键选择视口，回车显示更多本船读数，Esc 清除选中。

    海图只使用旧金山湾局部公开统计区轮廓。所有船位、目标、回波和告警均为模拟，禁止用于导航。
    """
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import BridgeDisplay, VesselFrame
    from demo.instruments.map_provider import BayProvider

    view = BridgeDisplay()
    view.resize(1080,486)
    view.set_provider(BayProvider(view))
    stamp = datetime(2026,4,18,8,20,tzinfo=timezone.utc)
    own = (37.806,-122.377)
    ship = VesselFrame(heading=dict(heading=84,course_over_ground=97,heading_ref="T",course_ref="T"),
                       speed=dict(speed_over_ground=8.4,speed_through_water=7.1,sog_source="GNSS",stw_source="LOG"),
                       turn=dict(rate_of_turn=12,derived=False),rudder=dict(actual=6,ordered=10,rudder_id="R1"),
                       depth=dict(depth=3.2,reference="transducer",transducer_id="TX1"),
                       steering=dict(mode="heading",control_source="驾驶台",active_target=90,
                                     target_type="HDG_T",feedback_at=stamp))
    radar = dict(scan_id="S8",range=6,heading=84,reference="T",own=own,
                 intensity=[[int(81<b<105 and 31<g<35+(b%4)) for g in range(40)] for b in range(120)],
                 valid=[[True]*40 for _ in range(120)])
    tracks = dict(source="AIS",tracks=[
        dict(id="T17",pos=(37.851,-122.327),course=39,speed=12,age=3,state="live"),
        dict(id="T09",pos=(37.749,-122.372),course=125,speed=9,age=4,state="live"),
        dict(id="T21",pos=(37.83,-122.444),course=270,speed=3,age=21,state="lost")])
    chart = dict(surface_id="SF Bay",center=own,own=own,scale=300000,revision=4,
                 projection="Mercator",heading=84,route=[(37.722,-122.395),own,(37.855,-122.281)])
    alerts = dict(events=[dict(id="C1",source="GYRO 2",level="caution",title="备用航向源中断",
                               raised=stamp,state="active")])
    view.set_frame(dict(conning=ship,radar=radar,chart=chart,tracks=tracks,selected="AIS:T17",alerts=alerts))
    return view


def flight_control_surfaces():
    """检查不同操纵面的指令偏角及实测偏角，识别偏差方向和不可用通道。

    点击操纵面或按上下键选行，机形与数据行同步高亮。按回车展开该通道来源，无法拖动翼面。

    左右副翼与扰流板独立变化。通道失效时不镜像另一侧读数。
    """
    from InstructionX_UIKit.components import FlightControlSurfaces, Reading

    view = FlightControlSurfaces()
    view.resize(664, 308)
    view.set_config(layout="fixed_wing", positive="trailing_down")
    view.set_frame(dict(ids=["AIL L", "AIL R", "ELEV", "SPL"], ordered=Reading([6, -6, 2, 0], source="FCC"),
                        actual=Reading([5, -6, 2, 0], source="LVDT"), available=[True]*4))
    return view


def cabin_pressure():
    """同时读取座舱高度、座舱升降率与内外压差，分辨客舱压力变化的方向。

    只读。聚焦时依次播报座舱高度、升降方向和压力差，按 Tab 离开。零升降率时收起箭头。

    座舱高度和飞机高度用不同标签。零压差与压力数据缺失分开。
    """
    from InstructionX_UIKit.components import CabinPressure

    view = CabinPressure()
    view.resize(580, 248)
    view.set_config(psi_scale=(-1, 10), show_rate_arrow=True)
    view.set_frame(dict(cabin_alt=6200, cabin_rate=240, differential=6.8))
    return view


def aircraft_hydraulics():
    """按液压回路追踪油量、泵源、隔离阀位置与实际压力之间的关系。

    点击回路或用上下键切换高亮路径。聚焦泵或阀门只展开状态来源，不改变任何部件位置。

    按回路追踪各自供压状态。泵指令接通不代表已经建立压力。
    """
    from InstructionX_UIKit.components import AircraftHydraulics, Reading

    view = AircraftHydraulics()
    view.resize(646, 288)
    view.set_config(scale_psi=3500, show_isolation=True)
    view.set_frame(dict(circuits=["A", "B"], pressure=Reading([3010, 2960], source="PT"),
                        fluid=[84, 79], pump=Reading(["ENG", "ELEC"], source="P1"),
                        valve=Reading(["OPEN", "OPEN"], source="V1")))
    return view


def aircraft_electrical():
    """沿电源与汇流条的连接关系查看带电状态，区分供电源和联络接触器。

    点击母线或键盘聚焦节点，高亮上游连接并展示电压、电流和频率。触点图标只读，无法合闸。

    交直流通道分别标注。接触器位置未知时禁止绘制确定供电路径。
    """
    from InstructionX_UIKit.components import AircraftElectrical

    view = AircraftElectrical()
    view.resize(636, 300)
    view.set_config(topology="dual_ac", bus_ids=("AC1", "AC2"))
    view.set_frame(dict(sources=["G1", "G2"], volts=[115, 116], amps=[62, 57],
                        freq=[400, 400], contacts=["CLOSED", "CLOSED"], tie="OPEN", buses=["ON", "ON"]))
    return view


def ice_protection():
    """从机体分区辨认已选择的防护、实际工作状态和独立结冰探测信息。

    点击分区或用上下键定位，展开加热或周期除冰的反馈详情。聚焦探测标志只查看探头状态。

    区分防冰加热和周期除冰。开启防护不能清除独立结冰探测状态。
    """
    from InstructionX_UIKit.components import IceProtection, Reading

    view = IceProtection()
    view.resize(686, 324)
    view.set_config(layout="twin", show_detector=True)
    view.set_frame(dict(zones=["WING", "ENG L", "ENG R", "PITOT"], selected=[True]*4,
                        status=Reading(["CYCLE", "ON", "ON", "HEAT"], source="ICE CTRL"),
                        ice=Reading("DETECTED", source="ICE 1")))
    return view


def load_factor():
    """读取机体法向瞬时过载，并对照当前统计时间窗内出现过的正负峰值。

    只读。聚焦或悬停峰值线显示统计时长和对应极值。回放时间窗变化后重新读取两端标记。

    回放跳转后按当前片段重载峰值。负过载不取绝对值。
    """
    from InstructionX_UIKit.components import LoadFactor

    view = LoadFactor()
    view.resize(550, 312)
    view.set_config(scale=(-3, 6), show_peaks=True)
    view.set_data(dict(normal_g=1.3, min_g=-.4, max_g=2.6, window=60))
    return view


def air_temperature():
    """在统一温标上比较外气温、静温与总温，并能查到相应的探头通道。

    点击一行或按上下键切换测点，按空格让三个通道及标尺一起切换摄氏或华氏温度。

    总温和静温分别标注。某一测量缺失时不套用另一读数。
    """
    from InstructionX_UIKit.components import AirTemperature

    view = AirTemperature()
    view.resize(636, 280)
    view.set_config(unit="C", scale=(-50, 20))
    view.set_data(dict(oat=-18, sat=-20, tat=-6, probes=["T1", "ADC1", "T2"]))
    return view


def radio_magnetic_indicator():
    """把两座导航台的方位投到同一旋转罗盘上，比较它们相对机头的方向。

    点击台标或用上下键切换高亮通道，保留另一支针及台标。聚焦时读出接收机和方位基准。

    相对方位转换须有同基准航向。一路失锁仅撤相应指针。
    """
    from InstructionX_UIKit.components import RadioMagneticIndicator

    view = RadioMagneticIndicator()
    view.resize(576, 326)
    view.set_config(needle_styles=("single", "double"))
    view.set_data(dict(heading=82, bearings=[46, 132], stations=["KQ", "JEN"],
                       sources=["ADF1", "VOR2"], reference="M"))
    return view


def navigation_performance():
    """在当前航段的同一距离尺度上比较所需与实际导航性能，核对监视状态。

    只读。悬停航段或按 Tab 聚焦后读出标识、两项性能和监视状态。切换航段时清空未更新的比较条。

    航段切换时成对更新。缺少实际性能时不推断满足要求。
    """
    from InstructionX_UIKit.components import NavigationPerformance

    view = NavigationPerformance()
    view.resize(554, 238)
    view.set_config(scale_nm=.5, digits=2)
    view.set_data(dict(leg="AZURE-BIRCH", rnp=.3, anp=.08, monitor="ACTIVE"))
    return view


def audio_selector():
    """对照发射话筒的选路、多路监听与实际接收活动，检查内话的隔离范围。

    方向键移动焦点，空格切换监听草稿。回车仅提交模拟选择，实际监听灯等待外部反馈后变化。

    可同时监听多路。发射选择、接收活动和静音分别指示。
    """
    from InstructionX_UIKit.components import AudioSelector

    view = AudioSelector()
    view.resize(632, 316)
    view.set_config(channels=("COM1", "COM2", "NAV1"), show_volume=True)
    view.set_frame(dict(mic="COM1", monitors=["COM1", "NAV1"], receiving=["NAV1"],
                        isolation="CREW", volume=65))
    return view


def autothrottle_status():
    """辨别自动油门处于预位还是已接通，并按当前模式读取速度或推力目标。

    只读。点击发动机标签或左右键切换查看对象，当前台高亮。脱开后撤去目标，保留实测量。

    速度控制与推力控制更换目标标签。脱开后不保留有效目标线。
    """
    from InstructionX_UIKit.components import AutothrottleStatus

    view = AutothrottleStatus()
    view.resize(632, 270)
    view.set_config(range_pct=110, show_actual=True, speed_max=320)
    view.set_data(dict(state="ENGAGED", mode="N1", unit="%", targets=[85, 85],
                       actual=[83.2, 82.8], ids=["L", "R"]))
    return view


def shaft_torque():
    """读取动力轴输出扭矩，在有额定参考值的情况下查看当前负载比例。

    点击单位或按空格切换扭矩与额定比例。参考值缺失或无效时禁用切换，并展示原因。

    无额定基准时禁止在绝对扭矩与百分比间换算。保留原始单位。
    """
    from InstructionX_UIKit.components import ShaftTorque

    view = ShaftTorque()
    view.resize(560, 326)
    view.set_config(unit="N*m", max_nm=2500)
    view.set_data(dict(shaft="P1", torque_nm=1680, rated_nm=2100, limit_nm=2200))
    return view


def piston_power():
    """在同一画面观察活塞发动机转速及进气歧管绝对压力的对应关系。

    只读。点击表面或用左右键聚焦一项以查看机型区间。另一项保持更新，按 Esc 返回双表。

    绝对压力须与增压表压区分。转速信号失效不影响进气读数。
    """
    from InstructionX_UIKit.components import PistonPower

    view = PistonPower()
    view.resize(592, 342)
    piston_bands = {
        "speed": [dict(name="示例转速", low=1800, high=2600, role="success")],
        "map_inhg": [dict(name="示例压力", low=23, high=29, role="success")],
    }
    view.set_config(rpm_max=3000, map_max=40, bands=piston_bands)
    view.set_frame(dict(engine="E1", speed=2340, map_inhg=24.6))
    return view


def cylinder_temperatures():
    """按气缸编号比较缸头与排气温度分布，定位当前热点和记录峰值。

    点击柱或用左右键选择气缸，竖向高亮贯穿两组温度。聚焦缺测列时报告具体故障探头。

    按气缸身份固定列序。坏探头保留空列，两个温标各有图例。
    """
    from InstructionX_UIKit.components import CylinderTemperatures

    view = CylinderTemperatures()
    view.resize(642, 324)
    view.set_config(cht_max=250, egt_max=900, peak_channel="EGT")
    view.set_data(dict(cyl=[1, 2, 3, 4], cht=[173, 189, 166, 176],
                       egt=[715, 742, 708, 732], peaks=[732, 761, 723, 740]))
    return view


def keel_clearance_profile():
    """在航程剖面上定位预测净空最小的区段，判断其距本船多远、对应哪个时刻。

    移动光标或用左右键逐点查看净空预测，按 Home 返回起点。跳至缺测区时明确显示无预测。

    曲线在缺测区间断开。区分前方预测净空与船底当前测深。
    """
    from datetime import datetime, timedelta, timezone
    from InstructionX_UIKit.components import KeelClearanceProfile

    view = KeelClearanceProfile()
    view.resize(618, 306)
    issued = datetime(2026, 6, 12, 14, 20, tzinfo=timezone.utc)
    levels = [3.4, 3.1, 3.3, 2.9, 2.2, 1.4, 1.8, 2.1, None, 2.5, 2.8, 3.2]
    rows = [dict(along=i*.4, clearance=v, at=issued+timedelta(minutes=5*i)) for i, v in enumerate(levels)]
    view.set_config(show_minimum=True, time_zone="UTC")
    view.set_data(dict(profile=rows, issued_at=issued))
    return view


def berth_approach():
    """分别核对船艏和船艉距泊位的垂直距离，判断哪一端正在靠近或离开岸线。

    点击艏艉标记或按上下键切换测点，突出对应距岸线。画面随外部泊位侧别变化，不发出操纵指令。

    换舷后核对两测点、距离及箭头。不可把船体横移直接当作靠近速率。
    """
    from InstructionX_UIKit.components import BerthApproach

    view = BerthApproach()
    view.resize(608, 292)
    view.set_config(positive="closing", digits=1)
    view.set_data(dict(side="starboard", bow_gap=8.4, stern_gap=10.2, bow_rate=6, stern_rate=-2))
    return view


def propeller_pitch():
    """比较轴系桨距设定和实测桨距，识别零螺距以及前进与倒车区间。

    点击或按左右键查看指定轴的桨距，切换时同时更新单位和量程。表针只读，不接受拖拽调节。

    正倒车方向按设备定义。桨距归零时仍允许同轴转速非零。
    """
    from InstructionX_UIKit.components import PropellerPitch

    view = PropellerPitch()
    view.resize(592, 286)
    view.set_config(limits=(-100, 100), positive="ahead", shaft_ids=("P1", "S2"))
    view.set_data(dict(shaft_id="P1", ordered=60, actual=46, unit="%", zero=0))
    return view


def shaft_power():
    """在同一轴号下核对转速、扭矩和实测功率，识别方向变化或单路数据缺失。

    点击测点或用方向键切换聚焦读数，查看采样质量和时间。传感器离线时仅对应位置出现缺测。

    各轴分别保留符号与量纲。缺一路数据时禁止自动补零或计算合计。
    """
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import Reading, ShaftPower

    view = ShaftPower()
    view.resize(618, 278)
    stamp = datetime(2026, 6, 12, 14, 20, tzinfo=timezone.utc)
    view.set_config(show_sign=True, torque_digits=1)
    view.set_data(dict(shaft_id="S2", speed=Reading(120, source="RPM", sampled_at=stamp),
                       torque=Reading(42.5, source="TQ", sampled_at=stamp),
                       power=Reading(534, source="PWR", sampled_at=stamp)))
    return view


def marine_fuel_endurance():
    """查看当前耗油、可用油量及外部估算的可航时间和航程，确认航速基准。

    点击预测区或回车查看估算基准。来源停更时标明过期，继续显示仍有效的油量与耗油率。

    油耗为零时不显示无限续航。航程预测注明使用对水或对地航速。
    """
    from InstructionX_UIKit.components import MarineFuelEndurance

    view = MarineFuelEndurance()
    view.resize(614, 246)
    view.set_config(show_capacity=True, digits=1)
    view.set_data(dict(flow=120, available=3600, capacity=6000, hours=30, range_nm=270, speed_ref="SOG"))
    return view


def marine_switchboard():
    """沿单线图核对发电机接入的母线段、母联开合情况以及各段电压与负载。

    点选节点或按方向键沿拓扑移动，突出关联支路并显示实测状态。点击断路器不会改变分合状态。

    母联断开时各段负载独立。开关反馈未知时不得画成已并网。
    """
    from InstructionX_UIKit.components import MarineSwitchboard

    view = MarineSwitchboard()
    view.resize(636, 284)
    generators = [dict(id="G1", bus="A", breaker="closed", power=310),
                  dict(id="G2", bus="B", breaker="closed", power=235)]
    buses = [dict(id="A", volts=440, frequency=60), dict(id="B", volts=438, frequency=59.9)]
    view.set_config(show_frequency=True, layout="split")
    view.set_frame(dict(generators=generators, buses=buses, tie="open"))
    return view


def bilge_monitor():
    """核对舱底积水、高水位开关和排水泵运行状态，识别泵运转后仍有积水的舱位。

    点击舱位或用左右键切换查看。缺连续液位时仅保留开关与泵的回读，浏览不会启动排水。

    只有高水位开关时仅显示离散状态。泵已启动不能直接解除高水位提示。
    """
    from InstructionX_UIKit.components import BilgeMonitor

    view = BilgeMonitor()
    view.resize(602, 300)
    view.set_config(show_section=True, scale_cm=60, spaces=("ER1", "ER2"))
    view.set_data(dict(space="ER1", high=True, level=42, pump="running", pump_fault=False))
    return view


def draft_and_trim():
    """比较船艏、船中和船艉的吃水，读出艏艉吃水差并核对船舶纵倾方向。

    点击水尺或用左右键查看测点和最近读数。切换测点时纵倾正负约定保持可见，不更改校准值。

    明确艏倾或艉倾。切换测点不改变符号定义，缺失艉吃水时不推算纵倾。
    """
    from InstructionX_UIKit.components import DraftAndTrim

    view = DraftAndTrim()
    view.resize(610, 294)
    view.set_config(digits=2, show_midship=True)
    view.set_data(dict(forward=5.8, midship=6.1, aft=6.4, trim=0.6, positive="aft"))
    return view


def tide_station_curve():
    """核对指定潮站的当前潮高、下一次高低潮及对应时区，辨别实测和预测区间。

    点击曲线或用左右键逐时查看潮位，游标标明实测或预报。切换潮站时清除旧曲线和游标。

    实测与预报使用不同线型。基准不明时不得把潮高直接叠加到水深。
    """
    from datetime import datetime, timedelta, timezone
    from InstructionX_UIKit.components import TideStationCurve

    view = TideStationCurve()
    view.resize(648, 312)
    start = datetime(2026, 6, 12, 8, 0, tzinfo=timezone.utc)
    values = [2.0, 2.6, 3.1, 3.3, 3.1, 2.6, 2.0, 1.4, .9, .7, .9, 1.4, 2.0]
    rows = [dict(at=start+timedelta(hours=i), height=h, forecast=i > 6) for i, h in enumerate(values)]
    turns = [dict(at=rows[i]["at"], high=i == 3) for i in (3, 9)]
    view.set_config(time_zone="UTC", show_extrema=True)
    view.set_data(dict(station="T03", datum="LAT", samples=rows, turns=turns))
    return view


def bridge_watch_status():
    """查看值班报警设备的运行模式、所在阶段和设备回报的剩余时间，确认通信状态。

    只读。点击阶段或按回车查看设备状态详情。通信中断后标明最后回报时刻，不在本地续计或复位。

    阶段由设备回报。界面获焦、鼠标移动或关闭提示不能复位值班设备。
    """
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import BridgeWatchStatus, Reading

    view = BridgeWatchStatus()
    view.resize(626, 244)
    view.set_config(show_stages=True, format="mm_ss")
    stamp = datetime(2026, 6, 12, 14, 30, tzinfo=timezone.utc)
    view.set_data(dict(mode="manual_on", phase=Reading("dormant", sampled_at=stamp),
                       remaining=184, fault=False, online=True))
    return view


def voyage_recorder_status():
    """区分记录与回放状态，核对每个输入通道是否可用及最近一次成功写入时间。

    点击通道或用上下键选择并展开缺失区间。查看记录不启停设备，进入回放后始终显示历史时标。

    将记录中、回放中和通信中断分别表示，回放时持续显示历史时间。
    """
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import VoyageRecorderStatus

    view = VoyageRecorderStatus()
    view.resize(664, 338)
    stamp = datetime(2026, 6, 12, 14, 32, 8, tzinfo=timezone.utc)
    channels = [dict(id=name, samples=["ok"]*24) for name in ("船位", "雷达画面", "驾驶台音频", "车钟反馈")]
    channels[1]["samples"][12:16] = ["missing"]*4
    view.set_config(interval_s=5, time_zone="UTC")
    view.set_data(dict(mode="record", channels=channels, written_at=stamp, storage_fault=False, online=True))
    return view


def navtex_inbox():
    """按发射台和报文类型浏览航行安全信息，核对接收时间、正文和接收质量。

    点击或用上下键选报文，回车展开全文，按 Esc 返回列表。已读仅作用于收件箱，保留原始正文。

    重传报文保留接收时间和来源，报文已读状态不得替代告警确认。
    """
    from datetime import datetime, timedelta, timezone
    from InstructionX_UIKit.components import NavtexInbox

    view = NavtexInbox()
    view.resize(658, 312)
    stamp = datetime(2026, 6, 12, 14, 30, tzinfo=timezone.utc)
    messages = [
        dict(station="K", category="A", serial="12", at=stamp, read=False,
             quality="full", body="模拟报文\n训练水域浮标移位。\n\n后续通告另行发布。"),
        dict(station="K", category="B", serial="07", at=stamp-timedelta(hours=2), read=False,
             quality="partial", body="模拟报文\n能见度变化，后文接收不完整。"),
        dict(station="K", category="A", serial="12", at=stamp-timedelta(hours=3), read=True,
             quality="full", body="模拟报文\n训练水域浮标移位。"),
    ]
    view.set_config(time_zone="UTC", unread_first=True)
    view.set_frame(dict(messages=messages))
    return view


def navigation_light_status():
    """根据船体灯位核对航行灯的亮灭反馈，分辨待反馈、灯具故障和线路异常。

    点击灯位或用上下键选择一盏灯，联动突出对应状态行。灯位图只用于巡检，不接受开关指令。

    用文字和位置区分左右舷。收到开灯指令但无反馈时不可点亮实况图标。
    """
    from InstructionX_UIKit.components import NavigationLightStatus

    view = NavigationLightStatus()
    view.resize(644, 316)
    lamps = [
        dict(id="N1", location="mast", ordered=True, actual=True),
        dict(id="P1", location="port", ordered=True, actual=True),
        dict(id="S1", location="starboard", ordered=True, actual=True),
        dict(id="N2", location="stern", ordered=True, actual=None),
    ]
    view.set_config(show_labels=True, bow_up=True)
    view.set_data(dict(lamps=lamps))
    return view


def airport_surface_view():
    """将本机位置、跑道、滑行道与停机位放在同一机场场面图中核对。

    拖动或方向键平移，用加减键缩放，Home 回到本机。选中对象可查属性，不发出滑行指令。

    切换机场时清除旧位置，本机定位过差时隐藏精确位置标记。
    """
    from InstructionX_UIKit.components import AirportSurfaceView
    from demo.instruments.airport_provider import AirportProvider

    view = AirportSurfaceView()
    view.resize(646, 420)
    view.set_provider(AirportProvider(view))
    view.set_config(follow=True, orientation="north", range_nm=1., max_accuracy_m=40)
    view.set_view_state(dict(airport="KSFO", surface_id="KSFO-apron", cycle="DEMO-1",
                             center=(37.619806, -122.374821), own=(37.6195, -122.38186), accuracy=28, heading=60))
    return view


def instrument_clock():
    """同时查看世界时、当地时间、航程耗时与倒计时，明确目前使用的时钟及暂停状态。

    点击计时区切换查看经过或剩余时间，按空格只向宿主请求暂停或继续，状态以回传的时钟为准。

    区分挂钟和模拟时钟。跨日与暂停后恢复不重复累计。
    """
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import InstrumentClock

    view = InstrumentClock()
    view.resize(620, 296)
    view.set_config(show_seconds=True, use_24h=True)
    view.set_data(dict(utc=datetime(2026, 6, 12, 3, 52, 8, tzinfo=timezone.utc), zone="UTC-07:00",
                       elapsed=5528, remaining=632, state="running", clock="sim"))
    return view


def battery_monitor():
    """查看电池组的剩余电量、放电负载及温度，识别预测余时是否仍有有效来源。

    只读。按左右键轮换电池组并同步刷新单位和来源。点击余时可查看估算时间，失效后不延续旧预测。

    容量和功率分列。失去余时估计时仅保留有效的电池读数。
    """
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import BatteryMonitor

    view = BatteryMonitor()
    view.resize(612, 280)
    stamp = datetime(2026, 6, 12, 14, 26, 8, tzinfo=timezone.utc)
    packs = [
        dict(id="B1", source="BMS 1", charge=76, voltage=48.6, current=12, power=.58,
             temp=32, remaining=1440, estimated=stamp),
        dict(id="B2", source="BMS 2", charge=52, voltage=49.1, current=-5, power=-.25,
             temp=30, remaining=None, estimated=None),
    ]
    view.set_config(current_positive="discharge", show_estimate=True)
    view.set_data(dict(packs=packs))
    return view


def instrument_event_log():
    """对比源事件时刻与接收时刻，按设备、版本及确认历史追溯迟到事件的实际顺序。

    点选行查看事件详情，左右键切换相邻事件，回车向宿主请求定位源时刻。晚到记录保留接收时间。

    晚到事件可以检索。跳转回放时保留原因和原有先后关系。
    """
    from datetime import datetime, timedelta, timezone
    from InstructionX_UIKit.components import InstrumentEventLog

    view = InstrumentEventLog()
    view.resize(670, 364)
    start = datetime(2026, 6, 12, 14, 26, tzinfo=timezone.utc)
    events = [
        dict(id=key, source=source, source_at=start+timedelta(seconds=a),
             received_at=start+timedelta(seconds=b), revision=rev, history=history)
        for key, source, a, b, rev, history in (
            ("E24", "ADC 1", 1.1, 1.5, 1, ["模拟采样"]),
            ("E25", "GYRO 2", 2.8, 7.5, 2, ["模拟传输延迟", "操作员已阅"]),
            ("E26", "GNSS 1", 5.4, 5.9, 1, ["定位恢复"]),
            ("E27", "GYRO 2", 8.6, 9.3, 3, ["模拟采样"]),
        )
    ]
    view.set_config(order_by="source_at", show_delay=True)
    view.set_data(dict(events=events))
    return view


def aircraft_systems_display():
    """沿设备和管路关系定位飞机系统异常，分清传感器缺测、断开支路与运行设备。

    点击标签或用 PageUp、PageDown 切换系统。方向键选择设备，电气页上下键在设备与母线间切换，回车显示来源和关联告警。

    单个传感器失效只影响关联支路。状态图与告警来源可追溯。
    """
    from InstructionX_UIKit.components import AircraftSystemsDisplay, FrameMeta, PanelFrame

    view = AircraftSystemsDisplay()
    view.resize(916, 436)
    view.set_config(show_bus_labels=True, highlight_path=True)
    view.instrument("electric").set_config(bus_ids=("AC BUS 1", "AC BUS 2"))
    view.instrument("fuel").set_config(tank_capacity=(1600, 1600))
    electric = PanelFrame(sources=["G1", "G2"], volts=[115, 115], amps=[58, 61], freq=[400, 400],
                          contacts=["CLOSED", "CLOSED"], tie="OPEN", buses=["ON", "ON"],
                          meta=FrameMeta(source="GCU"))
    hydraulic = PanelFrame(circuits=["A", "B"], pressure=[3010, 2960], fluid=[84, 79],
                           pump=["ENG", "ELEC"], valve=["OPEN", "OPEN"], meta=FrameMeta(source="HYD"))
    fuel = PanelFrame(ids=["L", "R"], fuel=[1180, 1120], usable=[1160, 1100],
                      pumps=[True, True], crossfeed="CLOSED", flow=[True, True], meta=FrameMeta(source="FQIS"))
    controls = PanelFrame(ids=["AIL L", "AIL R", "ELEV"], ordered=[6, -6, 2],
                          actual=[5, -6, 2], available=[True]*3, meta=FrameMeta(source="FCC"))
    pressure = PanelFrame(cabin_alt=6200, cabin_rate=240, differential=6.8, meta=FrameMeta(source="CPC"))
    view.set_frame(dict(page="ELEC", electric=electric, hydraulic=hydraulic, controls=controls,
                        pressure=pressure, fuel=fuel, focus="G2", load=62, faults=["G2:负载采样延迟"]))
    return view


def multi_function_display():
    """在不同页面组合中浏览航图、发动机和系统信息，换页时持续看到公共告警。

    左右键切换导航、动力、系统，按 A 展开公共告警，Esc 退回。底部软键从左至右对应 F1 到 F5。用上下键选航点，加减键改变导航量程。

    页面切换保留选择与缩放，关闭页停绘，公共告警始终可访问。
    """
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import MultiFunctionDisplay, ViewState
    from demo.instruments.map_provider import BayProvider

    view = MultiFunctionDisplay()
    view.resize(1040, 504)
    view.set_provider(BayProvider(view))
    view.set_config(show_softkeys=True, side_ratio=.30)
    view.instrument("navigation").set_config(range_nm=18, orientation="north_up")
    view.instrument("systems").instrument("electric").set_config(bus_ids=("AC 1", "AC 2"))
    nav = ViewState(surface_id="SF Bay", own=(37.769, -122.365), track=48, heading=42,
                    flight_plan=[(37.722, -122.413), (37.822, -122.31), (37.936, -122.16)],
                    active_leg=0, cycle="2022", fix="GNSS")
    leg = dict(start="CYPRESS", end="BIRCH", track=46, remaining=4.3, total=7, reference="T")
    navigation = dict(map_data=nav, leg=leg, heading=dict(heading=42, reference="T"),
                      waypoint_ids=["CYPRESS", "BIRCH", "CEDAR"],
                      traffic=dict(source="ADS-B", traffic=[dict(id="T20", bearing=95, range=6,
                                                                 relative_alt=510, trend="up", state="TA")]))
    alerts = dict(events=[dict(id="W13", source="ENG 2", level="warning", title="滑油压力信号",
                               raised=datetime(2026, 4, 18, 8, 20, tzinfo=timezone.utc), state="active")])
    engine = dict(engines=dict(ids=["L", "R"], n1=[82.5, 81.7], egt=[684, 692], oil=[58, None],
                               phase="CLB"), phase="CLB", alerts=alerts)
    electric = dict(sources=["G1", "G2"], volts=[115, 115], amps=[58, 61], freq=[400, 400],
                    contacts=["CLOSED", "CLOSED"], tie="OPEN", buses=["ON", "ON"])
    systems = dict(page="ELEC", electric=electric, focus="G2", load=62,
                   pressure=dict(cabin_alt=6200, cabin_rate=240, differential=6.8))
    view.set_frame(dict(page="NAV", layout="split", navigation=navigation, engine=engine,
                        systems=systems, alerts=alerts))
    return view


def flight_management_panel():
    """检查航路页面的行列内容与版本，区分正在编辑的片段、已提交草稿和已生效航路。

    点击行选键或按方向键定位，文字先写入暂存区。回车只提交草稿给宿主校验，Esc 可撤销本次输入。

    修改草稿不写已生效航路，外部模型处理航路校验和执行。
    """
    from InstructionX_UIKit.components import FlightManagementPanel

    view = FlightManagementPanel()
    view.resize(796, 386)
    view.set_config(row_count=5, show_line_keys=True)
    rows = [dict(key=key, left=name, right=limit) for key, name, limit in (
        ("L1", "SOREN", "210 / 4500"), ("L2", "NEXAL", "210 / 6200"),
        ("L3", "RAMIN", "230 / 9000"), ("L4", "VESPA", "--- / FL120"),
        ("L5", "LUMEN", "--- / -----"))]
    view.set_frame(dict(page="LEGS", rows=rows, scratch="LUMEN", revision=12, status="已载入"))
    view.select_field("L5")
    return view


def docking_display():
    """对照艏艉各自的离岸距离与横移方向，并查看纵向速度、侧推器反馈和实际舵角。

    点击测点或按上下键选择艏艉，左右键浏览侧推设备。拖动平移，Home 复位。横移与靠离速率分列，图面放大横距便于观察。

    按船体坐标保持艏艉和左右一致。仅有中心速度不推算靠岸余量。
    """
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import DockingDisplay, FrameMeta, DataMap

    view = DockingDisplay()
    view.resize(954, 414)
    view.set_config(bow_up=True, show_offsets=True, view_scale=1.)
    at = datetime(2026, 5, 22, 14, 26, 8, tzinfo=timezone.utc)
    motion = DataMap(surge=18, bow=9, stern=-5, reference="ground",
                     meta=FrameMeta(source="DVL", sampled_at=at))
    berth = DataMap(side="starboard", bow_gap=8.4, stern_gap=10.2, bow_rate=6, stern_rate=-2,
                    meta=FrameMeta(source="LASER", sampled_at=at))
    thrusters = dict(units=[dict(id="BT1", ordered=27, actual=24, state="READY"),
                            dict(id="ST1", ordered=-16, actual=-12, state="READY")])
    view.set_frame(dict(length=78, beam=16, motion=motion, berth=berth, thrusters=thrusters,
                        rudder=dict(actual=6, ordered=10, rudder_id="R1")))
    return view


def engine_room_display():
    """沿燃油泵阀追踪油柜到主机与推进轴的连接，对照发电机、母线负载及各设备数据质量。

    单击设备或用左右键沿已知回路移动。上下键切换同系统设备，PageUp、PageDown 切换系统，回车轮看主机温压通道。

    多个设备共享时钟并保留来源。回路失联不能显示为停机。
    """
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import DataMap, PanelFrame, FrameMeta, EngineRoomDisplay

    view = EngineRoomDisplay()
    view.resize(1004, 446)
    view.set_config(show_topology=True, show_sources=True, shaft_links={"ME1": "S1"})
    view.instrument("propulsion").set_config(rpm_max=1100)
    at = datetime(2026, 5, 22, 14, 26, 8, tzinfo=timezone.utc)
    tanks = DataMap(tanks=[dict(id="F1", fluid="燃油", volume=21.6, capacity=30, source="LT1"),
                           dict(id="F2", fluid="燃油", volume=16.8, capacity=30, source="LT2")],
                    meta=FrameMeta(source="LT", sampled_at=at))
    paths = [dict(tank="F1", pump="P1", running=True, valve_open=True, engine="ME1"),
             dict(tank="F2", pump="P2", running=False, valve_open=False, engine="ME1")]
    engine = PanelFrame(engine_id="ME1", channels=[
        dict(name="滑油温度", value=72, unit="°C", low=40, high=90),
        dict(name="排气温度", value=356, unit="°C", low=250, high=490)],
        meta=FrameMeta(source="PLC 02", sampled_at=at))
    shaft = PanelFrame(shafts=[dict(id="S1", order="AHEAD", speed=720, rotation="cw", valid=True)],
                       meta=FrameMeta(source="PLC 03", sampled_at=at))
    power = PanelFrame(generators=[dict(id="G1", bus="AC1", breaker="closed", power=310),
                                   dict(id="G2", bus="AC1", breaker="closed", power=235)],
                       buses=[dict(id="AC1", volts=440, frequency=60)], tie="open",
                       meta=FrameMeta(source="PMS", sampled_at=at))
    view.set_frame(PanelFrame(propulsion=shaft, engine=engine, power=power, tanks=tanks, fuel_path=paths,
                              bus_load=63, meta=FrameMeta(source="PLC 01", sampled_at=at)))
    return view


def rotor_tachometer():
    """在双针转速盘上观察主旋翼与发动机转速的相对变化及两针分离程度。

    点击图例或用左右键突出对应针，展开该轴的参考转速。即使两针重合，两行数值仍可分别聚焦。

    双针重合时仍可辨认。两路分离时独立显示且不共用转速基数。
    """
    from InstructionX_UIKit.components import RotorTachometer

    view = RotorTachometer()
    view.resize(612, 296)
    view.set_config(percent_scale=(60, 120), show_raw=True)
    view.set_data(dict(nr=378, ne=3680, ref_nr=400, ref_ne=4000))
    return view


def rotor_control_positions():
    """把周期变距杆的二维位置与总距、脚蹬行程并置，查看各轴输入幅度。

    只读。聚焦后用方向键轮换查看各轴行程和中立点，选中轴加粗。指针拖动不改变操纵位置。

    纵横轴方向按机型校验。操纵输入不能当作桨叶实际角度。
    """
    from InstructionX_UIKit.components import RotorControlPositions

    view = RotorControlPositions()
    view.resize(630, 326)
    view.set_config(neutral=(0, 0, 0), positive="right_forward")
    view.set_frame(dict(collective=62, lateral=18, forward=24, pedals=-12))
    return view


def drone_link_status():
    """分别查看上行控制和下行遥测链路的心跳年龄、信号质量与丢包情况。

    点方向箭头或用上下键查看该链路的计量单位与统计窗。一路中断时仅在该行显示断开标记。

    遥测与控制分开判断。未标定的信号强度不能直接显示为 dBm。
    """
    from InstructionX_UIKit.components import DroneLinkStatus

    view = DroneLinkStatus()
    view.resize(632, 306)
    view.set_config(signal_scale=(-110, -40), show_age=True)
    view.set_data(dict(directions=["UP", "DOWN"], age=[85, 130], loss=[.2, 1.5],
                       rssi=[-61, -74], unit="dBm", window=10))
    return view


def home_vector():
    """以当前无人机位置为原点，查看返航点所在方向、水平距离及相对高度。

    只读。点房屋或聚焦后展开返航点编号、北向基准和高度基准。此操作只查阅信息，不启动返航。

    未设返航点时隐藏方向。重设后同步更新距离和相对高度基准。
    """
    from InstructionX_UIKit.components import HomeVector

    view = HomeVector()
    view.resize(598, 314)
    view.set_config(orientation="north_up", range_m=1000)
    view.set_data(dict(home_id="H1", distance=640, bearing=46, relative_alt=82, reference="T"))
    return view


def energy_variometer():
    """辨别补偿后的升降趋势，同时读取选定时间窗的平均值和补偿模式。

    点击平均值或键盘聚焦时展开统计窗。切换外部补偿模式后，均值在积累足够样本前保持待定。

    切换补偿模式时重置滑动均值。不得用普通升降率填充补偿读数。
    """
    from InstructionX_UIKit.components import EnergyVariometer

    view = EnergyVariometer()
    view.resize(540, 302)
    view.set_config(span=5, tick=1, show_average=True)
    view.set_data(dict(rate=1.5, mode="TE", average=1.2, window=20))
    return view


def dynamic_position_offset():
    """量出船位相对动力定位目标的两个分量和总偏移，观察其与警戒圈的关系。

    点击参考系或用左右键选择北向或船首向视图。缺航向时停用船首向，平移不改定位目标。

    切换地理坐标与船体坐标时同步更新轴向，失去定位后停止刷新船标。
    """
    from InstructionX_UIKit.components import DynamicPositionOffset

    view = DynamicPositionOffset()
    view.resize(590, 314)
    view.set_config(frame="north", show_components=True)
    view.set_data(dict(target=(37.804, -122.37), position=(37.8039838, -122.3699727),
                       east=2.4, north=-1.8, radius=5, heading=32))
    return view


def mooring_line_load():
    """按导缆位置比较每根缆绳的当前张力和峰值，定位超过各自限值的缆位。

    点击缆线或用上下键选缆，联动定位张力条。回车查看峰值，测力计失联时撤去实测条。

    按缆位分别标出峰值和过载状态，失联的测力计不可显示为松缆。
    """
    from InstructionX_UIKit.components import MooringLineLoad

    view = MooringLineLoad()
    view.resize(698, 312)
    view.set_config(show_peak=True, sort_by="lead")
    lines = [dict(id=key, lead=lead, load=value, peak=peak, limit=75)
             for key, lead, value, peak in (("L1", "01 艏缆", 41, 56), ("L2", "02 前倒缆", 68, 76),
                                            ("L3", "03 后倒缆", 82, 88), ("L4", "04 艉缆", 37, 48))]
    view.set_data(dict(lines=lines))
    return view


def azimuth_thruster():
    """对照全回转推进器的目标和实测方位，辨认推力作用方向及其大小。

    点选设备或用左右键切换推进器，突出设备位置和箭头含义。不能通过拖动箭头改变推进方位。

    标清箭头表示推力方向或喷流方向。经过零度时不反向绕行。
    """
    from InstructionX_UIKit.components import AzimuthThruster

    view = AzimuthThruster()
    view.resize(604, 348)
    view.set_config(unit_ids=("AZ1", "AZ2"), reference="bow", show_order=True)
    view.set_data(dict(unit_id="AZ2", location="stern", ordered=15,
                       actual=348, thrust=65, vector_kind="thrust"))
    return view


def ballast_flow_diagram():
    """从舱柜、阀门和泵的连接关系判断当前回路，区分设备运转与管内实际流量。

    点击或用方向键选择泵阀，突出其相邻管段并查看反馈。点选设备不触发启停或开关操作。

    阀门开启与管路有流量分开表示。失去流量反馈时停止流动动画。
    """
    from InstructionX_UIKit.components import BallastFlowDiagram

    view = BallastFlowDiagram()
    view.resize(750, 294)
    view.set_config(show_direction=True, show_flow=True)
    nodes = [dict(id=name, kind=kind, state=state) for name, kind, state in (
        ("左压载舱", "tank", "可用"), ("V1", "valve", "OPEN"), ("P1", "pump", "RUNNING"),
        ("V2", "valve", "OPEN"), ("右压载舱", "tank", "可用"))]
    pipes = [dict(start=a["id"], end=b["id"], flow=86) for a, b in zip(nodes, nodes[1:])]
    view.set_frame(dict(nodes=nodes, pipes=pipes))
    view.set_selected_id("P1")
    return view


def wave_conditions():
    """读取有效波高和波谱峰值周期，分清观测给出的浪向是来向还是传播方向。

    点击波向环或按回车查看方向约定和观测时刻。无有效波向时隐藏箭头，保留波高与周期。

    标注波浪来向或传播方向，保持与风向和流向图例可区分。
    """
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import WaveConditions

    view = WaveConditions()
    view.resize(620, 334)
    view.set_config(show_crests=True, time_zone="UTC")
    view.set_data(dict(height=2.4, period=8.2, angle=120, direction="from", ref="T",
                       observed_at=datetime(2026, 6, 12, 14, 32, tzinfo=timezone.utc)))
    return view


def sailing_polar():
    """在当前真风条件下对比实速与极图目标船速，判断与参考性能相差多少。

    点击曲线或用左右键选取采样风角，显示该点参考速度。浏览极图不会改变当前真风角的实测标记。

    极图范围外显示无对应目标。左右舷数据不对称时不得自动镜像。
    """
    from InstructionX_UIKit.components import SailingPolar

    view = SailingPolar()
    view.resize(632, 362)
    view.set_config(max_kn=10, rings=4)
    samples = [(-180, 5.3), (-150, 7.4), (-120, 8.5), (-90, 8.8), (-60, 7.4),
               (-45, 7.1), (-30, 4.2), (0, 0), (30, 4.8), (45, 7.5), (60, 8.0),
               (90, 9.2), (120, 8.8), (150, 7.3), (180, 5.3)]
    curve = [dict(angle=a, speed=v) for a, v in samples]
    view.set_data(dict(version="P3", tws=14, twa=60, actual=6.8, target=8, curve=curve))
    return view


def race_start_line():
    """核对船艏与起航线的相对位置，读出按目前预测到线时将提前或落后多少秒。

    点击端点或用左右键查看端点坐标，按回车查看交线预测。不能拖动旗标或重设起航时刻。

    明确早到或晚到，倒计时过零后保留符号，缺少端点时停用交线预测。
    """
    from datetime import datetime, timedelta, timezone
    from InstructionX_UIKit.components import RaceStartLine

    view = RaceStartLine()
    view.resize(640, 326)
    view.set_config(positive="late", show_crossing=True)
    stamp = datetime(2026, 6, 12, 14, 32, tzinfo=timezone.utc)
    view.set_data(dict(port_end=(37.832, -122.405), starboard_end=(37.834, -122.387),
                       bow=(37.827, -122.399), crossing=(37.833, -122.396),
                       start=stamp+timedelta(seconds=112), now=stamp, delta=-8))
    return view


def wind_shift_history():
    """追踪真风相对移动基准的变化，区分短时风向摆动与船舶换舷事件。

    拖动游标或用左右键回看各时刻的风向与受风舷，按 End 回到最新点。回看期间不停止接收数据。

    跨北计算相邻风向变化时取最短角差，换舷事件与风向变化分开标注。
    """
    from datetime import datetime, timedelta, timezone
    from math import sin
    from InstructionX_UIKit.components import WindShiftHistory

    view = WindShiftHistory()
    view.resize(680, 324)
    view.set_config(window_min=15, show_tacks=True)
    stamp = datetime(2026, 6, 12, 14, 17, tzinfo=timezone.utc)
    rows = [dict(at=stamp+timedelta(seconds=i*10), wind=(4*sin(i/9)+2*sin(i/3)+359)%360,
                 baseline=(1.6*sin(i/13)+359)%360, tack="port" if 30 <= i < 60 else "starboard")
            for i in range(91)]
    view.set_data(dict(samples=rows, ref="T"))
    return view


def dsc_call_log():
    """按时间检查接收的数字选择性呼叫，识别呼叫类型、发送台和随附位置。

    点击或按上下键浏览呼叫，回车展开位置详情。未附位置时明确提示，查看记录不会自动应答。

    保留标识码前导零。无位置报文仍可查看，选中记录不自动发射应答。
    """
    from datetime import datetime, timedelta, timezone
    from InstructionX_UIKit.components import DscCallLog

    view = DscCallLog()
    view.resize(642, 302)
    view.set_config(time_zone="UTC", sort="newest")
    stamp = datetime(2026, 6, 12, 14, 31, tzinfo=timezone.utc)
    view.set_data(dict(calls=[
        dict(at=stamp-timedelta(minutes=63), kind="常规呼叫", mmsi="001234560"),
        dict(at=stamp, kind="位置报告", mmsi="001234567", pos=(37.808, -122.385)),
        dict(at=stamp-timedelta(minutes=147), kind="模拟呼叫", mmsi="001234562",
             pos=(37.84, -122.39)),
    ]))
    return view


def synthetic_vision_view():
    """接入外部合成视景画面，并向用户说明当前视场、参考姿态和画面对齐状态。

    Tab 查看配准信息，空格切换本地视景层。只改变显示状态，不能更改设备姿态解算。

    视景超时或不同步时撤背景，保留有效的独立飞行数据。
    """
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import SyntheticVisionView
    from demo.instruments.scene_provider import SceneProvider

    view = SyntheticVisionView()
    view.resize(680, 360)
    # 图源可按请求返回 QImage 或已投影的 ProjectedScene，均须附带实际配准信息。
    view.set_provider(SceneProvider(view))
    view.set_config(fallback="attitude", max_skew_ms=100)
    view.set_view_state(dict(surface_id="SVS", pose_at=datetime(2026, 6, 12, 14, 32, tzinfo=timezone.utc),
                             fov=60, pitch=3, roll=0, registered=True))
    return view


def forward_sonar():
    """以换能器为原点查看船艏前方的垂直剖面，同时读取前向距离、深度和实际扫描边界。

    移动游标或使用方向键选取样本，按回车查看测点坐标。超出覆盖区只报告未扫。

    标出未扫区域，船首距离与换能器斜距有不同轴标。
    """
    from math import sin
    from InstructionX_UIKit.components import ForwardSonar

    view = ForwardSonar()
    view.resize(692, 338)
    view.set_config(aspect="equal", show_cursor=True)
    xs = [i*.25 for i in range(161)]
    zs = [i*.20 for i in range(61)]
    mask = [[z <= .34*x and x*x+z*z <= 1600 for x in xs] for z in zs]
    echo = [[(3 if x < 25 else 2) if x > 4 and abs(z-min(.28*x, 6+sin(x/3))) < .18 else 0
             for x in xs] for z in zs]
    view.set_echo_frame(dict(sensor="FWD", ahead=xs, depth=zs, bins=echo, covered=mask, pitch=0))
    return view


def side_scan_sonar():
    """比较左右舷回波随时间的变化，识别单侧断流并核对当前使用的距离类型。

    点击任一舷或用左右键切换选择，上下键改变时间位置。暂停后左右图保持同一时间基准。

    暂停后重放不交换左右。缺失一侧保留另一侧及其方向标签。
    """
    from datetime import datetime, timedelta, timezone
    from random import Random
    from InstructionX_UIKit.components import SideScanSonar

    view = SideScanSonar()
    view.resize(716, 350)
    view.set_config(palette="amber", time_axis="down")
    stamp = datetime(2026, 6, 12, 14, 30, tzinfo=timezone.utc)
    times = [stamp+timedelta(seconds=i) for i in range(96)]
    rng = Random(7)
    port = [[4 if 32 <= r < 42 and 58 <= c-r//2 <= 68 else rng.choice([0, 1, 1, 1, 2, 3])
             for c in range(120)] for r in range(96)]
    starboard = [[rng.choice([0, 1, 1, 1, 2]) for c in range(120)] for r in range(96)]
    view.set_echo_frame(dict(port=port, starboard=starboard, times=times, slant_range=30,
                             valid=[(True, not 30 <= i < 43) for i in range(96)]))
    return view


def head_up_display():
    """在模拟外景上核对航向、速度、高度、姿态和航迹矢量，观察配准状态对可用符号的影响。

    仅供模拟观察。空格或 D 循环切换符号密度，悬停或按回车查看标定来源。切换未标定样本，观察依赖视场的符号撤下。

    视场未标定时禁用依赖配准的符号。仅用于模拟显示。
    """
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import DataMap, FrameMeta, HeadUpDisplay, Reading
    from demo.instruments.scene_provider import SceneProvider

    view = HeadUpDisplay()
    view.resize(828, 398)
    # 视景服务可返回 QImage 或 ProjectedScene，独立读数由 set_frame 提供。
    view.set_provider(SceneProvider(view))
    view.set_config(density="normal", show_ladder=True, show_director=True)
    stamp = datetime(2026, 6, 12, 14, 32, tzinfo=timezone.utc)
    pose = DataMap(pitch=2, roll=0, meta=FrameMeta(source="AHRS", sampled_at=stamp))
    view.set_frame(dict(scene_id="SIM1", fov=54, calibrated=Reading(True, source="SIM CAM"),
                        attitude=pose, airspeed=dict(ias=120), heading=dict(heading=80, reference="M"),
                        altitude=dict(altitude=4500, pressure_mode="QNH", pressure_setting=1016),
                        vector=(1, -2), director=dict(pitch_cmd=4, roll_cmd=0, pitch=2,
                                                      roll=0, active=True, mode="FD1")))
    return view


def ground_station_display():
    """按载具核对当前位置、回传航迹、返航点和遥测状态，同时监视姿态、链路与剩余电量。

    按 Tab 聚焦载具列表，选择另一架后等待对应快照。点返航点或按 H 查看位置。清空或切换载具时旧航迹同时撤下。

    切换载具后禁止混入上一架飞机的数据。视频、飞控和指令均由宿主管理。
    """
    from PySide6.QtCore import QTimer
    from InstructionX_UIKit.components import GroundStationDisplay
    from demo.instruments.map_provider import BayProvider

    view = GroundStationDisplay()
    view.resize(876, 414)
    view.set_provider(BayProvider(view))
    view.set_config(orientation="north_up", show_home=True, trail_size=80, vehicle_ids=("U07", "U12"))
    first = dict(vehicle="U07", attitude=dict(pitch=2, roll=-8),
                 path=[(37.8141, -122.3635), (37.816, -122.3631), (37.817, -122.362),
                       (37.8173, -122.3601), (37.8171, -122.358)],
                 battery=dict(packs=[dict(id="B1", charge=76, remaining=1440, voltage=48.6, current=12)]),
                 link=dict(directions=["UP", "DOWN"], age=[60, 84], loss=[0, .2], rssi=[-63, -67],
                           unit="dBm", window=10),
                 home=dict(home_id="H7", distance=594, bearing=235, relative_alt=82, reference="T"),
                 fix=dict(fix="3D", used=14, accuracy=1.8, correction="DGPS", integrity="valid"))
    second = dict(vehicle="U12", attitude=dict(pitch=-4, roll=14),
                  path=[(37.806, -122.376), (37.807, -122.378), (37.810, -122.381)],
                  battery=dict(packs=[dict(id="B2", charge=52, remaining=720, voltage=45.2, current=10)]),
                  link=dict(directions=["DOWN"], age=[122], loss=[.5], rssi=[-76], unit="dBm", window=10),
                  home=dict(home_id="H12", distance=610, bearing=130, relative_alt=45, reference="T"),
                  fix=dict(fix="3D", used=9, accuracy=2.4, correction="DGPS", integrity="valid"))
    view.set_frame(first)

    # 仅演示延迟回传。真实应用在自己的数据源回调中发布载具快照。
    reply = QTimer(view, singleShot=True, interval=380, objectName="vehicleReply")
    def publish():
        if view.selected_vehicle() in ("U07", "U12") and view.frame() is None:
            view.set_frame(first if view.selected_vehicle() == "U07" else second)
    reply.timeout.connect(publish)
    view.vehicle_selected.connect(lambda vehicle: reply.start())
    return view


def rotorcraft_display():
    """悬停时对照机体前向、右向的漂移速度与离地高度，并同时检查转速、扭矩和总距。

    点击图面后按加减键改变漂移量程。点击动力行或按方向键查看通道来源与采样时间。前向为上，右向为右。

    标明前向、右向漂移轴，失去速度数据时隐藏漂移矢量。
    """
    from datetime import datetime, timezone
    from InstructionX_UIKit.components import DataMap, FrameMeta, PanelFrame, RotorcraftDisplay

    view = RotorcraftDisplay()
    view.resize(846, 408)
    view.set_config(drift_span=2.0, show_rings=True)
    at = datetime(2026, 5, 22, 14, 26, 8, tzinfo=timezone.utc)
    rotor = DataMap(nr=400, ref_nr=400, ne=3960, ref_ne=4000,
                    meta=FrameMeta(source="RPM", sampled_at=at))
    torque = DataMap(shaft="T1", torque_nm=1428, rated_nm=2100, limit_nm=2200,
                     meta=FrameMeta(source="TRQ", sampled_at=at))
    controls = PanelFrame(collective=53, lateral=3, forward=6, pedals=-2,
                          meta=FrameMeta(source="CTRL", sampled_at=at))
    height = DataMap(height=18, sensor="RA 1", in_range=True)
    view.set_frame(PanelFrame(rotor=rotor, torque=torque, controls=controls,
                              forward=.8, right=.5, height=height,
                              meta=FrameMeta(source="INS", sampled_at=at)))
    return view
