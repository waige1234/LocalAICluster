# LocalAICluster

Windows 和 Android 本地推理实验项目 · [English](README.md) · [进度](docs/STATUS.md) · [实测](docs/TESTING.md) · [路线图](docs/ROADMAP.md)

可以让台式机独立运行 GGUF，也可以通过已授权的 USB 把同一模型的一部分交给手机 CPU。独立推理任务通过单独的队列处理。当前为开发预览版。

**实测结果**　使用 SmolLM2 135M Q4_K_M，台式机单卡生成约 738 token/s。默认 USB 分层时，显卡承担 18 层，手机承担 13 层，生成约 34 token/s。这个小模型适合单卡。需要更大容量时，应对目标模型另行实测。

## 多机调度预览

在已准备好的台式机上启动 `LocalAICluster.cmd`，打开「多机调度」。先按[配对与跨网指南](docs/MESH.md)设置节点。主控优先实测 USB 和局域网，本地链路不可用时自动尝试 Tailscale 私网。独立任务由选中的一个远端 CPU 完整执行。联合推理要求所有选中节点实际参与。断线会重新建连并整次重算。当前仅支持固定的小模型。手机请使用版本号 6 或更高版本的常驻版。新版已验证 USB 与 Wi-Fi 双向认证，跨网实测仍待完成。请查看[已验证与待测项目](docs/TESTING.md)。

本次 8 token 短请求中，笔记本走局域网。主控三次自动选用手机 USB，三机解码中位数 21.14 token/s，指定手机 Wi-Fi 时为 14.43 token/s。台式机与手机联合加载时，中断 USB 数据流后自动改走 Wi-Fi，第二次尝试正确完成。

## 台式机、笔记本和手机联合推理

已配对的「LocalAICluster 常驻版」点一次「启动节点」后即可按主页键待命。保持供电和通知，不要划掉应用。系统可能冻结或结束进程，通知仍在时也要实际验证通信。没有自动开机启动或强制保活。

在两台电脑完成配对、手机已授权、已准备好 CUDA 和样例且本次允许推理时，运行 `python -m benchmark.trio trio`。三机默认分层为台式机 10 层、笔记本 15 层、手机 6 层。分层随可用内存变化。控制台仅显示完整的三次 16 token 记录。见[六组实测与启动命令](docs/TESTING.md)。

## Windows 笔记本节点

两台电脑共用一个 `LocalAICluster-Node.exe`。笔记本点 **提供算力 → 启动节点**，台式机点 **连接节点** 并输入笔记本显示的地址。首次连接在两边核对识别码。配对会保留，窗口关闭即停止。笔记本无需 Python 或 SSH。参见[中文使用和构建说明](docs/WINDOWS_NODE.md)。[真实双机测试](docs/TESTING.md)已通过。台式机 GPU 与笔记本 CPU 分担 16 和 15 层时，生成速度为 12.61 token/s。仅将输出层放在笔记本上时达到 35.93 token/s。本轮台式机单卡为 778.41 token/s，建议此小模型使用单卡。

## 自动识别资源

[Windows 节点](docs/WINDOWS_NODE.md)和 [Android 常驻版](docs/ANDROID_CLIENT.md)默认根据当前设备推荐 CPU 线程和内存上限。启动前每秒刷新，运行时显示实时读数并保持本次配置。Windows 可在启动前点「手动调整」。手机自动分配。手机未提供 CPU 余量时，自动模式保守使用至多 2 线程。先关闭旧版再替换 Windows EXE。同签名的新版常驻版可覆盖升级，其他测试版本请保持停止。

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
