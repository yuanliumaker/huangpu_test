# Terminal-Bench 智能体评测系统

一个完整的「智能体 + 评测框架 + 前端可视化 + 综合报告 + 迭代优化」闭环，面向
[Terminal-Bench 2.1](https://github.com/harbor-framework/terminal-bench-2-1)
基准，用 **Python** 实现智能体，忠实复刻其「指令 → 轨迹 → 校验 → 0/1 奖励」的
评测语义。

## 目录结构

```
agent/            智能体核心（Python）
  agent.py        ReAct 循环：思考 → 执行命令 → 观察 → 迭代
  llm.py          Anthropic-Messages 兼容 LLM 客户端（无 SDK 依赖）
  protocol.py     提示词构建 + JSON 响应解析
  scripted.py     确定性（oracle）基线智能体，离线演示用
  trace.py        轨迹 JSONL 序列化
backend/          可插拔命令执行后端
  local.py        Git Bash 本地后端（默认，无需 Docker）
  docker.py       Docker 后端（跑官方 89 任务真实容器）
  harbor.py       harbor CLI 适配器（官方评测引擎）
harness/          评测 harness（复刻 Harbor 评测语义）
  tasks.py        LocalTask 定义
  runner.py       单任务运行：setup → agent → verify → 结果
  results.py      结果汇总 / 分类 / 统计
  local_tasks/    3 个忠实复刻的本地任务
server/           FastAPI 后端（给前端提供运行/轨迹/报告 API）
report/           综合报告生成器（HTML + Markdown）
frontend/         React + Vite 前端（评测台）
scripts/          命令行入口
runs/             运行产物（轨迹 + 结果，gitignore）
```

## 快速开始

```bash
# 1. 安装 Python 依赖（httpx / fastapi / uvicorn）
pip install -r requirements.txt

# 2. 环境变量（Anthropic 兼容网关，通常已配置）
#    ANTHROPIC_BASE_URL  例 http://one-api.wattman.cn:805
#    ANTHROPIC_AUTH_TOKEN
#    ANTHROPIC_DEFAULT_HAIKU_MODEL  例 deepseek-v4-pro

# 3. 运行评测（LLM 智能体，默认全部任务）
python scripts/run_eval.py --mode llm

# 4. 离线基线（确定性 oracle，验证评测管线）
python scripts/run_eval.py --mode scripted

# 5. 生成综合报告
python scripts/generate_report.py      # report/output/report.html + .md

# 6. 启动评测台（API + 前端）
python scripts/serve.py --port 8000
#    浏览器打开 http://127.0.0.1:8000
```

## 智能体设计

`ReActAgent` 是一个 Python ReAct 循环：

1. 接收任务指令（`instruction.md`）与工作目录；
2. 调用 LLM（Anthropic 兼容网关），用 JSON 协议驱动：

   ```json
   {"thought": "...", "action": "run",    "command": "ls -la"}
   {"thought": "...", "action": "finish", "summary": "..."}
   ```

3. 通过终端后端执行命令、观察输出，写入轨迹；
4. 迭代直至 `finish`、达到步数上限或超时；
5. 由 harness 的校验器给出 0/1 奖励。

每一步都输出结构化事件（`run_start / step_start / thought / action /
observation / verification / run_end`），既落盘为 `trace.jsonl`，也供前端
实时渲染。

`ScriptedAgent` 是不调 LLM 的确定性基线，重放任务的参考解命令，用于离线验证
评测管线、演示前端/报告，并作为报告中的「参考解基线」。

## 本地复刻的任务

官方 89 任务在 Docker 容器内运行；本系统在**无 Docker** 环境下忠实复刻了其中
3 个纯命令类任务（资源文件直接取自克隆的 terminal-bench 仓库，校验逻辑与官方
`tests/test_outputs.py` 完全一致）：

| 本地任务 | 官方任务 | 考察维度 |
|---|---|---|
| `fix-git` | terminal-bench/fix-git | Git reflog 恢复丢失提交 |
| `sqlite-truncate` | terminal-bench/sqlite-db-truncate | 二进制数据恢复 |
| `regex-log` | terminal-bench/regex-log | 复杂正则构造 |

接入 Docker 后（`backend/docker.py` 已备好），同一智能体可直接切到官方 89 任务
真实容器运行。

## 接入 Docker 跑真实容器任务

真实任务在 Docker 容器内运行，`harness/docker_runner.py` 复刻了 Harbor 的执行流：
拉取/构建镜像 → 启动容器 → 智能体 `docker exec` 交互 → 跑 `tests/test.sh` 校验 →
读取 `/logs/verifier/reward.txt` 得 0/1 奖励。

```bash
# 0. 先诊断 Docker 就绪状态
python scripts/docker_check.py

# 1. 列出 89 个真实任务
python scripts/run_eval.py --backend docker --list-tasks

# 2. 跑单个/多个真实任务（默认拉取预构建镜像，失败自动回退为本地构建）
python scripts/run_eval.py --backend docker --tasks fix-git sqlite-db-truncate

# 3. 强制从任务的 Dockerfile 构建镜像
python scripts/run_eval.py --backend docker --tasks fix-git --build
```

Docker 前提（`docker_check.py` 会逐项检查）：
- 安装 Docker Desktop 并等待「Engine running」；
- 若 `docker cp` 访问 `F:\` 失败，在 Docker Desktop → Settings → Resources →
  File Sharing 添加 `F:\`；
- 镜像拉取/构建和校验脚本需要联网（校验脚本首次会 `apt-get` + 安装 uv/pytest）。

## 前端评测台

React + Vite 单页应用，功能：

- 顶部**统计面板**（任务数 / 通过 / 失败 / 异常 / 准确率）；
- 左侧**任务卡片**（指令预览 + 「运行 LLM 智能体」/「运行基线」按钮）；
- 右侧**运行轨迹**（逐步展示思考、命令、输出、退出码、校验结果，实时轮询）；
- 底部**历史运行**表格；
- 「生成综合报告」按钮。

开发模式：`cd frontend && npm run dev`（已配置 `/api` 代理到 8000 端口）。
生产模式：`npm run build` 后由 FastAPI 直接托管 `frontend/dist`。

## 综合报告

`report/generate.py` 从运行结果生成自包含 HTML + Markdown 报告，包含：

1. 总体结论（准确率、通过/失败/异常计数）；
2. 分类维度评价（按 category 的通过率）；
3. 逐任务明细（步数、耗时、tokens、校验信息）；
4. 失败分析（错误分类 + 失败轨迹摘录）；
5. 优化建议（基于步数/超时预算、智能体异常、解析失败等规则的自动建议）。

## 迭代优化闭环

优化基于报告反馈，典型手段（已在 `run_eval.py` 暴露为参数）：

- 步数/超时预算不足 → `--max-steps`、`--command-timeout`；
- 提示词/解析问题 → 调 `agent/protocol.py` 的 `SYSTEM_PROMPT` 与 `parse_response`；
- 换更强模型 → `--model kimi-k2.6`（或 MiniMax-M2.7 等网关内模型）；
- 扩展到更多任务 → 在 `harness/local_tasks/` 新增模块，加入 `load_tasks()`。

## 约束与说明

- **Docker 未安装**（当前环境）：官方 89 任务需容器，本地沙箱复刻子集可用；
  Docker 接入代码已就绪（`--backend docker`），装好 Docker 即可跑真实任务。
  社区排行榜提交当前关闭。
- **LLM 网关**：默认走 `ANTHROPIC_BASE_URL` 指向的 Anthropic 兼容网关，模型可配。
- 运行产物在 `runs/`（已 gitignore），报告在 `report/output/`。
