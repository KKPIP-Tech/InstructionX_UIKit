# BlueprintGraph 1000 节点 5000 连线基线

## 运行条件

- 命令：`.venv\Scripts\python.exe tools/bench_blueprint_graph.py --nodes 1000 --edges 5000`
- Python 3.14.3
- Windows 11 10.0.26200
- Qt 平台：offscreen

## 结果

| 指标 | 数值 |
|---|---:|
| 节点数 | 1000 |
| 请求连线数 | 5000 |
| 接受连线数 | 5000 |
| 节点构建墙钟时间 | 0.023302 秒 |
| 连线构建墙钟时间 | 0.394660 秒 |
| 序列化墙钟时间 | 0.072084 秒 |
| 序列化 JSON 大小 | 1,146,591 字节 |
| Python 分配峰值 | 9.793 MiB |

## 证据边界

该结果只覆盖 BlueprintGraph 模型的节点、连线校验和 JSON 友好序列化，不覆盖 Canvas 节点控件、边绘制、空间索引、视口裁剪或真实显示器帧率。Phase D 的 1000 节点／5000 连线退出条件仍需真实 Canvas 和长期窗口证据。
