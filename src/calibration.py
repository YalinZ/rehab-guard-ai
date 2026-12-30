"""站立/坐姿基线：连续可见、姿态符合且稳定才接受，不按固定帧数计时。"""

from dataclasses import dataclass
import math
from statistics import median


@dataclass(frozen=True)
class Baseline:
    hip: tuple
    scale_px: float
    timestamp: float
    knees: tuple | None = None


class Calibrator:
    def __init__(self, config):
        self.config = config
        self.standing = None
        self.seated = None
        self.mode = None
        self.samples = []
        self.requested_at = None
        self.message = "未标定：全身入镜后按C"

    def clear(self, message="基线已清除，请按C重新标定"):
        self.standing = self.seated = None
        self.mode = None
        self.samples.clear()
        self.requested_at = None
        self.message = message

    def request(self, mode, timestamp):
        """C重新站立标定会清除旧基线；V坐姿标定保留站立尺度。"""
        if mode not in ("standing", "seated"):
            raise ValueError("未知标定模式")
        if mode == "seated" and self.standing is None:
            self.message = "请先完成C站立标定，再按V"
            return False
        if mode == "standing":
            self.clear()
        else:
            self.seated = None
        self.mode = mode
        self.requested_at = timestamp
        self.samples.clear()
        self.message = "等待站立稳定" if mode == "standing" else "等待坐姿稳定"
        return True

    def update(self, raw, timestamp, height):
        if self.mode is None:
            return
        if timestamp - self.requested_at > self.config["calibration_timeout_seconds"]:
            self.mode = None
            self.samples.clear()
            self.message = "标定超时，调整站位后重试"
            return
        knees = (raw.angles["left_knee"], raw.angles["right_knee"])
        trunk = raw.angles["trunk"]
        valid = (raw.full_body and raw.hip is not None and raw.body_px is not None
                 and raw.torso_px is not None and raw.torso_px > height * 0.05
                 and trunk is not None and all(k is not None for k in knees))
        if valid and self.mode == "standing":
            valid = (min(knees) >= 150 and trunk <= 20 and raw.body_px >= height * 0.35)
        elif valid:
            # 正面投影下坐姿膝角可能仍接近180度；以个人髋高度下降确认坐姿。
            valid = (trunk <= 35 and raw.hip[1] - self.standing.hip[1]
                     >= 0.08 * self.standing.scale_px)
        if not valid:
            self.samples.clear()
            if not raw.full_body:
                self.message = "标定中：肩/髋/膝/踝需可见，请检查遮挡和画面边缘"
            elif self.mode == "standing":
                self.message = "标定中：双膝需伸直、躯干直立、全身入镜"
            elif trunk is None or trunk > 35:
                self.message = "坐姿标定：请坐直并保持稳定"
            else:
                self.message = "坐姿标定：髋部下降不足，请保持镜头和椅子位置"
            return
        if self.samples and timestamp - self.samples[-1][0] > self.config["max_frame_gap_seconds"]:
            self.samples.clear()
        self.samples.append((timestamp, raw.hip, raw.body_px, knees))
        # 以整段窗口检查稳定，避免缓慢漂移通过相邻帧检查。
        scale = median(sample[2] for sample in self.samples)
        center = tuple(median(sample[1][i] for sample in self.samples) for i in (0, 1))
        stable = (all(math.dist(sample[1], center) <= 0.03 * scale for sample in self.samples)
                  and all(abs(sample[2] - scale) <= 0.06 * scale for sample in self.samples))
        if not stable:
            self.samples = [self.samples[-1]]
            self.message = "身体移动，请保持稳定，重新计时"
            return
        elapsed = timestamp - self.samples[0][0]
        duration = self.config["calibration_seconds"]
        self.message = f"{'站立' if self.mode == 'standing' else '坐姿'}标定：{elapsed:.1f}/{duration:.1f}秒"
        if elapsed >= duration and len(self.samples) >= self.config["calibration_min_samples"]:
            baseline = Baseline(center, scale if self.mode == "standing" else self.standing.scale_px,
                                timestamp, tuple(median(s[3][i] for s in self.samples) for i in (0, 1)))
            if self.mode == "standing":
                self.standing = baseline
                self.message = "站立标定完成，可选按V标定坐姿"
            else:
                # 近似同一站位下，坐姿髋部应明显低于站姿；不接受站姿冒充坐姿。
                if baseline.hip[1] - self.standing.hip[1] < 0.08 * self.standing.scale_px:
                    self.samples.clear()
                    self.message = "坐姿髋部未明显降低，请检查椅子/视角"
                    return
                self.seated = baseline
                self.message = "站立与坐姿基线均已完成"
            self.mode = None
            self.samples.clear()
