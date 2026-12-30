"""坐站规则：坐姿准备→起立→站稳确认→坐下→坐稳才计数。

联合双膝二维角度、个人标定后的髋高度和躯干方向。
摄像头不检测臀部与椅面的真实接触，结果仅代表姿态周期符合规则。
"""

from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import math
import uuid


def validate_config(config):
    goal = config.get("target_repetitions")
    if isinstance(goal, bool) or not isinstance(goal, int) or goal <= 0:
        raise ValueError("目标次数必须为正整数")
    for key, value in config.items():
        if key == "target_repetitions":
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{key}必须为有限正数")
    if not (0 < config["seated_enter_knee_deg"] < config["seated_exit_knee_deg"]
            < config["standing_exit_knee_deg"] < config["standing_enter_knee_deg"] <= 180):
        raise ValueError("双膝阈值必须按坐姿进入、坐姿退出、站姿退出、站姿进入递增")
    if not (0 < config["seated_enter_progress"] < config["seated_exit_progress"]
            < config["descent_start_progress"] < config["standing_exit_progress"]
            < config["standing_enter_progress"] <= 1):
        raise ValueError("髋部进度阈值顺序不合法")
    for mode in ("standing", "seated"):
        if not 0 < config[f"{mode}_enter_trunk_deg"] < config[f"{mode}_exit_trunk_deg"] < 90:
            raise ValueError("躯干进入/退出阈值应在0至90度内递增")
    if config["attempt_timeout_seconds"] <= config["standing_seconds"] + config["return_seconds"]:
        raise ValueError("动作超时过短")


