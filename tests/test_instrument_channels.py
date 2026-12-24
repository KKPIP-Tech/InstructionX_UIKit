# -*- coding: utf-8 -*-
"""验证独立时效、上游错误、单位与快照替换。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unittest import TestCase

from InstructionX_UIKit._instruments.channels import Channels
from InstructionX_UIKit._instruments.model import DataMap, EchoFrame, FrameMeta, Reading


def main():
    c = Channels({"actual": "deg", "ordered": "deg?", "rudder": "str"})
    assert c.publish({"actual": Reading(0, "°", ttl_s=1, sequence=4),
                      "ordered": Reading(-3, "deg", quality="suspect", ttl_s=2)}, 1)
    assert len(c.refresh(1)) == 2 and c.deadline == 2
    assert c.value("actual") == 0 and c.value("ordered", trusted=True) is None
    assert c.value("ordered") == -3
    assert c.refresh(2) == [("actual", "valid", "stale")]
    assert c.value("actual") is None and c.deadline == 3
    assert c.publish({"actual": Reading(100, sequence=3, ttl_s=50)}, 2.5)
    assert c.refresh(2.5) == [("ordered", "suspect", "missing")]
    assert c.packet["actual"].value == 0 and c.packet["actual"].received_at == 1
    assert c.deadline is None
    assert c.publish({"actual": Reading(1, "ft", sequence=5), "rudder": False}, 3)
    c.refresh(3)
    assert c.states["actual"] == c.states["rudder"] == "invalid"
    before = c.packet
    for data in ({"typo": 0}, EchoFrame(), [1]):
        with TestCase().assertRaises(TypeError):
            c.publish(data, 4)
        assert c.packet is before
    assert c.publish(DataMap(actual=1, ordered=Reading(0, ttl_s=1),
                             meta=FrameMeta(ttl_s=3, sequence=5)), 5)
    c.refresh(5)
    assert c.deadline == 6
    assert not c.publish(DataMap(actual=42, meta=FrameMeta(sequence=4)), 6)
    assert c.refresh(6) == [("ordered", "valid", "stale")] and c.deadline == 8
    assert c.refresh(8) == [("actual", "valid", "stale")]
    assert c.readings["actual"].value == 1
    c.publish(None, 9)
    c.refresh(9)
    assert set(c.states.values()) == {"missing"}
    print("[通过] 分路时效、整帧过期、完整替换和单位异常")


if __name__ == "__main__":
    main()
