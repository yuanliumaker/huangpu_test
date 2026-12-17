# 项目进展与交接文档

> 最后更新：2026-12-17
> 本文档记录当前进度、已做决策、遗留问题与后续步骤，便于随时恢复工作。
> 项目需求见根目录 `CLAUDE.md`；使用说明见 `README.md`。

---

## 1. 项目目标（来自 CLAUDE.md）

1. 用 **Python** 写一个智能体（agent）
2. 通过 **terminal-bench-2-1** 框架对智能体进行评价
3. 做一个**前端**展示智能体运行各个环节
4. 评价后生成**综合测试报告**（含成功/失败分析、各维度评价）
5. 根据反馈**逐步优化**智能体，达到评价标准

---

## 2. 总体状态

| 需求 | 状态 |
|---|---|
| Python 智能体 | ✅ 完成并验证 |
| terminal-bench 评测 | 🔄 **官方 89 任务真实容器**正在全量运行（Linux + Docker） |
| 前端可视化 | ✅ React+Vite 完成（Linux 需重新 `npm install && npm run build`） |
| 综合报告 | ✅ HTML+Markdown 生成器完成（已修复 runs 目录透传与 Docker 文案） |
| Docker 真实容器 | ✅ 已打通（镜像源自动拉取 + 任务后自动清理镜像） |

---

## 3. 环境迁移：Windows → Linux

本任务之前在 Windows（Git Bash、无 Docker）上进行，现已迁移到 Linux
（Ubuntu 24.04，HP Victus 物理机）。关键变化：

| 项目 | Windows（旧） | Linux（当前） |
|---|---|---|
| 工作目录 | `F:\project` | `/home/wattman/lyy/project/huangpu_test` |
| 终端后端 | Git Bash（`E:\Git\Git\bin\bash.exe`） | 系统 `/usr/bin/bash` |
| Python | `python`（3.12，无 `python3`） | `python3`（3.12，无 `python`，无 pip） |
| 依赖安装 | `pip install` | `uv venv .venv && uv pip install -r requirements.txt` |
| Docker | ❌ 未安装 | ✅ 已安装，daemon 运行中（NVIDIA runtime） |
| Docker Hub | — | ❌ 直连超时 → 用代理镜像源（见第 5 节） |
| LLM 网关 | `one-api.wattman.cn:805` | 同左（已验证 `PONG`） |

已完成的迁移改动：

- `backend/local.py`：跨平台——Linux/macOS 优先用 PATH 上的 `bash`；并加
  **双向** `python`↔`python3` shim（Windows 补 `python3`，Linux 补 `python`），
  使智能体/参考解里的 `python`/`python3` 在两种系统都能解析。
- `harness/docker_runner.py`：镜像拉取改为**代理镜像源自动回退**（见第 5 节），
  并在每个任务结束后**自动删除该任务镜像**回收磁盘（`--keep-images` 可关闭）。
- `report/generate.py` + `scripts/generate_report.py`：报告生成支持**指定 runs 目录**
  （修复了失败轨迹读错目录的 bug），并改为后端自适应文案（Docker / 本地沙箱）。
- 依赖安装改用 `uv`（系统无 pip）；脚本统一用 `.venv/bin/python` 运行。

---

## 4. 目录结构（新增部分以 ★ 标注）

```
agent/  智能体核心（agent.py / llm.py / protocol.py / scripted.py / trace.py）
backend/  可插拔后端（local.py / docker.py / harbor.py / base.py / factory.py）
harness/  评测 harness（tasks.py / runner.py / results.py /
          docker_tasks.py / docker_runner.py / local_tasks/）
server/   FastAPI（app.py 含全部 API + 静态托管）
report/   报告生成器（generate.py → HTML/Markdown）
frontend/ React+Vite（已构建到 dist/）
scripts/  run_eval.py / serve.py / generate_report.py /
          healthcheck_llm.py / docker_check.py
.venv/    ★ 虚拟环境（gitignore）
runs/     本地任务运行产物（gitignore）
runs_full89/  ★ 89 个真实任务运行产物（gitignore）
report/output/  生成的报告（report.html / report.md）
terminal-bench-2-1-main/  官方基准仓库（89 个任务）
```

---

## 5. Docker 镜像源（重要，本环境专属）

本机 Docker Hub（`registry-1.docker.io`）直连超时（i/o timeout），但以下代理
镜像源可达，已内置到 `harness/docker_runner.py` 的自动回退逻辑：

```python
_DEFAULT_MIRRORS = ["docker.1ms.run", "hub.rat.dev", "docker.xuanyuan.me", "docker.m.daocloud.io"]
```

- 拉取顺序：先试镜像源（`<mirror>/<image>`）→ 成功后 `docker tag` 回官方名 →
  最后才试 Docker Hub 直连。
- 可用 `TB_DOCKER_MIRRORS="m1,m2"` 环境变量覆盖（逗号分隔，优先级从高到低）。
- 实测：`docker.1ms.run` 与 `hub.rat.dev` 可拉取 `alexgshaw/*` 镜像；DaoCloud
  （`docker.m.daocloud.io`）对 `library/*` 可用、对 `alexgshaw/*` 返回 403。
- 校验脚本（`test.sh`）运行时需容器内联网：本机可访问 PyPI、astral.sh、Debian 源，
  故 `apt-get` / `uv` / `pytest` 安装均正常。

---

## 6. 已验证的关键路径

- ✅ 本地后端脚本基线：`--mode scripted` 3/3 通过（fix-git / sqlite-truncate / regex-log）。
- ✅ LLM 网关：healthcheck 返回 `PONG`（`deepseek-v4-pro`）。
- ✅ Docker 单任务（fix-git）：`--backend docker --mode scripted` PASS，
  `--mode llm` PASS（6 步 / 68s / 9579 tokens / reward=1）。
