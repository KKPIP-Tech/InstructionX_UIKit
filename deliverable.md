# SpatialView 空间视图（EXP）

本次新增一个公开的 `QWidget` 组件。使用时从 `InstructionX_UIKit.components` 导入 `SpatialView`。场景、相机、传感器、回放、分块和高斯数据类型从 `InstructionX_UIKit.spatial` 导入。无参实例为只读空视口。

| 阅读目的 | 入口 |
|---|---|
| 在应用中接入 | [中文手册](docs/SpatialView.md) · [English guide](docs/SpatialView.en.md) |
| 查看交互与用法 | 在仓库根目录运行 `uv run --locked main.py`，进入「高级组件 → 图形与节点 → SpatialView 空间视图（EXP）」 |
| 在本地复现点云、机器人与展墙 | [下载与存放指南](docs/DEMO-DATA.md#spatial) · [English](docs/DEMO-DATA.en.md#spatial) · [225 件展墙](docs/DEMO-DATA.md#gallery) |
| 查看样本许可与引用 | [第三方说明](THIRD-PARTY.md#spatial-demo) |
| 核对功能与提交 | [交付计划](docs/superpowers/plans/2026-12-26-spatial-view.md) · [分阶段记录](docs/superpowers/plans/spatial-progress.md) |
| 核对环境、脚本、失败轮次和未覆盖平台 | [交付核验报告](docs/superpowers/reports/2026-12-26-spatial-delivery.md) |

## 接入边界

- 组件只接收宿主传来的不可变几何、变换、状态、文案与授权。现场网关、设备控制、文件解析、时间基准和操作校验由宿主实现。高斯外观不能代替测量几何。
- Demo 的数据源与回放逻辑位于 `demo/pages/spatial_*.py`。下载文件及缓存留在忽略目录 `data/spatial/`，仓库和组件分发包均不附带数据。
- `uniform_style` 保存源码、Demo、手册与着色器。测试脚本在 `uniform_test`。测试默认不联网，目录为空时使用本地构造的最小输入，真实数据存在时补做读取和绘制验证。

## 共享层改动

- 沿用 `theme.py` 和 `tokens.py` 的现有颜色、字号、密度和布局令牌，两处均无需新增或修改。中英文默认消息集中在 `InstructionX_UIKit/_messages.py`。宿主可覆盖视口提示和无障碍说明。
- `ReplayTimeline` 复用原有局部刷新机制，普通游标变化只刷新受影响的游标和时钟。时间范围、轨道、缺口、标记、预览状态或主题变化时重绘必要内容。
- `tools/build_line_shaders.py` 增加空间着色器编译入口，源文件和离线资源成对保留。平台图形 API 由 Qt 选择。未更换 PySide6 6.12.0，未增加第三方依赖。
- 目录、检索、示例、接口参考和双语简介同步收录第 197 个 QWidget。实验标记保留，未签收的平台及性能条件见核验报告。
