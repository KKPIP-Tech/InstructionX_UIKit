# BlueprintCanvas 1000 节点 5000 连线 offscreen 基线

## 运行条件

- 命令：`.venv\Scripts\python.exe tools\bench_blueprint_canvas.py --nodes 1000 --edges 5000 --frames 3`
- Python 3.14.3
- Windows 11 10.0.26200
- Qt 平台：offscreen
- 视口尺寸：1920×1080

脚本生成 1000 个节点和 5000 条连线，分别测量直接 Canvas 抓帧和显式 RHI
完整快照。图模型只存在于工具进程，不进入 UIKit 或 Demo。

## 结果

| 指标 | 数值 |
|---|---:|
| 节点数 | 1000 |
| 请求连线数 | 5000 |
| 接受连线数 | 5000 |
| 图和 Canvas 构建墙钟时间 | 1.948135 秒 |
| 直接 Canvas 抓帧平均时间 | 87.298267 ms/帧 |
| 显式 RHI 快照平均时间 | 198.4856 ms/帧 |
| Python 分配峰值 | 21.56 MiB |

直接 Canvas 抓帧的三轮墙钟时间为 63.599ms、98.567ms 和 99.729ms。显式
RHI 快照的三轮墙钟时间为 218.514ms、188.520ms 和 188.423ms。

## 证据边界

该结果证明大图模型可以构建，并给出 offscreen 环境下两条绘制路径的开发
基线。它显示当前 1000 节点场景距离 60 FPS 的单帧预算仍有明显差距，不能
用于宣称真实窗口性能通过。真实 3840×2160、原生窗口、GPU 呈现、PresentMon、
长时间运行和增量裁剪证据仍需单独完成。
