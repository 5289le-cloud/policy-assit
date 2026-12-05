# Policy-Assist

**把问题、条件和证据放在一起，让每一步判断都可以核对。**

Policy-Assist 是一个面向 HCI 课程演示的双语政策核查工作台。你可以体验内置的毕业／交换政策，也可以上传自己的文章，让 AI 找到相关原文、提取背景、逐项分析，再由你修改和确认结果。

采用 Flask、Waitress、SQLite 与原生 HTML/CSS/JavaScript，无需前端构建。支持中文 / English、手机布局、保存重开、文本导出与打印。AI 可选；未配置模型时仍能使用示例规则和文章手动核查。

> 内置政策和示例文章均为虚构教学材料。AI 建议、规则结果和用户确认都不等于学校或机构的正式资格认定。

## 两个入口，四个阶段

**提出问题 → 确认背景 → 核对条件与证据 → 保存核查**

| 阶段 | 示例政策：毕业／交换 | 自己的文章：AI 辅助核查 |
| --- | --- | --- |
| 提出问题 | 使用示例问题或自行输入，依据内置教学政策 | 上传 PDF、DOCX 或 TXT，输入具体问题 |
| 确认背景 | AI 可提取学位、专业、年份、学分与成绩，预填表单 | AI 理解问题、查找并引用原文、提取背景；不用手选段落或重复输入 |
| 条件与证据 | 固定规则对照学分、课程、GPA 和语言门槛，AI 辅助解释 | AI 沿用已找到的要求，逐项预填个人情况、初步判断与理由；可编辑并确认 |
| 保存核查 | 保存规则结果、来源、例外和待确认事项 | 保存 AI 建议、用户修改、确认状态和原文；未确认内容保留待确认标记 |

**区别在于判断方式：示例使用确定性规则，上传文章使用 AI 根据文稿进行条件分析。** 示例入口不会因为开启 AI 而改用模型计算数值规则。

### AI 文章流程

1. 首页选择「我自己的文章」，选择文件或已上传文章，输入问题。
2. 勾选「使用 AI 提取背景并依据原文回答」，同意将问题及相应文字发送给配置的模型服务。
3. 点击「开始核查」。AI 展示问题理解、原文引用和背景；核对预填内容，补充缺失信息。
4. 点击「确认背景并让 AI 逐项核查」。此步骤会将**确认后的背景**与前一步回答、引用原文一起发送给模型，产生一次额外调用。
5. 在条件卡片中查看或修改个人情况、判断和理由。点击「确认此项判断」，或「确认全部判断」。原文按需展开，不强制逐条点击。
6. 点击「生成核查摘要」，再选择保存、导出文本或打印。未确认项也可以进入摘要。

修改某项内容会撤销该项确认；修改背景会撤销全部确认。确认「未提供」表示认可信息缺口，不表示满足条件。判断确认与适用范围确认分别记录，也不会自动获得官方认证。

### 示例与手动模式

- **毕业示例**：学分、研究方法必修课、毕业项目及政策适用范围。
- **交换示例**：GPA、雅思总分与单项、来源门槛差异、豁免和申请窗口等未决事项。
- **不启用 AI 的文章流程**：关键词检索，手动选择 1–10 段依据，填写背景与判断；标记满足／不满足前需打开来源、确认适用范围并填写依据。还可单独选择 AI 条件草稿功能。

详细操作与演示脚本见 [使用指南](docs/USER_GUIDE.md)。

## 本地运行

推荐 Python 3.13，macOS / Linux；Windows 使用 WSL（文件解析用到 Unix `resource` 模块）。

```bash
git clone https://github.com/5289le-cloud/policy-assit.git
cd policy-assit
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python server.py --port 8765
```

