# 模型训练模块

本目录是小组中“模型训练”方向的独立交付，与顶层 `frontend/`、`backend/` 同级。

```text
modelTraining/
├── modelTraining.ipynb   NER 与人物关系分类的完整训练代码
├── README.md             模块说明
└── data/
    ├── train/            训练集
    ├── dev/              验证集
    ├── test/             测试集
    ├── manifest.csv      数据来源与规模
    └── README.md         标签映射、格式和数据边界
```

## 模型任务

当前已完成的是**方法1（冻结编码器基线）**：

1. 人物识别：冻结 SikuBERT 编码器，只训练 `Linear 768→3` 分类头，输出 `O/B-PER/I-PER`。
2. 关系分类：冻结 SikuBERT 编码器，只训练 Entity-aware MLP，输出无关系、合作、对立、
   师生、家族、朋友、君臣七类。

计划对比的**方法2**为 LoRA 参数高效微调：保持 SikuBERT 原权重冻结，在注意力层加入少量
低秩可训练参数，并与任务分类头共同训练。LoRA 不等同于全量微调；全量微调作为计算资源
充足时的补充实验，不作为本地 Mac 的默认方案。

两个任务分别训练、分别保存 checkpoint。人物消歧、`person_id` 对齐和后端推理接入不在
当前 notebook 的训练范围内。

## 运行

使用项目虚拟环境作为 Jupyter kernel，打开 `modelTraining.ipynb`。默认
`RUN_TRAINING=False`，执行全部单元格只检查环境和数据；确认无误后改为 `True` 才会训练。

方法1训练输出写入 `runs/ner/` 和 `runs/re/`；方法2写入 `runs/ner_lora/` 和
`runs/re_lora/`，两组结果不会互相覆盖。整个 `runs/` 目录已被 Git 忽略。

当前训练、验证和测试只使用本目录 `data/` 下的划分。顶层
`data/annotations/testSet.csv` 是已放弃人工标注方案的历史数据，不进入当前实验。

两个方法的训练上限均为 NER 15 epoch、RE 5 epoch，并继续按验证集指标早停和保存最佳
checkpoint。指标文件只保存最终最佳模型的验证结果，不保存逐 epoch history。
