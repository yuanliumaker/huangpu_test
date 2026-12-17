# Terminal-Bench 智能体评测系统

一个完整的「智能体 + 评测框架 + 前端可视化 + 综合报告 + 迭代优化」闭环，面向
[Terminal-Bench 2.1](https://github.com/harbor-framework/terminal-bench-2-1)
基准，用 **Python** 实现智能体，忠实复刻其「指令 → 轨迹 → 校验 → 0/1 奖励」的
评测语义。

当前环境（Linux，Ubuntu 24.04）已安装 Docker，可直接在**官方 89 个任务的真实容器**
上运行智能体并生成评测报告。

## 目录结构

```
agent/            智能体核心（Python）
  agent.py        ReAct 循环：思考 → 执行命令 → 观察 → 迭代
  llm.py          Anthropic-Messages 兼容 LLM 客户端（httpx，无 SDK 依赖）
  protocol.py     提示词构建 + JSON 响应解析
  scripted.py     确定性（oracle）基线智能体，离线验证管线用
  trace.py        轨迹 JSONL 序列化
backend/          可插拔命令执行后端
  local.py        本地 bash 后端（跨平台：Linux/macOS bash + Windows Git Bash）
  docker.py       Docker 后端（跑官方 89 任务真实容器）
  harbor.py       harbor CLI 适配器（官方评测引擎）
harness/          评测 harness（复刻 Harbor 评测语义）
  tasks.py        LocalTask 定义
  runner.py       单任务运行：setup → agent → verify → 结果
  results.py      结果汇总 / 分类 / 统计
  docker_tasks.py 89 个真实任务的加载器（task.toml/Dockerfile/instruction/tests）
  docker_runner.py 真实容器任务运行器（拉镜像→起容器→智能体→校验→奖励→清理）
  local_tasks/    3 个本地复刻任务（离线验证管线用）
server/           FastAPI 后端（给前端提供运行/轨迹/报告 API）
report/           综合报告生成器（HTML + Markdown）
frontend/         React + Vite 前端（评测台）
scripts/          命令行入口
runs/             本地任务运行产物（gitignore）
runs_full89/      89 个真实任务运行产物（gitignore）
```

## 一键迁移到新 Linux 机器

项目根目录的 `migrate.sh` 会在新机器上自动完成：基础工具检查 → 虚拟环境 + Python
依赖 → 前端构建 → LLM/Docker 自检 →（可选）跑评测 + 生成报告。

```bash
./migrate.sh            # 搭建环境 + 自检（不跑评测）
./migrate.sh --run      # 搭建 + 跑 80 个非 GPU 任务 + 生成报告
./migrate.sh --run-all  # 搭建 + 跑全部 89 任务 + 生成报告
```

跑 LLM 评测前需先 export 网关环境变量（`ANTHROPIC_BASE_URL` /
`ANTHROPIC_AUTH_TOKEN` / `ANTHROPIC_DEFAULT_HAIKU_MODEL`），脚本会自动检查并提示
缺失项，不硬编码密钥。前置：`git clone` 本仓库后机器上有 python3 / docker / node，
89 任务的 `terminal-bench-2-1-main/` 已随仓库一起提交。

## 快速开始（Linux）

```bash
# 0. 创建虚拟环境并安装依赖（本机系统无 pip，用 uv；也可用 python3 -m venv）
uv venv .venv
uv pip install -r requirements.txt        # httpx / fastapi / uvicorn / pydantic

# 1. 环境变量（Anthropic 兼容网关，通常已在 shell 配置）
#    ANTHROPIC_BASE_URL          例 http://one-api.wattman.cn:805
#    ANTHROPIC_AUTH_TOKEN
#    ANTHROPIC_DEFAULT_HAIKU_MODEL  例 deepseek-v4-pro

# 2. 离线基线（确定性 oracle，快速验证评测管线，不调 LLM）
.venv/bin/python scripts/run_eval.py --mode scripted

# 3. 跑官方 89 个真实任务（LLM 智能体，Docker 容器内运行）
.venv/bin/python scripts/run_eval.py --backend docker --runs-dir runs_full89

# 4. 生成综合报告（读取指定 runs 目录）
.venv/bin/python scripts/generate_report.py --runs-dir runs_full89
#    产物：report/output/report.html 与 report.md

# 5. 启动评测台（API + 前端）
.venv/bin/python scripts/serve.py --port 8000
#    浏览器打开 http://127.0.0.1:8000
```

> 注意：本机只有 `python3`，无 `python`。统一用 `.venv/bin/python`（或先
> `source .venv/bin/activate` 后用 `python`）即可，避免歧义。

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
评测管线、演示前端/报告。

## 官方 89 任务（Docker 真实容器）

真实任务在各自 Docker 容器内运行，`harness/docker_runner.py` 复刻了 Harbor 的
执行流：拉取/构建镜像 → 启动容器 → 拷贝校验脚本与参考解 → 智能体 `docker exec`
交互 → 跑 `tests/test.sh` 校验 → 读取 `/logs/verifier/reward.txt` 得 0/1 奖励。

```bash
# 列出 89 个真实任务
.venv/bin/python scripts/run_eval.py --backend docker --list-tasks

# 跑单个任务（LLM 智能体）
.venv/bin/python scripts/run_eval.py --backend docker --tasks fix-git

# 跑全部 89 个任务，结果写入独立目录（避免与本地任务混在一起）
.venv/bin/python scripts/run_eval.py --backend docker --runs-dir runs_full89

# 只跑非 GPU 任务（跳过 9 个模型训练/推理类任务，CPU 笔记本推荐）
.venv/bin/python scripts/run_eval.py --backend docker --runs-dir runs_full89 --skip-gpu

# 跑单个任务的离线基线（验证 Docker 管线，不调 LLM）
.venv/bin/python scripts/run_eval.py --backend docker --tasks fix-git --mode scripted
```

> 说明：terminal-bench 2.1 的 89 个任务在 `task.toml` 里都标记 `gpus = 0`
> （官方对 GPU 相关任务打包的是 CPU 版 PyTorch wheel），但其中 9 个
> 「模型训练/推理」类任务在纯 CPU 笔记本上极慢或需要 GPU 才现实。`--skip-gpu`
> 会跳过这 9 个任务（见 `harness/docker_tasks.py` 的 `GPU_TASKS`），
> 也可用 `TB_SKIP_TASKS="a,b,c"` 环境变量自定义跳过清单。

### 镜像拉取（Docker Hub 不可直连时）

本机 Docker Hub（`registry-1.docker.io`）直连超时，但代理镜像源可用。运行器会
**自动按顺序尝试镜像源**（`docker.1ms.run` → `hub.rat.dev` → `docker.xuanyuan.me`
→ `docker.m.daocloud.io`）拉取并重新打标签为官方镜像名。可用环境变量覆盖：

```bash
export TB_DOCKER_MIRRORS="docker.1ms.run,hub.rat.dev"   # 逗号分隔，优先级从高到低
```

> 也可直接在 `/etc/docker/daemon.json` 配置 `registry-mirrors` 后重启 Docker，
> 这样 Docker Hub 直连即走镜像（需 root）。上面的自动镜像源方案无需 root。

### 磁盘与镜像清理

89 个镜像体积巨大（部分 GB 级），本机磁盘空间有限。运行器**默认在每个任务结束后
删除该任务镜像**（`docker rmi`）以回收空间；如需保留镜像加 `--keep-images`。

```bash
.venv/bin/python scripts/run_eval.py --backend docker --runs-dir runs_full89 --keep-images
```

## 本地复刻任务（离线验证管线）

无 Docker 时，也可在本地文件系统上跑 3 个忠实复刻的纯命令类任务（资源与校验逻辑
与官方 `tests/test_outputs.py` 一致）：

| 本地任务 | 官方任务 | 考察维度 |
|---|---|---|
| `fix-git` | terminal-bench/fix-git | Git reflog 恢复丢失提交 |
| `sqlite-truncate` | terminal-bench/sqlite-db-truncate | 二进制数据恢复 |
| `regex-log` | terminal-bench/regex-log | 复杂正则构造 |

```bash
.venv/bin/python scripts/run_eval.py --mode llm            # 本地任务 LLM 评测
.venv/bin/python scripts/run_eval.py --mode scripted        # 本地任务离线基线
```

## 前端评测台

React + Vite 单页应用，功能：

- 顶部**统计面板**（任务数 / 通过 / 失败 / 异常 / 准确率）；
- 左侧**任务卡片**（指令预览 + 「运行 LLM 智能体」/「运行基线」按钮）；
- 右侧**运行轨迹**（逐步展示思考、命令、输出、退出码、校验结果，实时轮询）；
- 底部**历史运行**表格；
- 「生成综合报告」按钮。

首次在 Linux 使用需先构建前端：

```bash
cd frontend
npm install
npm run build            # 产物 frontend/dist，由 FastAPI 直接托管
```

开发模式：`cd frontend && npm run dev`（已配置 `/api` 代理到 8000 端口）。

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
- 镜像拉取 → `TB_DOCKER_MIRRORS` 环境变量 / 系统 registry 镜像源。

## 约束与说明

- **Docker Hub 直连不可用**（本网络环境）：镜像经代理镜像源拉取，已内置在
  `harness/docker_runner.py`，可用 `TB_DOCKER_MIRRORS` 覆盖。校验脚本
  （`apt-get` / `uv` / `pytest`）需要容器内联网，本机可访问 PyPI、astral.sh、
  Debian 源，故可正常执行。
- **磁盘空间有限**：运行器默认每任务后清理镜像，详见上文「磁盘与镜像清理」。
- **LLM 网关**：默认走 `ANTHROPIC_BASE_URL` 指向的 Anthropic 兼容网关，模型可配。
- 运行产物在 `runs/`（本地任务）与 `runs_full89/`（官方任务，均 gitignore），
  报告在 `report/output/`。
