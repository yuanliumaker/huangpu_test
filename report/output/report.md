# Terminal-Bench 智能体评测报告

- 生成时间：2026-12-18T12:20:04
- 任务：79　试次：79　通过：71　失败：3　异常：5
- 准确率：90%
- 总 tokens：27156972　总耗时：55590.57s

## 逐任务明细

| 任务 | 结果 | 步数 | 耗时 | tokens | 校验/错误 |
|---|---|---|---|---|---|
| adaptive-rejection-sampler | ✅ 通过 | 60 | 3575.1s | 284386 | verifier passed (reward=1) |
| break-filter-js-from-html | ✅ 通过 | 16 | 692.76s | 45569 | verifier passed (reward=1) |
| build-cython-ext | ✅ 通过 | 30 | 345.45s | 61535 | verifier passed (reward=1) |
| build-pmars | ✅ 通过 | 16 | 202.57s | 34997 | verifier passed (reward=1) |
| build-pov-ray | ✅ 通过 | 29 | 1076.17s | 52779 | verifier passed (reward=1) |
| cancel-async-tasks | ✅ 通过 | 9 | 311.57s | 26161 | verifier passed (reward=1) |
| chess-best-move | ✅ 通过 | 31 | 1065.46s | 141538 | verifier passed (reward=1) |
| circuit-fibsqrt | ✅ 通过 | 65 | 2023.04s | 1021236 | verifier passed (reward=1) |
| cobol-modernization | ✅ 通过 | 46 | 1838.41s | 205554 | verifier passed (reward=1) |
| code-from-image | ✅ 通过 | 12 | 157.45s | 17056 | verifier passed (reward=1) |
| compile-compcert | ✅ 通过 | 23 | 409.85s | 35841 | verifier passed (reward=1) |
| configure-git-webserver | ✅ 通过 | 10 | 396.91s | 22671 | verifier passed (reward=1) |
| constraints-scheduling | ✅ 通过 | 2 | 147.89s | 18507 | verifier passed (reward=1) |
| count-dataset-tokens | ✅ 通过 | 18 | 518.63s | 21551 | verifier passed (reward=1) |
| crack-7z-hash | ✅ 通过 | 15 | 79.25s | 14537 | verifier passed (reward=1) |
| custom-memory-heap-crash | ✅ 通过 | 34 | 555.43s | 104586 | verifier passed (reward=1) |
| db-wal-recovery | ✅ 通过 | 5 | 53.2s | 8159 | verifier passed (reward=1) |
| distribution-search | ✅ 通过 | 5 | 330.99s | 37567 | verifier passed (reward=1) |
| dna-insert | ✅ 通过 | 15 | 302.85s | 34320 | verifier passed (reward=1) |
| extract-elf | ✅ 通过 | 26 | 856.47s | 94137 | verifier passed (reward=1) |
| extract-moves-from-video | ⚠️ 异常 | 100 | 2496.9s | 4088520 | verifier failed (reward=0): Downloading pygments (1.2MiB) |  Downloaded pygments | Installed 6 packa |
| feal-differential-cryptanalysis | ✅ 通过 | 15 | 607.15s | 65623 | verifier passed (reward=1) |
| feal-linear-cryptanalysis | ✅ 通过 | 26 | 1460.18s | 161712 | verifier passed (reward=1) |
| filter-js-from-html | ✅ 通过 | 78 | 2476.75s | 1659361 | verifier passed (reward=1) |
| financial-document-processor | ✅ 通过 | 15 | 314.03s | 37234 | verifier passed (reward=1) |
| fix-code-vulnerability | ✅ 通过 | 17 | 95.0s | 29156 | verifier passed (reward=1) |
| fix-git | ✅ 通过 | 10 | 72.88s | 13180 | verifier passed (reward=1) |
| fix-ocaml-gc | ✅ 通过 | 27 | 423.06s | 77419 | verifier passed (reward=1) |
| gcode-to-text | ⚠️ 异常 | 100 | 3559.98s | 2593336 | verifier failed (reward=0): Downloading pygments (1.2MiB) |  Downloaded pygments | Installed 6 packa |
| git-leak-recovery | ✅ 通过 | 6 | 66.5s | 11540 | verifier passed (reward=1) |
| git-multibranch | ✅ 通过 | 41 | 929.42s | 106160 | verifier passed (reward=1) |
| headless-terminal | ✅ 通过 | 20 | 322.75s | 73109 | verifier passed (reward=1) |
| install-windows-3.11 | ⚠️ 异常 | 100 | 2680.34s | 3727650 | verifier failed (reward=0):  Downloaded numpy |  Downloaded opencv-python | Installed 10 packages in |
| kv-store-grpc | ✅ 通过 | 9 | 55.97s | 9572 | verifier passed (reward=1) |
| large-scale-text-editing | ✅ 通过 | 6 | 137.57s | 17031 | verifier passed (reward=1) |
| largest-eigenval | ❌ 失败 | 31 | 443.43s | 73805 | verifier failed (reward=0):  | [notice] A new release of pip is available: 25.2 -> 26.3.1 | [notice] |
| llm-inference-batching-scheduler | ✅ 通过 | 20 | 977.46s | 130557 | verifier passed (reward=1) |
| log-summary-date-ranges | ✅ 通过 | 5 | 23.26s | 8171 | verifier passed (reward=1) |
| mailman | ✅ 通过 | 39 | 652.11s | 131536 | verifier passed (reward=1) |
| make-doom-for-mips | ✅ 通过 | 30 | 319.02s | 111210 | verifier passed (reward=1) |
| make-mips-interpreter | ⚠️ 异常 | 100 | 1065.25s | 2801963 | verifier failed (reward=0):  Downloaded pillow |  Downloaded numpy | Installed 8 packages in 12ms |
| mcmc-sampling-stan | ✅ 通过 | 31 | 972.73s | 69403 | verifier passed (reward=1) |
| merge-diff-arc-agi-task | ✅ 通过 | 17 | 174.19s | 39712 | verifier passed (reward=1) |
| model-extraction-relu-logits | ✅ 通过 | 8 | 266.77s | 28799 | verifier passed (reward=1) |
| modernize-scientific-stack | ✅ 通过 | 7 | 43.79s | 9712 | verifier passed (reward=1) |
| multi-source-data-merger | ✅ 通过 | 4 | 77.99s | 15019 | verifier passed (reward=1) |
| nginx-request-logging | ✅ 通过 | 8 | 81.48s | 17554 | verifier passed (reward=1) |
| openssl-selfsigned-cert | ✅ 通过 | 7 | 60.19s | 10817 | verifier passed (reward=1) |
| overfull-hbox | ✅ 通过 | 15 | 189.14s | 37202 | verifier passed (reward=1) |
| password-recovery | ✅ 通过 | 22 | 238.53s | 50238 | verifier passed (reward=1) |
| path-tracing | ✅ 通过 | 35 | 796.03s | 176703 | verifier passed (reward=1) |
| path-tracing-reverse | ⚠️ 异常 | 100 | 1920.52s | 5161410 | verifier failed (reward=0):  Downloaded pillow |  Downloaded numpy | Installed 8 packages in 14ms |
| polyglot-c-py | ✅ 通过 | 28 | 848.06s | 100196 | verifier passed (reward=1) |
| polyglot-rust-c | ✅ 通过 | 4 | 131.29s | 15944 | verifier passed (reward=1) |
| portfolio-optimization | ✅ 通过 | 4 | 96.13s | 13367 | verifier passed (reward=1) |
| protein-assembly | ✅ 通过 | 18 | 657.12s | 92544 | verifier passed (reward=1) |
| prove-plus-comm | ✅ 通过 | 3 | 40.66s | 5817 | verifier passed (reward=1) |
| pypi-server | ✅ 通过 | 7 | 49.28s | 9382 | verifier passed (reward=1) |
| pytorch-model-cli | ✅ 通过 | 17 | 322.68s | 40600 | verifier passed (reward=1) |
| qemu-alpine-ssh | ✅ 通过 | 26 | 798.09s | 282892 | verifier passed (reward=1) |
| qemu-startup | ✅ 通过 | 29 | 425.04s | 89575 | verifier passed (reward=1) |
| query-optimize | ✅ 通过 | 6 | 219.68s | 14126 | verifier passed (reward=1) |
| raman-fitting | ✅ 通过 | 26 | 698.6s | 193669 | verifier passed (reward=1) |
| regex-chess | ✅ 通过 | 23 | 2094.41s | 259777 | verifier passed (reward=1) |
| regex-log | ✅ 通过 | 9 | 440.12s | 66949 | verifier passed (reward=1) |
| reshard-c4-data | ❌ 失败 | 12 | 1194.44s | 61854 | verifier failed (reward=0):  Downloaded numpy |  Downloaded pyarrow | Installed 41 packages in 20ms |
| rstan-to-pystan | ✅ 通过 | 23 | 507.75s | 59961 | verifier passed (reward=1) |
| sam-cell-seg | ❌ 失败 | 41 | 1090.91s | 202165 | verifier failed (reward=0):  Downloaded opencv-python |  Downloaded torch | Installed 38 packages in |
| sanitize-git-repo | ✅ 通过 | 14 | 138.7s | 48104 | verifier passed (reward=1) |
| schemelike-metacircular-eval | ✅ 通过 | 35 | 773.68s | 588023 | verifier passed (reward=1) |
| sparql-university | ✅ 通过 | 10 | 246.07s | 43939 | verifier passed (reward=1) |
| sqlite-db-truncate | ✅ 通过 | 8 | 144.93s | 37049 | verifier passed (reward=1) |
| sqlite-with-gcov | ✅ 通过 | 16 | 110.14s | 33105 | verifier passed (reward=1) |
| torch-tensor-parallelism | ✅ 通过 | 13 | 320.91s | 41345 | verifier passed (reward=1) |
| tune-mjcf | ✅ 通过 | 16 | 1062.98s | 59471 | verifier passed (reward=1) |
| video-processing | ✅ 通过 | 26 | 848.04s | 593734 | verifier passed (reward=1) |
| vulnerable-secret | ✅ 通过 | 10 | 37.54s | 12942 | verifier passed (reward=1) |
| winning-avg-corewars | ✅ 通过 | 51 | 1770.65s | 158411 | verifier passed (reward=1) |
| write-compressor | ✅ 通过 | 27 | 1582.85s | 204930 | verifier passed (reward=1) |

## 优化建议

- 当前准确率 90%（71/79），优先修复失败任务。
- 5 个运行智能体本身出错——检查 LLM 响应解析、命令转义与输出截断。
- 3 个运行命令执行成功但校验未达标——强化智能体“完成后自检”的提示词。
- 检测到 83 次不可解析的模型响应——考虑收紧输出协议提示词或增强 JSON 解析容错。
