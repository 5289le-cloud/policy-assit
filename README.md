# Policy-Assist

**把复杂的政策，变成清晰的下一步。**

Policy-Assist 是一个用于 HCI 课程演示的政策与文章核查工作台。用户从同一个“开始核查”入口选择示例政策或自己的文章，提出问题、确认背景、核对原文，最后保存和导出带有依据的核查记录。

界面支持中文与 English，采用原生 HTML/CSS/JavaScript，后端使用 Flask、Waitress 和 SQLite。无需前端构建工具。手动核查无需 AI API Key；可选 AI 条件整理需配置模型服务。

> 内置政策、学生信息和体验文档均为教学示例，不代表学校的真实规定。上传文章采用关键词检索与人工辅助核查，可选择让 AI 整理条件草稿，但不会自动判断申请资格。

## 快速运行

推荐 **Python 3.13**，当前验证环境为 macOS 与 Linux/PythonAnywhere。文档解析子进程使用 Unix `resource` 模块；Windows 请使用 WSL。

有仓库访问权限的用户可先克隆代码（仓库名为 `policy-assit`）：

```bash
git clone https://github.com/5289le-cloud/policy-assit.git
cd policy-assit
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python server.py --port 8765
```

如已下载并解压源码，直接在项目根目录执行创建虚拟环境之后的命令即可。打开 [http://127.0.0.1:8765](http://127.0.0.1:8765)，按 `Ctrl+C` 停止服务。端口占用时可改为 `--port 8766`。

## 两种材料，同一个核查流程

```text
开始核查 → 选择材料并提出问题 → 确认背景与依据 → 核对条件和原文 → 保存、重开、导出
```

| 材料来源 | 如何处理 | 需要用户完成的部分 |
| --- | --- | --- |
| 示例政策 | 对毕业要求、海外交换资格执行预设规则，展示条件状态及关联来源 | 确认学生背景，核对来源、例外及尚未确定的条件 |
| 我自己的文章 | 提取文字，按关键词找原文；用户选择 1–10 段作为核查依据 | 填写背景，逐项打开原文、确认适用范围、填写个人情况和判断理由 |

两种方式均支持保存核查、重新打开、文本导出及浏览器“打印 / 保存 PDF”。编辑背景或修改文章核查会生成新记录，保留原有快照。

### 体验内置示例

在首页点击毕业或交换示例卡片，确认问题后开始核查。毕业示例演示学分、必修课与毕业项目；交换示例演示 GPA、语言成绩、来源差异与待确认事项。

缺失信息不会自动通过：需要补充信息，或明确确认继续不完整核查。政策适用范围不符、语言豁免未获书面确认、来源要求不一致时，会保留待确认状态。

### 上传自己的文章

1. 在首页选择 **我自己的文章**，选择文件或已上传文章。
2. 输入问题，点击 **开始核查**；上传和检索在这一步完成。
3. 阅读匹配原文，必要时点击 **浏览全文选择依据**，选择 1–10 段并填写背景。
4. 逐项打开原文，填写个人情况、核查状态和判断依据，确认材料适用于当前问题。
5. 生成核查摘要，保存记录或导出。

可直接上传 [校园创新项目申请指南](examples/校园创新项目申请指南_上传示例.txt)，输入：

> 负责人最近一学期绩点 2.9，有指导教师推荐信，是否满足成绩要求？

更多练习见 [示例文档使用说明](examples/示例文档使用说明.txt)。该指南是虚构案例，其中“可以申请成绩例外”不等于“例外已经获批”。

| 上传限制 | 当前实现 |
| --- | --- |
| 文件类型 | 文字型 PDF、DOCX、TXT |
| 单文件大小 | 最多 5 MiB（界面显示为 5 MB） |
| PDF 页数 | 最多 40 页；不支持密码保护的 PDF |
| 提取文字 | 最多 150,000 字符；长段落按最多 700 字符切片 |
| 存储数量 | 每个浏览器身份最多 10 篇文章，可删除后继续上传 |
| 检索结果 | 最多 5 段关键词匹配结果；支持浏览全部提取文字 |

扫描件和图片需先 OCR，旧版 DOC 需转换为 DOCX。复杂表格、分栏、公式可能提取不完整，请保留原文件核对。界面的 PDF 页序号指文件页序；TXT 的段落位置实际对应原文件行号，DOCX 对应提取的段落序号。

## 界面与语言

深绿与奶油白的工作台通过四步路线、当前步骤和已完成步骤帮助用户定位进度。材料选择、文章上传与问题输入集中在首页，没有独立的上传审查流程。

中文 / English 切换会保留当前表单输入。用户上传的原文、背景和理由不自动翻译；内置政策的英文参考译文保留中文原文入口。键盘焦点、Escape 关闭来源弹窗、窄屏布局、减弱动画和打印样式均有对应实现。

## 数据保存与使用边界

- 本地默认使用 `data/policy.db`。浏览器通过匿名 Cookie 访问自己的记录和文章，没有注册账号或跨设备同步。
- Cookie 默认有效期 180 天，并随访问续期。清除 Cookie、换浏览器或结束无痕会话会失去原身份；分享记录链接不会授权他人查看。
- 仅存储文章文件名与提取文字，不存储上传的原始文件，默认不向第三方 AI 发送内容；启用 AI 后，仅在用户明确同意并点击生成时发送问题和所选原文，不发送个人背景。站点运营者可访问服务器数据库。
- 删除文章不会删除核查记录中的来源快照。重要结果应另行导出。
- 保留数据库和签名密钥才能维持原访客访问。本地及 PythonAnywhere 自动生成的密钥位于数据库同目录的 `session.secret`；Render 使用配置的 `SECRET_KEY`。
- 本项目适合课程演示与小规模试用。未实现官方政策同步、OCR、语义问答、自动规则抽取、用户账号及协作审批。

## 检查与测试

单元及 HTTP 测试使用隔离数据库：

```bash
.venv/bin/python -m unittest discover -s tests -q
```

浏览器端到端测试需安装 Chrome，并允许启动本机服务：

```bash
.venv/bin/python tests/browser_smoke.py
```

默认 Chrome 路径为 macOS 的应用目录；其他环境通过 `CHROME_BIN` 指定可执行文件。测试会创建隔离浏览器配置和数据库，覆盖示例核查、文章上传核查、保存重开、访客隔离、中英文切换及手机布局，截图和打印文件输出到被忽略的 `artifacts/`。

## 部署与项目结构

- [部署总览](DEPLOY.md)：本地验证、配置项、发布包和上线验收。
- [PythonAnywhere 部署](DEPLOY_PYTHONANYWHERE.md)：首次设置、已有网站更新和常见错误。
- [AI 接入配置](docs/AI_SETUP.md)：服务商配置、发送范围、调用限额和验证。
- [架构与 API](docs/ARCHITECTURE.md)：模块职责、请求流程、状态和存储。

```text
server.py                  Flask 路由、身份校验、Waitress 入口
backend.py                 内置规则、SQLite 核查快照与导出
policies.json              内置教学政策
documents.py              文件文字提取、文章存储与关键词检索
document_reviews.py       上传文章的人工核查与快照
ai_service.py              可选模型调用、条件校验与每日配额
localization.py            导出翻译
static/                    页面、样式、交互和中英文文案
pythonanywhere_wsgi.py     PythonAnywhere WSGI 入口
render.yaml                可选 Render 演示配置
examples/                  可上传的虚构文档与体验步骤
tests/                     单元、HTTP 与浏览器测试
scripts/                   发布包生成与旧记录导出
```

生成可上传的源码包：

```bash
.venv/bin/python scripts/package_release.py
```

输出 `dist/policy-assist-deploy.zip`，包括源代码、说明、测试和示例文档，不包含数据库、密钥、虚拟环境或浏览器测试产物。GitHub 更新不会自动完成 PythonAnywhere 的上传和 Reload。

## 可选 AI 辅助核查

**已实现模型接口与交互流程，默认关闭；真实服务商接入待配置验证。** 在确认背景页选择原文、同意发送给页面显示的 AI 服务后，可生成条件草稿，查看引用、编辑描述、取消条件，再确认进入逐项核查。

AI 只分析所选片段，不发送个人背景，不自动判断资格。每条建议必须引用所选原文，引用正文由服务器读取；用户仍需核对条件、例外与可能遗漏的内容。调用失败或未配置时，原有手动流程可继续使用。

后端支持可配置的 Chat Completions 兼容接口，含服务端密钥、20 秒请求超时、每日访客与整站调用次数限制。使用本地模拟模型验证接口和浏览器流程，不代表已验证真实模型质量或产生了付费调用。详见 [AI 接入配置](docs/AI_SETUP.md)。

后续可继续评估语义检索与解释追问；目前没有向量数据库，也不提供正式资格判定。

## English overview

Policy-Assist is a bilingual evidence-based review workspace for an HCI coursework demo. Start with built-in graduation/exchange policies or upload a text PDF, DOCX or TXT file, confirm your background, inspect source passages, and save/export a review.

Built-in examples use deterministic rules. Uploaded documents use keyword retrieval and guided manual assessment, not automatic eligibility decisions. Optional AI can draft editable condition checklists from selected passages after explicit consent; manual review works without an AI service. Records are scoped to an anonymous browser cookie and stored in SQLite; there is no account login or cross-device recovery. Preserve the database and signing key, and export important records.

Use Python 3.13 on macOS/Linux (WSL on Windows), install `requirements.txt`, then run `python server.py --port 8765` inside the virtual environment. See the deployment and architecture links above for configuration and maintenance.

The optional Chat Completions integration is implemented and disabled by default. Configure the provider URL, model and server-side key to enable it. Local simulated-model tests cover the integration; live-provider quality, connectivity and costs have not yet been validated. Source citations, editable drafts, explicit confirmation and a manual fallback remain part of the workflow. Semantic retrieval and automatic eligibility decisions are not implemented.
