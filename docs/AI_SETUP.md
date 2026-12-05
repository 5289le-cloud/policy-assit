# AI 配置与调用说明

AI 是可选功能，默认关闭。后端使用服务商兼容的 `POST /chat/completions`，采用非流式 JSON 输出。服务商需支持 `response_format: {"type":"json_object"}`、`max_tokens` 及配置的模型。

## AI 在哪里使用

| 步骤 | 发送内容 | 返回内容 | 调用次数 |
| --- | --- | --- | --- |
| 示例开始核查 | 问题、该场景内置政策 | 问题理解、背景字段、带引用回答 | 1 |
| 文章开始核查 | 问题、选入上下文的提取文字 | 问题理解、背景摘要、带引用回答、信息缺口 | 1 |
| 文章确认背景后逐项核查 | 问题、确认后的背景、前一步回答、已引用原文 | 条件、个人情况、初步状态、理由 | 1 |
| 手动模式中的可选条件草稿 | 问题、用户所选原文 | 可编辑条件清单 | 每次点击生成 1 次 |

文章 AI 完整流程通常为两次调用。确认按钮、修改卡片、生成摘要、保存和导出不调用模型。失败尝试计入配额，不自动重试。

**确认后的背景会在逐项核查时发给模型。** 问题或文稿中的个人信息也会随内容发送。不会发送 API Key 给浏览器，不会把其他访客的记录作为上下文。

## 本地配置

已有 `.env` 时直接编辑，不要用模板覆盖它。首次配置：

```bash
cp .env.example .env
chmod 600 .env
```

在本机编辑 `.env`。以下是项目支持的百炼配置示例，实际模型权限、地域和地址应与自己的控制台一致：

```dotenv
AI_ENABLED=1
AI_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
AI_MODEL=qwen-flash
AI_ENABLE_THINKING=0
AI_API_KEY=在本机填写实际密钥
AI_USER_DAILY_LIMIT=100
AI_GLOBAL_DAILY_LIMIT=500
```

启动：

```bash
.venv/bin/python server.py --port 8767
```

打开 http://127.0.0.1:8767 。本地命令行入口自动加载根目录 `.env`；已有进程环境变量优先。修改配置后重启。文件只支持单行赋值、整行注释和外围引号，不执行命令或变量展开。设置 `POLICY_ASSIST_LOAD_ENV=0` 可禁用加载。

生产模式、Render 环境及 WSGI 不自动读取此文件。`.env` 被 Git 忽略，打包白名单也不包含它。不要在源码、聊天、截图或公开仓库中放密钥。

`AI_ENABLE_THINKING=0` 会发送 `enable_thinking: false`。对不支持此参数的服务商，请删除该设置；不要把服务商根地址写成已经包含 `/chat/completions` 的完整路径。

## 配置项与限额

| 变量 | 本项目行为 |
| --- | --- |
| `AI_ENABLED` | 仅值为 `1` 时开启 |
| `AI_BASE_URL` | 兼容接口根地址；生产需 HTTPS；HTTP 仅允许本机回环地址 |
| `AI_MODEL` | 模型 ID，无默认值 |
| `AI_API_KEY` | 私有服务端密钥，无默认值 |
| `AI_ENABLE_THINKING` | 可选 `0` / `1`，未设置时不发送该参数 |
| `AI_USER_DAILY_LIMIT` | 每匿名访客每日尝试次数，默认 10，范围 0–100 |
| `AI_GLOBAL_DAILY_LIMIT` | 整站每日尝试次数，默认 100，范围 0–10000 |

上面的 100 / 500 是本地试用示例，不是仓库默认值，也不是建议所有公开站点采用的预算。设为 0 会阻止调用。配额存入 SQLite，按 UTC 日期重置；清除 Cookie 可获得新访客身份，因此需要整站配额。

请求超时参数为 20 秒，输出上限为 2000 token，响应体上限为 128 KiB，禁止 HTTP 重定向。次数与长度限制**不是费用上限**，实际消费由模型、输入输出及服务商计费规则决定。

## 分析范围与校验

