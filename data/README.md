# 数据目录

| 目录 | 用途 |
|---|---|
| raw/ | CBDB 离线库与下载说明，不入库 |
| corpus/ | 按人切好的本传正文与采集登记表 |
| dictionaries/ | 人物表、别名表、关系表、官职表 |
| annotations/ | 事件、参与者、身份及历史测试集标注表 |
| training/ | 早期训练段、关系标注汇总与 smoke 结果（历史保留） |

原始语料体积较大，已在 .gitignore 中排除，只保留目录。CBDB 原始库 561 MB 不入库，
所需的官职、关系、别名已分别导出成小体积 CSV 放在 `dictionaries/`，克隆仓库即可使用。
原始库的下载地址见 `raw/cbdb_20261114.json`。

## 当前数据

由 `scripts/dataPrep/exportCbdb.py` 从 CBDB 离线库导出。原始库保留在 `data/raw/`，
三张 CSV 每次重跑覆盖，不保留中间版本。

筛选链：唐宋明三朝 → 生卒年齐全 → 至少一条关系 → 按朝代配额抽样（唐 120、宋 200、明 100）
→ 只保留样本内部的关系。抽样按字段齐全度、别名数、关系度数排序。

| 文件 | 内容 | 规模 |
|---|---|---|
| dictionaries/person.csv | 人物 | 374 人 |
| dictionaries/alias.csv | 别名 | 1,124 条 |
| dictionaries/relations.csv | 关系 | 1,426 条 |
| dictionaries/personOffice.csv | 官职记录 | 5,963 条，覆盖 346/374 人 |

朝代分布：宋 190、唐 92、明 92。字段齐全度：字 97%、号 64%、籍贯 99%、生卒 100%。
平均度数 7.6，度数不小于 10 的有 86 人。关系类型：师生 450、家族 331、合作 261、朋友 264、对立 100、君臣 20。

## annotations/ 标注结果

`event.csv`、`eventParticipant.csv` 和 `personCategory.csv` 是两位标注成员合并后的正式主表；
`testSet.csv` 是历史关系测试集。事件证据、批次增量、问题复核、身份复核和后半组对账等
过程记录统一保存在 `annotationAudit.csv`，通过 `record_type` 与 `source_batch` 区分用途和批次。

## corpus/ 本传正文

由 `scripts/corpus/02_extractBiographies.py` 从维基文库的宋史、明史、旧唐书、新唐书中
按人抽出，每人一个 `{person_id}_{姓名}.txt`，命名与 `dictionaries/person.csv` 的
`person_id` 对齐。`manifest.csv` 记录书名、卷次、匹配方式、字数与状态。

全部 330 篇正文与文件名统一为简体，UTF-8 无 BOM。`dictionaries/` 四张表与 `corpus/` 四张登记表的文字字段同为简体。

C 任务扩充后，各人 TXT 末尾追加了同朝正史、宋元学案、明儒学案中的相关段落，每段以
`【出处】书名/卷次` 标记；追加明细见 `corpus/expansion.csv`。`manifest.csv` 保留原文
字数与原始出处，未合并追加段的字数。

名录共 374 人，按 person_id 排序切成三段：personA 13–10259、personB 10289–32540、
personC 32593–189264。三段共 374 人均已处理，330 人取得原文，44 人的未采得原因见 missing.csv。

| 段 | 人数 | 命中 | 唐 | 宋 | 明 | 正文字符数 |
|---|---|---|---|---|---|---|
| personA | 125 | 125 | 6/6 | 118/118 | 1/1 | 32.9 万 |
| personB | 125 | 102 | 35/39 | 52/70 | 15/16 | 30.7 万 |
| personC | 124 | 103 | 37/47 | 2/2 | 64/75 | 20.9 万 |
| 合计 | 374 | 330 | 78/92 | 172/190 | 80/92 | 84.6 万 |

字符数按 manifest.csv 的 chars 汇总，包含标点、空白，不含手工文件的出处与存疑题头，不等同于纯汉字数。

personA 段 113 篇由脚本自动抽取，12 篇为手工补录。手工补录的正文不改动，文件题头两行：

```
【出处】书名 卷次·篇目（撰者）
【存疑】仅存疑者有此行：文体存疑、篇幅不足、出处存疑、原文截断、纪年冲突
```

题头不计入正文字数。出处与存疑说明同步登记在 `corpus/sourcesManual.csv`，
`manifest.csv` 中 `mode=manual` 的行即来自该表。

personB 段 102 篇全部由脚本抽取，其中 9 位唐帝取本纪整卷（`mode=reign`）。未命中的
23 人逐条核查了四部正史全文与标题，并尝试维基文库《宋元学案》《唐才子传》《宋史翼》
与 ctext 检索，均无本传，原因见 `corpus/missing.csv`；文献登记见
`corpus/document_registry.csv`。

personC 段新增 103 篇，其中 5 篇取维基文库、93 篇取汉川草庐的 Ancient-China-Books
转录版、5 篇取《宋元学案》《明儒学案》《唐才子传》。延续一人一 TXT 和现有 CSV 列名；
手工补录仍使用【出处】【存疑】题头并登记 sourcesManual.csv。21 人未取得可确认的传记，
逐条记录所查底本与原因，未将“未检出”等同于“所有古籍均无传”。短附传、姓名异体、
字号差异及底本纪年疑点保留在 manifest.csv 的 note 中。详细范围、来源和检查见
[personC 采集记录](../docs/wangyushan/personC_corpus.md)。

模型专用的 NER/RE 训练、验证和测试数据已迁入 `modelTraining/data/`，不再放在本目录。

## training/ 历史数据

`training/` 保留项目早期形成的 `trainSet.csv`、`trainAnnotatedAll.csv` 和冻结编码器
smoke 指标，便于追溯标注过程和旧实验。这些文件不再作为当前 notebook 的默认训练输入，
也不要与 `modelTraining/data/train`、`dev`、`test` 三个正式划分混用。当前模型训练、选模和
最终评测的数据说明以 [`modelTraining/data/README.md`](../modelTraining/data/README.md) 为准。
