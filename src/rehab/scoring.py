"""完成动作后的可解释参考评分；未完成动作不赋予0分或计入均分。"""


def score_repetition(start_angle, minimum_angle, hold_seconds, hold_range, config):
    """幅度50%、保持30%、稳定性20%；所有分量限定在0至100。"""
    def clamp(value):
        return max(0.0, min(100.0, value))

    expected = config["start_enter_deg"] - config["flex_enter_deg"]
    amplitude = clamp((start_angle - minimum_angle) / expected * 100)
    hold = clamp(hold_seconds / config["hold_seconds"] * 100)
    stability = clamp((1 - hold_range / config["stability_range_deg"]) * 100)
    return {
        "amplitude": round(amplitude, 1),
        "hold": round(hold, 1),
        "stability": round(stability, 1),
        "total": round(0.5 * amplitude + 0.3 * hold + 0.2 * stability, 1),
    }
