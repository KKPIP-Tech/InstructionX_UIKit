# -*- coding: utf-8 -*-
"""媒体手册中的方法、信号和数据字段必须真实存在，并能定位到对应说明。"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication
from demo.manual.catalog import groups
from demo.manual.media_notes import NOTES, FIELDS, DETAILS
from demo.manual.reference import import_line, reference


def audit():
    refs = {}
    for topic in groups()["advanced_media"].topics:
        for member in reference(topic.key):
            refs.setdefault(member.owner, {})[member.name] = member
    for group, is_field in ((NOTES, False), (FIELDS, True)):
        for key, entries in group.items():
            for name, text in entries.items():
                member = refs[key][name]
                assert (member.kind == "数据字段") == is_field, (key, name, member.kind)
                assert member.summary == text, (key, name, member.summary, text)
                assert len(text) > 5 and text.count("（") == text.count("）"), (key, name, text)
    for name, text in DETAILS.items():
        key, field = name.split(".")
        assert refs[key][field].detail == text, (key, field)
    annotated = set(NOTES) | set(FIELDS)
    for key in annotated:
        assert all(item.summary for item in refs[key].values()), key
    for key in ("audio_level_meter", "spatial_audio_panner", "channel_matrix", "medical_waveform"):
        docs = {x.name: x.summary for x in reference(key) if x.owner == "Channel"}
        if key == "medical_waveform":
            assert "样本" in docs["physical"] and "音频" not in docs["Channel"]
            assert "position" not in docs and "scale" in docs
            assert import_line(key, "Channel") == "from InstructionX_UIKit.medical import Channel"
        else:
            assert "声道" in docs["Channel"] and "三维" in docs["position"]
            assert "scale" not in docs and "physical" not in docs
            assert import_line(key, "Channel") == "from InstructionX_UIKit.media import Channel"
    assert QApplication.instance() is None
    print(f"[通过] 媒体手册已核对 {len(annotated)} 个补充说明的类型或函数")


if __name__ == "__main__":
    audit()
