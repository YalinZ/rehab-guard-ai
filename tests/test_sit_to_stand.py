"""坐站完整周期、联合条件、标定失效与落盘测试；不调用摄像头。"""

import json
import tempfile
import unittest

from src.calibration import Baseline
from src.rehab.sit_to_stand import SitToStandTrainer, validate_config
from src.rehab.records import save_session
from tools.sit_to_stand_training import load_sit_config


class Driver:
    def __init__(self, **changes):
        self.trainer = SitToStandTrainer({**load_sit_config(), **changes})
        self.trainer.bind_baselines(Baseline((320, 250), 330, 0), Baseline((320, 300), 330, 0))
        self.trainer.toggle(0)
        self.time = 0.0

    def feed(self, knee, progress, frames=1, trunk=0, right=None, x=320):
        for _ in range(frames):
            self.time = round(self.time + 0.1, 8)
            hip = None if progress is None else (x, 300 - progress * 50)
            self.trainer.update(knee, knee if right is None else right, trunk, hip, self.time)

    def ready(self):
        self.feed(100, 0, 6)
        assert self.trainer.phase == "READY"

    def stand(self):
        self.feed(140, 0.4)
        self.feed(165, 1, 7)
        assert self.trainer.phase == "STANDING"

    def sit(self):
        self.feed(130, 0.4)
        self.feed(100, 0, 6)

    def full_rep(self):
        self.ready()
        self.stand()
        self.sit()


