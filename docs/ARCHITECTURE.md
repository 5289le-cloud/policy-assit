# 架构与 API

## 组成

```text
浏览器：原生 HTML / CSS / JavaScript，hash 路由，中文 / English
    ↓ 同源 HTTP + 匿名 Cookie + 写操作 CSRF
server.py：Flask 路由、校验、静态白名单、安全响应头
    ├── backend.py：内置规则、核查快照、保存与导出
    ├── documents.py：PDF / DOCX / TXT 隔离解析、存储、关键词检索
    ├── ai_service.py：模型请求、背景校验、问答、条件分析、调用配额
    ├── document_reviews.py：文章核查、用户确认、快照及导出
    ├── localization.py：示例导出翻译
    └── SQLite：sessions / documents / ai_answers / ai_usage
```

本地入口为 `server.py` / Waitress，启动时由 `local_config.py` 读取私有 `.env`。PythonAnywhere 从 `pythonanywhere_wsgi.py` 导入应用，不自动加载 `.env`。生产需要 HTTPS、固定签名密钥和可信域名。

前端路由：`#home`、`#profile`、`#result/<id>`、`#review/<id>`、`#saved`、`#help`。示例与文章共用四阶段导航，条件页按核查类型呈现不同交互。

## 两条主要数据流

### 示例规则

```text
问题 → 可选 /api/ai/sample（背景 + 引用回答）
     → 用户确认结构化背景 → /api/evaluate（确定性规则）
     → 查看条件与来源 → 保存 / 导出
```

`policies.json` 保存虚构政策。`backend.evaluate()` 校验范围及字段，计算毕业或交换结果。若传 `answer_id`，后端验证回答属于相同访客、问题及 `sample:<kind>` 后附入快照。AI 不替代数值规则。

### AI 文章核查

```text
上传 /api/documents → 提取文字并存储
问题 → /ai-answer → 问题理解、背景、带引用回答，存入 ai_answers
确认背景 → /review（automatic_evidence + ai_assess + consent）
         → 读取已保存回答的真实引用 → 模型逐项核查
         → 保存带 AI 建议的初始快照
用户编辑 / 确认 → /verify-document → 新摘要快照 → /save 或 /export
```

初始核查中的 `ai_suggested_status` 与确认后 `status` 分开。模型不把来源标成已打开，也不自动确认适用范围或用户判断。

## 确认与状态

| 字段 | 含义 |
| --- | --- |
| `status` | `met`、`unmet`、`missing`、`unresolved`；未确认的确定性 AI 建议不会直接变成正式核查状态 |
| `ai_suggested_status` | 模型最初给出的逐项建议，保留用于对照 |
| `user_confirmed` | 用户明确确认该卡片内容 |
| `pending_status` | 尚未确认的满足／不满足建议；核查状态保留待确认（缺个人情况时为未提供） |
| `ai_reviewed` | AI 核查全部卡片是否已由用户确认，不代表全部满足 |
| `scope_confirmed` | 用户是否确认材料适用范围，独立于逐项判断 |
| `opened_sources` | 来源打开记录，不代表独立认证 |

前端编辑卡片取消该项确认，编辑背景取消全部确认。用户确认时服务端检查对应状态及必填情况／理由。AI 核查无需逐条打开来源即可确认；手动核查的满足／不满足仍要求打开来源、确认范围并提供依据。

生成摘要允许保留未确认项。每次提交创建新 ID；保存标记和来源打开状态可在原快照更新。不能把同一文稿的旧 AI 回答绑定到不同问题或其他访客。

## 接口

