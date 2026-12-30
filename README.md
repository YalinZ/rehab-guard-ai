# RehabGuard AI

**基于人体姿态估计的居家康复陪练与跌倒预警参考项目。**

A home rehabilitation and fall-alert prototype built with MediaPipe and OpenCV, featuring exercise tracking, pose analysis, and local reports. For learning and reference.

项目使用普通摄像头获取单人画面，在本机提取人体关键点，通过几何特征、标定与时序状态机实现肘关节屈伸训练、坐站训练和疑似跌倒监护。提供中文桌面界面、声音提示和本地会话报告，可用于计算机视觉学习、算法流程研究与二次开发。

这是二维视觉规则原型，动作分数仅作参考，不能替代医疗诊断、临床评估或人工照护。疑似跌倒可能误报、漏报；请勿通过真实摔倒验证功能。

## 功能概览

| 功能 | 实现内容 |
| --- | --- |
| 姿态识别 | MediaPipe Pose Landmarker Lite，单人、33 个关键点、同步 VIDEO 推理 |
| 特征与质量检查 | 关节角度、身体几何特征、关键点置信度与时间平滑 |
| 肘关节屈伸 | 左右臂切换、动作阶段识别、次数统计、完整动作参考评分 |
| 坐站练习 | 站姿与坐姿标定、时序状态识别、有效动作与未完成尝试记录 |
| 疑似跌倒监护 | 基于姿态变化的候选与告警状态、确认静音、恢复与复位 |
| 声音提示 | Windows 蜂鸣；Linux 可选离线中文语音与 ALSA 播放 |
| 本地报告 | JSON、HTML、TXT、CSV；HTML 支持浏览器查看和打印 |
| 合成演示 | 不开摄像头，使用合成关键点演示告警与报告链路 |
| 网页示例 | 独立的静态交互演示，不连接 Python 推理程序 |

**一次仅运行当前选中的模式。康复训练期间不会并行执行跌倒监护。** 切换模式会保留历史；未处理的监护事件会阻止切换。合成演示不代表真人检测效果或准确率。

## 环境与验证范围

- 本次整理使用 Windows x64、Python 3.12.7、MediaPipe 0.10.21、OpenCV contrib 4.11.0、NumPy 1.26.4、Pillow 11.1.0 的已有环境进行验证，结果见 [验证记录](docs/VERIFICATION.md)。
- `requirements.txt` 固定直接依赖版本；`requirements-lock.txt` 为上述 Windows 环境的完整依赖记录。
- 摄像头模式需要下载模型；仓库仅上传源码和文档，不包含模型、安装器或离线依赖包。
- 中文界面需要系统中文字体，Windows 支持微软雅黑/黑体，Linux 支持 Noto Sans CJK。
- 树莓派保留 Picamera2 入口，但 ARM/Linux 的依赖安装、摄像头、声音与性能需要实机验证，不直接复用 Windows 锁定清单。

## Windows 快速开始

安装 **64 位 Python 3.12** 与 Git，打开 PowerShell：

```powershell
git clone https://github.com/YalinZ/rehab-guard-ai.git
cd rehab-guard-ai
.\setup.bat
.\start_app.bat
```

`setup.bat` 优先使用 `py -3.12`，否则使用 PATH 中的 `python`；它会创建 `.venv`、安装锁定依赖、下载缺失的官方姿态模型并运行依赖及模型自检。首次安装需要访问 Python 包源和 Google 模型存储。不要复制其他电脑的 `.venv`。

