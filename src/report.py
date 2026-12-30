"""统一记录与报告：JSON可追溯、TXT可阅读、HTML可打印、CSV可核对。"""

import csv
import html
import io
import json
from pathlib import Path
from src.branding import APP_TITLE


def atomic_text(path, text, encoding="utf-8"):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding=encoding)
    temporary.replace(path)


def display(value, digits=1):
    return "无数据" if value is None else f"{value:.{digits}f}"


def summary_lines(data):
    safety = data["safety"]
    metrics = data["metrics"]
    unresolved = [e for e in safety["events"] if e["status"] != "not_confirmed" and e["reset_seconds"] is None]
    return [APP_TITLE + " · 会话报告（待人工复核）",
            "状态：" + ("已结束" if data["finished"] else "进行中快照"),
            f"任务编号：{data['session_id']}", f"匿名对象：{data['participant']}",
            f"创建时间：{data['created_at']}",
            "来源：" + ("合成演示，不是摄像头实测" if data["source"] == "synthetic_demo" else "本机摄像头"),
            f"总时长：{data['elapsed_seconds']:.2f}秒（统计至最后处理帧）",
            f"训练启用：{metrics['training_seconds']:.2f}秒；有效观察：{metrics['training_valid_seconds']:.2f}秒；不可靠/中断：{metrics['training_unreliable_seconds']:.2f}秒",
            f"监护启用：{metrics['monitoring_seconds']:.2f}秒；有效观察：{metrics['monitoring_valid_seconds']:.2f}秒；不可靠/中断：{metrics['monitoring_unreliable_seconds']:.2f}秒",
            f"空闲/暂停/标定：{metrics['idle_seconds']:.2f}秒",
            f"处理帧率：{display(data['performance']['processing_fps'])}FPS；平均模型调用：{display(data['performance']['average_model_ms'])}毫秒",
            f"有效动作：{data['valid_repetitions']}次；未完成尝试：{data['incomplete_attempts']}次",
            f"已启动子任务目标：{data['started_task_goal']}次；完成度：{display(data['completion_percent'])}" + ("%" if data["completion_percent"] is not None else ""),
            f"肘部平均参考分：{display(data['elbow_average_reference_score'])}（仅完整肘部动作，不混合坐站）",
            f"候选记录：{safety['event_count']}；疑似告警：{safety['suspected_fall_count']}；未复位事件：{len(unresolved)}",
            "监护策略：" + data["monitoring_policy"],
            "复核状态：待人工复核；A确认不代表跌倒诊断或已完成救助。"]


def render_text(data):
    lines = summary_lines(data) + ["", "动作子任务："]
    for task in data["tasks"]:
        if not task["started"] and not task["records"]:
            continue
        label = "肘屈伸" if task["mode"] == "elbow" else "坐站"
        side = " / " + ("左臂" if task.get("side") == "left" else "右臂") if task["mode"] == "elbow" else ""
        lines.append(f"- {label}{side} | {task['session_id']} | {'已启动' if task['started'] else '未启动'} | 有效{task['valid_repetitions']}/{task['config']['target_repetitions']} | 未完成{task['incomplete_attempts']}")
        for record in task["records"]:
            lines.append(f"  {record['started_seconds']:.2f}—{record['ended_seconds']:.2f}秒 | {'有效' if record['valid'] else '未完成'} | {record['reason']}")
    lines += ["", "监护事件："]
    if not data["safety"]["events"]:
        lines.append("无事件记录；不能据此判断未监护期间没有异常。")
    for e in data["safety"]["events"]:
        lines.append(f"- {e['event_id']} | {e['status']} | 候选{e['started_seconds']:.2f}秒 | 告警{display(e['alarm_seconds'], 2)} | 确认{display(e['acknowledged_seconds'], 2)} | 复位{display(e['reset_seconds'], 2)}")
        lines.append("  " + e.get("resolution", e.get("uncertain_reason", e.get("reason", "待人工复核"))))
    lines += ["", "说明：二维投影规则原型；坐站不检测椅面接触，跌倒可能误报/漏报。",
              "动作总时长、监护时长均包含启用期间不可靠数据，可靠观察时间单独列出。",
              "重新进入动作或切侧新建子任务；未启动子任务不计入完成度分母。",
              "软件与模型版本、参数快照及逐次数据见session.json。",
              "人工复核人：____________  复核时间：____________  复核备注：____________"]
    return "\n".join(lines) + "\n"


