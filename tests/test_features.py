"""用可控坐标与时间戳验证几何、标定和跟踪恢复，不需要摄像头。"""

from types import SimpleNamespace
import unittest

from src.features import angle_deg, extract_features
from src.filters import TimeEMA
from src.feature_pipeline import FeaturePipeline
from tools.feature_preview import load_config


def pose(timestamp_ms, *, dy=0, seated=False, hidden=(), absent=False):
    """合成站姿/坐姿。坐标仅用于软件测试，不是康复动作标准。"""
    pixels = {11: (260, 100), 12: (380, 100), 13: (230, 180), 14: (410, 180),
              15: (200, 260), 16: (440, 260), 23: (270, 250), 24: (370, 250),
              25: (270, 335), 26: (370, 335), 27: (270, 430), 28: (370, 430)}
    if seated:
        pixels.update({23: (270, 300), 24: (370, 300), 25: (220, 300),
                       26: (420, 300), 27: (220, 430), 28: (420, 430)})
    points = [SimpleNamespace(x=0.5, y=0.5, z=0.0, visibility=0.9, presence=0.9) for _ in range(33)]
    for index, (x, y) in pixels.items():
        points[index].x = x / 640
        points[index].y = (y + dy) / 480
    for index in hidden:
        points[index].visibility = 0.1
    return SimpleNamespace(timestamp_ms=timestamp_ms, landmarks=() if absent else tuple(points))


def calibrated_pipeline():
    pipeline = FeaturePipeline(load_config())
    pipeline.request_calibration("standing")
    for t in range(100, 3200, 100):
        pipeline.update(pose(t), 640, 480)
    assert pipeline.calibrator.standing is not None
    return pipeline


class GeometryTests(unittest.TestCase):
    def test_known_angles_and_degenerate_vector(self):
        self.assertAlmostEqual(angle_deg((1, 0), (0, 0), (0, 1)), 90)
        self.assertAlmostEqual(angle_deg((-1, 0), (0, 0), (1, 0)), 180)
        self.assertIsNone(angle_deg((0, 0), (0, 0), (1, 0)))

    def test_non_square_image_uses_pixel_coordinates(self):
        sample = pose(0)
        sample.landmarks[11].x, sample.landmarks[11].y = 100 / 640, 100 / 480
        sample.landmarks[13].x, sample.landmarks[13].y = 200 / 640, 100 / 480
        sample.landmarks[15].x, sample.landmarks[15].y = 300 / 640, 200 / 480
        result = extract_features(sample.landmarks, 640, 480)
        self.assertAlmostEqual(result.angles["left_elbow"], 135)

    def test_missing_wrist_only_invalidates_its_angle(self):
        result = extract_features(pose(0, hidden=(15,)).landmarks, 640, 480)
        self.assertIsNone(result.angles["left_elbow"])
        self.assertIsNotNone(result.angles["right_elbow"])
        self.assertTrue(result.full_body)

    def test_upright_trunk_is_zero(self):
        result = extract_features(pose(0).landmarks, 640, 480)
        self.assertAlmostEqual(result.angles["trunk"], 0)


class FilterTests(unittest.TestCase):
    def test_smoothing_respects_time_not_frame_count(self):
        slow, fast = TimeEMA(), TimeEMA()
        slow.update("x", 0, 0)
        fast.update("x", 0, 0)
        for t in (0.1, 0.2):
            a = slow.update("x", 100, t)
        for t in (0.05, 0.1, 0.15, 0.2):
            b = fast.update("x", 100, t)
        self.assertAlmostEqual(a, b)

    def test_invalid_value_and_gap_reset_filter(self):
        f = TimeEMA()
        f.update("x", 180, 0)
        self.assertIsNone(f.update("x", None, 0.1))
        self.assertEqual(f.update("x", 30, 0.2), 30)
        self.assertEqual(f.update("x", 90, 1.0), 90)