也可以手动安装：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe -X utf8 -m tools.download_pose_model
.\.venv\Scripts\python.exe -X utf8 -m tools.pose_preview --self-test
.\.venv\Scripts\python.exe -X utf8 main.py
```

如只想安装直接依赖，可将 `requirements-lock.txt` 换成 `requirements.txt`；此时传递依赖由 pip 解析，不等同于完整锁定环境。安装失败时请检查具体报错及包源，不要随意混装多个 OpenCV 发行包。

## 无摄像头演示

```powershell
.\start_app_demo.bat
```

按 `3` 切到监护、空格开始；等待约 2 秒后按 `T` 触发合成异常，`A` 确认静音，`U` 恢复直立，满足恢复条件后按 `R` 复位。

也可执行短时、静音、无窗口演示：

```powershell
.\.venv\Scripts\python.exe -X utf8 main.py --demo --auto-demo --headless --duration 8 --mute
```

合成演示不需要模型文件，也不会打开摄像头，但仍需要安装 Python 依赖。演示会生成明确标记为 `synthetic_demo` 的本地报告；这些输出不会纳入 Git。

## 摄像头与训练流程

1. 打开 Windows 的摄像头隐私设置，允许桌面应用访问摄像头，关闭其他占用摄像头的软件。
2. 在安全、光线稳定、背景清晰的区域使用，确保目标关节或全身入镜。
3. 选择肘屈伸、坐站或监护模式。肘模式通过 `L` / `H` 选择本人左臂/右臂。
4. 坐站和监护按界面完成所需标定：`C` 采集站姿，`V` 采集坐姿；肘屈伸无需这两项标定。更换摄像头或站位后重新标定。
5. 空格开始/暂停，观察质量提示、计数和当前状态。
6. `E` 结束会话并冻结结果，`O` 打开报告，`Q` 或 Esc 保存退出。开始新会话需要退出重开。

常用快捷键：

| 按键 | 用途 |
| --- | --- |
| `1` / `2` / `3` | 肘屈伸 / 坐站 / 安全监护 |
| 空格 | 开始或暂停当前功能 |
| `L` / `H` | 本人左臂 / 右臂 |
| `C` / `V` | 站姿 / 坐姿标定 |
| `A` / `R` | 告警确认静音 / 条件满足后复位 |
| `B` | 声音试听 |
| `I` / `S` | 关键点编号 / 骨架视图切换 |
| `E` / `O` | 结束会话 / 打开报告 |
| `Q` / Esc | 保存并退出 |
| `T` / `U` | 仅合成演示：触发异常 / 恢复直立 |

`A` 只记录确认并静音，不代表已经诊断跌倒或完成救助。更多操作见 [使用说明](docs/USAGE.md)。

## 命令行用法

所有命令均在仓库根目录执行，以下示例假设已进入相应虚拟环境：

```bash
python main.py --help
python main.py --camera 1
python main.py --camera 0 --backend dshow
python main.py --goal 10 --participant demo-user --mute
python -m tools.camera_check --help
python -m tools.pose_preview --self-test
python -m tools.pose_preview --camera 0
python -m tools.feature_preview --help
python -m tools.elbow_training --help
python -m tools.sit_to_stand_training --help
python -m tools.safety_monitor --help
python -m tools.audio_check --help
```

- `--camera`：从 0 开始的摄像头编号。
- `--backend`：`auto`、`dshow` 或 `msmf`；后两项用于 Windows 摄像头排查。
- `--goal`：正整数目标次数。
- `--participant`：1—40 字符的匿名代号；默认“匿名参与者”，请勿填写真实姓名。
- `--duration`：自动停止时长，单位为秒；默认 0 表示不限制。
- `--headless`：不创建窗口，必须同时指定正数 `--duration`。
- `--mute`：禁用声音。
- `--audio-device` / `--alarm-wav`：Linux ALSA 设备及可选的本地报警 WAV。

## 树莓派 / Linux 适配

保留 `start_pi.py`，用于 Picamera2 排线摄像头。USB 摄像头仍通过 `main.py` 访问。Linux 需分别解决 ARM 兼容的 Python 包、桌面显示、中文字体及可选声音组件；详见 [部署说明](docs/DEPLOYMENT.md)。

在已完成依赖与模型安装的环境中：

```bash
python start_pi.py --probe
python start_pi.py
python main.py --camera 0
```

Picamera2 需系统包与可访问系统包的虚拟环境。不要把 Windows 的 `.venv` 或完整锁定清单复制到树莓派。本仓库没有提供经本次验证的 ARM 锁定环境或板端帧率指标。

## 代码结构

```text
rehab-guard-ai/
├── main.py                     # 中文桌面程序与统一会话入口
├── start_pi.py                 # Picamera2 摄像头适配入口
├── src/
│   ├── pose_engine.py          # MediaPipe Tasks 封装
│   ├── features.py             # 姿态几何特征
│   ├── feature_pipeline.py     # 特征、质量及标定流水线
│   ├── calibration.py          # 站姿/坐姿基线
│   ├── filters.py              # 时间平滑
│   ├── quality.py              # 关键点质量判定
│   ├── rehab/                  # 肘屈伸、坐站与评分状态机
│   ├── safety/                 # 疑似跌倒、声音、事件与合成数据
│   ├── session.py              # 模式切换和会话统计
│   ├── report.py               # 本地报告与导出
│   └── unified_ui.py           # 中文界面与交互
├── config/                     # 特征、动作、监护参数 JSON
├── tools/                      # 安装、自检、调试、模型下载和打包
├── tests/                      # 自动化回归测试
├── scripts/debug/              # Windows 分功能调试入口
├── models/README.md            # 模型来源和获取说明，无模型二进制
├── examples/web-demo/          # 独立静态网页演示
├── docs/                       # 部署、使用、架构与验证记录
├── PRIVACY.md                  # 本地数据与公开仓库边界
└── THIRD_PARTY_NOTICES.md       # 第三方组件来源
```

处理链路为：摄像头 → 姿态关键点 → 质量检查/特征/标定 → 当前模式状态机 → 中文界面/告警/本地报告。详细职责与扩展建议见 [架构说明](docs/ARCHITECTURE.md)。

## 报告与隐私

统一会话写入 `outputs/reports/<session-id>/`：

| 文件 | 内容 |
| --- | --- |
| `session.json` | 参数、版本、匿名代号、时间、动作及监护事件 |
| `report.html` | 可查看与打印的报告 |
| `report.txt` | 文本摘要 |
| `repetitions.csv` | 逐次动作记录 |
| `safety_events.csv` | 监护事件记录 |

报告包含健康相关行为信息，应按个人数据管理。代码不保存摄像头视频或逐帧完整关键点，但会在本地报告中保存有限的标定/事件几何数据、时间和统计值。

本次公开整理排除了个人报告、照片、视频、演示文稿、原始办公文档、运行日志、虚拟环境、离线安装包和历史输出。仓库通过 `.gitignore` 排除后续输出、密钥及常见个人文件。第三方组件可能有自己的日志或诊断行为，不应将本项目描述为已验证的绝对零网络软件。详见 [隐私说明](PRIVACY.md)。

## 测试与开发

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -v
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -X utf8 -m tools.pose_preview --self-test
```

