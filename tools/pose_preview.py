"""步骤2入口：显示人体骨架与质量面板，不执行动作评分或跌倒判断。"""

from src.branding import APP_TITLE
from src.windowing import create_window

import argparse
import sys
import time
from collections import deque

from tools.camera_check import open_camera


def parse_args():
    parser = argparse.ArgumentParser(description="人体姿态预览；Q/Esc退出，I编号，S仅骨架")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--backend", choices=["auto", "dshow", "msmf"], default="auto")
    parser.add_argument("--duration", type=float, default=0)
    parser.add_argument("--visibility", type=float, default=0.5, help="可见性与存在置信度阈值")
    parser.add_argument("--headless", action="store_true", help="仅测试推理，不创建窗口，必须指定时长")
    parser.add_argument("--self-test", action="store_true", help="使用空白图测试模型，不打开摄像头")
    args = parser.parse_args()
    if args.camera < 0 or min(args.width, args.height) <= 0 or args.duration < 0:
        parser.error("设备编号、尺寸或时长不合法")
    if not 0 < args.visibility <= 1:
        parser.error("visibility必须大于0且不超过1")
    if args.headless and args.duration <= 0 and not args.self_test:
        parser.error("headless模式必须指定正数duration")
    return args


def run(args):
    """统一管理模型、摄像头和窗口生命周期，异常时不占用设备。"""
    capture = None
    window_created = False
    try:
        import cv2
        import numpy as np
        from src.pose_engine import PoseEngine
        from src.quality import assess_quality
        from src.pose_renderer import PoseRenderer

        title = "rehab_guard_pose_preview"
        display_title = APP_TITLE + " · Pose Preview"
        with PoseEngine() as engine:
            if args.self_test:
                for timestamp in (0, 33):
                    pose = engine.process(np.zeros((480, 640, 3), dtype=np.uint8), timestamp)
                    assert not pose.landmarks, "空白图不应识别到人体"
                print("模型自检通过：加载成功，连续VIDEO推理成功，空白图无人体。")
                return 0

            renderer = None if args.headless else PoseRenderer()
            capture, frame = open_camera(cv2, args)
            print(f"摄像头就绪：{frame.shape[1]}×{frame.shape[0]}，{capture.getBackendName()}")
            if renderer:
                create_window(cv2, title, display_title)
                window_created = True
            print("开始单人姿态识别。请完整入镜；画面不会保存。", flush=True)
            started = time.perf_counter()
            timestamps = deque(maxlen=60)
            show_ids = skeleton_only = False
            last_ms = -1
            frames = detected = full_body = 0
            inference_total = 0.0
            while True:
                # 实际采集时间用于时序推理；保证毫秒取整后也严格递增。
                now = time.perf_counter()
                timestamp_ms = max(last_ms + 1, int((now - started) * 1000))
                last_ms = timestamp_ms
                pose = engine.process(frame, timestamp_ms)
                usable, groups = assess_quality(pose.landmarks, args.visibility)
                frames += 1
                detected += bool(pose.landmarks)
                full_body += groups["坐站/全身"][0] == groups["坐站/全身"][1]
                inference_total += pose.inference_ms
                completed = time.perf_counter()
                timestamps.append(completed)
                fps = ((len(timestamps) - 1) / (timestamps[-1] - timestamps[0])
                       if len(timestamps) > 1 and timestamps[-1] > timestamps[0] else 0.0)
                elapsed = completed - started
                if renderer:
                    display = renderer.draw(frame, pose, usable, groups, fps, elapsed,
                                            show_ids, skeleton_only)
                    cv2.imshow(title, display)
                    key = cv2.waitKey(1) & 0xFF
                    if key in (ord("q"), ord("Q"), 27):
                        break
                    if key in (ord("i"), ord("I")):
                        show_ids = not show_ids
                    if key in (ord("s"), ord("S")):
                        skeleton_only = not skeleton_only
                    if cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                        break
                if args.duration and elapsed >= args.duration:
                    break
                # 读取失败直接报错，不使用上一帧重复推理伪装实时画面。
                ok, frame = capture.read()
                if not ok or frame is None or not frame.size:
                    raise RuntimeError("摄像头读取失败，请检查设备后重新启动。")

            print(f"处理{frames}帧；检测到人体{detected}帧；全身组可见{full_body}帧。")
            print(f"平均模型推理 {inference_total / frames:.1f} ms；"
                  f"整体处理 {frames / max(time.perf_counter() - started, 0.001):.1f} FPS。")
            return 0
    except KeyboardInterrupt:
        print("已停止。")
        return 0
    except Exception as error:
        print(f"姿态预览失败：{error}\n请查看docs/steps/STEP2.md中的排查步骤。", file=sys.stderr)
        return 1
    finally:
        if capture is not None:
            capture.release()
            print("摄像头已释放。")
        if window_created:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    sys.exit(run(parse_args()))