def render_html(data):
    """所有文本均转义；报告无脚本、无远程资源，浏览器可直接打印。"""
    esc = lambda value: html.escape(str(value), quote=True)
    paragraphs = "".join(f"<p>{esc(line)}</p>" for line in summary_lines(data)[1:])
    rows = []
    detail_rows = []
    for task in data["tasks"]:
        if not task["started"] and not task["records"]:
            continue
        label = "肘屈伸" if task["mode"] == "elbow" else "坐站"
        side = {"left": "左臂", "right": "右臂"}.get(task.get("side"), "—")
        values = (label, side, "已启动" if task["started"] else "未启动", task["valid_repetitions"],
                  task["config"]["target_repetitions"], task["incomplete_attempts"], task["session_id"])
        rows.append("<tr>" + "".join(f"<td>{esc(v)}</td>" for v in values) + "</tr>")
        for index, record in enumerate(task["records"], 1):
            score = record.get("score")
            values = (label, side, index, "有效" if record["valid"] else "未完成", record["reason"],
                      f"{record['started_seconds']:.2f}—{record['ended_seconds']:.2f}",
                      display(score["total"]) if score else "—")
            detail_rows.append("<tr>" + "".join(f"<td>{esc(v)}</td>" for v in values) + "</tr>")
    event_rows = []
    for e in data["safety"]["events"]:
        values = (e["event_id"], e["status"], f"{e['started_seconds']:.2f}", display(e["alarm_seconds"], 2),
                  display(e["acknowledged_seconds"], 2), display(e["reset_seconds"], 2),
                  e.get("resolution", e.get("uncertain_reason", e.get("reason", "待人工复核"))))
        event_rows.append("<tr>" + "".join(f"<td>{esc(v)}</td>" for v in values) + "</tr>")
    def table(headers, body):
        return "<table><thead><tr>" + "".join(f"<th>{esc(v)}</th>" for v in headers) + "</tr></thead><tbody>" + ("".join(body) or f"<tr><td colspan='{len(headers)}'>无记录</td></tr>") + "</tbody></table>"
    cards = (
        ("有效动作", str(data["valid_repetitions"]), "次"),
        ("目标完成度", display(data["completion_percent"]), "%" if data["completion_percent"] is not None else ""),
        ("肘部平均参考分", display(data["elbow_average_reference_score"]), ""),
        ("疑似跌倒告警", str(data["safety"]["suspected_fall_count"]), "条"),
    )
    card_html = "".join("<div class='card'><span>" + esc(label) + "</span><strong>" + esc(value)
                        + "<small>" + esc(unit) + "</small></strong></div>" for label, value, unit in cards)
    css = """
    :root{--ink:#183047;--muted:#587086;--line:#dce6ee;--accent:#087f87}
    *{box-sizing:border-box}body{font:15px/1.75 'Noto Sans CJK SC','Microsoft YaHei',sans-serif;
    color:var(--ink);background:#edf3f8;margin:0}main{max-width:1180px;margin:32px auto;
    background:#fff;border:1px solid var(--line);border-radius:16px;overflow:hidden}
    header{background:#10273e;color:#edf9ff;padding:30px 36px;border-top:5px solid #20c9c6}
    .eyebrow{font-size:12px;letter-spacing:2px;color:#77dedb}h1{font-size:27px;line-height:1.5;margin:8px 0}
    .subtitle{color:#b9ccdd;margin:4px 0}.content{padding:28px 36px}.cards{display:grid;
    grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin-bottom:28px}
    .card{padding:18px;border:1px solid var(--line);border-radius:10px;background:#f6fafc}
    .card span{display:block;color:var(--muted);font-size:13px}.card strong{display:block;
    font-size:30px;line-height:1.5;color:var(--accent);font-variant-numeric:tabular-nums}
    small{font-size:13px;font-weight:normal;margin-left:6px}h2{font-size:19px;margin:30px 0 14px;
    border-left:4px solid #0b969c;padding-left:12px}p{margin:7px 0}
    .summary{display:grid;grid-template-columns:1fr 1fr;gap:0 24px}.summary p{padding:8px 0;
    border-bottom:1px solid #edf1f5;font-size:14px}.table-wrap{overflow-x:auto}
    table{border-collapse:collapse;width:100%;font-size:13px}td,th{border-bottom:1px solid var(--line);
    padding:11px 10px;overflow-wrap:anywhere;text-align:left;vertical-align:top}th{background:#eaf3f7;
    color:#23516b}tbody tr:nth-child(even){background:#f8fbfd}.note{padding:16px 20px;
    background:#fff7e7;border-left:4px solid #e5ad43;border-radius:5px;margin-top:26px}
    pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f4f7fa;padding:16px;
    border-radius:8px;font-size:12px}.review{padding:16px 20px;border:1px solid var(--line);border-radius:8px}
    footer{color:var(--muted);font-size:12px;border-top:1px solid var(--line);margin-top:28px;padding-top:14px}
    @media(max-width:760px){main{margin:0;border-radius:0}header,.content{padding:22px 18px}
    h1{font-size:22px}.cards{grid-template-columns:repeat(2,minmax(0,1fr))}.summary{grid-template-columns:1fr}}
    @media print{@page{size:A4;margin:14mm}body{background:white;font-size:11px}main{margin:0;border:0;
    border-radius:0;max-width:none}header{background:white;color:#183047;padding:10px 0;border-top:3px solid #087f87}
    h1{font-size:20px}.eyebrow,.subtitle{color:#587086}.content{padding:12px 0}.card{padding:10px}
    .card strong{font-size:23px}thead{display:table-header-group}tr,.card,.note,.review{break-inside:avoid}
    h2{break-after:avoid}td,th{font-size:10px;padding:7px 5px}.table-wrap{overflow:visible}}
    """
    def section(title, headers, body):
        return "<h2>" + esc(title) + "</h2><div class='table-wrap'>" + table(headers, body) + "</div>"
    return (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1"><title>'
        + esc(APP_TITLE) + ' · 会话报告</title><style>' + css + '</style></head><body><main>'
        '<header><div class="eyebrow">会话记录 / 康复陪练与跌倒预警</div><h1>' + esc(APP_TITLE)
        + '</h1><p class="subtitle">训练与监护会话报告 · 待人工复核</p></header><div class="content">'
        + '<div class="cards">' + card_html + '</div><h2>会话概览</h2><div class="summary">' + paragraphs + '</div>'
        + section("动作子任务", ("动作", "侧别", "状态", "有效", "目标", "未完成", "子任务编号"), rows)
        + section("逐次动作记录", ("动作", "侧别", "序号", "结果", "原因", "应用时间轴/秒", "肘参考分"), detail_rows)
        + section("监护事件", ("事件编号", "状态", "候选/秒", "告警/秒", "确认/秒", "复位/秒", "备注"), event_rows)
        + '<div class="note">待人工复核。二维投影规则可能误报或漏报；康复期间不并行监护。'
        '坐站不检测椅面接触，肘参考分不是临床分数。无事件不代表未监护期间无异常。</div>'
        '<h2>人工复核</h2><div class="review"><p>复核人：____________　复核时间：____________</p>'
        '<p>备注：________________________________________________</p></div><h2>版本与追溯</h2><pre>'
        + esc(json.dumps(data["metadata"], ensure_ascii=False, indent=2))
        + '</pre><footer>完整参数、标定与原始事件证据见同目录 session.json。浏览器 Ctrl+P 可打印。</footer>'
        '</div></main></body></html>'
    )



