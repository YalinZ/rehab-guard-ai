# 第三方组件说明

本仓库依赖下列外部项目，不包含它们的安装包、字体或模型二进制。具体版本见依赖清单；使用、修改及分发应保留上游所要求的许可和声明。

| 组件 | 用途 | 上游 |
| --- | --- | --- |
| MediaPipe | 人体姿态推理 API | https://github.com/google-ai-edge/mediapipe |
| Pose Landmarker Lite | 姿态任务模型，另行下载 | https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker |
| OpenCV contrib Python | 摄像头、图像处理与桌面窗口 | https://github.com/opencv/opencv-python |
| NumPy | 数组与数值处理 | https://numpy.org/ |
| Pillow | 中文绘制与图像处理 | https://python-pillow.org/ |
| Picamera2（可选） | 树莓派排线摄像头 | https://github.com/raspberrypi/picamera2 |
| eSpeak NG（可选） | Linux 离线语音合成 | https://github.com/espeak-ng/espeak-ng |
| ALSA utils（可选） | Linux 音频播放 | https://www.alsa-project.org/ |

Windows 使用系统已有字体与 `winsound`；Linux 可使用系统安装的 Noto Sans CJK。仓库不分发系统字体。完整传递依赖及其条款请以各包的上游发布信息为准。
