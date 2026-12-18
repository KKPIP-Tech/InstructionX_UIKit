# UIKit 路线图验收状态（2026-12-18）

本记录汇总 `uniform_style` 与已同步的 `uniform_test` 当前证据。它用于标记开发阶段和未完成门禁，不替代真实窗口的最终验收。公开使用说明已移除对未随发行仓库提供的私有 SPEC 文件引用，图表、蓝图和编辑器契约以公开文档与源码 API 为准。

当前功能源码候选包含非 QWidget 绘制贡献、上下文菜单贡献及其生命周期修正，源码已经通过 `git merge --no-ff` 同步到 `uniform_test`，两个分支本轮均只保留本地提交，未执行 remote push。验收报告随源码分支维护。当前测试分支另有跨平台后端策略、调度作用域、资源采样、非 Windows 窗口激活、真实 RHI 探针、选中指示条令牌、控件高度令牌、窗口缩放判定、非 QWidget 绘制贡献、Showcase Workbench、Dock 自动隐藏、多窗口布局、LogViewer、JsonEditor、MarkdownEditor、DataGrid 文本导出和 TaskPanel 回归提交。跨平台后端策略测试覆盖 Windows、Linux 和 macOS 的 Qt 自动选择集合，纹理资源探针、真实 RHI 探针与 Canvas 性能脚本不再把 Direct3D 11 作为跨平台唯一通过条件。Tabs、NavMenu、Anchor、Pagination 的选中指示条已经统一读取 `layout.indicator.w`，Pagination、ProgressBar、Spinner 与输入控件共用 `layout.control.h.sm/md/lg`。Demo 已新增可独立启动的 Showcase Workbench，组合 WorkspaceView、DockManager、DataGrid、PropertyGrid、双图表、BlueprintCanvas、CodeEditor、DiffEditor、LogViewer 和 TaskPanel，并提供亮暗／系统主题与 Compact、Standard、Touch 密度切换，所有示例数据、任务状态和业务状态仍由 Demo 提供。统一测试墙、跨平台 CI 矩阵、变更记录和公共 API 弃用政策已经补齐，测试编排具备单脚本超时和机器可读 JSON 摘要。原先的粗略估计已由[按初始 126 个编号核对的进度与新增组件清单](2026-12-18-roadmap-coverage.md)取代。蓝图节点拖动单列[修复与复测记录](2026-12-18-blueprint-drag.md)。真实 4K 性能、原生窗口交互和长期资源证据尚未通过，项目保持开发中。

## 本轮已完成

