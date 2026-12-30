"""训练结果落盘：只保存配置及逐次结果，不保存摄像头图像。"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def save_session(trainer, output_root=None):
    """先写临时JSON再替换，避免正常写入中断留下半个结果文件。"""
    directory = (Path(output_root) if output_root else ROOT / "outputs" / "sessions") / trainer.session_id
    directory.mkdir(parents=True, exist_ok=True)
    # 文件名由项目内动作类固定声明，不读取用户提供的任意路径。
    target = directory / getattr(trainer, "result_filename", "elbow.json")
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(trainer.snapshot(), ensure_ascii=False, indent=2, allow_nan=False),
                         encoding="utf-8")
    temporary.replace(target)
    return target
