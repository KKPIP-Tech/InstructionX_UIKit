# InstructionX UIKit 分阶段开发路线图与验收门禁

## 1. 文档定位

本路线图依据 2026-12-03 规划包、当前仓库源码和 AGENTS.md 制定，目标是把现有 UIKit 逐步收敛为可独立复用的专业桌面 UI Framework。

规划任务默认处于“待评估”。路线图中的目标能力不能视为当前已实现能力。每完成一个小功能，必须先验证、再提交，随后将源码同步到 `uniform_test` 执行测试。

## 2. 产品边界

UIKit 的产品边界是纯组件库。UIKit 只提供组件、布局、模型适配接口、绘制能力和生命周期契约。组件不内置演示数据、示例业务判断、平台服务、工作流执行或用户业务状态。

Demo 程序负责页面编排、示例数据、示例文案、交互回调和业务流程。测试脚本负责测试数据和验收证据。任何新功能都必须先判断它属于可复用的组件能力，还是只属于 Demo 的示例行为。后者不得进入 `InstructionX_UIKit/`。

### 跨平台目标

UIKit 面向 Windows、Linux 和 macOS。Qt 平台插件负责窗口、输入和系统集成，UIKit 不把 Win32、X11、Wayland 或 Cocoa API 写进普通组件。Chart 和 Blueprint 的真实窗口继续使用 `QCanvasPainterWidget + QRhi`，由 Qt 根据平台和能力自动选择图形 API。UIKit、Demo 和工具都不得调用 `QQuickWindow.setGraphicsApi(OpenGL)`，也不得恢复旧的 OpenGL 预热或实验开关。显式 RHI 快照和软件回退必须保留相同的公开 QWidget API、数据语义和可接受的视觉结果。

每个发布候选都要按平台分别记录以下证据。平台插件可以启动，主题和字体回退可用，DPI 和多显示器几何正确，键盘、鼠标、触摸和剪贴板行为可用，Canvas、RHI 和软件回退没有黑帧或错位，隐藏、切页和销毁后没有资源增长。Windows 的 Direct3D 证据不能代替 Linux 或 macOS 的验收。某个平台没有可用硬件加速时，必须验证 Qt 软件回退仍能正常工作，并把性能结果单独标记。

### UIKit 负责

- Design Tokens、主题、字体、图标和密度。
- 基础组件、桌面布局、数据视图和交互基础设施。
- Chart Model、数据管线、采样、布局、绘制、交互和导出。
- Code、Diff、Markdown、JSON、Log 编辑能力。
- 通用 Graph / Blueprint 模型与画布编辑能力。
- Page、Panel、Menu、Toolbar、Command、PropertyEditor 和 Graph Node Visual 等 UI Contribution 契约。

### UIKit 不承载的平台职责

- 插件安装、签名、权限、启停和隔离。
- Data、Task、Event、Secret、LLM、MCP 等平台服务实现。
- Workflow Engine 的执行器、调度器、持久化和恢复。
- 企业用户、角色、审计、部署和升级治理。

InstructionX 通过公开 UI Contribution API 使用 UIKit。Graph 只提供编辑和状态呈现，工作流执行由平台层提供。

## 3. 当前基线

`uniform_style` 已合入本地 `dev`，`uniform_test` 已合入本地 `test` 与源码分支。原计划的实现、配套任务和验收结果见[路线图逐项对照](../reports/2026-12-18-roadmap-coverage.md)。下表汇总各模块现状。

[同窗合成和缩放复核](../reports/2026-12-19-canvas-composition.md)记录图表与普通控件共用窗口的开销及蓝图落点清理顺序。后续优化了静止节点命令复用和连线筛选，普通窗口四轮连续拖动最长间隔为 24.40～34.46 毫秒。早先的 206.28 毫秒停顿仍待定位。最近三轮 4K 每图平均每秒提交 52.97 帧新数据，真实呈现门槛仍未通过。

[蓝图大图按下与首次移动](../reports/2026-12-19-blueprint-first-move.md)记录了原始像素裁剪和选中反馈。普通窗口的千节点图三轮连续拖动最长间隔为 25.17～27.24 毫秒。主屏尺寸仍有超过 100 毫秒的样本，继续按未达标处理。

最近一轮[窗口、分数缩放与 4K 回归](../reports/2026-12-19-window-regression.md)核对了 Demo 图表切换、节点连续拖动、实时 SVG 和显式 RHI 的首帧。窗口功能检查有进展，真实 4K 同窗性能仍未通过。

