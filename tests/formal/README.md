# Lean 模型与反例

在 `uniform_test` 的仓库根目录运行。日常 [Python 回归](../invariants.md) 不依赖 Lean。下面三条命令会实际执行 Lean 4.24.0，分别验证模型与实现的对应关系、主动搜索反例和检验断言的辨别能力。运行器不安装工具链，不接触生产数据，也不触发远程任务。

## 本机执行

使用项目锁定的 Python、PySide6 和本机已有的 Lean。可用 `--lean` 明确指定可执行文件，或设置 `UIKIT_LEAN`。未指定时优先查找仓库内 `temp/lean-verification/lean-4.24.0-windows/bin/lean.exe` 或 Linux 对应路径，再按 PATH 查找 `lean`。若使用 elan，请预先配置正确版本。

```powershell
$py = ".venv\Scripts\python.exe"
& $py tests/run_lean.py
& $py tests/run_discovery.py
& $py tests/run_lean_controls.py
```

Linux 改用 `.venv/bin/python`。每条命令创建独立的 `temp/lean-runs/` 子目录。退出码非零时先保留该目录，打开 `summary.json`，再查具体模型的日志。不要在验证途中切换分支或修改受检文件。只运行审阅过的 Python 和 Lean 源码。

三个入口都接受 `-j N` 或 `--jobs N`。默认按可用逻辑核心数并行，最多同时运行所选模型的数量。各模型在独立进程的主线程处理 Qt，单个模型内仍按原来的因果顺序完成观察、证明和回放。使用 `-j 1` 可以按原顺序排查。父进程逐项保存结果，单个模型报错时保留其他模型的证据。`run_lean.py` 和 `run_discovery.py` 的汇总还记录选择范围、并发上限和总耗时。

- 复查部分模型可用 `python tests/run_lean.py --model History --model Editor`。兼容选项 `--allow-known` 不豁免失败。
- 单独复查主动搜索可用 `python tests/run_discovery.py --model Callbacks`。默认使用[随测试保存的搜索器](../discovery/engine/)。可用 `--skill 路径` 指向另一个已审阅的 check-invariants 目录，比较两份搜索器的结果。无需本机代理配置。
- 只查一个负对照可用 `python tests/run_lean_controls.py --model Chart`。全量负对照支持 `-j` 指定并行数。

## 主动搜索如何暴露缺陷

[独立搜索入口](../run_discovery.py)先装入修复前的状态转移和产品契约，不读取任何 Qt 回放样本或已知操作序列。Lean 在最多六步的范围内按广度搜索，使用完整状态去重。找到候选后另起 Lean 进程，验证可达性及违规事实 `violationFound`，再证明更短的轨迹都没有触犯该判据 `smallerSafe`。最短性限于所选模型、初态和动作粒度。

| 模型 | 搜索得到的触发路径 | 实现侧的独立检查 |
| --- | --- | --- |
| [Callbacks](../discovery/Callbacks.lean) | 添加 A 时停用 A，再刷新绑定 | 实际投递按键，核对注册表、有效的 Qt 快捷键数、歧义和关闭后残留 |
| [Publishing](../discovery/Publishing.lean) | 甲写完、甲替换、乙写完、甲清理 | 两线程在独立目录真实写入和替换，核对落盘内容和两位写入者的完成结果，覆盖全部 20 种保序交错 |
| [Notification](../discovery/Notification.lean) | 收到数据、启用自动恢复、断流、再次收到数据 | 记录 `stale_changed` 和 `applied`，分别使用受控时间和真实 Qt 定时器，检查同一批次只通知一次 |

前三项首先由 Lean 搜索提出。另一个[资源模型 Handles](../discovery/Handles.lean)来自反方向。实际开关展墙时发现异常退出，排查显示旧资源的 Python 包装可能仍被标为有效。同样用 Lean 从头搜索，最短触发路径为上传 A、丢弃 A。报告的 `origin` 字段区分 `search` 与 `native`，不能把这个已知问题重复计入主动发现。

[资源回放](../discovery/handles.py)使用 Qt 自带的空设备创建真实缓冲和绑定，保留旧包装并只查其有效标记。分别核对换绑、重建、重复释放、相邻块与重新上传。模型中的 `retire` 假设旧包装会在归还时失效，假设本身由原生回放核查。空设备回放无法验证显卡上的释放时机，另行[实窗连续开关展墙](../test_spatial_wall.py)。

