# 前端接口调用层

对应 PR #7 提交 a0f05b9 的 13 个数据库查询接口。页面只导入这里的函数，不各自创建 Axios 实例或写后端地址。当前简洁原型尚未调用这些函数，页面接入放到下一步。

## 本地配置

复制 frontend/.env.example 为 frontend/.env.local，之后在 frontend 运行 `npm run dev`。

- `VITE_API_BASE_URL=/api/v1`：浏览器访问当前前端域名的 API 路径。
- `API_PROXY_TARGET=http://127.0.0.1:5000`：Vite 将 `/api` 请求转发到本地后端。换服务器只改这一项，并重启 Vite。
- `.env.local` 已忽略，不提交。`VITE_` 开头的值会公开给浏览器，不能放密码。
- 代理只用于 `npm run dev`。生产部署应配置同源 `/api` 反向代理，或构建时将 `VITE_API_BASE_URL` 设置为后端的完整地址（含 `/api/v1`），并确认后端允许跨域。

## 使用示例

```js
import { getPersons, getPerson } from './api/person.js'

const result = await getPersons({ name: '苏轼', page: 1, per_page: 20 })
// result.items 为人物数组，result.total 为总数，不要再取 result.data。
const person = await getPerson(result.items[0].person_id)
// person 自带 relations 和 events，无需为了首次显示而重复请求。
```

| 文件 | 函数 | 后端返回 |
| --- | --- | --- |
| person.js | getPersons(params) | `{items,total,page,per_page}`；列表 categories 为字符串数组 |
| person.js | getPerson(id) | 人物详情，含 categories 对象数组、aliases、relations、events |
| person.js | getPersonRelations(id) | `{person_id,name,relations}` |
| person.js | getDynasties() | 朝代对象数组 |
| graph.js | getGraph(params) | `{nodes,edges,person_id,depth}`；空数据库可能仅 nodes/edges |
| statistics.js | getOverview() | `{persons,documents,relations,events,aliases,categories}` |
| statistics.js | getDynastyStatistics() | `[{dynasty,count}]` |
| statistics.js | getCategoryStatistics() | `[{category,count}]` |
| statistics.js | getRelationStatistics() | `{types,top_persons}` |
| document.js | getDocuments(params) | `{items,total,page,per_page}`，不含全文 |
| document.js | getDocument(id) | 文献详情，含 content 正文 |
| event.js | getEvents(params) | `{items,total,page,per_page}`，按年份排序 |
| event.js | getEvent(id) | 事件详情，含 source_quote、participants |

支持参数详见各函数上方注释，沿用后端 snake_case 名称。空字符串、null、undefined 筛选值会省略；数值 0 不会被误删。缺失数据原样保留 null，不擅自补成 0。各函数不更名、不改写后端返回字段。

## 错误与取消请求

统一超时 15 秒；失败抛出 ApiError，含 message、status、code、data，供页面决定提示方式，不在调用层弹窗。找不到人物时 status 为 404，message 为后端的 `person not found`。网络故障时 status 为 null。取消请求保留 Axios 的取消错误。

```js
const controller = new AbortController()
getPersons({ name: '苏轼' }, { signal: controller.signal })
// 搜索条件变化或页面离开时，可 controller.abort() 取消旧请求。
```

未封装后端不存在的 /persons/search、上传、审核保存、任务进度、主题统计和时间折线接口。nlp.js 封装 POST /nlp/extract。最新 main 已接入 NLP 管线，但运行需要后端依赖及模型权重；PR #7 本地环境仍为空结果，不能视为模型效果验证。

## 只读联调检查

先运行本地 Flask 与 Vite，再在 frontend 目录执行 `npm run check:api`。检查脚本实际导入本目录的函数，通过 Vite 代理调用 13 个查询接口，并验证分页、人物搜索、返回结构和 404 错误。不会写入数据库。