class PipelineTests(unittest.TestCase):
    def test_continuous_standing_calibration_and_fixed_scale(self):
        pipeline = calibrated_pipeline()
        self.assertAlmostEqual(pipeline.calibrator.standing.scale_px, 330)
        result = pipeline.update(pose(3200, dy=10), 640, 480)
        self.assertAlmostEqual(result.hip_drop, 10 / 330)

    def test_no_baseline_means_no_normalized_motion(self):
        result = FeaturePipeline(load_config()).update(pose(0), 640, 480)
        self.assertIsNone(result.hip_drop)
        self.assertIsNone(result.down_speed)
        self.assertIsNotNone(result.smoothed["left_elbow"])

    def test_calibration_requires_standing_pose(self):
        pipeline = FeaturePipeline(load_config())
        pipeline.request_calibration("standing")
        for t in range(100, 4500, 100):
            pipeline.update(pose(t, seated=True), 640, 480)
        self.assertIsNone(pipeline.calibrator.standing)

    def test_calibration_movement_restarts_timer(self):
        pipeline = FeaturePipeline(load_config())
        pipeline.request_calibration("standing")
        for t in range(100, 2000, 100):
            pipeline.update(pose(t), 640, 480)
        for t in range(2000, 3600, 100):
            pipeline.update(pose(t, dy=-20), 640, 480)
        self.assertIsNone(pipeline.calibrator.standing)

    def test_sitting_baseline_requires_standing_first(self):
        pipeline = FeaturePipeline(load_config())
        self.assertFalse(pipeline.request_calibration("seated"))
        pipeline = calibrated_pipeline()
        self.assertTrue(pipeline.request_calibration("seated"))
        for t in range(3200, 6300, 100):
            pipeline.update(pose(t, seated=True), 640, 480)
        self.assertIsNotNone(pipeline.calibrator.seated)
        self.assertEqual(pipeline.calibrator.seated.scale_px, pipeline.calibrator.standing.scale_px)

    def test_partial_occlusion_clears_only_affected_smoothed_value(self):
        pipeline = calibrated_pipeline()
        result = pipeline.update(pose(3200, hidden=(15,)), 640, 480)
        self.assertIsNone(result.smoothed["left_elbow"])
        self.assertIsNotNone(result.smoothed["right_elbow"])

    def test_recovery_does_not_compute_speed_across_occlusion(self):
        pipeline = calibrated_pipeline()
        for t in range(3200, 3800, 100):
            pipeline.update(pose(t), 640, 480)
        missing = pipeline.update(pose(3800, hidden=(23,)), 640, 480)
        self.assertIsNone(missing.down_speed)
        restored = pipeline.update(pose(3900, dy=20), 640, 480)
        self.assertIsNone(restored.down_speed)
        for t in range(4000, 4500, 100):
            restored = pipeline.update(pose(t, dy=20), 640, 480)
        self.assertAlmostEqual(restored.down_speed, 0)

    def test_velocity_uses_seconds_and_fixed_scale(self):
        pipeline = calibrated_pipeline()
        for t in range(3200, 3900, 100):
            pipeline.update(pose(t), 640, 480)
        result = pipeline.update(pose(3900, dy=10), 640, 480)
        self.assertAlmostEqual(result.down_speed, 10 / 0.1 / 330)

    def test_position_jump_restarts_velocity_observation(self):
        pipeline = calibrated_pipeline()
        # 调低测试阈值，以在画面内构造可控突跳。
        pipeline.config["max_jump_body_scales"] = 0.02
        for t in range(3200, 3900, 100):
            pipeline.update(pose(t), 640, 480)
        result = pipeline.update(pose(3900, dy=10), 640, 480)
        self.assertIsNone(result.down_speed)
        self.assertIn("突跳", result.motion_status)

    def test_long_loss_clears_personal_baselines(self):
        pipeline = calibrated_pipeline()
        for t in range(3200, 5400, 100):
            pipeline.update(pose(t, absent=True), 640, 480)
        self.assertIsNone(pipeline.calibrator.standing)
        self.assertIsNone(pipeline.calibrator.seated)

    def test_long_frame_gap_and_resolution_change_clear_baselines(self):
        pipeline = calibrated_pipeline()
        result = pipeline.update(pose(6000), 640, 480)
        self.assertIsNone(pipeline.calibrator.standing)
        self.assertIsNone(result.down_speed)
        pipeline = calibrated_pipeline()
        pipeline.update(pose(3200), 1280, 720)
        self.assertIsNone(pipeline.calibrator.standing)

    def test_short_frame_gap_suppresses_velocity(self):
        pipeline = calibrated_pipeline()
        result = pipeline.update(pose(3500), 640, 480)
        self.assertIsNotNone(pipeline.calibrator.standing)
        self.assertIsNone(result.down_speed)

    def test_non_increasing_timestamp_rejected(self):
        pipeline = FeaturePipeline(load_config())
        pipeline.update(pose(100), 640, 480)
        with self.assertRaises(ValueError):
            pipeline.update(pose(100), 640, 480)

    def test_new_standing_calibration_clears_previous_baseline(self):
        pipeline = calibrated_pipeline()
        pipeline.request_calibration("standing")
        self.assertIsNone(pipeline.calibrator.standing)
        result = pipeline.update(pose(3200), 640, 480)
        self.assertIsNone(result.hip_drop)


if __name__ == "__main__":
    unittest.main()
