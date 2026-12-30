r"""步骤1：验证摄像头读取、显示、性能统计和资源释放。

在项目根目录运行：
    .venv\Scripts\python.exe -m tools.camera_check
此脚本不录音，不保存照片或视频，不向网络传输画面。
"""

from src.branding import APP_TITLE
from src.windowing import create_window

import argparse
import platform
import sys
import time
from collections import deque


def parse_args():
    """解析命令行参数，便于更换设备、分辨率及Windows采集后端。"""
    parser = argparse.ArgumentParser(description="摄像头检查：Q或Esc退出；不保存画面")
    parser.add_argument("--camera", type=int, default=0, help="摄像头编号，默认0")
    parser.add_argument("--width", type=int, default=640, help="请求画面宽度")
    parser.add_argument("--height", type=int, default=480, help="请求画面高度")
    parser.add_argument("--backend", choices=["auto", "dshow", "msmf"], default="auto")
    parser.add_argument("--duration", type=float, default=0, help="运行秒数；0表示手动退出")
    parser.add_argument("--probe", action="store_true", help="只验证能否读取一帧，不打开预览窗口")
    args = parser.parse_args()
    if args.camera < 0 or args.width <= 0 or args.height <= 0 or args.duration < 0:
        parser.error("设备编号和时长不能为负数，宽高必须大于0")
    return args


def open_camera(cv2, args):
    """依次尝试采集后端；每次失败都释放设备，不自动切换其他摄像头。"""
    backends = {"auto": cv2.CAP_ANY, "dshow": cv2.CAP_DSHOW, "msmf": cv2.CAP_MSMF}
    names = [args.backend]
    if args.backend == "auto" and platform.system() == "Windows":
        names += ["dshow", "msmf"]
    if args.backend != "auto" and platform.system() != "Windows":
        raise RuntimeError("dshow/msmf仅适用于Windows，请使用--backend auto")
    for name in names:
        print(f"尝试打开摄像头 {args.camera}，后端：{name}", flush=True)
        capture = cv2.VideoCapture(args.camera, backends[name])
        accepted = False
        try:
            if not capture.isOpened():
                continue
            # 分辨率是向驱动发出的请求，最终数值以实际读出的帧为准。
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, args.width)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, args.height)
            # 某些摄像头启动较慢，允许短时间预热。
            for _ in range(30):
                ok, frame = capture.read()
                if ok and frame is not None and frame.size:
                    accepted = True
                    return capture, frame
                time.sleep(0.05)
        finally:
            if not accepted:
                capture.release()
    raise RuntimeError("无法读取摄像头。请检查隐私权限、设备编号，以及是否被会议软件占用。")


def run(args):
    """运行检查；所有退出路径均通过finally释放摄像头和窗口。"""
    try:
        import cv2
    except ImportError:
        print("缺少OpenCV。请先运行项目根目录的 setup.bat。", file=sys.stderr)
        return 1

    capture = None
    window_created = False
    title = "rehab_guard_camera_check"
    display_title = APP_TITLE + " · Camera Check (Q / Esc to exit)"
    try:
        capture, frame = open_camera(cv2, args)
        height, width = frame.shape[:2]
        print(f"读取成功：实际分辨率 {width} x {height}；后端 {capture.getBackendName()}")
        print(f"Python {platform.python_version()}；OpenCV {cv2.__version__}")
        if args.probe:
            print("探测通过：成功读取一帧；未保存图像。")
            return 0

        create_window(cv2, title, display_title)
        window_created = True
        print("请确认预览画面。将焦点放在画面窗口，按Q或Esc退出。", flush=True)
        started = time.perf_counter()
        timestamps = deque(maxlen=60)
        frames = 0
        failures = 0
        while True:
            now = time.perf_counter()
            timestamps.append(now)
            frames += 1
            elapsed = now - started
            # 滚动计算的是采集+显示循环帧率，不是未来姿态模型的推理帧率。
            fps = ((len(timestamps) - 1) / (timestamps[-1] - timestamps[0])
                   if len(timestamps) > 1 and timestamps[-1] > timestamps[0] else 0.0)
            height, width = frame.shape[:2]
            lines = [f"Camera: {args.camera} | {width} x {height}",
                     f"Capture/display FPS: {fps:.1f} | Time: {elapsed:.1f}s",
                     "Q / Esc: exit | Local preview only"]
            # OpenCV内置字体不支持中文，因此画面使用英文，终端说明使用中文。
            for index, line in enumerate(lines):
                position = (12, 28 + index * 28)
                cv2.putText(frame, line, position, cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                            (0, 0, 0), 3, cv2.LINE_AA)
                cv2.putText(frame, line, position, cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                            (0, 255, 0), 1, cv2.LINE_AA)
            cv2.imshow(title, frame)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), ord("Q"), 27):
                break
            if cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                break
            if args.duration and elapsed >= args.duration:
                break

            # 连续读取失败则终止，不一直显示旧画面假装设备正常。
            while True:
                ok, next_frame = capture.read()
                if ok and next_frame is not None and next_frame.size:
                    frame = next_frame
                    failures = 0
                    break
                failures += 1
                if failures >= 10:
                    raise RuntimeError("摄像头连续10次读取失败，请检查设备后重新启动。")
                time.sleep(0.05)

        print(f"预览结束：显示 {frames} 帧，运行 {time.perf_counter() - started:.1f} 秒。")
        return 0
    except KeyboardInterrupt:
        print("已通过Ctrl+C停止。")
        return 0
    except (RuntimeError, cv2.error) as error:
        print(f"检查失败：{error}", file=sys.stderr)
        return 1
    finally:
        if capture is not None:
            capture.release()
            print("摄像头已释放。", flush=True)
        if window_created:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    sys.exit(run(parse_args()))
