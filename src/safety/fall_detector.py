"""时序跌倒候选检测：快速下降+倾角变化，继而低位持续才报警。

跟踪丢失不直接判跌倒。已存在候选时丢失跟踪，保留待人工复核事件。
报警与待复核状态均锁存，必须先A确认，再满足有效直立条件后R复位。
"""

from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
import math
import uuid


@dataclass(frozen=True)
class SafetySample:
    timestamp: float
    hip_drop: float | None
    shoulder_drop: float | None
    down_speed: float | None
    trunk: float | None
    valid: bool


def validate_config(config):
    keys = ("rapid_speed_scales_per_second", "recent_motion_seconds", "minimum_window_drop_scales",
            "tilt_enter_deg", "minimum_tilt_change_deg", "low_hip_enter_scales",
            "low_shoulder_enter_scales", "low_hip_exit_scales", "low_shoulder_exit_scales",
            "tilt_exit_deg", "confirm_seconds", "candidate_timeout_seconds", "max_frame_gap_seconds",
            "recovery_seconds", "upright_trunk_deg", "upright_hip_tolerance_scales", "reset_upright_seconds")
    for key in keys:
        value = config.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{key}必须为有限正数")
    if not 0 < config["upright_trunk_deg"] < config["tilt_exit_deg"] < config["tilt_enter_deg"] < 180:
        raise ValueError("直立、倾角退出、倾角进入阈值顺序不合法")
    if config["low_hip_exit_scales"] >= config["low_hip_enter_scales"]:
        raise ValueError("髋部低位退出门槛应小于进入门槛")
    if config["low_shoulder_exit_scales"] >= config["low_shoulder_enter_scales"]:
        raise ValueError("肩部低位退出门槛应小于进入门槛")
    if config["candidate_timeout_seconds"] <= config["confirm_seconds"]:
        raise ValueError("候选超时应大于确认时间")


