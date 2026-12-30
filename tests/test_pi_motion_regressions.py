"""fix2: 正面投影、低帧率、肩髋跟踪与真实中断的回归验证。"""

import unittest

from main import load_configs
from src.feature_pipeline import FeaturePipeline
from src.safety.demo import DemoSource
from src.safety.fall_detector import FallDetector
from src.session import AppSession
from tests.test_features import pose, calibrated_pipeline
from tools.safety_monitor import make_sample, load_safety_config


def frontal_pose(timestamp, seated=False):
    sample = pose(timestamp)
    if seated:
        # 正面投影下，大腿朝向镜头，二维膝角仍为180度。
        for index in (11, 12):
            sample.landmarks[index].y = 150 / 480
        for index in (23, 24):
            sample.landmarks[index].y = 300 / 480
        for index in (25, 26):
            sample.landmarks[index].y = 365 / 480
    return sample


class PiMotionTests(unittest.TestCase):
    def test_frontal_calibration_and_five_cycles_at_2_5_fps(self):
        app = AppSession(load_configs())
        app.switch('sit')
        timestamp = 0

        def feed(seated, frames):
            nonlocal timestamp
            for _ in range(frames):
                timestamp += 400
                app.update(frontal_pose(timestamp, seated), 640, 480)

        app.action('standing')
        feed(False, 18)
        self.assertIsNotNone(app.pipeline.calibrator.standing)
        # C后没有坐姿进度，但已有站姿髋位移。
        self.assertIsNone(app.trainer.progress)
        self.assertAlmostEqual(app.last_result.hip_drop, 0)
        app.action('seated')
        feed(True, 18)
        self.assertTrue(app.trainer.calibration_valid)
        self.assertAlmostEqual(app.pipeline.calibrator.seated.knees[0], 180)
        app.action('toggle')
        for expected in range(1, 6):
            feed(True, 8)
            feed(False, 10)
            feed(True, 10)
            self.assertEqual(app.trainer.count, expected)
        self.assertFalse(app.trainer.running)
        self.assertEqual(app.trainer.incomplete_count, 0)

    def test_sit_progress_does_not_require_velocity_recovery(self):
        app = AppSession(load_configs())
        app.switch('sit')
        app.action('standing')
        for t in range(100, 3300, 100):
            app.update(pose(t), 640, 480)
        app.action('seated')
        for t in range(3300, 6500, 100):
            app.update(pose(t, seated=True), 640, 480)
        app.pipeline.reset_motion()
        result = app.update(pose(6500, seated=True), 640, 480)
        self.assertIsNone(result.down_speed)
        self.assertIsNotNone(app.trainer.progress)

    def test_ankle_occlusion_keeps_motion_but_hip_loss_breaks_chain(self):
        pipeline = calibrated_pipeline()
        for t in range(3200, 4000, 100):
            result = pipeline.update(pose(t, hidden=(27, 28)), 640, 480)
        self.assertFalse(result.raw.full_body)
        self.assertIsNotNone(result.hip_drop)
        self.assertIsNotNone(result.down_speed)
        self.assertTrue(make_sample(result, pipeline.calibrator.standing, 3.9).valid)
        result = pipeline.update(pose(4000, hidden=(23,)), 640, 480)
        self.assertIsNone(result.hip_drop)
        self.assertIsNone(result.down_speed)

    def test_true_frame_gap_still_suppresses_velocity(self):
        pipeline = calibrated_pipeline()
        for t in range(3200, 4000, 100):
            pipeline.update(pose(t), 640, 480)
        result = pipeline.update(pose(4800), 640, 480)
        self.assertIsNotNone(pipeline.calibrator.standing)
        self.assertIsNone(result.down_speed)

    def test_fall_alarm_with_ankles_occluded_after_calibration(self):
        pipeline = FeaturePipeline(load_configs()['features'])
        detector = FallDetector(load_safety_config(), 'synthetic_demo')
        demo = DemoSource()
        pipeline.request_calibration('standing')
        for t in range(100, 3300, 100):
            pipeline.update(demo.pose(t), 640, 480)
        detector.set_baseline(pipeline.calibrator.standing)
        detector.toggle(3.2)
        for t in range(3300, 7500, 100):
            if t == 4500:
                demo.trigger(4.5)
            sample = demo.pose(t)
            # DemoPoint是冻结类型，替换踝点模拟低置信度。
            from dataclasses import replace
            points = list(sample.landmarks)
            for index in (27, 28):
                points[index] = replace(points[index], visibility=0.1)
            sample = replace(sample, landmarks=tuple(points))
            result = pipeline.update(sample, 640, 480)
            detector.update(make_sample(result, pipeline.calibrator.standing, t / 1000))
        self.assertEqual(detector.state, 'ALARM')
        self.assertEqual(len(detector.events), 1)


if __name__ == '__main__':
    unittest.main()
