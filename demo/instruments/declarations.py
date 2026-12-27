# -*- coding: utf-8 -*-
"""供开发手册展开阅读的输入结构、嵌套字段、显示默认值与单位约定。"""

from __future__ import annotations


SCHEMAS = {
    "RotorcraftDisplay.set_frame": "rotor:A46, torque:A33, controls:A47, forward:m_s?, right:m_s?, height:A12",
    "GroundStationDisplay.set_frame": "vehicle:str, attitude:A02, path:point[], battery:C06, link:A48, home:A49, fix:C03",
    "HeadUpDisplay.set_frame": "scene_id:str, fov:deg, calibrated:bool, attitude:A02, airspeed:A01, altitude:A03, heading:A05, vector:point?, director:A08?",
    "SideScanSonar.set_echo_frame": "port:int[][], starboard:int[][], times:datetime[], slant_range:m, valid:bool[][]",
    "ForwardSonar.set_echo_frame": "sensor:str, ahead:m[], depth:m[], bins:int[][], covered:bool[][], pitch:deg",
    "SyntheticVisionView.set_view_state": "surface_id:str, pose_at:datetime, fov:deg, pitch:deg, roll:deg, registered:bool",
    "DscCallLog.set_data": "calls:{kind:str, mmsi:str, at:datetime, pos:point?}[]",
    "WindShiftHistory.set_data": "samples:{at:datetime, wind:deg, baseline:deg, tack:str}[], ref:str",
    "RaceStartLine.set_data": "port_end:point?, starboard_end:point?, bow:point, crossing:point?, start:datetime, now:datetime, delta:s?",
    "SailingPolar.set_data": "version:str, tws:kt, twa:deg, actual:kt, target:kt?, curve:{angle:deg, speed:kt}[]",
    "SailingLaylines.set_data": "target:point, port:point[], starboard:point[], port_at:datetime?, starboard_at:datetime?, model_at:datetime",
    "WaveConditions.set_data": "height:m, period:s?, angle:deg?, direction:str, ref:str, observed_at:datetime",
    "BallastFlowDiagram.set_frame": "nodes:{id:str, kind:str, state:str}[], pipes:{start:str, end:str, flow:m3_h?}[]",
    "AzimuthThruster.set_data": "unit_id:str, location:str, ordered:deg?, actual:deg, thrust:pct, vector_kind:str",
    "MooringLineLoad.set_data": "lines:{id:str, lead:str, load:kn_force?, peak:kn_force?, limit:kn_force}[]",
    "DynamicPositionOffset.set_data": "target:point, position:point?, east:m?, north:m?, radius:m, heading:deg?",
    "EnergyVariometer.set_data": "rate:m_s, mode:str, average:m_s?, window:s",
    "HomeVector.set_data": "home_id:str?, distance:m?, bearing:deg?, relative_alt:m?, reference:str",
    "DroneLinkStatus.set_data": "directions:str[], age:ms[], loss:pct[], rssi:float[], unit:str, window:s",
    "RotorControlPositions.set_frame": "collective:pct, lateral:pct, forward:pct, pedals:pct",
    "RotorTachometer.set_data": "nr:rpm, ne:rpm, ref_nr:rpm, ref_ne:rpm",
    "EngineRoomDisplay.set_frame": "propulsion:M11, engine:M26, power:M28, tanks:M29, fuel_path:{tank:str, pump:str, running:bool?, valve_open:bool?, engine:str}[], bus_load:pct?",
    "DockingDisplay.set_frame": "length:m, beam:m, motion:M17, berth:M18, thrusters:M19?, rudder:M04?",
    "FlightManagementPanel.set_frame": "page:str, rows:{key:str, left:str, right:str}[], scratch:str, revision:int, status:str",
    "MultiFunctionDisplay.set_frame": "page:str, layout:str, navigation:B04?, engine:B08?, systems:B09?, alerts:C02",
    "AircraftSystemsDisplay.set_frame": "page:str, fuel:A38?, controls:A41?, pressure:A42?, hydraulic:A43?, electric:A44?, focus:str?, load:pct?, faults:str[]?",
    "ChannelComparison.set_data": "metric:str, unit:str, channels:{id:str, value:float?, state:str}[]",
    "ReferenceBadge.set_data": "unit:str, reference:str, source:str, label:str",
    "InstrumentEventLog.set_data": "events:{id:str, source:str, source_at:datetime, received_at:datetime, revision:int, history:str[]}[]",
    "BatteryMonitor.set_data": "packs:{id:str, charge:pct, voltage:v, current:a, power:kw, temp:celsius, remaining:s?, estimated:datetime?}[]",
    "InstrumentClock.set_data": "utc:datetime, zone:str, elapsed:s, remaining:s?, state:str, clock:str",
    "RadarZoneLayer.set_data": "zones:{id:str, vertices:point[], enabled:bool}[], version:int, editable:bool",
    "ParallelIndexLayer.set_data": "lines:{id:str, angle:deg, offset:nm, side:str}[], reference:str",
    "DepthContourLayer.set_data": "requested:m, effective:m, datum:str, contours:{depth:m, path:point[]}[], soundings:{pos:point, depth:m}[], revision:int?, surface_id:str?, source:str?",
    "AirportSurfaceView.set_view_state": "airport:str, surface_id:str, cycle:str, own:point?, accuracy:m?, heading:deg?, center:point?",
    "LightningLayer.set_data": "events:{id:str, bearing:deg, range:nm?, age:s, source:str}[]",
    "NavigationLightStatus.set_data": "lamps:{id:str, location:str, ordered:bool, actual:bool?, fault:str?}[]",
    "NavtexInbox.set_frame": "messages:{station:str, category:str, serial:str, at:datetime, body:str, quality:str, read:bool}[]",
    "VoyageRecorderStatus.set_data": "mode:str, channels:{id:str, samples:str[]}[], written_at:datetime?, storage_fault:bool?, online:bool",
    "BridgeWatchStatus.set_data": "mode:str, phase:str, remaining:s?, fault:bool?, online:bool",
    "TideStationCurve.set_data": "station:str, datum:str, samples:{at:datetime, height:m, forecast:bool}[], turns:{at:datetime, high:bool}[]",
    "DraftAndTrim.set_data": "forward:m?, midship:m?, aft:m?, trim:m?, positive:str",
    "BilgeMonitor.set_data": "space:str, high:bool?, level:cm?, pump:str, pump_fault:bool?",
    "MarineSwitchboard.set_frame": "generators:{id:str, bus:str, breaker:str, power:kw}[], buses:{id:str, volts:v, frequency:hz}[], tie:str",
    "MarineFuelEndurance.set_data": "flow:l_h, available:l, capacity:l, hours:h?, range_nm:nm?, speed_ref:str",
    "ShaftPower.set_data": "shaft_id:str, speed:rpm?, torque:kn_m?, power:kw?",
    "PropellerPitch.set_data": "shaft_id:str, ordered:float?, actual:float, unit:str, zero:float",
    "BerthApproach.set_data": "side:str, bow_gap:m, stern_gap:m, bow_rate:cm_s?, stern_rate:cm_s?",
    "ManOverboardMarker.set_data": "event_id:str, initial:point, at:datetime, latest:point?, updated_at:datetime?, source:str",
    "KeelClearanceProfile.set_data": "profile:{along:nm, clearance:m?, at:datetime}[], issued_at:datetime",
    "CylinderTemperatures.set_data": "cyl:int[], cht:celsius[], egt:celsius[], peaks:celsius[]?",
    "PistonPower.set_frame": "engine:str, speed:rpm, map_inhg:float",
    "ShaftTorque.set_data": "shaft:str, torque_nm:float?, torque_pct:pct?, rated_nm:float?, limit_nm:float?",
    "AutothrottleStatus.set_data": "state:str, mode:str, unit:str, targets:float[], actual:float[], ids:str[]",
    "AudioSelector.set_frame": "mic:str, monitors:str[], receiving:str[], isolation:str, volume:pct",
    "NavigationPerformance.set_data": "leg:str, rnp:nm, anp:nm?, monitor:str",
    "RadioMagneticIndicator.set_data": "heading:deg, bearings:deg[], stations:str[], sources:str[], reference:str",
    "AirTemperature.set_data": "oat:celsius, sat:celsius, tat:celsius, probes:str[]",
    "LoadFactor.set_data": "normal_g:float, min_g:float, max_g:float, window:s",
    "MachReadout.set_data": "mach:float, limit:float?, source:str",
    "IceProtection.set_frame": "zones:str[], selected:bool[], status:str[], ice:str",
    "AircraftElectrical.set_frame": "sources:str[], volts:v[], amps:a[], freq:hz[]?, contacts:str[], tie:str, buses:str[]",
    "AircraftHydraulics.set_frame": "circuits:str[], pressure:psi[], fluid:pct[], pump:str[], valve:str[]",
    "CabinPressure.set_frame": "cabin_alt:ft, cabin_rate:ft_min, differential:psi",
    "FlightControlSurfaces.set_frame": "ids:str[], ordered:deg[], actual:deg[], available:bool[]",
    "BridgeDisplay.set_frame": "conning:B03, radar:R02?, tracks:R03, chart:R14?, selected:str?, alerts:C02",
    "EngineAlertDisplay.set_frame": "engines:A10, phase:str, alerts:C02",
    "NavigationDisplay.set_frame": "map_data:R24, leg:A29, heading:A05, radar:R01?, traffic:R06?, waypoint_ids:str[]?",
    "EchoSounder.set_echo_frame": "sensor:str, at:datetime[], depth:m[], strength:int[][], valid:bool[], datum:str",
    "RadarStatusBar.set_data": "device:str, mode:str, range:nm, gain:str, tilt:deg?, sea:pct?, rain:pct?, revision:int",
    "TargetTrailLayer.set_data": "track_id:str, mode:str, path_type:str, points:point[], age:s[], origin:point",
    "ChartCoverage.set_data": "cell_id:str, edition:str, updated:datetime, compiled_scale:int, view_scale:int, coverage:str, cells:str[][]?",
    "NauticalChartView.set_view_state": "surface_id:str, center:point, scale:int, projection:str, revision:int, own:point?, heading:deg?, track:deg?, route:point[]?",
    "DatalinkWeatherLayer.set_data": "product:str, issued_at:datetime, valid_until:datetime, bounds:point[], bins:int[][], covered:bool[][]",
    "TerrainAwareness.set_data": "bounds:point[], relative_height:ft[][], covered:bool[][], obstacles:point[], taws:str",
    "AviationMapView.set_view_state": "surface_id:str, own:point?, track:deg?, heading:deg?, flight_plan:point[], active_leg:int, cycle:str, fix:str",
    "ResolutionAdvisoryLayer.set_data": "state:str, restricted:ft_min[][], indicated:ft_min[][], expires:datetime",
    "VerticalProfile.set_data": "distance:nm[], terrain:ft?[], path:ft[], own_alt:ft, constraints:{at:nm, alt:ft}[], datum:str, basis:str",
    "HeadingSourceMonitor.set_data": "primary:str, sources:{id:str, heading:deg?, ref:str, at:datetime, quality:str}[]",
    "SailingVmg.set_data": "modes:{kind:str, vmg:kt, speed:kt, delta:deg, target:str, source:str}[]",
    "MarineInclinometer.set_data": "heel:deg, port_peak:deg, starboard_peak:deg, period:s?, window:s",
    "TankLevelBank.set_data": "tanks:{id:str, fluid:str, level:m?, volume:m3?, capacity:m3, source:str}[]",
    "MarineEngineVitals.set_frame": "engine_id:str, channels:{name:str, value:float?, unit:str, low:float, high:float}[]",
    "EngineOrderTelegraph.set_data": "station:str, order:str, ordered_at:datetime, reply:str?, replied_at:datetime?",
    "TunnelThruster.set_data": "units:{id:str, ordered:pct?, actual:pct?, state:str}[]",
    "DockingVelocity.set_data": "surge:cm_s, bow:cm_s?, stern:cm_s?, reference:str",
    "AnchorWatchPlot.set_data": "anchor:point, radius:m, track:{pos:point, at:datetime}[], outside:bool?",
    "WheelOverIndicator.set_data": "to_line:nm, remaining:s, radius:m, turn:deg, passed:bool, waypoint:str",
    "VoyageLegTable.set_data": "revision:str, active:str, legs:{id:str, end:point, course:deg, length:nm}[], draft:str?",
    "LandingGear.set_data": "gear:str[], locks:str[], doors:str[], handle:str",
    "HighLiftDevices.set_data": "handle:str, flaps:deg[], slats:deg[], moving:bool[]",
    "AircraftFuelSystem.set_frame": "ids:str[], fuel:kg[], usable:kg[], pumps:bool[], crossfeed:str, flow:bool[]",
    "FuelConsumption.set_data": "ids:str[], flow:float[], used:float[], unit:str, elapsed:s, density_kg_l:float?",
    "EngineOil.set_frame": "engine:str, pressure:psi, temperature:celsius",
    "TurbineTemperature.set_data": "engine:str, probe:str, temperature:celsius, phase:str, limit:celsius?",
    "TurbineSpeed.set_data": "engine:str, rotors:str[], speeds:pct[], limits:pct[], refs:rpm[]",
    "FlightTrim.set_data": "pitch:pct, roll:pct, yaw:pct, neutral:pct[]",
    "FlightLegProgress.set_data": "start:str, end:str, track:deg, remaining:nm, total:nm, eta:datetime, reference:str",
    "AutoflightSelector.set_frame": "ias:kt, heading:deg, alt:ft, vs:ft_min, sel_ias:kt?, sel_mach:float?, sel_hdg:deg, sel_alt:ft, sel_vs:ft_min",
    "TransponderPanel.set_frame": "code:str, mode:str, ident:bool, reported:ft?",
    "NavTuner.set_data": "receiver:str, active:mhz, standby:mhz, ident:str?, status:str",
    "ComTuner.set_data": "radio:str, active:str, standby:str, spacing:khz, activity:str",
    "ApproachMinimums.set_data": "kind:str, minimum:ft, source:str, current:ft, reached:bool",
    "DmeReadout.set_data": "station:str, slant:nm, closing:kt, hold:bool, source:str",
    "ApproachDeviation.set_data": "lat_source:str, vert_source:str, lat_dots:float?, vert_dots:float?, full_dots:float",
    "CourseDeviation.set_data": "source:str, course:deg, deviation:float, full:float, unit:str, flag:str",
    "AirDataVector.set_frame": "tas:kt, gs:kt, wind_from:deg?, wind_speed:kt, reference:str, heading:deg",
    "RadioAltimeter.set_data": "height:ft, sensor:str, in_range:bool",
    "AngleOfAttack.set_data": "angle:deg?, ratio:float?, config_id:str, probe:str",
    "ReplayTimeline.set_data": "duration:s, cursor:s, rate:float, paused:bool, tracks:str[], gaps:{track:str, start:s, end:s}[], markers:s[]",
    "SourceStatus.set_data": "channels:{key:str, device:str, age:s, ttl:s, state:str, reason:str?, previous:str?}[]",
    "GnssStatus.set_data": "fix:str, used:int, accuracy:m?, correction:str, integrity:str, satellites:{id:str, az:deg, el:deg, used:bool}[]?",
    "AlertList.set_data": "events:{id:str, source:str, level:str, title:str, raised:datetime, ack:datetime?, cleared:datetime?, state:str}[]",
    "TargetSelector.set_data": "active:float, draft:float, measured:float?, unit:str, reference:str, request_id:str?, state:str, revision:int?, mode:str?, reason:str?",
    "PropulsionMonitor.set_frame": "shafts:{id:str, order:str, speed:rpm?, rotation:str, valid:bool}[]",
    "LegProgress.set_data": "leg_id:str, origin:str, target:str, remaining:nm, eta:datetime?, planned:deg, bearing:deg, ref:str, fraction:float?",
    "CrossTrackError.set_data": "distance:nm, side:str, leg_id:str",
    "Wind.set_data": "winds:{kind:str, speed:kt, from_angle:deg, angle_ref:str, speed_ref:str}[]",
    "Current.set_data": "set_angle:deg?, drift:kt, reference:str, source:str",
    "EngineCluster.set_frame": "ids:str[], n1:pct[], egt:celsius[], oil:psi[], phase:str",
    "FlightModeAnnunciator.set_data": "thrust:str, lateral:str, vertical:str, ap:str, lat_arm:str?, vert_arm:str?, thrust_arm:str?",
    "FlightDirector.set_data": "pitch_cmd:deg, roll_cmd:deg, pitch:deg, roll:deg, active:bool, mode:str",
    "HSI.set_data": "heading:deg, course:deg, source:str, deviation:float, full:float, unit:str, flag:str, reference:str",
    "Airspeed.set_data": "ias:kt",
    "Attitude.set_data": "pitch:deg, roll:deg",
    "BaroAltitude.set_data": "altitude:ft, pressure_mode:str, pressure_setting:hpa",
    "TurnCoordinator.set_data": "turn_indication:float?, slip:float?, turn_rate:deg_s?",
    "Heading.set_data": "heading:deg, selected_heading:deg?, reference:str",
    "VerticalSpeed.set_data": "vertical_speed:ft_min, selected_rate:ft_min?",
    "MarineHeading.set_data": "heading:deg, course_over_ground:deg?, heading_ref:str, course_ref:str",
    "MarineSpeed.set_data": "speed_over_ground:kt?, speed_through_water:kt?, sog_source:str, stw_source:str",
    "RateOfTurn.set_data": "rate_of_turn:deg_min, derived:bool",
    "RudderAngle.set_data": "actual:deg, ordered:deg?, rudder_id:str",
    "Depth.set_data": "depth:m, reference:str, transducer_id:str",
    "SteeringMode.set_data": "mode:str, control_source:str, active_target:deg?, target_type:str, feedback_at:datetime",
    "WeatherRadar.set_echo_frame": "scan_id:str, range:nm, sector:deg[], intensity:int[][], valid:bool[][], reason:str[][]?, tilt:deg, gain:str, mode:str",
    "MarineRadar.set_echo_frame": "scan_id:str, range:nm, own:point?, heading:deg?, reference:str, intensity:int[][], valid:bool[][]",
    "VesselTargetLayer.set_targets": "source:str, tracks:{id:str, pos:point, course:deg?, speed:kt?, age:s, state:str, link:str?}[]",
    "BearingRangeTool.set_data": "markers:{id:str, origin:point, bearing:deg, radius:nm, ref:str}[]",
    "VesselTargetCard.set_data": "source:str, track_id:str, bearing:deg, distance:nm, cpa:nm?, tcpa:s?, age:s",
    "AirTrafficDisplay.set_targets": "source:str, traffic:{id:str, bearing:deg?, range:nm?, relative_alt:ft?, trend:str, state:str}[]",
    "SixPack.set_frame": "airspeed:A01, attitude:A02, baro_altitude:A03, turn:A04, heading:A05, climb:A06",
    "PrimaryFlightDisplay.set_frame": "airspeed:A01, attitude:A02, baro_altitude:A03, turn:A04, heading:A05, climb:A06",
    "ConningDisplay.set_frame": "heading:M01, speed:M02, turn:M03, rudder:M04, depth:M05, steering:M06",
}


