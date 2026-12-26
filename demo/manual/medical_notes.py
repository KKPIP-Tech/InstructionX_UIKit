# -*- coding: utf-8 -*-
"""医疗手册的行为说明。接口签名和字段类型都从当前源码提取。"""

VIEW = {
    "backend_changed": "表面回退或重建后报告当前绘制后端。",
    "backend": "当前实际使用的画布、设备或软件后端。",
    "render_info": "读取实际设备、缩放、重建代次和资源计数。Qt 提交不代表真实上屏。",
    "set_texts": "替换当前组件的缺省文案。传空映射恢复继承应用语言。",
    "set_read_only": "限制会改写数据的交互，仍允许浏览和点选。",
    "clear": "释放当前内容并恢复空态。",
}

WAVE = {
    **VIEW,
    "visible_range_changed": "窗口、模式或源版本变化时送出时间范围和各路可见采样序号。",
    "input_changed": "输入变为迟到、失联或恢复时发出。同步读取 stream_status() 获取各路状态。",
    "sample_selected": "给出点中的源样本、时间区间及来源代次。先检查质量位。",
    "document": "返回当前固定的只读窗口。空态返回 None。",
    "visible_range": "当前可见的半开时间区间，单位为纳秒。",
    "input_state": "读取等待、文件、连续、迟到、静默或失联状态。",
    "viewing_mode": "当前观看状态，取 file、live、frozen 或 review。",
    "mode": "连续波形的滚动或扫线策略。",
    "gain": "当前幅值倍率。心电纸采用每毫伏毫米数。",
    "stream_status": "查询通道输入质量、最新源时刻、时钟可用性和丢失计数。",
    "set_source_label": "由宿主提供可显示的来源简称，不参与采样点定位。",
    "set_channels": "设置多通道波形的显示顺序。传空序列显示全部通道。",
    "event_selected": "返回源代次、事件索引、所属通道及邻近的原始样本，缺口内样本为空。",
    "set_mode": "scroll 表示随最新样本滚动，sweep 在窗口边缘重新起扫。",
    "set_gain": "修改全局相对增益或单独设置一个通道的增益。",
    "set_window": "以秒为单位调整显示范围。实时模式保持右端为最新源时刻。",
    "seek": "按源纳秒时刻定位左边界。实时输入切到回看状态。",
    "play": "按指定速率播放文件。到达末端后再次播放会从头开始。",
    "freeze": "锁定当前快照和时间轴。后续输入仍在有限容量的队列里更新。",
    "follow_latest": "跳到最新窗口并解除冻结，不加速追赶积压数据。",
    "sample_at": "按通道键和纳秒时刻查询邻近源点。越出采样范围时返回 None。",
}

NOTES = {
    "WaveformView": WAVE,
    "EcgView": {
        **WAVE,
        "set_channels": "设置波形回看图层的通道。十二导联的槽位请用 set_leads 修改。",
        "set_mode": "选择共享波形层的滚动方式。心电纸的分栏时基由 set_arrangement 控制。",
        "set_paper_controls": "由宿主设置走速和增益菜单选项，以及可选参考脉冲的毫伏数与毫秒数。省略时隐藏。",
        "lead_selected": "点选后送出导联、时间段、原样本、节律条标志及布局修订。",
        "layout_changed": "布局、增益或走速变化后报告布局修订。",
        "lead_layout": "当前导联行列组合。",
        "rhythm": "长节律条使用的导联键。关闭时为 None。",
        "arrangement": "连续分栏或同步分栏。实时跟随只允许同步。",
        "speed": "纸面走速，单位为毫米每秒。屏幕未作物理尺寸校准。",
        "set_arrangement": "传入 sequential 依次显示各段，或 synchronous 使各列从同一时刻开始。",
        "set_events": "设置源纳秒时刻和事件文字组成的序列。切源后清除。",
    },
    "Channel": {"physical": "从原始样本减去零位再乘比例。缺少校准时返回 None。"},
    "SignalBlock": {
        "end_seq": "最后一个采样点之后的序号。",
        "timestamps": "按实际时基返回所有样本的源纳秒时间。",
        "slice": "按块内半开区间截取原始数据，保留序号、质量和时基。",
    },
    "SignalWindow": {
        "token": "当前所有数据块共享的来源代次。",
        "start_ns": "完整记录起点，缺省取所有块最早源时间。",
        "end_ns": "完整记录的右端时间，不包含该时刻。",
    },
}

FIELDS = {
    "Channel": {
        "key": "与数据源关联的稳定通道标识。",
        "unit": "校准后的读数单位。",
        "scale": "原始计数到物理量的转换系数。缺失时不做换算。",
        "zero": "原始计数零点。",
        "calibration": "宿主提供的标定来源或版本。",
    },
    "SignalBlock": {
        "token": "来源标识与单调递增的代次。",
        "channels": "各数据列依次对应的通道。",
        "raw": "样本数乘通道数的原始数值矩阵。",
        "rate": "每秒样本数，可使用分数表示时基。",
        "first_seq": "块首原始序号。",
        "first_ns": "块首样本的源时间，单位为纳秒。",
        "quality": "与原值同形的质量位。零表示有效，非零值阻断连续绘制。",
        "times_ns": "不等距采样时逐点提供的严格递增源时间。",
        "segment": "连续段标识。段间不进行插值或跨段测量。",
        "revision": "源数据修订号。标注回放时需要比对。",
    },
    "SignalEvent": {
        "time_ns": "源事件的纳秒时间。", "label": "允许显示的事件标签。", "channel": "来源通道键，空串表示全局。",
        "duration_ns": "持续时长，未提供时为 None。", "sequence": "源事件时基上的采样点编号。",
        "code": "原始事件码。", "subtype": "当前事件子类。", "number": "源事件编号。",
        "auxiliary": "原始附注字节，仅供宿主核对，不自动上屏。",
    },
    "SignalWindow": {
        "blocks": "同一来源的一个或多个只读信号块。",
        "events": "按纳秒源时间标记的时刻和标签对。",
        "annotations": "完整源注记，包括通道、持续时间、原始代码和附加信息。",
        "extent": "完整记录的纳秒半开区间，包含头尾未取得的分段。",
        "gaps": "各缺失段的纳秒起止时刻和缺件原因。",
    },
}


