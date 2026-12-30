"""统一启动入口：一次摄像头推理，三种手动切换模式，一份总报告。"""

import argparse
from collections import deque
from contextlib import ExitStack
import hashlib
from importlib.metadata import version
import math
from pathlib import Path
import platform
import sys
import time
import webbrowser

from src.branding import APP_TITLE
from src.windowing import create_window

ROOT = Path(__file__).resolve().parent


def load_configs(goal=None):
    from tools.feature_preview import load_config
    from tools.elbow_training import load_rehab_config
    from tools.sit_to_stand_training import load_sit_config
    from tools.safety_monitor import load_safety_config
    return {"features": load_config(), "elbow": load_rehab_config(goal=goal),
            "sit": load_sit_config(goal), "safety": load_safety_config()}


def environment_metadata(source):
    """仅记录版本与模型校验信息，不收集机器序列号或用户账户信息。"""
    model = ROOT / "models" / "pose_landmarker_lite.task"
    return {"python": platform.python_version(),
            "packages": {name: version(name) for name in ("mediapipe", "opencv-contrib-python", "Pillow", "numpy")},
            "model": "Pose Landmarker Lite float16/1", "model_used": source == "camera",
            "model_sha256": hashlib.sha256(model.read_bytes()).hexdigest() if model.is_file() else None}


def parse_args():
    parser = argparse.ArgumentParser(description=APP_TITLE)
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--backend", choices=["auto", "dshow", "msmf"], default="auto")
    parser.add_argument("--goal", type=int)
    parser.add_argument("--participant", default="匿名参与者", help="匿名代号，建议不填写真实姓名")
    parser.add_argument("--duration", type=float, default=0)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--mute", action="store_true")
    parser.add_argument("--audio-device", default="default", help="Linux ALSA播放设备，例如plughw:CARD=Device,DEV=0")
    parser.add_argument("--alarm-wav", help="Linux自定义报警WAV；省略时离线合成中文语音")
    parser.add_argument("--demo", action="store_true", help="合成骨架演示，不打开摄像头")
    parser.add_argument("--auto-demo", action="store_true", help="仅demo可用，自动切监护并演示异常")
    args = parser.parse_args()
    if args.camera < 0 or min(args.width, args.height) <= 0 or not math.isfinite(args.duration) or args.duration < 0:
        parser.error("设备、尺寸、时长不合法")
    if args.goal is not None and args.goal <= 0:
        parser.error("目标次数必须为正整数")
    if args.headless and args.duration <= 0:
        parser.error("headless模式须指定正数duration")
    if args.auto_demo and not args.demo:
        parser.error("auto-demo必须同时使用demo")
    if not args.participant.strip() or len(args.participant) > 40:
        parser.error("匿名代号须为1至40字符")
    return args