def csv_text(headers, rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(headers)
    for row in rows:
        # 文本字段即使来自未来的用户备注，也不应成为Excel公式。
        writer.writerow(["'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v for v in row])
    return stream.getvalue()


class ReportWriter:
    def __init__(self, session_id, output_root=None):
        root = Path(output_root) if output_root else Path(__file__).resolve().parents[1] / "outputs" / "reports"
        # session_id由内部生成；拒绝路径片段，避免错误调用写到报告目录之外。
        if not session_id or any(c not in "0123456789_abcdef" for c in session_id):
            raise ValueError("不合法的任务编号")
        self.directory = root / session_id
        self.directory.mkdir(parents=True, exist_ok=True)

    def checkpoint(self, data):
        atomic_text(self.directory / "session.json", json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))

    def export(self, data):
        self.checkpoint(data)
        atomic_text(self.directory / "report.txt", render_text(data))
        atomic_text(self.directory / "report.html", render_html(data))
        repetitions = []
        for task in data["tasks"]:
            for record in task["records"]:
                score = record.get("score")
                repetitions.append((task["session_id"], task["exercise"], task.get("side", ""),
                                    record["valid"], record["started_seconds"], record["ended_seconds"],
                                    record["reason"], score["total"] if score else ""))
        atomic_text(self.directory / "repetitions.csv", csv_text(("task_id", "exercise", "side", "valid", "start_seconds", "end_seconds", "reason", "elbow_reference_score"), repetitions), "utf-8-sig")
        events = [(e["event_id"], e["source"], e["status"], e["started_seconds"], e["alarm_seconds"],
                   e["acknowledged_seconds"], e["reset_seconds"], e.get("resolution", e.get("uncertain_reason", e.get("reason", "")))) for e in data["safety"]["events"]]
        atomic_text(self.directory / "safety_events.csv", csv_text(("event_id", "source", "status", "candidate_seconds", "alarm_seconds", "ack_seconds", "reset_seconds", "note"), events), "utf-8-sig")
        return self.directory / "report.html"
