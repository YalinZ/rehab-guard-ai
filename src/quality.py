"""关键点质量检查：判断可见性与是否在画面内，不等同于医学质量评估。"""

import math

# MediaPipe官方关键点序号：11/12肩，13/14肘，15/16腕，23/24髋等。
GROUPS = {
    "左臂": (11, 13, 15),
    "右臂": (12, 14, 16),
    "坐站/全身": (11, 12, 23, 24, 25, 26, 27, 28),
}


def point_is_usable(point, threshold=0.5):
    """低置信度、非有限值或画面外的点不参与有效骨架绘制。"""
    values = (point.x, point.y, point.z, point.visibility, point.presence)
    return (all(math.isfinite(value) for value in values)
            and 0 <= point.x <= 1 and 0 <= point.y <= 1
            and point.visibility >= threshold and point.presence >= threshold)


def assess_quality(landmarks, threshold=0.5):
    """按功能分别返回可见点数；上半身入镜不代表可以进行全身监护。"""
    usable = tuple(point_is_usable(point, threshold) for point in landmarks)
    groups = {}
    for name, indices in GROUPS.items():
        count = sum(index < len(usable) and usable[index] for index in indices)
        groups[name] = (count, len(indices))
    return usable, groups
