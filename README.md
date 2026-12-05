# Policy-Assist

基于 HCI Assignment 2 报告实现的学业政策核查应用，可本地运行或部署到 Render。包含毕业要求与海外交换两个场景，支持背景确认、条件判断、原文核对、来源差异比较、记录保存重开及导出。

An academic policy review application based on the HCI Assignment 2 report, supporting local use and Render deployment. It covers graduation requirements and overseas exchange eligibility, with profile confirmation, requirement checks, source inspection and comparison, saved reviews, and exports.

**政策和默认学生信息均为教学示例，不构成官方资格决定。** 本版本使用确定性规则，不调用大语言模型或外部政策服务。

**Policies and default student details are illustrative examples, not official eligibility decisions.** This version uses deterministic rules without calling a large language model or an external policy service.

## 1. 启动 / Getting started

需要 Python 3.10+。服务端使用 Flask 与 Waitress；前端无需构建工具。在项目目录中运行：

Requires Python 3.10+. The server uses Flask and Waitress; no frontend build tools are needed. Run from the project directory:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python server.py --port 8765
```

浏览器访问 [http://127.0.0.1:8765](http://127.0.0.1:8765)。终端按 `Ctrl+C` 停止。默认只监听本机地址；云端启动时使用平台提供的端口。

Open [http://127.0.0.1:8765](http://127.0.0.1:8765) in your browser. Press `Ctrl+C` in the terminal to stop the service. By default it listens on loopback; cloud deployment uses the platform-provided port.

## 2. 语言切换与存储 / Language switching and storage

页面右上角的 **中文 / English** 可即时切换界面语言，来源弹窗内也提供相同按钮。语言偏好保存在当前浏览器，刷新后继续生效。切换时不重建页面，因此未提交的表单、缺失信息确认、展开状态和当前记录均保留。

Use **中文 / English** in the top-right corner to switch languages instantly. The same controls are available inside source dialogs. Your preference is stored in the browser and survives a refresh. Switching does not rebuild the page, so unsent form values, missing-information acknowledgements, expanded sections, and the current review are preserved.

导航、表单、条件状态、生成结论、来源元数据、提示、日期和导出均支持双语。示例问题按当前语言填入；用户自己输入的问题不自动翻译。英文来源段落明确标为参考译文，可展开查看中文原文；英文文本和 PDF 导出同时保留中文原文。切换语言不会更改政策门槛、原始数据或已保存快照。

Navigation, forms, requirement statuses, conclusions, source metadata, messages, dates, and exports support both languages. Example questions follow the selected language; user-authored questions are not automatically translated. English source passages are labelled as reference translations, with expandable Chinese originals. English text and PDF exports also retain the Chinese originals. Switching languages never changes policy thresholds, original data, or saved snapshots.

本地记录存储在 `data/policy.db`，免费 Render 配置临时存储在 `/tmp/policy-assist/policy.db`，可用 `POLICY_ASSIST_DB` 指定路径。记录按匿名浏览器 Cookie 隔离：正常刷新可保留；免费部署在休眠、重启或重新部署后清空记录，本地运行不受此限制。清除 Cookie、换设备或结束无痕会话则无法恢复原身份。Cookie 默认有效期 180 天并随访问续期。本地签名密钥保存在 `data/session.secret`，生产环境使用持久的 `SECRET_KEY`。数据库和密钥均不要上传到 GitHub。备份可使用 SQLite backup API，或停止服务并确认 WAL 已合并后复制数据库。

Local records use `data/policy.db`; the free Render deployment uses temporary storage at `/tmp/policy-assist/policy.db`. Override the path with `POLICY_ASSIST_DB`. Anonymous browser cookies isolate records. Normal refreshes preserve access. Free Render spin-downs, restarts and redeploys clear records; local storage is unaffected. Also, clearing cookies, changing devices or ending a private session loses the identity. Cookies last 180 days and renew on visits. The local signing key is stored in `data/session.secret`; production uses a persistent `SECRET_KEY`. Never upload databases or keys to GitHub. Use the SQLite backup API, or stop the service and confirm WAL checkpointing before copying the database.

## 3. 三个任务流程 / Three task flows

### 简单任务：识别适用要求 / Simple: identify applicable requirements

在首页输入毕业问题，或选择示例卡片后提交；确认专业、学位和入学年份；查看个性化临时结果。

Enter a graduation question on the home page, or select an example and submit it. Confirm your programme, degree, and intake year, then read the personalised provisional result.

### 中等任务：检查例外与证据 / Moderate: inspect exceptions and evidence

展开例外卡片，点击条件下方的来源按钮，核对原文、文件名、发布单位、版本、生效日期和适用范围。关闭面板后查看来源的已打开状态。

Expand an exception card and select a source button below a requirement. Check the original passage, filename, issuing office, version, effective date, and scope. Close the panel to see the source's opened status.

### 复杂任务：整合并保存交换核查 / Complex: consolidate and save an exchange review

选择交换示例，补充缺失写作分数或主动确认继续不完整核查；并排比较校级和接收院校要求；在摘要中保留未决项，保存并从记录库重开。

Select the exchange example. Supply the missing writing score or explicitly acknowledge an incomplete review. Compare university and host requirements side by side, retain open issues in the summary, save the review, and reopen it from the library.

毕业示例默认毕业项目尚未确认；交换示例默认写作分数未提供。这些预设用于演示缺失信息处理，不会把未填信息自动当作通过。

The graduation example starts with an unconfirmed final project; the exchange example starts with a missing writing score. These defaults demonstrate missing-information handling without treating absent information as a pass.

“编辑背景”会保留问题并生成新的核查记录，不覆盖原有已保存快照。文本导出包含背景、条件、未决项和完整原文；“打印 / 保存 PDF”调用浏览器打印对话框，打印样式包含全部来源。

“Edit profile” keeps the question and creates a new review without overwriting previously saved snapshots. Text exports contain the profile, requirements, open issues, and complete source passages. “Print / Save PDF” opens the browser print dialog, using a print layout that includes all sources.

## 4. 设计与实现 / Design and implementation

```text
浏览器 / Browser: static/index.html + app.js + style.css
    ├── 双语界面 / Bilingual UI: i18n.js + translations.json
    ↓ 同源 JSON HTTP / Same-origin JSON HTTP
