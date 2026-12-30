# 部署与故障排查

## Windows

推荐 Windows x64 与 64 位 Python 3.12，在仓库根目录运行 `setup.bat`。安装器创建本机 `.venv`，安装 `requirements-lock.txt`，下载缺失模型并自检。请勿复用其他电脑或其他路径下的虚拟环境。

安装器可接收本次安装使用的 pip 镜像参数，不修改全局配置：

```powershell
.\setup.bat --index-url https://pypi.tuna.tsinghua.edu.cn/simple
```

模型仍从 Google 官方存储下载。pip 镜像不解决模型下载连通性。

已有环境的检查（不安装、不使用摄像头，但会写入本地环境清单）：

```powershell
.\.venv\Scripts\python.exe -X utf8 -m tools.setup_project --check-only
```

如报 `DLL load failed`，先确认 Python 为 x64 3.12、环境独立且没有混装 OpenCV。必要时从微软官方渠道安装或修复 Visual C++ x64 运行库。不要从不可信来源复制 DLL。

## 准备离线电脑

在系统、架构与 Python 版本相同的联网环境准备依赖：

```powershell
python -m pip download -r requirements-lock.txt -d wheelhouse
python -m tools.download_pose_model
```

将源码、`wheelhouse/` 和 `models/pose_landmarker_lite.task` 分别复制到目标机，先安装 Python 3.12 x64，再执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-index --find-links wheelhouse -r requirements-lock.txt
.\.venv\Scripts\python.exe -X utf8 -m tools.setup_project --check-only
.\.venv\Scripts\python.exe -X utf8 main.py
```

仓库本身不是离线安装包。`wheelhouse`、模型和运行输出不应提交到公开仓库。

## 树莓派 / Linux

以下是源码适配路径，本次没有完成板端依赖重装或硬件验收。

1. 使用有可用 MediaPipe wheel 的 64 位系统和 Python 组合。先验证包可安装，再检查摄像头、模型和桌面窗口；Windows 的完整锁定清单不能直接套用到 ARM。
2. 安装中文字体和可选音频工具；排线摄像头另外安装 Picamera2：

   ```bash
   sudo apt install python3-venv fonts-noto-cjk alsa-utils espeak-ng espeak-ng-data
   sudo apt install python3-picamera2
   python3 -m venv --system-site-packages .venv
   source .venv/bin/activate
   ```

3. 在确认目标系统支持所需版本后，尝试 `python -m pip install -r requirements.txt`。此清单来自 Windows 的已验证直接依赖，不保证 ARM wheel 可用。如安装失败，先查上游兼容性，建立独立 Linux 清单，不覆盖 Windows 锁定文件。
4. 下载模型并运行 `python -m tools.pose_preview --self-test`。
5. USB 摄像头：`python main.py --camera 0`；Picamera2：`python start_pi.py --probe`，成功后 `python start_pi.py`。排线摄像头保持默认 `--backend auto`。
6. 声音：先运行 `python -m tools.audio_check --help`，按实际声卡选择 `--audio-device`；无声卡或暂不验收声音时加 `--mute`。

图形界面需要可用桌面会话。Qt/Wayland 出错时，可根据系统实际环境尝试 `QT_QPA_PLATFORM=xcb python start_pi.py`；这不是对所有系统通用的修复。远程服务器可先运行 README 中的无窗口合成演示。

## 验收顺序

依赖检查 → 模型自检 → 合成链路 → 摄像头采集 → 姿态质量 → 中文显示 → 逐模式标定与计数 → 声音 → 告警确认和复位 → 报告。

不要安排真实摔倒测试。性能记录应包含设备、系统、Python、依赖、分辨率和观察条件；合成输入的帧率不代表真实摄像头推理性能。
