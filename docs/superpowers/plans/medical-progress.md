# 医疗系列开发与验收记录

范围见[开发计划](2026-12-25-medical.md)。交付的公共入口为 `InstructionX_UIKit.medical`，数据、权限与流程由调用方提供。以下是实现跟踪。通过的局部测试只覆盖所列行为。功能先行，集中性能优化留至全量功能完成后。

## 基线

- 正式开发前 `uniform_style@da8b027f2b055176f59235bcf43259f51ee2dd88`、`uniform_test@429ce203733bf22efefae08684e88c92b83d1777`，两个工作区检查均干净。没有覆盖用户改动。交接参考版本之后的现有变更含仪表、主题、Demo 与 CI 锁定。沿用现有设备生命周期、手册目录及 qsb 构建路径。
- 交接包 v1.1 的 198 项摘要、52 个 Python 用例、23 个样本、10 组时序场景、11 个 Node.js 原型检查通过。本机未安装 VTK。原件及私有证据分别留在本地 `private_docs/medical-v1.1/`、`private_docs/medical-evidence/`，均不分发。
- Python 3.14，PySide6 / Qt 6.11.1 与锁文件一致。Windows 实窗 150% 缩放验证此前通用图表预览。该预览不计为 W02。医疗 UI、4K、实时和独立回读须另行验收。

## 工作包

| ID | 已实现路径和复核入口 | 未验证事项 |
| --- | --- | --- |
| T00 | 先在测试侧复现缺少医疗模块，再用 `tests/test_medical_source.py` 对照私有发布权、拒收释放、重复关闭和无应用导入 | 视口集成时复测销毁与异步交付 |
| T01 | 只读缓冲与信号、时钟、影像体、网格、显示字段、事件和锚点。运行 `test_medical_signal_model.py`、`test_medical_documents.py` | 数据导入与视口集成时逐格式复测 |
| T02 | 授权字节、分片、可撤销会话、版本协商、独立写出和视图工厂。运行 `test_medical_input.py`、`test_medical_extensions.py` | 厂商 SDK 隔离与真实授权由 T26 复核 |
| T03 | QWidget 与直接 Canvas 共用几何，软件参考、设备丢失回退和重建。`test_medical_surface.py` 在 Windows D3D11、DPR 1.5 实窗与离屏比较亮暗线条像素 | 真实驱动故障、跨屏重建、其他平台及 4K 待测 |
| T03 | `test_medical_device.py` 在实窗 D3D11 比较有符号 12 位、无符号 16 位、斜率与截距、反相、三维薄层和三角形。切面走 R16，调窗和改矩阵保留已上传资源 | 只验证小型输入和分块边界，512³、超限体、200 万面、压力与峰值显存待后续阶段 |
| T04 | `tools/medical_trace.py` 匿名提交、精确键匹配和同轮帧、逐块、事件与异常导出。`test_medical_trace.py` 拒绝错源、无时钟、合成和低质量。交接工具配对 5 项、事件 6 项自检通过 | 外部真实屏幕内容标记、空载对照、完整五轮与硬件资源还未采集 |
| T05 | F19.01 的显式列、十进制、时基、缺测码与断段。`test_medical_table.py` 和私有缺口输入核得单路缺 40 点 | 跨格式等价待 JSON、XML 及 X06 |
| T05 | `test_medical_ring.py` 按通道时基定位源点、保留质量断点，按物理列核对有序峰谷、环形覆盖、迟到拒收和冻结不变 | 渲染同步与异常状态待视口复核 |
