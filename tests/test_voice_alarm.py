"""模拟Linux播放器，并以真实短子进程验证取消及错误处理；不播放声音。"""

from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import wave

from src.safety.alarm import ALARM_TEXT, SoundAlarm


class VoiceAlarmTests(unittest.TestCase):
    def make_wav(self, path):
        with wave.open(str(path), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(16000)
            audio.writeframes(b"\x00\x00" * 160)

    def test_muted_never_looks_for_audio_tools(self):
        with patch("src.safety.alarm.shutil.which") as which:
            sound = SoundAlarm(enabled=False)
            sound.set_active(True)
            sound.close()
        which.assert_not_called()
        self.assertIsNone(sound._thread)

    def test_missing_linux_player_is_visible_without_crash(self):
        with patch("src.safety.alarm.platform.system", return_value="Linux"), \
                patch("src.safety.alarm.shutil.which", return_value=None):
            sound = SoundAlarm()
        self.assertIn("alsa-utils", sound.error)
        self.assertIn("声音失败", sound.status)
        self.assertIsNone(sound._thread)
        sound.close()

    def test_custom_wav_uses_selected_device_without_synthesis(self):
        called = threading.Event()
        commands = []
        def command(alarm, args, **kwargs):
            commands.append(args)
            called.set()
            return True
        with tempfile.TemporaryDirectory() as directory:
            wav = Path(directory) / "提示 音.wav"
            self.make_wav(wav)
            with patch("src.safety.alarm.platform.system", return_value="Linux"), \
                    patch("src.safety.alarm.shutil.which", return_value="/usr/bin/aplay"), \
                    patch.object(SoundAlarm, "_command", command):
                sound = SoundAlarm(device="plughw:CARD=Device,DEV=0", wav_path=wav)
                try:
                    sound.set_active(True)
                    self.assertTrue(called.wait(1))
                finally:
                    sound.close()
            self.assertEqual(commands, [["/usr/bin/aplay", "-q", "-D",
                                        "plughw:CARD=Device,DEV=0", str(wav.resolve())]])
            self.assertFalse(sound._thread.is_alive())

    def test_synthesizes_chinese_once_and_cleans_temporary_wav(self):
        played = threading.Event()
        commands = []
        def command(alarm, args, **kwargs):
            commands.append(args)
            if args[0] == "espeak-ng":
                self.make_wav(Path(args[args.index("-w") + 1]))
                self.assertFalse(kwargs["cancel_on_silence"])
            else:
                played.set()
            return True
        with patch("src.safety.alarm.platform.system", return_value="Linux"), \
                patch("src.safety.alarm.shutil.which", side_effect=lambda name: name), \
                patch.object(SoundAlarm, "_command", command):
            sound = SoundAlarm()
            try:
                sound.set_active(True)
                self.assertTrue(played.wait(1))
            finally:
                sound.close()
        self.assertEqual(commands[0][0:3], ["espeak-ng", "-v", "cmn"])
        self.assertEqual(commands[0][-1], ALARM_TEXT)
        self.assertEqual(len(commands), 2)
        self.assertFalse(sound.wav_path.exists())

    def test_playback_error_stops_repeating_and_preserves_error(self):
        failed = threading.Event()
        def command(alarm, args, **kwargs):
            failed.set()
            raise RuntimeError("device disconnected")
        with tempfile.TemporaryDirectory() as directory:
            wav = Path(directory) / "alarm.wav"
            self.make_wav(wav)
            with patch("src.safety.alarm.platform.system", return_value="Linux"), \
                    patch("src.safety.alarm.shutil.which", return_value="aplay"), \
                    patch.object(SoundAlarm, "_command", command):
                sound = SoundAlarm(wav_path=wav)
                sound.set_active(True)
                self.assertTrue(failed.wait(1))
                sound.close()
                self.assertIn("disconnected", sound.error)
                sound.set_active(True)
                self.assertFalse(sound._active.is_set())

    def test_ack_and_shutdown_terminate_and_reap_running_player(self):
        for action in ("ack", "close"):
            with self.subTest(action=action):
                sound = SoundAlarm(enabled=False)
                sound._active.set()
                launched = threading.Event()
                processes = []
                original = subprocess.Popen
                def launch(*args, **kwargs):
                    process = original(*args, **kwargs)
                    processes.append(process)
                    launched.set()
                    return process
                results = []
                with patch("src.safety.alarm.subprocess.Popen", side_effect=launch):
                    thread = threading.Thread(target=lambda: results.append(sound._command(
                        [sys.executable, "-c", "import time; time.sleep(20)"])))
                    thread.start()
                    self.assertTrue(launched.wait(2))
                    if action == "ack":
                        sound.set_active(False)
                    else:
                        sound.close()
                    thread.join(2)
                self.assertFalse(thread.is_alive())
                self.assertEqual(results, [False])
                self.assertIsNotNone(processes[0].poll())

    def test_nonzero_exit_reports_stderr_and_timeout_kills_process(self):
        sound = SoundAlarm(enabled=False)
        sound._active.set()
        with self.assertRaisesRegex(RuntimeError, "audio diagnostic"):
            sound._command([sys.executable, "-c", "import sys; sys.stderr.write('audio diagnostic'); sys.exit(1)"])
        started = time.monotonic()
        with self.assertRaisesRegex(RuntimeError, "超时"):
            sound._command([sys.executable, "-c", "import time; time.sleep(20)"], timeout=0.1)
        self.assertLess(time.monotonic() - started, 2)
        sound.close()


if __name__ == "__main__":
    unittest.main()
