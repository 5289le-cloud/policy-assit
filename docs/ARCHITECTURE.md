# 架构与 API

## 模块与数据流

```text
浏览器：static/index.html、app.js、style.css
    ├── i18n.js + translations.json：界面语言
    └── 同源 HTTP 请求 + 访客 Cookie + 写操作 CSRF token
            ↓
server.py：Flask 路由、请求校验、安全响应头
    ├── backend.py：示例规则、核查记录、保存与文本导出
    │       └── policies.json：内置教学政策
    ├── documents.py：隔离解析、文章存储、关键词检索
    ├── document_reviews.py：所选原文的人工核查与摘要
    ├── ai_service.py：可选模型调用、来源校验与每日配额
    ├── localization.py：示例导出翻译
    └── SQLite：sessions / documents / ai_usage
```

`server.py` 以 Waitress 提供本地或通用托管入口。PythonAnywhere 通过 `pythonanywhere_wsgi.py` 导入 Flask 应用，由平台提供 WSGI 服务。`backend.py` 保留命令行兼容入口。

前端是 hash 路由的单页应用：`#home` 开始核查，`#profile` 确认背景，`#result/<id>` 核对，`#review/<id>` 摘要，`#saved` 已保存记录，`#help` 使用指南。上传文章与示例政策共用主流程，旧 `#documents` 路由返回首页文章入口。

## 规则与状态

内置毕业和交换场景由 `backend.evaluate()` 按固定规则计算。内置政策调整时，应同时检查 `policies.json`、规则代码、翻译词库及测试；仅修改政策文本不会自动改变计算逻辑。

上传文章由 `documents.search()` 根据英文词和中文双字组合进行匹配，按得分返回最多五段。每段选中的原文对应一个核查项，默认未做语义分析或多条件拆解。可选 AI 支持将用户选中的片段整理为多个条件草稿，用户编辑确认后保存；这不改变关键词检索算法。无匹配时可以浏览全文自行选择，匹配到片段也不代表覆盖了全部条件。

| 状态 | 含义 |
| --- | --- |
| `met` | 对照条件后标记满足，不表示已取得正式资格 |
| `unmet` | 对照条件后标记不满足，仍可核对例外 |
| `missing` | 缺少必要个人信息 |
| `unresolved` | 适用性、证据或判断仍待确认 |

文章核查中，服务端只有在原文已打开、适用范围已确认、个人情况与判断理由均非空时，才接受 `met` / `unmet`。这验证了记录流程的完整性，不能验证用户理由的真实性。没有个人情况时保留 `missing`。每次提交修改都创建新快照，不覆盖已有核查。

## 文件提取

- PDF 使用 `pypdf`，DOCX 读取 ZIP 内 `word/document.xml`，TXT 尝试 UTF-8 BOM、UTF-16 和 GB18030。
- 每段最多 700 字符，保留 PDF 页序号或文本位置；原文件不会持久保存。
- 解析在单独 Python 子进程中进行，超时 15 秒，CPU 限制 10 秒；Linux 地址空间上限 512 MiB，并遵守更低的已有限制。
- 子进程只记录退出状态，不将包含原文片段的 stderr 写入应用日志。上述限制不是通用的文件沙箱或病毒扫描。

## 接口约定

前端先 `GET /api/bootstrap` 建立匿名访客身份，并取得 `token` 和内置政策。后续请求保留 Cookie；所有写操作须设置 `X-CSRF-Token: <token>`。JSON 接口使用对象请求体，上传接口使用 `multipart/form-data` 的 `file` 字段。

