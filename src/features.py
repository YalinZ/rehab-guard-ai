"""二维图像特征：统一像素尺度计算，不将模型z值当作真实测距。"""

from dataclasses import dataclass
import math
from src.quality import point_is_usable


def angle_deg(a, b, c):
    """计算顶点b的夹角；零长度向量返回None，避免伪造0度。"""
    u = (a[0] - b[0], a[1] - b[1])
    v = (c[0] - b[0], c[1] - b[1])
    denominator = math.hypot(*u) * math.hypot(*v)
    if denominator < 1e-8:
        return None
    cosine = (u[0] * v[0] + u[1] * v[1]) / denominator
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def midpoint(a, b):
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


@dataclass
class RawFeatures:
    angles: dict
    shoulder: tuple | None
    hip: tuple | None
    ankle: tuple | None
    torso_px: float | None
    body_px: float | None
    full_body: bool


def extract_features(landmarks, width, height, threshold=0.5):
    """各角度独立检查所需关键点，一侧遮挡不影响另一侧的有效角度。"""
    def point(index):
        if index >= len(landmarks) or not point_is_usable(landmarks[index], threshold):
            return None
        p = landmarks[index]
        return (p.x * width, p.y * height)

    points = {i: point(i) for i in (11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28)}
    angles = {}
    for name, indices in {"left_elbow": (11, 13, 15), "right_elbow": (12, 14, 16),
                          "left_knee": (23, 25, 27), "right_knee": (24, 26, 28)}.items():
        triple = [points[i] for i in indices]
        angles[name] = angle_deg(*triple) if all(p is not None for p in triple) else None

    def middle(a, b):
        return midpoint(points[a], points[b]) if points[a] is not None and points[b] is not None else None

    shoulder, hip, ankle = middle(11, 12), middle(23, 24), middle(27, 28)
    torso = math.dist(shoulder, hip) if shoulder is not None and hip is not None else None
    body = math.dist(shoulder, ankle) if shoulder is not None and ankle is not None else None
    # 肩在髋正上方为0度，水平为90度，倒置可达到180度。
    angles["trunk"] = (math.degrees(math.atan2(abs(shoulder[0] - hip[0]), hip[1] - shoulder[1]))
                       if torso is not None and torso > 1e-8 else None)
    full = all(points[i] is not None for i in (11, 12, 23, 24, 25, 26, 27, 28))
    return RawFeatures(angles, shoulder, hip, ankle, torso, body, full)
