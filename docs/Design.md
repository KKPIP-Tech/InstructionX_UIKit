# Design — InstructionX_UIKit 设计规范

> 本文档是 InstructionX_UIKit 的完整设计规范，与 `InstructionX_UIKit/tokens.py`、`InstructionX_UIKit/theme.py` 中的数值严格一致。
> 所有令牌均可通过 `InstructionX_UIKit.theme.T(key)` 在运行时按当前主题取出（颜色为 `str`，数值为 `int`，阴影为 `dict`）。
> 键名规则：色彩 `color.*`、字阶 `font.*`、间距 `space.*`、版面度量 `layout.*`、圆角 `radius.*`、阴影 `shadow.*`、断点 `breakpoint.*`、动效 `duration.*` / `easing.*`。

## 目录

- [1. 设计原则](#1-设计原则)
- [2. 色彩](#2-色彩)
- [3. 字体排版](#3-字体排版)
- [4. 间距](#4-间距)
- [5. 圆角](#5-圆角)
- [6. 阴影](#6-阴影)
- [7. 断点](#7-断点)
- [8. 动效](#8-动效)
- [9. 组件状态矩阵](#9-组件状态矩阵)
- [10. 控件尺寸体系](#10-控件尺寸体系)
- [11. QSS 约定](#11-qss-约定)

## 1. 设计原则

1. **紧凑优先**：正文基准 13px，控件默认高度 28px，间距以 4pt 基线取小档位，信息密度面向桌面生产力应用，而非移动端营销页。
2. **现代中性**：大面积中性灰白底 + 单一品牌蓝作为强调色；圆角中等（8px 为主），阴影轻而低，避免厚重拟物。
3. **主题一致**：一切视觉数值来自令牌，禁止在代码中硬编码颜色 / 尺寸；亮、暗两套主题由同一份 QSS 模板参数化生成，切换主题后任意控件无需重写绘制逻辑。
4. **原生可实现性**：能用「Qt 原生控件子类化 + 动态属性 + 全局 QSS」表达的，绝不自绘；必须自绘的（开关、评分、时间轴等）在 `paintEvent` 中实时调用 `T()` 取色，并连接 `theme_changed` 信号触发 `update()`，保证主题切换即时生效。
5. **状态完备**：hover / pressed / disabled / focus / error / loading 六类状态每个交互控件都必须有可见表达，禁用态文字统一使用 `text.disabled`。

## 2. 色彩

### 2.1 语义令牌总表（与 tokens.py 完全一致）

| 令牌键（`T()` 参数） | 亮色 | 暗色 | 用途 |
|---|---|---|---|
| `color.bg.canvas` | `#F6F7F9` | `#15181E` | 画布：页面底色，卡片浮于其上形成层次 |
| `color.bg.base` | `#FFFFFF` | `#1B1F27` | 面：卡片 / 输入框 / 表格底 |
| `color.bg.subtle` | `#F6F7F9` | `#1F242E` | 次背景：表头、代码块、状态栏 |
| `color.bg.muted` | `#EFF1F5` | `#232936` | 填充背景：hover 底色、禁用底、滑轨 |
| `color.bg.elevated` | `#FFFFFF` | `#1F242E` | 抬升面：菜单、弹窗、下拉浮层 |
| `color.border` | `#E3E6EB` | `#2C333F` | 常规边框 / 分割线 |
| `color.border.strong` | `#C9CFD8` | `#3D4654` | 强调边框：hover 边框、滚动条 |
| `color.border.subtle` | `#EEF0F4` | `#21262F` | 弱分割：代码块边框、表头列分隔 |
| `color.text.primary` | `#1C2330` | `#E7EAF0` | 主要文字 |
| `color.text.secondary` | `#59636F` | `#A6AEBB` | 次要文字、表头、说明 |
| `color.text.tertiary` | `#616D7D` | `#909BAA` | 占位符、辅助提示 |
| `color.text.disabled` | `#C2C8D0` | `#4A515C` | 禁用态文字 / 图标 |
| `color.primary` | `#3F5E8C` | `#7C98C4` | 品牌主色（钢蓝系） |
| `color.focus` | `#3F5E8C` | `#7C98C4` | 焦点边框与自绘焦点环，可独立调整 |
| `color.primary.hover` | `#35507A` | `#93AAD1` | 主色 hover |
| `color.primary.pressed` | `#2B4266` | `#A9BDDD` | 主色 pressed |
| `color.primary.subtle` | `#EBEFF5` | `#26324A` | 主色浅底：选中底、徽标底 |
| `color.on.primary` | `#FFFFFF` | `#15181E` | 主色上的文字 / 图标 |
| `color.success` | `#3E7E5F` | `#6BA98A` | 成功 |
| `color.success.hover` | `#34684F` | `#55D0A0` | 成功 hover |
| `color.success.subtle` | `#E9F2EC` | `#22362D` | 成功浅底 |
| `color.warning` | `#C08A3E` | `#D2A668` | 警告 |
| `color.warning.hover` | `#A97634` | `#E2BC85` | 警告 hover |
| `color.warning.subtle` | `#F7F0E3` | `#3A3226` | 警告浅底 |
| `color.danger` | `#B25050` | `#CD7A7A` | 危险 / 错误 |
| `color.danger.hover` | `#9A4444` | `#F07878` | 危险 hover |
| `color.danger.subtle` | `#F7EBEB` | `#3E2A2A` | 危险浅底 |
| `color.overlay` | `rgba(28,35,48,0.45)` | `rgba(0,0,0,0.55)` | 模态遮罩 |
| `color.medical.scope` | `#12202F` | `#0E1927` | 连续监看底色 |
| `color.medical.bar` | `#1A2D41` | `#19293D` | 波形工具条与回放区 |
| `color.medical.grid` | `#36536B` | `#344F68` | 连续波形标尺 |
| `color.medical.caption` | `#AFC2D6` | `#ABBDD6` | 监看次要信息 |
| `color.medical.bright` | `#F5FAFF` | `#F2F7FD` | 深底主要标注 |
| `color.medical.mint` | `#54E8B4` | `#5EE7B7` | 第一组波形 |
| `color.medical.cyan` | `#52D7F6` | `#61DCF8` | 第二组波形 |
| `color.medical.amber` | `#FFBE58` | `#FFC363` | 缺测提示与第三组波形 |
| `color.medical.violet` | `#BEA8FF` | `#C3B3FF` | 第四组波形 |
| `color.medical.selected` | `#365D80` | `#426891` | 深底选区与选中状态 |
| `color.medical.paper` | `#FFFFFF` | `#201E26` | 心电纸 |
| `color.medical.rose` | `#F78388` | `#CF737B` | 心电细格和主格 |
| `color.medical.ink` | `#203550` | `#E8EFFB` | 心电与标注笔迹 |
| `color.medical.muted` | `#607896` | `#A3B5CD` | 纸面时间与状态说明 |
| `color.medical.teal` | `#107B75` | `#58DFD9` | 测量第二端点 |
| `color.medical.image` | `#080F19` | `#070E17` | 影像视口与缩略图留白 |
| `color.medical.check` | `#3E6093` | `#415E87` | 序列选中勾选底板 |
| `color.medical.volumeLow` | `#6F4D43` | `#6F4D43` | 体绘制低端色阶 |
| `color.medical.volumeMid` | `#D09C7C` | `#D09C7C` | 体绘制中段色阶 |
| `color.medical.volumeHigh` | `#FFE6CA` | `#FFE6CA` | 体绘制高端色阶 |
| `color.media.scope.field` | `#111419` | `#111419` | 视频信号绘图区 |
| `color.media.scope.grid` | `#363B44` | `#363B44` | 主参考线 |
| `color.media.scope.minor` | `#262B33` | `#262B33` | 辅助参考线 |
| `color.media.scope.luma` | `#F3F6FA` | `#F3F6FA` | 中性亮度迹线 |
| `color.media.scope.red` | `#FF5252` | `#FF5252` | 红分量 |
| `color.media.scope.green` | `#4AF087` | `#4AF087` | 绿分量 |
| `color.media.scope.blue` | `#5599FF` | `#5599FF` | 蓝分量 |
| `color.medical.mesh` | `#101C2B` | `#101C2B` | 口扫视口背景 |
| `color.medical.enamel` | `#F4E7D1` | `#F4E7D1` | 无着色曲面的基础色 |
| `color.instrument.sky` | `#316EA3` | `#22669D` | 姿态天空 |
| `color.instrument.ground` | `#925031` | `#82482E` | 姿态地面 |
| `color.instrument.horizon` | `#FFFFFF` | `#F5FAFF` | 天地线与姿态梯度 |
| `color.instrument.airframe` | `#FFCE66` | `#FFD272` | 固定机身与坡度标记 |
| `color.instrument.outline` | `#152333` | `#0C151D` | 固定符号轮廓 |
| `color.instrument.hud` | `#9AFFC1` | `#92F0B7` | 深色衬底上的平视符号与读数 |
| `color.instrument.actual` | `#006E73` | `#58DFD9` | 实测值与实线标记 |
| `color.instrument.selected` | `#7640A5` | `#CBADFF` | 选定值与空心标记 |
| `color.instrument.draft` | `#995A12` | `#FFD18A` | 草稿与虚线标记 |
| `color.instrument.scope` | `#E5F2F2` | `#0D2027` | 回波底面 |
| `color.instrument.grid` | `#63828E` | `#658795` | 距圈与网格 |
| `color.instrument.uncovered` | `#77818F` | `#798599` | 无覆盖斜纹 |
| `color.instrument.echo.1` | `#378552` | `#4CCB88` | 一级回波 |
| `color.instrument.echo.2` | `#AF790F` | `#F3C05B` | 二级回波 |
| `color.instrument.echo.3` | `#C24442` | `#FC776D` | 三级回波 |
| `color.instrument.echo.4` | `#893599` | `#E391ED` | 四级及以上回波 |

### 2.2 语义用法

| 语义 | 适用场景 | 典型组件 |
|---|---|---|
| primary | 页面主行动按钮、选中态、链接、进行中步骤 | `Button(variant="primary")`、Tabs 选中、Steps process |
| focus | 键盘焦点与输入焦点 | 按钮、输入框、开关、预算滑块 |
| success | 操作成功反馈、正向趋势、完成步骤 | Alert success、ResultView success、Statistic 上升箭头 |
| warning | 需要留意但不阻断的提醒、高亮闪烁 | Alert warning、Notification warning、flash_highlight 默认色 |
| danger / error | 破坏性操作、校验失败、错误反馈 | Button(variant="danger")、Alert error、表单 error 边框 |

规则：

- 一个视图内 primary 级按钮不超过 1 个，其余用 default / text / link 降级。
- danger 仅用于不可逆或破坏性动作（删除、清空），普通「取消」不得使用。
- 状态浅底（`*.subtle`）只作背景，上面的文字用 `text.primary` 或对应语义色，禁止白字压浅底。
- `overlay` 仅用于模态遮罩（Dialog / Drawer），暗色下使用 55% 纯黑而不是更浅的颜色，保证弹层浮起感。

### 2.3 状态色

| 状态 | 取色规则 |
|---|---|
| hover | 主色控件用 `primary.hover` / `danger.hover` / `success.hover`（亮模式加深、暗模式提亮）；中性控件用 `bg.muted` 铺底或 `border.strong` 描边 |
| pressed | 主色控件用 `primary.pressed`（亮模式进一步加深；暗模式继续提亮）；中性控件用 `border` 级深底 |
| subtle | 选中 / 激活背景：`primary.subtle` 底 + `primary` 文字图标（菜单选中、列表选中、ToolButton checked） |
| disabled | 背景 `bg.muted`、边框 `border`、文字 `text.disabled`；主色按钮禁用态退化为中性灰，不再保留彩色 |
| focus | 边框变为 `focus`，默认与主色相同。错误输入框保留 `danger` 边框 |

### 2.4 对比度说明

按 WCAG 2.x 相对亮度公式计算（亮色基底取 `bg.base=#FFFFFF`，暗色基底取 `bg.base=#1B1F27`）：

| 色彩对 | 亮色对比度 | 暗色对比度 | 评级 |
|---|---|---|---|
| text.primary / bg.base | 15.76:1 | 13.70:1 | AAA（正文） |
| text.secondary / bg.base | 6.11:1 | 7.39:1 | AA（正文） |
| text.tertiary / bg.base | 5.26:1 | 5.86:1 | AA（提示与占位信息） |
| on.primary / primary | 6.58:1 | 6.05:1 | AA（按钮文字） |
| primary / bg.base | 6.58:1 | 5.62:1 | AA（链接、图标） |
| success / bg.base | 4.82:1 | 6.03:1 | AA（正文 / 状态图标） |
| danger / bg.base | 5.05:1 | 5.24:1 | AA（正文级） |
| warning / bg.base | 3.02:1 | 7.39:1 | **亮色未达 AA**，仅用于图标 / 大号文字 / 状态块 |

结论：除亮色 `warning`（3.02:1，旧配色遗留短板，仅作图标与状态块用途、不承载正文）外，
语义色在亮 / 暗两套主题下均达到 AA（≥4.5:1）。正文一律使用 `text.primary` / `text.secondary`；
`text.tertiary` 用于占位与辅助信息，在基础、画布、浅底、弱底、浮层和选中底上均达到 4.5∶1。启用态输入框通过 `placeholder-text-color` 显式使用该令牌，禁用时使用 `text.disabled`。`primary.subtle` 作为选中底时，其上的 `text.primary`
对比度为 13.66:1（亮）/ 10.64:1（暗），同样安全。

### 2.5 暗色模式策略

1. **面层级提升**：暗色不是亮色的简单反相。`bg.canvas` 最深（#15181E，页面底），`bg.base`（#1B1F27）为卡片 / 输入框面，`subtle → muted → elevated` 逐层变亮，弹层用更亮的 `bg.elevated`（#1F242E）浮于卡片之上，用「更亮」代替「白色」表达高度。
2. **主色提亮**：`primary` 由 #3F5E8C 提为 #7C98C4，`hover / pressed` 相应向更亮方向偏移（暗模式下越按越亮，与亮模式「越按越深」方向相反，但视觉重量一致）；`on.primary` 由 #FFFFFF 反转为深底 #15181E（暗模式下主色是浅色底，需深色文字保对比度）。
3. **阴影 alpha 调整**：暗色下阴影颜色改为纯黑 RGB=(0,0,0)，alpha 由 15%/25%/36% 提高到 40%/55%/70%，弥补深色背景下阴影可见性的下降。
4. **遮罩加深**：overlay 由 45% 深灰蓝改为 55% 纯黑。
5. **自绘组件**：必须在 `paintEvent` 内实时调用 `T()`，并在 `__init__` 连接 `ThemeManager.instance().theme_changed` 到 `self.update()`，禁止把颜色缓存为成员变量。

## 3. 字体排版

### 3.1 字族栈

| 用途 | QSS font-family 字符串 | 常量 |
|---|---|---|
| 正文 / 界面 | `"MiSans VF", "MiSans Latin VF", "Misans TC VF", "MiSans L3", "MiSans Tibetan VF", "MiSans Arabic VF", "MiSans Devanagari VF", "MiSans Gurmukhi VF", "MiSans Gujarati VF", "MiSans Thai VF", "MiSans Lao VF", "MiSans Myanmar VF", "MiSans Khmer VF", "Segoe UI", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", "WenQuanYi Micro Hei", sans-serif` | `tokens.FONT_FAMILY` |
| 等宽 / 代码 | `"Cascadia Code", "JetBrains Mono", "Consolas", monospace` | `tokens.MONO_FAMILY` |

本软件使用了 MiSans 字体。`ThemeManager.apply()` 在首次应用主题时注册 13 个内嵌字库，按上述顺序设置应用级 `QFont`。主字库优先，语言扩展与 L3 补充缺字。系统后备字族覆盖 Windows、macOS 与 Linux。等宽字族与正文分开。字体来源和使用条件见[第三方声明](../THIRD-PARTY.md#5-misans-global-字体)。

原生控件、令牌字体、图表与 Markdown 正文使用同一套抗锯齿与字形微调偏好（`PreferAntialias`、`PreferNoHinting`）。按逻辑像素指定字号，由 Qt 在目标屏幕栅格化，避免在 125% 和 150% 缩放下同一字的笔画分别被取整到不同宽度。实际效果取决于平台字体后端。

### 3.2 字阶（9 级，px）

| 令牌键 | 数值 | 用途 |
|---|---|---|
| `font.xs` | 11 | 进度条内文字、角标等最小信息 |
| `font.sm` | 12 | 辅助说明、表格次级信息、sm 尺寸控件 |
| `font.md` | 13 | 正文基准，md 尺寸控件默认字号 |
| `font.lg` | 14 | 强调正文、lg 尺寸控件 |
| `font.title.sm` | 15 | 卡片标题、分组标题 |
| `font.title.md` | 17 | 区块标题、对话框标题 |
| `font.title.lg` | 20 | 页面标题 |
| `font.display` | 24 | 展示级数字（Statistic）、大标题 |
| `font.hero` | 32 | 英雄区主标题 |

### 3.3 字重（4 档）

| 令牌键 | 数值 | 用途 |
|---|---|---|
| `font.weight.regular` | 400 | 正文 |
| `font.weight.medium` | 500 | 强调正文、按钮 |
| `font.weight.semibold` | 600 | 小标题、表头 |
| `font.weight.bold` | 700 | 标题、面包屑末级 |

上述数值是传给 Qt 的字重请求。MiSans 可变字重轴的范围为 150 到 700，平台可能匹配到最接近的命名字重。L3 仅提供常规字重。

### 3.4 行高

| 令牌键 | 数值 | 规则 |
|---|---|---|
| `font.line_height.body` | 1.5 | 正文与多行文本（TextArea、Alert 描述、评论内容） |
| `font.line_height.title` | 1.3 | 标题类单行 / 短行 |

### 3.5 控件默认字号对照

| 控件 | 字号 | 说明 |
|---|---|---|
| 按钮 sm / md / lg | 12 / 13 / 14 | 与 `font.sm / md / lg` 对应 |
| 输入框 sm / md / lg | 12 / 13 / 14 | QLineEdit / ComboBox / SpinBox 同规格 |
| 表格 / 树 / 列表 | 13 | 表头 13 + semibold |
| QToolTip | 12 | `font.sm` |
| QGroupBox 标题 | 15 + semibold | 全局 QSS 定义（`font.title.sm`） |
| 菜单项 / 下拉项 | 13 | 与正文一致 |
| Statistic 数值 | 24 | `font.display` |
| 页头标题 / 副标题 | 20 / 13 | `font.title.lg` / `font.md` |

## 4. 间距

### 4.1 4pt 基线与 13 档间距表

所有间距均为 4 的倍数（仅 `space.05=2` 用于微调），单位 px：

| 令牌键 | 数值 | 典型用途 |
|---|---|---|
| `space.0` | 0 | 无间距 |
| `space.05` | 2 | 图标与文字的微距、紧凑列表项间距 |
| `space.1` | 4 | 控件内部小填充、工具栏间距 |
| `space.2` | 8 | 控件内填充、复选框与文字间距、sm 按钮水平 padding |
| `space.3` | 12 | 输入框水平 padding、表单项间距、卡片内容区间距 |
| `space.4` | 16 | 卡片内边距、md 按钮水平 padding、弹层内边距 |
| `space.5` | 20 | lg 按钮水平 padding、卡片组间距 |
| `space.6` | 24 | 区块间距、页面小节间距 |
| `space.7` | 28 | 与 md 输入控件同高的纵向节奏 |
| `space.8` | 32 | 大区块间距、页面级留白 |
| `space.10` | 40 | 页面段落间距 |
| `space.12` | 48 | 英雄区上下留白 |
| `space.16` | 64 | 页面级大留白、空状态上下边距 |

### 4.2 版面度量令牌（`layout.*`）

间距刻度解决「元素之间隔多远」，**版面度量**解决「这一类东西固定用多大」。
后者若散落成各处魔数，页面之间的对齐关系就会悄悄漂移——同一个左边距在 A 页
13px、B 页 12px，肉眼看是齐的，换个缩放或换一页就露馅。因此把它们收成
单一事实来源，页面骨架一律引用令牌而不写字面量。

| 令牌键 | 数值(px) | 含义 |
|---|---|---|
| `layout.page.pad` | 16 | 页面内容区四边内边距（四边同值，保证左右严格对称） |
| `layout.gutter` | 12 | 相邻分区卡片之间的垂直间距 |
| `layout.card.pad_x` | 12 | 卡片左 / 右内边距 |
| `layout.card.pad_top` | 8 | 卡片上内边距（比左右紧，补偿标题行高后视觉等距） |
| `layout.card.pad_bottom` | 12 | 卡片下内边距 |
| `layout.card.gap` | 8 | 卡片标题区与内容区的间距 |
| `layout.card.title_gap` | 2 | 卡片标题与其下副标题的间距 |
| `layout.indicator.w` | 2 | Tabs、NavMenu、Anchor、Pagination 等选中态指示条和强调边框宽度 |
| `layout.control.h.sm/md/lg` | 22 / 28 / 34 | 三档控件总高，Pagination、ProgressBar、Spinner 与输入控件共用 |
| `layout.inset.pad_x` / `pad_y` | 8 / 6 | 紧贴型内边距（内嵌面板） |
| `layout.code.pad` | 8 | 代码块内容边距 |
| `layout.inline.gap` | 8 | 同一行并列控件间距（`row()` / `col()` 默认） |
| `layout.field.gap` | 8 | 标签 → 控件的间距 |
| `layout.icon.gap` | 6 | 图标与相邻文字的间距 |
| `layout.header.gap` | 8 | 页头内部标题与说明的间距 |
| `layout.nav.pad_x` | 10 | 侧栏导航项左 / 右内边距 |
| `layout.nav.row_h` | 30 | 侧栏导航项行高 |
| `layout.sidebar.w` | 248 | 侧栏宽度 |
| `layout.topbar.h` | 56 | 顶栏高度 |

### 4.3 对齐基准

| 基准 | 规则 |
|---|---|
| 页面左缘 | 所有分区卡片、页头标题的左缘统一 = 侧栏宽 + `layout.page.pad` |
| 卡片内容左缘 | 卡片标题与卡片内所有内容共用 = 页面左缘 + `layout.card.pad_x` |
| 独立区块（用法 / 代码） | 左右各缩进 `layout.card.pad_x`，使其与卡片内容**左右两缘都对齐** |
| 导航项文本左缘 | `nav.pad_x` + 图标边长 + `icon.gap`，hover / 选中 / 默认三态共用，切换不横向跳动 |
| 居中 | 仅用于「动作按钮」等独立控件行；分区标题一律左对齐，避免多基准并存 |

### 4.4 硬规则：2px 基网格

**间距一律取偶数像素**（主节奏 4px，2px 为半档用于极紧贴场景）。奇数间距
会让相邻元素在中点对不齐，是版面「看着差不多但就是不正」的主要来源。
`tools/check_spacing.py` 会扫描全部 QSS 与 Python，把奇数间距和页面骨架里的
字面量边距判为违规，可作为提交前置检查。

### 4.5 常见模式

| 模式 | 取值 | 说明 |
|---|---|---|
| 卡片内边距 | 12 / 8 / 12 / 12（`layout.card.*`） | 分区卡片内容边距 |
| 区块间距 | 12（`layout.gutter`） | 页面内两个分区之间 |
| 表单项间距 | 8（`layout.inline.gap`） | `row()` / `col()` 默认 |
| 表单标签与控件 | 8（`layout.field.gap`） | 水平表单标签右间距 |
| 按钮组间距 | 8（`layout.inline.gap`） | 对话框按钮区、工具栏按钮 |
| 页面边距 | 16（`layout.page.pad`） | 窗口内容外边距，四边同值 |
| 标题与正文 | 8（`layout.card.gap`） | 卡片标题与内容之间 |
| 图标与文字 | 6（`layout.icon.gap`） | 按钮内、菜单项内、导航项内 |

## 5. 圆角

| 令牌键 | 数值(px) | 适用控件 |
|---|---|---|
| `radius.sm` | 4 | 小元素：复选框、菜单项、标签、进度条、QToolTip |
| `radius.md` | 8 | 主力圆角：按钮、输入框、下拉框、代码块、表格、导航项 |
| `radius.lg` | 12 | 卡片 / 弹层：分区卡片、菜单、下拉面板、Popover、抽屉头部 |
| `radius.xl` | 16 | 大型容器：对话框、抽屉面板、结果页插画底 |
| `radius.pill` | 999 | 胶囊 / 正圆：round 与 circle 形状按钮、徽标、头像、开关 |

圆角整体较初版上调（md 6→8、lg 8→12、xl 12→16）：更大的圆角配合更宽的留白与更浅的边框，是当前主流设计语言中「柔和但不幼稚」的关键参数。

说明：QSS 中 `shape="round"` / `shape="circle"` 选择器按**内容盒**半高输出 10 / 13 / 16px 半径（sm/md/lg 内容盒 20/26/32 的一半），视觉等同 pill。Qt 的 `border-radius` 以内容盒为参照，超过内容盒半高会整块退回方角；不要按总高 22/28/34 取 11/14/17px。

## 6. 阴影

### 6.1 三级参数表

每个阴影令牌包含模糊半径 `blur`、二维偏移 `offset` 和 RGBA 颜色 `color`。静态示例可通过 `theme.apply_shadow(widget, level)` 安装 `QGraphicsDropShadowEffect`。

| 级别 | blur(px) | offset(x,y) | 亮色颜色 | 暗色颜色 |
|---|---|---|---|---|
| `shadow.sm` | 6 | (0, 1) | (16, 24, 40, 15%) | (0, 0, 0, 40%) |
| `shadow.md` | 16 | (0, 4) | (16, 24, 40, 25%) | (0, 0, 0, 55%) |
| `shadow.lg` | 32 | (0, 8) | (16, 24, 40, 36%) | (0, 0, 0, 70%) |

（令牌中 alpha 以 0-255 存储：亮色 38 / 64 / 92，暗色 102 / 140 / 179。）

### 6.2 适用场景与亮暗差异

| 级别 | 适用场景 |
|---|---|
| sm | 图表提示框、预算滑块手柄和 `hover_lift()` 的起始档 |
| md | Popover 默认档、Drawer、Tour 气泡、蓝图选中节点和 `hover_lift()` 的结束档 |
| lg | Dialog 及调用方显式选择的大投影 |

亮色主题使用蓝灰投影（RGB=16,24,40），暗色主题使用纯黑投影并提高不透明度（40%/55%/70%）。`apply_shadow()` 安装的静态阴影会跟随主题和对应的 `shadow.*` 会话覆盖，重复调用时原位更新档位。Popover、Dialog 等浮层按自身轮廓自绘阴影。

Popover 的描边、底色与投影共用包含箭头的轮廓。入场位移沿实际弹出方向，箭头保持对准锚点。Dialog 和 Drawer 在设备像素上保留圆角，只延伸直边。透明浮层需要为模糊半径和双轴偏移留出空间，最外圈应保持透明。

Popover、Tour 气泡和 Dialog 的投影留白与正文内边距分开计算。默认小、中、大档的单侧留白依次取 `space.2`、`space.6`、`space.12`，即 8、24、48 个逻辑像素。带箭头的一侧单独增加箭头高度。自定义投影超过间距刻度时，向上对齐到 2px 网格。

动画的 `pulse_glow()` 和 `hover_lift()` 根据控件快照的透明度绘制光晕和投影。一个 QWidget 只能挂载一个 `QGraphicsEffect`，上述预设在叠加层绘制，保留已有静态投影对象。具体用法见 [动画用法](USAGE.md#6-动画用法)。

## 7. 断点

### 7.1 五档断点表（按窗口宽度 px）

| 断点 | 宽度范围 | 令牌键（最小阈值） | 典型设备 |
|---|---|---|---|
| xs | < 640 | `breakpoint.xs` = 0 | 窄窗口 / 分屏小窗 |
| sm | 640 - 767 | `breakpoint.sm` = 640 | 小平板竖屏 |
| md | 768 - 1023 | `breakpoint.md` = 768 | 平板横屏 / 小桌面窗 |
| lg | 1024 - 1439 | `breakpoint.lg` = 1024 | 常规桌面 |
| xl | >= 1440 | `breakpoint.xl` = 1440 | 宽屏桌面 |

判定接口：`Breakpoint.from_width(w) -> "xs"/"sm"/"md"/"lg"/"xl"`。布局在 `resizeEvent` 中调用并仅在档位变化时重排。

### 7.2 各布局的响应行为摘要

| 布局 | xs | sm | md | lg / xl |
|---|---|---|---|---|
| 顶部导航栏 TopNavBar | 菜单折叠进「菜单」，隐藏搜索 | 隐藏搜索，空间足够时展开菜单 | 显示搜索，空间足够时展开菜单 | 同 md |
| 圣杯 HolyGrail | 双侧栏隐藏，菜单保留导航 | 仅左侧栏 | 双侧栏显示 | 同 md |
| 卡片网格 CardGrid | 1 列 | 2 列 | 3 列 | 4 列 |
| 单列堆叠 SingleColumn | 内容限宽 760 居中，宽度自适应 | 同左 | 同左 | 同左 |
| 侧边栏 SidebarLayout | 侧栏折叠为 56px 图标栏 | 同 xs | 侧栏展开 208px | 同 md |
| 列表-详情 MasterDetail | 垂直堆叠 | 同 xs | 水平分栏（QSplitter 可调） | 同 md |
| 分栏面板 SplitPanel | 单栏、菜单和条目选择器 | 2 栏和菜单 | 3 栏 | 3 栏 |
| 仪表盘网格 DashboardGrid | 全部卡片通栏（跨 12）逐行堆叠 | 同 xs | 统计卡跨 6（2x2）+ 跨 8/4 + 跨 6/6 + 通栏 | 统计卡跨 3（1x4）+ 跨 8/4 + 跨 6/6 + 通栏 |
| 英雄区 HeroSection | 上下排布（文案在上） | 同 xs | 左右排布（文案左、插图右） | 同 md |
| 居中容器 CenteredContainer | 1 列，操作换至标题下方 | 2 列 | 3 列 | 3 列 |
| 瀑布流 Waterfall | 2 列 | 2 列 | 3 列 | 4 列 |
| 图文左右 MediaLeftRight | 上下堆叠 | 同 xs | 图左文右 / 图右文左交替 | 同 md |
| 流式对话 ChatConversation | 8px 外边距 | 同 xs | 16px 外边距 | 24px 外边距 |

布局按实际容器宽度计算断点。流式对话的消息列最大宽度为 760px，输入区与消息列对齐。侧边栏在同一折叠区间内保留用户的手动展开或收起选择。圣杯布局和分栏面板在可容纳多栏时保留拖动后的比例。

### 7.3 开发手册与预览

手册使用 `layout.topbar.h`（56px）和 `layout.sidebar.w`（248px）。品牌标记从 Demo 原始 512 × 512 图标等比绘制到 `space.8`（32px），窗口图标由平台选择目标尺寸。目录与正文分别滚动。

可用空间满足 `breakpoint.xl - layout.sidebar.w` 且正文放得下时，「本页内容」可常驻右侧，宽度取 `layout.sidebar.w - space.12`（200px）。图表、布局、动效、蓝图、编辑器和集成工作台等需要完整宽度的页面使用顶栏目录菜单。

13 个预设共用同一套预览区，提供自适应、`breakpoint.md`（768px）和 390px 三种宽度选择。后两项为预览上限。切换时直接调整控件可用宽度并触发布局，保留输入、选中项和滚动状态。示例的插图、数据及事件处理由 Demo 提供。

## 8. 动效

### 8.1 时长（5 档，ms）

| 令牌键 | 数值 | 用途 |
|---|---|---|
| `duration.instant` | 80 | 微反馈：涟漪扩散、按压缩放 |
| `duration.fast` | 120 | hover 过渡、开关切换、Tab 指示块滑动 |
| `duration.normal` | 200 | 默认：淡入淡出、滑入、提示条进出 |
| `duration.slow` | 320 | 页面切换、抽屉 / 对话框进出、抖动 |
| `duration.slower` | 480 | 弹性入场、弹跳、大型容器变形 |

### 8.2 缓动映射（QEasingCurve.Type）

| 令牌键 | Qt 曲线 | 视觉感受 | 用途 |
|---|---|---|---|
| `easing.standard` | `QEasingCurve.OutCubic` | 快进慢出 | 绝大多数过渡的默认曲线 |
| `easing.entrance` | `QEasingCurve.OutQuint` | 更强的进场减速 | 页面 / 弹层入场 |
| `easing.spring` | `QEasingCurve.OutBack` | 过冲回弹 | 弹性弹出、角标弹入、开关回弹 |
| `easing.emphasis` | `QEasingCurve.OutQuart` | 强调型减速 | 需要被注意的强调动画 |
| `easing.linear` | `QEasingCurve.Linear` | 匀速 | 旋转、跑马灯、条纹流动等循环动画 |

### 8.3 各类动画预设的推荐时长

| 类别 | 预设（anim/property.py） | 推荐时长 | 默认缓动 |
|---|---|---|---|
| 淡入淡出 | fade_in / fade_out / cross_fade | normal(200) | standard |
| 位移进入 | slide_in / mask_reveal | normal ~ slow | entrance |
| 缩放进入 | zoom_in / badge_pop | normal | standard / spring |
| 弹性 | spring_pop | slow(320) | spring |
| 交错入场 | stagger_in（interval=60） | normal（单项） | entrance |
| 强调一次 | pulse / bounce / swing | slow ~ slower | emphasis / OutBounce |
| 错误反馈 | shake / flash_highlight | slow(320) / fast | standard |
| 无限循环 | float_loop / pulse_glow / breathing / gradient_flow | 1600 ~ 2400 | InOutSine / linear |
| 页面过渡 | page_transition | slow(320) | entrance |
| 加载变形 | button_morph_loading | normal（变形）+ 900（呼吸） | standard |

## 9. 组件状态矩阵

六类状态的统一视觉表达规则（QSS 动态属性 / 伪状态见 §11）：

| 状态 | 视觉表达 | 实现方式 |
|---|---|---|
| hover | 填充类控件底色变为 `*.hover`，中性按钮和菜单项使用 `bg.muted`，可悬停卡片以主色描边高亮 | QSS `:hover` 或组件自绘 |
| pressed | 主色控件底色 `*.pressed`；中性控件铺 `border` 级深底；可配 1~2px 下沉缩放（switch_toggle 预设） | QSS `:pressed` |
| disabled | 底 `bg.muted`、边 `border`、文字 `text.disabled`；主色按钮退化为灰；禁止仅降透明度（Qt 中不可见度不可控） | QSS `:disabled` / `setEnabled(False)` |
| focus | 边框 1px `focus`，自绘控件使用同一焦点色 | QSS `:focus` |
| error | 边框 `danger`，hover 时 `danger.hover`；表单组件下方出现 12px 红色错误行；可接 shake 动画 | 动态属性 `[error="true"]`（LineEdit / FormLayout） |
| loading | `Button.set_loading` 保留文案、为旋转弧预留宽度并阻止重复触发。调用方另行禁用时使用禁用色。`button_morph_loading` 是独立的收缩呼吸预设 | 组件属性 / 动画预设 |

补充：

- 选中（checked / selected）用 `primary.subtle` 底 + `primary` 文字，如菜单项、列表项、分段控件指示块。
- 只读（read_only）与禁用区分：只读保留正文色与边框，仅禁止编辑（Rating、LineEdit）。
- 禁用态必须对自绘组件同样生效：`paintEvent` 中检测 `isEnabled()` 并改用 `text.disabled` 绘制。
- Switch 在关闭时将 `text.tertiary` 向 `text.secondary` 混合，常态、悬停和按下分别取 25%、55% 和 100%。开启时使用对应的主色色阶。两端的手柄保持 `on.primary`，禁用时轨道统一用 `text.disabled`，由手柄位置指示开关。焦点线内侧用 `on.primary` 分隔，以便在主色轨道上辨认焦点。

## 10. 控件尺寸体系

三档高度规范（输入类控件与按钮统一对齐，方便水平混排）：

| 档位 | 总高(px) | 字号 | 水平 padding | 适用场景 |
|---|---|---|---|---|
| sm | 22 | 12 | 8 | 紧凑表格工具栏、密集表单 |
| md | 28 | 13 | 12 ~ 16 | 默认档，绝大多数场景 |
| lg | 34 | 14 | 20 | 登录页、主操作区、营销页 |

实现细节（theme.py 中的口径）：

- QSS 盒模型为内容盒：`min-height/max-height = 总高 - 2*边框(1px)`，按钮与输入框内容盒为 20 / 26 / 32。
- `QAbstractSpinBox` 系列（SpinBox / DateEdit / TimeEdit）与一般输入同口径，内容盒同为 20 / 26 / 32，不再单独做 +3px 补偿。
- Switch 提供 sm / md / lg 三档（40×22 / 52×28 / 64×34 滑轨）。宿主应用 Touch 密度时滑轨为 84×44，手柄可移动一个完整直径。Avatar 提供 sm/md/lg（22/28/34）及像素自定义。Spinner 按 sm/md/lg 对应 16/24/32。
- 尺寸一律通过 `set_property(widget, "size", "sm"/"md"/"lg")` 或组件构造参数 `size=` 设置，内部自动映射 `uiksize` 动态属性（原因见 §11.3）。

## 11. QSS 约定

### 11.1 变体与尺寸：动态属性选择器

全局 QSS（`build_qss()` 输出）通过 Qt 动态属性选择器实现变体，不使用 objectName 硬编码：

```css
QPushButton[variant="primary"] { ... }
QPushButton[uiksize="sm"] { ... }
QPushButton[shape="circle"] { ... }
QLineEdit[error="true"] { border-color: #B25050; }
QLabel[role="secondary"] { color: #59636F; }
```

使用规则：

1. 设置属性必须走 `theme.set_property(widget, name, value)`——它会在赋值后执行 `unpolish/polish` 刷新样式，并自动处理别名映射；直接 `setProperty()` 不会触发 QSS 重算。
2. 组件库内部均已封装好（如 `Button(variant="primary", size="sm")`），业务代码通常无需手动调用。
3. 新增自定义变体时，优先复用已有选择器；新增选择器要同时在亮 / 暗两套令牌下验证。

### 11.2 常用动态属性一览

| 属性 | 取值 | 作用控件 |
|---|---|---|
| `variant` | primary / default / dashed / text / link / danger | QPushButton（Button）；primary / default / danger（QToolButton / IconButton） |
| `uiksize`（别名 `size`） | sm / md / lg | QPushButton / QToolButton / QLineEdit / QComboBox / QSpinBox 等输入按钮类 |
| `shape` | round / circle | QPushButton / QToolButton |
| `error` | true / false | QLineEdit（LineEdit.set_error 封装） |
| `status` | success / warning / error | QProgressBar（ProgressBar.set_status 封装） |
| `role` | secondary / tertiary / hint | QLabel（文字降级） |

### 11.3 `size` 属性冲突说明（重要）

`size` 是 QWidget 的内置 `Q_PROPERTY`（读写窗口尺寸的 `QSize`），对其调用 `setProperty("size", "sm")` 会类型转换失败，**不会**生成动态属性，因此 QSS 选择器 `[size="sm"]` 在 Qt 中永远命中不了。

约定做法：

- 一律使用 `set_property(widget, "size", v)`，内部自动改写为 `uiksize` 动态属性；
- 全局 QSS 同时输出 `[size="..."]` 与 `[uiksize="..."]` 两组选择器（前者兑现 SPEC 契约文本，后者是实际生效路径）；
- 组件的 `size=` 构造参数与 `set_size()` 方法均已走该映射，业务代码无需感知。

### 11.4 主题感知自绘约定

- QSS 表达不了的（圆弧、进度环、星级、时间轴），在 `paintEvent` 中用 `T("color.xxx")` 取色绘制；
- 在构造函数中把 `ThemeManager.instance().theme_changed` 连接到控件的绑定方法，随接收者销毁自动断开。若必须用闭包捕获控件，销毁时要解除对应的连接。
- 自绘禁用态必须检测 `isEnabled()` 并切换为 `text.disabled`；
- `T()` 取的是「当前主题」令牌，主题切换后 QSS 由 `ThemeManager.set_mode()` 自动重建并设置到 QApplication，无需业务代码干预。

### 11.5 应用级换肤与下拉列表

首次应用主题时安装 Fusion，随后在同一基础风格上切换调色板和全局 QSS。已初始化的控件按父子顺序更新。未初始化控件由 Qt 在首次显示前应用当前样式。独立窗口和可见弹层单独刷新，关闭的菜单和列表随所属控件处理。界面字体在全局样式就绪后应用，避免单独打开的菜单使用不同字族。

仅手册页面栈主动挂起的隐藏页可合并刷新。同一页面多次换肤后，在重新显示前应用最新样式。Markdown、示例高亮、编辑器和部分有局部 QSS 的组件按接收者合并回调。待刷新的接收者使用弱引用，已销毁的对象不再调用。普通应用中未挂起的隐藏控件仍同步收到样式变化。

下拉框列表的圆角、内边距与行高由全局 `QComboBox QAbstractItemView` 和 `::item` 规则控制。构造时不要为设置圆角提前创建 `view()` 并写入局部样式，否则 Qt 可能按尚未应用主题的字体缓存行距。默认下拉列表行高下限为 26px，菜单操作项默认为 28px。应用密度档后，两者的下限均由 `DENSITY_PROFILES` 的 `row_height` 决定。实际高度还须容纳当前字体，禁用或危险操作的命中区域与普通操作保持一致。
