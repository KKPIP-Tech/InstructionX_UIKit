# -*- coding: utf-8 -*-
"""图鉴 095 至 104。工程坐标、统计与量价联动。"""

import numpy as np

from InstructionX_UIKit.charts import templates

from .classic import _prices


def ternary(frame, *, rotation=0, total=100.):
    """每种配方由三项质量分数构成，顶点代表对应成分占比为百分之百。"""
    rng = np.random.default_rng(272)
    samples = rng.dirichlet([3.2+1.4*np.sin(frame*.14),3.1,2.2],100)*100
    return templates.ternary(np.roll(samples,rotation,axis=1)*(total/100.),
                             vertices=np.roll(["树脂","填料","溶剂"],rotation).tolist(),name="配方",total=total,
                             divisions=10,highlight=9,symbolSize=8.)


def smith(frame, *, reference=50., unit="Hz"):
    """负载电阻和电抗以欧姆计。扫频轨迹默认按 50 Ω 参考阻抗归一化。"""
    freq = np.geomspace(2.e6,9.e8,240)
    w = 2*np.pi*freq
    r = 36.+18.*np.cos(frame*.19)
    z = 1./(1./r+1j*w*46.e-12)+1j*w*72.e-9+1./(1j*w*86.e-12)
    rows = np.column_stack((freq/{"Hz":1.,"kHz":1e3,"MHz":1e6}[unit],z.real,z.imag))
    return templates.smith(rows,reference=reference,name="负载",highlight=128,frequency_unit=unit)


def bode(frame, *, cutoff=1000., order=1, unwrap=True, limits=None, phase_unit="°", show_cutoff=True, linear=False):
    """低通滤波器在同一组正频点上的幅值与相位，滚轮联动两个视窗。"""
    freq = np.geomspace(10.,100000.,240)
    gain = 1.+.25*np.sin(.26*frame)
    response = gain/(1.+1j*freq/cutoff)**order
    amplitude = abs(response) if linear else 20*np.log10(abs(response))
    rows = np.column_stack((freq,amplitude,np.angle(response,deg=phase_unit=="°")))
    return templates.bode(rows,names=("幅值","相位"),cutoff=cutoff if show_cutoff else None,
                          limits=limits,unwrap=unwrap,phase_unit=phase_unit,magnitude_unit="倍" if linear else "dB")


def nyquist(frame, *, conjugate=True, critical=(-1.,0.), interval=88., aspect=1., show_direction=True,
            line_width=2., endpoints=False, symbol="cross", size=13., tint=None, border=None, outline=1.):
    """二阶系统的复频响。实虚轴同尺度，箭头指向扫频方向。"""
    freq = np.geomspace(.02,25.,220)
    zeta = .28+.13*np.sin(.26*frame)
    response = 1./(1.-freq**2+2j*zeta*freq)
    rows = np.column_stack((freq,response.real,response.imag))
    opt = templates.nyquist(rows,name="正频率",critical_name="临界点",conjugate=conjugate,
                            critical=critical,arrow_interval=interval,aspect=aspect)
    if conjugate:
        opt["series"][1]["name"] = "负频率"
    for layer in opt["series"]:
        if layer["type"] == "scatter":
            layer.update(symbol=symbol, symbolSize=size, itemStyle={"borderWidth": outline})
            if border:
                layer["itemStyle"]["borderColor"] = border
            if tint:
                layer["accentColor"] = tint
        if layer["type"] == "line":
            if endpoints:
                layer["endpoints"] = True
            if not show_direction:
                layer["direction"] = False
            if line_width != 2.:
                layer["lineStyle"]["width"] = line_width
    return opt


def phasePortrait(frame, *, tail=None, until=None, origin=True):
    """按采样时间连接阻尼振子的位移和速度，标出起止点与运动方向。"""
    t = np.arange(501)*.05
    phase = t+.18*frame
    a = np.exp(-.085*t)
    x = a*np.cos(phase)
    v = -a*(np.sin(phase)+.085*np.cos(phase))
    opt = templates.phase_portrait(np.column_stack((t,x,v)),name="振子",tail=tail,until=until,origin=origin)
    opt.update(xAxis=dict(type="value",min=-1.1,max=1.1,name="m"),
               yAxis=dict(min=-1.1,max=1.1,name="m/s"))
    return opt


