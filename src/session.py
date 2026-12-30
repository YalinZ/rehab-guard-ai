"""统一会话：隔离动作任务、切换模式、统计有效时长并保留告警处置。

仅运行当前选中的功能：康复训练期间不并行执行跌倒监护。
同一动作重新进入或切侧会新建子任务，历史结果保留在总报告中。
"""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import uuid

from src.feature_pipeline import FeaturePipeline
from src.filters import TimeEMA
from src.rehab.elbow import ElbowTrainer
from src.rehab.sit_to_stand import SitToStandTrainer
from src.safety.fall_detector import FallDetector
from tools.safety_monitor import make_sample


class AppSession:
    def __init__(self, configs, participant="匿名参与者", source="camera", metadata=None):
        self.configs = deepcopy(configs)
        self.participant = participant
        self.source = source
        self.metadata = metadata or {}
        now = datetime.now(timezone(timedelta(hours=8)))
        self.session_id = now.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:8]
        self.created_at = now.isoformat(timespec="seconds")
        self.pipeline = FeaturePipeline(self.configs["features"])
        self.hip_filter = TimeEMA()
        self.detector = FallDetector(self.configs["safety"], source)
        self.mode = "elbow"
        self.tasks = []
        self.current = None
        self._new_trainer()
        self.last_t = 0.0
        self.last_result = self.last_sample = None
        self.last_quality = False
        self.last_mode = self.mode
        self.dimensions = None
        self.signature = None
        self.finished = False
        self.final_snapshot = None
        self.processed_frames = 0
        self.inference_total_ms = 0.0
        self.message = "当前为肘屈伸，空格开始；1肘 2坐站 3监护"
        self.revision = 0
        self.metrics = {key: 0.0 for key in ("training_seconds", "training_valid_seconds",
                        "training_unreliable_seconds", "monitoring_seconds", "monitoring_valid_seconds",
                        "monitoring_unreliable_seconds", "idle_seconds")}

    def _new_trainer(self):
        if self.mode == "safety":
            self.current = None
            return
        trainer = (ElbowTrainer(self.configs["elbow"]) if self.mode == "elbow"
                   else SitToStandTrainer(self.configs["sit"]))
        self.current = {"mode": self.mode, "started": False, "trainer": trainer}
        self.tasks.append(self.current)
        self.signature = None

    @property
    def trainer(self):
        return self.current["trainer"] if self.current else None

    @property
    def total_count(self):
        return sum(task["trainer"].count for task in self.tasks)

    def _stop_training(self, reason):
        if self.trainer is not None:
            self.trainer.stop(self.last_t, reason)

    def switch(self, mode):
        if mode not in ("elbow", "sit", "safety"):
            raise ValueError("不合法的功能模式")
        if self.finished or mode == self.mode:
            return
        if self.detector.active is not None:
            self.message = "请先A确认、恢复直立并R复位，不能切换隐藏事件"
            return
        self._stop_training("切换模式，取消半次动作")
        if self.detector.armed:
            self.detector.toggle(self.last_t)
        self.mode = mode
        self._new_trainer()
        self.pipeline.filter.clear()
        self.pipeline.reset_motion()
        self.hip_filter.clear()
        self.last_quality = False
        self.message = "已切换，历史结果保留；按空格开始"
        self.revision += 1

    def action(self, action):
        """按钮与键盘调用同一入口，避免两套行为不一致。"""
        if self.finished:
            self.message = "本次任务已结束；O查看报告，Q退出"
            return
        if action in ("elbow", "sit", "safety"):
            self.switch(action)
            return
        if action == "toggle":
            if self.mode == "safety":
                self.detector.toggle(self.last_t)
            else:
                self.trainer.toggle(self.last_t)
                if self.trainer.running:
                    self.current["started"] = True
            self.message = self.detector.message if self.mode == "safety" else self.trainer.message
            self.hip_filter.clear()
        elif action in ("left", "right") and self.mode == "elbow":
            if action != self.trainer.side:
                self._stop_training("切换训练侧")
                self.configs["elbow"]["side"] = action
                self._new_trainer()
                self.pipeline.filter.clear()
                self.message = "已切换训练侧，历史保留；空格开始新子任务"
        elif action == "reset":
            if self.mode == "safety":
                self.detector.reset(self.last_t)
            else:
                self._stop_training("新建动作任务")
                self._new_trainer()
                self.hip_filter.clear()
                self.pipeline.filter.clear()
            self.message = self.detector.message if self.mode == "safety" else "旧子任务已保留，空格开始新子任务"
        elif action == "ack":
            self.detector.acknowledge(self.last_t)
            self.message = self.detector.message
        elif action in ("standing", "seated", "clear"):
            if self.mode == "elbow":
                self.message = "肘屈伸无需全身标定；坐站或监护模式使用C/V"
                return
            if self.mode == "safety" and action == "seated":
                self.message = "安全监护仅需C站立标定"
                return
            if self.detector.active and self.detector.active["acknowledged_seconds"] is None:
                self.message = "不能清除未确认事件，请先人工查看并A确认"
                return
            if action == "clear":
                self.pipeline.clear()
            elif not self.pipeline.request_calibration(action):
                self.message = self.pipeline.calibrator.message
                return
            if self.mode == "sit":
                self._stop_training("重新标定，新建动作任务")
                self._new_trainer()
            elif self.detector.armed and self.detector.active is None:
                self.detector.toggle(self.last_t)
            self.detector.set_baseline(self.pipeline.calibrator.standing)
            self.hip_filter.clear()
            self.message = "标定中，请按右侧提示保持稳定"
        self.revision += 1

    def update(self, pose, width, height):
        if self.finished:
            return self.last_result
        t = pose.timestamp_ms / 1000.0
        if self.last_result is not None and t <= self.last_t:
            raise ValueError("统一会话时间戳必须严格递增")
        training_active = self.trainer is not None and self.trainer.running
        monitoring_active = self.mode == "safety" and self.detector.armed
        old_records = sum(len(task["trainer"].records) for task in self.tasks)
        old_safety_revision = self.detector.revision
        result = self.pipeline.update(pose, width, height)
        if self.dimensions is not None and self.dimensions != (width, height):
            self._stop_training("分辨率变化，需重新开始")
        self.dimensions = (width, height)
        calibrator = self.pipeline.calibrator
        self.detector.set_baseline(calibrator.standing)
        sample = make_sample(result, calibrator.standing, t)
        self.detector.update(sample)

        if self.mode == "elbow":
            angle = result.smoothed[self.trainer.side + "_elbow"]
            quality = angle is not None
            self.trainer.update(angle, t)
        elif self.mode == "sit":
            signature = (calibrator.standing, calibrator.seated)
            if signature != self.signature:
                if all(base is not None for base in signature) and calibrator.mode is None:
                    try:
                        self.trainer.bind_baselines(*signature)
                    except ValueError as error:
                        calibrator.seated = None
                        calibrator.message = str(error) + "，请重试V"
                        signature = (calibrator.standing, None)
                elif self.trainer.calibration_valid:
                    self.trainer.invalidate_calibration(t, "标定失效，训练暂停")
                self.signature = signature
                self.hip_filter.clear()
            quality = result.raw.full_body and result.hip_drop is not None and self.trainer.calibration_valid
            hip = result.raw.hip if quality else None
            x = self.hip_filter.update("x", hip[0] if hip else None, t)
            y = self.hip_filter.update("y", hip[1] if hip else None, t)
            self.trainer.update(result.smoothed["left_knee"], result.smoothed["right_knee"],
                                result.smoothed["trunk"], (x, y) if x is not None and y is not None else None, t)
        else:
            quality = self.detector.last_sample_valid

        # 统计只到最后一帧，使用当前功能的连续帧间隔限制。
        dt = t - self.last_t
        config_key = {"elbow": "elbow", "sit": "sit", "safety": "safety"}[self.mode]
        reliable_interval = (quality and self.last_quality and self.last_mode == self.mode
                             and dt <= self.configs[config_key]["max_frame_gap_seconds"])
        if training_active:
            self.metrics["training_seconds"] += dt
            self.metrics["training_valid_seconds" if reliable_interval else "training_unreliable_seconds"] += dt
        elif monitoring_active:
            self.metrics["monitoring_seconds"] += dt
            self.metrics["monitoring_valid_seconds" if reliable_interval else "monitoring_unreliable_seconds"] += dt
        else:
            self.metrics["idle_seconds"] += dt
        self.last_t, self.last_quality, self.last_mode = t, quality, self.mode
        self.processed_frames += 1
        self.inference_total_ms += getattr(pose, "inference_ms", 0.0)
        self.last_result, self.last_sample = result, sample
        if (sum(len(task["trainer"].records) for task in self.tasks) != old_records
                or self.detector.revision != old_safety_revision):
            self.revision += 1
        return result

    def snapshot(self):
        if self.final_snapshot is not None:
            return deepcopy(self.final_snapshot)
        tasks = [{"mode": task["mode"], "started": task["started"], **task["trainer"].snapshot()}
                 for task in self.tasks]
        valid = sum(task["valid_repetitions"] for task in tasks)
        goal = sum(task["config"]["target_repetitions"] for task in tasks if task["started"])
        scores = [record["score"]["total"] for task in tasks for record in task["records"]
                  if record["valid"] and record.get("score") is not None]
        return deepcopy({"schema_version": 1, "software_version": "0.7.0", "session_id": self.session_id,
                         "created_at": self.created_at, "participant": self.participant, "source": self.source,
                         "finished": self.finished, "review_status": "待人工复核",
                         "time_basis": "seconds_since_application_start; statistics_end_at_last_frame",
                         "elapsed_seconds": round(self.last_t, 3), "metrics": self.metrics,
                         "valid_repetitions": valid,
                         "incomplete_attempts": sum(task["incomplete_attempts"] for task in tasks),
                         "started_task_goal": goal, "completion_percent": round(valid / goal * 100, 1) if goal else None,
                         "elbow_average_reference_score": round(sum(scores) / len(scores), 1) if scores else None,
                         "configs": self.configs, "metadata": self.metadata, "tasks": tasks,
                         "performance": {"processed_frames": self.processed_frames,
                                         "average_model_ms": self.inference_total_ms / self.processed_frames if self.processed_frames else None,
                                         "processing_fps": self.processed_frames / self.last_t if self.last_t >= 0.1 else None},
                         "safety": self.detector.snapshot(), "monitoring_policy": "仅安全监护模式启用，康复模式不并行监护"})

    def finish(self):
        """幂等结束：保留未完成和未处置事件，不因重复保存改变报告。"""
        if self.finished:
            return self.snapshot()
        self._stop_training("统一任务结束")
        self.detector.close()
        self.finished = True
        self.message = "任务已结束，报告已生成；O查看，Q退出"
        self.final_snapshot = self.snapshot()
        self.revision += 1
        return self.snapshot()
