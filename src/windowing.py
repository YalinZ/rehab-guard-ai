"""将OpenCV内部窗口标识与可见标题分开，兼容Qt的窗口名称查找。"""


def create_window(cv2, window_id, display_title):
    if not window_id or not window_id.isascii():
        raise ValueError("OpenCV窗口内部标识必须是非空ASCII字符串")
    cv2.namedWindow(window_id, cv2.WINDOW_NORMAL)
    cv2.setWindowTitle(window_id, display_title)
