"""Qt窗口使用ASCII标识，中文仅作为可见标题。"""

import unittest
from src.branding import APP_TITLE
from src.windowing import create_window


class QtLikeBackend:
    WINDOW_NORMAL = 0

    def __init__(self):
        self.windows = {}

    def namedWindow(self, name, flags):
        self.windows[name] = name

    def setWindowTitle(self, name, title):
        self.windows[name] = title

    def setMouseCallback(self, name, callback):
        # 模拟Qt回调接口将UTF-8字节按Latin-1解释后的名称查找。
        lookup = name.encode("utf-8").decode("latin-1")
        if lookup not in self.windows:
            raise RuntimeError("NULL window handler")
        self.callback = callback


class WindowingTests(unittest.TestCase):
    def test_chinese_caption_keeps_callback_window_resolvable(self):
        backend = QtLikeBackend()
        create_window(backend, "rehab_guard_main", APP_TITLE)
        callback = lambda *args: None
        backend.setMouseCallback("rehab_guard_main", callback)
        self.assertEqual(backend.windows["rehab_guard_main"], APP_TITLE)
        self.assertIs(backend.callback, callback)

    def test_rejects_non_ascii_internal_id(self):
        backend = QtLikeBackend()
        with self.assertRaises(ValueError):
            create_window(backend, APP_TITLE, APP_TITLE)
        self.assertEqual(backend.windows, {})
