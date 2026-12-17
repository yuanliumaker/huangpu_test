# Terminal-Bench 智能体评测报告

- 生成时间：2026-12-17T13:05:43
- 任务：3　试次：4　通过：4　失败：0　异常：0
- 准确率：100%
- 总 tokens：134662　总耗时：997.13s

## 逐任务明细

| 任务 | 结果 | 步数 | 耗时 | tokens | 校验/错误 |
|---|---|---|---|---|---|
| fix-git | ✅ 通过 | 7 | 27.01s | 5556 | lost commit recovered and merged into master |
| regex-log | ✅ 通过 | 8 | 331.16s | 36967 | regex matches exactly the expected dates |
| sqlite-truncate | ✅ 通过 | 23 | 479.13s | 64453 | recovered 8/8 rows |
| sqlite-truncate | ✅ 通过 | 6 | 159.83s | 27686 | recovered 8/8 rows |

## 优化建议

- 所有任务全部通过，当前智能体在本地任务集上已达到评价标准。可在接入 Docker 后扩展到完整 89 任务集验证。
