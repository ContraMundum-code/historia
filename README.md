# Historia：中国历史人物文本挖掘与知识分析系统

从古籍中识别人物、抽取人物关系，构建跨朝代人物关系图谱。

当前覆盖唐、宋、明三朝，374 位人物，1,426 条人物关系。

## 目录

```
historia/
├── frontend/            Vue 3 前端
│   └── src/
│       ├── api/         接口封装
│       ├── views/       页面
│       └── router/      路由
├── backend/             Flask 后端
│   ├── app/
│   │   ├── models/      ORM 模型
│   │   ├── routes/      接口路由
│   │   ├── services/    业务逻辑
│   │   └── nlp/         文本抽取模块
│   ├── migrations/      数据库迁移
│   └── run.py           开发入口
├── modelTraining/       模型训练
│   ├── modelTraining.ipynb  NER 与关系分类训练代码
│   ├── README.md        模型、数据与运行说明
│   ├── data/            模型专用 train/dev/test 标注数据
│   └── figures/         当前架构图、实验结果及历史图归档
├── data/
│   ├── raw/             CBDB 离线库（不入库）
│   ├── corpus/          330 篇本传正文与采集登记表
│   ├── dictionaries/    人物、别名、关系、官职四张表
│   ├── annotations/     事件、参与者、身份及历史测试集
│   └── training/        早期训练与 smoke 结果（历史保留）
├── database/            建表与初始化脚本
├── scripts/
│   ├── dataPrep/        CBDB 导出
│   ├── corpus/          语料采集与抽取（一次性工具）
│   └── logs/            数据脚本运行日志（不入库）
└── docs/                设计与接口文档
```

### 目录边界

- `data/` 保存项目语料、字典、人工标注和历史数据，不再存放当前模型的数据划分。
- `modelTraining/data/` 是当前 NER/RE 实验唯一使用的 train/dev/test 数据目录；
  `modelTraining/runs/` 是本地 checkpoint 与指标输出，不进入 Git。
- `backend/model_artifacts/current/` 只保存验证集选出的部署模型及 manifest，供后端推理读取。
- `.scratch/`、`.codegraph/`、`.playwright-cli/` 和 `.visualizations/` 都是本地中间产物，
  不属于项目交付结构。
- `modelTraining/figures/` 根目录保留当前正式图，`figures/archive/` 保存历史设计稿。

## 数据现状

| 文件 | 内容 | 规模 |
|---|---|---|
| `data/dictionaries/person.csv` | 人物 | 374 人 |
| `data/dictionaries/alias.csv` | 别名 | 1,124 条 |
| `data/dictionaries/relations.csv` | 关系 | 1,426 条 |
| `data/raw/cbdb_20261114.sqlite3` | CBDB 离线库 | 561 MB |

数据由 `scripts/dataPrep/exportCbdb.py` 从 CBDB 导出，筛选唐宋明三朝、生卒年齐全、
至少有一条关系的人物，按朝代配额抽样。原始库保留在 `data/raw/`，三张 CSV 每次重跑覆盖。

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | Vue 3、Element Plus、ECharts、D3.js |
| 后端 | Flask、Flask RESTful、SQLAlchemy |
| 数据库 | MySQL 8 |
| 文本处理 | HanLP、SikuBERT、jieba、scikit-learn |

## 运行

```bash
# 数据库
mysql -u root -p < database/schema.sql
mysql -u root -p < database/seed.sql

# 数据装载（CSV → 数据库，幂等，可重跑）
python scripts/dataPrep/loadDb.py

# 后端
cd backend
pip install -r requirements.txt
python run.py

# 前端
cd frontend
npm install
npm run dev

# 模型训练
# 用 Jupyter 打开 modelTraining/modelTraining.ipynb

# 将验证集选出的 NER/RE checkpoint 导出给后端
.venv/bin/python modelTraining/exportForBackend.py

# 重新导出人物数据
python scripts/dataPrep/exportCbdb.py
```

后端读取环境变量 `DATABASE_URL`，默认 `mysql+pymysql://root@localhost:3306/historia?charset=utf8mb4`。
本地无 MySQL 时可用 SQLite 验证：`DATABASE_URL=sqlite:////tmp/historia.db`，此时由
`loadDb.py` 自动建表（模型不用 MySQL 专有类型，两种库通用）。

NLP 接口默认从 `backend/model_artifacts/current/manifest.json` 惰性加载模型。可用
`MODEL_INFERENCE_ENABLED=false` 暂停模型推理，用 `MODEL_DEVICE=cpu|mps|cuda|auto`
选择设备，用 `MODEL_MANIFEST` 指向另一套已导出的模型包。继续训练后重新运行
`modelTraining/exportForBackend.py` 即可替换当前模型，无需修改后端推理代码。

## 数据表

`database/schema.sql` 定义十张表：

dynasty、person、person_alias、person_category、person_category_mapping、
document、person_relation、event、event_participant、extraction_record。

## AI 下游应用：图谱智能问答

在结构化知识图谱之上提供自然语言问答（「图谱智能问答」标签页，`POST /api/v1/qa/ask`）：
大模型负责意图解析与答案生成，图谱负责取证，答案逐条可回溯到原文证据与出处；
未配置大模型时自动回退到本地规则引擎。环境变量 `HISTORIA_LLM_BASE_URL` /
`HISTORIA_LLM_API_KEY` / `HISTORIA_LLM_MODEL` 接入任意 OpenAI 兼容服务，
详见 `docs/huhao/aiQa.md`。

## 分工

| 成员 | 方向 |
|---|---|
| A | 前端与可视化 |
| B | 后端与数据库 |
| C | 模型训练与文本抽取 |

## 文档

`docs/` 按成员分目录，各自维护自己那部分，避免同一文件被多人反复改：

- `docs/zhangcheng/` 系统设计与数据流、接口说明、标注规范、关系分类模型设计
- `docs/huhao/` B 阶段前半段交付记录
- `docs/wangyushan/` personC 语料采集、B 阶段后半段交付记录
- `modelTraining/` 模型代码、训练数据与运行说明
- `scripts/README.md` 脚本约定
