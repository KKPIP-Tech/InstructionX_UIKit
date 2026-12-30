# -*- coding: utf-8 -*-
"""图鉴 055 至 061。专题统计、排程、调用栈与聚类树。"""

import numpy as np

from .analysis import _one


def beeswarm(frame, *, count=54):
    """默认每组五十四次独立运行。位置避让只调整横坐标，耗时仍为原值。"""
    rng = np.random.default_rng(91)
    labels = ["方案 A","方案 B","方案 C"]
    data = []
    for i,label in enumerate(labels):
        durations = rng.lognormal(.7+i*.23+.11*np.sin(i+frame*.21),.165,count)
        data.extend(dict(id=i*count+j,value=[label,round(t,2)]) for j,t in enumerate(durations))
    return _one("beeswarm","耗时",data,symbolSize=11,groupWidth=144,
                x=labels,y=dict(name="s",min=1,max=6))


def upset(frame):
    """初始使用互斥组合。可将含超集的计数与左侧各端总量对照。"""
    labels = ["桌面端","移动端","网页端","平板端"]
    masks = [3,2,1,6,7,5,10,11,14,4,15,8]
    data = [dict(sets=[k for j,k in enumerate(labels) if v & (1<<j)],
                 value=round((720-49*i)*(1+.18*np.sin(i+frame*.3)))) for i,v in enumerate(masks)]
    return _one("upset","跨端用户",data,sets=labels,sort="input")


def marimekko(frame, *, transpose=False):
    """列宽取决于各区订阅总量，块高表示区内占比。"""
    areas = ["北区","东区","中区","西区","南区"]
    versions = ["个人版","专业版","企业版"]
    data = []
    for i,area in enumerate(areas):
        for j,name in enumerate(versions):
            data.append([area,name,round((140+48*i)*(1.+.6*np.cos(i+2*j+frame*.17)))])
    if transpose:
        data = [[v,k,n] for k,v,n in data]
    return _one("marimekko","订阅构成",data,gap=4.)


def renko(frame):
    """按收盘价重算砖形，默认砖高一元，反向移动两砖才确认反转。"""
    x = np.arange(74)
    close = 100.+.1*x+3.5*np.sin(x*.24+frame*.16)+np.cos(.56*x)
    return _one("renko","收盘价",np.column_stack((x,close)),input="prices",
                brickSize=1.,reversal=2,includePartial=True,y=dict(name="元",min=94,max=114))


def gantt(frame, *, baseline=True, links=True):
    """宿主更新任务完成比例。相等的起止日期表示里程碑。"""
    tasks = [("评审",1,5,[]),("原型",5,12,["评审"]),("数据",5,14,["评审"]),
             ("开发",12,21,["原型"]),("联调",21,26,["开发","数据"]),
             ("发布",28,28,["联调"])]
    day = 7.+(frame*.56)%22.
    data = [dict(id=key,name=key,start=a,end=b,dependencies=deps,
                 baseline=[a,b],progress=float(np.clip((day-a)/max(1,b-a),0,1)))
            for key,a,b,deps in tasks]
    for row in data:
        if not baseline:
            row.pop("baseline")
        if not links:
            row.pop("dependencies")
    return _one("gantt","项目进度",data,x=dict(type="value",min=0,max=30,name="天"),
                y=[task[0] for task in tasks])


def flame(frame, *, missing=False):
    """采样栈从主循环到叶帧排列，累计样本数与函数自身样本数分开读取。"""
    stacks = [["主循环","输入","解析"],["主循环","输入","校验"],
              ["主循环","布局","刻度"],["主循环","布局","标签","测量"],
              ["主循环","绘图","网格"],["主循环","绘图","数据","折线"],
              ["主循环","绘图","数据","标记"],["主循环","绘图","提交"],["主循环"]]
    rows = [[path,round(185.+142.*np.sin(i*2.5+frame*.23))] for i,path in enumerate(stacks)]
    if missing:
        rows.append([[], 190])
    return _one("flame","采样次数",rows)


def dendrogram(frame, *, branch_a=None, branch_b=None, branch_c=None, branch_d=None):
    """叶节点 0 至 7。拖动阈值线可重新切分同一棵树。"""
    delta = .054*np.sin(frame*.2)
    data = [[0,1,.14+delta],[2,3,.19-delta],[4,5,.25+delta],[6,7,.31-delta],
            [8,9,.51+delta],[10,11,.72-delta],[12,13,.96]]
    palette = {}
    colors = (branch_a, branch_b, branch_c, branch_d)
    if any(colors):
        from InstructionX_UIKit.theme import T
        tokens = ("primary", "success", "warning", "danger")
        palette["branchColors"] = [c or T("color."+t) for c, t in zip(colors, tokens)]
    return _one("dendrogram","合并距离",data,labels=list("ABCDEFGH"),threshold=.6,lineWidth=2.5,**palette)
