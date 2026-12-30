"""肘屈伸状态机：伸展准备→屈曲→连续保持→返回伸展→有效计数。

只接受当前选定侧有效的角度。遮挡、暂停和过长帧间隔均取消未完成尝试，
不跨越不可见区间补计次数；持续保持同一姿态也不会反复计数。
"""

from datetime import datetime, timedelta, timezone
import math
import uuid

from src.rehab.scoring import score_repetition


def validate_config(config):
    """拒绝互相矛盾或非有限配置，避免无法退出状态机。"""
    if config.get("side") not in ("left", "right"):
        raise ValueError("side必须为left或right")
    goal = config.get("target_repetitions")
    if isinstance(goal, bool) or not isinstance(goal, int) or goal <= 0:
        raise ValueError("目标次数必须为正整数")
    keys = ("start_enter_deg", "start_exit_deg", "movement_start_deg", "flex_enter_deg",
            "flex_exit_deg", "ready_seconds", "hold_seconds", "return_seconds",
            "attempt_timeout_seconds", "max_frame_gap_seconds", "stability_range_deg")
    for key in keys:
        value = config.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{key}必须为有限正数")
    if not (0 < config["flex_enter_deg"] < config["flex_exit_deg"]
            < config["movement_start_deg"] < config["start_exit_deg"]
            < config["start_enter_deg"] <= 180):
        raise ValueError("角度阈值顺序须为：屈曲进入<屈曲退出<开始运动<伸展退出<伸展进入≤180")
    if config["attempt_timeout_seconds"] <= config["hold_seconds"] + config["return_seconds"]:
        raise ValueError("尝试超时必须大于保持时间与返回确认时间之和")


