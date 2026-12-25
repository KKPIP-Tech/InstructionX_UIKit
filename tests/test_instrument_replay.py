# -*- coding: utf-8 -*-
"""验证六组样本的静默检查、跳转、重连与来源隔离。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication

from InstructionX_UIKit._instruments.model import EchoFrame, SequenceGate
from demo.instruments.replay import Replay, SCENARIOS


def main():
    assert QApplication.instance() is None
    assert set(SCENARIOS) == {"A02", "A05", "M01", "M04", "R01", "R02"}
    count = checks = 0
    for code in SCENARIOS:
        replay = Replay(code)
        history = []
        def deliver(step):
            assert replay.clock() == step.seconds
            history.append(step)
        while replay.advance(deliver):
            pass
        assert not replay.advance(deliver)
        assert tuple(history) == replay.steps
        assert [s.seconds for s in history] == sorted(s.seconds for s in history)
        count += len(history)
        checks += sum(s.packet is None for s in history)
        for n in reversed(range(len(history))):
            replay.seek(n, history.clear, deliver)
            assert tuple(history) == replay.steps[:n+1]
            assert replay.index == n and replay.clock() == replay.steps[n].seconds
    assert count == 36 and checks == 3
    assert Replay("A02").steps[4].packet["roll"].quality == "invalid"
    assert "ordered" not in Replay("M04").steps[1].packet
    assert isinstance(Replay("R01").steps[0].packet, EchoFrame)
    assert Replay("R02").steps[1].probe == (42, 3.6)
    gate = SequenceGate()
    accepted = []
    for step in Replay("A05").steps:
        if step.packet is None:
            assert accepted[-1].meta.status(step.seconds) == "stale"
            continue
        meta = step.packet.meta
        if step.reconnect:
            gate.activate(meta.source, meta.channel, meta.session)
        if gate.accept(meta):
            accepted.append(step.packet)
    assert [p["heading"] for p in accepted] == [359, 1, 359, 359, 82]
    assert QApplication.instance() is None
    print("[通过] 六组回放的 33 次输入、3 次静默检查与所有反向跳转")


if __name__ == "__main__":
    main()
