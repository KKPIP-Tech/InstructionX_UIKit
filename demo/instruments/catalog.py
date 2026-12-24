# -*- coding: utf-8 -*-
"""飞行与航行仪表手册索引。页面实例与演示数据延迟到打开条目时创建。"""

from functools import partial

from InstructionX_UIKit import components


_DOMAINS = {
    "A": ("aviation", "飞行仪表"),
    "M": ("marine", "航行仪表"),
    "R": ("situation", "雷达与态势"),
    "C": ("instruments_common", "控制与状态"),
    "B": ("instruments_panels", "组合仪表"),
}

# 稳定编号、页面键、公开名称、中文标题、配套条目。
_ENTRIES = {
    "B14": ("rotorcraft_display", "RotorcraftDisplay", "旋翼机与悬停显示", ("A12", "A33", "A46", "A47")),
    "B13": ("ground_station_display", "GroundStationDisplay", "无人机地面站", ("A02", "A48", "A49", "C03", "C06")),
    "B06": ("head_up_display", "HeadUpDisplay", "平视显示 HUD", ("A01", "A02", "A03", "A08", "A05")),
    "R23": ("side_scan_sonar", "SideScanSonar", "侧扫声呐", ("R21",)),
    "R22": ("forward_sonar", "ForwardSonar", "前视声呐", ("R21",)),
    "R12": ("synthetic_vision_view", "SyntheticVisionView", "合成视景 SVS", ("A02", "B02")),
    "M44": ("dsc_call_log", "DscCallLog", "数字选择性呼叫记录（DSC）", ("M16", "M43")),
    "M40": ("wind_shift_history", "WindShiftHistory", "风向摆动与换舷记录", ("M07", "M37")),
    "M39": ("race_start_line", "RaceStartLine", "起航线与到线时间差", ("M02", "M36")),
    "M38": ("sailing_polar", "SailingPolar", "船速极图与目标船速", ("M02", "M07", "M36")),
    "M35": ("wave_conditions", "WaveConditions", "波高、波向与周期", ("M07", "M08", "M32")),
    "M30": ("ballast_flow_diagram", "BallastFlowDiagram", "压载泵阀与管路状态", ("M29", "M33")),
    "M24": ("azimuth_thruster", "AzimuthThruster", "全回转推进器", ("M11", "M19")),
    "M21": ("mooring_line_load", "MooringLineLoad", "系泊缆张力", ("M18",)),
    "M20": ("dynamic_position_offset", "DynamicPositionOffset", "动力定位偏移（DP）", ("M01", "M19")),
    "A50": ("energy_variometer", "EnergyVariometer", "总能量补偿升降表（TE Vario）", ("A06",)),
    "A49": ("home_vector", "HomeVector", "返航点相对位置（HOME）", ("A05", "A48")),
    "A48": ("drone_link_status", "DroneLinkStatus", "遥测与控制链路（C2）", ()),
    "A47": ("rotor_control_positions", "RotorControlPositions", "总距、周期变距与脚蹬位置", ("A46",)),
    "A46": ("rotor_tachometer", "RotorTachometer", "旋翼与发动机双针转速（Nr/Ne）", ("A10", "A33")),
    "B12": ("engine_room_display", "EngineRoomDisplay", "机舱监视", ("M11", "M26", "M28", "M29", "M30")),
    "B11": ("docking_display", "DockingDisplay", "靠泊与低速操纵", ("M17", "M18", "M19", "M04")),
    "B07": ("flight_management_panel", "FlightManagementPanel", "飞行管理显示与操作面板", ("A29", "C01")),
    "B05": ("multi_function_display", "MultiFunctionDisplay", "多功能显示 MFD", ("B04", "B08", "B09", "C02")),
    "B09": ("aircraft_systems_display", "AircraftSystemsDisplay", "飞机系统综览", ("A38", "A41", "A42", "A43", "A44")),
    "C07": ("instrument_event_log", "InstrumentEventLog", "仪表事件时间线", ("C02", "C09")),
    "C06": ("battery_monitor", "BatteryMonitor", "电池与能量", ("B13", "A44", "M28")),
    "C05": ("instrument_clock", "InstrumentClock", "世界时与航程计时", ("C09",)),
    "R13": ("airport_surface_view", "AirportSurfaceView", "机场场面图", ("C03", "R24")),
    "M45": ("navigation_light_status", "NavigationLightStatus", "航行灯与信号灯监视", ()),
    "M43": ("navtex_inbox", "NavtexInbox", "航行安全信息收件箱（NAVTEX）", ()),
    "M42": ("voyage_recorder_status", "VoyageRecorderStatus", "航行数据记录仪状态（VDR）", ("M41",)),
    "M41": ("bridge_watch_status", "BridgeWatchStatus", "驾驶台值班报警状态（BNWAS）", ()),
    "M34": ("tide_station_curve", "TideStationCurve", "潮位与高低潮时刻", ("M05", "M08")),
    "M33": ("draft_and_trim", "DraftAndTrim", "艏艉吃水与纵倾", ("M05", "M29")),
    "M31": ("bilge_monitor", "BilgeMonitor", "舱底水监测", ("M29",)),
    "M28": ("marine_switchboard", "MarineSwitchboard", "发电机与母线负载", ("M26",)),
    "M27": ("marine_fuel_endurance", "MarineFuelEndurance", "燃油消耗与续航", ("M02", "M26", "M29")),
    "M25": ("shaft_power", "ShaftPower", "轴系扭矩与功率", ("M11", "M23")),
    "M23": ("propeller_pitch", "PropellerPitch", "可调螺距桨（CPP）", ("M11", "M22")),
    "M18": ("berth_approach", "BerthApproach", "艏艉距岸与靠近速率", ("M17",)),
    "M14": ("keel_clearance_profile", "KeelClearanceProfile", "沿航线龙骨下净空（UKC）", ("M05", "M12", "M33", "M34")),
    "A35": ("cylinder_temperatures", "CylinderTemperatures", "逐缸温度柱图（CHT/EGT）", ("A10", "A34")),
    "A34": ("piston_power", "PistonPower", "活塞机转速与进气压力（RPM/MAP）", ("A10", "A35")),
    "A33": ("shaft_torque", "ShaftTorque", "轴扭矩表（TRQ）", ("A10", "A46")),
    "A28": ("autothrottle_status", "AutothrottleStatus", "自动油门与推力模式（A/T）", ("A09", "A27", "A31")),
    "A25": ("audio_selector", "AudioSelector", "音频选择与内话（ACP）", ("A23", "A24")),
    "A22": ("navigation_performance", "NavigationPerformance", "导航性能对照（RNP/ANP）", ("A07", "A29")),
    "A19": ("radio_magnetic_indicator", "RadioMagneticIndicator", "双针无线电磁指示器（RMI）", ("A05", "A24")),
    "A16": ("air_temperature", "AirTemperature", "大气温度表（OAT/SAT/TAT）", ("A14", "A45")),
    "A15": ("load_factor", "LoadFactor", "法向过载表（G）", ("A02",)),
    "A45": ("ice_protection", "IceProtection", "防冰与除冰状态（ICE）", ("A16", "A44")),
    "A44": ("aircraft_electrical", "AircraftElectrical", "发电机与汇流条（ELEC）", ()),
    "A43": ("aircraft_hydraulics", "AircraftHydraulics", "液压回路监视（HYD）", ("A40", "A41")),
    "A42": ("cabin_pressure", "CabinPressure", "座舱增压表（CAB PRESS）", ("A03", "A06")),
    "A41": ("flight_control_surfaces", "FlightControlSurfaces", "飞行操纵面监视（F/CTL）", ("A30", "A39")),
    "B10": ("bridge_display", "BridgeDisplay", "综合驾驶台", ("B03", "R02", "R03", "R14", "C02")),
    "B08": ("engine_alert_display", "EngineAlertDisplay", "发动机与机组告警显示", ("A10", "C02")),
    "B04": ("navigation_display", "NavigationDisplay", "导航显示 ND", ("A07", "A29", "R24", "R01", "R06", "A05")),
    "R21": ("echo_sounder", "EchoSounder", "时深回波图", ("M05",)),
    "R20": ("radar_status_bar", "RadarStatusBar", "雷达状态与参数栏", ("R01", "R02")),
    "R15": ("chart_coverage", "ChartCoverage", "海图覆盖与版本", ("R14",)),
    "R14": ("nautical_chart_view", "NauticalChartView", "电子海图视口", ("R15", "R16", "M09")),
    "R24": ("aviation_map_view", "AviationMapView", "航空移动地图", ("C03", "B04")),
    "R09": ("vertical_profile", "VerticalProfile", "垂直剖面 VSD", ("R08", "B04")),
    "M46": ("heading_source_monitor", "HeadingSourceMonitor", "多罗经航向比对", ("M01", "M06")),
    "M36": ("sailing_vmg", "SailingVmg", "有效航速（VMG）", ("M02", "M07", "M09")),
    "M32": ("marine_inclinometer", "MarineInclinometer", "电子倾斜仪与横摇周期", ("M03",)),
    "M29": ("tank_level_bank", "TankLevelBank", "舱柜液位与容量", ()),
    "M26": ("marine_engine_vitals", "MarineEngineVitals", "主机温压监视", ("M11", "M25")),
    "M22": ("engine_order_telegraph", "EngineOrderTelegraph", "主机车钟应答", ("M11",)),
    "M19": ("tunnel_thruster", "TunnelThruster", "侧推器指令与反馈", ("M11", "M17")),
    "M17": ("docking_velocity", "DockingVelocity", "船体纵移与艏艉横移速度", ("M02", "M03")),
    "M15": ("anchor_watch_plot", "AnchorWatchPlot", "锚泊监视与走锚警戒", ("M01", "M02")),
    "M13": ("wheel_over_indicator", "WheelOverIndicator", "转舵线预告（WOL）", ("M03", "M09", "M12")),
    "M12": ("voyage_leg_table", "VoyageLegTable", "航路点与航段表", ("M09", "M10")),
    "A40": ("landing_gear", "LandingGear", "起落架与舱门（GEAR）", ("A39",)),
    "A39": ("high_lift_devices", "HighLiftDevices", "襟翼与前缘缝翼（FLAP/SLAT）", ("A11",)),
    "A38": ("aircraft_fuel_system", "AircraftFuelSystem", "燃油分布与供油路径（FUEL）", ("A37",)),
    "A37": ("fuel_consumption", "FuelConsumption", "耗油率与累计耗油（FF）", ("A10", "A38")),
    "A36": ("engine_oil", "EngineOil", "滑油压力与温度（OIL）", ("A10",)),
    "A32": ("turbine_temperature", "TurbineTemperature", "涡轮温度（EGT/ITT/TGT）", ("A10", "A31")),
    "A31": ("turbine_speed", "TurbineSpeed", "涡轮转子转速（N1/N2/Ng）", ("A10",)),
    "A30": ("flight_trim", "FlightTrim", "三轴配平指示（TRIM）", ("A41",)),
    "A29": ("flight_leg_progress", "FlightLegProgress", "活动航段与航路进度（FPL）", ("A07", "A22")),
    "A27": ("autoflight_selector", "AutoflightSelector", "自动飞行目标选择器（MCP/FCU）", ("A01", "A03", "A05", "A06", "A09")),
    "A26": ("transponder_panel", "TransponderPanel", "应答机与识别状态（XPDR）", ("A03",)),
    "A24": ("nav_tuner", "NavTuner", "导航电台调谐（NAV）", ("A17", "A19", "A20")),
    "A23": ("com_tuner", "ComTuner", "通信电台调谐（COM）", ("A25",)),
    "A20": ("dme_readout", "DmeReadout", "测距仪（DME）", ("A24", "A29")),
    "A17": ("course_deviation", "CourseDeviation", "航道偏差指示器（CDI）", ("A07",)),
    "A14": ("air_data_vector", "AirDataVector", "真空速、地速与风矢量（TAS/GS）", ("A01", "A05")),
    "A12": ("radio_altimeter", "RadioAltimeter", "无线电高度表（RAD ALT）", ("A03", "A21")),
    "A11": ("angle_of_attack", "AngleOfAttack", "迎角指示器（AoA）", ("A02", "A39")),
    "C09": ("replay_timeline", "ReplayTimeline", "多通道回放条", ("C05", "C07")),
    "C04": ("source_status", "SourceStatus", "数据源与质量", ("C03", "C07")),
    "C03": ("gnss_status", "GnssStatus", "卫星定位与完整性", ("C04",)),
    "C02": ("alert_list", "AlertList", "集中告警与确认", ("B08", "B10")),
    "C01": ("target_selector", "TargetSelector", "目标选择器", ("M06", "A27")),
    "M11": ("propulsion_monitor", "PropulsionMonitor", "推进状态总览", ("B12", "C10")),
    "M09": ("leg_progress", "LegProgress", "航段进度", ("M10", "R14")),
    "M10": ("cross_track_error", "CrossTrackError", "横向偏距 XTE", ("M09",)),
    "M07": ("wind", "Wind", "风向风速", ("M08",)),
    "M08": ("current", "Current", "流向流速", ("M07",)),
    "A10": ("engine_cluster", "EngineCluster", "发动机表组", ("B08", "C10")),
    "A09": ("flight_mode_annunciator", "FlightModeAnnunciator", "飞行模式栏 FMA", ("A08", "B02")),
    "A07": ("hsi", "HSI", "水平态势 HSI", ("A05", "B04")),
    "B02": ("primary_flight_display", "PrimaryFlightDisplay", "基础主飞行显示 PFD", ("B01", "A08", "A09", "A18", "A01", "A02", "A03", "A04", "A05", "A06")),
    "B03": ("conning_display", "ConningDisplay", "操船综合显示", ("M01", "M02", "M03", "M04", "M05", "M06")),
    "B01": ("six_pack", "SixPack", "经典六联表", ("A01", "A02", "A03", "A04", "A05", "A06")),
    "R05": ("vessel_target_card", "VesselTargetCard", "船舶目标详情", ("R03",)),
    "M05": ("depth", "Depth", "水深仪", ("R21",)),
    "M06": ("steering_mode", "SteeringMode", "操舵模式", ("M04", "B03")),
    "M02": ("marine_speed", "MarineSpeed", "双航速 SOG / STW", ("M01", "B03")),
    "M03": ("rate_of_turn", "RateOfTurn", "转向率 ROT", ("B03",)),
    "R06": ("air_traffic_display", "AirTrafficDisplay", "空中交通态势", ("R07", "B04")),
    "A04": ("turn_coordinator", "TurnCoordinator", "转弯协调仪", ("B01",)),
    "A03": ("baro_altitude", "BaroAltitude", "气压高度", ("B01", "B02")),
    "A06": ("vertical_speed", "VerticalSpeed", "垂直速度", ("B02", "R07")),
    "A01": ("airspeed", "Airspeed", "指示空速 IAS", ("B01", "B02")),
    "R02": ("marine_radar", "MarineRadar", "船用导航雷达 PPI", ("M01", "R03", "R04")),
    "R01": ("weather_radar", "WeatherRadar", "机载气象雷达 WX", ("R20", "R10")),
    "M04": ("rudder_angle", "RudderAngle", "舵角及舵令", ("M06", "B03")),
    "M01": ("marine_heading", "MarineHeading", "船首向与对地航迹", ("M02", "B03")),
    "A05": ("heading", "Heading", "航向仪", ("B02",)),
    "A02": ("attitude", "Attitude", "姿态仪", ("B01", "B02")),
}


