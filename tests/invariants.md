# 不变量与回归测试

日常回归在 `uniform_test` 分支的仓库根目录运行，合并后可在 `test` 复测。沿用 Python 3.14、PySide6 6.12.0 和当前虚拟环境。日常回归独立启动，无需下载交接包或访问在线服务。另有[形式化核验](formal/README.md)使用本机 Lean 4.24.0，需单独运行。

## 选择检查范围

| 用途 | Windows PowerShell 命令 | 判断依据 |
| --- | --- | --- |
| 快速检查 | `& .venv\Scripts\python.exe tests/run_invariants.py` | 执行 `test_invariant_*.py`，按可用逻辑核心数并行 |
| 无样本的全量回归 | `& .venv\Scripts\python.exe tests/run_invariants.py --full --no-samples` | 全部独立脚本，医疗与空间样本使用空目录 |
| 复用本机样本 | `& .venv\Scripts\python.exe tests/run_invariants.py --full` | 已有完整输入按原读取流程检查，缺件按各脚本的约定走小型测试输入 |
| 不接受任何跳过或已知失败 | `& .venv\Scripts\python.exe tests/run_invariants.py --strict` | 同一快速范围，已知失败、整项或内部跳过、未验证和静默退出均令命令失败 |
| 重放修复前的输入 | `& .venv\Scripts\python.exe tests/test_invariant_known.py --strict` | 12 个常规断言，含 20,001 次替换和一次撤销 |
| 单独调查一次换源 | `& .venv\Scripts\python.exe tests/test_invariant_source_orders.py SourceOrders.test_orders` | 出错时查看组件名和完整事件次序 |

Linux 可换用 `.venv/bin/python`，按当前环境设置 `QT_QPA_FONTDIR`，或传入 `--font-dir`。全量回归以 `offscreen` 作为默认平台，历史 Canvas 脚本仍有自行选择桌面平台的情况。无显示器的 Linux 按已有工作流使用 `xvfb-run -a` 提供显示环境。已有 CI 入口仍是 [tools/run_test_wall.py](../tools/run_test_wall.py)。新入口调用同一个并行运行器并独立核查结果。离屏与实窗脚本超时后保留已输出的日志并记录退出码 124。Windows 按测试进程的 PID 清理启动器及其子进程，Linux 在独立会话中回收该脚本的进程组。不会触发远程任务。仅局部复测需要控制并发时使用 `-j 1` 等参数。不要设置 `PYTHONOPTIMIZE` 或使用 `-O`，它们会移除原有脚本中的断言。

全量执行时，亮暗主题各分成三组逐页比较，分组和其他脚本共用同一批并行名额。独立脚本默认按进程可用的逻辑核心数并发。同时自行启用原生图形设备的脚本最多运行两个，三个调用系统视频编解码器的脚本依次运行。设备忙时优先启动不占用该设备的任务。调度顺序可以变化，报告仍按发现顺序列出，每项只执行一次。使用 `-j 1` 可按原始顺序复查。

默认以离屏插件执行，每次在 `temp/invariant-runs/` 下创建独立目录。入口不继承图鉴筛选、图鉴证据目录及 `UIKIT_REAL`。使用 `--no-samples` 时只调整子进程环境，解除可选的影片、ECG、WS/T、DCMTK 和空间负载路径。如已明确要求机构变体或独立分割读取器，请另开一次有样本运行。已有图像、输入和用户环境不需要移动。具体格式见[医疗测试说明](medical-inputs.md)。

### 让少数脚本独占运行

若系统编解码器、网页渲染进程或可用内存成为瓶颈，可以单独指定需要独占的脚本。下面的命令先让主题切换、视频读取和画廊逐个执行，其余脚本最多四路并发。

```powershell
$py = ".venv/Scripts/python.exe"
& $py tests/run_invariants.py --full --no-samples -j 4 `
    --exclusive test_theme_refresh.py `
    --exclusive test_medical_video_reader.py `
    --exclusive test_gallery.py
