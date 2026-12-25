# -*- coding: utf-8 -*-
"""帧号、真实时间、未知时基与间隙的双向映射。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


from InstructionX_UIKit.medical import DocumentRef, FramePoint, SourceToken, MedicalError
from InstructionX_UIKit.medical._frame_track import FrameTrack

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


def frame(n, when=None, duration=None, epoch=1):
    return FramePoint(DocumentRef(SourceToken("axis", epoch), str(n)), n, when, duration)


track = FrameTrack([frame(n, (n-1)*40_000_000) for n in (1, 2, 4)])
assert track.extent == 160_000_000 and track.gaps == ((80_000_000, 120_000_000, 3, 3),)
assert track.at(track.position(3)) is None and track.at(119_999_999) is None
assert track.at(120_000_000) == 2 and track.number_at(120_000_000) == 4
assert track.number_at(119_999_999) == 3 and track.at(160_000_000) is None
irregular = FrameTrack([frame(2, 500, 41), frame(7, 800, 52), frame(8, 900, 17)])
assert irregular.number_at(390) is None and irregular.at(390) is None
for n in range(2, 9):
    assert irregular.number_at(irregular.position(n)) == n
for end in (1250, 999_999_999):
    short = FrameTrack([frame(500, 10), frame(end)])
    assert not short.timed and short.number_at(2) == 502 and short.at(2) is None
    assert len(short.gaps) == 1 and short.at(end-500) == 1
rejects(lambda: FrameTrack([frame(4, 100), frame(4, 500)]), "timeline.order")
rejects(lambda: FrameTrack([frame(4, 100, 60), frame(5, 145)]), "timeline.overlap")
rejects(lambda: FrameTrack([frame(4, 1), frame(5, 20, epoch=2)]), "timeline.source")
assert FrameTrack([frame(1, 15)]).timed is False
print("通过 时间戳、缺口、无时基、超大编号间隔与跨源拒绝")
