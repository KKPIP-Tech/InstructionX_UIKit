# -*- coding: utf-8 -*-
"""手册中可切换的业务输入。全部状态来自独立示例的副本。"""

from InstructionX_UIKit.components import Reading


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
    return ()
