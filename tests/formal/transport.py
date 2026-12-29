# -*- coding: utf-8 -*-
"""播放控制双向回放。以真实回执返回值、呈现时间、播放状态与宿主信号为证据。"""

from fractions import Fraction

from InstructionX_UIKit.components import MediaTransport
from tests.formal.protocol import Scenario
from tests.perf.qt_workspace import dispose

COMMANDS = (("seek", 51), ("play", None), ("pause", None))


def samples():
    yield Scenario("用户定位后暂停，暂停先到，保留定位但不恢复播放",
                   [[1, 0], [1, 2], [2, 2, 0, 1], [2, 1, 52, 2], [2, 1, 51, 1]])
    yield Scenario("定位确认附带播放状态，覆盖更早的暂停",
                   [[1, 2], [1, 0], [2, 2, 22, 2], [2, 1, 0, 1], [2, 1, 21, 0]])
    yield Scenario("越界回执修正后仍可消费", [[1, 0], [2, 1, 101, 1], [2, 1, 100, 1], [2, 1, 1, 2]])
    yield Scenario("切源后旧回执、同值重复目标", [[1, 0], [1, 2], [3], [1, 0], [2, 1, 52, 0],
                                       [2, 2, 0, 1], [2, 3, 52, 0]])
    yield Scenario("同一时钟下别的控件回执不能抵达", [[1, 0], [4, 1], [2, 1, 1, 1]])
    yield Scenario("先后四个请求，位置回到零", [[1, 0], [1, 1], [1, 2], [1, 0], [2, 2, 98, 2],
                                      [2, 1, 42, 2], [2, 3, 78, 1], [2, 4, 1, 0]])


def observe(events):
    t = MediaTransport()
    peer = MediaTransport()
    try:
        issued, commands, foreign, result = [], [], [], []
        t.command_requested.connect(issued.append)
        epoch = 0

        def load():
            for view in (t, peer):
                assert view.set_state(length=100, frame_rate=24, position=1, playing=True,
                                      playback_id="同钟", epoch=epoch)
        load()
        for row in events:
            previous = t.position(), t.presented_pts(), t.is_playing()
            match row:
                case [1, d]:
                    command = t.request(*COMMANDS[d])
                    other = peer.request(*COMMANDS[d])
                    assert command and other and other.sender_id != command.sender_id
                    commands.append(command)
                    foreign.append(other)
                    assert command.request_id == len(commands)
                    ok = True
                case [2, k, f, play] if k > 0:
                    ok = t.acknowledge(commands[k-1], frame=f-1 if f else None,
                                       playing={0: None, 1: False, 2: True}[play])
                case [3]:
                    epoch += 1
                    load()
                    ok = True
                case [4, k] if k > 0:
                    ok = t.acknowledge(foreign[k-1], frame=72, playing=False)
                    assert not ok
                case _:
                    raise ValueError(f"未知媒体控制步骤 {row}")
            assert issued == commands
            if not ok or row[0] == 1:
                assert (t.position(), t.presented_pts(), t.is_playing()) == previous
            assert t.presented_pts() == Fraction(t.position(), 24)
            result.append([int(ok), len(issued), t.position(), int(t.is_playing())])
        return result
    finally:
        dispose(peer)
        dispose(t)


def violation(observed):
    for previous, current in zip(observed, observed[1:]):
        assert current[1] - previous[1] in (0, 1)
        if not current[0]:
            assert current[1:] == previous[1:]
    return ""
