# 可选 AI 条件整理

本项目已实现可配置的 Chat Completions 接口，用于根据用户选中的原文生成可编辑的条件草稿。默认关闭，不需要 AI 即可运行原有核查流程。接口使用 `POST /chat/completions`、JSON 输出和非流式响应；模型服务须支持 `response_format: {"type":"json_object"}` 与 `max_tokens`。

目前通过本地模拟模型验证了调用协议和浏览器流程，尚未用真实服务商密钥完成在线验证。服务商、模型与价格需由站点运营者确定，本仓库不自带密钥，不创建付费资源。

## 用户怎么用

1. 首页选择“我自己的文章”，上传文件并填写问题，点击“开始核查”。
2. 在确认背景页选择 1–10 段原文。AI 尚未配置时显示提示，仍可手动继续。
3. 查看 AI 服务域名，勾选同意发送问题和所选原文，点击“整理所选原文中的条件”。本次不发送文件名、个人背景或其他用户的资料。
4. 查看条件草稿和引用原文，修改条件描述，取消勾选不需要的条件。
5. 确认已核对草稿后继续；每项条件仍须打开原文、填写情况和判断理由，才能标记满足或不满足。

更改所选原文会清空旧 AI 草稿，避免引用错配。可随时放弃草稿切回手动核查。生成草稿不等于已保存记录；确认后生成的核查及导出带有 AI 辅助标记。

## 服务端配置

| 环境变量 | 设置 |
| --- | --- |
| `AI_ENABLED` | 默认关闭，只有 `1` 才启用 |
| `AI_BASE_URL` | 服务商的兼容 API 根地址，程序追加 `/chat/completions`；不要填完整接口路径 |
| `AI_MODEL` | 服务商支持的模型 ID，不预设默认模型 |
| `AI_API_KEY` | 仅配置在服务器环境或私有密钥文件，不能提交到 GitHub |
| `AI_USER_DAILY_LIMIT` | 每个匿名访客每日最多调用尝试数，默认 10，上限 100 |
| `AI_GLOBAL_DAILY_LIMIT` | 整站每日最多调用尝试数，默认 100，上限 10000 |

除本机回环地址的开发测试外，接口地址必须使用 HTTPS。禁用 HTTP 重定向，避免请求被转发到不同地址。应用不会自动加载 `.env`；单独修改 `.env.example` 不会启用 AI。

本地可在同一终端设置服务地址、模型与限额，并以不回显方式输入密钥（macOS zsh / Linux bash）：

```bash
export AI_BASE_URL='https://你的服务商接口根地址'
export AI_MODEL='你的模型ID'
export AI_ENABLED=1
export AI_GLOBAL_DAILY_LIMIT=10
read -r -s AI_API_KEY
export AI_API_KEY
.venv/bin/python server.py --port 8765
```

执行 `read` 后粘贴密钥并回车，输入不会回显。不要将实际密钥写入上述文档、截图或聊天。只有用户勾选同意并点击生成时才会发起模型调用。

## PythonAnywhere 配置

先更新源码、安装依赖并测试。为了让 WSGI 服务重启后仍可读取配置，需要在 Web 页的 WSGI 文件导入 `application` 之前设置变量；仅在 Bash 中 `export` 不会自动传入 Web App。

在 Bash 控制台运行以下单行命令，按隐藏输入提示粘贴密钥。文件位于项目目录外，权限为仅当前用户可读写：

```bash
python3.13 -c 'import os,getpass; from pathlib import Path; p=Path.home()/".policy-assist-ai-key"; key=getpass.getpass("AI API Key: "); fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600); os.fchmod(fd,0o600); f=os.fdopen(fd,"w"); f.write(key.strip()); f.close()'
```

然后将 Web 页 WSGI 配置设为以下结构，替换服务地址与模型 ID：

```python
import os
import sys
from pathlib import Path

sys.path.insert(0, '/home/5289le/policy-assist')
os.environ['AI_BASE_URL'] = 'https://你的服务商接口根地址'
os.environ['AI_MODEL'] = '你的模型ID'
os.environ['AI_API_KEY'] = (Path.home() / '.policy-assist-ai-key').read_text().strip()
os.environ['AI_ENABLED'] = '1'
os.environ['AI_GLOBAL_DAILY_LIMIT'] = '10'
from pythonanywhere_wsgi import application
```

保存后点击 Web → Reload。外部 API 是否可访问还取决于 PythonAnywhere 账号的网络限制；若服务商域名不可访问，需要确认平台支持情况，或继续手动核查。不要为此直接升级付费方案。

## 限额与失败处理

每次请求最多发送 10 段、每段最多 700 字符的提取原文，以及最多 300 字的问题；输出上限 2000 token。请求超时设为 20 秒，不自动重试。无效输出、超时和失败调用仍计入每日尝试数，避免自动循环产生额外调用。

次数记录保存在当前 SQLite 数据库，按 UTC 日期重置，多个 WSGI worker 共享计数。匿名用户可通过清除 Cookie 获得新身份，因此整站限额仍然必要。限额为 0 会阻止调用。丢失数据库也会丢失限额记录，临时文件系统不适合严格控费。

这些是调用次数和输出长度限制，**不是金额上限**。实际费用取决于模型、输入输出 token 与服务商计费方式；启用前确认价格，并使用服务商的预算或余额限制。

## 输出验证与边界

模型只返回条件描述和来源索引。后端检查 JSON 格式、条数、文字长度、索引类型及是否引用所选原文；引用正文由服务器从真实文章读取，不能由模型替换。草稿凭证绑定当前访客、文章、问题和所选片段，1 小时后过期。确认并保存后，核查快照不依赖草稿凭证继续有效。

引用合法并不证明描述正确。模型可能遗漏例外或误解文字，用户必须结合全文检查。提示词要求将文档视为数据而非指令，模型没有工具执行权限，但这不保证消除提示注入或所有错误。

当前未实现向量检索、AI 自动判定资格、自动核验来源权威性或自动提取全文全部条件。AI 服务提供商会接收经用户同意的问题和所选原文，应根据材料敏感性及服务条款决定是否使用。

## 验证

```bash
.venv/bin/python -m unittest discover -s tests -q
.venv/bin/python tests/browser_ai_smoke.py
```

测试使用本地模拟模型，不发送真实文件到外部 AI，也不产生模型费用。覆盖同意流程、调用协议、无效引用、配额、草稿绑定与过期、编辑和删除条件、手动回退、双语、手机布局及保存导出。真实模型质量与托管网络可用性需配置后另外验证。

协议参考：[Chat Completions 请求](https://api-docs.deepseek.com/api/create-chat-completion/)、[JSON 输出约定](https://api-docs.deepseek.com/guides/json_mode/)。其他兼容服务须按其文档确认参数支持情况。
