# 变更记录

## 1.0.5a1

开发预览版，手册显示为 `alpha v1.0.5`，包内版本标识为 `alpha-v1.0.5`。

- [自定义组件文案](docs/USAGE.md#36-国际化与界面文案)支持按应用、窗口和组件修改内置文字、动态提示与无障碍名称。原有默认语言为中文，显式传入的内容由应用管理。
- 手册增加「界面文案与国际化」交互示例。首页和侧栏单列[高级组件](docs/USAGE.md#高级组件)，按图形与节点、代码与文档、复合输入、日志与任务浏览，保留原有页面链接。
- 手册侧栏移除「新增组件」按钮。输入「新增」仍可筛选对应条目，按 `Esc` 清空搜索并恢复目录。
- [中文版](README.md)和[英文版](README.en.md) README 提供可运行的长按示例、手册实拍和按任务整理的开发指南。
- [开发手册](docs/USAGE.md#21-使用开发手册)提供组件、动效、布局和图表的交互示例、完整脚本及接口搜索。
- 修复下拉列表首次展开时的选项重叠，减少浏览多个页面后切换亮暗主题的等待时间。
- 改进高分屏输入框、图标按钮和图表文字的定位，兼容 Qt 6.11 与 6.12 的 Canvas 阴影绘制。

## 1.0.4a1

当前版本是开发预览版，不能视为最终发布候选。

### 新增

- 增加 `UndoRedoManager` 通用撤销／重做命令栈。
- 增加 `LogViewer` 的文本过滤和自动滚动控制。
- 增加 `DataColumn.validator` 宿主校验回调。
- 增加 `DensityManager` 及 Compact、Standard、Touch 三档密度配置。
- 增加宿主驱动的 `TaskItem` / `TaskPanel` 任务状态展示组件。
- 增加统一测试墙入口和 Windows、Linux、macOS CI 测试矩阵。

### 兼容性与边界

- 修复初始禁用的导航项在启用后无法点击的问题。`NavMenu.set_current()` 不再触发禁用项的宿主回调。需要主动切换时请先启用对应项，贡献宿主通过 `refresh()` 同步新上下文。

- 组件库继续只提供组件和通用 API。示例数据、业务状态、文件读取、日志生成和图表数据均由 Demo 或宿主提供。
- Chart 与 Blueprint 默认使用 `QCanvasPainterWidget + QRhi`，显式 RHI 路径保留完整快照回退。项目不指定 OpenGL，也不依赖 Qt Commercial 模块。
- `DensityManager` 只调整宿主传入的 QWidget 树和现有控件尺寸约束，不解释业务数据。

### 已知未完成项

- 真实 3840×2160 复杂场景的五轮长时呈现门禁尚未通过。
- Linux、Wayland 和 macOS 的真实窗口、输入、DPI、多显示器及资源矩阵尚未完成。
- 真实 PresentMon 数据、长期 DataGrid 滚动和最终发布性能报告尚未完成。

完整的验收状态见 [路线图验收报告](docs/superpowers/reports/2026-12-10-roadmap-acceptance-status.md)。

