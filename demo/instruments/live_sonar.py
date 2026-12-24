# -*- coding: utf-8 -*-
"""手册声呐模拟。以采样编号截取定长窗口，保证连续两帧的重叠区域一致。"""

from datetime import timedelta

import numpy as np

from .motion import change


def _stamps(end, count, step_ms):
    return tuple(end-timedelta(milliseconds=i*step_ms) for i in range(count-1, -1, -1))


def _sounder(base):
    count = len(base["at"])
    indices = np.arange(count)
    depth = np.asarray(base["depth"])[:, None]
    samples = np.asarray(base["strength"], dtype=np.uint8)
    availability = np.asarray(base["valid"])
    # 最近一分钟保持原始样本。续采散射和水底随航程变化，保留相同采样号的全部门值。
    noise = np.random.default_rng(309).random((len(depth), 521)) < .036
    baseline = base["at"][-1]

    def frame(t):
        n = int(t*4)
        x = indices+n
        bottom = 9.2+1.9*np.sin(x/17)+.5*np.sin(x/5)
        echo = np.where(depth > bottom+.7, 4, np.where(depth > bottom, 3,
                        np.where(depth > bottom-.3, 2, noise[:, x%noise.shape[1]] | (depth < .6)))).astype(np.uint8)
        shoal = ((x%83-41)/8)**2+((depth-5-.4*np.sin(x/8))/.65)**2
        echo[shoal < 1] = 2
        valid = x%493 < 482
        if n < count:
            echo[:, :count-n] = samples[:, n:]
            valid[:count-n] = availability[n:]
        at = _stamps(baseline+timedelta(milliseconds=250*n), count, 250)
        return change(base, at=at, strength=echo, valid=valid)

    return frame, 250


def _forward(base):
    x = np.asarray(base["ahead"])[None, :]
    z = np.asarray(base["depth"])[:, None]
    mask = np.asarray(base["covered"])

    def frame(t):
        # 随航行改变前方回波剖面。盲区只由覆盖掩码决定。
        along = x+1.8*t
        floor = 6+np.sin(along/3)+.32*np.cos(along/1.4)
        slope = np.minimum(.28*x, floor)
        intensity = np.where((x > 4) & (np.abs(z-slope) < .18), np.where(x < 25, 3, 2), 0)
        shoal = ((x-23-6*np.sin(.65*t))/2)**2+((z-3-.6*np.cos(.84*t))/.5)**2
        intensity[shoal < 1] = 2
        intensity[shoal < .32] = 4
        return change(base, bins=intensity.astype(np.uint8), covered=mask, pitch=round(1.2*np.sin(t), 1))

    return frame, 32


def _side(base):
    count = len(base["times"])
    port, starboard = (np.asarray(base[k], dtype=np.uint8) for k in ("port", "starboard"))
    valid = np.asarray(base["valid"])
    indices = np.arange(count)
    baseline = base["times"][-1]

    def frame(t):
        n = int(t*8)
        y = (indices+n) % count
        times = _stamps(baseline+timedelta(milliseconds=125*n), count, 125)
        return change(base, port=port[y], starboard=starboard[y], valid=valid[y], times=times)

    return frame, 125


def source(code, base):
    build, period = {"R21": _sounder, "R22": _forward, "R23": _side}[code](base)
    if code == "R22":
        return build, period
    last = None

    def sample(t):
        nonlocal last
        index = int(t*1000/period)
        if last == index and t != 0:
            return None
        last = index
        return build(t)

    return sample, period//4
