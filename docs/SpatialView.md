# SpatialView 空间视图（EXP）

[English](SpatialView.en.md) · [组件手册](USAGE.md#spatial-view) · [公开样本与许可](../THIRD-PARTY.md#spatial-demo) · [验证进度](superpowers/plans/spatial-progress.md)

SpatialView 是 Qt 原生的三维查看器。一个视口可以同时显示点云、扫描、轨迹、机器人网格与高斯外观。只需静态点云时，使用下面的第一段代码即可。需要查看参数、信号和对象字段时，在 Demo 的「高级组件 → 图形与节点 → SpatialView 空间视图（EXP）→ 接口参考」搜索英文名称。

## 打开工作台

在仓库根目录运行 `uv run --locked main.py`，搜索 `SpatialView`。按[下载与存放指南](DEMO-DATA.md#spatial)准备一种场景即可。楼梯扫描和机器人 ZIP 放到 `data/spatial/`，博物馆模型放到 `data/spatial/splats32k/`。选择场景后点「重新读取」。激光地图首次分块加载会在本地创建缓存。手册和测试均可离线运行，未提供文件时显示空态。Kit 不下载、不附带、不解析这些 Demo 文件。

要复现 [README 展墙](screenshots/gallery_dark.png)，使用[固定版本的 225 个模型和批量下载命令](DEMO-DATA.md#gallery)。用两个不同编号的模型即可试用「展墙」和「查看全部」。

| 工作台 | 可以直接试什么 | 数据边界 |
| --- | --- | --- |
| 地图 | 切换融合图和逐站点云，展开时间轴，逐站步进，切换积压和断流 | 测站来自文件。播放时长经过压缩，站间运动为插值 |
| 数字孪生 | 切换模型、跟随、查看部件与传感器，预览目标并观察回执 | 关节、路径和回执在 Demo 中仿真，不连接设备 |
| 三维高斯 | 单件旋转、调不透明度，切至展墙，按「查看全部」同屏显示，再从列表定位 | 外观重建没有可靠的实际尺寸。精确量测需要独立的可信几何 |

## 1. 显示主程序的点云

```python
from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import CloudBlock, FrameMeta, SpatialScene

def make_view(parent, xyz, source, session):
    view = SpatialView(parent)
    meta = FrameMeta(source=source, session=session)
    view.activate_session(source, session)
    points = CloudBlock.from_xyz("points", xyz, revision=1)
    view.set_scene(SpatialScene(meta, revision=1, clouds=(points,)))
    view.set_config(point_size=2, color_mode="height", read_only=True)
    view.fit_scene()
    return view
```

传入 N×3 米制绝对坐标。大文件在工作线程中构造不可变的块，回到 GUI 线程调用视图方法。直接构造 `CloudBlock` 时，`xyz` 是相对 `origin` 的局部坐标。`from_xyz` 先减去双精度原点，再保存单精度局部值。无效行和对应属性同时剔除，`source_id(row)` 返回原始标识。按需提供 `intensity`、`rgb`、`ring`、`label`、`source_ids`、`source_offset` 与 `time_offset_ns`。

- 右手系，机体 X 向前，Y 向左，Z 向上。角度为弧度，四元数按 **xyzw** 排列。列向量从子系映射至父系。更换固定坐标系前调用 `reset_stream()`，随后在创建会话前配置 `set_config(fixed_frame=...)`。
- 点径为 1 到 32 物理像素。颜色模式支持 `height`、`intensity`、`rgb` 和 `mono`。主题提供五色渐变。`colors` 接受三或五个颜色，`height_range`、`intensity_range` 接受严格递增的上下界。空序列恢复默认值。
- `set_layer_visible(name, visible)` 控制图层。`set_depth_range((lo, hi))` 以视图中心为零，指向观察者为正，单位为米，传入 `None` 取消。图形、拾取与标注使用同一相机。
- `set_texts({"empty": "等待点云"})` 局部覆盖提示。宿主也可用 UIKit 的 `set_translations` 提供完整的 `spatial.*` 文案。保留各消息中的格式变量。无障碍描述会报告来源、选择、测量和时效变化。

## 2. 操作和测量

| 操作 | 效果 |
| --- | --- |
| 中键拖动或左拖 | 绕世界竖轴和当前右轴旋转，可越过极点 |
| Shift 加中键、Shift 加左键或右拖 | 按逻辑像素平移 |
| 滚轮、Ctrl 加中键、双指 | 以指针或手势中心缩放。双指也可平移 |
| 中键单击可见几何、空白中键或 C | 固定或解除世界旋转中心 |
| 左键、句号、F、R | 选择、聚焦、跟随、复位 |
| M、Esc | 启用测量、取消当前手势或退出工具 |
| 空格、左右键 | 请求宿主切换播放状态、按真实样本前后步进 |

`set_navigation(sensitivity=1, reverse_wheel=False)` 可选 0、1、2 三档。`set_camera` 接受 `"orbit"`、`"top"`、`"follow"` 或不可变的 `Camera`。`set_follow_target("arm")` 选择部件的世界原点，随后用 `set_camera("follow")` 或 F 进入跟随。调用 `set_follow_target()` 恢复跟随整机。未知 ID 返回 `False`，不会更换目标。目标暂时不可用时保留最后可信视角，恢复后自动跟随。新会话会清除部件绑定。`camera.project(point)` 和 `pick(x, y)` 使用左上角为原点的逻辑坐标，无需乘 DPR。

`set_tool("select")` 启用选择。`selection_changed` 可能收到 `None`。对象可用 `select_object(object_id, focus=True)` 从列表定位。`set_tool("measure")` 以可信几何为端点，`set_tool("ground", plane_z=z)` 在指定平面上量测，接近平视时拒绝求交。`measurement_finished` 提供两端、三维长度、水平长度和有符号高差。保留结果中的来源、会话、时间、修订和原始索引。粗块命中需待叶块就绪，高斯外观不能用作尺寸或碰撞依据。

地图的其他区域更新时，已落下的端点和已完成的测量可以跨过增量修订。组件会核对原始块身份、坐标变换及网格位置。若仍有效，`view.measurement` 反映新修订，已交给宿主的旧结果保持原样。端点的源块被替换、三角面随部件移动、回环修正、失同步或切换运行模式时，应重新拾取。

## 3. 接入实时状态、地图修订和回放

```python
from InstructionX_UIKit.spatial import FrameMeta, RuntimePolicy, SpatialFrame

def connect_stream(view, pose_limit_ns, scan_limit_ns):
    view.set_runtime_policy(RuntimePolicy(
        mode="live", synchronized=True,
        pose_age_ns=pose_limit_ns, scan_age_ns=scan_limit_ns,
    ))
    return view.open_inbox(capacity=128)

def publish(inbox, source, session, revision, sequence, now_ns,
            pose, pose_ns, scans, scan_ns):
    meta = FrameMeta(source=source, session=session, sequence=sequence)
    return inbox.publish(SpatialFrame(
        meta, now_ns, revision, pose=pose, pose_stamp_ns=pose_ns,
        scans=tuple(scans), scan_stamp_ns=scan_ns,
    ))
```

本例只适用于采样时刻已对齐本机单调时钟的流。所有 `*_ns` 使用整数纳秒。`FrameMeta.received_at` 和 `ttl_s` 单独使用秒。时钟不可比时设置 `synchronized=False`，此时 `age_ns` 为空，可用 `received_age_ns` 与 TTL 判断接收情况。重复使用扫描时保留原始扫描时刻和数据块。没有扫描就传空元组，不补零。通过 `source_state_changed` 和 `source_states()` 分别处理位姿与扫描。最后可信位置可能仍可见，需同时检查质量。

1. GUI 线程先绑定与场景相同的 `source / session / epoch / clock_id`，再创建收件箱。只有生产者调用 `publish`。高频帧按最新完整快照合并，地图增量和 `SpatialEvent` 独立保序。返回假值时由宿主处理拒收、背压或重同步，不能默默丢弃告警。GUI 线程也可直接 `set_frame`。收件箱第一次有待处理数据时通知界面。隐藏期间不反复唤醒，重新显示时统一消费。未指定 `received_at` 时，收件箱按各通道样点首次发布的时刻计算接收期限，直接调用 `set_frame` 则使用接收调用的时刻。
2. `SceneDelta` 中的 `base_revision` 必须等于当前地图修订，替换块时增加块版本。用 `apply_delta` 原子更新，回环设置 `loop_closure=True`。下一帧必须引用新修订。若两者来自同一批更新，调用 `inbox.publish(frame, delta=change)`，避免两次发布之间出现没有位姿或扫描的画面。两者的会话、时钟和修订必须一致，帧时间不得早于地图。配对拒收时两者均不入队，队列已满或地图断代时仍会要求重同步。界面按序处理全部增量，仅保留最新的完整帧。成对入队不替代界面对内容和变换的校验。失同步会取消待加载的分块请求，拒绝迟到交付。响应 `resync_requested` 时提供可信完整场景，重新打开已关闭的收件箱。
3. 用 `TransformSample` 传入变换，按采样时刻对齐。原始扫描在后台用 `TransformTree.deskew` 计算运动补偿，视口只接收已完成补偿的块。缺链、时间越界和过大插值间隔均会拒绝使用。用 `Route` 叠加轨迹，`trajectory()` 保留分段，`path_deviation()` 查询规划偏差。`RuntimePolicy.history` 限制轨迹点数，默认保留最近 4096 个样点。相邻帧若只修正同一段内最后一次采样的坐标，轨迹会原位更新。断流和回环前后分段显示，`SpatialFrame(track=False)` 允许只更新当前位姿。
4. 回放使用独立的 `RuntimePolicy(mode="playback")`。用 `set_frame(frame, now_ns=cursor_ns)` 和 `refresh_sources(cursor_ns)` 明确驱动回放时钟。拖动寻址、时钟倒退或换源后增加 `epoch` 或更换会话，重新提交同分段场景。监听 `playback_requested` 的 `previous`、`next` 和 `toggle`。文件、时间轴、速度和缓冲均归宿主。

## 4. 组装数字孪生与处理意图

`MeshAsset` 保存顶点、三角面和可选顶点色与法线。`Entity` 按 `mesh_id` 复用几何。可把根设为 `tracked=True`，子部件通过 `parent` 挂载并指定 `Joint` 或 `Sensor`。旋转关节用弧度，平移关节用米。每帧选择 `joint_values` 或 `part_poses` 其中一种。`part_poses` 是固定坐标系下的最终位姿，直接覆盖对应部件的父级变换，子件继续继承。仅提供部件位姿时，整机定位保持缺失，不能据此授权意图。`source_states()` 中的 `parts` 使用帧时间与 `pose_age_ns`，过期或失去整机定位时保留相应部件的最后可信位置和采样时刻。通过 `diagnostics()["missing_meshes"]` 区分缺失模型和真实网格。

视图默认只读。仿真宿主先设置 `mode="simulation"`、`read_only=False` 并提供新鲜有效的位姿，再调用 `authorize_intents(context, object_id, valid_until_ns=..., timeout_ns=...)`。前者是单调时钟绝对期限，后者是单次请求的有效时长。使用 `set_tool("target")` 或 `preview_pose` 预览，Ctrl 加 Z 撤销草稿，Enter 或 `submit_intent()` 显式提交。实时模式还要求独立授权和可核验的时限。回放禁止请求。

`pose_requested` 和 `action_requested` 只传递意图。宿主校验权限、会话、设备代、场景、目标和期限并执行联锁。通过 `resolve_request` 区分 accepted、executed、rejected、conflict。只有包含匹配的 `observed_request`、`observed_object` 和更新鲜观测的 `snapshot` 能确认 applied。失焦、撤权、过期、断流、设备重建和模式切换都会使相关请求失效。控制循环、重试和看门狗不能等待 GUI 或 GPU。

## 5. 按需读取大场景

```python
from InstructionX_UIKit.spatial import PagingPolicy, SceneIndex

def page(view, metadata, version, enqueue, cancel):
    view.blocks_requested.connect(enqueue)
    view.blocks_cancelled.connect(cancel)
    index = SceneIndex(tuple(metadata), version=version)
    view.set_scene_index(index, policy=PagingPolicy(error_px=2))
    view.fit_scene()

def deliver(view, request, block):
    pair = [(request, block)]
    if request.info.kind == "gaussian":
        return view.submit_gaussian_blocks(pair)
    return view.submit_cloud_blocks(pair)
```

- 在 `BlockInfo` 中提供世界边界、元素数量、类型、层级、版本、误差和每元素字节数。父边界覆盖所有子块，ID 不与直接场景重复。父块在子块就绪前提供覆盖。`error_px=0` 请求叶块。用 `set_hotspots` 标记优先细化区域。粗层点由宿主选择。对轮廓、细杆和台阶转角保留足够的原始样点，使用 `source_ids` 记录映射。相同采样比例下，沿文件行号等距抽取可能造成斜边走样。
- `enqueue` 收到的是一批请求。后台读取并校验文件，原样保留每个 `BlockRequest`，再以 Qt 排队信号在 GUI 线程调用 `deliver`。相机、视口、时钟、设备或修订变化会使旧请求失效。用 `fail_block` 报告读取错误，修复后 `retry_blocks()`。切换场景时取消工作，切勿在绘制回调读取文件。
- 相机、图层或视口改变后，分页计划会在事件循环中更新。绑定索引后可读取 `diagnostics()["pages"]`。若 `plan_pending` 为真，当前计划正在排队或计算，即使 `pending` 为零也要等计划更新再判断可见数量。`pending` 仅表示尚待交付的读取请求数。隐藏视图会暂停规划，重新显示后需再次检查。
- 快速跨区时可设置 `PagingPolicy(prefetch_bytes=48 << 20)`。该上限从可用驻留预算中划出，默认 0。先满足可见内容及其细化请求，再按索引顺序预取视野外的根级粗块和依赖，不绘制视野外几何。实时优先模式出现压力时停止预取。通过 `diagnostics()["pages"]` 中的 `prefetch` 与 `prefetch_ready` 确认计划数与就绪数。给全图粗层留足空间并等待预热结束，才能在快速转场时获得完整覆盖。
- 按真实格式设置 `resident_bytes`、`dynamic_reserve`、`max_pending`、`upload_bytes` 和 `upload_ns`。这些预算不包含全部临时内存。默认固定质量。只有显式启用 `quality="realtime"` 时，宿主的 `report_pressure` 才允许放宽非热点误差，恢复后可再细化。每次传入 `True` 升一级，传入 `False` 降一级，范围为 0–4。非零等级会在视图与无障碍说明中提示。`diagnostics()["pages"]` 的 `pressure` 表示当前等级，`degraded_ns` 记录本次索引会话内处于非零等级的时间，切回固定质量后保留累计值。实际精度还取决于可见层级与热区。

## 6. 高斯、设备与诊断

`GaussianBlock` 接收局部中心、三个正线性尺度、xyzw 四元数、线性不透明度和形状为 N×1/4/9/16×3 的实球谐系数。由宿主解码 PLY 的对数尺度、旋转顺序和不透明度。有 RGB 时也可调用 `GaussianBlock.from_rgb`。高斯必须已在固定坐标系中。将其放入 `SpatialScene.gaussians` 或按块提交。

桌面默认由 Qt 选择 QRhi 后端。高斯计算按 16×16 物理像素分区，按深度排序后与不透明几何合成。用 `set_gaussian_policy` 设置区块记录上限、阈值和不透明度。记录数量由覆盖范围决定，靠近物体时可能大幅上升。溢出、无效数据和软件回退均需单独检查。

| 诊断入口 | 关注内容 |
| --- | --- |
| `diagnostics()` | 实际后端、设备代、DPR、失败原因、场景修订、拒收计数、队列和通道状态 |
| `["pages"]` | 目标、显示、驻留、缺页、失败、预算耗尽与淘汰 |
| `["gaussians"]` | `contribution_version` 标识异步回读的帧版本。`tile_histogram` 为 33 项，索引 0 表示空区块，索引 i 统计长度从 2ⁱ⁻¹ 到 2ⁱ−1 的区块。N 为源数量，R 为驻留量，V 为参与量，K 为屏幕区块相交记录数。另查最长列表、像素贡献和溢出 |
| `["last_submission"]` | 最近提交对应的会话、场景、相机、设备代、物理尺寸、采样与质量。未绘制的扫描时刻为空。冻结时保留最后可信的位姿时刻。可用时 `last_completed_gpu_ms` 来自[最近完成的 GPU 帧](https://doc.qt.io/qt-6/qrhicommandbuffer.html#lastCompletedGpuTime)，可能早于当前提交 |
| `frame_submitted` | Qt 完成提交的记录。要计算实显帧率和时效，还需与操作系统的显示事件唯一关联 |

隐藏时调用 `on_ui_deactivated()`，恢复时调用 `on_ui_activated()`，普通显隐事件也会自动处理。设备变化时可调用 `rebuild_surface()`。软件路径用于参考和能力不足时的回退。高斯场景只报告刷新率，保留图像正确性、覆盖、资源及交互验证。各平台实测进度见[验收记录](superpowers/plans/spatial-progress.md)。
