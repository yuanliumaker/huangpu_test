"""Generate a comprehensive evaluation report (HTML + Markdown).

Consumes the aggregate summary and per-run results and produces a self-contained
HTML report with per-dimension analysis: task success/failure, error
classification, category breakdown, per-run trajectories and rule-based
optimization recommendations.
"""
from __future__ import annotations

import html
from pathlib import Path

from agent.trace import load_trace
from harness import RUNS_DIR


def _esc(s) -> str:
    return html.escape(str(s))


def _classify(run: dict) -> str:
    if run["status"] == "passed":
        return "passed"
    err = (run.get("error") or "").lower()
    if "timeout" in err or "timed out" in err or "max_steps" in err:
        return "budget"
    if run["status"] == "error":
        return "agent_error"
    return "verifier_fail"


_CLASS_LABELS = {
    "passed": "通过",
    "budget": "步数/超时预算不足",
    "agent_error": "智能体异常",
    "verifier_fail": "校验失败（未达目标）",
}


def _backend_label(results: list[dict]) -> str:
    backends = {r.get("backend") for r in results}
    if backends == {"docker"}:
        return "Docker 真实容器（terminal-bench 2.1 官方任务）"
    if backends == {"local"}:
        return "本地沙箱后端"
    return "本地沙箱/Docker 混合后端"


def _recommendations(summary: dict, results: list[dict], runs_dir: Path = RUNS_DIR) -> list[str]:
    recs: list[str] = []
    cls = summary.get("classification", {})
    total = summary["total_trials"]
    if not total:
        return ["还没有运行记录——先在页面里点击“运行评测”或执行 `python scripts/run_eval.py`。"]

    acc = summary["accuracy"]
    if acc == 1.0:
        recs.append("所有任务全部通过，当前智能体已达到评价标准。")
    else:
        recs.append(f"当前准确率 {acc:.0%}（{summary['n_passed']}/{total}），优先修复失败任务。")

    if cls.get("budget", 0):
        recs.append(
            f"{cls['budget']} 个运行因步数/超时预算不足而失败——增加 --max-steps 或命令超时，"
            "并让智能体在接近预算时提前收敛。"
        )
    if cls.get("agent_error", 0):
        recs.append(
            f"{cls['agent_error']} 个运行智能体本身出错——检查 LLM 响应解析、命令转义与输出截断。"
        )
    if cls.get("verifier_fail", 0):
        recs.append(
            f"{cls['verifier_fail']} 个运行命令执行成功但校验未达标——强化智能体“完成后自检”的提示词。"
        )

    # Unparseable-response heuristic: count "unparseable" occurrences in traces.
    unparsed = 0
    for r in results:
        if not r["passed"]:
            events = load_trace(str(runs_dir / r["run_id"] / "trace.jsonl"))
            unparsed += sum(1 for e in events if "unparseable" in str(e.get("text", "")))
    if unparsed:
        recs.append(
            f"检测到 {unparsed} 次不可解析的模型响应——考虑收紧输出协议提示词或增强 JSON 解析容错。"
        )
    return recs


def _metric_card(label: str, value, tone: str) -> str:
    return (
        f'<div class="card"><div class="card-value {tone}">{_esc(value)}</div>'
        f'<div class="card-label">{_esc(label)}</div></div>'
    )


def _run_rows(results: list[dict]) -> str:
    rows = []
    for r in sorted(results, key=lambda x: (x["task"], x["run_id"])):
        status_cn = {"passed": "通过", "failed": "失败", "error": "异常"}.get(r["status"], r["status"])
        rows.append(
            "<tr>"
            f"<td>{_esc(r['task'])}</td>"
            f"<td>{_esc(r.get('category', ''))}</td>"
            f"<td>{_esc(r.get('difficulty', ''))}</td>"
            f"<td>{_esc(r.get('model', ''))}</td>"
            f'<td class="s-{r["status"]}">{status_cn}</td>'
            f"<td>{r['steps']}</td>"
            f"<td>{r['duration_sec']}s</td>"
            f"<td>{r.get('tokens', {}).get('total', 0)}</td>"
            f"<td>{_esc((r.get('verifier_message') or r.get('error') or '')[:120])}</td>"
            "</tr>"
        )
    return "\n".join(rows)


