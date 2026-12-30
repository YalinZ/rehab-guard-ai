"""统一会话、切换隔离、时长、报告汇总和导出内容测试。"""

import csv
import io
import json
import math
from pathlib import Path
import tempfile
import unittest

from main import load_configs
from src.session import AppSession
from src.report import ReportWriter, render_html, render_text, csv_text
from src.safety.demo import DemoSource
from src.calibration import Baseline
from src.branding import APP_TITLE
from tests.test_features import pose


class Driver:
    def __init__(self, participant="匿名测试"):
        self.app = AppSession(load_configs(goal=1), participant, "synthetic_demo", {"test": "synthetic"})
        self.timestamp = 0

    def feed(self, *, seated=False, angle=None, frames=1, absent=False):
        for _ in range(frames):
            self.timestamp += 50
            sample = pose(self.timestamp, seated=seated, absent=absent)
            if angle is not None and not absent:
                radians = math.radians(angle)
                dx = -30 * math.cos(radians) + 80 * math.sin(radians)
                dy = -30 * math.sin(radians) - 80 * math.cos(radians)
                sample.landmarks[16].x = (410 + dx) / 640
                sample.landmarks[16].y = (180 + dy) / 480
            self.app.update(sample, 640, 480)

    def elbow_cycle(self):
        self.app.action("toggle")
        self.feed(angle=165, frames=30)
        self.feed(angle=70, frames=40)
        self.feed(angle=165, frames=30)

    def sit_cycle(self):
        self.app.switch("sit")
        self.app.action("standing")
        self.feed(frames=66)
        self.app.action("seated")
        self.feed(seated=True, frames=66)
        assert self.app.trainer.calibration_valid
        self.app.action("toggle")
        self.feed(seated=True, frames=20)
        self.feed(frames=40)
        self.feed(seated=True, frames=40)


class SessionTests(unittest.TestCase):
    def test_default_is_paused_elbow(self):
        d = Driver()
        self.assertEqual(d.app.mode, "elbow")
        self.assertFalse(d.app.trainer.running)
        self.assertFalse(d.app.detector.armed)

    def test_elbow_then_sit_counts_preserved_in_report(self):
        d = Driver()
        d.elbow_cycle()
        self.assertEqual(d.app.total_count, 1)
        d.sit_cycle()
        self.assertEqual(d.app.total_count, 2)
        data = d.app.finish()
        self.assertEqual(data["started_task_goal"], 2)
        self.assertEqual(data["completion_percent"], 100)
        first_score = d.app.tasks[0]["trainer"].records[0]["score"]["total"]
        self.assertEqual(data["elbow_average_reference_score"], first_score)
        self.assertEqual(data["safety"]["event_count"], 0)

    def test_side_switch_preserves_old_task_and_starts_paused(self):
        d = Driver()
        d.elbow_cycle()
        old_id = d.app.trainer.session_id
        d.app.action("left")
        self.assertEqual(d.app.trainer.side, "left")
        self.assertEqual(d.app.trainer.count, 0)
        self.assertFalse(d.app.trainer.running)
        self.assertNotEqual(old_id, d.app.trainer.session_id)
        self.assertEqual(d.app.total_count, 1)

    def test_half_motion_cancelled_on_switch(self):
        d = Driver()
        d.app.action("toggle")
        d.feed(angle=165, frames=30)
        d.feed(angle=110, frames=5)
        d.app.switch("sit")
        self.assertEqual(d.app.tasks[0]["trainer"].incomplete_count, 1)
        self.assertEqual(d.app.total_count, 0)
        self.assertFalse(d.app.trainer.running)

    def test_safety_never_runs_in_training_mode(self):
        d = Driver()
        d.elbow_cycle()
        self.assertFalse(d.app.detector.armed)
        d.app.switch("safety")
        d.app.detector.set_baseline(Baseline((320, 250), 330, 0))
        d.app.action("toggle")
        self.assertTrue(d.app.detector.armed)
        d.app.switch("elbow")
        self.assertFalse(d.app.detector.armed)

    def test_active_alarm_blocks_mode_switch_and_is_retained_on_finish(self):
        from tests.test_safety import Driver as SafetyDriver
        d = Driver()
        d.app.switch("safety")
        safety = SafetyDriver()
        safety.alarm()
        d.app.detector = safety.detector
        d.app.last_t = safety.time
        d.app.switch("elbow")
        self.assertEqual(d.app.mode, "safety")
        data = d.app.finish()
        self.assertEqual(data["safety"]["suspected_fall_count"], 1)
        self.assertIsNone(data["safety"]["events"][0]["acknowledged_seconds"])
        self.assertIsNone(data["safety"]["events"][0]["reset_seconds"])

    def test_finish_is_idempotent_and_freezes_data(self):
        d = Driver()
        d.elbow_cycle()
        first = d.app.finish()
        d.app.action("reset")
        d.feed(frames=10)
        self.assertEqual(first, d.app.finish())
        first["valid_repetitions"] = 999
        self.assertEqual(d.app.snapshot()["valid_repetitions"], 1)

    def test_unstarted_tasks_not_in_goal_denominator(self):
        d = Driver()
        d.app.switch("sit")
        data = d.app.finish()
        self.assertEqual(data["started_task_goal"], 0)
        self.assertIsNone(data["completion_percent"])
        self.assertIsNone(data["elbow_average_reference_score"])

    def test_training_quality_and_time_partition(self):
        d = Driver()
        d.feed(frames=10)
        d.app.action("toggle")
        d.feed(angle=165, frames=10)
        d.feed(absent=True, frames=10)
        d.app.action("toggle")
        d.feed(frames=10)
        data = d.app.finish()
        m = data["metrics"]
        self.assertAlmostEqual(m["training_seconds"], 1)
        self.assertGreater(m["training_valid_seconds"], 0)
        self.assertGreater(m["training_unreliable_seconds"], 0)
        self.assertAlmostEqual(m["training_seconds"], m["training_valid_seconds"] + m["training_unreliable_seconds"])
        self.assertAlmostEqual(data["elapsed_seconds"], m["training_seconds"] + m["monitoring_seconds"] + m["idle_seconds"])

    def test_long_gap_is_unreliable_not_valid_observation(self):
        d = Driver()
        d.app.action("toggle")
        d.feed(frames=10)
        before = d.app.metrics["training_unreliable_seconds"]
        d.timestamp += 1000
        d.app.update(pose(d.timestamp), 640, 480)
        self.assertGreaterEqual(d.app.metrics["training_unreliable_seconds"] - before, 1)

    def test_finished_session_cannot_restart_or_change_mode(self):
        d = Driver()
        d.app.finish()
        d.app.switch("safety")
        d.app.action("toggle")
        self.assertEqual(d.app.mode, "elbow")
        self.assertFalse(d.app.trainer.running)

    def test_unified_demo_goes_through_same_pipeline(self):
        app = AppSession(load_configs(), source="synthetic_demo")
        baseline = Baseline((320, 250), 330, 0)
        app.pipeline.calibrator.standing = baseline
        app.switch("safety")
        app.detector.set_baseline(baseline)
        app.action("toggle")
        demo = DemoSource()
        for t in range(0, 1300, 50):
            app.update(demo.pose(t), 640, 480)
        demo.trigger(1.3)
        for t in range(1300, 4000, 50):
            app.update(demo.pose(t), 640, 480)
        self.assertEqual(app.detector.state, "ALARM")
        self.assertGreater(app.metrics["monitoring_valid_seconds"], 0)
        data = app.finish()
        self.assertEqual(data["source"], "synthetic_demo")
        self.assertEqual(data["safety"]["suspected_fall_count"], 1)

    def test_ui_buttons_map_to_actions_and_disable_after_finish(self):
        import numpy as np
        from src.unified_ui import UnifiedUI
        d = Driver()
        d.feed()
        sample = pose(d.timestamp)
        sample.inference_ms = 15
        ui = UnifiedUI()
        image = ui.draw_app(np.zeros((480, 640, 3), dtype=np.uint8), sample, d.app, 30, "静音")
        self.assertEqual(image.shape, (820, 1240, 3))
        self.assertEqual(ui.hit(300, 90), "sit")
        self.assertEqual(ui.hit(30, 710), "toggle")
        self.assertIsNone(ui.hit(220, 710))  # 肘模式的C标定按钮禁用。
        d.app.finish()
        ui.draw_app(np.zeros((480, 640, 3), dtype=np.uint8), sample, d.app, 30, "静音")
        self.assertIsNone(ui.hit(300, 90))
        self.assertEqual(ui.hit(900, 710), "open")