NOTES["SignalCaliperLayer"] = {
    "interval_changed": "返回两端原始样本、B−A 时差与幅值差、缺测原因、源代次和标注修订。",
}

NOTES["DicomElementView"] = {
    "element_selected": "给出完整标签路径、帧键、字节范围和允许显示值的权限标记。",
}
FIELDS["FieldTree"] = {
    "key": "字段稳定键或 DICOM 标签。",
    "value": "宿主允许展示的值，受限字段传空字符串。",
    "children": "嵌套字段或序列项。",
    "span": "源中对应字节的半开区间。",
    "encoding": "源字符编码。",
    "mapped": "宿主已确认的字段显示名称。",
    "metadata": "视图所需的表示、权限、长度等附加属性。",
}

NOTES["SeriesStrip"] = {
    "selection_changed": "选中状态改变时送出当前键、按列表顺序排列的选择和分组键。",
    "thumbnail_failed": "异步缩略图出错时仅报告失败的序列键。",
}
FIELDS["SeriesEntry"] = {
    "key": "序列稳定键，同一次装入时不能重复。",
    "title": "条目显示名称，由宿主授权。",
    "count": "序列包含的帧数。",
    "group": "用于筛选显示范围的分组键。",
    "revision": "缩略图内容修订号，切源时另外隔离代次。",
    "thumbnail": "已准备好的图像，缺省时请求异步提供者。",
}

NOTES["ImageViewport"] = {
    **VIEW,
    "frame_changed": "报告当前帧键、来源、维度、版本与加载状态。不能作为实际呈现回执。",
    "frame_requested": "请求零基位置和确切帧引用。异步完成后按 ticket 交还帧。",
    "probe_changed": "提供命中帧、源坐标、原始值、换算值、单位和可选空间点。",
    "window_changed": "窗或反相变化时提供中心、宽度与附加反相标志。",
    "view_changed": "视图变换、方向和标尺刷新后提供当前视图状态。",
    "measurement_changed": "完成临时测距后提供两端、单位、标定来源和帧引用。",
    "tool_changed": "报告左键当前绑定的交互工具。",
}
NOTES["FrameRef"] = {"probe": "读取指定列、行的换算值，缺失、填充或越界返回 None。"}
FIELDS["FrameRef"] = {
    "ref": "所属数据源、文档、帧键与修订。",
    "pixels": "按行列排列的原始像素，彩色帧在第三维提供 RGB 或 RGBA。",
    "geometry": "列、行、层索引到物理空间的标定。",
    "dimensions": "按帧保留的维度、方向或分组信息。",
    "bits": "每个原始样本的有效位数。",
    "photometric": "源灰阶极性或彩色解释。",
    "slope": "原值到显示域的乘数。",
    "intercept": "相乘后叠加的偏移。",
    "unit": "经确认的换算值单位。",
    "timestamp_ns": "有效源时间戳，单位纳秒，不能用层序号代替。",
    "valid": "与像素对应的布尔有效掩码。",
    "window": "默认显示窗的中心与宽度，缺省用有效值域。",
}
NOTES["Geometry"] = {
    "calibrated": "矩阵、单位和标定出处是否同时具备。",
    "to_world": "从零基像素中心索引映射到已标定坐标。",
    "to_index": "从标定空间反算带小数的索引。",
}
FIELDS["Geometry"] = {
    "affine": "可逆四阶齐次矩阵，列向量依次对应列、行、层基向量和平移。",
    "space": "显式空间标识，未知空间不猜测方向。",
    "unit": "真实空间单位。",
    "calibration": "标定的来源或版本。",
}

NOTES["OrientationLayer"] = {
    "orientation_changed": "报告各侧字母、可用标尺、长度和关联帧。未标定时不生成物理刻度。",
}

NOTES["WindowLevelEditor"] = {
    **VIEW,
    "window_changed": "提供窗中心、宽度、光度反相、预设键、合法域与单位。清空后发送 None。",
}

NOTES["AnnotationLayer"] = {
    **VIEW,
    "annotations_changed": "发送增删、编辑、换帧或历史动作及来源修订和测量信息。",
    "selection_changed": "送出新的选择键，取消时为 None。",
    "statistics_ready": "版本核对通过后报告有效数量、标定值统计和单位。",
    "text_requested": "请求宿主输入注记，返回时应重新核对来源和编辑权。",
    "edit_rejected": "手势无法形成有效图元或没有权限时报告稳定错误码。",
}