def _category_rows(summary: dict) -> str:
    rows = []
    for cat, info in sorted((summary.get("by_category") or {}).items()):
        acc = info["passed"] / info["total"] if info["total"] else 0
        rows.append(
            "<tr>"
            f"<td>{_esc(cat)}</td><td>{info['passed']}/{info['total']}</td>"
            f"<td>{acc:.0%}</td>"
            "</tr>"
        )
    return "\n".join(rows) or "<tr><td colspan=3>无数据</td></tr>"


def _failure_detail(results: list[dict], runs_dir: Path = RUNS_DIR) -> str:
    fails = [r for r in results if not r["passed"]]
    if not fails:
        return '<p class="muted">无失败任务。</p>'
    blocks = []
    for r in fails:
        events = load_trace(str(runs_dir / r["run_id"] / "trace.jsonl"))
        steps = [
            e for e in events
            if e.get("type") in ("thought", "action", "observation") and e.get("step")
        ]
        step_html = "<ul class='traj'>"
        for e in steps[-6:]:
            t = e["type"]
            txt = e.get("command") or e.get("text") or e.get("summary") or ""
            if t == "observation":
                txt = f"exit={e.get('exit_code')} " + (e.get("stdout") or e.get("stderr") or "")[:200]
            step_html += f"<li><b>{t}</b> {_esc(str(txt)[:220])}</li>"
        step_html += "</ul>"
        blocks.append(
            "<div class='fail'>"
            f"<h4>{_esc(r['task'])} · {_esc(_CLASS_LABELS.get(_classify(r), _classify(r)))}</h4>"
            f"<p>{_esc(r.get('verifier_message') or '')} {_esc(r.get('error') or '')}</p>"
            f"{step_html}</div>"
        )
    return "\n".join(blocks)


