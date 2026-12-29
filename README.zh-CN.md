# LocalAICluster

Windows 和 Android 本地推理实验项目 · [English](README.md) · [进度](docs/STATUS.md) · [实测](docs/TESTING.md) · [路线图](docs/ROADMAP.md)

可以让台式机独立运行 GGUF，也可以通过已授权的 USB 把同一模型的一部分交给手机 CPU。独立推理任务通过单独的队列处理。当前为开发预览版。

**实测结果**　使用 SmolLM2 135M Q4_K_M，台式机单卡生成约 738 token/s。默认 USB 分层时，显卡承担 18 层，手机承担 13 层，生成约 34 token/s。这个小模型适合单卡。需要更大容量时，应对目标模型另行实测。

## Windows 笔记本节点

两台电脑共用一个 `LocalAICluster-Node.exe`。笔记本点 **提供算力 → 启动节点**，台式机点 **连接节点** 并输入笔记本显示的地址。首次连接在两边核对识别码。配对会保留，窗口关闭即停止。笔记本无需 Python 或 SSH。参见[中文使用和构建说明](docs/WINDOWS_NODE.md)。[真实双机测试](docs/TESTING.md)已通过。台式机 GPU 与笔记本 CPU 分担 16 和 15 层时，生成速度为 12.61 token/s。仅将输出层放在笔记本上时达到 35.93 token/s。本轮台式机单卡为 778.41 token/s，建议此小模型使用单卡。

## 自动识别资源

[Windows 节点](docs/WINDOWS_NODE.md)和 [Android 自动版](docs/ANDROID_CLIENT.md)默认根据当前设备推荐 CPU 线程和内存上限。启动前每秒刷新，运行时显示实时读数并保持本次配置。取消勾选可手动设置。手机未提供 CPU 余量时，会注明按核数和热状态估算。先关闭旧版再替换 Windows EXE。手机新旧两版可以共存，请只启动其中一个节点。

## 启动管理界面

使用已有 Python 3.12、Node 20 和 npm 10。在可信任的 Windows x64 本机启动 PowerShell，进入项目根目录后运行以下命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix apps/dashboard ci --prefer-offline --ignore-scripts --no-audit --no-fund
.\.venv\Scripts\python.exe -m api.web
```

已完成安装时只需运行最后一行。打开[本机控制台](http://127.0.0.1:8765/)，在访问令牌框中输入 `.private/dashboard.key` 文件中的临时值。默认不加载模型。按 Ctrl+C 停止。私有目录只应允许可信用户访问。[控制接口](docs/CONTROL.md)说明了如何启用测试模型和独立的 17 个 MCP 工具。

## 实验入口

- 先查[环境模板](docs/ENVIRONMENT.md)与[Windows 构建说明](docs/WINDOWS.md)。只在已授权时下载或运行示例模型。
- [USB 原型](docs/ANDROID_USB.md)可测试手机独立推理和共同分层。[Android 客户端](docs/ANDROID_CLIENT.md)介绍原生测试 APK、AAR 和 HBuilderX 的 Vue 3、UTS 构建。
- [网络与调度](docs/NETWORK.md)介绍连接方式和调度建议。[局域网发现](docs/DISCOVERY.md)按需开启。禁止将原始 RPC 暴露到局域网或公网。
- [引擎适配](docs/ENGINES.md)中的 Ollama 和 Strata 目前只做了协议测试。[受控代码修改](docs/CONTROLLED.md)只允许在临时工程内执行规定操作。

请阅读[安全边界](SECURITY.md)与[架构](docs/ARCHITECTURE.md)。硬件实测、回环和软件测试分别记录在[测试文档](docs/TESTING.md)。公共仓库不包含权重、私有配置、设备日志或二进制运行库。

当前已配置的项目可直接双击 [LocalAICluster.cmd](LocalAICluster.cmd) 启动只读概览。若要手动启停测试模型并登记授权手机，在本次明确授权范围内运行 `.\.venv\Scripts\python.exe -m api.web --allow-sample --usb-test`。参见 [Windows 本地预览包](docs/PREVIEW.md) 和 [USB 链路测量](docs/USB_LINK.md)。