- 🔄 89 任务全量：正在后台运行，结果写入 `runs_full89/`。

---

## 7. 89 任务运行（当前：跳过 GPU 任务跑 80 个）

```bash
# 只跑非 GPU 任务（跳过 9 个模型训练/推理类任务；后台已启动，日志 runs_full89.log）
#   --resume：跳过 runs 目录里已有 result.json 的任务，可断点续跑
.venv/bin/python -u scripts/run_eval.py --backend docker --mode llm --skip-gpu --resume --runs-dir runs_full89

# 跑全部 89 个（含 GPU/深度学习任务）
.venv/bin/python scripts/run_eval.py --backend docker --runs-dir runs_full89

# 运行完成后生成报告
.venv/bin/python scripts/generate_report.py --runs-dir runs_full89
# → report/output/report.html + report.md
```

说明：
- 每个任务一个独立容器，流程：拉镜像 → 起容器 → 拷校验/参考解 → 智能体
  `docker exec` 交互 → 跑 `tests/test.sh` → 读 `/logs/verifier/reward.txt` → 清理容器+镜像。
- 任务名按字母序执行；单个任务失败/异常不影响后续任务（循环内已捕获）。
- **GPU 任务**：虽然官方 89 个任务 `task.toml` 均标记 `gpus = 0`（GPU 相关任务打包
  CPU 版 PyTorch），但以下 9 个「模型训练/推理」类任务在纯 CPU 笔记本上极慢，
  默认用 `--skip-gpu` 跳过（清单在 `harness/docker_tasks.py` 的 `GPU_TASKS`，可用
  `TB_SKIP_TASKS` 覆盖）：
  `bn-fit-modify, caffe-cifar-10, gpt2-codegolf, hf-model-inference,
   mteb-leaderboard, mteb-retrieve, pytorch-model-recovery,
   torch-pipeline-parallelism, train-fasttext`
- 其余 80 个任务中部分需要大磁盘 / 长时间编译，笔记本环境预计仍有**失败或超时**，
  报告会如实给出通过/失败/异常与失败分析。

---

## 8. 已发现并修复的问题（优化日志）

| # | 问题 | 影响 | 修复 |
|---|---|---|---|
| 1 | Git for Windows `core.autocrlf=true` 默认 LF→CRLF | fix-git 校验哈希不匹配 | 任务仓库内 `git config core.autocrlf false`（本地复刻） |
| 2 | 哈希常量少一个字符 | fix-git 校验失败 | 修正常量 |
| 3 | Git Bash 无 `python3` | 智能体浪费步骤探测解释器 | `backend/local.py` 加 shim |
| 4 | 思考型模型 `max_tokens=4096` 不够 | regex-log 空响应卡死 | `max_tokens` 提到 8192 |
| 5 | Linux 无 `python` | 参考解/智能体 `python` 命令失败 | `backend/local.py` 双向 shim |
| 6 | Docker Hub 直连超时 | 89 任务无法拉镜像 | `docker_runner.py` 镜像源自动回退 |
| 7 | 报告生成读固定 `runs/` 目录 | 自定义 runs 目录下失败轨迹读不到 | `generate.py` 透传 `runs_dir` |
| 8 | 思考型模型 `max_tokens=8192` 被推理耗尽，正文截断为空 → 空响应反复重试 | 单任务烧 15.6 万输出 token 仍超时失败 | `llm.py` 默认 `max_tokens` 提到 16384（`ANTHROPIC_MAX_TOKENS` 可覆盖） |
| 9 | 空响应/无效响应无重试上限，无限烧 token | 20+ 无效轮次浪费预算 | `agent.py` 加 `max_consecutive_errors=5`，连续无效即提前终止 |
| 10 | 中断重启会重跑已完成任务 | 断点续跑浪费 56 分钟 | `run_eval.py` 加 `--resume`，跳过已有 result 的任务 |

---

## 9. 环境硬约束（务必记住）

- **LLM 网关**：`http://one-api.wattman.cn:805`，`x-api-key` 用 `ANTHROPIC_AUTH_TOKEN`，
  路径 `/v1/messages`。模型映射：`HAIKU=deepseek-v4-pro`（默认，思考型需 max_tokens≥8192）、
  `SONNET=kimi-k2.6`、`OPUS=MiniMax-M2.7`。
- **Docker Hub 不可直连**：镜像经代理镜像源拉取（第 5 节）。
- **磁盘空间有限**（`/` 仅 ~13G 可用）：运行器默认每任务后删镜像。
- **Python**：只有 `python3`、无 `python`、无系统 pip；用 `.venv/bin/python`。
- 系统级操作需 sudo（本会话无免密 sudo）：如配置 `/etc/docker/daemon.json` 的
  registry-mirrors、安装 `python3-venv`/`python3-pip` 等。

---

## 10. 后续可继续的方向

1. **等待 89 任务跑完 → 生成报告**（当前主线）。
2. **依据报告优化智能体**：失败/异常任务按分类（预算不足 / 智能体异常 / 校验失败）
   逐个优化 `protocol.py` 提示词、步数预算、命令转义等，再复跑。
3. **GPU/大磁盘任务**：笔记本无法完成的（模型推理、训练、长时间编译）可标注为
   环境受限，或接入云端沙箱（Harbor）运行。
4. **前端**：Linux 上重新 `npm install && npm run build`，启动 `serve.py` 展示轨迹。
5. **多试次统计**：终端基准通常每任务 ≥5 试次算 pass@k，可加 `--trials N` 参数。