FIELDS["Annotation"] = {
    "ref": "精确绑定的数据源、代次、对象与修订。",
    "key": "图元稳定键。",
    "kind": "点、线、角、区域等几何语义。",
    "anchors": "绑定到源空间的锚点序列。",
    "space": "锚点使用的坐标系及原点约定。",
    "revision": "图元自身的编辑版本。",
    "metadata": "标定、输入文字、锁定状态和迁移记录等只读信息。",
    "schema": "结构主版本，不接受未识别版本。",
}

NOTES["MprView"] = {
    **VIEW,
    "plane_changed": "切面原点、法向、面内基、投影模式和同步修订发生变化。",
    "position_changed": "报告联动世界点及其连续体素坐标，包含来源和事务修订。",
    "volume_changed": "装入或清除规则体后发出新引用或 None。",
    "view_changed": "更新任意视图状态后同步报告共享交点。",
}

FIELDS["Volume"] = {
    "ref": "规则体的来源引用。",
    "voxels": "按层、行、列排列的只读原值数组。额外维度需要先显式选择。",
    "geometry": "列、行、层中心映射到世界坐标的仿射标定。",
    "unit": "经过强度换算后的单位。",
    "dimensions": "来源声明的参考空间、维度、光度及窗信息。",
    "frame_keys": "按层对应的来源帧键。",
    "slope": "原值换算乘数。",
    "intercept": "乘法后的偏移量。",
}

NOTES["CrosshairLayer"] = {
    **VIEW,
    "position_changed": "给出位置、来源、事务号、触发视图与参考空间。",
    "mode_changed": "报告自由、吸附或锁定状态。",
}

NOTES["ViewLink"] = {
    "dispatched": "一次联动处理结束，报告事务号及实际改变位置的接收视图。",
}

NOTES["VolumeView"] = {
    **VIEW,
    "camera_changed": "报告相机、投影、采样与显示修订。",
    "crop_changed": "报告裁剪范围，按列、行、层三个轴排列。",
    "transfer_changed": "传递函数改变或复位时报告所有控制点。",
    "transfer_requested": "用户请求编辑色阶，由宿主装配传递函数控件。",
    "point_picked": "返回当前光线的命中世界点、索引与换算值。无可信交点时返回 None。",
    "resource_limited": "采样步数、空间或设备能力不足时报告受限原因。",
}

NOTES["MeshView"] = {
    **VIEW,
    "surface_picked": "报告来源、分区、修订、面及重心，点云给出顶点编号。",
    "camera_changed": "相机变化后报告角度、缩放和平移。",
    "layers_changed": "报告着色模式、工具、分区显隐与透明度。",
    "partition_changed": "报告提交、等待、冻结和过期状态以及每个分区的新旧修订。",
    "snapshot_requested": "跳号、超时或失联时请求宿主按分区提供完整快照。",
    "clip_changed": "报告显示平面的四个参数及是否仅展示引导面。",
    "resource_limited": "软件路径超过可展示范围时发出原因码。",
}

FIELDS["Mesh"] = {
    "ref": "来源及网格修订。",
    "vertices": "局部空间三列数值，每行一个顶点。",
    "faces": "三角面使用三列零基顶点索引。无面时作为点云。",
    "partition": "同一视口内唯一的分区键。",
    "space": "宿主定义的坐标空间标识。",
    "unit": "标定给出的物理单位。",
    "scale": "一个模型单位对应的物理单位数量。",
    "calibration": "标尺或标定来源。缺失时只显示模型单位。",
    "normals": "按点存储的三维法向。",
    "colors": "每顶点零到一的 RGB 或 RGBA。",
    "uv": "每顶点的纹理坐标。",
    "materials": "只读材质引用和解析状态。",
    "source_vertices": "每个显示顶点对应的原始顶点编号。仅同编号可跨纹理接缝连接。",
}
FIELDS["MeshPatch"] = {"base": "被替换分区的完整引用。", "mesh": "紧邻下一修订的网格。"}
NOTES["MeshPatch"] = {"apply": "核对连续性、空间、单位和来源并返回新分区。跳号须向宿主补快照。"}

NOTES["SurfaceMeasureLayer"] = {
    **VIEW,
    "measurement_changed": "当前锚点、空间直线、离散路径、单位、标定、修订和限制原因发生变化。",
    "annotations_changed": "提交、撤销或重新装入后发布完整标注清单。",
    "edit_rejected": "无法使用旧拾取、当前网格或重心坐标时报告原因。",
}

NOTES["Odontogram"] = {
    **VIEW,
    "teeth_selected": "选中牙位或牙面时报告来源修订、原始编号、FDI 与表面键。",
    "view_changed": "翻转、编号、牙列或框选模式变化后报告当前显示参数。",
}

FIELDS["DocumentRef"] = {
    "token": "来源的稳定标识与代次。",
    "key": "不包含身份或路径的对象键。",
    "revision": "同一来源的对象修订。",
    "parser": "产生此对象的解析器标识。",
    "mapping": "宿主指定的映射方案。",
    "fields": "核对对象语义所需的附加字段。",
}

NOTES["PatientBanner"] = {
    **VIEW,
    "field_activated": "用户激活显示字段时只报告字段键与摘要引用。",
    "mask_changed": "隐私遮蔽切换后报告新状态。",
    "snapshot_requested": "跳号、失联或过期后请求宿主提供全量快照。",
}

