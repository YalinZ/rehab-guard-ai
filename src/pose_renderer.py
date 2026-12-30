"""绘制当前帧骨架及中文信息面板；不缓存或保存摄像头图像。"""

from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# 人体拓扑连接，包含面部、四肢和躯干。只连接两端均有效的关键点。
CONNECTIONS = (
    (0, 1), (1, 2), (2, 3), (3, 7), (0, 4), (4, 5), (5, 6), (6, 8),
    (9, 10), (11, 12), (11, 13), (13, 15), (15, 17), (15, 19),
    (15, 21), (17, 19), (12, 14), (14, 16), (16, 18), (16, 20),
    (16, 22), (18, 20), (11, 23), (12, 24), (23, 24), (23, 25),
    (24, 26), (25, 27), (26, 28), (27, 29), (28, 30), (29, 31),
    (30, 32), (27, 31), (28, 32),
)


class PoseRenderer:
    def __init__(self):
        """使用Windows已有字体，不复制或分发系统字体文件。"""
        candidates = [Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"), Path("C:/Windows/Fonts/msyh.ttc"), Path("C:/Windows/Fonts/simhei.ttf")]
        font_path = next((path for path in candidates if path.is_file()), None)
        if font_path is None:
            raise RuntimeError("未找到微软雅黑或黑体，请安装可用中文字体后重试。")
        self.font = ImageFont.truetype(str(font_path), 18)

    def draw(self, frame, pose, usable, groups, fps, elapsed, show_ids=False, skeleton_only=False,
             panel_lines=None):
        """先画像素坐标骨架，再使用Pillow绘制中文；左/右均指受试者自身。"""
        height, width = frame.shape[:2]
        canvas = np.zeros_like(frame) if skeleton_only else frame.copy()
        points = [(int(p.x * (width - 1)), int(p.y * (height - 1)))
                  if usable[i] else None for i, p in enumerate(pose.landmarks)]
        for a, b in CONNECTIONS:
            if a < len(points) and b < len(points) and points[a] is not None and points[b] is not None:
                cv2.line(canvas, points[a], points[b], (60, 220, 70), 2, cv2.LINE_AA)
        for index, position in enumerate(points):
            if position is not None:
                cv2.circle(canvas, position, 4, (0, 200, 255), -1, cv2.LINE_AA)
                if show_ids:
                    cv2.putText(canvas, str(index), position, cv2.FONT_HERSHEY_SIMPLEX,
                                0.4, (255, 255, 255), 1, cv2.LINE_AA)

        # 独立右侧面板不遮挡人体；最低高度保证小分辨率下文字也完整。
        panel_width = 460 if panel_lines is not None else 360
        panel_height = len(panel_lines) * 29 + 20 if panel_lines is not None else 480
        output = np.zeros((max(height, panel_height), width + panel_width, 3), dtype=np.uint8)
        output[:height, :width] = canvas
        image = Image.fromarray(cv2.cvtColor(output, cv2.COLOR_BGR2RGB))
        draw = ImageDraw.Draw(image)
        lines = ["步骤2：人体姿态识别", "输入：本机摄像头（单人）",
                 f"实际画面：{width} × {height}", f"处理帧率：{fps:.1f} FPS",
                 f"本帧推理：{pose.inference_ms:.1f} ms", f"运行时间：{elapsed:.0f} 秒",
                 f"模型输出：{len(pose.landmarks)} / 33 点",
                 f"有效可见：{sum(usable)} / 33 点"]
        for name, (count, total) in groups.items():
            lines.append(f"{name}：{count}/{total} " + ("可见" if count == total else "请调整站位"))
        lines += ["已检测到人体" if pose.landmarks else "未检测到人体，请进入画面",
                  "I：编号  S：仅骨架", "Q / Esc：退出", "本地运行，不保存画面"]
        if panel_lines is not None:
            lines = panel_lines
        for index, line in enumerate(lines):
            draw.text((width + 12, 10 + index * 29), line, font=self.font, fill=(230, 235, 240))
        return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
