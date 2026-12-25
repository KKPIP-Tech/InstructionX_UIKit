# -*- coding: utf-8 -*-
"""手册中可切换的业务输入。全部状态来自独立示例的副本。"""

from InstructionX_UIKit.components import Reading


def _snapshot(frame, **values):
    """演示单字段变化时保留原始测点的元数据。"""
    return type(frame)(dict(frame, **values), meta=frame.meta)


def alternatives(code, initial):
    if code == "A09":
        return (
            ("横向截获", {"lateral": "LOC", "lat_arm": None}),
            ("下滑道截获", {"lateral": "LOC", "vertical": "GS", "lat_arm": None, "vert_arm": None}),
            ("自动驾驶断开", {"ap": "OFF"}),
        )
    if code == "A07":
        return (
            ("切换导航源", {"source": "ILS", "unit": "dot", "full": 2, "deviation": -.8, "flag": "TO"}),
            ("导航源失效", {"source": Reading(quality="invalid")}),
        )
    if code == "A10":
        return (
            ("右发转速失效", {"n1": [85, Reading(quality="invalid")]}),
            ("左发停转", {"n1": [0, 82.8], "egt": [46, 639], "oil": [0, 57]}),
            ("单路温度过期", {"egt": [Reading(quality="stale"), 639]}),
        )
    if code == "M07":
        a, b = initial["winds"]
        return (
            ("来自正北", {"winds": [dict(a, from_angle=0), b]}),
            ("仅有真风", {"winds": [a]}),
            ("仅有视风", {"winds": [b]}),
        )
    if code == "M08":
        return (("向东流", {"set_angle": 90}), ("静流", {"drift": 0, "set_angle": None}))
    if code == "M09":
        return (("切至下一航段", {"leg_id": "L04", "origin": "WP04", "target": "WP05",
                                "remaining": 6.3, "eta": None, "planned": None, "bearing": None,
                                "fraction": None}),)
    if code == "M10":
        return (("航线左侧", {"side": "port"}), ("超出量程", {"distance": .9}),
                ("切至下一航段", {"leg_id": "L04", "distance": None, "side": None}))
    if code == "M11":
        a, b = initial["shafts"]
        return (
            ("停转与缺测", {"shafts": [dict(a, speed=0), dict(b, speed=None)]}),
            ("单轴传感器失效", {"shafts": [a, dict(b, valid=False)]}),
            ("交换显示顺序", {"shafts": [b, a]}),
        )
    if code == "C02":
        rows = initial["events"]
        return (("已解除但未确认", {"events": [dict(rows[0], state="cleared",
                 cleared=rows[0]["raised"].replace(minute=28)), *rows[1:]]}),
                ("来源断流", {"events": Reading(rows, quality="stale")}))
    if code == "C03":
        return (
            ("低精度", {"accuracy": 26.4, "integrity": "suspect"}),
            ("推算定位", {"fix": "DR", "accuracy": None, "used": 0, "satellites": []}),
            ("定位不可用", {"fix": "NO FIX", "used": 0, "accuracy": None, "correction": None,
                       "integrity": "invalid", "satellites": None}),
        )
    if code == "C04":
        rows = initial["channels"]
        return (("航向源切换", {"channels": [dict(rows[0], device="GYRO 3", previous="GYRO 2",
                                             age=0, state="valid", reason="已切换"), *rows[1:]]}),)
    if code == "A11":
        return (("无对应标定", {"config_id": "FLAP 20"}), ("超出标尺", {"angle": 18}),
                ("零角度", {"angle": 0}), ("探头失效", {"angle": Reading(quality="invalid")}))
    if code == "A12":
        return (("地表零英尺", {"height": 0}), ("超出探测范围", {"height": None, "in_range": False}),
                ("传感器失效", {"sensor": Reading(quality="invalid")}))
    if code == "A14":
        return (("静风", {"wind_speed": 0, "wind_from": None}), ("正东来风", {"wind_from": 90}),
                ("失去北向基准", {"reference": None}), ("航向失效", {"heading": Reading(quality="invalid")}))
    if code == "A17":
        return (("卫星导航", {"source": "GNSS", "flag": "TO", "unit": "NM", "full": 1, "deviation": -.25}),
                ("右偏越界", {"deviation": 14}), ("背台", {"flag": "FROM"}), ("导航失效", {"flag": "OFF"}))
    if code == "A20":
        return (("跟随选台", {"station": "SFO", "hold": False, "source": "DME2", "slant": 8.7}),
                ("离台", {"closing": -34}), ("失去台标", {"station": Reading(quality="invalid")}))
    if code == "A23":
        return (("发射状态", {"activity": "TX"}), ("切换电台", {"radio": "COM2", "standby": "118.025"}),
                ("间隔不可用", {"spacing": None}))
    if code == "A24":
        return (("已调谐未识别", {"active": 110.3, "standby": 113.7, "status": "TUNED", "ident": None}),
                ("识别新台站", {"active": 110.3, "standby": 113.7, "ident": "SFO"}),
                ("失去信号", {"status": "OFF", "ident": None}))
    if code == "A26":
        return (("识别灯亮", {"ident": True}), ("无报告高度", {"reported": None}),
                ("切至待机", {"mode": "STBY", "ident": False}))
    if code == "A27":
        return (("改用马赫数", {"sel_ias": None, "sel_mach": .72}), ("航向过北", {"sel_hdg": 359}),
                ("实测高度失效", {"alt": Reading(quality="invalid")}))
    if code == "A29":
        return (("切换航段", {"start": "BIRCH", "end": "DELTA", "remaining": 34, "total": 34,
                         "track": 146, "eta": None}), ("到达终点", {"remaining": 0}))
    if code == "A30":
        return (("中立点偏置", {"neutral": [12, -3, 6]}), ("横滚通道失效", {"roll": Reading(quality="invalid")}),
                ("俯仰超过标尺", {"pitch": 112}))
    if code == "A31":
        return (("超过百分之百", {"speeds": [102.3, 114]}), ("单转子无效", {"speeds": [None, 88.1]}),
                ("切换发动机", {"engine": "R", "rotors": ["Ng"], "speeds": [85],
                         "limits": [99], "refs": [14000]}))
    if code == "A32":
        return (("改用 ITT", {"probe": "ITT", "temperature": 531, "limit": 785}),
                ("阶段无上限", {"phase": "IDLE", "limit": None}),
                ("换发与测点", {"engine": "R", "probe": "TGT", "temperature": 773, "limit": 850}))
    if code == "A36":
        return (("低压高温", {"pressure": 22, "temperature": 134}),
                ("仅压力失效", {"pressure": Reading(quality="invalid")}),
                ("仅温度失效", {"temperature": None}))
    if code == "A37":
        return (("体积输入", {"unit": "L", "flow": [1050, 1018.75], "used": [787.5, 768.75], "density_kg_l": .8}),
                ("缺少右发累计量", {"used": [630, None]}), ("流量归零", {"flow": [0, 0]}))
    if code == "A38":
        return (("交输开但无流动", {"crossfeed": "OPEN", "flow": [False, False]}),
                ("右箱失效", {"fuel": [1180, None], "usable": [1160, None]}),
                ("单泵工作", {"pumps": [True, False], "flow": [True, False]}))
    if code == "A39":
        return (("左右不同步", {"flaps": [10, 5], "moving": [False, True, False, False]}),
                ("左缝翼失效", {"slats": [None, 12]}), ("仅挡位改变", {"handle": "20"}))
    if code == "A40":
        return (("收上锁定", {"locks": ["UP"]*3, "doors": ["SHUT"]*3, "handle": "UP"}),
                ("反馈冲突", {"locks": ["DOWN", "CONFLICT", None], "doors": [None, "OPEN", "SHUT"]}),
                ("仅手柄变化", {"handle": "UP"}))
    if code == "M12":
        return (("宿主启用草稿", {"revision": "R08", "active": "WP05", "draft": None}),
                ("草稿撤回", {"draft": None}), ("活动点未接入", {"active": "WP09"}))
    if code == "M13":
        return (("已过转舵线", {"passed": True, "to_line": -.01, "remaining": -3}),
                ("计划左转", {"turn": -45, "radius": 180}), ("失去过线状态", {"passed": None}))
    if code == "M15":
        return (("定位中断", {"track": None, "outside": None}),
                ("上游报告越界", {"track": [*initial["track"][:-1], dict(initial["track"][-1],
                                          pos=(37.8078, -122.37888))], "outside": True}),
                ("新锚位无定位", {"anchor": (37.809, -122.376), "track": [], "outside": None}))
    if code == "M17":
        return (("艏艉反向", {"bow": -6, "stern": 12, "surge": 0}), ("艉测点失效", {"stern": None}),
                ("切换对水", {"reference": "water", "surge": -7}))
    if code == "M19":
        return (("指令与反馈异向", {"units": [dict(initial["units"][0], actual=-18), initial["units"][1]]}),
                ("停机与故障", {"units": [dict(initial["units"][0], actual=0, state="STOPPED"),
                                    dict(initial["units"][1], actual=None, state="FAULT")]}))
    if code == "M22":
        return (("等待新回令", {"order": "FULL", "ordered_at": initial["ordered_at"].replace(second=33)}),
                ("回令一致", {"reply": "HALF", "replied_at": initial["ordered_at"].replace(second=15)}),
                ("回令未接入", {"reply": None, "replied_at": None}))
    if code == "M26":
        return (("冷却异常", {"channels": [*initial["channels"][:2], dict(initial["channels"][2], value=104)]}),
                ("单路失效", {"channels": [dict(initial["channels"][0], value=None), *initial["channels"][1:]]}),
                ("切至主机二", {"engine_id": "ME2", "channels": [
                    dict(initial["channels"][1], value=62, high=82),
                    dict(initial["channels"][2], value=86, high=98)]}))
    if code == "M29":
        return (("仅有液位", {"tanks": [dict(initial["tanks"][0], volume=None), *initial["tanks"][1:]]}),
                ("标定溢出", {"tanks": [*initial["tanks"][:3], dict(initial["tanks"][3], volume=28)]}),
                ("舱柜重排", {"tanks": list(reversed(initial["tanks"]))}))
    if code == "M32":
        return (("左舷横倾", {"heel": -9.2}), ("周期缺测", {"period": None}),
                ("超出弧尺", {"heel": 33, "starboard_peak": 37}), ("横倾仪失效", {"heel": None}))
    if code == "M36":
        return (("无风向目标", {"modes": initial["modes"][:1]}),
                ("背离航标", {"modes": [dict(initial["modes"][0], delta=120, vmg=-4), initial["modes"][1]]}),
                ("校验投影", {"modes": [dict(initial["modes"][0], vmg=20)]}))
    if code == "M46":
        return (("主用失效", {"sources": [dict(initial["sources"][0], quality="invalid"), *initial["sources"][1:]]}),
                ("时间错位", {"sources": [*initial["sources"][:2],
                    dict(initial["sources"][2], at=initial["sources"][2]["at"].replace(second=2)),
                    initial["sources"][3]]}),
                ("外部切换主用", {"primary": "GYRO2"}))
    if code == "R09":
        return (("切换航迹基线", {"basis":"track", "path":[6200]*21, "constraints":[]}),
                ("高程基准冲突", {"terrain": Reading(initial["terrain"], reference="AGL")}),
                ("中段缺测", {"terrain": [*initial["terrain"][:6], *([None]*8), *initial["terrain"][14:]]}))
    if code == "R24":
        return (("推算位置", {"fix":"DR"}), ("定位丢失", {"fix":"LOST", "own":None}),
                ("图源无权限", {"surface_id":"denied"}), ("资料过期", {"surface_id":"expired"}),
                ("航迹基准冲突", {"track":Reading(82,reference="M")}))
    if code == "R14":
        return (("过比例", {"scale":245000}), ("失去船位", {"own":None}),
                ("未授权", {"surface_id":"denied"}), ("图源过期", {"surface_id":"expired"}),
                ("边界部分覆盖", {"own":None,"center":(37.04,-123.2),"scale":260000}),
                ("投影不匹配", {"projection":"unsupported"}), ("无覆盖", {"surface_id":"empty"}))
    if code == "R15":
        return (("回填 D-23", {"cell_id":"D-23","edition":"05","view_scale":500000}),
                ("回填 D-35", {"cell_id":"D-35","edition":"12","view_scale":750000}),
                ("缺图", {"coverage":"uncovered"}), ("已移除", {"coverage":"removed"}),
                ("完整覆盖", {"coverage":"full","cells":[["D-23","D-24"],["D-35","D-36"]],"view_scale":500000}))
    if code == "R21":
        return (("最新时窗", {"strength":[list(reversed(row)) for row in initial["strength"]], "valid":[True]*len(initial["at"])}),
                ("单值趋势", {"depth":[8+abs(i%48-24)*.13 for i in range(len(initial["at"]))],"strength":[]}),
                ("全列中断", {"valid":[False]*len(initial["at"])}),
                ("深度基准不符", {"depth":Reading(initial["depth"],reference="KEEL")}))
    if code == "B04":
        return (("气象待机", {"radar":dict(initial["radar"],mode="STBY")}),
                ("失去真航向", {"heading":dict(heading=70,reference="M")}),
                ("无交通源", {"traffic":None}), ("无图面权限", {"map_data":dict(initial["map_data"],surface_id="denied")}))
    if code == "B08":
        return (("左发温度失效", {"engines":dict(initial["engines"],egt=[None,692])}),
                ("交换列顺序", {"engines":dict(initial["engines"],ids=["R","L"],n1=[81.7,82.5],egt=[692,684],oil=[56,58])}),
                ("告警源中断", {"alerts":Reading(quality="stale")}),
                ("发动机数据中断", {"engines":Reading(quality="invalid")}))
    if code == "B10":
        return (("海图不可用", {"chart":dict(initial["chart"],surface_id="denied")}),
                ("雷达无船位", {"radar":dict(initial["radar"],own=None)}),
                ("船位不同步", {"chart":dict(initial["chart"],own=(37.812,-122.377))}),
                ("仅雷达", {"chart":None}),
                ("目标来源中断", {"tracks":Reading(quality="stale")}))
    if code == "A41":
        return (("右副翼不可用", {"available": [True, False, True, True]}),
                ("左右扰流板独立", {"ids": ["SPL L", "SPL R"], "ordered": [4, 8],
                                 "actual": [3, 8], "available": [True, True]}))
    if code == "A42":
        return (("高度保持", {"cabin_rate": 0}), ("减压", {"cabin_rate": 830, "differential": 0}),
                ("下降", {"cabin_rate": -190}), ("压差缺测", {"differential": None}))
    if code == "A43":
        return (("已开泵但没有压力", {"pressure": [0, 2960]}),
                ("未知阀位", {"valve": [None, "CLOSED"]}),
                ("压力探头断开", {"pressure": [3010, None]}))
    if code == "A44":
        return (("联络闭合", {"tie": "CLOSED", "contacts": ["CLOSED", "OPEN"]}),
                ("右侧触点未知", {"contacts": ["CLOSED", None], "buses": ["ON", None]}),
                ("未提供频率", {"freq": None}))
    if code == "A45":
        return (("已选但失效", {"status": ["FAULT", "ON", "ON", "HEAT"]}),
                ("防护关闭仍有结冰", {"selected": [False]*4, "status": ["OFF"]*4}),
                ("探测器断开", {"ice": None}))
    if code == "A15":
        return (("负过载", {"normal_g": -.7, "min_g": -.9}),
                ("回放到较短窗口", {"min_g": .7, "max_g": 1.5, "window": 10}),
                ("未提供峰值", {"min_g": None, "max_g": None}))
    if code == "A16":
        return (("静温探头断开", {"sat": None}), ("跨零读数", {"oat": -2, "sat": 0, "tat": 4}))
    if code == "A19":
        return (("一号台失锁", {"bearings": [None, 132]}),
                ("航向失效", {"heading": None}), ("跨过北向", {"heading": 359, "bearings": [2, 351]}))
    if code == "A22":
        return (("进入下一段等待更新", {"leg": "BIRCH-PINE", "anp": None, "monitor": "WAIT"}),
                ("实际值超出要求", {"anp": .41, "monitor": "CHECK"}))
    if code == "A25":
        return (("静音仍接收", {"volume": 0}), ("单路监听", {"monitors": ["COM2"]}),
                ("接收信号缺失", {"receiving": None}))
    if code == "A28":
        return (("已脱开", {"state": "DISENGAGED"}), ("预位", {"state": "ARMED"}),
                ("空速控制", {"mode": "SPD", "unit": "kt", "targets": [172, 172], "actual": [169, 170]}),
                ("右侧反馈缺失", {"actual": [83.2, None]}))
    if code == "A33":
        return (("只有百分比", {"torque_nm": None, "torque_pct": 78}),
                ("额定值缺失", {"rated_nm": None}), ("零扭矩", {"torque_nm": 0}))
    if code == "A34":
        return (("转速信号失效", {"speed": None}), ("绝对压力缺失", {"map_inhg": None}),
                ("已停机", {"speed": 0, "map_inhg": 29.6}))
    if code == "A35":
        return (("二号缸排气探头断开", {"egt": [715, None, 708, 732]}),
                ("八缸", {"cyl": list(range(1, 9)), "cht": [166, 187, 161, 185, 193, 178, 182, 189],
                         "egt": [702, 684, 711, 705, 732, 701, 696, 690], "peaks": None}))
    if code == "M14":
        return (("无预测", {"profile": [dict(row, clearance=None) for row in initial["profile"]]}),
                ("低净空区", {"profile": [dict(row, clearance=-.2) if i == 5 else row
                                       for i, row in enumerate(initial["profile"])]}))
    if code == "M18":
        return (("左舷靠泊", {"side": "port"}), ("船艉速率中断", {"stern_rate": None}), ("艏端贴岸", {"bow_gap": 0., "bow_rate": 0.}))
    if code == "M23":
        return (("右轴角度反馈", {"shaft_id": "S2", "ordered": -5, "actual": -2, "unit": "°", "zero": 2}),
                ("零桨距", {"actual": 0, "ordered": 0}), ("未收到反馈", {"actual": None}))
    if code == "M25":
        return (("反向扭矩", {"torque": -19.75}), ("功率失联", {"power": None}))
    if code == "M27":
        return (("零耗率", {"flow": 0, "hours": None, "range_nm": None}), ("对水航速估算", {"speed_ref": "STW", "range_nm": 249}),
                ("预测过期", {"hours": Reading(30, quality="stale"), "range_nm": Reading(270, quality="stale")}))
    if code == "M28":
        return (("母联闭合", {"tie": "closed"}),
                ("断路器反馈丢失", {"generators": [initial["generators"][0],
                                                dict(initial["generators"][1], breaker=None)]}),
                ("一段多机", {"generators": [*initial["generators"], dict(id="G3", bus="A", breaker="open", power=0)]}))
    if code == "M31":
        return (("仅开关反馈", {"space": "ER2", "level": None, "pump": "stopped"}),
                ("泵故障", {"pump": "stopped", "pump_fault": True}), ("高位信号未知", {"high": None}))
    if code == "M33":
        return (("艏倾为正", {"positive": "forward", "trim": -.6}), ("艉水尺缺测", {"aft": None, "trim": None}),
                ("艏倾", {"aft": 5.8, "forward": 6.4, "trim": -.6}))
    if code == "M34":
        return (("缺少垂直基准", {"datum": None}), ("潮站切换", {"station": "T04", "datum": "MSL",
                                                 "samples": [dict(r, height=r["height"]-1.7) for r in initial["samples"]]}),
                ("无预报", {"samples": initial["samples"][:7], "turns": initial["turns"][:1]}))
    if code == "M41":
        return (("视觉提醒", {"phase": "visual", "remaining": 14}), ("通信中断", {"online": False}),
                ("二级提醒", {"phase": "stage2", "remaining": 10}), ("设备故障", {"fault": True}))
    if code == "M42":
        return (("历史回放", {"mode": "replay"}), ("存储故障", {"storage_fault": True}), ("通信中断", {"online": False}))
    if code == "M45":
        return (("左舷线路异常", {"lamps": [dict(r, actual=False, fault="线路异常") if r["location"] == "port" else r
                                       for r in initial["lamps"]]}),
                ("全部待反馈", {"lamps": [dict(r, actual=None) for r in initial["lamps"]]}))
    if code == "R13":
        return (("精度不足", {"accuracy": 190}), ("位置缺测", {"own": None}), ("周期不匹配", {"cycle": "DEMO-2"}),
                ("机场无覆盖", {"airport": "UNKNOWN", "own": None, "surface_id": "empty"}))
    if code == "C05":
        return (("暂停快照", {"state": "paused"}), ("跨到翌日", {"zone": "UTC+10:00", "utc": initial["utc"].replace(hour=22)}),
                ("系统挂钟", {"clock": "wall", "state": "paused"}), ("倒计时未设置", {"remaining": None}))
    if code == "C06":
        return (("余时预测过期", {"packs": [dict(initial["packs"][0], remaining=Reading(1440, quality="stale"))]}),
                ("温度缺测", {"packs": [dict(initial["packs"][0], temp=None)]}))
    if code == "C07":
        return (("源时刻缺测", {"events": [dict(initial["events"][1], source_at=None)]}),
                ("重排记录", {"events": list(reversed(initial["events"]))}))
    if code == "B09":
        return (("一号电源电压缺测", {"electric": _snapshot(initial["electric"], volts=[None, 115]), "focus": "G1",
                              "faults": ["G1:缺少电压输入"]}),
                ("液压隔离反馈缺失", {"page": "HYD", "focus": "B", "faults": ["B:阀位未知"],
                                     "hydraulic": _snapshot(initial["hydraulic"], valve=["OPEN", None])}),
                ("查看飞控", {"page": "FCTL", "focus": "ELEV", "faults": []}))
    if code == "B05":
        return (("动力单页", {"page": "ENG", "layout": "single"}),
                ("系统分屏", {"page": "SYS"}), ("图源中断", {"navigation": None}),
                ("公共告警失联", {"alerts": None}))
    if code == "B07":
        return (("外部切换版本", {"revision": 13, "status": "新版已载入", "scratch": ""}),
                ("版本过期", {"revision": None}), ("仅剩两行", {"rows": initial["rows"][:2]}))
    if code == "B11":
        return (("左舷靠泊", {"berth": _snapshot(initial["berth"], side="port")}),
                ("只有纵向速度", {"motion": dict(surge=18, reference="ground"), "berth": None}),
                ("艉距中断", {"berth": _snapshot(initial["berth"], stern_gap=None, stern_rate=None)}),
                ("艏端贴岸", {"berth": _snapshot(initial["berth"], bow_gap=0, bow_rate=0)}))
    if code == "B12":
        return (("一号泵阀失联", {"fuel_path": [dict(initial["fuel_path"][0], running=None, valve_open=None),
                                             initial["fuel_path"][1]]}),
                ("没有油路输入", {"fuel_path": None}), ("轴转速不可用", {"propulsion": None}),
                ("母线负载缺测", {"bus_load": None}))
    if code == "A46":
        return (("双针重合", {"ne": 3780}), ("旋翼基准缺测", {"ref_nr": None}),
                ("两路分离", {"ne": 3100, "nr": 404}), ("发动机零转速", {"ne": 0}))
    if code == "A47":
        return (("周期杆居中", {"lateral": 0, "forward": 0}),
                ("脚蹬全行程", {"pedals": 100}), ("纵向通道失效", {"forward": None}))
    if code == "A48":
        return (("上行中断", {"age": [None, 130], "loss": [100, 1.5], "rssi": [None, -74]}),
                ("下行中断", {"age": [85, Reading(130, quality="stale")]}),
                ("强度未标定", {"unit": None, "rssi": [81, 58]}))
    if code == "A49":
        return (("返航点未设置", {"home_id": None}), ("更换返航点", {"home_id": "H2", "distance": 350,
                                    "bearing": 302, "relative_alt": Reading(-12, reference="H2")}),
                ("磁北输入", {"reference": "M"}), ("高度基准不同", {"relative_alt": Reading(82, reference="H0")}))
    if code == "A50":
        return (("切换净气流补偿", {"mode": "NETTO", "rate": 2.1, "average": None}),
                ("下降", {"rate": -2.6, "average": -1.4}), ("瞬时值失联", {"rate": None}),
                ("均值缺测", {"average": None}))
    if code == "M20":
        return (("艏向正东", {"heading": 90}), ("超出警戒圈", {"east": 6.4, "north": -2.1,
                                "position": (37.8039811, -122.3699272)}),
                ("定位失效", {"position": None}), ("艏向失效", {"heading": None}))
    if code == "M21":
        return (("二号测力计断线", {"lines": [dict(v, load=None) if v["id"] == "L2" else v for v in initial["lines"]]}),
                ("单缆零张力", {"lines": [dict(initial["lines"][0], load=0)]}))
    if code == "M24":
        return (("一号机喷流", {"unit_id": "AZ1", "location": "bow", "ordered": 344, "actual": 2,
                                "thrust": 38, "vector_kind": "jet"}),
                ("跨越零度", {"actual": 359, "ordered": 1}), ("实测方向失效", {"actual": None}))
    if code == "M30":
        return (("阀开但无流量", {"pipes": [dict(p, flow=0) for p in initial["pipes"]]}),
                ("逆向实测", {"pipes": [dict(p, flow=-52) for p in initial["pipes"]]}),
                ("流量反馈丢失", {"pipes": [dict(p, flow=None) for p in initial["pipes"]]}))
    if code == "M35":
        return (("改用传播方向", {"angle": 300, "direction": "to"}), ("波向暂缺", {"angle": None}),
                ("无周期反馈", {"period": None}))
    if code == "M38":
        return (("仅右舷极图", {"curve": initial["curve"][8:], "twa": -60}),
                ("左舷对比", {"twa": -60, "target": 7.4}), ("实测超量程", {"actual": 12}),
                ("目标缺失", {"target": None}))
    if code == "M39":
        return (("起航后两秒", {"now": initial["start"].replace(second=54), "delta": 6}),
                ("缺少右端", {"starboard_end": None}), ("准时到线", {"delta": 0}),
                ("几何交点待定", {"crossing": None}))
    if code == "M40":
        return (("跨越正北", {"samples": [dict(initial["samples"][i], wind=v, baseline=359)
                                  for i, v in enumerate((358, 359, 1, 3, 2))]}),
                ("中段缺测", {"samples": [dict(r, wind=None) if 42 <= i < 50 else r
                                         for i, r in enumerate(initial["samples"])]}))
    if code == "M44":
        return (("无位置报告", {"calls": [initial["calls"][0]]}),
                ("同一台号多次呼叫", {"calls": [dict(row, mmsi="001234567") for row in initial["calls"]]}),
                ("清空本地记录", {"calls": []}))
    if code == "R12":
        return (("右坡度", {"roll": 19, "pitch": -2}), ("画面晚到", {"surface_id": "late"}),
                ("视场失配", {"surface_id": "mismatch"}), ("停用配准", {"registered": False}),
                ("姿态单轴失效", {"roll": None}))
    if code == "R22":
        return (("扇面缺口", {"covered": [[v and not 56 <= i < 82 for i, v in enumerate(row)]
                                    for row in initial["covered"]]}), ("失去俯仰读数", {"pitch": None}),
                ("未提供覆盖", {"covered": None}))
    if code == "R23":
        return (("左舷断流", {"port": None}), ("右舷断流", {"starboard": None}),
                ("时间断点", {k: initial[k][:32]+initial[k][42:] for k in ("port", "starboard", "times", "valid")}),
                ("全部扫描无效", {"valid": [(False, False)]*len(initial["times"])}))
    if code == "B06":
        return (("未标定", {"calibrated": False}), ("外景错时", {"scene_id": "late"}),
                ("指引停用", {"director": None}), ("航向跨北", {"heading": dict(heading=358, reference="T")}),
                ("空速失效", {"airspeed": None}), ("左倾姿态", {"attitude": _snapshot(initial["attitude"], roll=-18)}))
    if code == "B13":
        return (("定位中断", {"fix": dict(initial["fix"], integrity="invalid")}),
                ("无返航点", {"home": None}), ("链路失联", {"link": dict(initial["link"], loss=[100]*len(initial["link"]["directions"]))}),
                ("电池遥测过期", {"battery": Reading(initial["battery"], quality="stale")}))
    if code == "B14":
        return (("缺少前向速度", {"forward": None}), ("向左后漂移", {"forward": -.6, "right": -.9}),
                ("高度超量程", {"height": dict(sensor="RA 1", in_range=False)}),
                ("悬停", {"forward": 0, "right": 0}))
    return ()
