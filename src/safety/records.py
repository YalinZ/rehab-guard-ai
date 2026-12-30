"""安全监护会话与事件保存；不保存图像和逐帧关键点。"""

import json
from pathlib import Path


def save_safety_session(detector, output_root=None):
    root = Path(output_root) if output_root else Path(__file__).resolve().parents[2] / "outputs" / "safety"
    directory = root / detector.session_id
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / "events.json"
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(detector.snapshot(), ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(target)
    return target