打开 [http://127.0.0.1:8765](http://127.0.0.1:8765)。端口占用可改为 `--port 8767`，`Ctrl+C` 停止。

### 启用 AI

复制配置模板后，在本机编辑 `.env`，填写服务地址、模型和密钥：

```bash
cp .env.example .env
chmod 600 .env
```

设置 `AI_ENABLED=1`，并填写 `AI_BASE_URL`、`AI_MODEL`、`AI_API_KEY`。本地命令行启动自动读取 `.env`；修改后重启。**不要覆盖已有的私有 `.env`，也不要把真实密钥写进源码或提交到 GitHub。** 生产 / WSGI 入口需单独配置环境变量。

完整步骤、百炼示例、调用限额和错误处理见 [AI 配置](docs/AI_SETUP.md)。模型按服务商规则收费；调用次数上限不是金额预算。源码不附带密钥，也不会自动创建付费资源。

## 试用材料

上传 [英文申请指南](examples/campus_innovation_project_guide_en.txt)，输入：

> I am an enrolled undergraduate with a latest-semester GPA of 2.9. I have a supervisor's recommendation letter but no written exception approval. Do I meet the academic requirement?

观察 AI 是否区分「可以申请例外」与「例外已经获批」，再确认或修改判断。更多英文问题见 [English walkthrough](examples/example_walkthrough_en.txt)。原[中文指南](examples/校园创新项目申请指南_上传示例.txt)仍保留供对照。

## 当前能力与边界

| 项目 | 当前实现 |
| --- | --- |
| 上传 | 文字型 PDF、DOCX、TXT；每份最多 5 MiB、40 页 PDF、150,000 字符；每个浏览器身份最多 10 篇 |
| AI 文稿问答 | 最多 24,000 字符、80 段；短文全部提供，长文按关键词及邻近段落选取，并显示部分分析提示 |
| 自动证据 | 使用 AI 回答的真实引用；最多 40 个不同片段，不要求用户手选 |
| AI 逐项核查 | 最多 10 项条件；预填个人情况、初步状态和理由，支持逐项确认／撤销 |
| 背景提取 | 由 AI 完成，允许概括并附问题原句；不能可靠对应的项不预填，不阻断有效的文稿回答 |
| 未实现 | OCR、图片理解、向量检索、多轮聊天、官方政策同步、注册账号、跨设备恢复、协作审批 |

扫描件需先 OCR；复杂表格、分栏和公式可能提取不完整。有效引用只说明引用位置存在，不保证 AI 解释正确或覆盖了全部例外。

## 数据与隐私

- 默认数据库为 `data/policy.db`，通过匿名浏览器 Cookie 隔离记录，没有账号登录。清除 Cookie 或换浏览器后不能找回原身份；分享记录 URL 不会授予访问权限。
- 保存提取文字、文件名、问答和核查快照，不保存上传的原始文件。删除文章不删除已有核查快照。
- 启用 AI 后，问答发送问题与相应原文；逐项核查还发送用户确认的背景。模型服务和站点运营者可能接触这些内容。密钥仅在服务端使用。
- 保留数据库和签名密钥才能维持已有访问；本地自动密钥为数据库目录中的 `session.secret`。导出文件也可能含个人信息。

## 测试与发布

```bash
.venv/bin/python -m unittest discover -s tests -q
.venv/bin/python tests/browser_smoke.py
.venv/bin/python tests/browser_ai_smoke.py
.venv/bin/python scripts/package_release.py
```

当前后端套件含 54 项测试。浏览器测试需 Chrome，非默认安装位置可设置 `CHROME_BIN`。AI 浏览器测试使用本地模拟模型，不调用付费 API；测试产物写入 `artifacts/`。曾使用内置虚构示例完成真实模型连通性验证，但不代表所有文章、模型质量或托管环境已经验证。

源码包输出到 `dist/policy-assist-deploy.zip`，包含代码、配置模板、文档、测试和示例；不包含 `.env`、数据库、签名密钥、虚拟环境和测试产物。**GitHub 更新不等于线上网站已经更新。**

## 文档与结构

| 文档 | 内容 |
| --- | --- |
| [使用指南](docs/USER_GUIDE.md) | 两个流程、确认含义、演示步骤 |
| [AI 配置](docs/AI_SETUP.md) | 本地与 WSGI 配置、发送范围、限额与排错 |
| [架构与 API](docs/ARCHITECTURE.md) | 模块、接口、状态、存储与校验 |
| [部署总览](DEPLOY.md) | 发布包、生产配置、验收 |
| [PythonAnywhere 部署](DEPLOY_PYTHONANYWHERE.md) | 已有站点更新、首次配置、故障排查 |
| [更新说明](docs/CHANGELOG.md) | 本次功能与部署注意事项 |

```text
server.py                  Flask 路由、Cookie / CSRF、Waitress 入口
backend.py                 示例规则、SQLite 核查记录、保存与导出
ai_service.py              模型问答、背景校验、逐项分析、配额和错误处理
documents.py               隔离解析、文章存储与关键词检索
document_reviews.py        文章核查、用户确认、快照与导出
local_config.py            本地私有 .env 加载
policies.json              内置虚构政策
static/                    双语页面、卡片界面与交互
pythonanywhere_wsgi.py      WSGI 入口
examples/                  可上传的虚构文档
scripts/                   源码打包与旧记录导出
tests/                     后端与浏览器测试
```

## English overview

Policy-Assist is a bilingual HCI coursework prototype for evidence-backed policy review. Both entry points follow four stages: question, background, condition review, and saved summary.

Built-in graduation/exchange examples use deterministic rules; optional AI explains sources and prefills background. For uploaded articles, AI finds cited passages, extracts background, and then uses the confirmed background in a second call to draft condition-level assessments. Users can edit, confirm each assessment, confirm all, or save unconfirmed items as tentative. Confirmation does not establish official eligibility, and missing information never counts as meeting a requirement.

Manual review remains available without an API key. Use Python 3.13 on macOS/Linux or WSL, install the requirements, and run `server.py`. Store credentials only in private server configuration. Reviews belong to an anonymous browser cookie, not a recoverable user account. Publishing source code does not deploy the hosted website.