FIELDS["DisplayEvent"] = {
    "ref": "唯一标识来源、代次、稳定对象与修订的引用。",
    "values": "显示用的字段映射，调用方只提供获准显示的内容。",
    "timestamp_ns": "映射到本机单调时钟的来源时刻，单位纳秒。",
    "expires_ns": "本机单调时钟上的过期时刻，单位纳秒。",
    "quality": "有效快照使用 valid，其余质量按受限状态处理。",
    "full": "完整快照为真，连续修订的增量为假。",
}
NOTES["DisplayEvent"] = {"merge": "按相同来源、对象键与连续修订合并字段。跳号要求重新取得完整快照。"}

NOTES["CallTile"] = {
    **VIEW,
    "action_requested": "只请求动作，附来源引用和观测版本，等待宿主提供新状态。",
    "snapshot_requested": "失联、跳号和过期时请求全量快照。",
}

NOTES["FrameNavigator"] = {
    **VIEW,
    "frame_requested": "请求宿主按 ticket、源引用、零基索引、帧号和定位方式取得完整影像。",
    "cursor_changed": "报告游标位置、真实时基标志及缺口。当前显示帧应以宿主确认为准。",
    "loop_changed": "报告首末源帧号与是否启用区间循环。",
    "playback_changed": "切换回放、冻结或返回实时后报告状态。"
}

FIELDS["FramePoint"] = {
    "ref": "唯一标识来源代次、源帧和修订。",
    "number": "按来源定义的严格递增编号，缺失时保留原编号。",
    "timestamp_ns": "源时间戳，未知时留空。",
    "duration_ns": "当前帧持续的有效纳秒数，可用于保留真实时间缺口。",
}

NOTES["DimensionSelector"] = {
    **VIEW,
    "index_changed": "发送各维下标、维度修订、来源与候选帧引用。异步回传前用 accepts 核实选择仍有效。"
}

FIELDS["DimensionAxis"] = {
    "key": "维度的稳定键，与展示文字无关。",
    "labels": "下标从零开始的显示文字序列，由调用方传入。",
    "title": "轴名称，为空时回退到维度键。",
    "unit": "仅展示宿主已核实的单位。",
    "spatial": "将空间层放到筛选区最后，使用滑块。",
}

NOTES["TransferFunctionEditor"] = {
    **VIEW,
    "curve_changed": "编辑后发送不可变的曲线与新修订。可直接连接到 VolumeView.set_transfer。",
    "selection_changed": "只报告当前选中节点的零基索引。",
}

FIELDS["TransferCurve"] = {
    "points": "位置、颜色和不透明度三元组。两端位置固定为 0 和 1。",
    "interpolation": "使用 linear、smooth 或 step 插值。",
    "revision": "曲线变化时递增的查找表修订。",
}

NOTES["FusionLayer"] = {
    **VIEW,
    "blend_changed": "报告两端的引用、配准修订、混合方式、透明度与当前透镜位置。",
    "availability_changed": "来源、空间或确认状态改变时，报告当前是否允许叠加。",
}

FIELDS["SpatialMapping"] = {
    "source": "从这个来源的毫米世界坐标开始，包含来源代次和修订。",
    "target": "矩阵变换后所在的目标对象引用。",
    "matrix": "四阶齐次矩阵，列向量右乘于矩阵，末行固定为 0、0、0、1。",
    "revision": "宿主管理的映射修订。",
    "confirmed": "只有宿主完成核对才允许空间联动。",
}

NOTES["VolumeView"]["volume_changed"] = "当前规则体切换时发出完整引用，清除或受限时发送空值。"

NOTES["SegmentationLayer"] = {
    **VIEW,
    "mask_patch_created": "提交或撤销、重做时提供原始引用、局部边界、修改前后值和新修订。",
    "selection_changed": "选中可编辑的分段号。",
    "availability_changed": "在空间绑定可用性改变时发出布尔值。",
    "edit_rejected": "报告笔画超限或修订已过期，整笔放弃。",
}

FIELDS["Segmentation"] = {
    "grid": "独立的二维原始掩膜帧或已定向的三维规则体。",
    "segments": "标签表或一个二值、分数分段。",
    "kind": "label、binary 或 fractional。",
    "maximum": "分数上限，概率或占有率等于原值除以上限。",
    "fraction": "分数图指定 PROBABILITY 或 OCCUPANCY。",
    "background": "背景码值。为 None 时不允许以擦除方式写入背景。",
    "pixel_reference": "标明逐像素对齐的完整二维来源标识，不用于毫米测量。",
}
FIELDS["Segment"] = {
    "number": "来源中的分段号，标签零出现时须明确背景含义。",
    "label": "宿主提供的展示名。",
    "algorithm": "来源声明的创建方式。",
    "tracking_uid": "来源提供的跨对象追踪标识。",
    "cielab": "来自分段属性的三项 CIELab 编码，原样保留。",
}
FIELDS["MaskPatch"] = {
    "ref": "工作副本源网格的完整引用。",
    "revision": "本次更改完成后的修订。",
    "segment": "当前编辑的分段号。",
    "bounds": "按列、行、层排列的半开区间。",
    "indices": "按源数组连续顺序排列的唯一扁平下标。",
    "before": "与下标逐项对应的修改前码值。",
    "after": "对应的修改后码值。",
    "action": "画笔、擦除、撤销或重做。",
}

