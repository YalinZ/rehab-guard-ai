"""疑似跌倒及处置边界测试：合成输入验证规则，不要求真人摔倒。"""

import json
import tempfile
import threading
import unittest

from src.calibration import Baseline
from src.safety.fall_detector import FallDetector, SafetySample, validate_config
from src.safety.records import save_safety_session
from src.safety.alarm import SoundAlarm
from tools.safety_monitor import load_safety_config, make_sample


class Driver:
    def __init__(self):
        self.detector = FallDetector(load_safety_config(), source="synthetic_demo")
        self.detector.set_baseline(Baseline((320, 250), 330, 0))
        self.detector.toggle(0)
        self.time = 0.0
        self.feed(frames=10)

    def feed(self, hip=0, shoulder=-0.45, speed=0, trunk=0, valid=True, frames=1):
        for _ in range(frames):
            self.time = round(self.time + 0.1, 8)
            self.detector.update(SafetySample(self.time, hip, shoulder, speed, trunk, valid))

    def candidate(self):
        self.feed(hip=0.1, speed=0.8, trunk=20)
        self.feed(hip=0.2, shoulder=-0.1, speed=0.8, trunk=45)
        self.feed(hip=0.3, shoulder=0.1, speed=0.8, trunk=70)
        assert self.detector.state == "CANDIDATE"

    def alarm(self):
        self.candidate()
        self.feed(hip=0.35, shoulder=0.2, trunk=85, frames=12)
        assert self.detector.state == "ALARM"


