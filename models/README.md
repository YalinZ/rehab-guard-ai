# Pose Landmarker Lite 模型

仓库仅包含源码，未附带模型文件。请在仓库根目录运行：

```bash
python -m tools.download_pose_model
```

模型将保存为 `models/pose_landmarker_lite.task`，该路径已被 Git 忽略。

- [MediaPipe Pose Landmarker 官方说明](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker)
- [固定版本下载地址（Lite float16/1）](https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task)

下载工具检查任务包结构并打印文件大小与本地 SHA-256，用于文件核对；本地计算的哈希不是独立签名验证。模型加载及空白图推理可通过 `python -m tools.pose_preview --self-test` 检查。

运行程序不会自动下载缺失模型。离线设备可以从上述官方地址取得模型后放入此目录；模型使用与再分发应遵循官方条款。