NOTES["LandmarkLayer"] = {
    **VIEW,
    "pair_changed": "修订端点后报告两侧坐标、残差、来源、点对键和修订。",
    "selection_changed": "共享会话中的点对选择改变时报告稳定键。",
}

NOTES["LandmarkReview"] = {
    "changed": "渲染内容或映射更新，所有关联层在下一帧刷新。",
    "pair_changed": "报告手动修订后的单条完整结果。",
    "selection_changed": "选择变化时报告当前的稳定键。",
}
FIELDS["LandmarkPair"] = {
    "key": "点对的稳定键。",
    "left": "左侧毫米世界坐标，未指定时为空。",
    "right": "右侧毫米世界坐标，未指定时为空。",
    "revision": "该点对的独立修订。",
}

NOTES["MeasurementReportView"] = {
    **VIEW,
    "selection_changed": "选择新节点时报告来源和一基路径。",
    "reference_activated": "用户请求定位时报告来源、图形、帧号、分割引用和范围。",
}

FIELDS["ReportCode"] = {
    "value": "原始代码。", "scheme": "编码体系。", "meaning": "原始含义。", "version": "编码版本。",
}
FIELDS["ReportTarget"] = {
    "key": "目标实例标识。", "storage": "对象存储类标识。", "frames": "一基帧号范围。", "segments": "原始段号。",
}
FIELDS["ReportItem"] = {
    "path": "自根起算的一基路径。", "kind": "内容值类型。", "name": "测量名称编码。",
    "value": "原始值文本。", "unit": "单位编码。", "code": "分类或数值限定符。",
    "relation": "与上级的关系。", "template": "结构模板标识。", "targets": "指向的对象及范围。",
    "link": "同一文档内的引用路径。", "graphic": "图形类型。", "points": "原始图形点。",
    "space": "坐标空间或参考系标识。", "issue": "未映射原因。", "original": "对应的原始数据节点。",
}
FIELDS["ReportLocation"] = {
    "frame": "原图帧。", "segmentation": "原始分割文档引用。", "number": "一基分割帧号。",
    "segment": "分割段号。", "mask": "对应二值、分数或标签网格。",
    "graphic": "定位图形类型。", "points": "零基像素中心坐标，已经转换原点。",
}

FIELDS["PresentationState"] = {
    "ref": "原呈现文档标识和修订。", "target": "目标帧的完整引用。", "area": "按变换后角点顺序记录的原图一基地址。",
    "aspect": "行、列方向的间距或比例。", "rotation": "翻转前的顺时针角度。", "flip": "旋转后水平翻转。",
    "window": "显示窗的中心及宽度。", "inverse": "呈现最终极性。", "graphics": "按图层顺序排列的显示图文。",
    "mode": "适配、放大倍率或实际尺寸。", "magnification": "放大模式下的物理像素倍率。", "original": "原始数据集。",
}
FIELDS["DisplayGraphic"] = {
    "layer": "源图层名称。", "kind": "文字或几何类型。", "units": "点及锚点的坐标基准。",
    "points": "原始几何点或文字锚点。", "filled": "填充闭合图形。", "text": "纯文本内容。",
    "box_units": "文本框坐标基准。", "bounds": "文本框两角。", "align": "文字水平对齐。", "leader": "显示文字引线。",
}

NOTES["DentalFilmGrid"] = {
    **VIEW,
    "slot_activated": "按片位键选择，返回原帧引用、关联牙位和显示方式。",
    "slots_changed": "重排后返回受影响的位置键及新帧引用，供宿主处理。",
    "tooth_selected": "当前牙位及关联片位按原始编码报告。",
    "measurement_changed": "完成局部测距，返回原始端点、校准和单位。",
    "region_selected": "按宿主给定的选区索引联动，不推断选区属于哪颗牙。",
    "view_changed": "查看倍率、朝向、工具与布局变化。",
}

FIELDS["DentalFilm"] = {
    "key": "稳定片位键。", "frame": "不可变原片，空位可传 None。", "teeth": "宿主明确指定的 FDI 牙位。",
    "mode": "口内片 intraoral 或全景片 panoramic。", "arch": "可选上颌 upper 或下颌 lower。",
    "side": "按患者侧别传入 right、left 或 front。", "rotation": "原片的顺时针旋转角度。",
    "mirror": "是否作水平镜像。", "patient_plane": "宿主已核验患者量测平面，单独为真不能补齐标尺。",
    "regions": "原片上的局部框，不按排列猜测牙位。", "title": "宿主准许展示的片名。",
}
FIELDS["Projection"] = {
    "kind": "片种。", "intent": "显示或后续处理用途。", "patient": "患者平面候选行距和列距。",
    "detector": "探测器间距，不可用于患者物理测距。", "calibration": "来源声明的校准方式。",
    "side": "原始侧别。", "orientation": "患者原始方向。", "view": "投照方向。",
}

