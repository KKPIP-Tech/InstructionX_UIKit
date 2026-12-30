# -*- coding: utf-8 -*-
"""从标准输入读取剪辑算例，以原生快照生成观测结果。无需参考实现和答案文件。"""

import json
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from InstructionX_UIKit.media import (EditConflict, EditPolicy, MediaClip, MediaMarker,
                                      MediaTrack, MediaSequence, SequenceIndex, plan_edit)


def initial(data, fps):
    tracks = tuple(MediaTrack(k, dynamic=k != "v", story=k == "v", locked=row["lock"],
                              muted=row["quiet"], solo=row["solo"]) for k, row in data["track"].items())
    story = tuple(MediaClip(c["id"], "v", c["start"], c["dur"], source_id=str(c["asset"]),
                            source_in=c["src"], source_length=c["max"]) for c in data["story"])
    parts = tuple(MediaClip(x["id"], x["role"], x["start"], x["dur"], x["title"],
                            owner=x["owner"], pin=x["pin"]) for x in data["items"])
    marks = tuple(MediaMarker(m["id"], m["pos"], m["title"], m["owner"]) for m in data["marks"])
    return MediaSequence(fps, tracks, story+parts, marks)


def perform(base, cmd, opts, fresh):
    action = cmd["type"]
    k = cmd.get("id")
    args = {}
    if action == "track":
        k = cmd["role"]
        t = base.track_map[k]
        args["value"] = replace(t, locked=not t.locked)
    elif action == "split":
        args.update(new_id=fresh, frame=cmd["frame"])
    elif action == "add":
        action = "insert"
        c = base.clip_map[k]
        args["value"] = MediaClip(fresh, c.track_id, c.end, cmd["dur"],
                                  source_id=str(cmd["asset"]), source_in=base.frame_rate)
    else:
        action = {"trimOut": "trim_out", "trimIn": "trim_in"}.get(action, action)
        args["delta"] = cmd.get("delta", 0)
    edit = plan_edit(base, action, k, policy=EditPolicy(**opts), **args)
    return edit.after if edit else base


def observe(snapshot, error):
    return {
        "ok": error is None, "error": error,
        "fxLocked": snapshot.track_map["fx"].locked,
        "length": snapshot.visible_end-snapshot.start,
        "lanes": len(SequenceIndex(snapshot).lanes),
        "story": [[c.id, c.start, c.end, int(c.source_in)] for c in snapshot.ordered["v"]],
        "marks": {m.id: [m.owner, int(m.position), *snapshot.marker_at(m)] for m in snapshot.markers},
        "links": {c.id: [c.owner, c.start, c.end, c.pin] for c in snapshot.clips if c.track_id != "v"},
    }


def run(data):
    results = {}
    for case, group in data["cases"].items():
        snap = initial(data["input"], data["fps"])
        uid = data["input"]["uid"]
        states = []
        for cmd in group["commands"]:
            error = None
            try:
                snap = perform(snap, cmd, group["opts"], "C"+str(uid))
                if cmd["type"] in ("add", "split"):
                    uid += 1
            except EditConflict as exc:
                error = [exc.code, exc.target]
            states.append(observe(snap, error))
        results[case] = states
    return results


if __name__ == "__main__":
    print(json.dumps(run(json.load(sys.stdin)), ensure_ascii=False))