- 问答：最多 24,000 字符、80 段。短文提供全部提取文字；长文优先取关键词命中及邻近段落，再按文稿顺序补充。`partial_document` 标明是否只分析部分内容。
- 回答：最多 8 个回答点，每点引用 1–5 个原文索引。最多 40 个不同引用片段自动带入后续核查。
- 逐项核查：最多 10 条条件，每条引用 1–10 个已选入的原文索引。缺少可对应的个人证据时，不采用确定性的满足／不满足判断。
- 背景：AI 生成摘要及原句，代码只校验格式、范围和原句是否存在。概括不必逐字匹配；无效项不预填，并提示核对，不阻断有效回答。
- 条件草稿：仅手动模式使用；签名凭证绑定访客、文章、问题和片段，有效期一小时。

引用正文始终来自服务器保存的原文。索引存在不代表 AI 的解释或比较一定正确，确认也不能替代正式审批。

## PythonAnywhere / WSGI 配置

先按 [部署说明](../DEPLOY_PYTHONANYWHERE.md) 上传代码、安装依赖并测试。Bash 中的 `export` 不会自动配置 Web App；须在 Web 页的 WSGI 文件导入应用**之前**设置环境变量。

可先在 Bash 用隐藏输入写入项目目录外的私有密钥文件：

```bash
python3.13 -c 'import os,getpass; from pathlib import Path; p=Path.home()/".policy-assist-ai-key"; key=getpass.getpass("AI API Key: "); fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600); os.fchmod(fd,0o600); f=os.fdopen(fd,"w"); f.write(key.strip()); f.close()'
```

WSGI 配置示例（替换用户名、模型及服务地址）：

```python
import os
import sys
from pathlib import Path

sys.path.insert(0, '/home/5289le/policy-assist')
os.environ['AI_ENABLED'] = '1'
os.environ['AI_BASE_URL'] = 'https://dashscope.aliyuncs.com/compatible-mode/v1'
os.environ['AI_MODEL'] = 'qwen-flash'
os.environ['AI_ENABLE_THINKING'] = '0'
os.environ['AI_API_KEY'] = (Path.home() / '.policy-assist-ai-key').read_text().strip()
os.environ['AI_USER_DAILY_LIMIT'] = '10'
os.environ['AI_GLOBAL_DAILY_LIMIT'] = '100'
from pythonanywhere_wsgi import application
```

保存后 Web → Reload。服务商域名能否访问取决于托管账号网络规则；本地成功不代表线上可访问。未启用 AI 时手动功能仍可运行。

## 错误处理

| 页面提示 | 处理方式 |
| --- | --- |
| 服务拒绝访问 | 检查密钥、地域、模型权限 |
| 限流或额度不足 | 检查服务商控制台额度或稍后重试 |
| 今日次数已用完 | 查看本站每日配额；等待 UTC 日期重置或由运营者调整 |
| 无法连接 / 响应超时 | 检查地址、网络和托管平台外网限制；必要时缩短材料 |
| 回答未生成完整 | 输出可能达到长度限制；缩小问题范围 |
| 回答格式或引用校验失败 | 重试；不会采用不存在的原文引用 |
| 部分背景未能对应 | 核对或补充背景，已有文稿回答仍可使用 |
| 逐项核查失败 | 留在确认背景页重试，已有问答保留 |

错误不会展示密钥、服务商原始响应或文章片段。诊断日志只记录处理阶段与异常类型。

## 验证

```bash
.venv/bin/python -m unittest discover -s tests -q
.venv/bin/python tests/browser_ai_smoke.py
```

自动化测试使用隔离数据库与模拟模型，不发送真实文章，也不产生 API 费用。覆盖背景概括、无效引用、限额、自动证据、逐项判断、确认与撤销、摘要、保存和导出。已用内置虚构示例做过真实模型连通性验证；文章质量、例外覆盖和不同托管网络仍需分别验证。

## 输出语言

新请求会将当前界面语言传给模型，英文界面要求用英文生成解释、背景摘要、条件和理由；用户输入、原文引用及个人证据原句保持原语言。切换界面不会重新调用模型或翻译已有记录。若需要英文分析，请先切到 English 再开始核查。