NOTES["ElectrodeMap"] = {
    **VIEW,
    "freeze": "冻结当前显示。持续接收各项更新，当前连接状态独立显示。",
    "follow_latest": "取消冻结并显示每项最新版本。失联或过期时不显示原值。",
    "disconnect_source": "标记单键失联。不指定键则标记整个源失联。",
    "bind_source": "取得可跨线程投递完整快照的入口，切源、销毁后原入口失效。",
    "apply_event": "在界面线程应用同源且修订递增的完整快照，不接受局部拼接。",
    "set_document": "提交来源、电极布局、初始读数与选中键。位置和波形通道互不推断。",
    "apply_events": "按电极键批量更新快照，返回被替换的电极数。",
    "status": "读取指定电极的显示快照、实时输入状态及来源。默认返回选中电极。",
    "contact_counts": "统计当前显示里每种接触状态的电极数，未声明时归入未知。",
    "select_electrode": "按键选取，设 locate=True 可平移到视图中心。",
    "set_display": "切换 label 标签或 impedance 阻抗读数。",
    "set_contact_visible": "独立显示或隐藏接触色和统计，不更改宿主传入的数据。",
    "set_zoom": "指定相对缩放倍数。滚轮以指针为中心缩放。",
    "reset_view": "重置缩放和平移，保留当前选取。",
    "selected": "当前电极键，布局为空时为 None。",
    "zoom": "相对初始画面的缩放倍数。",
    "electrode_selected": "发送选中的电极、源代次、状态修订和输入状态。",
}

FIELDS["Electrode"] = {
    "key": "来源中的电极键，不以导联名替换。",
    "label": "宿主提供的显示标签。",
    "x": "单位圆内的横坐标，向右为正。",
    "y": "单位圆内的纵坐标，向前为正。",
}

FIELDS["SourceToken"] = {
    "source_id": "宿主分配的来源标识，不写入真实姓名或文件路径。",
    "epoch": "递增的来源代次，用于拒绝上一个来源的迟到响应。",
}

NOTES["MetricTile"] = {
    **VIEW,
    "freeze": "冻结当前显示。持续接收各项更新，当前连接状态独立显示。",
    "follow_latest": "取消冻结并显示每项最新版本。失联或过期时不显示原值。",
    "disconnect_source": "标记单键失联。不指定键则标记整个源失联。",
    "bind_source": "取得可跨线程投递完整快照的入口，切源、销毁后原入口失效。",
    "apply_event": "在界面线程应用同源且修订递增的完整快照，不接受局部拼接。",
    "set_accent": "选择视觉强调色名，不对阈值或严重度赋予语义。",
    "set_document": "安装一个完整的设备读数快照，替换上次来源和输入入口。",
    "set_source": "按来源和指标键建立空订阅，等待首个完整快照。",
    "status": "读取当前显示值、单位、时刻、状态、显示修订与最新输入修订。",
    "metric_activated": "单击或按回车、空格发送显示快照。后续动作由宿主决定。",
}

NOTES["ClinicalValueEdit"] = {
    **VIEW,
    "configure": "宿主设置数字或定性模式、允许的单位、比较符、候选词、地区和精度，重置原文。",
    "set_value": "提交原文、比较符和单位并设置撤销基线，不产生用户编辑事件。",
    "value": "返回原文、比较符、单位、解析状态、有效 Decimal 或定性文本。保留末尾零。",
    "accept_edit": "确认有效编辑。格式无效、未完成、精度超出或正在组词时拒绝提交。",
    "cancel_edit": "放弃编辑，连同比较符和单位回退到上次提交。",
    "value_edited": "用户修改原文、单位、比较符或选择定性结果时报告当前快照。",
    "value_submitted": "用户确认后发出的完整编辑结果，由宿主决定后续保存。",
    "edit_cancelled": "取消编辑后发出恢复的快照。",
}

NOTES["ResultCellDelegate"] = {
    **VIEW,
    "cell_activated": "按当前模型索引发出稳定行键、列键、结果原文、状态与来源修订。",
    "activate": "显式激活当前表格中的一个索引，触发前核验模型与委托归属。",
}

NOTES["ResultTableModel"] = {
    **VIEW,
    "set_columns": "设置列键与标题。调换表头的可视位置不会改写字段映射。",
    "set_document": "安装同源完整快照行，重复键、来源不符或超出容量时拒绝切换。",
    "index_for": "按稳定行键和列键查询当前索引，不存在时返回空索引。",
    "sort": "按字段原文排序，保留当前行键和持久索引。不会计算数值排名。",
    "set_disconnected": "将单行或所有行标识为失联，等待宿主恢复。",
    "status": "取得稳定行键对应的状态、显示修订和等待版本。",
    "apply_event": "只接受匹配源代次的更新。增量跳号时清除可用状态并请求补齐。",
    "snapshot_requested": "报告需要补齐的行键、当前引用和目标修订。",
}

NOTES["ReferenceBand"] = {
    **VIEW,
    "set_document": "传入一行或多行参考数据。同一批行来自同一个来源代次。",
    "apply_row": "按稳定键用新修订替换整行，不拼凑旧参考值。",
    "location": "按行键返回测量点、原值和端点关系。单位不兼容时不作定位。",
    "set_heading": "设置标尺标题和图例的可见性。",
    "set_columns": "配置并排标尺的最大列数。空间不足时自动减列，默认单列展示完整说明。",
    "select_marker": "按行键定位到指定测量点并报告当前行。",
    "marker_activated": "点击或键盘定位后给出行键、来源、命中段和未声明开闭的端点。",
}