- 代码编辑器增加 SQL 语言注册、`.sql` 扩展名识别和常用 SQL 语法高亮。
- 代码编辑器增加 Log 语言注册、`.log` 扩展名识别和时间戳、日志级别、键值字段、URL、字符串及注释高亮。
- SQL 与 Log 均由宿主通过 `set_language()` 或 `language_for_file()` 选择，Kit 不执行 SQL，也不读取或生成业务日志。
- SQL、Log 源码、测试和文档均按小功能独立提交。源码已在 `uniform_style`，测试已在合并源码后的 `uniform_test`，两个分支均只保留本地提交，未执行 remote push。
- BlueprintGraph 增加模型级撤销 / 重做，覆盖节点、连线、单连接替换、清空和序列化加载后的历史清理。节点与边对象身份在撤销 / 重做中保留。
- BlueprintGraph 序列化增加 `schema_version`，兼容没有版本号的旧图，并对未来版本给出明确错误。
- BlueprintCanvas 增加固定网格 `SpatialIndex`，框选与连线磁吸先做矩形粗筛，节点增删、拖动、尺寸变化和视图恢复会维护索引。
- BlueprintGraph 与 BlueprintCanvas 增加节点搜索与定位，按节点 ID、类型名或标题检索，定位时可居中并选中节点；业务属性筛选仍由宿主处理。
- BlueprintCanvas 增加 `left`、`right`、`top`、`bottom`、`hcenter`、`vcenter` 六向几何对齐，支持当前选中或显式节点列表，复用位置历史并同步空间索引。
- BlueprintCanvas 增加显式网格吸附，支持网格尺寸、场景原点、当前选中或显式节点列表，复用位置历史并同步空间索引；拖动默认行为保持不变。
- BlueprintGraph 增加 `BlueprintGroup` 分组模型，支持稳定成员顺序、单节点单组约束、创建与解组撤销、节点删除恢复和 Schema v2 序列化。
- BlueprintCanvas 增加 `group_nodes`、`ungroup_nodes` 和 `group_bounds` 代理，支持当前选择、显式分组 ID 与同组选择约束。
- BlueprintCanvas 默认 Canvas 和显式 RHI 快照路径增加组框背景、边框和标题绘制，组框随节点几何和主题更新。
- BlueprintCanvas 增加 `move_group` 显式平移代理和组框标题交互拖动，按一条位置历史移动整组节点并同步空间索引。
- Blueprint 增加 `GraphNodeVisualContribution` 与 `GraphNodeVisualRegistry`，提供稳定视觉 ID、节点类型、版本、图标、工厂、可见性／启用条件、显式销毁回调和 owner 级幂等清理。
- `NodeSpec.visual_id`、`BlueprintCanvas.visual_registry` 和 `NodeWidget` 工厂接入已经完成。QWidget 软件路径、直接 Canvas 上方的原生节点体和显式 RHI 快照均能消费同一视觉工厂，异常、不可见和非法返回会回退 properties 展示，关闭画布会释放视觉对象。
- Demo 蓝图页由 Demo 自己创建 `GraphNodeVisualRegistry`、视觉 QWidget、示例文案和销毁回调，CNN 节点展示已加入页面与回归。UIKit 没有加入 Demo 数据或业务逻辑。
- Demo 增加桌面 UI Contribution 页面，页面、导航、命令、菜单、工具栏和 Dock 均由 demo/pages/desktop_contributions.py 创建，宿主上下文与示例业务逻辑没有进入 Kit。视觉兼容回归覆盖 162 个亮暗页面状态并通过最终 RGBA 零差异。
- Demo 增加 `demo.standalone_host` 独立 PySide6 宿主示例。它从公开 Contribution API 创建自己的 QMainWindow、页面、Dock、命令、菜单和工具栏，并由桌面 Contribution 页面提供打开入口；测试覆盖挂载状态和宿主命令上下文，示例不依赖 InstructionX 主窗口或业务服务。
- Desktop 扩展增加 `PropertyEditorContribution` 与 `EditorContribution` 契约、注册表和宿主。属性编辑器挂载到 `DockManager`，编辑器挂载到 `TabWorkspace`，支持稳定 ID、版本、类型元数据、语言元数据、可见性／启用条件、工厂、显式销毁回调和 owner 级幂等清理。Demo 工作台已展示两类贡献，所有示例文本、上下文和宿主逻辑仍由 Demo 提供。
- Desktop 扩展增加 `ContextMenuRequest`、`ContextMenuContribution`、`ContextMenuContributionRegistry` 和 `ContextMenuContributionHost`。宿主可以把自己的 `QMenu` 工厂挂载到任意 `QWidget`，UIKit 负责 Qt 上下文菜单事件转换、局部／全局坐标传递、可见性和启用状态同步、原有 `contextMenuPolicy` 恢复以及菜单生命周期清理。宿主 QWidget 外部销毁时，绑定通过弱引用和 `destroyed` 信号立即解除。菜单动作、快捷键、上下文数据和业务回调仍由宿主提供。Demo 桌面扩展页和独立 PySide6 宿主均已接入示例，测试覆盖请求快照、事件转换、条件显示、注销、owner 清理和外部 QWidget 销毁。
- `DockManager.restore_layout()` 的浮动面板恢复现在会根据 Qt 当前屏幕的可用区域限制位置和尺寸，布局来自已断开的显示器时仍能保留面板而不把窗口恢复到屏幕外。测试覆盖超大尺寸和负坐标的布局快照，未引入平台专用窗口 API；`FloatingPanel.restore_geometry()` 继续遵循相同边界契约。
- `DockManager` 现在提供活动面板标记，`save_layout()` 会写入 `WorkspaceLayout.active_panel`，`restore_layout()` 会在面板可用时恢复，移除活动面板或显式传入 `None` 会清理状态。`active_panel_changed` 只在状态实际变化时通知宿主，重复设置同一 ID 不会重复发射，测试覆盖未知 ID、保存恢复、面板移除后的清理和信号顺序，活动状态仍由宿主通过 API 提供。
- `DockManager` 增加跨平台自动隐藏面板。`AutoHideDockWidget` 保留原生 `QDockWidget` 停靠、浮动和键盘行为，只收起调用方提供的内容，支持悬停展开、显式收起、固定和状态通知。`PanelPlacement` 与布局快照保存 `auto_hide` 状态，恢复时按面板 ID 重建，测试覆盖未知面板安全返回、展开／收起信号和布局往返。
- `DockManager` 增加 `set_panel_area()` 与 `panel_area()`，宿主可以通过统一 Qt API 在 left/right/top/bottom 区域间移动面板或切换浮动，并对浮动几何执行屏幕边界修正。测试覆盖停靠、浮动、恢复和非法输入；真实鼠标拖动仍由平台窗口验收负责。
- 新增 `WorkspaceWindowLayout`、`WindowPlacement` 和 `WorkspaceWindowManager`。窗口布局独立保存窗口 ID、工作区 ID、屏幕名称、几何和可见状态，恢复时使用 Qt 屏幕集合并限制到可用区域，找不到原屏幕时回退当前屏幕。管理器只接受宿主提供的顶层 QWidget，不写入平台专用窗口 API，测试覆盖快照往返、缺失窗口诊断、顶层窗口约束和多屏边界修正。
- 新增 `LogViewer` 纯组件。宿主通过 `append_line()`、`append_lines()` 或 `set_lines()` 提供文本，组件只负责只读展示、有界保留、清空和增量信号，不读取文件或生成日志。测试覆盖批量追加、超限裁剪、行数查询、上限缩减和非法输入。
- `LogViewer` 增加大小写不敏感的文本过滤和可由宿主控制的自动滚动开关。过滤只改变文档块可见性，不改写宿主传入的日志内容；测试覆盖过滤恢复和开关状态。
- 新增 `TaskItem` 与 `TaskPanel` 纯组件。组件只维护宿主传入的有界任务快照，支持状态、进度、详情、更新、删除和信号，不启动任务、不调度服务。Showcase Workbench 的任务样例、状态更新和任务文案全部由 Demo 提供。`CommandRegistry.set_enabled()` 现在通过 `changed(command_id)` 通知快捷键管理器和命令面板，禁用命令不会保留快捷键绑定，重新启用会自动恢复。
- `DataColumn` 增加可选的宿主校验回调。编辑提交前执行列级校验，返回 `False` 或错误文本时拒绝写入，回调异常按 Qt 模型调用方错误继续抛出；Kit 不生成业务校验规则。测试覆盖通过、拒绝和非法校验器输入。
- Design System 增加 `DensitySpec`、`DENSITY_PROFILES` 和 `DensityManager`。`compact`、`standard`、`touch` 分别映射到 `sm`、`md`、`lg`，Touch 档把可交互组件的最小点击区域提升到 44px，并同步 `QAbstractItemView` 行高。管理器只作用于宿主提供的 QWidget 树，不读取业务数据。测试覆盖三档切换、信号、数据视图行高和非法输入。
- 新增 `JsonEditor` 纯组件。它复用 `CodeEditor` 的 JSON 高亮和编辑能力，提供 JSON 值格式化、文本校验、解析、只读切换和校验信号，非法文本会保留供宿主继续编辑，不读取文件或承载业务对象。
- Desktop 交互基础设施增加 `FocusManager`、`DragDropManager` 和 `ClipboardManager`。前者统一维护宿主提供的 QWidget 焦点顺序并支持前后导航，拖放管理器只接收注册 MIME 类型的原始字节，剪贴板管理器只读写文本和 MIME 原始字节，三者均不解析业务对象。测试覆盖顺序导航、禁用项跳过、载荷拒绝、文本／MIME 往返、重复注册和生命周期。
- Desktop 交互基础设施增加 `UndoRedoCommand` 与 `UndoRedoManager`。命令栈只保存宿主提供的撤销／重做回调，支持执行后登记、已执行命令登记、有限容量、分支历史清理、异常保持历史和状态信号，不持有或解析业务数据。测试覆盖执行、撤销、重做、容量裁剪、失败回调和非法参数。
- 发布工程增加 `tools/run_test_wall.py` 和 Windows、Ubuntu、macOS CI 矩阵。测试墙按脚本隔离运行，默认单脚本 300 秒超时，超时退出码为 124，`--json` 输出保持纯 JSON，子测试日志转发到标准错误。新增 `CHANGELOG.md` 和 `docs/DEPRECATION.md`，规定 alpha 阶段的弃用周期、迁移说明和兼容性回归。
- 所有 Contribution 宿主均监听注册表注销信号。直接调用 `unregister()` 或 `clear_owner()` 会同步卸载已挂载实例并执行仍可用的显式销毁回调，避免宿主工作区残留页面、Dock、命令、导航、菜单、工具栏、属性编辑器或编辑器。
- Map 系列移除 Kit 内置的 `DEMO_MAP` 示意数据，区域多边形现在必须由调用方经 `geo.regions` 传入，图表 Demo 的区域和销量数据均由 `demo/pages/charts.py` 提供。
- `NodeRegistry` 增加精确 `clear_owner()`，支持插件卸载时批量移除节点类型，拒绝清理全局命名空间并保持既有单类型注销回退语义。
- CodeEditor 增加 20 万行文本 3 轮重复载入、滚动、替换和销毁重建基线。测试分支复跑总墙钟 8.287255 秒，Python 分配峰值 24.81 MiB，3/3 轮 Qt 编辑器对象失效且 QWidget 数量增量为 0。
- 图表 QWidget 离屏诊断基线覆盖 1 万、10 万和 100 万点，当前 Windows 软件回退路径的 100 万点连续 5 帧绘制为 10.419–12.763 ms，坐标跨度覆盖完整绘图区。该脚本明确标记为离屏诊断，不替代真实窗口 frameSwapped、4K 或跨平台呈现门禁。
- Chart option 增加公开 `CHART_OPTION_SCHEMA_VERSION = 1` 和独立于 QWidget 的 `ChartOptionModel`。模型支持快照所有权、递归对象合并、列表整体替换、变更通知和原子版本校验，`ChartWidget.set_option_model()` 提供模型与渲染控件的双向同步，原有 `set_option()` 与 `update_option()` 继续兼容缺省版本。测试在无 QWidget 的 QCoreApplication 环境及绑定控件路径覆盖模型和渲染器两条路径。
- BlueprintCanvas 增加 1000 节点／5000 连线 offscreen 抓帧基线。测试分支复跑直接 Canvas 平均 103.901567ms/帧，显式 RHI 快照平均 185.578167ms/帧，当前仅作为瓶颈证据，未通过 60 FPS 门禁。
- BlueprintCanvas 增加有边距的可见场景裁剪。视口外节点 QWidget、节点场景命令、组框、选中发光和连线命令均跳过绘制，视口调整后会刷新节点可见性。裁剪后同一测试分支复跑直接 Canvas 平均 97.940967ms/帧，显式 RHI 快照平均 172.799533ms/帧，仍未通过 60 FPS 门禁。
- BlueprintGraph 增加递增 `revision`，Blueprint 场景缓存键不再重复序列化整张图。连线增加固定容量空间索引，场景裁剪、命中检测和局部绘制只查询可见候选，同样式连线在连续批次内合并为单条 Canvas 路径。当前候选 `uniform_style@09b34ae` 在 1000 节点／5000 连线、1920×1080 离屏条件下，5 次场景构建平均 30.309160ms，静态命令 7 条、节点组件命令 1512 条；预热后直接 Canvas 5 帧平均 81.072780ms，显式快照 5 次平均 169.148940ms。这些数据仍远高于 16.67ms 帧预算，只能作为局部优化证据，不能替代真实窗口 4K 验收。
- Desktop 扩展增加 `PageContribution`、`PageContributionRegistry`、`PageContributionHost`，以及对应的 `PanelContribution`、`PanelContributionRegistry`、`PanelContributionHost`、`CommandContribution`、`CommandContributionRegistry`、`CommandContributionHost`、`NavigationContribution`、`NavigationContributionRegistry`、`NavigationContributionHost`、`MenuContribution`、`MenuContributionRegistry`、`MenuContributionHost`、`ToolbarContribution`、`ToolbarContributionRegistry`、`ToolbarContributionHost`。页面和面板贡献支持稳定 ID、版本、owner、图标、可见性／启用条件、QWidget 工厂、显式销毁回调、冲突诊断和 owner 级幂等清理。命令贡献支持稳定 ID、版本、owner、分类、快捷键、可见性／启用条件、宿主执行回调和 owner 级幂等清理。导航贡献支持稳定 ID、版本、owner、分组、图标、可见性／启用条件、宿主激活回调和 owner 级幂等清理。菜单贡献支持稳定 ID、版本、owner、图标、QMenu 工厂、可见性／启用条件、显式销毁回调和 owner 级幂等清理。工具栏贡献支持稳定 ID、版本、owner、工具栏区域、QToolBar 工厂、可见性／启用条件、显式销毁回调和 owner 级幂等清理。工作区宿主可以挂载、刷新、卸载和按 owner 清理页面或 Dock 面板，命令宿主可以挂载、刷新、卸载和执行命令，导航宿主可以挂载、刷新、卸载和响应选中事件，菜单宿主可以挂载、刷新、卸载和释放 QMenu，工具栏宿主可以挂载、刷新、卸载和释放 QToolBar，并在工作区直接移除标签、Dock 或导航项时释放适配状态。页面、面板、命令、导航、菜单和工具栏上下文、实例、导航和业务数据仍由宿主提供，Kit 不包含 Demo 数据。