Flask + Waitress: server.py
    ├── 访客身份与权限 / Visitor identity and authorisation
    ├── backend.py: 业务与存储 / Business rules and storage
    ├── 规则与适用范围 / Rules and scope checks
    ├── policies.json: 4 份示例政策 / 4 sample policies
    ├── localization.py: 导出翻译 / Export translations
    └── SQLite sessions: 快照、来源状态、保存标记
                         Snapshots, source states, saved flags
```

### 前端与双语 / Frontend and localisation

前端采用原生 HTML/CSS/JavaScript 与 hash 路由。桌面为主，同时适配窄屏，无需 CDN、网络字体和第三方包。

The frontend uses plain HTML, CSS, and JavaScript with hash-based routing. It prioritises desktop use while adapting to narrow screens, without CDNs, web fonts, or third-party packages.

`static/translations.json` 集中管理人工编写的双语文案；`static/i18n.js` 只更新显示文字与可访问标签，不修改表单值。后端 `localization.py` 复用同一词库生成英文导出。导出接口加上 `?lang=en` 返回英文摘要；默认或 `?lang=zh-CN` 返回中文。

`static/translations.json` centralises human-written translations. `static/i18n.js` updates display text and accessible labels without changing form values. The backend's `localization.py` reuses the same catalogue for English exports. Add `?lang=en` to the export endpoint for English; the default and `?lang=zh-CN` return Chinese.

### 交互与无障碍 / Interaction and accessibility

绿色按钮和侧栏提供一致导航；四种条件状态同时使用文字和符号。原生 `dialog` 支持 Escape 关闭、焦点限制与键盘操作。界面提供跳转主内容链接、焦点样式、错误提示、减弱动画模式和打印布局。

Green buttons and the sidebar provide consistent navigation. All four requirement statuses use text and symbols. Native `dialog` elements support Escape dismissal, focus containment, and keyboard operation. The interface includes a skip link, visible focus styles, error messages, reduced-motion support, and print layouts.

### 业务规则与证据 / Business rules and evidence

后端复核输入的数值类型、范围、缺失确认以及来源归属，不能通过绕过前端把缺失项标为满足。每条条件关联政策来源 ID；核查快照包含当时完整政策内容，即使后续修改 `policies.json`，历史记录也保留其依据。

The backend validates numeric types, ranges, missing-information acknowledgements, and source ownership. Bypassing the frontend cannot turn missing information into a met condition. Each requirement references source IDs, and snapshots retain the complete policy content used at the time, even if `policies.json` changes later.

| 状态 / Status | 含义 / Meaning |
| --- | --- |
| `met` — 满足 / Met | 已提供信息达到示例要求，不代表官方批准。 / Supplied information meets the example requirement; this is not official approval. |
| `unmet` — 不满足 / Not met | 已提供信息未达到适用的示例要求。 / Supplied information does not meet the applicable example requirement. |
| `missing` — 未提供 / Not provided | 缺少判断所需信息。 / Information needed for the check is missing. |
| `unresolved` — 待确认 / Unresolved | 适用范围、来源差异或其他条件仍需确认。 / Scope, source differences, or other conditions still need confirmation. |

背景不在覆盖范围内时，不输出确定的不满足结论。交换场景按接收院校的单项 6.5 作临时对照，同时保留差异与适用性待确认；日期新旧不会自动消除冲突。语言豁免需接收院校书面确认。

Out-of-scope profiles do not receive a definitive failure conclusion. Exchange checks provisionally use the host's component threshold of 6.5 while keeping the discrepancy and applicability unresolved. Publication dates do not automatically resolve a conflict. Language exemptions require written host confirmation.

### 本机服务边界 / Local service boundary

修改接口使用与当前访客绑定的 CSRF token；所有记录接口均检查归属。静态资源按白名单提供，并启用 CSP 和 `nosniff`。生产模式使用 Secure、HttpOnly、SameSite Cookie 和可信域名限制。当前支持多个匿名浏览器隔离使用，适合课程演示及小规模试用；SQLite 部署保持单实例。

Mutation endpoints use a visitor-bound CSRF token, and every review endpoint checks ownership. Static resources are allowlisted with CSP and `nosniff`. Production uses Secure, HttpOnly, SameSite cookies and trusted host restrictions. Multiple anonymous browsers can use isolated reviews for coursework demos and small trials; keep the SQLite deployment to a single instance.

## 5. 接口 / API

| 方法 / Method | 路径 / Path | 用途 / Purpose |
| --- | --- | --- |
| GET | `/api/health` | 健康检查 / Health check |
| GET | `/api/bootstrap` | 初始化 token 与示例政策 / Load the token and sample policies |
| POST | `/api/evaluate` | 校验背景、生成并持久化核查快照 / Validate the profile and create a persistent review snapshot |
| GET | `/api/sessions/{id}` | 读取核查 / Retrieve a review |
| POST | `/api/sessions/{id}/open-source` | 记录来源打开动作 / Record a source view |
| POST | `/api/sessions/{id}/save` | 加入已保存列表 / Add a review to the saved list |
| GET | `/api/reviews` | 获取已保存列表 / List saved reviews |
| GET | `/api/sessions/{id}/export` | 下载完整文本摘要，可指定 `lang` / Download a complete text summary, with optional `lang` |

POST 请求需携带 `X-CSRF-Token`，内容为 JSON。保留签名密钥时，正常重启不会更换访客身份；Cookie 或密钥失效后需刷新以建立新身份。

POST requests require the `X-CSRF-Token` header and a JSON body. A normal restart preserves visitor identities if the signing key remains unchanged. If a cookie or key becomes invalid, refresh to establish a new identity.

## 6. 验证 / Testing

### 业务规则与 HTTP 集成测试 / Business rules and HTTP integration tests

```sh
.venv/bin/python -m unittest discover -s tests -v
```

覆盖毕业条件、缺失写作分数、明确确认、语言豁免、政策范围、分数差异、输入校验、保存重开、双语导出、旧快照保留、CSRF、来源归属和语言资源。

Tests cover graduation conditions, missing writing scores, explicit acknowledgement, language exemptions, policy scope, score discrepancies, input validation, saving and reopening, bilingual exports, snapshot preservation, CSRF, source ownership, and language resources.

### 浏览器端到端测试 / Browser end-to-end tests

使用本机 Chrome 和已安装的服务端依赖，不需要额外的浏览器自动化包：

Uses installed Chrome and the server dependencies; no additional browser automation package is required:

```sh
.venv/bin/python tests/browser_smoke.py
```

默认使用 macOS 的 `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`，可通过 `CHROME_BIN` 更改。测试创建独立浏览器配置和临时数据库，结束后关闭测试进程，不改动正式记录。截图和测试导出 PDF 写入 `artifacts/`。

The default browser is `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome` on macOS. Override it with `CHROME_BIN`. Tests create an isolated browser profile and temporary database, close their processes on completion, and leave application records untouched. Screenshots and test-generated PDFs are written to `artifacts/`.

测试包含完整任务流程、缺失信息阻止提交、原文对照、保存、后端重启恢复、移动端布局和未捕获 JavaScript 错误检查。双语测试还会逐页检查英文文案覆盖、表单与确认状态保留、弹窗切换、中文原文保留、英文导出、用户问题保持原样，以及语言偏好的刷新恢复。

Tests exercise complete task flows, blocked submission for unacknowledged missing information, source comparison, saving, recovery after a backend restart, mobile layouts, and uncaught JavaScript errors. Bilingual checks also cover English text across pages, preserved form values and acknowledgements, switching inside dialogs, retained Chinese originals, English exports, unchanged user questions, and language preference persistence after a refresh.

## 7. 与报告的对应 / Report traceability

| 报告重点 / Finding | 实现 / Implementation |
| --- | --- |
| F1 / H11 引用可发现性 / Citation discoverability | 带文件图标和完整标题的按钮、可访问名称、已打开反馈。 / Labelled source buttons with document icons, accessible names, and opened-state feedback. |
| F2 / H8 摘要入口 / Summary access | 条件页面右侧未决清单旁直接进入摘要。 / Direct summary access beside the open-issues checklist on desktop. |
| H5 缺失分数 / Missing scores | 前后端阻止未确认缺失项；缺失不会判为满足。 / Frontend and backend require acknowledgement of missing details; missing never means met. |
| H9 来源差异 / Source discrepancies | 双栏原文、完整元数据、临时采用门槛及人工确认路径。 / Side-by-side sources, full metadata, the provisional threshold, and a human-confirmation path. |
| H1 状态反馈 / System status | 提交中、来源打开进度、四种条件状态、生成时间、保存结果。 / Submission feedback, source-view progress, four statuses, timestamps, and save feedback. |
| H3 / H6 修改背景 / Profile editing | 背景摘要、编辑入口、保留问题及旧记录。 / Profile summary and editing, with the question and earlier records preserved. |
| H12 非标准学生 / Non-standard profiles | 其他学位和专业路径、适用性待确认、条件语言豁免。 / Other degree and programme options, unresolved applicability, and conditional language exemptions. |
| 保存与导出 / Saving and exporting | SQLite 跨重启保存、TXT 导出、浏览器 PDF 打印。 / SQLite persistence across restarts, TXT export, and browser PDF printing. |

## 8. 在线部署 / Online deployment

逐步操作见 [DEPLOY.md](DEPLOY.md)。`render.yaml` 配置免费 Python 服务、临时 SQLite 存储、随机签名密钥和健康检查。免费额度内 $0；休眠、重启和重新部署会清空记录，请及时导出。配置文件本身不会创建云服务，也不会产生费用。

Follow [DEPLOY.md](DEPLOY.md). `render.yaml` configures a Free Python service, temporary SQLite storage, a random signing key, and health checks. It costs $0 within included usage; spin-downs, restarts and redeploys clear records, so export important results. The configuration file alone creates no cloud service and incurs no charges.

发布包可用 `.venv/bin/python scripts/package_release.py` 生成。旧单用户记录迁移后保留为 `legacy-local`，不向任何新访客公开；可以用 `.venv/bin/python scripts/export_legacy.py` 在本机导出。

Build a source-only release with `.venv/bin/python scripts/package_release.py`. Migrated single-user records remain under `legacy-local` and are not exposed to any new visitor. Export them locally with `.venv/bin/python scripts/export_legacy.py`.

新增测试覆盖访客隔离、伪造 Cookie、跨访客 CSRF、并发保存、旧数据迁移和生产 Cookie 配置。浏览器测试使用独立无痕上下文验证真实隔离。

Additional tests cover visitor isolation, forged cookies, cross-visitor CSRF, concurrent saving, legacy migration, and production cookie configuration. Browser tests verify isolation with a separate incognito context.

## 9. 当前边界 / Current limitations

当前未实现官方政策抓取、任意文档上传与解析、自由领域问答、官方资格判定、账号权限、多用户协作和实时通知。政策数值遵循现有 `policies.json` 示例，而非真实学校规定。

This version does not implement official policy ingestion, arbitrary document upload and parsing, open-domain question answering, official eligibility decisions, account permissions, multi-user collaboration, or live notices. Policy values follow the examples in `policies.json`, not actual university regulations.

未进行屏幕阅读器实机评估，不宣称完整 WCAG 合规。

No evaluation with an actual screen reader has been performed, and full WCAG compliance is not claimed.