FIELDS["BandRow"] = {
    "ref": "包含稳定行键和修订的来源引用。", "title": "标尺名称。",
    "raw": "未改写的原始结果文字。", "unit": "测量点的单位。",
    "intervals": "各段保留自己的上下限、单位和端点属性。",
    "marker": "用于绘图的测量位置，不从原始文字猜测。", "caption": "标题下方的说明。",
    "domain": "可选可见坐标范围，超界时显示提示。",
}
NOTES["BandRow"] = {"location": "返回原文、定位状态和区间键的几何关系，不作医学判断。"}
FIELDS["ReferenceInterval"] = {
    "key": "段标识。", "low": "下端点，无下界时为 None。", "high": "上端点，无上界时为 None。",
    "unit": "区间单位，与测量点不一致时隐藏标尺。", "low_closed": "是否含下端点，None 表示未提供。",
    "high_closed": "是否含上端点，None 表示未提供。",
}
NOTES["ReferenceInterval"] = {"includes": "按原始精度判断几何包含关系，端点开闭未知时返回 None。"}

NOTES["BedTile"] = {
    **VIEW,
    "selected": "该床位当前是否选中，独立于占用和键盘焦点。",
    "set_selected": "由宿主配置选择状态，切换稳定键或来源后清除。",
    "set_document": "安装完整位置快照。传 None 清空原内容和选择。",
    "displayed_state": "查询当前仍可见的占用、关联、标记以及来源与末次状态。",
    "activated": "按下和释放期间版本一致时发送位置键、选择态和观测修订。",
    "snapshot_requested": "失联、过期或增量跳号后请求上游补送全量。",
}

NOTES["DicomWebPartsView"] = {
    **VIEW,
    "part_activated": "发出部分引用、类型、实例 UID、原帧引用、状态、原因和载荷区间。",
}

FIELDS["DicomPart"] = {
    "ref":"响应内唯一的来源、代次和修订引用。","service":"明确指定的本地响应类型。",
    "kind":"查询、元数据、实例、帧、渲染、独立载荷或存储项。",
    "instance":"实例 UID，缺少时不推断。","storage":"SOP 类 UID。","frame":"原始帧编号，从一开始。",
    "http":"外层响应码。","status":"逐项结果，和外层状态独立。","reason":"原始无符号原因码。",
    "span":"载荷的左闭右开字节范围。","headers":"允许显示的头字段。","tags":"授权短标签。",
    "preview":"可选的脱敏原文开头。","digest":"二进制分段的完整性摘要。","sequence":"对应回执序列标签。",
    "ordinal":"序列中从一开始的项号。",
}

NOTES["Hl7MessageView"] = {
    **VIEW,
    "field_selected": "仅发送来源引用、字段路径、段名、同名段序号和原始字节范围。",
}

FIELDS["Hl7Message"] = {
    "ref":"当前消息的不可变来源引用。","raw":"授权的原始消息字节。","encoding":"本地解码器标识。",
    "charset":"声明或宿主确认的字符集。","version":"原文中的消息版次。","separators":"原始分隔符和编码字符。",
    "message":"消息类型与触发事件原文。","segments":"按物理顺序保存的段。","issue":"无法解析时的稳定原因码。",
    "offset":"原因对应的原文偏移。",
}
FIELDS["Hl7Field"] = {
    "path":"一基段、字段、重复、分量和子分量路径。","span":"原文左闭右开字节范围。",
    "value":"原始结构值或最末层解码值。","children":"保持原始顺序的下一级字段。",
}

NOTES["FhirResourceView"] = {
    **VIEW,
    "reference_requested":"显式请求时发送原始引用、状态、位置、宿主引用和已解析的本地资源路径。",
    "field_selected":"发送当前树路径与来源字节位置。",
}

FIELDS["FhirResource"] = {
    "path":"资源根节点在原件中的零基路径。","resource_type":"声明的类型名。","identifier":"本地逻辑标识。",
    "version":"资源版本号。","full_url":"Bundle 入口给出的完整原始标识。","container":"内含资源的所属路径。",
}
FIELDS["FhirLink"] = {
    "path":"原始引用所在的字段路径。","literal":"引用原文。","state":"本地、宿主、重名、缺少或外部。",
    "target":"唯一的本地目标路径。","host":"宿主显式提供的对象引用。",
}

NOTES["Wst846MessageView"] = {
    **VIEW,
    "path_selected":"发出分册、版次、命名空间、原文字节范围与当前映射修订。",
}

FIELDS["WstDocument"] = {
    "ref":"宿主为本条消息分配的引用。","raw":"已授权的原文字节。","part":"分册编号。","edition":"宿主指定的版次。",
    "template":"识别使用的授权模板。","index":"位置及结构索引。","issue":"版次、结构或服务不匹配时的原因码。",
    "identity":"本模板对应的首个代表字段。","extensions":"扩展字段的位置集合。",
    "unmapped_extensions":"未提供映射的扩展属性与文本位置。","site":"选择本地模板的机构键。",
}
FIELDS["WstTemplate"] = {
    "part":"分册编号。","edition":"交互标准版次。","service":"本地服务标识。","root":"预期根元素。",
    "namespace":"按模板匹配的 XML 命名空间。","identity":"相对根元素的必需字段路径。","revision":"本地映射修订。",
    "fields":"宿主提供的名称、类型、约束、基数、来源和单位。",
}

NOTES["VendorFieldView"] = {
    **VIEW,
    "mapping_selected":"仅发出字段键、版本、目标键和允许定位的字节范围。",
    "preview_changed":"发出只供浏览的预览帧。切源或撤销后发出 None 以清空关联视口。",
}

