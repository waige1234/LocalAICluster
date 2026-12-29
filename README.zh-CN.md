# LocalAICluster

面向 Windows 与 Android 的实验性本地推理集群。目标是比较独立任务与 llama.cpp 分层联合推理，按实测链路选择设备。原始 RPC 仅限回环。

阶段 0 已核对主机开发链和手机 USB 授权。跨设备推理待验。参见[进度](docs/STATUS.md)、[架构](docs/ARCHITECTURE.md)、[测试](docs/TESTING.md)和[英文说明](README.md)。

使用 Python 3.12 执行 `python -m unittest discover -s tests -v`。接入设备前请按[环境模板](docs/ENVIRONMENT.md)检查。私有配置和实测记录保留在 `.private/`。

[Windows 构建与基准](docs/WINDOWS.md)已覆盖 CPU 与回环 RPC。运行完整测试前请先按该文档在虚拟环境安装依赖。

[手机 USB 实测](docs/ANDROID_USB.md)已验证 ARM64 独立推理、主机 CUDA 和手机 CPU 分层计算。短提示样例中单卡最快。

[网络接入](docs/NETWORK.md)支持显式配对、受限 SSH 和临时 Windows 节点包。公网联合推理禁用。

[Android 客户端](docs/ANDROID_CLIENT.md)提供本地测试 APK 构建与 HBuilderX 工作流。正式基座和三链路切换待验。

[调度器](docs/NETWORK.md)可按实测输入给出单机或分层建议，功耗模式要求实测瓦数。

[任务队列](docs/ENGINES.md)与[受控工具测试](docs/CONTROLLED.md)已验证。Ollama、Strata 仅做协议测试。

原生 APK 在 Android 16 上完成用户启动、通知、分层计算和超时退出。[发现客户端](docs/DISCOVERY.md)只做了回环测试。
