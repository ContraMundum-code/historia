# 后端与数据装载交付记录

胡豪，2026-12-02。把后端从占位路由实现为真实查询，并补齐 CSV → 数据库的装载链路。

## 交付内容

| 文件 | 内容 |
|---|---|
| `backend/app/models/__init__.py` | 十张表的 SQLAlchemy 模型，字段对齐 `database/schema.sql`；不用 MySQL 专有类型（ENUM→String、JSON→Text），MySQL 8 与 SQLite 通用 |
| `scripts/dataPrep/loadDb.py` | CSV 装载脚本（幂等，清表重插）：person 374、alias 1124、category mapping 613、relation 1426、document 330（语料 txt 正文）、event 112、event_participant 157。人物 biography 取本传开头 300 字；event 按年份归入朝代 |
| `backend/app/services/person_service.py` | 人物详情组装（基本信息+身份+别名+关系+参与事件） |
| `backend/app/services/graph_service.py` | 关系图谱 BFS 展开（depth 1–3），关系度数与默认中心（度数最高者） |
| `backend/app/routes/person.py` | `/persons` 列表（name/别名/dynasty_id/category/生年区间/coverage 筛选+分页）、`/persons/{id}` 详情、`/persons/{id}/relations`、`/dynasties` |
| `backend/app/routes/graph.py` | `/graph?person_id=&depth=`，person_id 缺省取度数最高的人物 |
| `backend/app/routes/statistics.py` | `/statistics/overview`、`/dynasty`、`/category`、`/relation`（含度数 top20） |
| `backend/app/routes/document.py` | `/documents` 列表（标题/书名/朝代筛选）、`/documents/{id}` 正文 |
| `backend/app/routes/event.py` | `/events` 列表（类型/朝代/年份区间/关键词）、`/events/{id}` 详情含参与者 |
| `backend/app/__init__.py` | 注册新蓝图；`ensure_ascii=False`；补 CORS 响应头供前端 dev server 联调 |

接口风格与 `docs/zhangcheng/api_documentation.md` 一致，`/nlp/extract` 仍委托 `app.nlp`（成员 C 的模块）。

## 验证

本机无 MySQL 权限，用 SQLite 全量验证：`DATABASE_URL=sqlite:///...` → `loadDb.py` 自动建表装载
→ 启动 `run.py` → 冒烟脚本打过 16 组请求：overview 计数、人物列表/检索/筛选、苏轼详情
（43 条关系、身份、别名、本传简介）、图谱 depth1/2、三项统计、文献 330 条含正文、
事件 112 条含参与者、404 处理，全部通过。

MySQL 部署按 README：先 `schema.sql` + `seed.sql`，再 `python scripts/dataPrep/loadDb.py`。
