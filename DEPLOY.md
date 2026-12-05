# 在线部署步骤 / Online deployment steps

此项目已包含 Render Blueprint 配置，但配置文件不等于已经发布。只有账号授权、创建服务并成功通过健康检查后，才会有可用的公网链接。

The project includes a Render Blueprint. This file does not mean the app is already deployed. A public URL becomes usable only after account authorisation, service creation, and a successful health check.

## 1. 本机验证 / Verify locally

在项目根目录运行： / Run from the project root:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python server.py --port 8765
```

访问 http://127.0.0.1:8765 。安装了 Chrome 时，还可运行 `.venv/bin/python tests/browser_smoke.py`；该测试使用隔离数据库和浏览器配置。

Visit http://127.0.0.1:8765 . With Chrome installed, also run `.venv/bin/python tests/browser_smoke.py`; it uses an isolated database and browser profile.

## 2. 上传 GitHub / Upload to GitHub

新建私有仓库，例如 `policy-assist`。上传项目代码，确保 `render.yaml`、`requirements.txt`、`server.py`、`backend.py`、`localization.py`、`policies.json`、`README.md` 和 `static/` 位于仓库根目录对应位置；不要再套一层 `policy-assist/` 文件夹。

Create a private repository such as `policy-assist`. Upload the source files, keeping `render.yaml`, `requirements.txt`, `server.py`, `backend.py`, `localization.py`, `policies.json`, `README.md`, and `static/` at their expected locations in the repository root. Do not nest everything inside another `policy-assist/` directory.

可以运行 `.venv/bin/python scripts/package_release.py` 生成 `dist/policy-assist-deploy.zip`。解压后上传其中内容。打包采用文件白名单，不包含 `data/`、数据库、Cookie 签名密钥、虚拟环境、测试截图或个人记录。

Run `.venv/bin/python scripts/package_release.py` to create `dist/policy-assist-deploy.zip`. Extract it and upload its contents. Packaging uses an allowlist and excludes `data/`, databases, cookie signing keys, virtual environments, test screenshots, and personal records.

## 3. 连接 Render 并检查配置 / Connect Render and review configuration

登录 Render，连接具有该仓库访问权限的 GitHub 账号，选择 **New → Blueprint**，选中仓库及 `main` 分支。Render 将读取根目录的 `render.yaml`。在确认创建前，确认服务为 Free、无持久磁盘和付费数据库。

Sign in to Render, connect the GitHub account with access to the repository, then choose **New → Blueprint** and select the repository and `main` branch. Render reads `render.yaml` from the root. Before confirming creation, confirm the service is Free, with no persistent disk or paid database.

| 配置 / Setting | 值 / Value |
| --- | --- |
| 服务 / Service | Python Web Service |
| 计算资源 / Compute | `free`，1 个实例 / 1 instance |
| 构建 / Build | `pip install -r requirements.txt` |
| 启动 / Start | `python server.py` |
| 健康检查 / Health check | `/api/health` |
| 持久磁盘 / Persistent disk | 无 / None |
| 数据库 / Database | `POLICY_ASSIST_DB=/tmp/policy-assist/policy.db` |
| 运行环境 / Environment | `APP_ENV=production`, `HOST=0.0.0.0` |
| 密钥 / Signing key | Render 为 `SECRET_KEY` 自动生成随机值 / Render generates a random value |
| 端口与域名 / Port and hostname | Render 自动提供 / Provided automatically by Render |
| 自动发布 / Automatic deploys | 关闭；后续更新手动发布 / Off; deploy later changes manually |

**此配置使用免费 Web Service，无持久磁盘。免费额度内费用为 $0。** 无访问 15 分钟后休眠，再次访问约需一分钟启动；休眠、重启或重新部署会清空 SQLite 记录。请及时导出重要结果。流量和构建超额可能收费，部署前检查账户用量与支出限制。

**This uses a Free web service without a persistent disk: $0 within included usage.** After 15 idle minutes it spins down; waking takes about one minute. Spin-downs, restarts and redeploys clear SQLite records. Export important results. Bandwidth and build overages may incur charges; review account usage and spending limits before deployment.

## 4. 创建并等待发布 / Create and wait for deployment

确认配置和费用后创建服务。构建完成、服务状态为 Live，且 `/api/health` 返回 `{"status":"ok"}` 后，使用 Render 分配的 `https://…onrender.com` 地址访问。不要把 `0.0.0.0` 或本机 `127.0.0.1` 地址发给别人。