def stem(frame, *, baseline=0., show_gaps=True, interval=1.):
    """离散电压序列保留漏采间隔。用方向键逐样本回查。"""
    t = np.arange(60)
    y = np.cos(.59*t+frame*.22)*np.exp(-.035*t)
    rows = [[i*interval,float(v)] for i,v in enumerate(y) if i not in (18,19,20,44)]
    opt = templates.stem(rows,name="电压",width=2.,size=8.,baseline=baseline,show_gaps=show_gaps,interval=interval)
    if interval != 1.:
        opt["xAxis"] = dict(type="value", name="ms")
    opt["series"][1]["name"] = "采样点"
    opt["yAxis"] = dict(name="V",min=-1.1,max=1.1)
    return opt


def ecdf(frame, *, guides=(40.,80.,120.), resolution=5.):
    """对同一时延值的请求计数，累计比例在该处一次跳升。"""
    u = np.random.default_rng(14).lognormal(4.+.22*np.sin(.16*frame),.47,420)
    # 始终比较同一批请求。固定的参照样本让每一档在连续修订时都有观测值。
    raw = np.concatenate([np.arange(10.,241.,5.), np.clip(u,10.,240.)])
    samples = np.clip(np.round(raw/resolution)*resolution,10.,240.)
    opt = templates.ecdf(samples.tolist(),name="累计比例",guides=guides)
    opt["xAxis"] = dict(type="value",name="ms",min=0,max=260)
    return opt


def blandAltman(frame, *, limits=(-6.,8.8), marker="diamond", labels=("下界","均差","上界"), inside="circle"):
    """成对转速读数的平均值与差值。三条参考线为本例给定的界限和均差。"""
    rng = np.random.default_rng(47)
    rpm = np.linspace(660.,2100.,84)
    error = rng.normal(0.,3.,len(rpm))+1.2*np.sin(rpm*.007+frame*.2)
    error[[6,49]] = [11.,-10.]
    error += 1.4-error.mean()
    opt = templates.bland_altman(np.column_stack((rpm+error,rpm)),center=1.4,limits=limits,
                                  labels=labels,name="转速差",outlier_symbol=marker)
    for row in opt["series"][0]["data"]:
        if not row["accent"]:
            row["symbol"] = inside
    opt["yAxis"] = dict(min=-14,max=16,name="r/min")
    return opt


def raincloud(frame, *, jitter=.16, seed=0, bandwidth=6.):
    """散点、核密度和五数概括使用同一批样本，比较优化前后的时延。"""
    rng = np.random.default_rng(55)
    groups = []
    for i,name in enumerate(("优化前","优化后")):
        values = rng.lognormal(4.65-.4*i+.12*np.sin(i+frame*.18),.25-.05*i,95)
        x = np.linspace(0.,260.,140)
        width = bandwidth
        g = np.exp(-.5*((x[:,None]-values)/width)**2).mean(axis=1)/(width*np.sqrt(2.*np.pi))
        groups.append(dict(name=name,samples=values,density=np.column_stack((x,g)),
                           box=np.percentile(values,[0,25,50,75,100]).tolist()))
    opt = templates.raincloud(groups,names=("密度","分位数","样本"),jitter=jitter,seed=seed)
    opt["yAxis"] = dict(name="ms",min=0.,max=260.)
    return opt


def priceVolume(frame, *, up=None, down=None, minimum=3.):
    """上图价格和下图成交量按交易日对齐。滚轮缩放或悬停时对照两个窗口。"""
    days,candles = _prices(frame,36)
    volume = [round(170+140*abs(c-o)+30*np.sin(i*.31+frame*.15)) for i,(o,c,l,h) in enumerate(candles)]
    top,bottom = templates.price_volume(days,candles,volume,names=("价格","成交量"),
                                       color_up=up,color_down=down,min_band_width=minimum)
    top["yAxis"] = dict(name="元",min=20,max=43)
    bottom["yAxis"] = dict(name="万股",min=0,max=650)
    return top,bottom
