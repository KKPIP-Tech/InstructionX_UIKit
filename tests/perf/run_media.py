# -*- coding: utf-8 -*-
"""在真实物理屏幕运行媒体场景。默认持续五轮，同时保存系统显示与应用任务原始记录。"""

import argparse
import os
from pathlib import Path
import platform
import sys
from time import strftime

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PySide6 import __version__
from PySide6.QtCore import QEvent, qVersion
from PySide6.QtTest import QTest

from InstructionX_UIKit import ThemeManager
from tests.perf.media_capture import MediaRecorder, observe
from tests.perf.media_video import Video
from tests.perf.medical_capture import expose, identity, screen4k
from tests.perf.medical_display import NS, save
from tests.perf.spatial_capture import hardware


def make(app, args):
    if args.clip:
        from tests.perf.media_decoder import Decoded
        return Decoded(app, args)
    if args.scene == "E":
        from tests.perf.media_workbench import Workbench
        return Workbench(app)
    if args.scene in ("D1", "D2"):
        from tests.perf.media_timeline import Timeline
        return Timeline(app, args.scene == "D1")
    if args.scene == "C":
        from tests.perf.media_audio import Audio
        return Audio(app)
    if args.scene == "B":
        from tests.perf.media_masks import MaskScene
        return MaskScene(app)
    return Video(app, args.scene, args.rate)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("scene", choices=("A1", "A2", "B", "C", "D1", "D2", "E"))
    cli.add_argument("--rate", type=int, choices=(24, 30, 60), default=60)
    cli.add_argument("--theme", choices=("light", "dark"), default="light")
    cli.add_argument("--rounds", type=int, default=5)
    cli.add_argument("--warmup", type=float, default=5)
    cli.add_argument("--seconds", type=float, default=60)
    cli.add_argument("--output", type=Path)
    cli.add_argument("--clip", type=Path, help="本地恒定帧率测试文件。默认使用实时生成的动态帧")
    cli.add_argument("--ffmpeg", type=Path, help="本地解码程序，与 ffprobe 同目录，仅用于显式解码测试")
    cli.add_argument("--diagnostic", action="store_true", help="允许短时间，单轮与缺少系统采样的调试")
    cli.add_argument("--no-display-trace", action="store_true")
    args = cli.parse_args()
    if args.rate != 60 and args.scene not in ("A1", "A2"):
        cli.error("低帧率视频与 60 Hz 交互仅用于独立检视器")
    if min(args.seconds, args.warmup, args.rounds) <= 0:
        cli.error("轮数、预热和观察区间必须大于 0")
    if not args.diagnostic and (args.rounds < 5 or args.seconds < 60 or args.warmup < 5 or args.no_display_trace):
        cli.error("短测或无实显追踪时请使用 --diagnostic")
    if __version__ != "6.12.0":
        cli.error("使用项目锁定的 PySide6 6.12.0")
    app = MediaRecorder([])
    ThemeManager.instance().set_mode(args.theme)
    ThemeManager.instance().apply(app)
    app.setQuitOnLastWindowClosed(False)
    root = args.output or ROOT/"temp"/"media-performance"/strftime("%Y%m%d-%H%M%S")/args.scene
    root.mkdir(parents=True, exist_ok=False)
    if app.platformName() in ("offscreen", "minimal"):
        cli.error("须在真实桌面运行")
    screen = screen4k(app)
    meta = dict(**identity(), **hardware(), scene=args.scene, python=platform.python_version(),
                qt=qVersion(), pyside=__version__, system=platform.platform(), platform=app.platformName(),
                pid=os.getpid(), screen=screen.name(), hz=screen.refreshRate(), dpr=screen.devicePixelRatio(),
                physical=(screen.size()*screen.devicePixelRatio()).toTuple(), theme=args.theme, command=sys.argv,
                window="passive-bottom", diagnostic=args.diagnostic)
    if args.clip or args.ffmpeg:
        from tests.perf.media_decoder import verify_clip
        meta["clip"] = verify_clip(args)
    results = []
    for i in range(args.rounds):
        scene = make(app, args)
        try:
            # Windows 改变显示拓扑时可能替换 QScreen，不能跨轮持有已销毁的包装对象。
            screen = screen4k(app)
            if (screen.name(), screen.refreshRate(), screen.devicePixelRatio()) != (
                    meta["screen"], meta["hz"], meta["dpr"]):
                raise RuntimeError("轮次之间显示器配置发生变化")
            expose(scene.window, screen)
            QTest.qWait(350)
            gpu = scene.devices()
            if not i:
                meta.update(devices=gpu)
                save(root/"configuration.json", meta)
                print(gpu, flush=True)
            elif gpu != meta["devices"]:
                raise RuntimeError("设备或物理尺寸发生变化")
            record = observe(app, scene, root/f"round-{i+1:02d}", int(args.warmup*NS), int(args.seconds*NS),
                             external=not args.no_display_trace)
            current = scene.window.screen()
            if (current.name(), current.refreshRate(), current.devicePixelRatio()) != (
                    meta["screen"], meta["hz"], meta["dpr"]):
                raise RuntimeError("采集期间屏幕配置发生变化")
            if args.clip:
                save(root/f"round-{i+1:02d}"/"decoder.json", scene.source.work)
            results.append(record)
            save(root/"report.json", results)
            print(args.scene, i+1, *(record[k] for k in ("displayed_fps", "new_fps", "display_interval_ns",
                                                        "max_task_ns", "issues")), flush=True)
        finally:
            if args.clip:
                scene.source.close()
            scene.window.close()
            scene.window.deleteLater()
            app.sendPostedEvents(None, QEvent.DeferredDelete)
            app.processEvents()
    print("采集完成，请核对版本匹配、显示时刻、丢失计数、画质与持续负载。", flush=True)
    if any(row["issues"] for row in results):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