class ElbowTrainer:
    """每个对象对应一侧、一个训练任务；使用真实秒数，不使用帧数计时。"""

    def __init__(self, config):
        validate_config(config)
        self.config = dict(config)
        self.side = config["side"]
        self.session_id = datetime.now(timezone(timedelta(hours=8))).strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:8]
        self.created_at = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
        self.running = False
        self.phase = "WAIT_START"
        self.message = "按空格开始；先让选定侧肩肘腕入镜"
        self.last_time = None
        self.ready_since = None
        self.return_since = None
        self.hold_since = None
        self.hold_angles = []
        self.attempt = None
        self.records = []
        self.last_score = None
        self.ready_angle = None
        self.hold_progress = 0.0

    @property
    def count(self):
        return sum(record["valid"] for record in self.records)

    @property
    def incomplete_count(self):
        return sum(not record["valid"] for record in self.records)

    @property
    def complete(self):
        return self.count >= self.config["target_repetitions"]

    def _reset_cycle(self):
        self.phase = "WAIT_START"
        self.ready_since = self.return_since = self.hold_since = None
        self.ready_angle = None
        self.hold_angles = []
        self.hold_progress = 0.0
        self.attempt = None

    def _cancel(self, reason, timestamp):
        if self.attempt is not None:
            self.records.append({**self.attempt, "valid": False, "reason": reason,
                                 "ended_seconds": timestamp, "score": None})
        self._reset_cycle()
        self.message = reason + "；请重新伸展准备"

    def toggle(self, timestamp):
        if self.complete:
            self.message = "目标已完成，按R开始新任务"
            return
        if self.running:
            self.stop(timestamp, "手动暂停")
        else:
            self.running = True
            self._reset_cycle()
            self.message = "请伸展手臂，稳定准备"

    def stop(self, timestamp, reason="结束任务"):
        """取消正在进行的尝试；保留已经完成的记录。"""
        self._cancel(reason, timestamp)
        self.running = False
        self.message = reason + ("（当前尝试未完成）" if self.records and self.records[-1]["ended_seconds"] == timestamp and not self.records[-1]["valid"] else "")

    def _enter_hold(self, angle, timestamp):
        self.phase = "HOLDING"
        self.hold_since = timestamp
        self.hold_angles = [angle]
        self.hold_progress = 0.0
        self.message = "已到达屈曲目标，请保持"

    def update(self, angle, timestamp):
        """angle应来自本帧有效且平滑后的选定侧肘角；无效时传None。"""
        if not math.isfinite(timestamp) or timestamp < 0:
            raise ValueError("时间戳必须为有限非负秒数")
        if self.last_time is not None and timestamp <= self.last_time:
            raise ValueError("动作时间戳必须严格递增")
        gap = self.last_time is not None and timestamp - self.last_time > self.config["max_frame_gap_seconds"]
        self.last_time = timestamp
        if not self.running:
            return
        if gap:
            self._cancel("画面中断，取消当前尝试", timestamp)
            return
        if angle is None or not math.isfinite(angle) or not 0 <= angle <= 180:
            self._cancel("选定侧关键点不足", timestamp)
            return
        c = self.config
        if self.attempt is not None and timestamp - self.attempt["started_seconds"] >= c["attempt_timeout_seconds"]:
            self._cancel("动作超时", timestamp)
            return

        if self.phase == "WAIT_START":
            if angle >= c["start_enter_deg"] and self.ready_since is None:
                self.ready_since = timestamp
                self.ready_angle = angle
            if angle < c["start_exit_deg"]:
                self.ready_since = None
                self.ready_angle = None
            if self.ready_since is not None:
                self.ready_angle = max(self.ready_angle, angle)
                self.message = "伸展准备中，请保持"
                if timestamp - self.ready_since >= c["ready_seconds"] - 1e-9:
                    self.phase = "READY"
                    self.message = "准备完成，请屈曲手臂"
            else:
                self.message = "请先伸展手臂至起始位"
            return

        if self.phase == "READY":
            self.ready_angle = max(self.ready_angle, angle)
            if angle <= c["movement_start_deg"]:
                self.attempt = {"side": self.side, "started_seconds": timestamp,
                                "start_angle_deg": self.ready_angle, "minimum_angle_deg": angle,
                                "hold_seconds": 0.0, "hold_range_deg": 0.0}
                self.phase = "FLEXING"
                self.message = "继续屈曲，达到目标角度"
                if angle <= c["flex_enter_deg"]:
                    self._enter_hold(angle, timestamp)
            return

        self.attempt["minimum_angle_deg"] = min(self.attempt["minimum_angle_deg"], angle)
        if self.phase == "FLEXING":
            self.message = "继续屈曲，幅度尚未达标"
            if angle >= c["start_enter_deg"]:
                self._cancel("幅度或保持不足，本次未完成", timestamp)
            elif angle <= c["flex_enter_deg"]:
                self._enter_hold(angle, timestamp)
            return

        if self.phase == "HOLDING":
            if angle > c["flex_exit_deg"]:
                self.phase = "FLEXING"
                self.hold_since = None
                self.hold_angles = []
                self.hold_progress = 0.0
                self.message = "保持中断，请重新屈曲到位"
                if angle >= c["start_enter_deg"]:
                    self._cancel("保持不足，本次未完成", timestamp)
                return
            self.hold_angles.append(angle)
            self.hold_progress = timestamp - self.hold_since
            if self.hold_progress >= c["hold_seconds"] - 1e-9:
                self.attempt["hold_seconds"] = self.hold_progress
                self.attempt["hold_range_deg"] = max(self.hold_angles) - min(self.hold_angles)
                self.phase = "RETURNING"
                self.message = "保持达标，请返回伸展起始位"
            else:
                self.message = f"保持：{self.hold_progress:.1f}/{c['hold_seconds']:.1f}秒"
            return

        # 返回时使用160/150度滞回：达到进入阈值后，略微晃动不会立即重置。
        if self.phase == "RETURNING":
            if angle >= c["start_enter_deg"] and self.return_since is None:
                self.return_since = timestamp
            if angle < c["start_exit_deg"]:
                self.return_since = None
            if self.return_since is not None:
                self.message = "返回确认中，请保持伸展"
                if timestamp - self.return_since >= c["return_seconds"] - 1e-9:
                    scores = score_repetition(self.attempt["start_angle_deg"],
                                              self.attempt["minimum_angle_deg"],
                                              self.attempt["hold_seconds"],
                                              self.attempt["hold_range_deg"], c)
                    self.records.append({**self.attempt, "valid": True, "reason": "完整动作",
                                         "ended_seconds": timestamp, "score": scores})
                    self.last_score = scores
                    self._reset_cycle()
                    if self.complete:
                        self.running = False
                        self.message = "目标次数已完成，结果已记录"
                    else:
                        self.message = "本次完成；请保持伸展准备下一次"

    def snapshot(self):
        """只导出配置和单次结果，不导出视频或逐帧关键点。"""
        scores = [r["score"]["total"] for r in self.records if r["valid"]]
        return {"schema_version": 1, "exercise": "elbow_flexion_extension",
                "session_id": self.session_id, "created_at": self.created_at,
                "config": self.config, "side": self.side, "valid_repetitions": self.count,
                "incomplete_attempts": self.incomplete_count, "target_reached": self.complete,
                "average_reference_score": round(sum(scores) / len(scores), 1) if scores else None,
                "time_basis": "seconds_since_application_start",
                "score_note": "二维演示规则参考分，不是临床评估分数",
                "records": self.records}