```

- `tools/run_test_wall.py` 和 `tests/run_invariants.py` 均可重复传入 `--exclusive`。每次使用当前范围内的完整文件名。拼错、重名或超出范围都会报错。指定 `test_visual_compat.py` 会让亮暗六个分组逐个独占执行，保留全部页面和每组的超时。
- 多路执行时，独占脚本按参数顺序先运行。单路和 `tools/run_test_wall.py --fail-fast` 保持原发现顺序。独占只约束本次调度的脚本，不能阻止其他终端或应用同时占用设备。
- 指定独占时，`summary.json` 和 `audit.json` 保留 `exclusive` 清单。核对程序会从日志检查独占项是否与其他任务重叠、在途数是否超过声明的上限。任何任务失败仍会令本轮返回非零状态。复验会生成新目录，保留原失败记录。

## 阅读证据

- `summary.json` 来自原运行器，记录脚本任务、独立退出码、超时和整项跳过。`test_visual_compat.py` 每个主题按导航顺序交错分为 3 组，在全局并发上限内调度。6 组分别记录退出码、完整目录和实际页面。`audit.json` 的 `visual_pages` 按原顺序汇总亮暗结果，缺页、重复、主题或等待时间不符时拒绝通过。直接运行原脚本仍可按完整主题或 `--pages` 选页。
- `wall.log` 保留调度、启动、输出、超时和结束记录。子进程并行启动，按实际完成顺序写入输出块。
- `audit.json` 交叉核对发现清单、调度总数、任务名称、耗时、返回值和超时。检查 `issues`、`failed`、`skipped` 和 `notices`。`evidence` 包含两份原始文件的 SHA-256 摘要，补测前请保留原始字节和本轮目录结构。若执行中断或日志破损，原始文件仍保留，核对文件可能没有生成。
- `unittest.ran` 仅统计日志明确报告的用例方法，包含跳过和预期失败。一个方法可以检查许多参数组合，也可以有多个跳过的子用例。手写 `check`、`case` 和裸断言不按方法估算，不把脚本数或循环数当作项目总用例数。
- 返回值 0 表示当前模式未发现新增失败。1 表示脚本失败、日志暴露静默异常，或严格模式遇到未覆盖项目。2 表示配置、证据或执行范围错误。没有任何输出也会列入提醒。通过不代表所有外部条件已经满足。
- 将日志带到相同检出版本，可用 `python tests/wall_report.py 路径/summary.json 路径/wall.log --expect-pattern "test_*.py" --strict` 复核。专项换成 `"test_invariant_*.py"`。去掉 `--expect-pattern` 仅核对两份证据自身的一致性。支持 UTF-8、带 BOM 的 UTF-8 和 UTF-16。

## 重要判据

| 测试入口 | 输入和观察结果 |
| --- | --- |
| [接口快照](test_api_compat.py)与[破坏性对照](test_invariant_api.py) | 使用固定的 949b728 快照，核对 248 个导出项、函数及方法签名、信号、属性、基类和明确的可选扩展。用进程内临时替身验证改名、隐藏导出与错误类型能被识别。 |
| [撤销历史](test_invariant_history.py)与[文件写入](test_invariant_layout_store.py) | 三种容量、五种操作、每条四步，共 1,875 条路径。每步对照独立的完整版本序列。用临时目录重读实际字节，检查写半途失败、替换受阻、重试和面板隔离。 |
| [换源](test_invariant_source_orders.py)与[后台投递](test_invariant_worker.py) | A → B → A 的三次选择顺序固定，每个回复只能在本次请求后出现。15 种可行次序加 1 种已入队未消费的情形，分别在图表、视频、空间和波形执行。核对实际内容、版本和销毁后的拒收。 |
| [图表采样](test_invariant_chart_data.py)与[收件箱](test_invariant_chart_inbox.py) | 由原始点反向求像素列，比较极值、原始索引与顺序。八点输入全部 128 种批次切分乘六种容量。五包在两种模式下的 240 条顺序，与最长连续前缀对照。 |
| [数据模型](test_invariant_data_model.py)与[蓝图](test_invariant_blueprint.py) | Qt 模型检查器、代理映射、持久索引、选中记录身份以及批量异常后的重试。蓝图混选删除覆盖四个节点和四条边的 256 个子集，核对撤销后序列化结果。 |
| [输入](test_invariant_actions.py)、[编辑器](test_invariant_editor.py)与[命令](test_invariant_commands.py) | 长按 0、799、800、801 毫秒及取消，输入法预编辑、重复键、工具换绑。以 UTF-16 位置核对组合字符和扩展汉字的 63 组多光标操作。真实按键只发往测试控件。 |
| [调用链与任务流](test_invariant_progress.py)、[布局](test_invariant_responsive.py)与[语言](test_invariant_locale.py) | 手算叶子费用和词元，交叉检查分批追加与拒绝重试。跨四个断点反复改变三类布局，检查控件几何、顺序、选区与释放。换父级和语言后核对读屏名称及宿主草稿。 |
| [时间与回执](test_invariant_media_time.py)和[仪表](test_invariant_intents.py) | 保留有理数帧时钟，覆盖倒播、冻结、不等间隔取帧、144 种媒体回执交错和 360 种调谐应答次序。核对旧请求、同步确认和会话切换。 |
| [缩略图](test_medical_series.py)、[标注](test_medical_annotation.py)与[回送](test_medical_reply.py) | 控制真实线程池，先确认新图进入缓存再放行旧图。面积极值、均值和标准差对照合成原图切片。销毁后由仍存活的接收者发尾标记，证明界面已处理排队事件。 |

### 事件循环

[实窗步骤](perf/event_scenario.py)的生成器给出下一步的等待毫秒数。关闭最后一个测试窗口后，仍要核对销毁与恢复。生成器可以返回非零结果，显式调用 `app.exit` 的非零退出也要保留。[执行器自测](test_invariant_events.py)涵盖关窗后未完成步骤、提前中止、错误退出和场景间定时器泄漏。

### 新增用例时

1. 写明宿主输入和公开承诺。先验证正常输入确实改变了可观察结果，再检查错误输入没有污染后续状态。
2. 选独立判据。优先重读输出、核对源像素、用小数据朴素计算或版本快照，不把同一生产函数调用两次当作期望值。
3. 区分实际可达的事件与模型假设。把原生输入独立送回模型，保留模型拒绝的真实操作。人工构造的非法组合单独作为对照。报告最短失败前缀、初始值、可复现次序和搜索上限。超时用于限制等待，成功由真实信号、像素、版本或状态决定。
4. 工作线程异常要传回测试线程，可使用 [in_worker](./_worker.py)。它不处理 GUI 事件，仅用于不需要界面线程应答的生产者。Qt 回调使用 [checked_callbacks](perf/qt_window_check.py)。在清理路径放行屏障、等待工作结束、释放控件。
5. 对脚本项、子用例和实际输入组合分别计数。涉及窗口或设备的回归，用原生脚本另行核验。不要以离屏耗时、提交信号或一次桌面运行代替 4K 帧率验收。

## 从反例到常规回归

[原始反例入口](test_invariant_known.py)保留 12 个普通断言，包括 20,001 次替换后一次撤销。运行时无需添加任何选项，旧命令中的 `--strict` 仍可使用。要定位单个问题，可以执行 `python tests/test_invariant_known.py Outstanding.test_overlapping_saves`。测试直接检查公开行为，不使用 `expectedFailure` 豁免原故障。

| 用例（省略 test_） | 原始输入与当前要求 |
| --- | --- |
| `adjacent_file` | 先建 `work.json.tmp`，保存 `work.json` 时保留相邻文件的全部字节。 |
| `overlapping_saves` | 让[两位写入者](./_layout_interleaving.py)同时到达替换边界，依次放行并读回。成功返回的写入者只能发布自己的内容，清理不得删除另一位仍在使用的文件。 |
| `history_limit` | 执行两次、撤销一次、容量从 3 变为 1、再撤销。各栈分别保留最近的记录。另有 270 组改变容量和方向的回放，丢弃的记录不能在扩容后复活。 |
| `equivalent_shortcuts` | `Ctrl+Shift+K` 和 `Shift+Ctrl+K` 经 Qt 解析后等价。报告冲突、停用双方，解除冲突后恢复可用者。 |
| `boolean_version`、`fractional_version`、`overflow_version` | 对 `true`、`1.5`、`1e999` 返回可检查的版本诊断，同时保留原有整数字符串和整数值兼容路径。 |
| `migration_future`、`overflow_panel` | 迁移回调越过支持的版本须拒绝。单个面板坐标溢出则隔离该面板，保留相邻有效内容。 |
| `search_lines`、`search_count`、`full_edit_and_undo` | 核对第 2,001 个命中所在行、全文总数、所有替换和单次撤销。另按真实光标定位检查文末留白、折行、双向文字及横移后可见的命中。 |

[主动搜索回放](test_invariant_discovery.py)另查添加快捷键的信号内禁用命令、两个写入者交错清理和断流回调同步恢复。直接运行 `python tests/test_invariant_discovery.py --strict` 还会等待 Qt 的真实定时器。完整搜索、修复证明、双向回放及负对照见 [Lean 模型与反例](formal/README.md)。资源包装退役的回归来自实窗诊断。它也通过 Lean 搜索和实测双向核对，单独统计。四项都可以在没有外部数据的环境中执行。

## 多屏图像对照

- [图表父子视口](test_chart_parent_paint.py)分别核对原始帧缓冲、子视口抓图、父窗口合成和独立矢量绘制。逻辑尺寸乘缩放比例不是整数时，按实际物理范围绘制矢量对照，另按父窗口的逻辑目标矩形核对合成。保留历史字体、原像素文件和既有阈值。
- [雷达](test_instrument_echo_native.py)在显示后核对目标屏幕、尺寸和大视口条件。[声呐](test_instrument_sonar_native.py)按各屏幕缩放逐像素对照纹理，离屏另测非零原点、单像素与末行末列。[视景](test_instrument_vision_native.py)除整图差异外逐边检查平视显示器，覆盖小窗、隐藏后恢复、主题与设备回退。
- 同一台机器上的每种屏幕缩放选一块屏幕分别开窗。此项核对窗口所在屏幕及最终像素，跨屏拖动中的连续变化需要额外验证。

## Windows 实窗补测

全量离屏命令首行会打印证据目录。保持相同的提交、工作区状态、Python、系统和 Qt 环境，把该目录传给[补测入口](run_desktop_checks.py)。建议在干净检出上执行，运行期间不要改动代码。目录名按实际输出填写。

```powershell
$py = ".venv\Scripts\python.exe"
$run = "temp/invariant-runs/本次目录名"
& $py tests/run_desktop_checks.py $run --list
& $py tests/run_desktop_checks.py $run
```

预览会复核原始记录，不创建窗口。实际运行只选择已登记且本轮有跳过或提醒的桌面脚本，额外检查图表悬停与重连。蓝图拖动和三个 Mermaid 脚本启用 `--client`。默认按可用逻辑核心数同时运行最多 4 个独立实窗。多个进程共用显卡。只让已核对过的无焦点窗口并发，各自读取 Qt 视口或自己的 Win32 客户区。所有并发进程退出后，再逐一检查焦点、最小化、动画计时、独立 Mermaid 应用退出、4K 覆盖和大样本展墙等场景。新脚本默认单独执行。用 `--list` 先核对分组，`-j N` 指定独立窗口的并行上限，`-j 1` 复现原始顺序。离屏全量保持按可用逻辑核心数并行。

每次调度按完成次序报告进度，汇总按原计划排列。`desktop.json` 中的 `jobs`、`shared`、`exclusive` 和 `elapsed_seconds` 分别记录并行上限、两组任务及实际总耗时。并行时不能把所有脚本的耗时相加当作总耗时。失败仍保留，后续复跑使用新目录。子进程使用独立临时目录，独立保存 `process.log` 和 `result.json`，七组图表逐条检查[覆盖范围与截图](./_chart_evidence.py)。用新建的 `desktop-*/desktop.json` 查看本轮的失败和 `remaining`，不要把结果直接加到原始通过数上。图鉴和悬停记录包含写盘前的 RGBA 摘要和尺寸。核对时重新解码 PNG，检查错图、空白和同图复用。客户区取样与 Qt 事件注入不能证明物理鼠标或显示器实际呈现的效果。

- 默认补测还包含工作台在各屏幕的布局、空间视图设备与时间轴，以及单独设置 `UIKIT_REAL=1` 的图表 RHI 和父级合成。时间轴先比对局部更新与完整重画，再从完整帧重放同一区域。两次相同裁剪必须逐像素一致。只有非整数缩放的裁剪边缘可出现单级 RGB 舍入，透明度和其他位置必须相同。
- 有物理 3840×2160 屏幕可加 `--uhd`，用细杆、阶梯和斜边检查点云覆盖与细化后的还原。仅核对图像，不统计 FPS。采集前，`uniform_test` 应合入 `uniform_style`，`test` 应合入 `dev`。采集工具核对当前分支对应的提交关系，并确认两个提交在 `tests/` 以外的内容一致。
- 本机有完整测站、多件展品时，在有样本的全量报告上加 `--spatial-samples`。保持同一 `UIKIT_SPATIAL_DATA` 路径。与 `--uhd` 可以同时使用。缺件会单列，显式要求的检查有跳过即失败。
- Windows 无障碍信息单独执行 `python tests/test_spatial_accessible.py --desktop --out temp/本次新目录/uia.json`。只检查测试进程的窗口，按中英文核对 Qt 名称、完整描述及系统可聚焦状态。客户端返回、主进程退出码和诊断日志分别记录。打开 `-X faulthandler` 时，系统接口调用曾在普通 Qt 按钮与空间视图上均留下 Windows 异常码，即使读取成功也应保留记录，不把它当成实际读屏输出。

## 共享检出目录与历史像素

- 全量回归需要能绘制中文的系统字体和包含 `59db27c` 的本地 Git 历史。Linux 上可用 `fc-list :lang=zh` 核查，与 CI 对齐时使用 Noto CJK。只设置西文字体目录不能保证 Qt 找到中文字形。动画脚本发现缺字直接报错。
- [动画参考](perf/animation_reference.py)从固定提交读取并校验五份源文件。在当前系统用旧字体策略和 MiSans 分别重绘六帧，逐像素核对。旧的 `temp/animation_resources_baseline` 与 `temp/animation_misans_baseline` 是 Windows 本地附加对照。Linux 自动找带 `_linux` 后缀的同级目录。显式传给 [动画脚本](test_animation_resources.py) 的 `--baseline 目录` 仍按原路径检查当前字体，不会跳过差异。不要拿待测输出覆盖历史基准。
- [折线脚本](test_perf_line.py)核对同一 DPR 的成图与参考，还直接在折线和空值间隔取样。可选历史图 `tests/shots/perf/line_stable_before.png` 在 Linux 对应 `line_stable_before_linux.png`。其他平台按 `sys.platform` 命名。不同平台的字体光栅化差异不应用放宽像素阈值解决。
- 在 WSL 运行时，临时目录使用 Linux 文件系统，例如 `TMPDIR=/tmp`。跨文件系统挂载可能让多文件读取超过宿主时限。先看失败进程的日志，再在相同输入下单独复现，保留首次结果。避免 Windows 和 Linux 同时向相同截图目录写入。

## Linux 图形会话补测

在有显示器或虚拟显示的 X11 会话运行以下命令。使用同一份锁定依赖，保留 Qt 自行选择的图形 API。两个脚本从离屏运行时会整项跳过。单独运行时可用 `IX_CHART_EVIDENCE` 将三张窗口图保存到本轮专用目录。

```bash
QT_QPA_PLATFORM=xcb .venv/bin/python tests/test_rhi_startup.py
QT_QPA_PLATFORM=xcb .venv/bin/python tests/test_canvas_default_pages.py
```

在 Linux 的 Qt XCB 插件下，[客户区读取](perf/native_screen.py)借用当前进程的 Qt 连接，直接请求本次窗口的真彩色图像。某些合成环境的屏幕截图可能全黑。遇到未显示的窗口或不支持的像素格式要报告失败，不能用主动重绘冒充已显示的画面。Wayland 的读屏权限与窗口读回能力需要另行确认。

[蓝图缓存](test_canvas_blueprint_cache.py)和[同窗绘制次数](test_canvas_frame_pacing.py)会自行切换到真实图形平台。仅为这些检查的无焦点 X11 窗口设置 `X11BypassWindowManagerHint`，避免其他进程引起失焦和额外重绘。管理器手势和前台操作仍需在正常窗口另测。每次同窗缩放，图表和蓝图各只能画一次新尺寸。中键和右键的平移都检查两条路径。保持按住时，缩放防抖结束后仍要显示平移画面。定向发送失焦事件后，计时器和手势应结束，位置与失焦前相同，迟到的松手不能移动画布。最后用已提交的落点和手势资源释放情况核验结束状态。

[缩放测试](test_canvas_resize.py)先等真实目标尺寸的画面提交，再比较图表和蓝图各自的连续缩放结果与全质量参考图。主动缩放窗口之后，X11 可能仍处于上一个尺寸。窗口组合测试在有限时间内等待 Qt 和 X11 的物理尺寸一致，并核对保存的四张图。尺寸未同步、客户区读取错误、空图与纯色都要失败。该功能检查不计作性能达标。

[默认画布检查](test_canvas_default_pages.py)在有限时间内等待实际画面和当前页面对应。核对物理尺寸、绘图区内两条不同颜色的折线、编辑画布和命名空间画布上的引脚文字及其底色，写盘后重读 PNG。超时时可查看同目录中的 `*_failed.png`。在[反例检查](test_invariant_chart_evidence.py)中保留纯色、透明、裁剪错误、标签丢失和只剩图例等对照。

## 数据与页面

- [样本目录检查](test_invariant_sample_roots.py)同时核对空目录和指定目录。页面验证与使用手册也必须尊重这些路径。用 [test_visual_compat.py](test_visual_compat.py) 的 `--pages` 选页时，[导航检查](test_invariant_pages.py)要求名称都存在、非空且不重复，并检查切换后实际显示的页面。
- [空间分页](test_invariant_spatial.py)生成两个编号不连续的测站，合计 65,544 点，核对跨块行号、换站后身份和取消。已有本机公开数据时，把 `UIKIT_SPATIAL_DATA` 指向空间数据根目录，分别执行 `python tests/test_spatial_data.py --full` 和 `python tests/test_spatial_gallery.py --full`。两次全读分别遍历测站和 PLY 文件。允许使用本地 `.spatial-cache`，不要提交缓存。只跑默认命令会标记尚未读取的部分。
- 在 Windows 图形会话另跑 `python tests/test_spatial_gallery_demo.py --desktop` 和 `python tests/test_spatial_wall.py --desktop --out temp/本次新目录`。展墙会逐件检查同一帧的可见像素。没有对应输入时保留生成样本的检查，并标记缺少的公开数据。
- 常规展墙测试使用解释器自动回收，实窗补测在同一进程连续开关八次小型展墙，再核对可用的公开展墙。单独复测可将 `UIKIT_SPATIAL_DATA` 指向空目录，执行 `python -X faulthandler tests/test_spatial_wall.py --desktop --cycles 8`，再加 `--gui-gc` 对照逐窗界面线程回收。每次均需通过，异常退出时保留日志、退出码和最近一轮窗口序号。资源的旧包装失效及相邻块隔离另由 `test_invariant_discovery.py` 和 `Handles` 的双向回放核对。

## 原生图表和缩放

在 Windows 图形桌面、仓库根目录另开 PowerShell 会话执行。窗口有机会被遮挡，采集时不要移动测试窗口。原生采集按脚本顺序进行，避免多个窗口抢占同一客户区。以下命令用完整图鉴检查首帧、恢复、悬停、主窗口分类入口和每张图的一项参数变化。

```powershell
$py = ".venv\Scripts\python.exe"
$env:QT_QPA_PLATFORM = "windows"
$env:IX_CHART_KEYS = "all"
$env:IX_RECOVERY_KEYS = "all"
$env:IX_CHART_EVIDENCE = Join-Path $PWD ("temp/charts-" + [guid]::NewGuid().ToString("N"))
foreach ($name in "atlas_native", "atlas_recovery", "atlas_hover", "gallery_native", "gallery_features_native") {
    & $py "tests/test_chart_$name.py"
    if ($LASTEXITCODE -ne 0) { throw "图表检查失败 $name" }
}
```

`IX_CHART_KEYS` 和 `IX_RECOVERY_KEYS` 也可用空格分隔的图名。未设置时主窗口采用默认抽查，图鉴遍历全部。显式空值、重复、混用 `all` 和图名或含拼写错误都会失败。双视口示例要检查两张图。动画节拍另用 `test_chart_atlas_motion.py`，保留默认 11 个示例的 30 和 60 两档或通过 `IX_MOTION_KEYS` 选择。动作脚本验证更新与绘制提交，不给出外部显示器实显结论。

检查高分屏可在独立离屏会话依次设置 `QT_SCALE_FACTOR` 为 `1`、`1.25`、`1.5`、`1.75`、`2`，每档单独运行 `tests/test_fix_f2.py` 和 `tests/test_fix_inputs.py`。以日志实际 DPR 为准。截图写入固定路径，跨档不要并发写同一截图。历史对照工件缺失时仍检查当前字宽、墨迹、气泡填色和箭头接缝，单独标记缺少的对照。缩放仿真不能代表跨物理屏幕拖动。