除 bootstrap 和 health 外，所有 `/api/` 接口要求有效访客身份。不存在或不属于当前访客的记录返回 404。错误以 `{"error":"说明"}` 返回；常见状态包括 400 输入无效、401 身份缺失、403 CSRF 失败、413 请求过大、503 数据库不可用。

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/health` | 应用及数据库连通性 |
| GET | `/api/bootstrap` | 初始化访客身份、CSRF token 和示例政策 |
| POST | `/api/evaluate` | 计算并创建内置政策核查 |
| GET | `/api/reviews` | 列出当前访客已保存的核查 |
| GET | `/api/sessions/<id>` | 读取核查快照 |
| POST | `/api/sessions/<id>/open-source` | 标记来源已打开，请求体含 `source_id` |
| POST | `/api/sessions/<id>/save` | 保存核查，请求体为 `{}` |
| GET | `/api/sessions/<id>/export` | 文本导出；`?lang=en` 或 `?lang=zh-CN` |
| GET / POST | `/api/documents` | 列出文章 / 上传文件 |
| GET / DELETE | `/api/documents/<id>` | 读取提取文字 / 删除文章 |
| POST | `/api/documents/<id>/search` | 按 `question` 检索原文 |
| POST | `/api/documents/<id>/ai-draft` | 在 `consent: true` 时按 `question` 和 `passages` 生成条件草稿 |
| POST | `/api/documents/<id>/review` | 用 `question`、`background`、`passages` 创建文章核查 |
| POST | `/api/sessions/<id>/verify-document` | 提交人工核查并生成新的快照 |

文章核查的 `passages` 是文章提取结果中的零起始索引，不能使用显示的页码代替；须选 1–10 个互不重复的索引。检索接口会返回可直接使用的 `index`。

AI 草稿接口返回 `conditions` 与有效期一小时的 `draft_token`。创建核查时可同时提交编辑后的 `conditions`、原始 `draft_token` 和 `ai_confirmed: true`；服务端检查访客、文章、问题和片段列表匹配。未提供 `conditions` 时沿用手动流程。AI 条件引用的正文从文章读取，不能由客户端或模型改写。

人工核查提交格式如下，`checks` 的顺序和 ID 必须与已有核查一致：

```json
{
  "background": "与当前问题相关的背景",
  "scope_confirmed": true,
  "checks": [
    {
      "id": "article-0",
      "value": "我的具体情况",
      "status": "unresolved",
      "reason": "仍需获取书面审批结果"
    }
  ]
}
```

背景最多 3000 字，单项情况和理由各最多 1000 字。当前首页问题限制为 2–300 字。一般 JSON 请求上限 32 KiB，文章核查提交上限 128 KiB，文件上传请求允许 5 MiB 文件及额外表单开销。完整的可执行请求示例见 `tests/test_documents.py` 与 `tests/test_backend.py`。

## 存储与身份

`backend.connect()` 管理 SQLite 连接和 schema 迁移，应用启用 WAL 模式。`sessions` 保存快照 JSON、访客归属和保存标记；`documents` 保存文章 ID、访客归属、文件名、提取段落和创建时间。来源打开状态及保存标记可更新，重新评估或提交文章核查生成新的记录 ID。

来源原文随核查保留，因此修改内置政策或删除上传文章不会移除历史快照。旧无归属记录迁移为 `legacy-local`，不会交给新访客。

访客通过签名 Cookie 识别。生产模式使用 Secure、HttpOnly、SameSite=Lax Cookie，并检查可信域名。接口按归属访问，写操作验证 CSRF；页面资源按白名单提供，设置 CSP、`nosniff` 等响应头。这里没有注册、身份恢复或端到端加密，AI 接口有持久化每日次数限额，但其他接口没有完整的互联网滥用限流机制。

## 修改与验证

- 修改规则后运行单元/HTTP 测试，确认缺失、越界、适用范围与来源差异处理。
- 修改页面流程后运行浏览器测试，检查中文、英文、窄屏、表单保留和导出。
- 修改上传处理时同时检查格式限制、超时、访客隔离和无匹配流程。
- 新增发布所需文件时更新 `scripts/package_release.py` 白名单，避免本地存在但上传包缺失。
- `artifacts/` 为运行测试生成的文件，不作为仓库源码或发布依赖。
