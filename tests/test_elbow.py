"""肘屈伸状态机边界测试，不需要真人动作或摄像头。"""

import json
import math
from pathlib import Path
import tempfile
import unittest

from src.rehab.elbow import ElbowTrainer, validate_config
from src.rehab.records import save_session
from src.rehab.scoring import score_repetition
from tools.elbow_training import load_rehab_config


class Driver:
    """模拟每0.1秒输入一次角度，采用实际时间戳驱动规则。"""
    def __init__(self, **changes):
        self.trainer = ElbowTrainer({**load_rehab_config(), **changes})
        self.time = 0.0
        self.trainer.update(165, 0)
        self.trainer.toggle(0)

    def feed(self, angle, frames=1):
        for _ in range(frames):
            self.time = round(self.time + 0.1, 8)
            self.trainer.update(angle, self.time)
        return self.trainer

    def ready(self):
        self.feed(165, 5)
        assert self.trainer.phase == "READY"

    def bend(self):
        self.feed(130)
        self.feed(100)
        self.feed(75)

    def full_rep(self):
        self.ready()
        self.bend()
        self.feed(75, 8)
        assert self.trainer.phase == "RETURNING"
        self.feed(110)
        self.feed(165, 4)


class ElbowTests(unittest.TestCase):
    def test_starts_paused(self):
        t = ElbowTrainer(load_rehab_config())
        for i, angle in enumerate((165, 75, 75, 165)):
            t.update(angle, i * 0.1)
        self.assertEqual(t.count, 0)
        self.assertFalse(t.running)

    def test_five_full_cycles_complete_goal(self):
        d = Driver()
        for expected in range(1, 6):
            d.full_rep()
            self.assertEqual(d.trainer.count, expected)
        self.assertTrue(d.trainer.complete)
        self.assertFalse(d.trainer.running)
        self.assertEqual(d.trainer.incomplete_count, 0)

    def test_staying_extended_or_flexed_does_not_repeat(self):
        d = Driver()
        d.full_rep()
        d.feed(165, 20)
        self.assertEqual(d.trainer.count, 1)
        d.feed(75, 20)
        self.assertEqual(d.trainer.count, 1)

    def test_starting_flexed_cannot_count(self):
        d = Driver()
        d.feed(75, 20)
        d.feed(165, 5)
        self.assertEqual(d.trainer.count, 0)
        self.assertEqual(d.trainer.incomplete_count, 0)

    def test_insufficient_amplitude_records_one_incomplete(self):
        d = Driver()
        d.ready()
        d.feed(130, 5)
        d.feed(165, 10)
        self.assertEqual(d.trainer.count, 0)
        self.assertEqual(d.trainer.incomplete_count, 1)
        self.assertIsNone(d.trainer.records[0]["score"])

    def test_short_hold_not_counted(self):
        d = Driver()
        d.ready()
        d.bend()
        d.feed(75, 3)
        d.feed(165, 5)
        self.assertEqual(d.trainer.count, 0)
        self.assertEqual(d.trainer.incomplete_count, 1)

    def test_interrupted_hold_must_restart_continuously(self):
        d = Driver()
        d.ready()
        d.bend()
        d.feed(75, 5)
        d.feed(100)
        d.feed(75)
        d.feed(75, 5)
        self.assertEqual(d.trainer.phase, "HOLDING")
        d.feed(75, 3)
        self.assertEqual(d.trainer.phase, "RETURNING")

    def test_hold_hysteresis_tolerates_small_boundary_jitter(self):
        d = Driver()
        d.ready()
        d.bend()
        d.feed(85, 8)
        self.assertEqual(d.trainer.phase, "RETURNING")
        d.feed(165, 4)
        self.assertEqual(d.trainer.count, 1)

    def test_return_hysteresis_tolerates_small_boundary_jitter(self):
        d = Driver()
        d.ready()
        d.bend()
        d.feed(75, 8)
        d.feed(165)
        d.feed(155, 3)
        self.assertEqual(d.trainer.count, 1)

    def test_occlusion_cancels_and_requires_new_start(self):
        d = Driver()
        d.ready()
        d.bend()
        d.feed(None, 20)
        self.assertEqual(d.trainer.incomplete_count, 1)
        d.feed(75, 10)
        d.feed(165, 5)
        self.assertEqual(d.trainer.count, 0)
        d.full_rep()
        self.assertEqual(d.trainer.count, 1)

    def test_missing_point_when_waiting_is_not_failed_attempt(self):
        d = Driver()
        d.feed(None, 10)
        self.assertEqual(d.trainer.incomplete_count, 0)

    def test_pause_during_attempt_does_not_join_motion_after_resume(self):
        d = Driver()
        d.ready()
        d.bend()
        d.trainer.toggle(d.time)
        d.feed(75, 10)
        d.trainer.toggle(d.time)
        d.feed(75, 10)
        d.feed(165, 5)
        self.assertEqual(d.trainer.count, 0)
        self.assertEqual(d.trainer.incomplete_count, 1)

    def test_gap_cancels_attempt(self):
        d = Driver()
        d.ready()
        d.bend()
        d.time += 1
        d.trainer.update(75, d.time)
        self.assertEqual(d.trainer.incomplete_count, 1)
        self.assertEqual(d.trainer.phase, "WAIT_START")

    def test_timeout(self):
        d = Driver(attempt_timeout_seconds=2)
        d.ready()
        d.feed(130, 23)
        self.assertEqual(d.trainer.incomplete_count, 1)
        self.assertIn("超时", d.trainer.records[0]["reason"])

    def test_goal_cannot_be_exceeded_by_resuming(self):
        d = Driver(target_repetitions=1)
        d.full_rep()
        d.trainer.toggle(d.time)
        d.feed(75, 10)
        d.feed(165, 10)
        self.assertEqual(d.trainer.count, 1)
        self.assertFalse(d.trainer.running)

    def test_new_session_has_no_previous_counts_and_side_is_fixed(self):
        d = Driver()
        d.full_rep()
        new = ElbowTrainer(load_rehab_config(side="left"))
        self.assertEqual(new.count, 0)
        self.assertEqual(new.side, "left")
        self.assertNotEqual(new.session_id, d.trainer.session_id)

    def test_invalid_config_and_timestamp_rejected(self):
        for changes in ({"flex_enter_deg": 170}, {"hold_seconds": 0},
                        {"target_repetitions": True}, {"start_enter_deg": float("nan")}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_config({**load_rehab_config(), **changes})
        d = Driver()
        with self.assertRaises(ValueError):
            d.trainer.update(165, 0)

    def test_nonfinite_angle_cancels(self):
        d = Driver()
        d.ready()
        d.feed(130)
        d.feed(float("nan"))
        self.assertEqual(d.trainer.incomplete_count, 1)

    def test_score_bounds_and_no_score_without_completion(self):
        c = load_rehab_config()
        score = score_repetition(180, 0, 100, 100, c)
        self.assertTrue(all(0 <= v <= 100 for v in score.values()))
        d = Driver()
        self.assertIsNone(d.trainer.snapshot()["average_reference_score"])
        d.full_rep()
        self.assertEqual(d.trainer.last_score["total"], 100)

    def test_json_roundtrip_and_incomplete_not_in_average(self):
        d = Driver()
        d.full_rep()
        d.ready()
        d.feed(130)
        d.trainer.stop(d.time, "退出")
        with tempfile.TemporaryDirectory() as directory:
            path = save_session(d.trainer, directory)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["valid_repetitions"], 1)
            self.assertEqual(data["incomplete_attempts"], 1)
            self.assertEqual(data["average_reference_score"], 100)
            self.assertEqual(len(list(Path(directory).rglob("*.tmp"))), 0)

    def test_landmark_geometry_smoothing_and_counter_integration(self):
        """从合成关键点经过真实角度与平滑模块，验证5次完整链路。"""
        from tests.test_features import pose
        from src.features import extract_features
        from src.filters import TimeEMA
        trainer = ElbowTrainer(load_rehab_config())
        trainer.toggle(0)
        smoothing = TimeEMA()
        timestamp = 0.0
        for repetition in range(5):
            for angle, frames in ((165, 30), (70, 40), (165, 30)):
                for _ in range(frames):
                    timestamp = round(timestamp + 0.05, 8)
                    sample = pose(int(timestamp * 1000))
                    # 右肘为(410,180)，右肩至肘向量为(-30,-80)。
                    radians = math.radians(angle)
                    dx = -30 * math.cos(radians) + 80 * math.sin(radians)
                    dy = -30 * math.sin(radians) - 80 * math.cos(radians)
                    sample.landmarks[16].x = (410 + dx) / 640
                    sample.landmarks[16].y = (180 + dy) / 480
                    raw = extract_features(sample.landmarks, 640, 480).angles["right_elbow"]
                    trainer.update(smoothing.update("elbow", raw, timestamp), timestamp)
            self.assertEqual(trainer.count, repetition + 1)
        self.assertEqual(trainer.incomplete_count, 0)


if __name__ == "__main__":
    unittest.main()
