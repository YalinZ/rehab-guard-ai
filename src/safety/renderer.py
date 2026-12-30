"""安全监护的中文面板、红色告警、橙色待复核和明确演示来源。"""

import cv2
import numpy as np
from PIL import Image, ImageDraw
from src.pose_renderer import PoseRenderer


class SafetyRenderer(PoseRenderer):
    def draw_monitor(self, frame, pose, usable, groups, detector, sample, sound_status,
                     fps, elapsed, show_ids=False, skeleton_only=False, calibration_status=""):
        names = {"DISARMED": "暂停", "MONITORING": "监护开启", "CANDIDATE": "候选观察",
                 "ALARM": "疑似跌倒告警", "UNCERTAIN": "待人工复核"}
        fmt = lambda v, unit: "--" if v is None else f"{v:.2f}{unit}"
        lines = ["步骤6：疑似跌倒监护", "输入：" + ("合成关键点演示" if detector.source == "synthetic_demo" else "本机摄像头"),
                 "状态：" + names[detector.state], f"处理 {fps:.1f} FPS | 推理 {pose.inference_ms:.1f} ms",
                 "基线：" + ("站姿已标定" if detector.baseline else "需C站立标定"),
                 "标定：" + calibration_status,
                 "数据质量：" + ("当前有效" if detector.last_sample_valid else "不可可靠判断/恢复中"),
                 "躯干倾角：" + fmt(sample.trunk, "°"),
                 "髋部下降：" + fmt(sample.hip_drop, " 个尺度"),
                 "肩相对站姿髋：" + fmt(sample.shoulder_drop, " 个尺度"),
                 "向下速度：" + fmt(sample.down_speed, " 个尺度/秒"),
                 f"低位连续：{detector.confirm_progress:.1f}/{detector.config['confirm_seconds']:.1f}秒",
                 f"候选记录：{len(detector.events)} | 疑似告警：{sum(e['alarm_seconds'] is not None for e in detector.events)}",
                 "声音：" + sound_status,
                 "提示：" + detector.message]
        if detector.active:
            lines += ["事件：" + detector.active["event_id"],
                      "人工确认：" + ("已确认" if detector.active["acknowledged_seconds"] is not None else "待A确认")]
        else:
            lines += ["事件：无锁存事件", "确认不代表诊断或判断事件真伪"]
        lines += ["C：站立标定  空格：启用/暂停",
                  "A：确认静音  R：直立稳定后复位",
                  "B：测试声音  X：清基线  E：保存",
                  "I：编号  S：仅骨架  Q/Esc：保存退出"]
        if detector.source == "synthetic_demo":
            lines += ["T：合成下降倾斜  U：合成恢复直立"]
        else:
            lines += ["固定镜头、单人全身入镜；不真实摔倒"]
        lines += ["规则原型，不保证检出全部真实跌倒"]
        output = super().draw(frame, pose, usable, groups, fps, elapsed, show_ids, skeleton_only, lines)
        image = Image.fromarray(cv2.cvtColor(output, cv2.COLOR_BGR2RGB))
        draw = ImageDraw.Draw(image)
        banner = ""
        color = (230, 140, 0)
        if detector.state == "ALARM":
            color = (200, 20, 30)
            banner = ("告警已确认：恢复直立后R复位"
                      if detector.active["acknowledged_seconds"] is not None
                      else "疑似跌倒！请人工查看，A确认静音")
        elif detector.state == "UNCERTAIN":
            banner = "候选跟踪中断，请人工复核"
        elif detector.state == "CANDIDATE":
            banner = "疑似候选观察，尚未确认"
        elif detector.armed and not detector.last_sample_valid:
            banner = "当前无法可靠监测，请调整站位"
        if banner:
            draw.rectangle((0, 0, image.width - 1, image.height - 1), outline=color, width=6)
            draw.rectangle((6, 6, frame.shape[1] - 6, 45), fill=color)
            draw.text((14, 12), banner, font=self.font, fill="white")
        if detector.source == "synthetic_demo":
            draw.rectangle((6, 48, frame.shape[1] - 6, 82), fill=(30, 75, 160))
            draw.text((14, 52), "合成关键点演示：未使用摄像头", font=self.font, fill="white")
        return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
