"""步骤3交互入口：C站立标定，V坐姿标定，X清基线，I编号，S仅骨架。"""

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


def load_config():
    """读取项目内配置；不依赖当前终端的工作目录。"""
    config = json.loads((ROOT / "config" / "features.json").read_text(encoding="utf-8"))
    positive = ("smoothing_tau_seconds", "calibration_seconds", "calibration_min_samples",
                "calibration_timeout_seconds", "max_frame_gap_seconds", "recovery_seconds",
                "baseline_loss_seconds", "max_jump_body_scales")
    if any(not isinstance(config.get(k), (int, float)) or not math.isfinite(config[k])
           or config[k] <= 0 for k in positive):
        raise ValueError("特征配置中的时间、样本数和跳变阈值必须为正数")
    if not 0 < config["visibility_threshold"] <= 1:
        raise ValueError("可见性阈值必须在(0,1]内")
    if config["baseline_loss_seconds"] <= config["max_frame_gap_seconds"]:
        raise ValueError("基线失效时长必须大于最大连续帧间隔")
    return config


def panel_lines(result, calibrator, fps, inference_ms):
    """无效数值显示--，不显示0以免被误认为测量结果。"""
    def fmt(value, unit="°", digits=1):
        return "--" if value is None else f"{value:.{digits}f}{unit}"

    raw, smooth = result.raw.angles, result.smoothed
    lines = ["步骤3：二维特征与标定", f"处理 {fps:.1f} FPS | 推理 {inference_ms:.1f} ms",
             "关节角度：原始 / 平滑"]
    for name, label in (("left_elbow", "左肘"), ("right_elbow", "右肘"),
                        ("left_knee", "左膝"), ("right_knee", "右膝"), ("trunk", "躯干偏离竖直")):
        lines.append(f"{label}：{fmt(raw[name])} / {fmt(smooth[name])}")
    lines += [f"全身数据：{'可用' if result.raw.full_body else '不足/离框/遮挡'}",
              "标定：" + result.calibration_status,
              "站姿基线：" + ("已就绪" if calibrator.standing else "未完成"),
              "坐姿基线：" + ("已就绪" if calibrator.seated else "未完成（可选）")]
    if calibrator.standing:
        lines.append(f"固定身体尺度：{calibrator.standing.scale_px:.1f} px")
    else:
        lines.append("身体尺度：站立肩中点至踝中点")
    lines += [f"髋部下降：{fmt(result.hip_drop, ' 个身体尺度', 3)}",
              f"向下速度：{fmt(result.down_speed, ' 个尺度/秒', 3)}",
              "运动：" + result.motion_status,
              "位移/速度向下为正，不是米或米/秒",
              "C：站姿标定  V：坐姿标定  X：清除",
              "I：编号  S：仅骨架  Q/Esc：退出",
              "换人、移动镜头或距离变化后重新C",
              "当前不计数、不评分、不触发跌倒报警"]
    return lines


def parse_args():
    parser = argparse.ArgumentParser(description="特征预览与站立/坐姿标定")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--backend", choices=["auto", "dshow", "msmf"], default="auto")
    parser.add_argument("--duration", type=float, default=0)
    parser.add_argument("--headless", action="store_true", help="仅运行特征链路，不开启窗口")
    args = parser.parse_args()
    if args.camera < 0 or min(args.width, args.height) <= 0 or not math.isfinite(args.duration) or args.duration < 0:
        parser.error("设备、尺寸或时长参数不合法")
    if args.headless and args.duration <= 0:
        parser.error("headless模式须指定正数duration")
    return args


def run(args):
    capture = None
    window_created = False
    try:
        import cv2
        from src.pose_engine import PoseEngine
        from src.pose_renderer import PoseRenderer
        from src.quality import assess_quality
        from src.feature_pipeline import FeaturePipeline

        config = load_config()
        pipeline = FeaturePipeline(config)
        renderer = None if args.headless else PoseRenderer()
        title = "rehab_guard_feature_preview"
        display_title = APP_TITLE + " · Features and Calibration"
        with PoseEngine() as engine:
            capture, frame = open_camera(cv2, args)
            if renderer:
                create_window(cv2, title, display_title)
                window_created = True
            print("特征链路启动：C站立标定，V坐姿标定；不保存视频或个人基线。", flush=True)
            started = time.perf_counter()
            last_ms = -1
            times = deque(maxlen=60)
            frames = detected = 0
            show_ids = skeleton_only = False
            while True:
                now = time.perf_counter()
                timestamp_ms = max(last_ms + 1, int((now - started) * 1000))
                last_ms = timestamp_ms
                pose = engine.process(frame, timestamp_ms)
                height, width = frame.shape[:2]
                result = pipeline.update(pose, width, height)
                frames += 1
                detected += bool(pose.landmarks)
                completed = time.perf_counter()
                times.append(completed)
                fps = ((len(times) - 1) / (times[-1] - times[0]) if len(times) > 1 else 0.0)
                if renderer:
                    usable, groups = assess_quality(pose.landmarks, config["visibility_threshold"])
                    display = renderer.draw(frame, pose, usable, groups, fps, completed - started,
                                            show_ids, skeleton_only,
                                            panel_lines(result, pipeline.calibrator, fps, pose.inference_ms))
                    cv2.imshow(title, display)
                    key = cv2.waitKey(1) & 0xFF
                    if key in (ord("q"), ord("Q"), 27):
                        break
                    if key in (ord("c"), ord("C")):
                        pipeline.request_calibration("standing")
                    if key in (ord("v"), ord("V")):
                        pipeline.request_calibration("seated")
                    if key in (ord("x"), ord("X")):
                        pipeline.clear()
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
                    raise RuntimeError("摄像头读取失败，请重新启动")
            print(f"处理{frames}帧，人体可见{detected}帧；"
                  f"整体{frames / max(time.perf_counter() - started, 0.001):.1f} FPS。")
            return 0
    except KeyboardInterrupt:
        print("已停止。")
        return 0
    except Exception as error:
        print(f"特征预览失败：{error}；请查看docs/steps/STEP3.md。", file=sys.stderr)
        return 1
    finally:
        if capture is not None:
            capture.release()
            print("摄像头已释放。")
        if window_created:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    sys.exit(run(parse_args()))
