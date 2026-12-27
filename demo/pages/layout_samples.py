# -*- coding: utf-8 -*-
"""多个预设与回归用例共用的 Demo 导航、插图和流式对话素材。"""

# ---------------------------------------------------------------------------
# 侧边栏布局
# ---------------------------------------------------------------------------

#: 导航项示例：（图标名, 文本），图标取自 InstructionX_UIKit.icons
SIDEBAR_NAV_ITEMS = (
    ("home", "首页"),
    ("component", "组件"),
    ("stats-report", "图表"),
    ("view-grid", "布局"),
    ("play", "动画"),
    ("settings", "设置"),
)


# ---------------------------------------------------------------------------
# 瀑布流
# ---------------------------------------------------------------------------

#: 示例卡片：（标题, 色块令牌, 内容量档位 2-6, 元信息）
WATERFALL_ITEMS = tuple(
    (title, key, ratio, f"作品 {i + 1:02d} · 演示")
    for i, (title, key, ratio) in enumerate((
        ("山间晨雾", "color.primary.subtle", 3),
        ("松湖倒影", "color.success.subtle", 5),
        ("暖色丘陵", "color.warning.subtle", 2),
        ("林间星夜", "color.danger.subtle", 4),
        ("雪山镜湖", "color.primary.subtle", 6),
        ("茶山日出", "color.success.subtle", 3),
        ("秋日林地", "color.warning.subtle", 5),
        ("海边日落", "color.danger.subtle", 2),
        ("星空之下", "color.primary.subtle", 4),
        ("森林小径", "color.success.subtle", 6),
        ("夕照湖面", "color.warning.subtle", 3),
        ("红土高原", "color.danger.subtle", 5),
    ))
)

# ---------------------------------------------------------------------------
# 流式对话
# ---------------------------------------------------------------------------

#: 初次打开给出可立即尝试的步骤，更多格式从插入菜单按需追加。
CHAT_MESSAGES = [
    {"role": "user", "content": "怎样让回复逐段显示？"},
    {"role": "assistant", "info": "本机示例",
     "content": "**先创建一条消息，再持续追加。**\n\n"
                "用 `add_message()` 取得索引，每收到一段文字就调用 "
                "`append_to_message()`。最后调用 `finish_message()` 结束计时。\n\n"
                "现在可以发送一条消息，或从上方菜单插入表格、公式和流程图。"},
]

CHAT_STREAM_REPLY = (
    "消息已收到。你正在看到由 **本机定时器** 分段送达的示例回复。\n\n"
    "每隔 50 毫秒发送一段文字，所有片段共用一个消息索引。"
    "上翻可以暂停自动跟随，滚回底部就能继续跟随。\n\n"
    "试一下下方的「重新生成」或「继续生成」，观察同一条消息怎样更新。"
)

CHAT_TOPICS = ("列表和代码", "表格", "数学公式", "Mermaid 流程图", "标题和引用")