上述模型保留了旧缺陷，用于确保搜索仍能发现错误。当前代码回放必须在旧模型的违规点修正行为，且此前所有状态逐步一致。然后以[修复模型](../discovery/repaired/)检查实际执行结果，每个模型的 `Subject.safe` 都需通过归纳证明。搜索到达深度限制、无反例、预算耗尽和归纳证明分别记录。测试会拒绝把耗尽预算算成通过。

快捷键还会额外隐去一次性监听器身份。观察到安装监听器时，四种内部动作都有可能。后续每一步只能接在仍与此前观察相容的状态后面。[多分支核对](../discovery/engine/Alternatives.lean)的 `survives_iff` 证明了这条约束。两条真实路径在第 4 步的绑定完全相同，第 5 步结果不同。保留两条实际路径，单独构造末步互换的负对照，要求在第 5 步准确拒绝。检查记录分别放在 `Callbacks/hidden/observed` 和 `Callbacks/hidden/negative`。

## 既有问题、双向回放和负对照

[双向回放入口](../run_lean.py)先独立运行 Python 场景并保存观察，再将输入以 JSON 发给 Lean。反向执行 Lean 给出的操作，逐步核对真实实现。模型拒绝、前缀缺失、返回值不同和独立判据失败都会留下证据。[清单](obligations.py)逐名核对定理，并锁定 12 项既有问题对应的 16 条回归输入。它们与上面的主动发现路径分开统计。

| 模型 | 检查范围与约束 |
| --- | --- |
| [History](History.lean) | 历史容量、缩容、撤销重做与拒绝后重试。假设命令本身不会重入或先改变外部数据再失败 |
| [Feed](Feed.lean) | 换源、旧回执、保留上一帧、同源倒放和显式消费。保留可见内容不等于重新接受旧输入 |
| [Hold](Hold.lean) | 同一次按下最多确认一次，允许取消后松开、无关按键松开和宿主拦截 |
| [Chart](Chart.lean) | 采样整数分桶、覆盖和端点，另在 Python 中检查实际索引、极值与原始顺序 |
| [Buffer](Buffer.lean) | 环形缓冲的容量、清空与计数。实测包括拆包和读回副本 |
| [Store](Store.lean) | 同目录临时文件、失败回收、相邻文件与并发发布。文件系统错误另在真实入口注入 |
| [Layout](Layout.lean) | 版本类型、迁移进度、越界、单个面板损坏和相邻面板保留 |
| [Binding](Binding.lean) | Qt 解析后的等价按键、冲突与恢复。更复杂的序列和按键投递用真实 Qt 检查 |
| [Editor](Editor.lean) | 简单文本的计数、行标记、全文替换与撤销。正则、输入法、混排高亮和多个光标另做原生回归 |
| [Graph](Graph.lean) | 蓝图混选删除、边的端点、顺序、重复操作及撤销 |
| [Time](Time.lean) | 精确时间映射、锚点、负时间、区间末端和停帧 |
| [Transport](Transport.lean) | 播放回执、重复序号、乱序、部分更新和重试 |
| [Spatial](Spatial.lean) | 点云页内位置、分块、重定位与非连续编号。真实文件及渲染单独验证 |

[负对照入口](../run_lean_controls.py)对每组模型先编译原件，再在临时副本中引入一处确定的语义错误。对应定理必须失败，还要在单独文件中证明具体反例。无关语法错误、工具失效或漏报定理均不能充当成功的负对照。模型和测试程序都不应自动改写已审阅的期望值。

## 如何解释证据

1. 检查 `summary.json` 中的版本、退出码、失败及各模型统计。对照 `native.json` 和 `generated.json` 的首个差异，主动搜索另查 `inputs.json`、`replay.json`、`observed.json` 和每次搜索的 `result.json`。
2. 查看 `axioms.json`、`search-axioms.json` 和实际 Lean 日志。运行器把警告作为错误，拒绝占位证明、额外公理、未经审查的本机求值和缺项。审计允许 Lean 的命题外延、经典选择和商类型公理。
3. 如果模型构造了用户无法完成的操作，先查动作粒度、前置条件和平台约束。记录原因，将真实可达的邻近操作加入回归。独立的非法输入检查可以保留为健壮性测试。
4. 如果真实回放遭模型拒绝，保留原始序列。按产品契约判定是模型过窄、映射错误还是实现偏差。修订后同时保留新的合法路径和相邻的非法对照，禁止依据模型预测预先过滤实际输入。
5. 归纳结论仅对模型定义和前提成立。原生回放验证选取的对应关系。调度穷举只涵盖指定的交错点。三者均不保证整个 Python 程序、所有平台、长时间资源占用或 4K 呈现性能。
