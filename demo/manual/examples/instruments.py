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