class SafetyTests(unittest.TestCase):
    def test_baseline_required_and_starts_disarmed(self):
        t = FallDetector(load_safety_config())
        self.assertFalse(t.armed)
        t.toggle(0)
        self.assertFalse(t.armed)

    def test_combined_motion_and_low_hold_trigger_one_alarm(self):
        d = Driver()
        d.alarm()
        self.assertTrue(d.detector.alarm_sounding)
        self.assertEqual(len(d.detector.events), 1)
        self.assertEqual(d.detector.snapshot()["suspected_fall_count"], 1)

    def test_normal_sitting_does_not_alarm(self):
        d = Driver()
        for hip in (0.04, 0.08, 0.12, 0.16):
            d.feed(hip=hip, shoulder=-0.28, speed=0.8, trunk=10)
        d.feed(hip=0.16, shoulder=-0.28, trunk=10, frames=30)
        self.assertEqual(len(d.detector.events), 0)

    def test_bending_without_hip_drop_does_not_alarm(self):
        d = Driver()
        d.feed(hip=0.02, shoulder=-0.2, speed=0.1, trunk=80, frames=30)
        self.assertEqual(len(d.detector.events), 0)

    def test_slow_low_posture_is_not_fast_descent_event(self):
        d = Driver()
        for i in range(1, 16):
            d.feed(hip=i * 0.025, shoulder=0.2, speed=0.25, trunk=min(85, i * 8))
        self.assertEqual(len(d.detector.events), 0)

    def test_speed_spike_without_actual_window_drop_rejected(self):
        d = Driver()
        d.feed(hip=0.01, shoulder=0.2, speed=10, trunk=85)
        self.assertEqual(len(d.detector.events), 0)

    def test_tilt_change_required(self):
        d = Driver()
        d.feed(trunk=70, frames=10)
        for hip in (0.1, 0.2, 0.3):
            d.feed(hip=hip, shoulder=0.2, speed=1, trunk=75)
        self.assertEqual(len(d.detector.events), 0)

    def test_candidate_recovery_cancels_without_alarm(self):
        d = Driver()
        d.candidate()
        d.feed()
        self.assertEqual(d.detector.state, "MONITORING")
        self.assertEqual(d.detector.events[0]["status"], "not_confirmed")
        self.assertFalse(d.detector.alarm_sounding)

    def test_candidate_timeout_without_low_position(self):
        d = Driver()
        d.candidate()
        d.feed(hip=0.2, shoulder=-0.1, trunk=75, frames=32)
        self.assertEqual(d.detector.events[0]["status"], "not_confirmed")
        self.assertEqual(d.detector.snapshot()["suspected_fall_count"], 0)

    def test_low_hold_must_be_continuous(self):
        d = Driver()
        d.candidate()
        d.feed(hip=0.35, shoulder=0.2, trunk=85, frames=7)
        d.feed(hip=0.18, shoulder=-0.1, trunk=45)
        d.feed(hip=0.35, shoulder=0.2, trunk=85, frames=7)
        self.assertEqual(d.detector.state, "CANDIDATE")
        d.feed(hip=0.35, shoulder=0.2, trunk=85, frames=4)
        self.assertEqual(d.detector.state, "ALARM")

    def test_low_hold_hysteresis_tolerates_small_jitter(self):
        d = Driver()
        d.candidate()
        d.feed(hip=0.35, shoulder=0.2, trunk=85)
        d.feed(hip=0.22, shoulder=0.03, trunk=55, frames=10)
        self.assertEqual(d.detector.state, "ALARM")

    def test_no_person_is_not_fall(self):
        d = Driver()
        d.feed(valid=False, frames=30)
        self.assertEqual(len(d.detector.events), 0)
        self.assertFalse(d.detector.last_sample_valid)

    def test_candidate_occlusion_becomes_latched_review(self):
        d = Driver()
        d.candidate()
        d.feed(valid=False, frames=20)
        self.assertEqual(d.detector.state, "UNCERTAIN")
        self.assertEqual(d.detector.events[0]["status"], "needs_review")
        self.assertFalse(d.detector.alarm_sounding)
        self.assertEqual(len(d.detector.events), 1)

    def test_frame_gap_during_candidate_requires_review(self):
        d = Driver()
        d.candidate()
        d.time += 1
        d.detector.update(SafetySample(d.time, 0.35, 0.2, 0, 85, True))
        self.assertEqual(d.detector.state, "UNCERTAIN")

    def test_recovery_does_not_join_pre_occlusion_motion(self):
        d = Driver()
        d.feed(hip=0.1, speed=1, trunk=20)
        d.feed(valid=False)
        d.feed(hip=0.35, shoulder=0.2, speed=1, trunk=85, frames=10)
        self.assertEqual(len(d.detector.events), 0)

    def test_alarm_latches_during_occlusion_and_no_duplicate_events(self):
        d = Driver()
        d.alarm()
        d.feed(valid=False, frames=20)
        self.assertEqual(d.detector.state, "ALARM")
        self.assertTrue(d.detector.alarm_sounding)
        self.assertEqual(len(d.detector.events), 1)

    def test_ack_stops_sound_but_not_reset(self):
        d = Driver()
        d.alarm()
        self.assertTrue(d.detector.acknowledge(d.time))
        self.assertFalse(d.detector.alarm_sounding)
        self.assertEqual(d.detector.state, "ALARM")
        self.assertFalse(d.detector.reset(d.time))

    def test_ack_then_upright_then_reset(self):
        d = Driver()
        d.alarm()
        self.assertFalse(d.detector.reset(d.time))
        d.detector.acknowledge(d.time)
        d.feed(frames=12)
        self.assertTrue(d.detector.reset(d.time))
        self.assertEqual(d.detector.state, "MONITORING")
        self.assertIsNotNone(d.detector.events[0]["reset_seconds"])
        d.alarm()
        self.assertEqual(len(d.detector.events), 2)

    def test_reset_requires_fresh_valid_sample(self):
        d = Driver()
        d.alarm()
        d.detector.acknowledge(d.time)
        d.feed(frames=12)
        self.assertFalse(d.detector.reset(d.time + 2))

    def test_baseline_loss_does_not_erase_active_alarm(self):
        d = Driver()
        d.alarm()
        old_baseline = d.detector.active["baseline"]
        d.detector.set_baseline(None)
        self.assertEqual(d.detector.state, "ALARM")
        self.assertTrue(d.detector.alarm_sounding)
        self.assertEqual(d.detector.active["baseline"], old_baseline)
        d.detector.acknowledge(d.time)
        d.detector.set_baseline(Baseline((320, 250), 330, d.time))
        d.feed(frames=12)
        self.assertTrue(d.detector.reset(d.time))

    def test_active_event_cannot_be_paused_away(self):
        d = Driver()
        d.candidate()
        d.detector.toggle(d.time)
        self.assertEqual(d.detector.state, "CANDIDATE")
        self.assertTrue(d.detector.armed)

    def test_candidate_exit_remains_unresolved(self):
        d = Driver()
        d.candidate()
        d.detector.close()
        self.assertEqual(d.detector.state, "UNCERTAIN")
        self.assertIsNone(d.detector.active["acknowledged_seconds"])
        self.assertIsNone(d.detector.active["reset_seconds"])

    def test_json_preserves_demo_origin_and_evidence(self):
        d = Driver()
        d.alarm()
        with tempfile.TemporaryDirectory() as directory:
            path = save_safety_session(d.detector, directory)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["source"], "synthetic_demo")
            self.assertEqual(data["events"][0]["source"], "synthetic_demo")
            self.assertEqual(data["suspected_fall_count"], 1)
            self.assertIn("confirmation_sample", data["events"][0])

    def test_bad_config_and_time_rejected(self):
        for changes in ({"confirm_seconds": 0}, {"tilt_exit_deg": 80},
                        {"low_hip_exit_scales": 0.9}, {"candidate_timeout_seconds": 0.1}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_config({**load_safety_config(), **changes})
        d = Driver()
        with self.assertRaises(ValueError):
            d.detector.update(SafetySample(d.time, 0, 0, 0, 0, True))

    def test_nan_is_invalid_not_alarm(self):
        d = Driver()
        d.feed(hip=float("nan"), speed=1, trunk=80)
        self.assertFalse(d.detector.last_sample_valid)
        self.assertEqual(len(d.detector.events), 0)

    def test_end_to_end_synthetic_points_feature_rules_ack_reset(self):
        from src.feature_pipeline import FeaturePipeline
        from src.safety.demo import DemoSource
        from tools.feature_preview import load_config
        pipeline = FeaturePipeline(load_config())
        baseline = Baseline((320, 250), 330, 0)
        pipeline.calibrator.standing = baseline
        demo = DemoSource()
        detector = FallDetector(load_safety_config(), "synthetic_demo")
        detector.set_baseline(baseline)
        detector.toggle(0)
        for t in range(0, 1300, 50):
            result = pipeline.update(demo.pose(t), 640, 480)
            detector.update(make_sample(result, baseline, t / 1000))
        demo.trigger(1.3)
        for t in range(1300, 4000, 50):
            result = pipeline.update(demo.pose(t), 640, 480)
            detector.update(make_sample(result, baseline, t / 1000))
        self.assertEqual(detector.state, "ALARM")
        detector.acknowledge(3.95)
        demo.upright()
        for t in range(4000, 5500, 50):
            result = pipeline.update(demo.pose(t), 640, 480)
            detector.update(make_sample(result, baseline, t / 1000))
        self.assertTrue(detector.reset(5.45))
        self.assertEqual(len(detector.events), 1)


class SoundTests(unittest.TestCase):
    def test_muted_mode_has_no_audio_worker(self):
        sound = SoundAlarm(enabled=False)
        sound.set_active(True)
        self.assertEqual(sound.status, "静音模式")
        sound.close()

    def test_audio_worker_uses_background_thread(self):
        called = threading.Event()
        thread_ids = []
        def fake_beep(frequency, duration):
            thread_ids.append(threading.get_ident())
            called.set()
        sound = SoundAlarm(beeper=fake_beep)
        try:
            sound.set_active(True)
            self.assertTrue(called.wait(1))
            self.assertNotEqual(thread_ids[0], threading.get_ident())
            sound.set_active(False)
        finally:
            sound.close()
        self.assertFalse(sound._thread.is_alive())

    def test_audio_failure_does_not_crash_main_thread(self):
        failed = threading.Event()
        def fake_beep(frequency, duration):
            failed.set()
            raise RuntimeError("test audio failure")
        sound = SoundAlarm(beeper=fake_beep)
        try:
            sound.set_active(True)
            self.assertTrue(failed.wait(1))
        finally:
            sound.close()
        self.assertIsNotNone(sound.error)


if __name__ == "__main__":
    unittest.main()