def run(args):
    capture = sound = app = writer = None
    window_created = False
    exit_code = 0
    try:
        import cv2
        import numpy as np
        from src.calibration import Baseline
        from src.session import AppSession
        from src.report import ReportWriter
        from src.unified_ui import UnifiedUI
        from src.safety.alarm import SoundAlarm
        from tools.camera_check import open_camera

        source = "synthetic_demo" if args.demo else "camera"
        app = AppSession(load_configs(args.goal), args.participant, source, environment_metadata(source))
        writer = ReportWriter(app.session_id)
        sound = SoundAlarm(enabled=not args.mute, device=args.audio_device, wav_path=args.alarm_wav)
        ui = None if args.headless else UnifiedUI()
        title = "rehab_guard_main"
        display_title = APP_TITLE
        pending_actions = deque()
        keymap = {ord("1"): "elbow", ord("2"): "sit", ord("3"): "safety", 32: "toggle",
                  ord("l"): "left", ord("h"): "right", ord("c"): "standing", ord("v"): "seated",
                  ord("r"): "reset", ord("a"): "ack", ord("b"): "sound", ord("x"): "clear",
                  ord("e"): "finish", ord("o"): "open", ord("p"): "export", ord("i"): "ids",
                  ord("s"): "skeleton", ord("q"): "quit", 27: "quit", ord("t"): "demo_fall", ord("u"): "demo_upright"}
        with ExitStack() as stack:
            if args.demo:
                from src.safety.demo import DemoSource
                demo = DemoSource()
                app.pipeline.calibrator.standing = Baseline((320, 250), 330, 0)
                app.pipeline.calibrator.message = "合成固定基线，不是真人标定"
                frame = np.zeros((480, 640, 3), dtype=np.uint8)
                if args.auto_demo:
                    app.switch("safety")
                    app.detector.set_baseline(app.pipeline.calibrator.standing)
                    app.action("toggle")
                print("【合成演示】未打开摄像头，界面与报告均标记来源。", flush=True)
            else:
                from src.pose_engine import PoseEngine
                engine = stack.enter_context(PoseEngine())
                capture, frame = open_camera(cv2, args)
                print("统一入口：1肘屈伸，2坐站，3安全监护；空格开始，E结束与报告。", flush=True)
            if ui:
                create_window(cv2, title, display_title)
                cv2.resizeWindow(title, 1240, 820)
                window_created = True
                def mouse(event, x, y, flags, param):
                    if event == cv2.EVENT_LBUTTONUP:
                        action = ui.hit(x, y)
                        if action:
                            pending_actions.append(action)
                cv2.setMouseCallback(title, mouse)
            started = time.perf_counter()
            last_ms = -1
            times = deque(maxlen=60)
            checkpoint_at = 0.0
            saved_revision = -1
            sound_test_until = 0.0
            show_ids = skeleton_only = auto_triggered = False
            quitting = False
            while not quitting:
                timestamp_ms = max(last_ms + 1, int((time.perf_counter() - started) * 1000))
                last_ms = timestamp_ms
                t = timestamp_ms / 1000
                if args.demo and args.auto_demo and not auto_triggered and t >= 1:
                    demo.trigger(t)
                    auto_triggered = True
                pose = demo.pose(timestamp_ms) if args.demo else engine.process(frame, timestamp_ms)
                app.update(pose, frame.shape[1], frame.shape[0])
                sound.set_active(not app.finished and (app.detector.alarm_sounding or t < sound_test_until))
                if not app.finished and (app.revision != saved_revision or t - checkpoint_at >= 5):
                    writer.checkpoint(app.snapshot())
                    saved_revision, checkpoint_at = app.revision, t
                completed = time.perf_counter()
                times.append(completed)
                fps = ((len(times) - 1) / (times[-1] - times[0]) if len(times) > 1 else 0.0)
                if ui:
                    cv2.imshow(title, ui.draw_app(frame, pose, app, fps, sound.status, show_ids, skeleton_only))
                    key = cv2.waitKey(1) & 0xFF
                    if ord("A") <= key <= ord("Z"):
                        key += 32
                    if key in keymap:
                        pending_actions.append(keymap[key])
                    if cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                        pending_actions.append("quit")
                while pending_actions:
                    action = pending_actions.popleft()
                    if action == "quit":
                        quitting = True
                    elif action == "finish":
                        path = writer.export(app.finish())
                        sound.set_active(False)
                        print(f"报告已生成：{path}", flush=True)
                    elif action in ("open", "export"):
                        path = writer.export(app.snapshot())
                        if action == "open":
                            webbrowser.open(path.resolve().as_uri())
                        app.message = "报告已保存（进行中导出不会停止任务）" if not app.finished else "最终报告已生成"
                    elif app.finished:
                        app.message = "本次任务已结束；O查看报告，Q退出"
                    elif action == "ids":
                        show_ids = not show_ids
                    elif action == "skeleton":
                        skeleton_only = not skeleton_only
                    elif action == "sound":
                        sound_test_until = t + 8.0
                    elif action == "demo_fall" and args.demo:
                        demo.trigger(t)
                    elif action == "demo_upright" and args.demo:
                        demo.upright()
                    elif args.demo and action in ("standing", "seated", "clear"):
                        app.message = "合成演示使用固定站姿基线，坐站请用摄像头"
                    else:
                        app.action(action)
                        if action == "ack":
                            sound.set_active(False)
                            sound_test_until = 0.0
                if args.duration and completed - started >= args.duration:
                    break
                if args.demo:
                    time.sleep(0.03)
                else:
                    ok, frame = capture.read()
                    if not ok or frame is None or not frame.size:
                        raise RuntimeError("摄像头读取失败，保存已完成结果后退出")
    except KeyboardInterrupt:
        print("已停止，正在保存报告。")
    except Exception as error:
        print(f"统一程序失败：{error}；请查看docs/steps/STEP7.md。", file=sys.stderr)
        exit_code = 1
    finally:
        if capture is not None:
            capture.release()
            print("摄像头已释放。")
        if sound is not None:
            sound.close()
        if window_created:
            cv2.destroyAllWindows()
        if app is not None and writer is not None:
            try:
                print(f"最终报告：{writer.export(app.finish())}")
            except Exception as error:
                print(f"报告保存失败：{error}", file=sys.stderr)
                exit_code = 1
    return exit_code


if __name__ == "__main__":
    sys.exit(run(parse_args()))
