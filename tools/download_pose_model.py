"""下载固定版本的Google官方Lite模型；运行预览时不会自动联网。"""

import hashlib
from pathlib import Path
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
URL = ("https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
       "pose_landmarker_lite/float16/1/pose_landmarker_lite.task")


def main():
    """先下载临时文件并检查模型包，再原子替换，避免留下半个模型。"""
    target = ROOT / "models" / "pose_landmarker_lite.task"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file() and zipfile.is_zipfile(target):
        print(f"模型已存在：{target}")
    else:
        temporary = target.with_suffix(".download")
        try:
            print(f"从Google官方地址下载模型：{URL}", flush=True)
            with urllib.request.urlopen(URL, timeout=90) as response, temporary.open("wb") as output:
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
            if not zipfile.is_zipfile(temporary):
                raise RuntimeError("下载内容不是有效的模型包，请检查网络。")
            with zipfile.ZipFile(temporary) as archive:
                names = archive.namelist()
                if not any("pose_landmarks_detector" in name for name in names):
                    raise RuntimeError("模型包缺少姿态识别模型。")
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    print(f"文件大小：{target.stat().st_size} 字节")
    print(f"SHA256（本地记录）：{hashlib.sha256(target.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
