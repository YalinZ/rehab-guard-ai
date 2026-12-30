"""步骤4：摄像头肘屈伸训练入口；空格开始/暂停，1左2右，R新任务，E结束保存。"""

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


def load_rehab_config(side=None, goal=None):
    """允许通过启动参数改侧别与目标，其余演示阈值在JSON内配置。"""
    from src.rehab.elbow import validate_config
    config = json.loads((ROOT / "config" / "rehab.json").read_text(encoding="utf-8"))
    if side is not None:
        config["side"] = side
    if goal is not None:
        config["target_repetitions"] = goal
    validate_config(config)
    return config


def training_panel(trainer, raw_angle, angle, fps, inference_ms):
    """明确区分当前角度、上次完成分数和本场累计，不展示虚假的实时评分。"""
    phases = {"WAIT_START": "等待伸展准备", "READY": "准备就绪", "FLEXING": "屈曲中",
              "HOLDING": "目标位保持", "RETURNING": "返回伸展中"}
    c = trainer.config
    fmt = lambda value: "--" if value is None else f"{value:.1f}°"
    lines = ["步骤4：肘关节屈伸训练", f"训练侧：{'右臂' if trainer.side == 'right' else '左臂'}（本人左右）",
             f"处理 {fps:.1f} FPS | 推理 {inference_ms:.1f} ms",
             "状态：" + ("目标完成" if trainer.complete else "训练中" if trainer.running else "已暂停/待开始"),
             "阶段：" + phases[trainer.phase],
             f"有效次数：{trainer.count} / {c['target_repetitions']}",
             f"未完成尝试：{trainer.incomplete_count}",
             f"肘角 原始/平滑：{fmt(raw_angle)} / {fmt(angle)}",
             f"伸展 ≥{c['start_enter_deg']:.0f}° → 屈曲 ≤{c['flex_enter_deg']:.0f}°",
             f"准备 {c['ready_seconds']:.1f}s | 保持 {c['hold_seconds']:.1f}s | 返回 {c['return_seconds']:.1f}s",
             f"本次保持：{trainer.hold_progress:.1f} / {c['hold_seconds']:.1f}秒",
             "提示：" + trainer.message]
    if trainer.last_score:
        score = trainer.last_score
        lines += [f"上次完成参考分：{score['total']:.1f} / 100",
                  f"幅度 {score['amplitude']:.0f} | 保持 {score['hold']:.0f} | 稳定 {score['stability']:.0f}"]
    else:
        lines += ["上次完成参考分：--", "仅完整动作产生参考分"]
    mean = trainer.snapshot()["average_reference_score"]
    lines += ["本场平均参考分：" + ("--" if mean is None else f"{mean:.1f}"),
              "空格：开始/暂停  1：左臂  2：右臂",
              "R：保存并新建任务  E：结束并保存",
              "I：编号  S：仅骨架  Q/Esc：保存退出",
              "切侧会保存旧任务，计数重新开始",
              "仅需选定侧肩肘腕可见，无需全身标定",
              "演示参数与参考分，非临床评估"]
    return lines


def parse_args():
    parser = argparse.ArgumentParser(description="肘屈伸训练，空格开始/暂停，Q退出")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--backend", choices=["auto", "dshow", "msmf"], default="auto")
    parser.add_argument("--side", choices=["left", "right"])
    parser.add_argument("--goal", type=int)
    parser.add_argument("--duration", type=float, default=0)
    parser.add_argument("--headless", action="store_true", help="仅验证摄像头链路，不自动开始训练")
    args = parser.parse_args()
    if args.camera < 0 or min(args.width, args.height) <= 0 or not math.isfinite(args.duration) or args.duration < 0:
        parser.error("设备、尺寸或时长不合法")
    if args.goal is not None and args.goal <= 0:
        parser.error("goal必须为正整数")
    if args.headless and args.duration <= 0:
        parser.error("headless模式必须指定正数duration")
    return args


