"""统一中文界面：实时骨架、功能导航、任务状态、鼠标按钮与告警。"""

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from src.pose_renderer import PoseRenderer
from src.quality import assess_quality
from src.branding import APP_TITLE


class UnifiedUI(PoseRenderer):
    def __init__(self):
        super().__init__()
        self.heading_font = ImageFont.truetype(self.font.path, 25)
        self.small_font = ImageFont.truetype(self.font.path, 16)
        self.metric_font = ImageFont.truetype(self.font.path, 27)
        self.buttons = []

    @staticmethod
    def fit_text(draw, text, font, width):
        """按实际字宽省略，避免长提示覆盖相邻面板。"""
        if draw.textlength(text, font=font) <= width:
            return text
        while text and draw.textlength(text + "…", font=font) > width:
            text = text[:-1]
        return text + "…"

    def hit(self, x, y):
        for rectangle, action, enabled in self.buttons:
            if enabled and rectangle[0] <= x <= rectangle[2] and rectangle[1] <= y <= rectangle[3]:
                return action
        return None

    def draw_app(self, frame, pose, app, fps, sound_status, show_ids=False, skeleton_only=False):
        """固定逻辑画布，HighGUI缩放窗口；鼠标事件按图像坐标命中。"""
        canvas = np.zeros((820, 1240, 3), dtype=np.uint8)
        canvas[:] = (24, 17, 10)
        usable, groups = assess_quality(pose.landmarks, app.pipeline.config["visibility_threshold"])
        source = super().draw(frame, pose, usable, groups, fps, app.last_t, show_ids, skeleton_only, [])
        height, width = frame.shape[:2]
        # 保持纵横比，避免非4:3摄像头被拉伸。
        scale = min(700 / width, 525 / height)
        w, h = max(1, int(width * scale)), max(1, int(height * scale))
        x, y = 20 + (700 - w) // 2, 125 + (525 - h) // 2
        canvas[y:y+h, x:x+w] = cv2.resize(source[:height, :width], (w, h))
        image = Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB))
        draw = ImageDraw.Draw(image)
        # 轻量静态图形，不增加模型推理或网络依赖。
        draw.rectangle((0, 0, 1239, 57), fill="#101f32")
        draw.rounded_rectangle((20, 15, 45, 40), radius=7, fill="#20d5d2")
        draw.line((25, 28, 30, 28, 33, 21, 36, 34, 40, 28), fill="#082033", width=2)
        draw.text((58, 12), APP_TITLE, font=self.heading_font, fill="#eff8ff")
        demo = app.source == "synthetic_demo"
        draw.rounded_rectangle((933, 16, 1218, 42), radius=13,
                               fill="#3b3020" if demo else "#123a3e")
        draw.ellipse((945, 25, 951, 31), fill="#ffc56c" if demo else "#36dfb1")
        draw.text((960, 17), "合成演示 · 未使用摄像头" if demo else "本机摄像头 · 单人模式",
                  font=self.small_font, fill="#ffcf86" if demo else "#95eedb")
        draw.rounded_rectangle((736, 123, 1220, 651), radius=12,
                               fill="#112237", outline="#284157")
        draw.rectangle((750, 139, 753, 158), fill="#20d5d2")
        draw.text((765, 135), "任务状态与实时反馈", font=self.font, fill="#ecf6ff")
        draw.line((750, 169, 1205, 169), fill="#284157")
        # 视频四角定位线，保持原始画面比例。
        for cx, cy, dx, dy in ((20,125,1,1),(720,125,-1,1),(20,650,1,-1),(720,650,-1,-1)):
            draw.line((cx,cy,cx+dx*23,cy), fill="#20d5d2", width=2)
            draw.line((cx,cy,cx,cy+dy*23), fill="#20d5d2", width=2)
        self.buttons = []

        def button(box, label, action, enabled=True, selected=False):
            color = "#124d61" if selected else "#1b334c" if enabled else "#162334"
            if action == "toggle" and enabled:
                color = "#087f87"
            elif action == "finish" and enabled:
                color = "#245389"
            draw.rounded_rectangle(box, radius=8, fill=color,
                                   outline="#25d4d0" if selected else "#34516c" if enabled else "#223247")
            if selected:
                draw.rectangle((box[0]+10, box[3]-3, box[2]-10, box[3]-1), fill="#20d5d2")
            draw.text((box[0] + 12, box[1] + 9), label, font=self.small_font,
                      fill="#ffffff" if enabled else "#7f8993")
            self.buttons.append((box, action, enabled))

        for index, (mode, label) in enumerate((("elbow", "1  肘关节屈伸"), ("sit", "2  坐站练习"), ("safety", "3  安全监护"))):
            button((20 + index * 238, 70, 246 + index * 238, 110), label, mode,
                   not app.finished, app.mode == mode)
        draw.text((749, 68), "本场有效动作", font=self.small_font, fill="#91a9c1")
        draw.text((858, 65), f"{app.total_count:02d}", font=self.metric_font, fill="#4de0d8")
        draw.text((941, 68), "会话时长", font=self.small_font, fill="#91a9c1")
        seconds = int(app.last_t)
        draw.text((1025, 65), f"{seconds // 60:02d}:{seconds % 60:02d}", font=self.metric_font, fill="#eaf5ff")

        fmt = lambda v: "--" if v is None else f"{v:.1f}°"
        result = app.last_result
        lines = ["任务：" + ("已结束，O查看报告" if app.finished else "进行中，空格开始/暂停"),
                 "对象：" + app.participant[:22],
                 "当前提示：" + app.message,
                 "监护策略：仅运行当前选中功能"]
        if result is not None:
            if app.mode == "elbow":
                t = app.trainer
                phases = {"WAIT_START": "伸展准备", "READY": "准备就绪", "FLEXING": "屈曲中", "HOLDING": "目标位保持", "RETURNING": "返回伸展"}
                lines += ["侧别：" + ("本人左臂" if t.side == "left" else "本人右臂"),
                          "动作：" + phases[t.phase] + (" / 运行" if t.running else " / 暂停"),
                          f"当前子任务：{t.count}/{t.config['target_repetitions']} 次；未完成 {t.incomplete_count}",
                          "当前肘角：" + fmt(result.smoothed[t.side + "_elbow"]),
                          f"连续保持：{t.hold_progress:.1f}/{t.config['hold_seconds']:.1f} 秒",
                          "反馈：" + t.message,
                          "上次参考分：" + (f"{t.last_score['total']:.1f}" if t.last_score else "--"),
                          "完整屈伸并返回后才计数；无需C/V"]
            elif app.mode == "sit":
                t = app.trainer
                phases = {"WAIT_SEATED": "坐稳准备", "READY": "准备就绪", "RISING": "起立/站稳", "STANDING": "站稳，等待坐下", "SITTING": "坐下/坐稳"}
                lines += ["动作：" + phases[t.phase] + (" / 运行" if t.running else " / 暂停"),
                          f"当前子任务：{t.count}/{t.config['target_repetitions']} 次；未完成 {t.incomplete_count}",
                          "双膝：" + fmt(result.smoothed["left_knee"]) + " / " + fmt(result.smoothed["right_knee"]),
                          "髋高度进度：" + (f"{t.progress:.2f}（坐0，站1）" if t.progress is not None else "待C/V及有效肩髋（非角度）"),
                          "训练基线：" + ("有效" if t.calibration_valid else "需C站姿/V坐姿"),
                          "标定：" + app.pipeline.calibrator.message,
                          "反馈：" + t.message,
                          "站姿髋下降：" + (f"{result.hip_drop:.2f} 个尺度" if result.hip_drop is not None else "待C或肩髋不可见"),
                          "完整坐→站稳→坐稳后计数"]
            else:
                d, s = app.detector, app.last_sample
                names = {"DISARMED": "暂停", "MONITORING": "监护开启", "CANDIDATE": "候选观察", "UNCERTAIN": "待人工复核", "ALARM": "疑似跌倒告警"}
                lines += ["状态：" + names[d.state], "标定：" + app.pipeline.calibrator.message,
                          "质量：" + ("可靠观察" if d.last_sample_valid else result.motion_status),
                          "躯干角：" + fmt(s.trunk),
                          "向下速度：" + (f"{s.down_speed:.2f} 个尺度/秒" if s.down_speed is not None else "--"),
                          f"候选 {len(d.events)} 条；疑似告警 {sum(e['alarm_seconds'] is not None for e in d.events)} 条",
                          "反馈：" + d.message, "声音：" + sound_status,
                          "髋下降：" + (f"{result.hip_drop:.2f} 个尺度" if result.hip_drop is not None else "待C或肩髋不可见"),
                          f"触发：快降+倾斜≥{d.config['tilt_enter_deg']:g}°+低位{d.config['confirm_seconds']:g}秒"]
            if app.mode == "sit":
                lines += ["运动：" + result.motion_status]
            lines += [f"处理帧率 {fps:.1f} FPS；推理 {pose.inference_ms:.1f} ms",
                      "当前质量：" + ("有效" if app.last_quality else "不足/尚未就绪"),
                      "二维规则原型，结果待人工复核"]
        for index, line in enumerate(lines):
            color = "#7ce6df" if line.startswith(("当前提示", "反馈", "状态")) else "#c3d3e4"
            draw.text((750, 181 + index * 27), self.fit_text(draw, line, self.small_font, 454),
                      font=self.small_font, fill=color)
        draw.line((20, 687, 1220, 687), fill="#294157")
        draw.text((20, 662), "切换或重置保留历史；E结束生成报告，O打开报告", font=self.small_font, fill="#bdcfdf")

        row1 = (("空格 开始/暂停", "toggle"), ("C 站姿标定", "standing"), ("V 坐姿标定", "seated"),
                ("R 重置/复位", "reset"), ("E 结束与报告", "finish"), ("O 查看报告", "open"), ("Q 保存退出", "quit"))
        row2 = (("L 选左臂", "left"), ("H 选右臂", "right"), ("A 确认静音", "ack"),
                ("B 测试声音", "sound"), ("X 清除基线", "clear"), ("I 关键点编号", "ids"), ("S 仅骨架", "skeleton"))
        for row_index, row in enumerate((row1, row2)):
            for index, (label, action) in enumerate(row):
                enabled = not app.finished or action in ("open", "quit")
                if action in ("left", "right") and app.mode != "elbow":
                    enabled = False
                if action in ("standing", "clear") and app.mode == "elbow":
                    enabled = False
                if action == "seated" and app.mode != "sit":
                    enabled = False
                if action == "ack" and app.mode != "safety":
                    enabled = False
                button((20 + index * 173, 698 + row_index * 49, 183 + index * 173, 740 + row_index * 49),
                       label, action, enabled)
        if app.detector.active:
            d = app.detector
            color = "#c91f35" if d.state == "ALARM" else "#b96900"
            text = ("疑似跌倒！请人工查看，A确认静音" if d.state == "ALARM" else "候选待观察/复核，请人工查看")
            if d.active["acknowledged_seconds"] is not None:
                text = "事件已确认：直立稳定后R复位"
            draw.rectangle((20, 125, 720, 163), fill=color)
            draw.text((30, 133), text, font=self.font, fill="white")
            draw.rectangle((0, 0, 1239, 819), outline=color, width=5)
        if app.source == "synthetic_demo":
            draw.rectangle((20, 165, 720, 199), fill="#1e4ba0")
            draw.text((30, 170), "合成演示：T异常轨迹，U恢复；未使用摄像头", font=self.small_font, fill="white")
        return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
