"""按真实时间更新的指数平滑；无效特征立即清空，避免显示旧值。"""

import math


class TimeEMA:
    """tau为时间常数（秒），与固定每帧权重相比更能适应帧率变化。"""

    def __init__(self, tau=0.12, max_gap=0.25):
        self.tau = tau
        self.max_gap = max_gap
        self.values = {}

    def update(self, name, value, timestamp):
        if value is None or not math.isfinite(value):
            self.values.pop(name, None)
            return None
        previous = self.values.get(name)
        if previous is None or not 0 < timestamp - previous[1] <= self.max_gap:
            result = value
        else:
            alpha = 1.0 - math.exp(-(timestamp - previous[1]) / self.tau)
            result = previous[0] + alpha * (value - previous[0])
        self.values[name] = (result, timestamp)
        return result

    def clear(self):
        self.values.clear()