测试覆盖特征、平滑、质量门控、动作状态机、监护事件、会话报告、窗口兼容、语音流程及打包边界。自动测试和空白图推理不能替代摄像头、真人动作和板端硬件验收，不据此宣称临床有效性。

参数位于 `config/features.json`、`config/rehab.json`、`config/sit_to_stand.json`、`config/safety.json`。修改参数后请重跑测试，在安全条件下重新检查行为；示例阈值不代表对所有人群适用。

若需要创建本地迁移包：

```bash
python -m tools.package_project
```

默认在项目父目录生成 `rehab_guard_transfer.zip`。它按明确目录清单收集源码、文档及本地已有模型，排除 `.venv`、缓存和 `outputs`。公开仓库无模型，直接打包也不会凭空包含模型；接收端需下载模型。打包前仍应复核新增文件，不要在源码目录放置个人数据或密钥。

## 静态网页演示

浏览器打开 `examples/web-demo/index.html`，保持其与 `rehab-main.js` 位于同一目录。该示例使用示意画面和模拟状态，不访问实际摄像头、网络设备或 Python 后端；其中设备地址使用文档示例地址，不应作为模型检测结果展示。

## 常见问题

| 问题 | 排查建议 |
| --- | --- |
| 找不到 Python | 安装 64 位 Python 3.12，检查 `py -3.12 --version` |
| 模型缺失 | 运行 `python -m tools.download_pose_model`；离线时从官方地址取得文件并放入 `models/` |
| 模型下载失败 | 检查 Google 模型存储的网络访问；pip 镜像不代理模型下载 |
| 摄像头无画面 | 检查权限和占用，尝试 `--camera 1`、`--backend dshow` |
| DLL 导入失败 | 检查 Python/依赖架构，安装或修复微软 Visual C++ x64 运行库 |
| 窗口或中文字体失败 | 使用桌面会话，安装中文字体；不要混装 headless OpenCV |
| Linux 没有声音 | 检查 `aplay`、`espeak-ng` 和声卡；无音频设备时使用 `--mute` |
| 训练没有计数 | 检查关键点可见性、完整动作及模式标定，参考界面质量提示 |
| 模式无法切换 | 先处理未确认/未复位的监护事件 |

## 贡献与许可

欢迎提交问题和改进建议。反馈时请提供系统、Python/依赖版本、复现步骤和脱敏错误信息；示例优先使用合成数据，请勿上传个人报告、真实姓名或可识别人物的画面。

本仓库尚未指定项目源码的开源许可证，使用与再分发权限需与维护者确认。第三方库和模型遵循各自条款，见 [第三方说明](THIRD_PARTY_NOTICES.md)。
