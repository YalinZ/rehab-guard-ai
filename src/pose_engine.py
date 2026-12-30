"""封装MediaPipe Tasks；此模块只识别姿态，不做康复或跌倒判断。"""

from dataclasses import dataclass
from pathlib import Path
import time

import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = PROJECT_ROOT / "models" / "pose_landmarker_lite.task"


@dataclass(frozen=True)
class Landmark:
    """保留原始坐标及置信度，方便后续特征计算模块复用。"""
    x: float
    y: float
    z: float
    visibility: float
    presence: float


@dataclass(frozen=True)
class PoseFrame:
    """一帧结果：无人体时landmarks为空，不沿用上一帧骨架。"""
    timestamp_ms: int
    landmarks: tuple[Landmark, ...]
    inference_ms: float


class PoseEngine:
    """同步VIDEO模式；每次输入必须带严格递增的毫秒时间戳。"""

    def __init__(self, model_path=DEFAULT_MODEL):
        model_path = Path(model_path)
        if not model_path.is_file():
            raise FileNotFoundError(f"模型不存在：{model_path}。请运行 python -m tools.download_pose_model。")
        # 使用模型字节，避免Windows原生库对中文模型路径的兼容问题。
        options = vision.PoseLandmarkerOptions(
            base_options=python.BaseOptions(model_asset_buffer=model_path.read_bytes()),
            running_mode=vision.RunningMode.VIDEO,
            num_poses=1,
            min_pose_detection_confidence=0.5,
            min_pose_presence_confidence=0.5,
            min_tracking_confidence=0.5,
            output_segmentation_masks=False,
        )
        self._model = vision.PoseLandmarker.create_from_options(options)
        self._last_timestamp = -1

    def process(self, bgr_frame, timestamp_ms):
        """BGR转RGB后推理；将结果转换为与界面解耦的数据结构。"""
        if timestamp_ms <= self._last_timestamp:
            raise ValueError("姿态推理时间戳必须严格递增")
        rgb = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        started = time.perf_counter()
        result = self._model.detect_for_video(image, timestamp_ms)
        elapsed = (time.perf_counter() - started) * 1000
        self._last_timestamp = timestamp_ms
        points = ()
        if result.pose_landmarks:
            points = tuple(Landmark(p.x, p.y, p.z,
                                    p.visibility if p.visibility is not None else 0.0,
                                    p.presence if p.presence is not None else 0.0)
                           for p in result.pose_landmarks[0])
        return PoseFrame(timestamp_ms, points, elapsed)

    def close(self):
        """释放模型资源。"""
        self._model.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