先 `GET /api/bootstrap` 取得 Cookie、CSRF `token`、内置政策和 AI 是否配置。除 bootstrap / health 外的 API 要求有效访客身份；写操作提供 `X-CSRF-Token`。上传使用 multipart `file`，其余写操作使用 JSON 对象。

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/health` | 应用及数据库健康 |
| GET | `/api/bootstrap` | 身份初始化、CSRF、政策、AI 状态 |
| POST | `/api/ai/sample` | `question`、`kind`、`consent:true`，示例问答与背景提取 |
| POST | `/api/evaluate` | 规则计算；可附 `answer_id` |
| GET | `/api/reviews` | 当前访客已保存记录 |
| GET | `/api/sessions/<id>` | 核查快照 |
| POST | `/api/sessions/<id>/open-source` | `source_id` 标记已打开 |
| POST | `/api/sessions/<id>/save` | 保存，请求体 `{}` |
| GET | `/api/sessions/<id>/export` | 文本导出，支持 `?lang=en` |
| GET / POST | `/api/documents` | 列出文章 / 上传 |
| GET / DELETE | `/api/documents/<id>` | 读取 / 删除文章 |
| POST | `/api/documents/<id>/search` | 关键词检索 |
| POST | `/api/documents/<id>/ai-answer` | `question`、`consent:true`，返回回答和 ID |
| POST | `/api/documents/<id>/ai-draft` | 手动模式的可编辑条件草稿 |
| POST | `/api/documents/<id>/review` | 创建文章核查，AI 模式见下方 |
| POST | `/api/sessions/<id>/verify-document` | 提交修改与确认，生成新摘要快照 |

AI 文章创建请求：

```json
{
  "question": "与已保存回答完全一致的问题",
  "background": "用户已确认的背景",
  "answer_id": "前一步的回答 ID",
  "automatic_evidence": true,
  "ai_assess": true,
  "consent": true
}
```

自动来源从服务器读取，不信任客户端传入的片段。无有效引用时不创建核查。手动模式改用 `passages:[0,1]`，须为 1–10 个不重复的零起始索引，不能用显示页码代替。

用户确认请求（ID 与顺序必须对应已有检查项）：

```json
{
  "background": "用户确认的背景",
  "scope_confirmed": false,
  "checks": [
    {
      "id": "condition-0",
      "value": "已有32学分",
      "status": "met",
      "reason": "32达到原文要求的30学分",
      "confirmed": true
    }
  ]
}
```

AI 手动草稿返回 `conditions` 和 `draft_token`，提交时带 `ai_confirmed:true`。凭证有效期一小时，绑定访客、文稿、问题和所选索引；后台验证引用，允许用户编辑描述。

常见错误：400 输入／AI 无效，401 身份缺失，403 CSRF 失败，404 不存在或无归属记录，413 请求过大，503 数据库不可用。响应为 `{"error":"说明"}`，不返回密钥或服务商原始错误内容。

## 输入、上下文与输出限制

- 首页问题 2–300 字；背景最多 3000 字；每项情况和理由各最多 1000 字。
- 一般 JSON 请求上限 32 KiB；文章核查提交上限 128 KiB。
- 上传最多 5 MiB、40 页 PDF、150,000 字符，长段落切分为最多 700 字符；每身份最多 10 篇。
- AI 问答最多 24,000 字符 / 80 段，长文用关键词及邻近段落筛选，明确标记部分分析；非向量检索。
- 最多 8 个回答点、每点 1–5 个引用；自动核查使用所有已引用片段，最多 40 个。
- AI 条件清单最多 10 项；模型输出上限 2000 token，响应体上限 128 KiB。

文档解析在子进程中运行，有 15 秒超时及平台资源限制。解析结果按页或段落定位，但复杂版式仍可能丢失信息。限制不是通用文件沙箱。

## 模型校验与失败处理

`request_json()` 统一调用兼容接口，不自动重试，禁止重定向。错误区分访问权限、限流、连接、超时、输出截断、格式或引用校验失败。

`validate_ai_background()` 只校验模型提取结果，不用规则提取个人背景。接受概括与原句配对；不可靠项舍弃并设置 `background_needs_review`，不让局部背景错误阻断有效问答。引用索引仍严格校验。

`assess_conditions()` 使用已确认背景、原有回答及真实引用，再生成条件判断。确定性建议缺少可对应个人原句时降为待确认。校验不等于证明语义正确，所有判断保持可编辑。

## 存储与维护

SQLite 使用 WAL。`sessions` 保存快照 JSON、访客归属和保存标记；`documents` 保存提取文字；`ai_answers` 保存按访客、文稿／示例、问题绑定的回答；`ai_usage` 按 UTC 日期计次。

删除文章同时移除独立 AI 回答，但核查快照保留引用和问答。旧无归属数据保留为 `legacy-local`，不分配给新访客。签名 Cookie 隔离访客，不能跨浏览器恢复；不存在账号登录或端到端加密。

新增发布文件须进入 `scripts/package_release.py` 白名单。修改逻辑运行后端测试，修改交互运行两套浏览器测试。测试数据库、密钥和浏览器产物不进入仓库或发布包。
