"""特征处理管线：独立失效、平滑、标定、时间连续性与恢复保护。"""

from dataclasses import dataclass
import math
from src.features import extract_features
from src.filters import TimeEMA
from src.calibration import Calibrator


@dataclass
class FeatureResult:
    raw: object
    smoothed: dict
    hip_drop: float | None
    down_speed: float | None
    motion_status: str
    calibration_status: str


class FeaturePipeline:
    def __init__(self, config):
        self.config = config
        self.calibrator = Calibrator(config)
        self.filter = TimeEMA(config["smoothing_tau_seconds"], config["max_frame_gap_seconds"])
        self.last_time = None
        self.dimensions = None
        self.previous_hip = None
        self.recovery_start = None
        self.invalid_since = None

    def reset_motion(self):
        """断开速度链，跟踪恢复时不跨越遮挡计算位置差。"""
        self.previous_hip = None
        self.recovery_start = None

    def request_calibration(self, mode):
        accepted = self.calibrator.request(mode, self.last_time or 0.0)
        if accepted:
            self.reset_motion()
            self.filter.clear()
        return accepted

    def clear(self):
        self.calibrator.clear()
        self.filter.clear()
        self.reset_motion()

    def update(self, pose, width, height):
        timestamp = pose.timestamp_ms / 1000.0
        if self.last_time is not None and timestamp <= self.last_time:
            raise ValueError("特征处理时间戳必须严格递增")
        gap = self.last_time is not None and timestamp - self.last_time > self.config["max_frame_gap_seconds"]
        if self.dimensions is not None and self.dimensions != (width, height):
            self.clear()
            self.calibrator.message = "分辨率变化，请重新标定"
        if gap:
            self.filter.clear()
            self.reset_motion()
            # 长时间暂停无法确认是同一受试者，直接清除个人基线。
            if timestamp - self.last_time >= self.config["baseline_loss_seconds"]:
                self.calibrator.clear("数据中断过久，请重新标定")
        self.dimensions = (width, height)
        self.last_time = timestamp
        raw = extract_features(pose.landmarks, width, height, self.config["visibility_threshold"])
        smoothed = {name: self.filter.update(name, value, timestamp) for name, value in raw.angles.items()}
        self.calibrator.update(raw, timestamp, height)

        # 已有全身站姿尺度后，肩髋足以计算运动；踝部被椅子遮挡不应清空髋位移。
        reliable = (raw.shoulder is not None and raw.hip is not None and raw.torso_px is not None
                    and raw.torso_px > height * 0.05 and raw.angles["trunk"] is not None)
        if not reliable:
            self.reset_motion()
            if self.invalid_since is None:
                self.invalid_since = timestamp
            if timestamp - self.invalid_since >= self.config["baseline_loss_seconds"]:
                self.calibrator.clear("肩髋跟踪丢失过久，请重新按C")
            return FeatureResult(raw, smoothed, None, None, "肩/髋信息不足，运动特征暂停",
                                 self.calibrator.message)
        self.invalid_since = None
        baseline = self.calibrator.standing
        if baseline is None or self.calibrator.mode == "standing":
            self.reset_motion()
            return FeatureResult(raw, smoothed, None, None, "等待站立标定", self.calibrator.message)

        scale = baseline.scale_px
        displacement = (raw.hip[1] - baseline.hip[1]) / scale
        speed = None
        status = "恢复观察中，暂不输出速度"
        if self.recovery_start is None:
            self.recovery_start = timestamp
        if self.previous_hip is not None:
            previous, previous_time = self.previous_hip
            dt = timestamp - previous_time
            if math.dist(raw.hip, previous) / scale > self.config["max_jump_body_scales"]:
                self.recovery_start = timestamp
                status = "位置突跳，重建速度参考"
            elif timestamp - self.recovery_start >= self.config["recovery_seconds"]:
                # 使用原始髋位置计算速度，不对跌倒候选运动信号做重度平滑。
                speed = (raw.hip[1] - previous[1]) / dt / scale
                status = "连续跟踪有效"
        self.previous_hip = (raw.hip, timestamp)
        return FeatureResult(raw, smoothed, displacement, speed, status, self.calibrator.message)