FIELDS["VendorField"] = {
    "key":"同一来源内稳定的行键。","name":"原始字段名称。","span":"在原始文件中的字节区间。",
    "raw":"通过披露检查后的原文。","unit":"原始数据声明的单位。","target":"映射键。",
    "value":"通过有效性和单位检查后的结果。","output_unit":"宿主指定的输出单位。",
    "kind":"映射、受限或缺失原因。","formula":"对照使用的换算说明。","revealed":"能否在本次授权范围内查看原始值。",
}
FIELDS["VendorRule"] = {
    "source":"已授权字段名称。","target":"宿主的目标键。","unit":"宿主声明的源单位。",
    "output_unit":"换算后的目标单位。","zero":"原值减去的基线文本。","scale":"减去基线后所乘的系数文本。",
    "codes":"原始码与显示值的对应表。","private":"私有组、创建者、块内偏移和 VR。",
}
FIELDS["VendorDocument"] = {
    "ref":"原始对象的代次和修订。","identity":"设备和格式的确切组合。","revision":"授权映射的修订。",
    "rows":"披露后的不可变字段列表。",
}
FIELDS["VendorDictionary"] = {
    "identity":"厂商命名空间、型号、固件和格式版次。","revision":"本地字典修订。","rules":"显式提供的字段规则。",
}
FIELDS["VendorIdentity"] = {
    "namespace":"厂商命名空间。","model":"设备型号。","firmware":"固件版本。","edition":"格式版次。",
}

NOTES["CurvedReformatView"] = {
    **VIEW,
    "path_changed": "返回更新后的路径、修订和截面世界坐标。",
    "position_changed": "同步所选截面、弧长、原始位置和对应体素。",
    "locate_requested": "宿主据此打开原图或联动其他已配准视口。",
    "location_rejected": "接收到不可定位的输入时给出原因代码。",
}

FIELDS["ArchPath"] = {
    "ref": "所绑定体数据的完整引用和来源代次。",
    "points": "路径平面内按行进方向排列的世界控制点。",
    "up": "朝展开图上方的世界单位向量，垂直于路径平面。",
    "revision": "路径修订号，与体数据修订分别核对。",
    "distances": "每个控制点的累计弧长。",
    "normals": "各控制点处连续插值的截面横轴。",
}
NOTES["ArchPath"] = {"length": "以体数据的校准空间单位表示的总弧长。"}

NOTES["PeriodontalChart"] = {
    **VIEW,
    "site_edited": "给出来源、牙位、期次、位点、原始输入、精度和解析状态，由宿主决定是否保存。",
    "site_selected": "同步当前牙位、期次、位点名称和显示原值。",
}

NOTES["BodySiteMap"] = {
    **VIEW,
    "sites_selected": "返回有序键和各选区的患者侧别、视角、标题及来源。",
    "choices_requested": "点击重叠轮廓时报告待明确选择的候选区域键。",
    "view_changed": "报告缩放、平移、镜像与多选模式。",
    "marker_activated": "点击已有标记列表时报告标记与所在区域。",
}

FIELDS["BodyRegion"] = {
    "key": "同一来源内稳定且唯一的区域标识。",
    "label": "由宿主提供的本地化部位名称。",
    "view": "front 正面或 back 背面，镜像不修改该值。",
    "side": "患者自身的 left、right、center、both 或 unknown。",
    "contour": "视图内的归一化多边形顶点。",
    "anchor": "可选的序号锚点，默认取区域包围框中心。",
}
FIELDS["BodyMarker"] = {
    "key": "已有标记的稳定标识。",
    "label": "可选的显示文字，省略时使用区域名称。",
    "region": "所在的区域键，必须属于本次装入的轮廓。",
    "position": "相对于正面或背面的归一化坐标。",
}

FIELDS["EncapsulatedModel"] = {
    "document": "完整的外层 DICOM 元素树。",
    "mesh": "可独立查看的原始几何，不含显示变换。",
    "storage": "声明的封装存储类标识。",
    "instance": "核对后的外层实例标识。",
    "frame_uid": "原点及轴方向所属的参考系。",
    "mime": "与存储类和实际载荷交叉核对的媒体类型。",
    "units": "原始编码系统和模型空间单位。",
    "length": "扣除偶数字节填充的有效载荷长度。",
    "digest": "有效载荷的 SHA-256，用于外部清单核对。",
    "restrictions": "未确认参考系、单位冲突或未解析材质的原因代码。",
}

FIELDS["RigidRegistration"] = {
    "ref": "配准对象的实例、来源代次和修订。",
    "target_uid": "登记后的目标参考系标识。",
    "transforms": "只读来源项，保留各自的参考系、实例引用和组合矩阵。",
}

FIELDS["AcquisitionInspection"] = {
    "ref":"仅包含授权来源键和修订的引用。","kind":"宿主确认的采集语法。","summary":"只含允许披露的字段。",
    "preview":"不能用于探针或量测的预览帧。","issue":"当前授权、版本或预览能力的限制。",
}

FIELDS["VideoTrack"] = {
    "codec":"平台解码器使用的编码名。","width":"原始图像像素宽度。","height":"原始图像像素高度。",
    "profile":"编码配置编号。","level":"码流等级编号。","points":"按呈现顺序排列的帧引用和时间。",
}
NOTES["VideoFrameReader"] = {
    "frame_ready":"返回当前请求编号与已核对呈现时刻的完整影像。",
    "failed":"返回请求编号与失败原因码，宿主据此结束等待并清除旧画面。",
}
