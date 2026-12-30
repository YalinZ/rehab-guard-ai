"""步骤6入口：C标定、空格启动、A确认静音、R复位、B测试声音。

--demo使用明确标注的合成关键点，不打开摄像头；T演示异常，U恢复。
"""

from src.branding import APP_TITLE
from src.windowing import create_window

import argparse
from collections import deque
from contextlib import ExitStack
import json
import math
from pathlib import Path
import sys
import time
from tools.camera_check import open_camera

ROOT = Path(__file__).resolve().parents[1]


def load_safety_config():
    from src.safety.fall_detector import validate_config
    config = json.loads((ROOT / "config" / "safety.json").read_text(encoding="utf-8"))
    validate_config(config)
    return config


def make_sample(result, baseline, timestamp):
    """站姿尺度已知后使用肩髋运动；不跨肩髋缺失帧补速度。"""
    from src.safety.fall_detector import SafetySample
    valid = (baseline is not None and result.raw.shoulder is not None
             and result.hip_drop is not None and result.down_speed is not None)
    shoulder_drop = (result.raw.shoulder[1] - baseline.hip[1]) / baseline.scale_px if valid else None
    return SafetySample(timestamp, result.hip_drop if valid else None, shoulder_drop,
                        result.down_speed if valid else None,
                        result.raw.angles["trunk"] if valid else None, valid)


def parse_args():
    parser = argparse.ArgumentParser(description="疑似跌倒监护与人工确认闭环")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--backend", choices=["auto", "dshow", "msmf"], default="auto")
    parser.add_argument("--duration", type=float, default=0)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--mute", action="store_true", help="关闭声音，保留屏幕告警与记录")
    parser.add_argument("--demo", action="store_true", help="合成关键点演示，不打开摄像头")
    parser.add_argument("--auto-demo", action="store_true", help="仅demo有效，1秒后自动演示异常")
    args = parser.parse_args()
    if args.camera < 0 or min(args.width, args.height) <= 0 or not math.isfinite(args.duration) or args.duration < 0:
        parser.error("设备、尺寸或时长不合法")
    if args.headless and args.duration <= 0:
        parser.error("headless须指定正数duration")
    if args.auto_demo and not args.demo:
        parser.error("auto-demo仅可用于明确标注的demo模式")
    return args