def _create(code, *, deferred=False):
    from .page import create_page
    key, name, title, _ = _ENTRIES[code]
    return create_page(code, key, name, title, deferred=deferred)


def related_keys(key):
    for page, _, _, related in _ENTRIES.values():
        if page == key:
            return [_ENTRIES[other][0] for other in related if other in _ENTRIES]
    return []


def supporting_types(key):
    """通用读数的完整定义在姿态仪中提供，避免同一类型产生上百个搜索结果。"""
    if key in ("synthetic_vision_view", "head_up_display"):
        return (components.ProjectedScene,)
    if key == "attitude":
        return (components.Reading, components.FrameMeta, components.DataMap,
                components.EchoFrame, components.FlightFrame, components.VesselFrame,
                components.PanelFrame, components.TargetBatch, components.ViewState,
                components.MapTransform)
    return ()


INSTRUMENT_CLASSES = {key: name for key, name, _, _ in _ENTRIES.values()}
INSTRUMENT_ALIASES = {row[0]: (code,) for code, row in _ENTRIES.items()}


def _sections():
    for prefix, (section, heading) in _DOMAINS.items():
        pages = [(key, name + " " + title, partial(_create, code, deferred=True))
                 for code, (key, name, title, _) in sorted(_ENTRIES.items()) if code.startswith(prefix)]
        if pages:
            yield section, heading, pages


INSTRUMENT_SECTIONS = tuple(_sections())
