# 标注规范

适用于事件抽取、人物身份标注、测试集标注三项任务。字段与枚举以 `database/schema.sql`
为准，交付时按本文的 CSV 模板填写；入库脚本待补，当前由人工按第四节核对。

## 一、事件抽取

### 1.1 什么算一个事件

史传中记载的、有明确行为主体的、可以给出年份的具体事态。判断标准三条同时成立：

1. 有动作或状态变化，不是身份描述或官职罗列
2. 能落到某一年
3. 能指出参与的具体人物

收录：除授贬谪、战役、出使、上书进谏、弹劾、兴学赈灾、修城池桥梁、著述成书、党争起落、生死葬祭。

不收录：纯履历铺陈（「历知某州、某府」）、家世交代（「父某，赠某官」）、
无年份的品行评价（「为人峭直耿介」）、他人转述的旁证。

### 1.2 事件表字段

| 字段 | 要求 |
|---|---|
| event_name | 事件名。同一事件在多篇语料出现时用同一名称，便于去重 |
| event_type | 政治、军事、外交、文化、经济、司法、其他，七选一 |
| year | 公元年份整数。原文只有年号纪年时换算后填此列 |
| year_raw | 原文纪年照录，如「元丰五年」「绍兴十一年」 |
| location | 发生地，原文无载则留空，不要推测 |
| description | 100–300 字，据原文概述 |
| source_citation | 与 `data/corpus/manifest.csv` 的 `volume` 列一致，如 `宋史/卷338` |
| source_quote | 支撑该事件的原文摘句，照录不改，长度不限 |

描述与摘句的关系：`source_quote` 是证据，`description` 是概述。概述里出现的每个事实
都要能在摘句或同篇语料中找到依据。

### 1.3 去重键

`event_name + year`。同一事件在不同人物的传里都出现时，只建一条，参与者累加。

例：《宋史》苏轼传与苏辙传都记乌台诗案，只建一条，参与者写两条。

### 1.4 参与者表字段

| 字段 | 要求 |
|---|---|
| event_name | 事件名，与 `event.csv` 的 `event_name` 一致；入库时由加载脚本解析为 `event_id` |
| year | 公元年份，与 `event.csv` 同一事件的 `year` 一致，用于定位事件 |
| person_id | 必须是 `data/dictionaries/person.csv` 里的 person_id |
| role | 主角、主谋、参与者、支持者、反对者、受害者、见证者、其他，八选一 |

`主角` 每事件限一人，是事件叙述的中心人物。多方并立的事（如战役双方主将）都写 `主角`
以外的角色，或按「主角」分别建两个事件。

### 1.5 CSV 模板

`data/annotations/event.csv`：

```csv
event_name,event_type,year,year_raw,location,description,source_citation,source_quote
乌台诗案,司法,1079,元丰二年,御史台狱,苏轼因诗文被劾谤讪朝政，下御史台狱，后贬黄州。,宋史/卷338,……
```

`data/annotations/eventParticipant.csv`：

```csv
event_name,year,person_id,role
乌台诗案,1079,3767,主角
乌台诗案,1079,1493,支持者
```

## 二、人物身份标注

### 2.1 词表

现有人物身份十类，与 `database/seed.sql` 的 `person_category` 初始化一致，固定不新增，标不出就写「其他」：

政治家、军事家、文学家、诗人、思想家、史学家、书法家、宰相、将领、其他

「政治家」与「宰相」不互斥。拜相者两个都标：宰相是具体职任，政治家是活动领域。

### 2.2 一律不得为空

374 人每人至少一条 `person_category_mapping`。判不出来就标「其他」，
不得留空，不得省略整行。

一人可有多条身份，如欧阳修标文学家、史学家、政治家三条。

每人上限四条。身份标签用于检索与画像筛选，标满七八个时标签失去区分度：按「政治家」筛选，
374 人里 236 人都会命中，等于没有筛选。现有数据中最高为四条，以此定为上限。
超过四条时保留证据最硬的前四条，其余删除。

### 2.3 三条来源

| source | 含义 | confidence |
|---|---|---|
| cbdb | 直接取 CBDB 的 `POSTED_TO_OFFICE_DATA` 官职名 | 1.0 |
| rule | 由官职名按规则映射，如 `同中书门下平章事`→宰相 | 0.9 |
| manual | 人工判断，CBDB 无官职记录或官职推不出身份时 | 1.0 |

规则表单独成 CSV，便于复核；映射脚本 `scripts/annotations/deriveCategory.py` 待补，当前按规则表人工标注。

### 2.4 CSV 模板

`data/annotations/personCategory.csv`：

```csv
person_id,name,category_name,source,confidence,evidence
3767,苏轼,文学家,rule,0.9,礼部尚书/翰林学士
3767,苏轼,政治家,manual,1.0,
```

`evidence` 填支撑该身份的官职名或判断理由，manual 行可留空。

## 三、测试集标注

### 3.1 选句标准

三条件同时成立：段中出现两个及以上已收录人物；人物之间存在可判定的关系；关系能在
段内找到语言证据（称谓、动作、官职、亲属词）。

测试集按段切分：同一出处块内连续 2–4 句，60–450 字，段内至少两个 374 人完整姓名。
不选：目录/表格碎片、只有一人出现的段、关系需靠段外数段才能判定的段、语料本身残缺的段。

### 3.2 一段多关系

一段里存在多对关系时，每对写一行，共用同一 `segment_id`。

### 3.3 与训练集隔离

测试集段不得出现在训练集里。切分按段去重，测试段出现过的段文本不进入训练集。

### 3.4 CSV 模板

`data/annotations/testSet.csv`：

```csv
segment_id,text,person_a,person_b,relation_type,evidence,document_volume
T0001,初患科举程文之弊……傅良皆师事之，又与张栻、吕祖谦友善。,郑伯熊,傅良,师生,师事,宋史/卷434
```

关系类型取 `data/dictionaries/relations.csv` 的六类：师生、家族、朋友、合作、对立、君臣。

训练集在 `data/training/trainSet.csv`，列名与测试集相同，标注列留空，当前 1,600 段；
测试集当前 305 段。两集段文本零重合。

## 四、交付前自检

按下列四项核对，四项不通过不得提交；校验脚本 `scripts/annotations/checkAnnotations.py` 待补，落地后改为自动执行：

1. 事件表 `event_name+year` 无重复
2. 参与者表 person_id 全部存在于 `person.csv`
3. 身份表覆盖 374 人，无空缺
4. 测试集段与训练集无交集