def generate_html_report(summary: dict, results: list[dict], runs_dir: Path = RUNS_DIR) -> str:
    acc = summary["accuracy"]
    acc_pct = f"{acc:.0%}"
    backend_label = _backend_label(results)
    recs = "".join(f"<li>{_esc(r)}</li>" for r in _recommendations(summary, results, runs_dir))
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Terminal-Bench 智能体评测报告</title>
<style>
:root {{ --bg:#0f1419; --panel:#1a212b; --border:#2a3441; --text:#e6edf3; --muted:#8b98a5;
  --green:#3fb950; --red:#f85149; --amber:#d29922; --blue:#58a6ff; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--text); font:14px/1.6 -apple-system,"Segoe UI",Roboto,"Microsoft YaHei",sans-serif; }}
.wrap {{ max-width:1080px; margin:0 auto; padding:32px 20px; }}
h1 {{ font-size:24px; margin:0 0 4px; }} h2 {{ font-size:18px; margin:32px 0 12px; border-bottom:1px solid var(--border); padding-bottom:6px; }}
.sub {{ color:var(--muted); margin-bottom:24px; }}
.cards {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; margin-bottom:8px; }}
.card {{ background:var(--panel); border:1px solid var(--border); border-radius:10px; padding:18px; }}
.card-value {{ font-size:28px; font-weight:700; }} .card-label {{ color:var(--muted); margin-top:4px; }}
.green {{ color:var(--green); }} .red {{ color:var(--red); }} .amber {{ color:var(--amber); }} .blue {{ color:var(--blue); }}
table {{ width:100%; border-collapse:collapse; background:var(--panel); border:1px solid var(--border); border-radius:10px; overflow:hidden; }}
th,td {{ padding:9px 12px; text-align:left; border-bottom:1px solid var(--border); font-size:13px; }}
th {{ background:#202a36; color:var(--muted); font-weight:600; }}
.s-passed {{ color:var(--green); font-weight:600; }} .s-failed {{ color:var(--red); font-weight:600; }} .s-error {{ color:var(--amber); font-weight:600; }}
.fail {{ background:var(--panel); border:1px solid var(--border); border-left:3px solid var(--red); border-radius:8px; padding:14px; margin:12px 0; }}
.fail h4 {{ margin:0 0 6px; }}
.traj {{ margin:8px 0 0; padding-left:20px; color:var(--muted); font-size:12px; }} .traj li {{ margin:4px 0; }}
ul.recs {{ line-height:1.9; }} .muted {{ color:var(--muted); }}
code {{ background:#202a36; padding:2px 6px; border-radius:4px; font-size:12px; }}
</style>
</head>
<body>
<div class="wrap">
<h1>Terminal-Bench 智能体评测报告</h1>
<div class="sub">生成时间 {summary['generated_at']} · {backend_label} · terminal-bench 2.1「指令→轨迹→校验→0/1 奖励」评测语义</div>

<div class="cards">
{_metric_card("任务", summary['n_tasks'], "")}
{_metric_card("试次", summary['total_trials'], "")}
{_metric_card("通过", summary['n_passed'], "green")}
{_metric_card("失败", summary['n_failed'], "red")}
{_metric_card("异常", summary['n_error'], "amber")}
{_metric_card("准确率", acc_pct, "blue")}
{_metric_card("总 tokens", summary['totals']['tokens']['total'], "")}
{_metric_card("总耗时", f"{summary['totals']['duration_sec']}s", "")}
</div>

<h2>一、总体结论</h2>
<p>在 <b>{summary['n_tasks']}</b> 个任务上共运行 <b>{summary['total_trials']}</b> 个试次，智能体通过 <b>{summary['n_passed']}</b> 个、失败 <b>{summary['n_failed']}</b> 个、异常 <b>{summary['n_error']}</b> 个，试次准确率 <b>{acc_pct}</b>。</p>

<h2>二、分类维度评价</h2>
<table><tr><th>类别</th><th>通过/总数</th><th>准确率</th></tr>{_category_rows(summary)}</table>

<h2>三、逐任务明细</h2>
<table><tr><th>任务</th><th>类别</th><th>难度</th><th>模型</th><th>结果</th><th>步数</th><th>耗时</th><th>tokens</th><th>校验/错误信息</th></tr>{_run_rows(results)}</table>

<h2>四、失败分析</h2>
{_failure_detail(results, runs_dir)}

<h2>五、优化建议</h2>
<ul class="recs">{recs}</ul>

<h2>六、说明</h2>
<p class="muted">本报告基于 {backend_label} 的评测结果。每个任务独立运行：指令 → 智能体轨迹 → 官方校验脚本 → 0/1 奖励。Docker 任务经 registry 镜像源拉取镜像（Docker Hub 直连不可用时可配置镜像加速）。</p>
</div>
</body>
</html>"""


def generate_markdown_report(summary: dict, results: list[dict], runs_dir: Path = RUNS_DIR) -> str:
    lines = [
        "# Terminal-Bench 智能体评测报告",
        "",
        f"- 生成时间：{summary['generated_at']}",
        f"- 任务：{summary['n_tasks']}　试次：{summary['total_trials']}　通过：{summary['n_passed']}　失败：{summary['n_failed']}　异常：{summary['n_error']}",
        f"- 准确率：{summary['accuracy']:.0%}",
        f"- 总 tokens：{summary['totals']['tokens']['total']}　总耗时：{summary['totals']['duration_sec']}s",
        "",
        "## 逐任务明细",
        "",
        "| 任务 | 结果 | 步数 | 耗时 | tokens | 校验/错误 |",
        "|---|---|---|---|---|---|",
    ]
    for r in sorted(results, key=lambda x: (x["task"], x["run_id"])):
        st = {"passed": "✅ 通过", "failed": "❌ 失败", "error": "⚠️ 异常"}.get(r["status"], r["status"])
        msg = (r.get("verifier_message") or r.get("error") or "")[:100]
        lines.append(
            f"| {r['task']} | {st} | {r['steps']} | {r['duration_sec']}s | "
            f"{r.get('tokens', {}).get('total', 0)} | {msg} |"
        )
    lines += ["", "## 优化建议", ""]
    for rec in _recommendations(summary, results, runs_dir):
        lines.append(f"- {rec}")
    lines.append("")
    return "\n".join(lines)
