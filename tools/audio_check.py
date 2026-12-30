"""不启动摄像头，检查播放设备并试听告警。"""

import argparse
import shutil
import subprocess
import time

from src.safety.alarm import SoundAlarm


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="列出ALSA播放设备，不试听")
    parser.add_argument("--audio-device", default="default")
    parser.add_argument("--alarm-wav")
    args = parser.parse_args()
    if args.list:
        player = shutil.which("aplay")
        if not player:
            print("请先运行 sudo apt install alsa-utils")
            return 1
        return subprocess.run([player, "-l"], check=False).returncode
    sound = SoundAlarm(device=args.audio_device, wav_path=args.alarm_wav)
    try:
        print("开始8秒测试；Ctrl+C停止。Linux播报中文提示，Windows保留蜂鸣。")
        sound.set_active(True)
        end = time.monotonic() + 8
        while time.monotonic() < end and not sound.error:
            time.sleep(0.05)
        if sound.error:
            return 1
        print("播放命令未报告错误，请人工确认目标喇叭是否出声。")
        return 0
    except KeyboardInterrupt:
        return 0
    finally:
        sound.close()


if __name__ == "__main__":
    raise SystemExit(main())
