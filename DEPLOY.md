# 部署与发布

本项目需要 Python 后端和 SQLite，不能只把 `static/` 发布到 GitHub Pages。源码更新、发布包生成、线上部署是三个独立步骤。

## 运行方式

| 方式 | 启动入口 | 默认数据路径 |
| --- | --- | --- |
| 本地 | `server.py` / Waitress | `data/policy.db` |
| PythonAnywhere | `pythonanywhere_wsgi.py` | 项目 `data/policy.db` |
| Render 可选配置 | `render.yaml` / Waitress | `/tmp/policy-assist/policy.db`，仅适合可丢弃的演示数据 |

PythonAnywhere 操作见 [专门说明](DEPLOY_PYTHONANYWHERE.md)。现有 `render.yaml` 声明 `plan: free`、无磁盘或付费数据库、关闭自动部署；这只是仓库配置，不保证账号当前可创建或无需支付方式。以平台控制台为准，创建付费资源前先确认具体价格。本次源码更新不创建任何托管资源。

## 发布前检查

在已安装依赖的虚拟环境中运行：

```bash
.venv/bin/python -m unittest discover -s tests -q
.venv/bin/python tests/browser_smoke.py
.venv/bin/python tests/browser_ai_smoke.py
.venv/bin/python scripts/package_release.py
```

浏览器测试需要 Chrome 和本机监听权限；AI 测试使用模拟模型，不消耗 API。后端当前为 55 项测试。完整的首次安装步骤见 [README](README.md#本地运行)。

发布包为 `dist/policy-assist-deploy.zip`，文件直接展开在目标项目目录，没有额外嵌套层。白名单覆盖源代码、依赖、配置模板、文档、测试与示例，包含 `ai_service.py` 和 `local_config.py`。

不要上传 `.env`、`.venv/`、`data/`、数据库、`*.secret` 或 `artifacts/`。更新前导出重要记录，保留数据库和固定签名密钥。需要在线备份数据库时使用 SQLite backup API，不仅复制正在写入的 `.db` 文件。

## 环境变量

| 变量 | 用途 |
| --- | --- |
| `APP_ENV` | `production` 启用生产 Cookie 与域名检查 |
| `HOST` / `PORT` | Waitress 地址与端口；本地可用 `--port` 覆盖 |
| `POLICY_ASSIST_DB` | 建议使用持久目录的绝对路径 |
| `SECRET_KEY` | 通用生产部署要求至少 32 字符的固定随机密钥 |
| `ALLOWED_HOSTS` | 可信域名，逗号分隔，不含协议或路径 |
| `POLICY_ASSIST_PYTHON` | 文档解析子进程解释器；默认优先使用项目 `.venv/bin/python` |
| `RENDER_EXTERNAL_HOSTNAME` | Render 域名自动加入可信域名 |
| `AI_*` | 模型、私有密钥及每日调用限额，见 [AI 配置](docs/AI_SETUP.md) |

本地 CLI 读取 `.env`，已有环境变量优先；生产和 WSGI 不自动读取。PythonAnywhere 入口会设置生产模式、默认域名，并自动创建或复用 `data/session.secret`。生产通过 HTTPS 访问，否则 Secure Cookie 不会正常工作。

## 更新线上

- **PythonAnywhere**：上传新 ZIP → 在项目目录解压 → 安装依赖 → 运行后端测试 → Web 页 Reload → 强制刷新浏览器。保留原数据、密钥及 WSGI 私有配置。
- **Render**：如果已有服务，检查当前设置并手动部署对应提交；仓库配置关闭自动部署。当前 SQLite 位于临时文件系统，不作为持久备份。
- **GitHub**：推送代码仅更新仓库，不代表 PythonAnywhere 已经 Reload，也不会自动设置线上 AI 密钥。

## 上线验收

1. `/api/health` 返回 `{"status":"ok"}`，只表示应用和数据库可用。
2. 完成毕业或交换示例，查看规则结果、保存、刷新重开并导出。
3. 启用 AI 时，上传虚构 TXT 示例，确认自动找原文与背景预填正常。
4. 进入条件卡片：确认单项、修改后自动撤销、确认全部、保留一项未确认并生成摘要。
5. 检查摘要与导出区分初步建议、用户确认和条件状态。保存后刷新重开。
6. 切换中文 / English，在手机宽度检查布局；测试打印。
7. 用另一个浏览器确认不能读取原访客记录。分享私有记录 URL 不应授权访问。

第 3–4 步如使用真实模型会产生调用费用。可先运行模拟模型浏览器测试，再由运营者按预算做线上验收。当地网络可用不代表托管平台可以访问服务商。

## 维护

保持单实例 SQLite；更新不会主动删除数据库。删除文章不删除历史核查中的来源快照。丢失 Cookie、数据库或签名密钥会影响原记录访问。

旧单用户记录保留为 `legacy-local`，需导出时使用：

```bash
.venv/bin/python scripts/export_legacy.py
```

输出默认在 `data/legacy-export/`，含用户记录，不应提交到仓库。
