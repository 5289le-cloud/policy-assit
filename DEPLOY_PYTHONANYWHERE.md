# PythonAnywhere 部署与更新

以下示例使用账号 `5289le`，项目目录 `/home/5289le/policy-assist`。其他账号替换用户名与域名。平台通过 WSGI 运行应用，不要在 Bash 控制台长期运行 `server.py`。

## 更新已有网站

1. 本地运行 `.venv/bin/python scripts/package_release.py`。
2. 在 PythonAnywhere Files 页的 `/home/5289le/` 上传新版 `policy-assist-deploy.zip`。
3. 打开 Bash 控制台，逐行执行：

```bash
cd /home/5289le/policy-assist
unzip -o /home/5289le/policy-assist-deploy.zip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -q
```

4. 等待最后出现 `OK`。`-q` 在运行中可能没有输出；若失败，不要忽略错误继续上线。
5. Web 页选择现有网站，点击 **Reload**。
6. 访问站点，按 `⌘⇧R` 或 `Ctrl+Shift+R` 强制刷新，按 [验收步骤](DEPLOY.md#上线验收) 检查。

包中不含数据库、签名密钥或 `.env`。不要删除旧项目目录来更新，不要重建 `session.secret`。更新会带来 AI 自动证据、背景预填、逐项判断与确认卡片；已有 AI 核查记录可重新打开，无需重新上传。旧手动记录继续按手动模式展示。

**代码上传不等于启用 AI。** 模型密钥和调用额度须在 WSGI 配置，见 [AI 配置](docs/AI_SETUP.md#pythonanywhere--wsgi-配置)。仅在 Bash 设置 `export` 不会自动传入 Web App。

## 首次部署

在 Files 页上传 ZIP 后，在 Bash 执行：

```bash
unzip /home/5289le/policy-assist-deploy.zip -d /home/5289le/policy-assist
cd /home/5289le/policy-assist
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -q
```

在 Web 页创建 Manual configuration 的 Python 应用，选择与虚拟环境相同的 Python 版本。项目验证使用 3.13；平台实际可选版本以控制台为准。

Virtualenv 填写：

```text
/home/5289le/policy-assist/.venv
```

WSGI configuration file 的基本内容：

```python
import sys
sys.path.insert(0, '/home/5289le/policy-assist')
from pythonanywhere_wsgi import application
```

开启 HTTPS 并 Reload。项目入口会配置默认允许域名、生产模式以及数据库目录内的固定签名密钥。实际域名不同时，在导入应用前设置：

```python
import os
os.environ['ALLOWED_HOSTS'] = '你的实际域名'
```

不要把整个项目或 `data/` 映射为公开静态目录。

## AI 配置与成本

按 [AI 配置](docs/AI_SETUP.md) 在项目目录外保存密钥，并在 WSGI 中设置服务商、模型、密钥和限额。不要把本地 `.env` 公开上传。保存配置后 Reload。

AI 文章完整流程通常调用两次：开始核查的问答与背景提取，以及确认背景后的逐项分析。卡片确认、生成摘要、保存和导出不再次调用模型。

是否允许访问模型域名、账号额度及续期要求，以当前平台控制台为准。若外网受限，可以继续手动使用；升级方案前先确认费用，不要把本地连通性当作线上保证。

## 故障排查

| 现象 | 检查 |
| --- | --- |
| 解析失败或资源不足 | 尝试小型 UTF-8 TXT，复杂文件拆分或转 TXT；解析有 15 秒超时与资源限制 |
| Bash 可解析但网页失败 | 确认项目 `.venv/bin/python` 存在，依赖安装在该环境 |
| 虚拟环境放在其他目录 | WSGI 导入前设置 `POLICY_ASSIST_PYTHON` 为实际 Python 路径 |
| 未提取文字 | 扫描件需先 OCR，本项目没有 OCR |
| 超过限制 | 每份 5 MiB、40 页 PDF、150,000 字符 |
| AI 无法连接 | 检查服务地址、模型配置及平台出站网络限制 |
| AI 找不到依据 | 检查上传材料和问题；长文可能只分析部分内容 |
| 没有 AI 选项 | 确认 WSGI 配置生效，密钥与模型已设置，已 Reload |
| 仍是旧界面 | 确认 ZIP 解压位置正确，Reload 后强制刷新 |
| 记录消失 | 检查 HTTPS、Cookie、原数据库和 `session.secret`，不要反复更换密钥 |

手动模式中没有匹配结果时，可浏览全文选段。AI 模式无有效引用时会要求补充材料，不会把无依据的回答当作核查结果。

## 数据与备份

普通解压与 Reload 不主动清空项目 `data/`。重要结果请导出；数据库备份应考虑 SQLite WAL，不要只复制正在使用的 `.db`。平台容量和账号续期仍需自己维护。

官方操作参考：[Flask / WSGI](https://help.pythonanywhere.com/pages/Flask/)、[Reload](https://help.pythonanywhere.com/pages/ReloadWebApp/)。
