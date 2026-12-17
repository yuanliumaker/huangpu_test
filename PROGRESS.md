# 项目进展与交接文档

> 最后更新：2026-12-17
> 本文档用于记录当前进度、已做决策、遗留问题与后续步骤，便于随时恢复工作。
> 项目需求见根目录 `CLAUDE.md`；使用说明见 `README.md`。

---

## 1. 项目目标（来自 CLAUDE.md）

1. 用 **Python** 写一个智能体（agent）
2. 通过 **terminal-bench-2-1** 框架对智能体进行评价
3. 做一个**前端**展示智能体运行各个环节
4. 评价后生成**综合测试报告**（含成功/失败分析、各维度评价）
5. 根据反馈**逐步优化**智能体，达到评价标准

---

## 2. 总体状态：核心闭环已完成 ✅

| 需求 | 状态 |
|---|---|
| Python 智能体 | ✅ 完成并验证 |
| terminal-bench 评测 | ✅ 本地沙箱忠实复刻（3 任务 100% 通过） |
| 前端可视化 | ✅ React+Vite 完成、已构建、已验证 |
| 综合报告 | ✅ HTML+Markdown 生成器完成 |
| 迭代优化 | ✅ 完成一轮（发现并修复 4 个问题） |
| Docker 真实容器 | ⚠️ 代码完成，Docker 未安装（用户选择暂不装） |

---

## 3. 目录结构（F:\project）

```
agent/            智能体核心
  agent.py        ReAct 循环：思考→执行命令→观察→迭代
  llm.py          Anthropic 兼容 LLM 客户端（httpx，无 SDK 依赖）
  protocol.py     提示词 + JSON 响应解析
  scripted.py     确定性 oracle 基线（离线演示用）
  trace.py        轨迹 JSONL 序列化
backend/          可插拔命令执行后端
  local.py        Git Bash 本地后端（默认）
  docker.py       Docker 后端（已写好）
  harbor.py       harbor CLI 适配器（占位）
  base.py / factory.py / __init__.py
harness/          评测 harness
  tasks.py        LocalTask 定义
  runner.py       单任务运行（setup→agent→verify→结果）
  results.py      结果汇总/分类/统计
  docker_tasks.py 真实 89 任务的加载器（已写好）
  docker_runner.py 真实容器任务运行器（已写好）
  local_tasks/    3 个本地复刻任务（fix_git / sqlite_truncate / regex_log）
server/           FastAPI 后端（app.py 含全部 API + 静态托管）
report/           报告生成器（generate.py → HTML/Markdown）
frontend/         React+Vite 前端（已构建到 dist/）
scripts/          run_eval.py / serve.py / generate_report.py /
                  healthcheck_llm.py / docker_check.py
runs/             运行产物（result.json + trace.jsonl + sandbox/，gitignore）
report/output/    生成的报告（report.html / report.md）
terminal-bench-2-1-main/  官方基准仓库（从 GitHub 下载解压）
```

---

## 4. 当前评测结果（真实 LLM 运行，非模拟）

**3 个本地复刻任务全部通过，4/4 试次，准确率 100%。**

| 任务 | 结果 | 步数 | 耗时 | tokens | 备注 |
|---|---|---|---|---|---|
| fix-git（git reflog 恢复） | ✅ | 7 | 27s | 5.6k | 官方 terminal-bench/fix-git |
| sqlite-truncate（二进制恢复） | ✅ | 23→6 | 479s→160s | 64k→28k | 优化前后对比 |
| regex-log（复杂正则） | ✅ | 8 | 331s | 37k | 官方 medium 难度 |

报告已生成：`report/output/report.html` 与 `report.md`。

---

## 5. 已发现并修复的问题（优化日志）

| # | 问题 | 影响 | 修复 |
|---|---|---|---|
| 1 | Git for Windows `core.autocrlf=true` 默认把 LF→CRLF | fix-git 校验哈希不匹配 | 任务仓库内 `git config core.autocrlf false` |
| 2 | 哈希常量少一个字符（`524e767` 写成 `524767`） | fix-git 校验失败 | 修正常量 |
| 3 | Git Bash 里 `python3` 不可用（只有 `python`） | sqlite 任务浪费约 8 步探测解释器 | `backend/local.py` 加 `python3` shim |
| 4 | 思考型模型 `max_tokens=4096` 不够 | regex-log 空响应卡死 | `max_tokens` 提到 8192 |

**优化效果**：sqlite 任务从 23 步/479s → 6 步/160s（3.8× 提速）；regex-log 从卡死 → 通过。

---

## 6. 关键技术决策记录

1. **评测后端**：Docker 未安装 → 用本地沙箱（Git Bash）忠实复刻 terminal-bench 的「指令→轨迹→校验→0/1 奖励」语义，而非硬造无关任务。
2. **智能体 LLM**：走 Anthropic 兼容网关（`ANTHROPIC_BASE_URL`），默认模型 `deepseek-v4-pro`（思考型）。用**纯 HTTP + httpx** 直接调 Messages API，避免 SDK 对网关的兼容性问题。
3. **命令协议**：用 JSON 协议（`{"action":"run","command":...}` / `{"action":"finish"}`）驱动，不依赖原生 tool-calling（对任意模型都稳健）。
4. **前端**：React + Vite，由 FastAPI 同源托管 `frontend/dist`，无需额外静态服务器。
5. **运行产物**：`runs/<run_id>/{result.json, trace.jsonl, sandbox/}`，事件类型 run_start/step_start/thought/action/observation/verification/run_end。

