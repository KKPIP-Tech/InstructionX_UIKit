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