## 当前自动化证据

- 当前测试分支包含 158 个独立测试脚本。最新命令状态同步、MarkdownEditor／Demo 入口、DataGrid 文本导出、PropertyGrid 多类型编辑器、蓝图大图 Demo、图表 16 图同屏入口、大数据点数采样回归和上下文菜单贡献回归已通过。上下文菜单专项脚本覆盖请求快照、Qt 事件转换、菜单创建、条件显示、注销同步、owner 清理、原有 `contextMenuPolicy` 恢复和外部 QWidget 销毁。Showcase Workbench 断言已覆盖任务 Dock、PropertyGrid 多类型编辑器、双图表、DiffEditor、主题和三档密度切换，独立入口回归覆盖无主窗口、无业务服务的创建、显示和关闭生命周期。ThemeManager 的 system 模式、TokenState 实效模式和 Qt 色彩方案监听均有核心回归。统一测试墙入口能够输出纯 JSON 摘要，并对卡住的 Qt 脚本返回 124。视觉兼容回归独立运行覆盖 164 个亮暗页面状态，约 122–137 秒完成并通过，因此 CI 和本地测试墙的单脚本超时统一为 300 秒。Windows 子进程输出固定按 UTF-8 解码并替换异常字节，避免系统代码页导致测试墙自身线程出现 `UnicodeDecodeError`。本轮按仓库规定显式设置 `QT_QPA_PLATFORM=offscreen`、`QT_QPA_FONTDIR=C:\Windows\Fonts` 后的 `temp/final_test_wall_after_multi_summary_offscreen_20261218.json` 为 158/158 通过。测试墙内部的 `test_slow.py` 仍按设计触发 124 并由外层测试验证超时处理。桌面继承环境下曾出现图表像素和窗口路径失败，按规定环境单独复跑均通过，因此仍保留绘制测试的节拍风险记录，不能因此放宽像素断言。
- `check_spacing.py` 通过。当前测试分支扫描 401 个 Python 文件。
- Kit 边界审计通过。183 个 Kit Python 文件没有导入 Demo、tests 或 main。
- 开源依赖审计通过。5 个直接依赖均属于项目批准范围。
- Demo 烟测通过。82 个页面完成导航、搜索、亮暗主题切换和主窗口渲染，既有 2160x1350 主窗口基线和本轮 `tools/smoke_click.py` 的 1440x900 主窗口烟测均通过。
- Canvas 真实窗口 3840×2160 逻辑尺寸五轮、每轮 60 秒诊断已完成，五轮几何、裁剪、颜色、模型同步、隐藏暂停和恢复均通过，但呈现门禁全部失败。两路平均 FPS 约 38.19–42.04，最坏 P95 约 30.71 ms，最坏 P99 约 33.49 ms，单次帧间隔最大约 318.51 ms；应用绘制最大约 4.49 ms，同步最大约 4.55 ms。原始报告保存在本机 `temp/performance/canvas_stream_4k_5x60/`，这是功能和瓶颈证据，不能视为最终物理 4K 发布通过。
- `run_datagrid_window.py` 已加入测试分支，覆盖 10 万行、5 列、双向滚动、视口抓帧、资源采样和 QWidget 数量，并提供 `QSortFilterProxyModel` 复杂代理模型路径。当前离屏 80 步直接模型诊断平均滚动处理约 17.405 ms，P95 约 19.465 ms；代理模型 40 步诊断平均约 25.075 ms，P95 约 33.529 ms，前后 QWidget 数量均保持不变。Windows 真实窗口直接模型 10 万行短测创建了 2235x1347 客户区，20 个双向滚动采样平均约 45.428 ms，P95 约 57.765 ms；代理模型窗口短测也能完成 10 万行双向滚动。进一步进行 20 个双向往返、1200 个采样、约 34.03 秒的真实窗口短测，前后 QWidget 数量仍为 40，工作集没有增长，句柄只增加 1 个，P95 约 33.993 ms。该脚本仍标记为诊断基线，真实窗口长期滚动与正式呈现门禁尚未通过。
- DataGrid 又完成直接模型和 `QSortFilterProxyModel` 代理模型各五轮的真实窗口长时诊断，每轮 30 个往返、每往返 60 个位置，共 1800 次采样，客户区为 2235x1347，10 万行、5 列和首尾滚动位置均有效。直接模型五轮平均处理耗时均值约 28.174 ms，最坏 P95 为 37.160 ms，最坏 P99 为 44.015 ms，最坏单次采样为 58.950 ms；代理模型对应均值约 31.228 ms，最坏 P95 为 41.379 ms，最坏 P99 为 49.562 ms，最坏单次采样为 71.337 ms。两种路径每轮 QWidget 数量均为 40→40，测试脚本返回码全部为 0，结果来源为 `uniform_style@dafbda5`、`uniform_test@f31c524`，原始 JSON 保存在本机 `temp/performance/datagrid_5x_long_direct/` 和 `temp/performance/datagrid_5x_long_proxy/`。这些是滚动与资源诊断，未包含正式 4K 呈现帧率门禁，不能替代跨平台长期验收。
- 组件审计报告覆盖 62 个实际控件，offscreen 与 minimal 平台插件均可运行。当前复跑发现 2 条既有 CommentView/QLabel DEGENERATE 基线（7x17、6x15），与历史基线一致；LogViewer、DensityManager 和 TaskPanel 均未引入新的退化项，TaskPanel 单模块审计为 0 条问题。该审计保持为开发证据，不能把既有基线写成零退化。
- 20 万行 CodeEditor 离屏基线通过。载入墙钟 1.188877 秒，首帧事件 0.075078 秒，滚动每步 0.088785 毫秒，Python 分配峰值 19.863 MiB。
- 1000 节点／5000 连线 BlueprintGraph 模型基线通过。连线构建墙钟 0.394660 秒，序列化墙钟 0.072084 秒，Python 分配峰值 9.793 MiB。
- 当前候选的 Direct3D11 Canvas 双图实时短测通过几何、裁剪、颜色和模型同步检查，两个视口平均约 62.4 FPS，P95 分别为 18.021 ms 和 18.508 ms，P99 分别为 30.824 ms 和 31.223 ms。该短测仍因 P95 超过 16.67 ms 而失败，也不替代 3840×2160、5×60 秒正式门禁。显式 RHI 快照路径的复杂场景耗时更高，应继续作为能力不足时的回退路径使用。
- Canvas Item 系列特性回归覆盖 smooth、step、area、dash、dot、symbols、polar、singleAxis、空采样和非单调数据等 12 个场景，几何、裁剪、颜色、模型同步、重复帧、隐藏暂停和恢复最新数据均通过。最新 Direct3D11 流式短测两图平均约 118.9 FPS，P95 为 9.487 ms 和 9.274 ms，应用绘制 P95 为 0.922 ms 和 0.971 ms，同步 P95 为 1.990 ms 和 1.572 ms，短测通过但仍不替代正式 4K 门禁。测试适配器的旧 `_item` 引用已在 `uniform_test` 单独修复，两个分支均未执行 remote push，未改动 UIKit 运行时代码。
- Canvas Item 可配置时长脚本已完成 30 秒离屏稳定性复跑，两图各 3328 帧，平均约 110.9 FPS，P95 为 11.540 ms 和 11.487 ms，P99 为 14.519 ms 和 14.814 ms；应用绘制 P95 为 1.035 ms 和 1.013 ms，同步 P95 为 2.228 ms 和 1.942 ms。存在约 197 ms 的单次帧间隔离群值，但没有对应的应用绘制或同步长任务，功能、隐藏暂停和恢复均通过。该结果仍属于离屏长时诊断，不能替代真实窗口 5×60 秒门禁。
- Canvas Item 已进一步完成五轮、每轮 60 秒的离屏稳定性复跑。两路视口每轮均通过几何、裁剪、颜色、模型同步、空数据、隐藏暂停和最新数据恢复检查，单路累计 30,841 帧，五轮平均 FPS 为 102.808，单轮平均 FPS 范围为 98.890–105.745，所有轮次的最坏 P95 为 12.548 ms，最坏 P99 为 14.895 ms，最坏帧间隔为 254.376 ms。应用绘制和同步采样分别为 120 次／轮，所有轮次绘制最大值不超过 2.168 ms，同步最大值不超过 3.588 ms。原始 JSON 保存在本机 `temp/performance/canvas_item_5x60/`，来源为 `uniform_style@7dca509`、测试为 `uniform_test@39d575e`。这仍是 Windows Direct3D11 下的离屏诊断，不能替代真实 3840×2160 窗口、PresentMon 和跨平台门禁；约 254 ms 的帧间隔离群值也不能被解释为应用绘制长任务。
- `uniform_test@83cfc05` 新增 `tests/perf/run_large_chart_baseline.py`，固定生成 150 万和 500 万点 NumPy 输入，记录 SHA-256、原始字节数、采样后屏幕点数、布局快照和三帧离屏绘制时间。当前同一次运行中 150 万点保留 2657 个屏幕点，三帧平均约 15.907 ms；500 万点保留 2658 个屏幕点，三帧平均约 51.988 ms。结果写入 `temp/performance/<uniform_style SHA>/large-chart/report.json`，证明大数据输入和像素级采样路径具备可复现报告入口，但后端是 `_RasterViewport` 离屏路径，不能替代真实窗口 FPS、4K 门禁或跨平台性能证据。
- `uniform_test@cb2543f` 修正 `tests/perf/run_multi_chart_wall.py` 的结果语义，分别输出 `functional_pass`、`performance_pass` 和总体 `pass`，并记录每个视口的同步／绘制耗时。随后在 `uniform_test@58c6852` 将默认生产节拍调整为 16ms，并把同步／绘制记录收敛为计数、均值、P95 和最大值摘要。最新 1 秒预热、10 秒记录复跑中，16 个视口各收到 586 帧，窗口 QWidget 数量保持 65→65，`functional_pass=true`；平均约 58.57 FPS，最坏 P95 约 20.34ms，最坏 P99 约 29.14ms，存在 1 次超过 33.33ms 的帧间隔，`performance_pass=false`，总体 `pass=false`。同步 P95 约 1.04ms，绘制 P95 约 0.37ms，说明当前瓶颈主要在真实窗口调度与呈现节拍。该脚本补齐了 16 图同屏的可复现长稳诊断入口，且不会把功能稳定误写成性能通过。
- `1ceed4a` 为 Canvas Item 绘制快照增加了有界缓存。仍由同一个模型拥有的路径、点集、标签序列和颜色对象会在连续帧间复用，模型替换几何或样式时才重新生成只读快照，模型销毁时同步清理缓存。该改动不改变公共 API、绘制命令、像素契约、QRhi 后端选择或 Demo 职责。同步后的 Direct3D11 Canvas 流式短测两图平均约 62.6 FPS，P95 为 17.542 ms 和 17.777 ms，应用绘制均值约 0.99 ms，同步均值约 1.63 ms 和 1.37 ms，几何、裁剪、颜色、模型同步、隐藏暂停和恢复均通过。P95 仍超过 16.67 ms，因此只记录为局部性能改善和呈现调度证据，不能解释为正式门禁通过。
- `run_realtime.py` 的一次 2 秒真实窗口短测和独立的 `check_native_input.py` 预检均在 Win32 原生输入激活阶段中止，当前 Windows 11 会话中系统光标实际位置为 `(2453, 778)`，没有到达脚本计算的客户区目标。随后通过仓库已有的普通交互任务启动器重试时，Windows 任务计划 API 返回 Access denied；没有提升权限或修改执行策略。该结果属于当前自动化会话的原生输入证据失败，不能替代正式 4K 测量，也不能通过放宽坐标断言处理；原生鼠标和窗口激活门禁仍保持未验证。
- `check_presentmon.py` 的当前 Windows 11 预检返回码为 6，PresentMon 报告无法启动 trace session，原因是当前会话未获得管理员权限且不属于 `Performance Log Users`，脚本没有提权或修改策略。该预检明确记录 `trace_started: false`，因此真实呈现帧数据、PresentMon 帧时间和最终 4K 门禁仍未验证，不能用离屏或 `frameSubmitted` 结果替代。
- 跨平台后端策略回归通过。性能脚本不调用 `setGraphicsApi()`，不恢复旧 GL 开关，Windows、Linux 和 macOS 的允许后端集合分别覆盖 Direct3D 11、Vulkan 和 Metal 的平台默认路径，macOS 不把 OpenGL 作为预期后端。该测试只验证策略和脚本边界，不能替代各平台真实窗口验收。
- Design Token 收敛了 Tabs、NavMenu、Anchor、Pagination 的选中指示条宽度，新增 `layout.indicator.w`，组件在令牌覆盖后重新生成 QSS，测试覆盖四类组件的运行时取值。`ThemeManager` 增加跨平台 `system` 模式，使用 Qt 公共样式提示或调色板解析为实际亮／暗令牌，并监听 Qt 色彩方案变化，核心回归已覆盖。
- Design Token 新增 `layout.control.h.sm/md/lg`，默认 22/28/34px，Pagination、ProgressBar、Spinner 和输入控件共用同一组控件总高令牌，测试覆盖三档默认值和运行时覆盖。
- Desktop 扩展新增 `PaintContribution`、`PaintContributionRegistry` 和 `PaintContributionHost`。绘制回调由宿主提供，透明图层使用 QWidget／QPainter，支持层级、可见性、启用状态、上下文更新、异常诊断、注销和 dispose 后订阅释放，不指定 OpenGL 或其他平台图形 API。
- 无障碍契约增加 `set_accessible()` 和 `accessibility_state()`，覆盖名称、描述、角色、焦点、启用、选中和展开状态。IconButton、DataGrid、CommandPalette、TabWorkspace、BottomPanel 已接入稳定名称，测试在 offscreen 下覆盖自定义名称和宿主内容边界，屏幕阅读器与跨平台原生矩阵仍待验收。
- Demo 新增 Showcase Workbench 集成页，包含 5 个标签、导航 Dock、由 Demo 提供数据的 PropertyGrid 属性 Dock、LogViewer 日志面板、TaskPanel 任务面板、双图表监控、CodeEditor 与 DiffEditor、内存布局保存恢复，以及 Demo 自己提供的 DataGrid、图表、Blueprint 和编辑器示例数据。工作台工具栏提供亮色／暗色／系统主题和 Compact／Standard／Touch 密度切换，并可通过 `python -m demo.showcase_main` 独立启动。图表页还由 Demo 注册并展示一条 `PaintContribution` 阈值标记，独立回归已通过。蓝图 Demo 另提供“恢复示例图”和“大图基准”入口，生成 1000 节点／5000 连线的 Demo 数据并可恢复六节点示例图，独立回归已通过。
- 代码编辑器 Demo 增加独立 JSON 编辑器标签页，示例对象、重置操作和校验状态均由 Demo 页面提供，`smoke_click.py` 已覆盖新增页面渲染。
- `DataGrid.export_selection()` 增加纯文本 CSV／TSV 导出能力，可选择是否包含表头。API 只返回调用方可保存的文本，不执行文件写入、网络传输或业务导出流程，导出数据仍由宿主通过选区提供。
- `PropertyGrid` 增加 `PropertyEditorSpec`，支持枚举、日期、时间、日期时间、颜色、文件路径、目录路径、结构化 JSON 文本和宿主自定义编辑器。编辑器工厂、选项、取值回调和业务校验均由调用方提供，组件不执行文件读写、对象反射或业务流程。Showcase Workbench 的属性 Dock 已加入这些类型的 Demo 示例，数据和文案仍只位于 `demo/`。