def run(args):
    capture = sound = detector = None
    window_created = False
    exit_code = 0
    try:
        import cv2
        import numpy as np
        from src.calibration import Baseline
        from src.feature_pipeline import FeaturePipeline
        from src.quality import assess_quality
        from src.safety.fall_detector import FallDetector
        from src.safety.alarm import SoundAlarm
        from src.safety.records import save_safety_session
        from src.safety.renderer import SafetyRenderer
        from tools.feature_preview import load_config

        pipeline = FeaturePipeline(load_config())
        detector = FallDetector(load_safety_config(), "synthetic_demo" if args.demo else "camera")
        sound = SoundAlarm(enabled=not args.mute)
        renderer = None if args.headless else SafetyRenderer()
        title = "rehab_guard_safety_monitor"
        display_title = APP_TITLE + " · Safety Monitor"
        with ExitStack() as stack:
            if args.demo:
                from src.safety.demo import DemoSource
                demo = DemoSource()
                baseline = Baseline((320, 250), 330, 0)
                pipeline.calibrator.standing = baseline
                pipeline.calibrator.message = "合成站姿基线（非真人标定）"
                detector.set_baseline(baseline)
                detector.toggle(0)
                frame = np.zeros((480, 640, 3), dtype=np.uint8)
                print("【合成演示】未打开摄像头，T异常轨迹，U恢复直立。", flush=True)
            else:
                from src.pose_engine import PoseEngine
                engine = stack.enter_context(PoseEngine())
                capture, frame = open_camera(cv2, args)
                print("摄像头监护：先C站立标定，再空格启用；不会自动开启监护。", flush=True)
            if renderer:
                create_window(cv2, title, display_title)
                window_created = True
            started = time.perf_counter()
            last_ms = -1
            times = deque(maxlen=60)
            show_ids = skeleton_only = auto_triggered = False
            sound_test_until = 0.0
            saved_revision = -1
            frames = 0
            while True:
                timestamp_ms = max(last_ms + 1, int((time.perf_counter() - started) * 1000))
                last_ms = timestamp_ms
                t = timestamp_ms / 1000
                if args.demo and args.auto_demo and not auto_triggered and t >= 1.0:
                    demo.trigger(t)
                    auto_triggered = True
                pose = demo.pose(timestamp_ms) if args.demo else engine.process(frame, timestamp_ms)
                height, width = frame.shape[:2]
                result = pipeline.update(pose, width, height)
                baseline = pipeline.calibrator.standing
                detector.set_baseline(baseline)
                sample = make_sample(result, baseline, t)
                detector.update(sample)
                sound.set_active(detector.alarm_sounding or t < sound_test_until)
                if saved_revision != detector.revision:
                    path = save_safety_session(detector)
                    saved_revision = detector.revision
                    print(f"状态{detector.state}，候选记录{len(detector.events)}：{path}", flush=True)
                completed = time.perf_counter()
                times.append(completed)
                fps = ((len(times) - 1) / (times[-1] - times[0]) if len(times) > 1 else 0.0)
                frames += 1
                if renderer:
                    usable, groups = assess_quality(pose.landmarks, pipeline.config["visibility_threshold"])
                    display = renderer.draw_monitor(frame, pose, usable, groups, detector, sample,
                                                    sound.status, fps, completed - started, show_ids, skeleton_only,
                                                    calibration_status=pipeline.calibrator.message)
                    cv2.imshow(title, display)
                    key = cv2.waitKey(1) & 0xFF
                    if key in (ord("q"), ord("Q"), 27):
                        break
                    if key == 32:
                        detector.toggle(t)
                    if key in (ord("a"), ord("A")):
                        detector.acknowledge(t)
                        sound.set_active(False)
                        sound_test_until = 0.0
                    if key in (ord("r"), ord("R")):
                        detector.reset(t)
                    if key in (ord("b"), ord("B")):
                        sound_test_until = t + 0.35
                    if key in (ord("c"), ord("C"), ord("x"), ord("X")):
                        if detector.active and detector.active["acknowledged_seconds"] is None:
                            detector.message = "先处置事件并A确认，不能清除未确认告警"
                        elif args.demo:
                            detector.message = "演示使用固定基线；U恢复，再R复位"
                        else:
                            if detector.active is None and detector.armed:
                                detector.toggle(t)
                            if key in (ord("c"), ord("C")):
                                pipeline.request_calibration("standing")
                            else:
                                pipeline.clear()
                            detector.set_baseline(pipeline.calibrator.standing)
                    if key in (ord("t"), ord("T")) and args.demo:
                        demo.trigger(t)
                    if key in (ord("u"), ord("U")) and args.demo:
                        demo.upright()
                    if key in (ord("e"), ord("E")):
                        print(f"已保存：{save_safety_session(detector)}", flush=True)
                    if key in (ord("i"), ord("I")):
                        show_ids = not show_ids
                    if key in (ord("s"), ord("S")):
                        skeleton_only = not skeleton_only
                    if cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                        break
                if args.duration and completed - started >= args.duration:
                    break
                if args.demo:
                    time.sleep(0.03)  # 合成数据限速，避免空跑占满CPU。
                else:
                    ok, frame = capture.read()
                    if not ok or frame is None or not frame.size:
                        raise RuntimeError("摄像头读取失败，当前监护停止")
            print(f"监护入口处理{frames}帧，整体{frames / max(time.perf_counter() - started, 0.001):.1f} FPS。")
    except KeyboardInterrupt:
        print("已停止。")
    except Exception as error:
        print(f"安全监护失败：{error}；请查看docs/steps/STEP6.md。", file=sys.stderr)
        exit_code = 1
    finally:
        if capture is not None:
            capture.release()
            print("摄像头已释放。")
        if sound is not None:
            sound.close()
        if window_created:
            cv2.destroyAllWindows()
        if detector is not None:
            try:
                detector.close()
                from src.safety.records import save_safety_session
                print(f"事件记录：{save_safety_session(detector)}")
            except Exception as error:
                print(f"事件保存失败：{error}", file=sys.stderr)
                exit_code = 1
    return exit_code


if __name__ == "__main__":
    sys.exit(run(parse_args()))
