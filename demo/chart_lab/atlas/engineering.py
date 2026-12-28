# -*- coding: utf-8 -*-
"""图鉴 095 至 104。工程坐标、统计与量价联动。"""

import numpy as np

from InstructionX_UIKit.charts import templates

from .classic import _prices


def ternary(frame):
    """每种配方由三项质量分数构成，顶点代表对应成分占比为百分之百。"""
    rng = np.random.default_rng(272)
    samples = rng.dirichlet([3.2+1.4*np.sin(frame*.14),3.1,2.2],100)*100
    return templates.ternary(samples,vertices=("树脂","填料","溶剂"),name="配方",
                             divisions=10,highlight=9,symbolSize=8.)


def smith(frame):
    """负载电阻和电抗以欧姆计。扫频轨迹按 50 Ω 参考阻抗归一化。"""
    freq = np.geomspace(2.e6,9.e8,240)
    w = 2*np.pi*freq
    r = 36.+18.*np.cos(frame*.19)
    z = 1./(1./r+1j*w*46.e-12)+1j*w*72.e-9+1./(1j*w*86.e-12)
    rows = np.column_stack((freq,z.real,z.imag))
    return templates.smith(rows,reference=50.,name="负载",highlight=128)


def bode(frame):
    """一阶低通滤波器在同一组正频点上的幅值与相位，滚轮联动两个视窗。"""
    freq = np.geomspace(10.,100000.,240)
    cutoff = 1000.
    gain = 1.+.25*np.sin(.26*frame)
    response = gain/(1.+1j*freq/cutoff)
    rows = np.column_stack((freq,20*np.log10(abs(response)),np.angle(response,deg=True)))
    return templates.bode(rows,names=("幅值","相位"),cutoff=cutoff)


def nyquist(frame):
    """二阶系统的复频响。实虚轴同尺度，箭头指向扫频方向。"""
    freq = np.geomspace(.02,25.,220)
    zeta = .28+.13*np.sin(.26*frame)
    response = 1./(1.-freq**2+2j*zeta*freq)
    rows = np.column_stack((freq,response.real,response.imag))
    opt = templates.nyquist(rows,name="正频率",critical_name="临界点",conjugate=True)
    opt["series"][1]["name"] = "负频率"
    return opt


def phasePortrait(frame):
    """按采样时间连接阻尼振子的位移和速度，标出起止点与运动方向。"""
    t = np.arange(501)*.05
    phase = t+.18*frame
    a = np.exp(-.085*t)
    x = a*np.cos(phase)
    v = -a*(np.sin(phase)+.085*np.cos(phase))
    opt = templates.phase_portrait(np.column_stack((t,x,v)),name="振子")
    opt.update(xAxis=dict(type="value",min=-1.1,max=1.1,name="m"),
               yAxis=dict(min=-1.1,max=1.1,name="m/s"))
    return opt


def stem(frame):
    """离散电压序列保留漏采间隔。用方向键逐样本回查。"""
    t = np.arange(60)
    y = np.cos(.59*t+frame*.22)*np.exp(-.035*t)
    rows = [[i,float(v)] for i,v in enumerate(y) if i not in (18,19,20,44)]
    opt = templates.stem(rows,name="电压",width=2.,size=8.)
    opt["series"][1]["name"] = "采样点"
    opt["yAxis"] = dict(name="V",min=-1.1,max=1.1)
    return opt


def ecdf(frame):
    """对同一时延值的请求计数，累计比例在该处一次跳升。"""
    u = np.random.default_rng(14).lognormal(4.+.22*np.sin(.16*frame),.47,420)
    # 固定观测值分辨率。每个可选时延至少有一次观测，持续修订不改变横轴取值域。
    ticks = np.arange(10.,241.,5.)
    samples = np.concatenate([ticks,np.clip(np.round(u/5.)*5.,10.,240.)])
    opt = templates.ecdf(samples.tolist(),name="累计比例",guides=(40.,80.,120.))
    opt["xAxis"] = dict(type="value",name="ms",min=0,max=260)
    return opt


def blandAltman(frame):
    """成对转速读数的平均值与差值。三条参考线为本例给定的界限和均差。"""
    rng = np.random.default_rng(47)
    rpm = np.linspace(660.,2100.,84)
    error = rng.normal(0.,3.,len(rpm))+1.2*np.sin(rpm*.007+frame*.2)
    error[[6,49]] = [11.,-10.]
    error += 1.4-error.mean()
    opt = templates.bland_altman(np.column_stack((rpm+error,rpm)),center=1.4,limits=(-6.,8.8),
                                  labels=("下界","均差","上界"),name="转速差")
    opt["yAxis"] = dict(min=-14,max=16,name="r/min")
    return opt


def raincloud(frame):
    """散点、核密度和五数概括使用同一批样本，比较优化前后的时延。"""
    rng = np.random.default_rng(55)
    groups = []
    for i,name in enumerate(("优化前","优化后")):
        values = rng.lognormal(4.65-.4*i+.12*np.sin(i+frame*.18),.25-.05*i,95)
        x = np.linspace(0.,260.,140)
        width = 6.
        g = np.exp(-.5*((x[:,None]-values)/width)**2).mean(axis=1)/(width*np.sqrt(2.*np.pi))
        groups.append(dict(name=name,samples=values,density=np.column_stack((x,g)),
                           box=np.percentile(values,[0,25,50,75,100]).tolist()))
    opt = templates.raincloud(groups,names=("密度","分位数","样本"),jitter=.16)
    opt["yAxis"] = dict(name="ms",min=0.,max=260.)
    return opt


def priceVolume(frame):
    """上图价格和下图成交量按交易日对齐。滚轮缩放或悬停时对照两个窗口。"""
    days,candles = _prices(frame,36)
    volume = [round(170+140*abs(c-o)+30*np.sin(i*.31+frame*.15)) for i,(o,c,l,h) in enumerate(candles)]
    top,bottom = templates.price_volume(days,candles,volume,names=("价格","成交量"))
    top["yAxis"] = dict(name="元",min=20,max=43)
    bottom["yAxis"] = dict(name="万股",min=0,max=650)
    return top,bottom