After confirming the configuration and costs, create the service. Once the build completes, the service is Live, and `/api/health` returns `{"status":"ok"}`, open its assigned `https://…onrender.com` address. Do not share `0.0.0.0` or your local `127.0.0.1` address.

## 5. 发布验收 / Deployment checks

1. 普通浏览器完成核查并保存，再刷新确认可重开。 / Create and save a review in a normal browser, then refresh and reopen it.
2. 使用无痕窗口访问同一网站，确认看不到普通窗口的记录；直接复制记录链接也应无法读取。 / Use a private window to confirm that the first browser's reviews are invisible and copied review URLs cannot be read.
3. 切换中英文，检查来源原文、英文导出和 PDF 打印。 / Check both languages, source originals, English exports, and PDF printing.
4. 导出重要结果后，在 Render 重启服务，确认应用可用；免费版原记录会被清空。 / Export important results, then restart the service and verify the app works; previous records are cleared on the free plan.
5. 验收通过后，将 HTTPS 链接发给老师或同学。 / Share the HTTPS link after these checks pass.

## 6. 更新与数据边界 / Updates and data boundaries

代码推送到 GitHub 后，在 Render 手动部署最新提交。免费版重新部署会清空数据库。保持 `SECRET_KEY` 不变。修改或丢失签名密钥会使既有浏览器 Cookie 失效，即使数据库仍在，也无法通过原 Cookie 访问旧记录。

After pushing code to GitHub, manually deploy the latest commit in Render. Redeploying the free service clears its database. Preserve `SECRET_KEY`. Changing or losing the signing key invalidates existing browser cookies; those cookies will no longer grant access to earlier records even if the database remains intact.

记录按匿名浏览器身份隔离，不是注册账号。Cookie 默认有效期为 180 天，正常访问时续期；清除 Cookie、换设备或关闭无痕会话后无法恢复原身份。重要记录应导出备份。网站运营者仍可访问服务器数据库，本系统不提供端到端加密。

Records are isolated by anonymous browser identity, not registered accounts. Cookies last 180 days and renew on normal visits. Clearing cookies, changing devices, or ending a private session loses that identity. Export important reviews. The site operator can still access the server database; this is not end-to-end encryption.

旧单用户数据库升级时，既有记录保留为 `legacy-local`，不会自动归属给第一位访客。部署包不包含旧数据。需要本机旧记录时，可运行 `.venv/bin/python scripts/export_legacy.py`，导出到 `data/legacy-export/`，不要上传这个目录。

When upgrading an old single-user database, existing records are retained as `legacy-local` and are never assigned to the first visitor. Deployment packages exclude old data. To export local legacy records, run `.venv/bin/python scripts/export_legacy.py`; files go to `data/legacy-export/`, which must not be uploaded.

当前采用单实例 SQLite，适合课程演示和小规模试用，不配置多个实例或横向扩容。大规模使用需迁移到共享数据库，并补充账号、配额、备份恢复和监控。

The single-instance SQLite setup is intended for coursework demos and small trials. Do not scale it to multiple instances. Larger deployments need a shared database, accounts, quotas, backup and recovery, and monitoring.

参考 / References: [Render Blueprint](https://render.com/docs/blueprint-spec), [Free service limits](https://render.com/docs/free), [Web services](https://render.com/docs/web-services), [Flask configuration](https://flask.palletsprojects.com/en/stable/config/), [Waitress](https://docs.pylonsproject.org/projects/waitress/en/latest/).