def run(args):
    capture = trainer = None
    window_created = False
    exit_code = 0
    current_time = 0.0
    try:
        import cv2
        from src.pose_engine import PoseEngine
        from src.features import extract_features
        from src.filters import TimeEMA
        from src.pose_renderer import PoseRenderer
        from src.quality import assess_quality
        from src.rehab.elbow import ElbowTrainer
        from src.rehab.records import save_session
        from tools.feature_preview import load_config

        feature_config = load_config()
        config = load_rehab_config(args.side, args.goal)
        trainer = ElbowTrainer(config)
        smoothing = TimeEMA(feature_config["smoothing_tau_seconds"], config["max_frame_gap_seconds"])
        renderer = None if args.headless else PoseRenderer()
        title = "rehab_guard_elbow_training"
        display_title = APP_TITLE + " · Elbow Training"
        with PoseEngine() as engine:
            capture, frame = open_camera(cv2, args)
            if renderer:
                create_window(cv2, title, display_title)
                window_created = True
            print("肘屈伸：默认暂停。点击窗口后按空格开始；无需C站立标定。", flush=True)
            started = time.perf_counter()
            last_ms = -1
            times = deque(maxlen=60)
            previous_size = None
            show_ids = skeleton_only = False
            frames = 0
            while True:
                timestamp_ms = max(last_ms + 1, int((time.perf_counter() - started) * 1000))
                last_ms = timestamp_ms
                current_time = timestamp_ms / 1000.0
                pose = engine.process(frame, timestamp_ms)
                height, width = frame.shape[:2]
                if previous_size is not None and previous_size != (width, height):
                    trainer.stop(current_time, "分辨率变化，请重新开始")
                    smoothing.clear()
                    save_session(trainer)
                previous_size = (width, height)
                raw = extract_features(pose.landmarks, width, height, feature_config["visibility_threshold"])
                raw_angle = raw.angles[trainer.side + "_elbow"]
                angle = smoothing.update("elbow", raw_angle, current_time)
                previous_records = len(trainer.records)
                trainer.update(angle, current_time)
                if len(trainer.records) != previous_records:
                    saved = save_session(trainer)
                    print(f"有效{trainer.count}次，未完成{trainer.incomplete_count}次；已保存：{saved}", flush=True)
                completed = time.perf_counter()
                times.append(completed)
                fps = ((len(times) - 1) / (times[-1] - times[0]) if len(times) > 1 else 0.0)
                frames += 1
                if renderer:
                    usable, groups = assess_quality(pose.landmarks, feature_config["visibility_threshold"])
                    display = renderer.draw(frame, pose, usable, groups, fps, completed - started,
                                            show_ids, skeleton_only,
                                            training_panel(trainer, raw_angle, angle, fps, pose.inference_ms))
                    cv2.imshow(title, display)
                    key = cv2.waitKey(1) & 0xFF
                    if key in (ord("q"), ord("Q"), 27):
                        break
                    if key == 32:
                        trainer.toggle(current_time)
                        smoothing.clear()
                        save_session(trainer)
                    if key in (ord("e"), ord("E")):
                        trainer.stop(current_time, "手动结束训练")
                        print(f"结果已保存：{save_session(trainer)}", flush=True)
                    new_side = "left" if key == ord("1") else "right" if key == ord("2") else None
                    if key in (ord("r"), ord("R")) or (new_side is not None and new_side != trainer.side):
                        trainer.stop(current_time, "新任务/切换训练侧")
                        save_session(trainer)
                        config = {**trainer.config, "side": new_side or trainer.side}
                        trainer = ElbowTrainer(config)
                        smoothing.clear()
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
            print(f"训练入口运行{frames}帧，整体{frames / max(time.perf_counter() - started, 0.001):.1f} FPS。")
    except KeyboardInterrupt:
        print("已停止。")
    except Exception as error:
        print(f"肘屈伸训练失败：{error}；请查看docs/steps/STEP4.md。", file=sys.stderr)
        exit_code = 1
    finally:
        # 先释放设备，即使随后磁盘写入失败，也不会继续占用摄像头。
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