#: 覆盖 MarkdownView 全部特性：六级标题、行内样式、三类列表、引用、
#: 分割线、表格、代码围栏、行内 / 块级公式、Mermaid 图、链接。
CHAT_FORMATS = [
    {"role": "user", "content": "这个 UI Kit 的 Markdown 组件支持哪些语法？"},
    {"role": "assistant",
     "content": "**MarkdownView** 基于 Qt 内置引擎，支持：\n\n"
                "- 标题、**加粗**、*斜体*、~~删除线~~\n"
                "- 有序 / 无序 / 任务列表\n"
                "- `行内代码` 与代码围栏\n"
                "- 表格、引用、分割线、链接\n\n"
                "```python\nfrom InstructionX_UIKit.components import MarkdownView\n\n"
                "view = MarkdownView(\"# 你好\")\n```"},
    {"role": "user", "content": "代码块会做语法高亮吗？"},
    {"role": "assistant",
     "content": "不会。代码块文字颜色与正文一致，仅以等宽字族和底色区分。\n\n"
                "| 特性 | 状态 |\n|------|------|\n"
                "| 语法高亮 | 不支持 |\n| 等宽字族 | 支持 |\n| 底色 | `bg.subtle` 令牌 |"},
    {"role": "user", "content": "能渲染数学公式吗？"},
    {"role": "assistant",
     "content": "可以，支持 LaTeX 语法。行内公式如 $E=mc^2$，块级公式：\n\n"
                "$$\\frac{-b \\pm \\sqrt{b^2-4ac}}{2a}$$\n\n"
                "公式由 matplotlib mathtext 后台异步渲染并缓存，"
                "再次出现相同公式时可复用缓存。"},
    {"role": "user", "content": "能画 Mermaid 图吗？"},
    {"role": "assistant",
     "content": "可以。使用随包分发的 mermaid.js 和 WebEngine 时，"
                "可以**拖动平移、Ctrl+滚轮缩放**，"
                "右上角工具条支持放大 / 缩小 / 复位 / 适宽。\n\n"
                "```mermaid\nflowchart LR\n"
                "    A[用户提问] --> B{理解意图}\n"
                "    B -- 明确 --> C[检索知识库]\n"
                "    B -- 模糊 --> D[请求澄清]\n"
                "    C --> E[生成回答]\n"
                "    D --> E\n```\n\n"
                "时序图同样支持：\n\n"
                "```mermaid\nsequenceDiagram\n"
                "    participant U as 用户\n"
                "    participant A as 助手\n"
                "    U->>A: 发送问题\n"
                "    A->>A: 推理与检索\n"
                "    A-->>U: 流式返回回答\n```"},
    {"role": "user", "content": "剩下的格式一口气展示一下吧。"},
    {"role": "assistant",
     "content": "下面是标题、引用、分割线和链接。\n\n"
                "## 标题层级\n\n"
                "支持 `#` 至 `######` 六级标题，正文段落自动换行。\n\n"
                "### 引用与分割线\n\n"
                "> 引用块使用次级文字颜色，\n> 可以跨越多行。\n\n"
                "---\n\n"
                "### 嵌套与任务列表\n\n"
                "- 水果\n  - 苹果\n  - 香蕉\n"
                "- [x] 已完成事项\n- [ ] 待办事项\n\n"
                "### 链接\n\n"
                "项目仓库：[InstructionX_UIKit]"
                "(https://github.com/KKPIP-Tech/InstructionX_UIKit)，"
                "点击链接时发射 `linkActivated` 信号。\n\n"
                "> 提示：脚注、内嵌 HTML 与网络图片不在支持之列。"},
]

#: 流式回复演示文本（演示页用 QTimer 逐段追加）；
#: 覆盖行内样式、列表、引用、表格、代码围栏、行内 / 块级公式与
#: Mermaid 图——流式路径同样展示 MarkdownView 的全部渲染能力。
CHAT_FORMAT_STREAM = (
    "好的，这是一次**全格式流式输出**演示：\n\n"
    "1. 调用方收到 token 后调用 `append_to_message(index, chunk)`；\n"
    "2. 布局自动增长气泡高度并跟随滚动；\n"
    "3. 用户上翻阅读历史时不会被打断。\n\n"
    "> 布局本身不承载任何 AI 逻辑，消息数据完全由调用方驱动。\n\n"
    "流式途中也能实时渲染行内公式 $e^{i\\pi}+1=0$ 与块级公式：\n\n"
    "$$\\int_{-\\infty}^{\\infty} e^{-x^2} dx = \\sqrt{\\pi}$$\n\n"
    "以及表格：\n\n"
    "| 阶段 | 状态 |\n|------|------|\n"
    "| 接收 token | 进行中 |\n| 渲染 | 实时 |\n\n"
    "代码围栏在闭合前按纯文本降级显示，闭合后重排：\n\n"
    "```python\nreply = \"\"\nfor token in stream:\n"
    "    reply += token\n    view.append_markdown(token)\n```\n\n"
    "Mermaid 图同理，围栏闭合后异步渲染并就位：\n\n"
    "```mermaid\nflowchart LR\n"
    "    T[token 流] --> P[增量解析]\n"
    "    P --> R[实时渲染]\n```\n\n"
    "流式输出结束，感谢观看。"
)

#: 「继续生成」演示文本：接到 continueRequested 信号后向原消息追加
CHAT_STREAM_CONTINUE = (
    "\n\n**（继续生成）** 补充说明：操作条的复制 / 删除 / 编辑由布局直接执行，"
    "重新生成 / 继续生成仅发射 `regenerateRequested` / `continueRequested` "
    "信号，具体行为完全由调用方决定。"
)