class ReportTests(unittest.TestCase):
    def test_export_five_files_and_csv_matches_json(self):
        d = Driver()
        d.elbow_cycle()
        d.sit_cycle()
        data = d.app.finish()
        with tempfile.TemporaryDirectory() as directory:
            writer = ReportWriter(data["session_id"], directory)
            report = writer.export(data)
            self.assertTrue(report.is_file())
            names = {p.name for p in report.parent.iterdir()}
            self.assertEqual(names, {"session.json", "report.txt", "report.html", "repetitions.csv", "safety_events.csv"})
            loaded = json.loads((report.parent / "session.json").read_text(encoding="utf-8"))
            self.assertEqual(loaded["valid_repetitions"], 2)
            with (report.parent / "repetitions.csv").open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(sum(row["valid"] == "True" for row in rows), 2)
            self.assertIn("待人工复核", report.read_text(encoding="utf-8"))
            self.assertIn("<h1>" + APP_TITLE + "</h1>", report.read_text(encoding="utf-8"))
            self.assertTrue((report.parent / "report.txt").read_text(encoding="utf-8").startswith(APP_TITLE))

    def test_html_escapes_user_text(self):
        d = Driver(participant="<script>alert('x')</script>")
        output = render_html(d.app.finish())
        self.assertNotIn("<script>", output)
        self.assertIn("&lt;script&gt;", output)
        self.assertNotIn("<script src=", output)

    def test_empty_data_is_not_zero_score_or_claim_of_safety(self):
        d = Driver()
        output = render_text(d.app.finish())
        self.assertIn("无数据", output)
        self.assertIn("不能据此判断未监护期间没有异常", output)

    def test_csv_formula_like_text_is_escaped(self):
        output = csv_text(["note"], [["=1+1"], ["@SUM(A1)"]])
        rows = list(csv.reader(io.StringIO(output)))
        self.assertEqual(rows[1][0], "'=1+1")
        self.assertEqual(rows[2][0], "'@SUM(A1)")

    def test_invalid_report_directory_id_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                ReportWriter("../outside", directory)

    def test_live_snapshot_export_does_not_stop_training(self):
        d = Driver()
        d.app.action("toggle")
        d.feed(frames=10)
        with tempfile.TemporaryDirectory() as directory:
            writer = ReportWriter(d.app.session_id, directory)
            path = writer.export(d.app.snapshot())
            self.assertIn("进行中快照", path.read_text(encoding="utf-8"))
            self.assertTrue(d.app.trainer.running)
            self.assertFalse(d.app.finished)


if __name__ == "__main__":
    unittest.main()
