# 架构与开发参考

## 数据流

`camera_check.open_camera` 或 Picamera2 负责采集。`PoseEngine` 将 BGR 转成 RGB，使用同步 VIDEO 模式获取关键点，要求毫秒时间戳严格递增。每帧独立判断是否检测到人体，不沿用丢失目标的旧骨架。

`features`、`quality`、`filters`、`calibration` 和 `FeaturePipeline` 将关键点转换为带质量约束的几何特征与基线。`rehab/` 中的状态机完成肘屈伸/坐站阶段、动作有效性和统计，`safety/fall_detector.py` 处理监护候选、告警、确认与恢复状态。

`AppSession` 协调当前模式、子任务、时间指标和结束状态。`UnifiedUI` 负责界面，`SoundAlarm` 在后台处理声音，`ReportWriter` 使用临时文件替换方式保存快照与报告。报告中的文本进行 HTML 转义。

## 模块边界

| 模块 | 职责 |
| --- | --- |
| `main.py` | 参数、资源生命周期、主循环、输入分发 |
| `start_pi.py` | Picamera2 采集适配与退出时恢复共享入口 |
| `src/pose_engine.py` | 模型加载、推理、关键点结构 |
| `src/feature_pipeline.py` | 特征流水线及质量/标定整合 |
| `src/rehab/` | 动作状态机、逐次记录、参考评分 |
| `src/safety/` | 跌倒规则、事件、绘制、声音、合成源 |
| `src/session.py` | 模式隔离、子任务及会话指标 |
| `src/report.py` | JSON/TXT/HTML/CSV 输出 |
| `src/windowing.py` | ASCII 窗口标识与中文标题兼容 |
| `tools/` | 安装、模型下载、独立功能调试及迁移打包 |
| `examples/web-demo/` | 独立浏览器模拟示例，无推理后端 |

## 扩展建议

新增动作时可参考现有训练状态机，将阶段识别、记录与评分分离，再接入会话及界面。先以合成关键点覆盖完整、未完成、质量丢失和模式切换情形，再进行安全的人体动作观察。

配置加载在各调试工具中复用，修改配置结构时需要同步验证主入口和分功能工具。新增平台时先适配采集、字体、声音和报告打开方式，再检查算法时序；不要只比较界面能否启动。

二维投影存在视角、遮挡与深度歧义。本项目没有提供经临床标注的数据集、诊断模型或人群泛化指标；不要将规则评分当作经过验证的测量量表。