def describe(cls, name):
    """从类型读取实际默认值与合法范围，不实例化控件或读取样例数据。"""
    schema = SCHEMAS.get(f"{cls.__name__}.{name}")
    if schema:
        notes = ["输入字段", schema, "数字按字段标出的单位传入。各通道可使用 Reading 标记来源、质量和有效期。"]
        if "?" in schema:
            notes.append("带 ? 的字段可以省略。")
        if "point" in schema:
            notes.append("point 按纬度、经度排列，单位为度。")
        if "datetime" in schema:
            notes.append("datetime 需要带时区。")
        if name == "set_frame":
            notes.append("编号对应子表的输入结构。可按编号在侧栏搜索。")
        return "\n".join(notes)
    if name == "set_config" and getattr(cls, "_defaults", None):
        lines = ["显示选项和默认值"]
        for key, default in cls._defaults.items():
            hint = ""
            if key in getattr(cls, "_limits", {}):
                low, high = cls._limits[key]
                hint = f"  范围 {low} 至 {high}"
            if key in getattr(cls, "_choices", {}):
                hint = "  可选 " + "、".join(map(repr, cls._choices[key]))
            lines.append(f"{key} = {default!r}{hint}")
        return "\n".join(lines)
    if name == "set_texts":
        return "title 为标题。字段名可独立指定，unit.字段名 指定单位。通过 missing、invalid 和 stale 修改状态文字。"
    return ""
