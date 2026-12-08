# backend/eval

本目录在原项目中包含 `stage37_dataset.json`（12 条真实 Issue 的模型输出、人工确认标签与 Badcase）。

该文件包含真实用户反馈与分析结果，**未包含在本发布副本中**。

如需重建：

```bash
cd backend
.venv\Scripts\python scripts\build_eval_set.py   # 从本地数据库重建评测集
.venv\Scripts\python scripts\eval_offline.py     # 离线评分，不调用模型
```

仓库中不提供任何真实样本数据；请使用自己的数据源生成。