| 方向 | 当前基础 | 路线状态 |
|---|---|---|
| Foundation | tokens、theme、icons、QSS、动画令牌、DensityManager | 主题、三档公共尺寸和宿主 QWidget 树密度切换已具备，平台触控矩阵仍待验收 |
| Components | 组件包公开导出 [66 个 QWidget 控件](../../USAGE.md#本轮新增界面类) | [17 个输入控件的状态对照与加载恢复](../reports/2026-12-19-component-states.md)覆盖两套主题、三档密度和四档离屏缩放。全组件与真实平台视觉矩阵仍待验收 |
| Layouts | 13 个响应式布局、WorkspaceView、DockManager、TabWorkspace、FloatingPanel、多窗口布局 | 已形成可组合 Workspace/Docking 骨架，复杂拖动和跨平台原生窗口证据仍待建设 |
| Visualization | ChartWidget、ChartOptionModel、采样、流式、Canvas/RHI、导出 | 功能分层、option schema v1、模型绑定和导出已完成。[28 张图与参数切换](../reports/2026-12-19-chart-gallery.md)和[数据交互复测](../reports/2026-12-19-chart-data.md)已通过。[同窗绘制与写入延迟](../reports/2026-12-19-chart-delivery.md)记录了合并和首次提交。[逐项更新间隔](../reports/2026-12-19-content-cadence.md)和[4K 与 16 图性能](../reports/2026-12-18-chart-window.md)未达标 |
| Editors | CodeEditor、JsonEditor、DiffEditor、MarkdownView、JSON/SQL/Log 语言支持、LogViewer | JSON/SQL/Log、JsonEditor 校验、LogViewer 有界增量视图、文本过滤、自动滚动控制、IME、诊断、补全、折叠、剪贴板和[20 万行分批载入与差异回滚复测](../reports/2026-12-19-editor-load.md)已具备。[流式回复与公式复测](../reports/2026-12-19-chat-stream.md)另记后台暂停、续写与演示页交互。Windows 分批对比三轮最长定时器间隔 68.17 毫秒，同步载入仍超过一秒，真实输入法、文件 IO 和长期稳定性仍待验证 |
| Graph | BlueprintGraph、Canvas、NodeRegistry、序列化、Undo/Redo、空间索引、Contribution | 模型分离、版本化、编辑操作和通用视觉扩展已具备。[普通、CNN 与千节点的拖动](../reports/2026-12-19-blueprint-window.md)能连续显示，[落点帧与属性面板](../reports/2026-12-19-blueprint-input.md)已分开处理。[同窗刷新和几何复用](../reports/2026-12-19-blueprint-delivery.md)后千节点普通窗口两轮提交间隔 P95 为 10.92 和 11.08 毫秒。[加载和恢复](../reports/2026-12-19-blueprint-loading.md)三轮短测通过。[流动虚线](../reports/2026-12-19-mixed-updates.md)百组像素一致，起拖和 4K 仍待验收 |
| Desktop | Demo 主窗口、页面栈、WorkspaceLayout、LayoutPersistence、DockManager、TabWorkspace、FloatingPanel、CommandRegistry、ShortcutManager、CommandPalette、BottomPanel、WorkspaceView、TaskPanel | 已形成可组合工作区骨架，Dock 基础拆分、拆分持久化、缺失面板占位、宿主迁移接口、面板区域／浮动控制、浮动面板屏幕边界、活动状态、自动隐藏、多窗口布局管理和 20 面板离屏基线已具备，TaskPanel 只展示宿主任务快照；真实鼠标拖动和跨平台原生窗口证据仍待建设 |
| Data Views | Table、Tree、List、Form、DataModel、DataGrid、DataFilterProxyModel、PropertyGrid、TreeTable、FilterPanel、DataInspector、列状态快照、冻结列、选区复制与粘贴、多条件过滤、批量行变更 | 已形成离屏和 Windows 真实窗口 10 万行短测，直接模型与复杂代理模型各完成五轮约 50–57 秒、每轮 1800 次双向滚动的长时诊断，正式长期呈现门禁仍待建设 |
| Interaction | FocusManager、DragDropManager、ClipboardManager、UndoRedoManager、ShortcutManager、组件键盘导航、剪贴板、编辑器与 Graph Undo/Redo | 统一焦点顺序、MIME 拖放、剪贴板、有限容量通用命令历史、快捷键冲突和组件级操作契约已具备，原生平台矩阵仍待建设 |
| Accessibility | `set_accessible`、`accessibility_state`、核心控件名称与状态 | [Qt 接口、Windows UI Automation 和合成触控](../reports/2026-12-18-input-accessibility.md)、[键盘路径](../reports/2026-12-19-keyboard.md)和[Linux Orca 中文逐格朗读](../reports/2026-12-20-orca.md)已有记录。仍需实体触摸和其他平台读屏验收 |
| Extension | Page、Panel、Navigation、Menu、ContextMenu、Toolbar、Command、PropertyEditor、Editor、GraphNodeVisual、Paint Contribution | 宿主无关的 Contribution API、owner 清理、Showcase 集成和独立 PySide6 宿主样例已具备 |

## 4. 分阶段路线

### Phase 0：基线、契约和文档收敛

目标是让后续开发拥有可信的基线。

交付内容：

- 固化组件、布局、动画、图表、编辑器和 Graph 的公开清单。
- 对齐 README、USAGE、Design、依赖版本和当前后端描述。
- 为每个目标模块记录已实现、部分具备、待建设状态。
- 固化 `uniform_style` 与 `uniform_test` 的同步流程。
- 建立功能、视觉、生命周期和性能证据目录。
- 确认 Kit 不包含 Demo 数据、业务逻辑和平台服务。

退出条件：

- 文档清单和源码清单一致。
- `check_spacing.py`、`audit_components.py`、`smoke_click.py` 通过。
- 当前已知 CommentView 两条 DEGENERATE 基线有明确记录。
- 公开 API、后端选择和性能限制均有准确说明。

### Phase A：Design System 与公共 API

目标是冻结后续模块依赖的视觉和行为契约。

交付内容：

- Token 语义层统一。
- Light、Dark、System 模式设计。
- Compact、Standard、Touch 密度方案。
- variant、size、density、loading、tooltip 和无障碍属性统一。
- 状态矩阵统一，包含 hover、pressed、focus、disabled、loading、error、selected 和 expanded。
- 公共参数命名、默认值、弃用周期和迁移说明统一。
- 主要组件亮暗主题和三档密度回归。

退出条件：

- 基础组件行为和视觉契约有脚本与截图证据。
- 主题切换不重启应用。
- QSS、自绘和动画均遵守 Token 来源。
- 文档、Demo 和 API 导出同步。

### Phase B：Desktop Workspace 与 Docking

目标是让 UIKit 能独立构建专业多面板桌面应用。

交付内容：

- Workspace Layout Model。
- DockManager、Splitter、TabWorkspace、FloatingPanel。
- DockManager 基础拆分与 Tab 分组 API，保留宿主提供面板内容。
- BottomPanel、Sidebar、CommandPalette、ShortcutManager。
- LayoutPersistence、缺失面板占位和布局迁移。
- 缺失面板占位支持恢复后由宿主注册真实面板自动替换。
- Dock 拆分关系可写入 `WorkspaceLayout.split_tree` 并在恢复时按 ID 重建。
- LayoutPersistence 支持调用方注册旧版本到当前版本的迁移函数，并返回失败诊断。
- FloatingPanel 恢复几何时按目标屏幕可用区域修正位置和尺寸。
- DockManager 提供宿主维护的活动面板状态及变化通知，布局保存／恢复保持该状态。
- 多窗口、多显示器和 DPI 变化处理。
- owner 级面板、命令、菜单和快捷键清理。

退出条件：

- 面板可拖动、停靠、分组、拆分和浮动。
- 布局可保存、恢复和迁移。
- 缺失面板不会破坏整个工作区。
- 20 个面板复杂布局通过性能和稳定性基准。

### Phase C：Data Views 与图表渲染

目标是建立专业数据视图和可测量的高密度渲染基础。

交付内容：

- 统一 DataModel 适配层。
- Model/View 虚拟化 DataGrid。
- TreeTable、PropertyGrid、FilterPanel、DataInspector。
- Chart Model 与 QWidget 分离。
- 版本化 Chart Option Schema。
- Data Pipeline、Sampling、Layout、Rendering、Interaction、Export 分层。
- 实时数据批量传递、帧合并、可见区域裁剪和资源边界。
- 专用 GPU 路径原型，必须保留软件回退。

退出条件：

- 10 万行 DataGrid 有滚动、内存和 CPU 报告。
- 图表模型可以脱离 QWidget 单元测试。
- 150 万点、500 万点、实时流和 16 图同屏有可复现报告。
- 4K、集成显卡和软件回退均有证据。
- GPU 路径包含真实 Buffer 和端到端帧时间证据。

### Phase D：Advanced Editors 与 Graph Framework

目标是让编辑器和节点图成为可独立复用的专业工具基础。

交付内容：

- 统一编辑器主题、字体、快捷键、焦点、查找和剪贴板。
- JSON、SQL、Log 编辑能力。
- 中文输入、诊断、补全、折叠和大文件优化。
- Graph Model 与 Canvas View 分离。
- Graph 节点、端口、边和序列化 Schema 版本化。
- Undo/Redo、对齐、吸附、分组、搜索和定位。
- 空间索引、可见裁剪和大图增量渲染。
- Graph Node Visual Contribution。

退出条件：

- 20 万行编辑器通过大文件基准。
- 中文输入、焦点、选区和光标行为通过测试。
- Graph 模型可脱离画布测试。
- 1000 节点、5000 连线通过性能基准。
- 序列化格式有版本和迁移策略。

### Phase E：UI Extension API

目标是建立宿主无关的 UI 贡献契约。

交付内容：

- Page、Panel、Navigation、Menu、ContextMenu、Toolbar、Command、PropertyEditor、Editor 和 GraphNodeVisual Contribution。
- 稳定 ID、版本、可见性、启用条件、工厂函数和销毁回调。
- owner 级注册、查询、冲突检测和幂等清理。
- 非 InstructionX PySide6 宿主集成示例。

退出条件：

- 宿主可以注册、显示、停用和清理各类 UI 贡献。
- 冲突、重复注册和清理失败可诊断。
- 插件卸载不会残留面板、命令、快捷键、回调或临时窗口。
- UIKit 不依赖宿主插件管理器。

### Phase F：稳定化、旗舰工作台与发布

目标是以完整端到端应用完成发布前验收。

交付内容：

- UIKit Showcase Workbench。
- 组件、Dock、DataGrid、Chart、Graph、Editor 的集成页面。
- Light、Dark、Compact、Standard、Touch 切换。
- 布局保存恢复、日志面板和任务面板。
- API 兼容性、视觉、交互、高 DPI、中文输入和长稳测试。
- Windows、Linux、macOS 的平台插件、输入、字体、DPI、图形后端和软件回退矩阵。
- CI 测试矩阵、依赖和许可证清单、弃用政策和变更记录。

退出条件：

- 旗舰工作台可独立运行，不依赖 InstructionX 业务服务。
- 所有公共 API 有文档、Demo 和测试。
- 关键资源生命周期和长时间运行无无界增长。
- 发布版本具有可复现的测试和性能报告。

## 5. 串行与并行关系

必须串行的依赖：

1. Token、主题和公共 API 先于组件、密度、Dock 和扩展接口。
2. Workspace Layout Model 先于 DockManager、布局恢复和多窗口。
3. DataModel 先于 DataGrid、PropertyGrid 和 DataInspector。
4. Chart Model 与 Renderer 边界先于 GPU Buffer、增量渲染和性能优化。
5. Graph Model 与序列化 Schema 先于 Undo/Redo、空间索引和宿主接入。
6. owner 注册与清理先于 UI Extension 和插件生态。

可以并行推进：

- Docking 原型与 DataGrid 原型。
- Chart Model 分离与编辑器大文件基准。
- Graph Undo/Redo 与无障碍接口设计。
- Extension API 草案与 Showcase Workbench 骨架。

无障碍、中文输入、高 DPI、资源释放和文档同步应贯穿所有阶段，不能只留到最终阶段补测。

## 6. 严格验收标准

### 功能与 API

- 公共类、参数、信号、序列化结构和错误行为有文档。
- 新 API 默认值保持兼容，破坏性变更有迁移说明。
- 空数据、非法数据、极值、重复调用、销毁和重新创建均有测试。
- Kit 内不出现 Demo 假数据、业务判断、平台权限或工作流执行逻辑。
- Demo 数据和业务只存在于 `demo/`，测试数据只存在于 `tests/`。

### 依赖与许可

- 只使用 Qt 的开源可再分发部分，不使用 Qt Commercial 或其他付费 Qt 模块。
- 不新增闭源、商业授权或需额外购买许可的第三方库。
- 新增依赖必须先核对开源许可证、再更新 `requirements.txt`、许可证清单和文档。
- 每次依赖变更都要在测试分支留下可复核的安装、导入和最小运行证据。

### 视觉与交互

- 亮暗主题均通过截图或像素证据验证。
- Compact、Standard、Touch 的控件高度、行高、内边距和点击区域一致。
- 高 DPI、多显示器、中文字体回退、中文输入法和键盘操作通过测试。
- 颜色来自 Token，自绘使用实时 `T()`。
- 不强制 OpenGL，不恢复旧 GL 预热或旧实验开关。

### 生命周期与资源

- 隐藏、最小化、切页、销毁和重新激活会停止或恢复对应定时器、动画、流和同步。
- QTimer、Signal、回调、RHI 纹理、缓存和临时文件均有所有权和容量边界。
- 重复启停、重复注册和重复清理不产生无界资源增长。

### 性能

逐场景复制[性能与交互验收报告模板](../reports/performance-report-template.md)，记录版本、命令、环境、每轮原始数据、资源、视觉证据与判定。

- 真实 3840×2160 复杂场景每轮至少 60 秒，至少 5 轮。
- 平均实际 FPS ≥ 60。
- P95 ≤ 16.67 ms。
- P99 ≤ 33.33 ms。
- 无应用自身 ≥ 100 ms 长任务。
- 窗口操作每类至少 30 秒，至少 5 轮。
- 必须记录硬件、驱动、DPR、刷新率、后端、数据规模、CPU、GPU、内存和原始帧数据。
- `benchmark()`、离屏绘制耗时、定时器频率和 `frameSubmitted` 不能单独替代真实呈现证据。

### 提交与分支

- `uniform_style` 只提交 UIKit、Demo、工具和文档源码。
- `uniform_test` 只提交测试和测试证据。
- 每个小功能独立验证并独立提交。
- 源码提交后先在 `uniform_test` 执行 `git merge --no-ff uniform_style`，再运行测试。
- 禁止创建或使用 worktree。
- `dev` 只接收小改动、维护和已确认修复。
- `test` 作为测试来源分支保持独立。
- 不自动合并 `dev`、`main`，不推送、不发布。

## 7. 发布判定

只有以下条件全部满足，才可把 UIKit 版本标为发布候选：

- Phase A 至 Phase F 的退出条件全部通过。
- 所有必要功能、视觉、生命周期和性能门禁通过。
- 失败项、未验证项和阻塞项为零。
- 最终 `uniform_style` 提交点已同步至 `uniform_test`。
- 测试、截图、性能原始数据、文档和许可证清单齐全。
- 旗舰工作台在无 InstructionX 业务服务条件下独立运行。

跨平台发布还必须满足 Windows、Linux 和 macOS 的平台矩阵证据齐全。单一平台的真实窗口结果只能作为该平台结果。

在任何一个硬门禁未完成时，版本只能标记为开发中、预览或未验证。

## 8. 零新增预算上线 Goal

本路线图的上线目标是在不购买商业软件、商业 Qt 授权或付费服务的前提下，交付一个可以独立运行的 UIKit Showcase Workbench。目标依赖范围只允许使用现有批准的 Python 包和 Qt for Python 的开源可再分发部分，不新增闭源或商业依赖，不把性能问题转化为购买授权的前置条件。

Goal 完成需要同时满足以下条件。

- `uniform_style` 含有完整的 UIKit、Demo、工具和文档实现，`uniform_test` 已通过无快进合并同步同一源码提交点。
- Demo 的所有数据、示例文案和业务回调仍位于 `demo/`，Kit 边界审计没有反向依赖。
- Phase A 至 Phase F 的功能、视觉、交互、生命周期和文档退出条件全部通过。
- 真实 3840×2160 复杂场景完成至少 5 轮、每轮至少 60 秒的呈现验收，平均 FPS、P95、P99、长任务和资源边界全部达到第 6 节标准。
- 失败项、未验证项和阻塞项均有关闭证据，所有结果可以在无需付费工具的环境中复现。

在 Goal 的任一条件未满足前，项目状态必须保持为开发中、预览或未验证。局部离屏基准、定时器频率和帧提交信号不能单独作为上线依据。