class FallDetector:
    def __init__(self, config, source="camera"):
        validate_config(config)
        if source not in ("camera", "synthetic_demo"):
            raise ValueError("输入来源不合法")
        self.config = dict(config)
        self.source = source
        now = datetime.now(timezone(timedelta(hours=8)))
        self.session_id = now.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:8]
        self.created_at = now.isoformat(timespec="seconds")
        self.baseline = None
        self.armed = False
        self.state = "DISARMED"
        self.message = "请C站立标定，再按空格启动监护"
        self.events = []
        self.active = None
        self.revision = 0
        self.last_time = None
        self.history = deque()
        self.valid_since = None
        self.upright_since = None
        self.low_since = None
        self.confirm_progress = 0.0
        self.last_sample_valid = False

    @property
    def alarm_sounding(self):
        return self.state == "ALARM" and self.active is not None and self.active["acknowledged_seconds"] is None

    def set_baseline(self, baseline):
        """基线失效不清除已锁存告警；事件保留创建时的基线快照。"""
        if baseline == self.baseline:
            return
        self.baseline = baseline
        self.history.clear()
        self.valid_since = self.upright_since = None
        self.last_sample_valid = False
        self.revision += 1
        if self.active is not None and self.state == "CANDIDATE":
            self._uncertain(self.last_time or 0, "候选期间标定改变或失效")

    def toggle(self, timestamp):
        if self.active is not None:
            self.message = "事件尚未处置，请先A确认、再R复位"
            return
        if self.armed:
            self.armed = False
            self.state = "DISARMED"
            self.message = "监护已暂停"
        elif self.baseline is None:
            self.message = "请先C完成站立标定"
        else:
            self.armed = True
            self.state = "MONITORING"
            self.history.clear()
            self.valid_since = self.upright_since = None
            self.message = "监护启动，等待连续有效画面"
        self.revision += 1

    def acknowledge(self, timestamp):
        if self.state not in ("ALARM", "UNCERTAIN") or self.active is None:
            self.message = "当前无锁存事件需要确认"
            return False
        if self.active["acknowledged_seconds"] is None:
            self.active["acknowledged_seconds"] = timestamp
            self.active["acknowledgement"] = "操作者按A确认，未判定事件真伪"
            self.revision += 1
        self.message = "已确认；恢复直立稳定后按R复位"
        return True

    def reset(self, timestamp):
        if self.active is None or self.state not in ("ALARM", "UNCERTAIN"):
            self.message = "当前没有需要复位的锁存事件"
            return False
        if self.active["acknowledged_seconds"] is None:
            self.message = "请先按A确认事件"
            return False
        fresh = self.last_time is not None and 0 <= timestamp - self.last_time <= self.config["max_frame_gap_seconds"]
        stable = self.upright_since is not None and timestamp - self.upright_since >= self.config["reset_upright_seconds"] - 1e-9
        if not (fresh and stable and self.last_sample_valid and self.baseline is not None):
            self.message = "需有效基线与直立稳定；缺基线时先C"
            return False
        self.active["reset_seconds"] = timestamp
        self.active["resolution"] = "人工确认后复位，事件真实性待复核"
        self.active = None
        self.state = "MONITORING" if self.armed else "DISARMED"
        self.history.clear()
        self.low_since = None
        self.confirm_progress = 0.0
        self.revision += 1
        self.message = "已复位，监护继续" if self.armed else "已复位，监护暂停"
        return True

    def _uncertain(self, timestamp, reason):
        self.state = "UNCERTAIN"
        self.active["status"] = "needs_review"
        self.active["uncertain_seconds"] = timestamp
        self.active["uncertain_reason"] = reason
        self.low_since = None
        self.confirm_progress = 0.0
        self.revision += 1
        self.message = "候选信息中断，请人工查看并A确认"

    def _cancel_candidate(self, timestamp, reason):
        self.active["status"] = "not_confirmed"
        self.active["ended_seconds"] = timestamp
        self.active["reason"] = reason
        self.active = None
        self.state = "MONITORING"
        self.low_since = None
        self.confirm_progress = 0.0
        self.history.clear()
        self.revision += 1
        self.message = "候选未确认：" + reason

    def update(self, sample):
        t = sample.timestamp
        if not math.isfinite(t) or t < 0 or (self.last_time is not None and t <= self.last_time):
            raise ValueError("监护时间戳必须严格递增且非负")
        gap = self.last_time is not None and t - self.last_time > self.config["max_frame_gap_seconds"]
        self.last_time = t
        values = (sample.hip_drop, sample.shoulder_drop, sample.down_speed, sample.trunk)
        valid = (sample.valid and self.baseline is not None and not gap
                 and all(v is not None and math.isfinite(v) for v in values)
                 and 0 <= sample.trunk <= 180)
        self.last_sample_valid = valid
        c = self.config
        upright = valid and sample.trunk <= c["upright_trunk_deg"] and abs(sample.hip_drop) <= c["upright_hip_tolerance_scales"]
        if upright:
            if self.upright_since is None:
                self.upright_since = t
        else:
            self.upright_since = None
        if not valid:
            self.valid_since = None
            self.history.clear()
            if self.state == "CANDIDATE":
                self._uncertain(t, "跟踪丢失、帧间隔或恢复保护，未直接判为跌倒")
            elif self.state not in ("ALARM", "UNCERTAIN") and self.armed:
                self.message = "无法可靠监测，请调整站位/重新C标定"
            return
        if self.valid_since is None:
            self.valid_since = t
        if self.state in ("ALARM", "UNCERTAIN") or not self.armed:
            return
        if t - self.valid_since < c["recovery_seconds"] - 1e-9:
            self.message = "恢复观察中，暂不判定新事件"
            return
        if self.state == "CANDIDATE":
            low_enter = (sample.hip_drop >= c["low_hip_enter_scales"]
                         and sample.shoulder_drop >= c["low_shoulder_enter_scales"]
                         and sample.trunk >= c["tilt_enter_deg"])
            low_stay = (sample.hip_drop >= c["low_hip_exit_scales"]
                        and sample.shoulder_drop >= c["low_shoulder_exit_scales"]
                        and sample.trunk >= c["tilt_exit_deg"])
            if low_enter and self.low_since is None:
                self.low_since = t
            if not low_stay:
                self.low_since = None
            self.confirm_progress = 0.0 if self.low_since is None else t - self.low_since
            if self.confirm_progress >= c["confirm_seconds"] - 1e-9:
                self.state = "ALARM"
                self.active["status"] = "suspected_fall"
                self.active["alarm_seconds"] = t
                self.active["confirmation_sample"] = asdict(sample)
                self.active["low_hold_seconds"] = self.confirm_progress
                self.revision += 1
                self.message = "疑似跌倒！请人工查看，按A确认静音"
            elif upright:
                self._cancel_candidate(t, "恢复直立")
            elif t - self.active["started_seconds"] >= c["candidate_timeout_seconds"]:
                self._cancel_candidate(t, "观察窗口内未达到连续低位条件")
            else:
                self.message = f"疑似候选观察：低位{self.confirm_progress:.1f}/{c['confirm_seconds']:.1f}秒"
            return

        self.history.append(sample)
        while self.history and t - self.history[0].timestamp > c["recent_motion_seconds"]:
            self.history.popleft()
        self.message = "监护中，当前无已确认告警"
        if len(self.history) < 2:
            return
        peak_speed = max(s.down_speed for s in self.history)
        window_drop = sample.hip_drop - min(s.hip_drop for s in self.history)
        tilt_change = sample.trunk - min(s.trunk for s in self.history)
        if (peak_speed >= c["rapid_speed_scales_per_second"]
                and window_drop >= c["minimum_window_drop_scales"]
                and sample.trunk >= c["tilt_enter_deg"]
                and tilt_change >= c["minimum_tilt_change_deg"]):
            self.active = {"event_id": uuid.uuid4().hex[:12], "source": self.source,
                           "status": "candidate", "started_seconds": t,
                           "baseline": asdict(self.baseline), "peak_down_speed": peak_speed,
                           "window_drop": window_drop, "tilt_change": tilt_change,
                           "candidate_sample": asdict(sample), "alarm_seconds": None,
                           "acknowledged_seconds": None, "reset_seconds": None}
            self.events.append(self.active)
            self.state = "CANDIDATE"
            self.low_since = None
            self.confirm_progress = 0.0
            self.revision += 1
            self.message = "快速下降与倾斜候选，检查低位持续"

    def close(self):
        """退出时保留未处置事件，不能把关闭程序记录为已确认或已复位。"""
        if self.state == "CANDIDATE":
            self._uncertain(self.last_time or 0, "程序退出，候选尚未完成观察")
        self.armed = False
        if self.active is None:
            self.state = "DISARMED"
        self.revision += 1

    def snapshot(self):
        return {"schema_version": 1, "session_id": self.session_id, "created_at": self.created_at,
                "source": self.source, "config": self.config,
                "baseline": asdict(self.baseline) if self.baseline else None,
                "armed": self.armed, "state": self.state,
                "time_basis": "seconds_since_application_start",
                "event_count": len(self.events),
                "suspected_fall_count": sum(e["alarm_seconds"] is not None for e in self.events),
                "note": "规则原型的疑似事件；人工确认仅表示已查看，不代表诊断或事件真伪",
                "events": self.events}