## 跨平台状态

- UIKit 的目标平台是 Windows、Linux 和 macOS。组件边界不依赖 Win32、X11、Wayland 或 Cocoa，图形后端由 Qt 的 QRhi 自动选择，软件回退保留在能力不足的环境中。
- 运行时、Demo 和开发工具均不得直接调用 `QQuickWindow.setGraphicsApi(OpenGL)`，不得恢复旧 OpenGL 预热或实验开关。刚完成的组件审计修复移除了工具中的强制 OpenGL 设置，审计仍以 Qt 默认后端运行并通过。
- `_rhi_texture` 导入时不再全局写入 `QSG_RENDER_LOOP`。只有显式 Chart 或 Blueprint RHI 视口工厂在创建快照视口前启用 `basic`，默认 Canvas 导入和运行不会改变调度环境。
- `run_realtime.py` 的资源采样已按平台分支。Windows 使用 Win32 进程计数，Linux 和 macOS 使用标准库 `resource`，Linux 可读取 `/proc/self/fd` 句柄数，Windows 专属的 private bytes、GDI 和 user objects 在 POSIX 结果中保留为空，不会阻断图形验收脚本。
- `run_realtime.py` 的测量窗口激活已按平台分支。Windows 使用 Win32 前台激活，Linux 和 macOS 使用 Qt 窗口激活并在报告中标记 `qt-activation`。原生鼠标、跨屏和标题栏手势仍由平台专项脚本单独验收。
- 当前可复核的真实图形证据主要来自 Windows Direct3D11。Linux、Wayland、macOS、Metal、Vulkan 和各平台软件回退尚未完成同等窗口、输入、DPI、资源和性能矩阵，因此不能把当前结果描述为跨平台通过。
- 后续每个平台都必须单独记录平台插件、字体回退、多显示器、DPI、键盘鼠标、剪贴板、Canvas/RHI 选择、软件回退和资源生命周期结果。一个平台的通过或失败不能替代其他平台证据。

