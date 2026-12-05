# 部署与发布

本项目是带 SQLite 存储的 Python Web 应用，需要后端运行环境，不能只上传静态页面到 GitHub Pages。发布代码到 GitHub 与更新线上网站是两个独立操作。

## 选择运行方式

| 方式 | 入口 | 数据位置 | 适用情况 |
| --- | --- | --- | --- |
| 本地 | `server.py` / Waitress | 默认 `data/policy.db` | 开发、演示、离线核查 |
| PythonAnywhere | `pythonanywhere_wsgi.py` / 平台 WSGI | 项目 `data/` | 当前项目的网页部署流程 |
| Render（可选） | `render.yaml` / Waitress | 配置为 `/tmp/policy-assist/policy.db` | 可丢弃数据的在线演示 |

PythonAnywhere 的完整步骤见 [专门说明](DEPLOY_PYTHONANYWHERE.md)。平台是否提供免费额度、是否要求支付方式，以账号控制台为准；本仓库的配置不代表已开通服务。更换付费方案、磁盘或数据库前应先确认具体费用。

## 发布前检查

在项目根目录安装依赖、执行测试：

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -q
```

有 Chrome 时执行 `.venv/bin/python tests/browser_smoke.py`，再生成发布包：

```bash
.venv/bin/python scripts/package_release.py
```

上传 `dist/policy-assist-deploy.zip`。包内文件在项目根目录展开，不会再嵌套一层目录。打包采用源码白名单，包含 `documents.py`、`document_reviews.py`、`static/`、说明、测试与示例文档。

不要上传 `data/`、`.env`、`.venv/`、数据库、`*.secret` 或浏览器测试产物。更新旧网站前导出重要记录，保留原数据库和签名密钥。需要数据库备份时使用 SQLite backup API；不要在写入期间仅复制 `.db` 而忽略 WAL。

## 环境配置

应用读取进程环境变量，**不会自动加载 `.env` 文件**；`.env.example` 仅用于参考。路径建议填写绝对路径。

| 变量 | 用途与默认值 |
| --- | --- |
| `APP_ENV` | `production` 启用生产 Cookie 和域名检查；本地默认开发模式 |
| `HOST` | Waitress 监听地址；本地默认 `127.0.0.1`，设置 `PORT` 后默认 `0.0.0.0` |
| `PORT` | Waitress 端口，默认 `8765`；也可传 `--port` |
| `POLICY_ASSIST_DB` | SQLite 文件路径；默认项目 `data/policy.db` |
| `SECRET_KEY` | 至少 32 字符的固定随机密钥；通用生产部署必须配置 |
| `ALLOWED_HOSTS` | 允许访问的域名，逗号分隔，不带协议或路径 |
| `POLICY_ASSIST_PYTHON` | 文档解析子进程的 Python 可执行文件；默认优先使用项目 `.venv/bin/python` |
| `RENDER_EXTERNAL_HOSTNAME` | Render 提供的域名，自动加入可信域名 |

PythonAnywhere 入口会设置生产模式和默认域名，并在未提供 `SECRET_KEY` 时自动创建、复用数据库目录内的密钥。其他生产环境由 `server.create_app()` 要求提供固定密钥及可信域名。生产模式应通过 HTTPS 访问，否则 Secure Cookie 无法正常工作。

## 可选 AI

AI 默认关闭；启用需要服务商接口地址、模型 ID、服务端密钥和调用配额。配置步骤见 [AI 接入配置](docs/AI_SETUP.md)。PythonAnywhere 的 Bash 环境不会自动传入 WSGI，需按文档在 Web App 入口配置。未配置或外网访问失败时仍可手动核查。

## Render 可选部署

仓库根目录的 `render.yaml` 配置一个 Python Web Service：

- `plan: free`、单实例，无持久磁盘或付费数据库。
- 构建：`pip install -r requirements.txt`。
- 启动：`python server.py`。
- 健康检查：`/api/health`。
- 自动生成 `SECRET_KEY`，使用平台端口和域名。
- 自动部署关闭，GitHub 更新后需手动触发部署。

在 Render 连接仓库，选择 New → Blueprint，检查方案与费用后再创建。免费实例的本地文件在休眠、重启或重新部署后丢失，因此此配置下的文章和核查记录不能长期保存。用量和计费规则见 [Render 免费服务说明](https://render.com/docs/free)。如果账号要求绑定支付方式而你不希望绑定，可使用已配置的 PythonAnywhere 路径，不必创建 Render 资源。

## 上线验收

1. `/api/health` 返回 `{"status":"ok"}`。这只表示应用可访问数据库，不代表完整功能已验证。
2. 完成一条示例政策核查，查看原文、保存、刷新、重新打开并导出。
3. 上传 `examples/` 中的 TXT 示例，选择原文、填写背景和判断，保存文章核查。
4. 检查中英文切换、手机布局以及打印 / 保存 PDF。
5. 在无痕窗口访问，确认不能看到普通窗口的文章或记录；复制记录 URL 不应获得访问权限。
6. 更新 PythonAnywhere 后点击 Web → Reload，再强制刷新页面。GitHub 提交本身不会完成这一步。

## 维护

保持单实例 SQLite，不做横向扩容。原始上传文件不会持久保存，但提取文字和核查快照会写入数据库。清除 Cookie、丢失密钥或数据库会影响已有记录访问。

旧单用户版本记录升级后保留为 `legacy-local`，不自动分配给新访客。需要导出时，先停止旧版本服务，再执行：

```bash
.venv/bin/python scripts/export_legacy.py
```

默认导出到 `data/legacy-export/`，该目录包含个人记录，不进入源码包或 GitHub。