class SitToStandTrainer:
    result_filename = "sit_to_stand.json"

    def __init__(self, config):
        validate_config(config)
        self.config = dict(config)
        now = datetime.now(timezone(timedelta(hours=8)))
        self.session_id = now.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:8]
        self.created_at = now.isoformat(timespec="seconds")
        self.running = False
        self.records = []
        self.last_time = None
        self.standing = self.seated = None
        self.calibration_valid = False
        self.phase = "WAIT_SEATED"
        self.message = "请先C站姿标定，再V坐姿标定"
        self.progress = None
        self._reset_cycle()

    @property
    def count(self):
        return sum(r["valid"] for r in self.records)

    @property
    def incomplete_count(self):
        return sum(not r["valid"] for r in self.records)

    @property
    def complete(self):
        return self.count >= self.config["target_repetitions"]

    def bind_baselines(self, standing, seated):
        """固定当前任务基线；已存在结果时须新建任务，不混用不同标定。"""
        if self.running or self.records:
            raise ValueError("重新绑定标定前请创建新任务")
        values = (*standing.hip, *seated.hip, standing.scale_px, seated.scale_px)
        if not all(math.isfinite(v) for v in values) or standing.scale_px <= 0:
            raise ValueError("标定坐标或身体尺度不合法")
        if seated.hip[1] - standing.hip[1] < standing.scale_px * 0.08:
            raise ValueError("坐姿与站姿髋高度差不足，请重新标定")
        if abs(standing.hip[0] - seated.hip[0]) > self.config["max_horizontal_drift_scales"] * standing.scale_px:
            raise ValueError("坐站标定横向距离过大，请保持同一训练区域")
        self.standing, self.seated = standing, seated
        # 坐姿膝角随视角变化，使用V标定的个人投影值；站姿仍需双膝伸直。
        seated_knee = max(seated.knees) if seated.knees is not None else 0
        self.seated_enter_knee = min(180, max(self.config["seated_enter_knee_deg"], seated_knee + 8))
        self.seated_exit_knee = min(180, max(self.config["seated_exit_knee_deg"], self.seated_enter_knee + 8))
        self.calibration_valid = True
        self._reset_cycle()
        self.message = "标定完成，坐稳后按空格开始"

    def _reset_cycle(self):
        self.phase = "WAIT_SEATED"
        self.seated_since = self.standing_since = None
        self.attempt = None
        self.hold_progress = 0.0

    def _cancel(self, timestamp, reason):
        if self.attempt is not None:
            self.records.append({**self.attempt, "valid": False, "reason": reason,
                                 "ended_seconds": timestamp})
        self._reset_cycle()
        self.message = reason + "；请重新坐稳准备"

    def invalidate_calibration(self, timestamp, reason):
        self.stop(timestamp, reason)
        self.calibration_valid = False
        self.progress = None
        self.message = reason + "，需重新C/V标定"

    def stop(self, timestamp, reason="结束训练"):
        self._cancel(timestamp, reason)
        self.running = False
        self.message = reason

    def toggle(self, timestamp):
        if self.complete:
            self.message = "目标已完成，按R新建任务"
        elif self.running:
            self.stop(timestamp, "手动暂停，当前尝试取消")
        elif not self.calibration_valid:
            self.message = "尚未完成有效C/V标定"
        else:
            self.running = True
            self._reset_cycle()
            self.message = "请先坐稳，等待准备完成"

    def update(self, left_knee, right_knee, trunk, hip, timestamp):
        """角度为本帧有效平滑值，hip为有效像素坐标；缺失时均可传None。"""
        if not math.isfinite(timestamp) or timestamp < 0 or (self.last_time is not None and timestamp <= self.last_time):
            raise ValueError("坐站时间戳必须严格递增且非负")
        gap = self.last_time is not None and timestamp - self.last_time > self.config["max_frame_gap_seconds"]
        self.last_time = timestamp
        angles = (left_knee, right_knee, trunk)
        valid = (self.calibration_valid and hip is not None and len(hip) == 2
                 and all(v is not None and math.isfinite(v) and 0 <= v <= 180 for v in angles)
                 and all(math.isfinite(v) for v in hip))
        self.progress = ((self.seated.hip[1] - hip[1]) / (self.seated.hip[1] - self.standing.hip[1])
                         if valid else None)
        if not self.running:
            return
        if gap or not valid:
            self._cancel(timestamp, "画面中断/全身关键点不足")
            self.progress = None
            return
        c = self.config
        reference_x = (self.standing.hip[0] + self.seated.hip[0]) / 2
        if (abs(hip[0] - reference_x) > c["max_horizontal_drift_scales"] * self.standing.scale_px
                or not -0.5 <= self.progress <= 1.5):
            self._cancel(timestamp, "超出标定区域，检查站位")
            return
        if self.attempt is not None and timestamp - self.attempt["started_seconds"] >= c["attempt_timeout_seconds"]:
            self._cancel(timestamp, "动作超时")
            return

        knee_min, knee_max = min(left_knee, right_knee), max(left_knee, right_knee)
        seated_enter = (knee_max <= self.seated_enter_knee and self.progress <= c["seated_enter_progress"]
                        and trunk <= c["seated_enter_trunk_deg"])
        seated_stay = (knee_max <= self.seated_exit_knee and self.progress <= c["seated_exit_progress"]
                       and trunk <= c["seated_exit_trunk_deg"])
        standing_enter = (knee_min >= c["standing_enter_knee_deg"] and self.progress >= c["standing_enter_progress"]
                          and trunk <= c["standing_enter_trunk_deg"])
        standing_stay = (knee_min >= c["standing_exit_knee_deg"] and self.progress >= c["standing_exit_progress"]
                         and trunk <= c["standing_exit_trunk_deg"])

        def seated_stable(seconds):
            if seated_enter and self.seated_since is None:
                self.seated_since = timestamp
            if not seated_stay:
                self.seated_since = None
            duration = 0.0 if self.seated_since is None else timestamp - self.seated_since
            if self.phase in ("WAIT_SEATED", "SITTING"):
                self.hold_progress = duration
            return self.seated_since is not None and duration >= seconds - 1e-9

        if self.phase == "WAIT_SEATED":
            self.message = "请坐稳，等待准备确认"
            if seated_stable(c["ready_seconds"]):
                self.phase = "READY"
                self.message = "准备完成，请起立"
            return
        if self.phase == "READY":
            if self.progress >= c["seated_exit_progress"]:
                self.attempt = {"started_seconds": timestamp, "max_hip_progress": self.progress,
                                "best_bilateral_knee_deg": knee_min, "standing_hold_seconds": 0.0,
                                "rise_seconds": None}
                self.phase = "RISING"
                self.seated_since = None
                self.hold_progress = 0.0
                self.message = "正在起立，请站直并稳定"
            return

        self.attempt["max_hip_progress"] = max(self.attempt["max_hip_progress"], self.progress)
        self.attempt["best_bilateral_knee_deg"] = max(self.attempt["best_bilateral_knee_deg"], knee_min)
        if self.phase == "RISING":
            if standing_enter and self.standing_since is None:
                self.standing_since = timestamp
            if not standing_stay:
                self.standing_since = None
            self.hold_progress = 0.0 if self.standing_since is None else timestamp - self.standing_since
            if self.standing_since is not None and self.hold_progress >= c["standing_seconds"] - 1e-9:
                self.attempt["standing_hold_seconds"] = self.hold_progress
                self.attempt["rise_seconds"] = timestamp - self.attempt["started_seconds"]
                self.phase = "STANDING"
                self.seated_since = None
                self.message = "站稳确认完成，请坐下"
            elif seated_stable(c["return_seconds"]):
                self._cancel(timestamp, "未站稳或未完全站起")
            else:
                self.message = "继续起立：双膝、髋高度和躯干需同时达标"
            return
        if self.phase == "STANDING":
            if self.progress <= c["descent_start_progress"]:
                self.phase = "SITTING"
                self.seated_since = None
                self.hold_progress = 0.0
                self.message = "正在坐下，请回到椅上坐稳"
            return
        if self.phase == "SITTING":
            if seated_stable(c["return_seconds"]):
                self.records.append({**self.attempt, "valid": True, "reason": "完整坐站周期",
                                     "ended_seconds": timestamp,
                                     "cycle_seconds": timestamp - self.attempt["started_seconds"]})
                self._reset_cycle()
                if self.complete:
                    self.running = False
                    self.message = "目标次数已完成"
                else:
                    self.message = "本次完成，请坐稳准备下一次"

    def snapshot(self):
        return {"schema_version": 1, "exercise": "sit_to_stand", "session_id": self.session_id,
                "created_at": self.created_at, "config": self.config,
                "calibration": {"standing": asdict(self.standing) if self.standing else None,
                                "seated": asdict(self.seated) if self.seated else None,
                                "currently_valid": self.calibration_valid},
                "valid_repetitions": self.count, "incomplete_attempts": self.incomplete_count,
                "target_reached": self.complete, "time_basis": "seconds_since_application_start",
                "measurement_note": "二维姿态周期，不检测椅面接触，不是临床评估",
                "records": self.records}