| 平台或模式 | Qt 平台插件 | 预期后端策略 | 当前证据 | 状态 |
|---|---|---|---|---|
| Windows | windows | Qt 自动选择 Direct3D 11 或能力允许的其他后端 | Direct3D11 视觉回归和 Canvas 短测已有，正式 4K 门禁失败 | 部分验证 |
| Linux X11 | xcb | Qt 自动选择 Vulkan、OpenGL 或软件回退，UIKit 不指定 | 当前环境没有对应真实窗口长测 | 未验证 |
| Linux Wayland | wayland | Qt 自动选择 Vulkan 或软件回退，UIKit 不指定 | 当前环境没有对应真实窗口长测 | 未验证 |
| macOS | cocoa | Qt 自动选择 Metal 或软件回退，UIKit 不指定 | 当前环境没有对应真实窗口长测 | 未验证 |
| 无窗口或能力不足 | offscreen、minimal、minimalegl | QPainter 软件视口 | 离屏组件、图表和 Blueprint 回归已有 | 开发验证，不等于发布性能通过 |

## Phase D 状态

CodeEditor 和 DiffEditor 已覆盖中文输入、诊断、补全、折叠、查找替换、剪贴板和主题联动。JSON、SQL、Log 的语言注册及扩展名识别已经具备，MarkdownEditor 已提供源码、预览和分栏模式。20 万行编辑器基础基线和 3 轮重复生命周期离屏基线已具备，真实文件 IO、输入法和窗口合成仍待验证。1000 节点／5000 连线 Graph 模型和 Canvas 抓帧已有离屏基线。Graph 模型的空间索引、节点搜索与定位、六向对齐、网格吸附、分组模型、画布分组代理、组框视觉、显式组平移、组框交互拖动和视口外增量裁剪已有离屏回归，真实窗口性能仍未完成。

