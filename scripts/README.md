# 数据脚本

本目录只保留能够复现现有交付数据或核对历史标注的脚本。模型训练代码已全部集中到
[`modelTraining/modelTraining.ipynb`](../modelTraining/modelTraining.ipynb)，不再保留重复的训练 `.py` 文件。

```text
scripts/
├── annotations/   B 阶段事件、参与者和人物身份标注的生成与校验记录
├── corpus/        正史传记采集、抽取和扩充
├── dataPrep/      CBDB 导出及外部 NER/RE 数据构造
└── logs/          数据脚本历史运行日志（.log 不入库）
```

## 保留原则

- `annotations/`：保留队友已完成标注工作的规则、人工复核表和校验代码，用于追溯数据来源。
- `corpus/`：保留当前 `data/corpus/` 的采集与扩充过程。
- `dataPrep/`：保留人物字典及 `modelTraining/data/` 的构造过程。
- 已放弃的 305 段测试集切分脚本已删除；`data/annotations/testSet.csv` 仅作为历史数据保留。
- 一次性探索代码放 `/tmp`，不再加入本目录。

## 日志

脚本运行日志统一写入 `scripts/logs/`。目录中的 `.log` 文件默认被 Git 忽略，`.gitkeep`
用于保留目录结构。需要长期保存的历史日志可单独调整 Git 跟踪策略。

## 主要入口

```bash
# 从 CBDB 导出人物、别名和关系
.venv/bin/python scripts/dataPrep/exportCbdb.py

# 从公开古籍数据构造当前外部训练集
.venv/bin/python scripts/dataPrep/buildExternalCorpus.py \
  --cclue /tmp/cclue --chisie /tmp/chisie --slocm /tmp/slocm \
  --qsl /tmp/qsl --out modelTraining/data

# 补充朋友/师生/君臣训练样本（自动排除 dev/test 文本与人物对）
.venv/bin/python scripts/dataPrep/buildFriendTeacherSupplement.py \
  --root . --chisie /tmp/chisie --apply

# 模型训练：在 Jupyter 中运行 modelTraining/modelTraining.ipynb
```
