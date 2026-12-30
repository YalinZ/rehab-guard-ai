"""步骤5：C站立标定、V坐姿标定、空格开始完整坐站周期训练。"""

from src.branding import APP_TITLE
from src.windowing import create_window

import argparse
from collections import deque
import json
import math
from pathlib import Path
import sys
import time
from tools.camera_check import open_camera

ROOT = Path(__file__).resolve().parents[1]


def load_sit_config(goal=None):
    from src.rehab.sit_to_stand import validate_config
    config = json.loads((ROOT / "config" / "sit_to_stand.json").read_text(encoding="utf-8"))
    if goal is not None:
        config["target_repetitions"] = goal
    validate_config(config)
    return config


def training_panel(trainer, result, calibrator, fps, inference_ms):
    """显示规则所需的联合特征；进度是个人基线间比例，不是百分比评分。"""
    fmt = lambda v: "--" if v is None else f"{v:.1f}°"
    phases = {"WAIT_SEATED": "等待坐稳准备", "READY": "准备就绪", "RISING": "起立/站稳确认",
              "STANDING": "已站稳，等待坐下", "SITTING": "坐下/坐稳确认"}
    lines = ["步骤5：完整坐站周期练习", f"处理 {fps:.1f} FPS | 推理 {inference_ms:.1f} ms",
             "状态：" + ("目标完成" if trainer.complete else "训练中" if trainer.running else "暂停/待开始"),
             "阶段：" + phases[trainer.phase],
             f"有效次数：{trainer.count} / {trainer.config['target_repetitions']}",
             f"未完成尝试：{trainer.incomplete_count}",
             "左膝/右膝：" + fmt(result.smoothed["left_knee"]) + " / " + fmt(result.smoothed["right_knee"]),
             "躯干偏离竖直：" + fmt(result.smoothed["trunk"]),
             "髋高度进度：" + ("--" if trainer.progress is None else f"{trainer.progress:.2f}（坐0，站1）"),
             "全身数据：" + ("可见" if result.raw.full_body else "不足/遮挡/离框"),
             "标定：" + calibrator.message,
             "训练基线：" + ("有效" if trainer.calibration_valid else "需C/V"),
             "提示：" + trainer.message,
             f"当前稳定计时：{trainer.hold_progress:.1f}秒",
             "坐稳→起立→站稳→坐下→坐稳才计1次"]
    valid_records = [r for r in trainer.records if r["valid"]]
    lines.append("上次完整周期：" + (f"{valid_records[-1]['cycle_seconds']:.1f}秒" if valid_records else "--"))
    lines += ["C：站姿标定  V：坐姿标定  X：清基线",
              "空格：开始/暂停  R：保存并新任务",
              "E：结束保存  I：编号  S：仅骨架",
              "Q/Esc：保存退出；重新标定将新建任务",
              "换人或移动镜头、椅子后重新C/V",
              "只判断姿态周期，不检测椅面接触"]
    return lines


def parse_args():
    parser = argparse.ArgumentParser(description="坐站训练：C站姿，V坐姿，空格开始")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--backend", choices=["auto", "dshow", "msmf"], default="auto")
    parser.add_argument("--goal", type=int)
    parser.add_argument("--duration", type=float, default=0)
    parser.add_argument("--headless", action="store_true", help="验证链路，不自动标定或训练")
    args = parser.parse_args()
    if args.camera < 0 or min(args.width, args.height) <= 0 or not math.isfinite(args.duration) or args.duration < 0:
        parser.error("设备、尺寸或时长不合法")
    if args.goal is not None and args.goal <= 0:
        parser.error("goal必须为正整数")
    if args.headless and args.duration <= 0:
        parser.error("headless模式须指定正数duration")
    return args


