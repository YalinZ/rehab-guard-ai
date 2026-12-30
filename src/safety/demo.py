"""可重复的合成关键点演示，不使用摄像头，不代表真实跌倒检测效果。"""

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class DemoPoint:
    x: float
    y: float
    z: float = 0.0
    visibility: float = 0.99
    presence: float = 0.99


@dataclass(frozen=True)
class DemoPose:
    timestamp_ms: int
    landmarks: tuple
    inference_ms: float = 0.0


class DemoSource:
    def __init__(self):
        self.fall_started = None

    def trigger(self, timestamp):
        self.fall_started = timestamp

    def upright(self):
        self.fall_started = None

    def pose(self, timestamp_ms):
        # 0.45秒内连续下降并倾斜，随后保持低位。依然经过真实特征提取和规则链。
        elapsed = timestamp_ms / 1000 - self.fall_started if self.fall_started is not None else 0
        progress = max(0.0, min(1.0, elapsed / 0.45)) if self.fall_started is not None else 0.0
        hx, hy = 320 + 40 * progress, 250 + 115 * progress
        radians = math.radians(85 * progress)
        sx, sy = hx - 150 * math.sin(radians), hy - 150 * math.cos(radians)
        kx, ky = 320 + 100 * progress, 335 + 65 * progress
        ax, ay = 320 + 170 * progress, 430 + 5 * progress
        pixels = {11: (sx - 45, sy), 12: (sx + 45, sy),
                  13: (sx - 55, sy + 25), 14: (sx + 55, sy + 25),
                  15: (sx - 60, sy + 45), 16: (sx + 60, sy + 45),
                  23: (hx - 25, hy), 24: (hx + 25, hy),
                  25: (kx - 20, ky), 26: (kx + 20, ky),
                  27: (ax - 20, ay), 28: (ax + 20, ay)}
        points = [DemoPoint(sx / 640, max(0, sy - 25) / 480) for _ in range(33)]
        for index, (x, y) in pixels.items():
            points[index] = DemoPoint(x / 640, y / 480)
        return DemoPose(timestamp_ms, tuple(points))
