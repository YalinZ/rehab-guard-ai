"""后台告警：Windows蜂鸣，Linux离线中文语音；不阻塞推理。"""

from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
import threading
import time
import wave

ALARM_TEXT = "注意，检测到疑似跌倒，请家属或护理人员立即查看。"


class SoundAlarm:
    def __init__(self, enabled=True, beeper=None, device="default", wav_path=None):
        self.enabled = enabled
        self.error = None
        self._active = threading.Event()
        self._stop = threading.Event()
        self._thread = None
        self.device = device
        self.wav_path = Path(wav_path).expanduser().resolve() if wav_path else None
        self._temporary = None
        if enabled:
            try:
                if beeper is None and platform.system() == "Windows":
                    import winsound
                    beeper = winsound.Beep
                elif beeper is None:
                    self._player = shutil.which("aplay")
                    if not self._player:
                        raise RuntimeError("缺少aplay，请运行 sudo apt install alsa-utils")
                    if self.wav_path:
                        with wave.open(str(self.wav_path), "rb") as audio:
                            if audio.getnframes() <= 0:
                                raise ValueError("报警WAV没有音频")
                    else:
                        self._synth = shutil.which("espeak-ng")
                        if not self._synth:
                            raise RuntimeError("缺少中文合成工具，请运行 sudo apt install espeak-ng espeak-ng-data")
                self._beeper = beeper
                self._thread = threading.Thread(target=self._worker, daemon=True)
                self._thread.start()
            except Exception as error:
                self._fail(error)

    def _fail(self, error):
        self.error = str(error)
        self._active.clear()
        print("声音告警不可用：" + self.error, flush=True)

    @property
    def status(self):
        if not self.enabled:
            return "静音模式"
        if self.error:
            return "声音失败，请查看终端提示"
        return "声音告警中" if self._active.is_set() else "声音待机"

    def _command(self, command, cancel_on_silence=True, timeout=30):
        """无shell执行；确认静音及退出均终止并回收播放子进程。"""
        with tempfile.TemporaryFile() as errors:
            process = subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=errors)
            deadline = time.monotonic() + timeout
            try:
                while process.poll() is None:
                    if self._stop.is_set() or (cancel_on_silence and not self._active.is_set()):
                        return False
                    if time.monotonic() >= deadline:
                        raise RuntimeError("音频命令超时：" + Path(command[0]).name)
                    self._stop.wait(0.03)
                if process.returncode:
                    errors.seek(0)
                    detail = errors.read(2048).decode("utf-8", errors="replace").strip()
                    raise RuntimeError(detail or "音频命令失败：" + Path(command[0]).name)
                return True
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=0.3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()

    def _worker(self):
        try:
            if self._beeper is None and self.wav_path is None:
                self._temporary = tempfile.TemporaryDirectory(prefix="rehab_alarm_")
                self.wav_path = Path(self._temporary.name) / "alarm.wav"
                if not self._command([self._synth, "-v", "cmn", "-s", "150", "-w",
                                      str(self.wav_path), ALARM_TEXT], cancel_on_silence=False):
                    return
                with wave.open(str(self.wav_path), "rb") as audio:
                    if audio.getnframes() <= 0:
                        raise RuntimeError("中文合成没有生成有效音频")
            while not self._stop.is_set():
                if not self._active.wait(0.1):
                    continue
                if self._stop.is_set():
                    break
                if self._beeper is not None:
                    self._beeper(1600, 180)
                else:
                    self._command([self._player, "-q", "-D", self.device, str(self.wav_path)])
                end = time.monotonic() + 1.5
                while self._active.is_set() and not self._stop.is_set() and time.monotonic() < end:
                    self._stop.wait(0.03)
        except Exception as error:
            self._fail(error)
        finally:
            if self._temporary:
                self._temporary.cleanup()

    def set_active(self, active):
        if active and self.enabled and not self.error and not self._stop.is_set():
            self._active.set()
        else:
            self._active.clear()

    def close(self):
        self._active.clear()
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