def run(args):
    capture = trainer = None
    window_created = False
    current_time = 0.0
    exit_code = 0
    try:
        import cv2
        from src.pose_engine import PoseEngine
        from src.feature_pipeline import FeaturePipeline
        from src.filters import TimeEMA
        from src.pose_renderer import PoseRenderer
        from src.quality import assess_quality
        from src.rehab.sit_to_stand import SitToStandTrainer
        from src.rehab.records import save_session
        from tools.feature_preview import load_config

        feature_config = load_config()
        config = load_sit_config(args.goal)
        pipeline = FeaturePipeline(feature_config)
        hip_filter = TimeEMA(feature_config["smoothing_tau_seconds"], config["max_frame_gap_seconds"])
        trainer = SitToStandTrainer(config)
        renderer = None if args.headless else PoseRenderer()
        title = "rehab_guard_sit_to_stand_training"
        display_title = APP_TITLE + " · Sit to Stand Training"
        with PoseEngine() as engine:
            capture, frame = open_camera(cv2, args)
            if renderer:
                create_window(cv2, title, display_title)
                window_created = True
            print("坐站：先C站姿标定，再V坐姿标定，坐稳后空格开始；不自动训练。", flush=True)
            started = time.perf_counter()
            last_ms = -1
            signature = None
            frames = full_visible = 0
            show_ids = skeleton_only = False
            times = deque(maxlen=60)
            while True:
                timestamp_ms = max(last_ms + 1, int((time.perf_counter() - started) * 1000))
                last_ms = timestamp_ms
                current_time = timestamp_ms / 1000.0
                pose = engine.process(frame, timestamp_ms)
                height, width = frame.shape[:2]
                result = pipeline.update(pose, width, height)
                calibrator = pipeline.calibrator
                new_signature = (calibrator.standing, calibrator.seated)
                if new_signature != signature:
                    if all(b is not None for b in new_signature) and calibrator.mode is None:
                        try:
                            trainer.bind_baselines(*new_signature)
                        except ValueError as error:
                            calibrator.seated = None
                            calibrator.message = str(error) + "，请重试V"
                            new_signature = (calibrator.standing, None)
                    elif trainer.calibration_valid:
                        trainer.invalidate_calibration(current_time, "标定失效，训练已暂停")
                        save_session(trainer)
                    signature = new_signature
                    hip_filter.clear()
                # 全身缺失或处于恢复观察时传None，不把旧位置交给计数器。
                reliable = result.raw.full_body and result.hip_drop is not None and trainer.calibration_valid
                hip = result.raw.hip if reliable else None
                x = hip_filter.update("x", hip[0] if hip else None, current_time)
                y = hip_filter.update("y", hip[1] if hip else None, current_time)
                selected_hip = (x, y) if x is not None and y is not None else None
                previous_records = len(trainer.records)
                trainer.update(result.smoothed["left_knee"], result.smoothed["right_knee"],
                               result.smoothed["trunk"], selected_hip, current_time)
                if len(trainer.records) != previous_records:
                    print(f"有效{trainer.count}次，未完成{trainer.incomplete_count}次：{save_session(trainer)}", flush=True)
                completed = time.perf_counter()
                times.append(completed)
                fps = ((len(times) - 1) / (times[-1] - times[0]) if len(times) > 1 else 0.0)
                frames += 1
                full_visible += result.raw.full_body
                if renderer:
                    usable, groups = assess_quality(pose.landmarks, feature_config["visibility_threshold"])
                    display = renderer.draw(frame, pose, usable, groups, fps, completed - started,
                                            show_ids, skeleton_only,
                                            training_panel(trainer, result, calibrator, fps, pose.inference_ms))
                    cv2.imshow(title, display)
                    key = cv2.waitKey(1) & 0xFF
                    if key in (ord("q"), ord("Q"), 27):
                        break
                    mode = "standing" if key in (ord("c"), ord("C")) else "seated" if key in (ord("v"), ord("V")) else None
                    if mode and pipeline.request_calibration(mode):
                        trainer.stop(current_time, "重新标定，新建任务")
                        save_session(trainer)
                        trainer = SitToStandTrainer(config)
                        signature = None
                        hip_filter.clear()
                    if key in (ord("x"), ord("X")):
                        trainer.stop(current_time, "手动清除基线")
                        save_session(trainer)
                        pipeline.clear()
                        trainer = SitToStandTrainer(config)
                        signature = None
                        hip_filter.clear()
                    if key in (ord("r"), ord("R")):
                        trainer.stop(current_time, "新建任务")
                        save_session(trainer)
                        trainer = SitToStandTrainer(config)
                        signature = None  # 下一帧复用仍有效的两项标定。
                        hip_filter.clear()
                    if key == 32:
                        trainer.toggle(current_time)
                        hip_filter.clear()
                        save_session(trainer)
                    if key in (ord("e"), ord("E")):
                        trainer.stop(current_time, "手动结束训练")
                        print(f"结果已保存：{save_session(trainer)}", flush=True)
                    if key in (ord("i"), ord("I")):
                        show_ids = not show_ids
                    if key in (ord("s"), ord("S")):
                        skeleton_only = not skeleton_only
                    if cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                        break
                if args.duration and completed - started >= args.duration:
                    break
                ok, frame = capture.read()
                if not ok or frame is None or not frame.size:
                    raise RuntimeError("摄像头读取失败")
            print(f"坐站入口处理{frames}帧，全身可见{full_visible}帧；"
                  f"整体{frames / max(time.perf_counter() - started, 0.001):.1f} FPS。")
    except KeyboardInterrupt:
        print("已停止。")
    except Exception as error:
        print(f"坐站训练失败：{error}；请查看docs/steps/STEP5.md。", file=sys.stderr)
        exit_code = 1
    finally:
        if capture is not None:
            capture.release()
            print("摄像头已释放。")
        if window_created:
            cv2.destroyAllWindows()
        if trainer is not None:
            try:
                trainer.stop(current_time, "程序退出")
                from src.rehab.records import save_session
                print(f"训练结果：{save_session(trainer)}")
            except Exception as error:
                print(f"结果保存失败：{error}", file=sys.stderr)
                exit_code = 1
    return exit_code


if __name__ == "__main__":
    sys.exit(run(parse_args()))