## Phase E 状态

Graph Node Visual Contribution 已完成契约、QWidget 工厂接入和 Demo 闭环。注册表支持稳定 ID 冲突检测、owner 查询与幂等清理、节点类型校验、可见性／启用条件及显式工厂／销毁回调。节点类型注册表也支持精确 owner 批量清理。已创建的视觉对象由宿主持有，`GraphNodeVisualRegistry.clear_owner()` 不追踪或自动销毁实例，宿主需在清理注册项前显式释放对象。Page、Panel、Command、Navigation、Menu、ContextMenu、Toolbar、PropertyEditor 与 Editor Contribution 已完成宿主无关契约、注册生命周期以及 `TabWorkspace`／`DockManager`／`CommandRegistry`／`NavMenu`／`QMenuBar`／`QMainWindow`／任意 `QWidget` 挂载宿主，支持可见性刷新、启用状态同步、命令执行、导航激活、菜单与工具栏释放、上下文菜单事件转换、编辑器／属性编辑器释放和工作区移除后的实例释放。非 QWidget 绘制贡献已完成透明 QPainter 图层、上下文和生命周期回归，Showcase 图表页已完成 Demo 宿主集成示例。更广泛的多窗口和其他宿主组合仍待完成。

## 未完成的严格门禁

1. 真实 3840×2160 复杂场景至少完成 5 轮、每轮 60 秒，记录平均 FPS、P95、P99 和长任务。
2. 真实窗口必须覆盖原生鼠标、窗口切换、隐藏、最小化、恢复、资源释放、多显示器和 DPI 行为。
3. DataGrid 真实窗口滚动、复杂代理模型、长期运行和图表 4K 证据仍需完成。
4. 在上述证据完成前，整体状态保持开发中或未验证，不能宣称最终发布验收通过。