---

## 7. 环境硬约束（务必记住）

- **LLM 网关**：`http://one-api.wattman.cn:805`，`x-api-key` 用 `ANTHROPIC_AUTH_TOKEN`，路径 `/v1/messages`。
  模型映射：`HAIKU=deepseek-v4-pro`（默认，思考型需 max_tokens≥8192）、`SONNET=kimi-k2.6`、`OPUS=MiniMax-M2.7`；另有 `QWEN_API_KEY`。
- **Docker 未安装**（见第 9 节）。
- **Git Bash** 路径 `E:\Git\Git\bin\bash.exe`；`python`(3.12) 可用、`python3` 不可用（已加 shim）。
- 本机是 **HP Victus 物理笔记本**，BIOS 虚拟化已开启，但 WSL/虚拟机平台/Hyper-V 功能均 Disabled。
- `F:\project` **不是 git 仓库**。

---

## 8. 快速运行命令（从 F:\project）

```bash
pip install -r requirements.txt        # httpx/fastapi/uvicorn

python scripts/run_eval.py             # 本地 LLM 评测（默认 3 任务）
python scripts/run_eval.py --mode scripted   # 离线 oracle 基线
python scripts/run_eval.py --tasks fix-git --model kimi-k2.6 --max-steps 20  # 单任务
python scripts/generate_report.py      # 生成报告 → report/output/
python scripts/serve.py --port 8000    # 启动评测台 → http://127.0.0.1:8000

cd frontend && npm run build           # 改前端 JSX 后需重新构建
```

---

## 9. Docker 真实容器任务：代码已完成，待装 Docker

### 已完成（代码层面，已验证可加载 89 任务）

- `harness/docker_tasks.py`：解析 89 个真实任务的 task.toml/Dockerfile/instruction/tests（已验证解析正确）。
- `harness/docker_runner.py`：复刻 Harbor 流程（拉/构建镜像→起容器→`docker exec` 智能体→跑 test.sh→读 reward.txt→清理容器）。
- `scripts/run_eval.py --backend docker`：已接线。
- `scripts/docker_check.py`：就绪诊断。

### 待办（需要系统层操作，用户已选择「暂不装」）

当前系统状态：
- `docker` CLI 未安装；WSL / VirtualMachinePlatform / Hyper-V 功能均 Disabled；
- 但 BIOS 虚拟化已开启、有管理员权限、有 winget。

**将来要跑真实任务时的步骤**：
1. 启用 WSL + 虚拟机平台（管理员 PowerShell，需**重启**）：
   ```powershell
   dism /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart
   dism /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart
   ```
   重启后 `wsl --update && wsl --set-default-version 2`。
2. 安装 Docker Desktop：`winget install Docker.DockerDesktop`（或官网下载），
   打开后等 Engine running。
3. 诊断：`python scripts/docker_check.py`
4. 跑真实任务：`python scripts/run_eval.py --backend docker --tasks fix-git sqlite-db-truncate regex-log`
   （首次会拉取镜像 `alexgshaw/*:...`，校验脚本会 `apt-get`+装 uv/pytest，需联网）。

### Docker 代码未验证的部分（⚠️ 诚实说明）

`docker_runner.py` 只做了语法/导入/加载器验证，**未在真实 Docker 上跑过**，
可能在以下点需要联调：`docker cp` Windows 路径、镜像构建时联网、容器内权限、
`/logs/verifier` 挂载。首次跑失败时重点排查这几处。

---

## 10. 后续可继续的方向

1. **接入 Docker**（见第 9 节）——装好后跑官方 89 任务，真实对标 terminal-bench。
2. **扩充本地复刻任务**：在 `harness/local_tasks/` 增加更多纯命令类任务
   （候选：`git-multibranch`、`filter-js-from-html`、`log-summary-date-ranges` 等），
   加入 `load_tasks()` 即可。
3. **进一步优化智能体**：
   - 用更强模型（`--model kimi-k2.6` / `MiniMax-M2.7`）对比；
   - 优化 `agent/protocol.py` 的提示词（减少不可解析响应）；
   - 给 ReAct 增加「自检后再 finish」机制，降低校验失败率。
4. **前端增强**：实时轨迹已支持轮询，可加 WebSocket、报告内嵌展示、任务耗时图表。
5. **多试次统计**：终端基准通常每任务 ≥5 试次算 pass@k，可加 `--trials N` 参数。

---

## 11. 已知小瑕疵（非阻塞）

- LLM 智能体偶发「unparseable response」/「empty response」，靠 nudge 自恢复，
  可进一步优化 `parse_response` 容错。
- 报告统计口径：`n_tasks`=去重任务数、`total_trials`=总试次数（终端基准惯例）。
- `sqlite-truncate`（本地）与真实任务名 `sqlite-db-truncate` 命名不一致，注意区分。
