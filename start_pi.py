"""树莓派排线摄像头入口：python start_pi.py；只测采集：python start_pi.py --probe。

需要 apt 安装的 python3-picamera2，以及启用 --system-site-packages 的系统 Python 虚拟环境。
只在本次进程替换共享的采集函数，保留原 main.py 和 Windows 启动方式。
"""

import sys
import time


class PiCapture:
    """提供现有程序需要的 read/release/getBackendName 接口。"""

    def __init__(self, camera, width, height):
        from picamera2 import Picamera2

        self.camera = Picamera2(camera_num=camera)
        self.started = False
        try:
            config = self.camera.create_video_configuration(
                # Picamera2 的 RGB888 在内存中为 BGR，正好匹配 OpenCV。
                main={"size": (width, height), "format": "RGB888"},
                controls={"FrameRate": 30},
                buffer_count=4,
            )
            self.camera.configure(config)
            self.camera.start()
            self.started = True
            time.sleep(1)
        except BaseException:
            self.release()
            raise

    def read(self):
        if self.camera is None:
            return False, None
        try:
            frame = self.camera.capture_array("main")
        except Exception as error:
            raise RuntimeError(f"Picamera2 读取失败：{error}") from error
        return frame is not None and frame.size > 0, frame

    def getBackendName(self):
        return "Picamera2/libcamera"

    def release(self):
        camera, self.camera = self.camera, None
        if camera is not None:
            try:
                if self.started:
                    camera.stop()
            finally:
                camera.close()
                self.started = False


def open_pi_camera(cv2, args):
    if args.backend != "auto":
        raise RuntimeError("树莓派排线摄像头请使用默认的 --backend auto。")
    capture = None
    try:
        print(f"通过 Picamera2 打开排线摄像头 {args.camera}……", flush=True)
        capture = PiCapture(args.camera, args.width, args.height)
        ok, frame = capture.read()
        if not ok:
            raise RuntimeError("Picamera2 未返回有效画面。")
        print(f"采集成功：{frame.shape[1]}×{frame.shape[0]}；Picamera2/libcamera", flush=True)
        return capture, frame
    except BaseException:
        if capture is not None:
            capture.release()
        raise


def main():
    from tools import camera_check

    original_open = camera_check.open_camera
    camera_check.open_camera = open_pi_camera
    try:
        if "--probe" in sys.argv[1:]:
            return camera_check.run(camera_check.parse_args())
        import main as app

        return app.run(app.parse_args())
    except Exception as error:
        print(f"树莓派启动失败：{error}", file=sys.stderr)
        return 1
    finally:
        camera_check.open_camera = original_open


if __name__ == "__main__":
    sys.exit(main())
