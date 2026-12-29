# 图谱智能问答：AI 能力的下游应用

汇报后按老师意见补充：不只说“接入大模型”，而是落地一个具体的下游任务——
让非技术用户用自然语言直接消费已经结构化、可溯源的人物关系知识图谱。

## 功能

用户在问答页输入自然语言问题，系统返回答案及其结构化证据：

```text
问题（自然语言）
  → 意图解析：大模型解析意图与人物提及，未接入时回退到关键词规则
  → 人物对齐：姓名／字／号／别名最长匹配到 person_id
  → 图谱取证：按意图检索关系边（含原文证据与出处）、人物档案或参与事件
  → 答案生成：大模型只依据证据组织语言；未接入时回退到模板拼接
  → 返回答案 + engine + intent + persons + evidence
```

支持三类意图：

| intent | 触发示例 | 证据内容 |
|---|---|---|
| relation | “刘禹锡和白居易是什么关系？” | 两人之间的全部关系边：关系类型、置信度、原文证据、出处文献 |
| person | “白居易是谁？” | 朝代、生卒年、字、号、别名、身份、生平摘要 |
| events | “刘禹锡参与了哪些事件？” | 参与事件：年份、类型、角色、出处 |

关键约束：大模型只负责“理解与表达”，一切事实都来自数据库，
`evidence` 字段逐条可回溯到原文证据与来源文献；未配置大模型时
整条链路退化为纯规则版本，功能与演示不受影响。

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/v1/qa/ask` | 请求体 `{"question": "..."}`；返回 `{question, engine, intent, persons, answer, evidence}`；问题为空或超过 500 字返回 400 |
| GET | `/api/v1/qa/health` | 返回 `{"llm_configured": true/false}`，前端据此展示当前引擎状态 |

前端：主导航第 5 个标签「图谱智能问答」（`views/LiveQA.vue`），展示答案、
意图标签与证据列表，并在页面顶部标注当前是“大模型引擎”还是“本地规则引擎”。

## 大模型接入

OpenAI 兼容接口，只依赖 Python 标准库，不新增第三方依赖：

| 环境变量 | 默认 | 说明 |
|---|---|---|
| `HISTORIA_LLM_BASE_URL` | `https://api.deepseek.com` | 任意 OpenAI 兼容服务（DeepSeek、通义、本地 vLLM 等） |
| `HISTORIA_LLM_API_KEY` | 无 | 不设置即视为未接入，全部逻辑自动走本地回退 |
| `HISTORIA_LLM_MODEL` | `deepseek-chat` | 模型名 |

网络错误、超时、非 JSON 响应一律安全回退到本地规则，接口行为不变。

## 实现文件

| 文件 | 职责 |
|---|---|
| `backend/app/services/llm_client.py` | OpenAI 兼容 chat/completions 客户端 |
| `backend/app/services/qa_service.py` | 对齐、意图、取证、答案生成主链路 |
| `backend/app/routes/qa.py` | `/qa/ask`、`/qa/health` 路由 |
| `frontend/src/views/LiveQA.vue` | 问答标签页 |
| `frontend/src/api/qa.js` | 接口封装 |

## 验证

SQLite 内存种子数据 + Flask test client 端到端探针覆盖：
关系/人物/事件三类意图、别名对齐（“禹锡／居易”）、空问题 400、
health 状态，以及大模型链路（本地 stub OpenAI 兼容服务）与本地回退链路，
18 项断言全部通过。