class SitToStandTests(unittest.TestCase):
    def test_calibration_required_and_initially_paused(self):
        t = SitToStandTrainer(load_sit_config())
        t.toggle(0)
        self.assertFalse(t.running)
        self.assertFalse(t.calibration_valid)

    def test_five_complete_cycles(self):
        d = Driver()
        for expected in range(1, 6):
            d.full_rep()
            self.assertEqual(d.trainer.count, expected)
        self.assertTrue(d.trainer.complete)
        self.assertFalse(d.trainer.running)
        self.assertEqual(d.trainer.incomplete_count, 0)

    def test_standing_without_return_does_not_count(self):
        d = Driver()
        d.ready()
        d.stand()
        d.feed(165, 1, 20)
        self.assertEqual(d.trainer.count, 0)

    def test_starting_standing_must_first_sit(self):
        d = Driver()
        d.feed(165, 1, 20)
        d.feed(100, 0, 6)
        self.assertEqual(d.trainer.count, 0)
        self.assertEqual(d.trainer.phase, "READY")

    def test_chair_rocking_does_not_start_attempt(self):
        d = Driver()
        d.ready()
        for _ in range(10):
            d.feed(125, 0.15)
            d.feed(100, 0)
        self.assertEqual(d.trainer.count, 0)
        self.assertEqual(d.trainer.incomplete_count, 0)

    def test_hip_rise_without_knee_extension_not_counted(self):
        d = Driver()
        d.ready()
        d.feed(140, 1, 10)
        d.feed(100, 0, 6)
        self.assertEqual(d.trainer.count, 0)
        self.assertEqual(d.trainer.incomplete_count, 1)

    def test_knee_extension_without_hip_rise_not_counted(self):
        d = Driver()
        d.ready()
        d.feed(165, 0, 10)
        self.assertEqual(d.trainer.count, 0)
        self.assertEqual(d.trainer.phase, "READY")

    def test_both_knees_required_to_confirm_standing(self):
        d = Driver()
        d.ready()
        d.feed(165, 1, 10, right=140)
        d.feed(100, 0, 6)
        self.assertEqual(d.trainer.count, 0)
        self.assertEqual(d.trainer.incomplete_count, 1)

    def test_standing_hold_must_be_continuous(self):
        d = Driver()
        d.ready()
        d.feed(140, 0.4)
        d.feed(165, 1, 4)
        d.feed(140, 0.6)
        d.feed(165, 1, 4)
        self.assertEqual(d.trainer.phase, "RISING")
        d.feed(165, 1, 3)
        self.assertEqual(d.trainer.phase, "STANDING")

    def test_standing_hysteresis_tolerates_small_jitter(self):
        d = Driver()
        d.ready()
        d.feed(140, 0.4)
        d.feed(165, 1)
        d.feed(155, 0.8, 6)
        self.assertEqual(d.trainer.phase, "STANDING")

    def test_seated_confirmation_must_be_stable(self):
        d = Driver()
        d.ready()
        d.stand()
        d.feed(130, 0.4)
        d.feed(100, 0, 3)
        d.feed(145, 0.4)
        d.feed(100, 0, 3)
        self.assertEqual(d.trainer.count, 0)
        d.feed(100, 0, 3)
        self.assertEqual(d.trainer.count, 1)

    def test_normal_forward_lean_during_rise_is_not_instant_failure(self):
        d = Driver()
        d.ready()
        d.feed(140, 0.4, trunk=45)
        d.feed(165, 1, 7)
        d.sit()
        self.assertEqual(d.trainer.count, 1)

    def test_occlusion_cancels_once_and_requires_seated_restart(self):
        d = Driver()
        d.ready()
        d.stand()
        d.feed(None, None, 10)
        self.assertEqual(d.trainer.incomplete_count, 1)
        d.feed(100, 0, 6)
        self.assertEqual(d.trainer.count, 0)
        d.full_rep()
        self.assertEqual(d.trainer.count, 1)

    def test_pause_cannot_join_half_cycles(self):
        d = Driver()
        d.ready()
        d.stand()
        d.trainer.toggle(d.time)
        d.feed(100, 0, 10)
        d.trainer.toggle(d.time)
        d.feed(100, 0, 6)
        self.assertEqual(d.trainer.count, 0)
        self.assertEqual(d.trainer.incomplete_count, 1)

    def test_frame_gap_cancels(self):
        d = Driver()
        d.ready()
        d.feed(140, 0.4)
        d.time += 1
        d.trainer.update(165, 165, 0, (320, 250), d.time)
        self.assertEqual(d.trainer.incomplete_count, 1)

    def test_timeout(self):
        d = Driver(attempt_timeout_seconds=2)
        d.ready()
        d.feed(140, 0.4, 24)
        self.assertEqual(d.trainer.incomplete_count, 1)
        self.assertIn("超时", d.trainer.records[0]["reason"])

    def test_calibration_invalidation_stops_and_preserves_results(self):
        d = Driver()
        d.full_rep()
        d.ready()
        d.feed(140, 0.4)
        d.trainer.invalidate_calibration(d.time, "跟踪丢失")
        self.assertEqual(d.trainer.count, 1)
        self.assertEqual(d.trainer.incomplete_count, 1)
        self.assertFalse(d.trainer.running)
        self.assertFalse(d.trainer.calibration_valid)
        d.trainer.toggle(d.time)
        self.assertFalse(d.trainer.running)

    def test_bad_calibration_and_rebind_with_results_rejected(self):
        t = SitToStandTrainer(load_sit_config())
        with self.assertRaises(ValueError):
            t.bind_baselines(Baseline((320, 250), 330, 0), Baseline((320, 255), 330, 0))
        with self.assertRaises(ValueError):
            t.bind_baselines(Baseline((320, 250), 330, 0), Baseline((500, 300), 330, 0))
        d = Driver()
        d.full_rep()
        d.trainer.stop(d.time)
        with self.assertRaises(ValueError):
            d.trainer.bind_baselines(d.trainer.standing, d.trainer.seated)

    def test_out_of_region_cancels(self):
        d = Driver()
        d.ready()
        d.feed(140, 0.4)
        d.feed(165, 1, x=500)
        self.assertEqual(d.trainer.incomplete_count, 1)

    def test_goal_stops_counter(self):
        d = Driver(target_repetitions=1)
        d.full_rep()
        d.trainer.toggle(d.time)
        d.feed(165, 1, 10)
        d.feed(100, 0, 10)
        self.assertEqual(d.trainer.count, 1)
        self.assertFalse(d.trainer.running)

    def test_json_filename_does_not_overwrite_elbow(self):
        d = Driver()
        d.full_rep()
        with tempfile.TemporaryDirectory() as directory:
            path = save_session(d.trainer, directory)
            self.assertEqual(path.name, "sit_to_stand.json")
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["exercise"], "sit_to_stand")
            self.assertEqual(data["valid_repetitions"], 1)
            self.assertIsNotNone(data["calibration"]["standing"])

    def test_invalid_config_and_nonincreasing_time(self):
        for changes in ({"target_repetitions": 0}, {"standing_enter_knee_deg": 120},
                        {"seated_exit_progress": 0.9}, {"standing_seconds": float("nan")}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_config({**load_sit_config(), **changes})
        d = Driver()
        d.feed(100, 0)
        with self.assertRaises(ValueError):
            d.trainer.update(100, 100, 0, (320, 300), d.time)

    def test_pose_calibration_feature_and_counter_integration(self):
        """实际几何/平滑/标定模块输出接入计数器，验证5周期。"""
        from src.feature_pipeline import FeaturePipeline
        from src.filters import TimeEMA
        from tests.test_features import pose
        from tools.feature_preview import load_config
        pipeline = FeaturePipeline(load_config())
        pipeline.request_calibration("standing")
        for t in range(100, 3200, 100):
            pipeline.update(pose(t), 640, 480)
        pipeline.request_calibration("seated")
        for t in range(3200, 6400, 100):
            pipeline.update(pose(t, seated=True), 640, 480)
        trainer = SitToStandTrainer(load_sit_config())
        trainer.bind_baselines(pipeline.calibrator.standing, pipeline.calibrator.seated)
        trainer.toggle(6.3)
        timestamp = 6300
        hip_filter = TimeEMA()
        for repetition in range(5):
            for seated, frames in ((True, 12), (False, 20), (True, 20)):
                for _ in range(frames):
                    timestamp += 100
                    result = pipeline.update(pose(timestamp, seated=seated), 640, 480)
                    x = hip_filter.update("x", result.raw.hip[0], timestamp / 1000)
                    y = hip_filter.update("y", result.raw.hip[1], timestamp / 1000)
                    trainer.update(result.smoothed["left_knee"], result.smoothed["right_knee"],
                                   result.smoothed["trunk"], (x, y), timestamp / 1000)
            self.assertEqual(trainer.count, repetition + 1)
        self.assertEqual(trainer.incomplete_count, 0)


if __name__ == "__main__":
    unittest.main()
