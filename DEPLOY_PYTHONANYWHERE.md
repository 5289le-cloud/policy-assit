# PythonAnywhere 部署与更新

以下命令适用于已有账号 `5289le`，项目目录为 `/home/5289le/policy-assist`。其他账号请替换用户名及域名。采用平台 WSGI 托管，不需要在控制台长期运行 `server.py`。

## 更新已有网站

这是已有站点更新新版代码时使用的流程，无需重新创建 Web App 或虚拟环境。

1. 在本地运行 `.venv/bin/python scripts/package_release.py`。
2. 打开 PythonAnywhere 的 **Files** 页，在 `/home/5289le/` 上传新的 `policy-assist-deploy.zip`，覆盖同名 ZIP。
3. 打开 **Consoles → Bash**，完整复制以下命令；命令块内不要加入终端提示符 `$`：

```bash
cd /home/5289le/policy-assist
unzip -o /home/5289le/policy-assist-deploy.zip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -q
```

4. 等待命令结束。`-q` 模式在运行中可能没有输出；最终应显示 `OK`。出现 `FAILED` 或 `ERROR` 时，先处理错误再继续。
5. 打开 **Web** 页，选择现有网站并点击 **Reload**。
6. 访问 [站点首页](https://5289le.pythonanywhere.com)，必要时按 macOS `⌘⇧R` 或 Windows/Linux `Ctrl+Shift+R` 强制刷新。按 [上线验收](DEPLOY.md#上线验收) 检查功能。

部署包不含 `data/`，因此解压不会覆盖已有数据库和签名密钥。不要删除项目目录或重新生成密钥来更新代码。示例文章位于 `examples/`，用户体验上传时只需选择其中的申请指南 TXT。

## 首次部署

### 1. 上传并安装

在 **Files** 页的 `/home/5289le/` 上传发布包，在 **Consoles → Bash** 运行：

```bash
unzip /home/5289le/policy-assist-deploy.zip -d /home/5289le/policy-assist
cd /home/5289le/policy-assist
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -q
```

### 2. 配置 Web App

选择 **Web → Add a new web app → Manual configuration → Python 3.13**。虚拟环境和 Web App 的 Python 版本必须一致；如果控制台不提供 3.13，先确认平台可用版本及依赖兼容性。

在 **Virtualenv** 填写：

```text
/home/5289le/policy-assist/.venv
```

打开 **WSGI configuration file**，用以下内容替换默认示例：

```python
import sys
sys.path.insert(0, '/home/5289le/policy-assist')
from pythonanywhere_wsgi import application
```

项目入口会自动设置生产模式、数据库路径及默认允许域名，并创建或复用固定签名密钥。不要给 `data/` 配置静态文件映射，也不要把整个项目根目录作为公开静态目录。

### 3. HTTPS 与启动

开启 **Force HTTPS**，点击 **Reload**，访问 Web 页列出的站点域名。访问 `/api/health` 应返回 `{"status":"ok"}`。

如实际域名不是 `5289le.pythonanywhere.com`，在 WSGI 文件导入 `application` **之前**加入：

```python
import os
os.environ['ALLOWED_HOSTS'] = '你的实际域名'
```

`ALLOWED_HOSTS` 不包含 `https://` 或路径；多个域名用逗号分隔。

## 上传文档故障排查

| 现象 | 检查方法 |
| --- | --- |
| 文档解析失败或资源不足 | 先尝试小型 UTF-8 TXT；复杂 PDF/DOCX 可拆分或转为 TXT。查看 Web 页 error log |
| 控制台可用，但网页解析失败 | 确认项目 `.venv/bin/python` 存在且依赖已装在该环境。嵌入式 WSGI 的 `sys.executable` 可能不是 Python，本项目会优先使用项目虚拟环境 |
| 虚拟环境放在其他目录 | 在 WSGI 导入前设置 `os.environ['POLICY_ASSIST_PYTHON'] = '/实际环境/bin/python'`，保存并 Reload |
| 未识别到文字 | 文件可能是扫描件，需先进行 OCR；本项目不提供 OCR |
| 文件或页数过大 | 每份最多 5 MiB、40 页 PDF、150,000 字符；拆分后再上传 |
| 上传成功但没找到依据 | 检索采用关键词匹配，尝试原文中的词，或点击“浏览全文选择依据” |
| 修改后还是旧界面 | 确认 ZIP 上传到正确目录、已解压到项目根目录、点击 Reload 后强制刷新 |
| 身份失效或记录消失 | 检查 HTTPS、浏览器 Cookie，以及原数据库和 `session.secret` 是否保留；不要反复更换密钥 |

解析过程另有 15 秒超时和资源限制，即使文件满足大小限制，也可能因复杂结构或平台资源不足而失败。

## 保存与平台额度

数据库和自动生成的密钥位于项目 `data/`，普通代码更新与 Reload 不主动清空这些文件。平台磁盘容量仍有限，重要核查记录请导出，并做好独立备份。

免费账号的 Web App 有到期限制；按 Web 页显示的日期续期。额度与可选功能以 [PythonAnywhere 免费账号说明](https://help.pythonanywhere.com/pages/FreeAccountsFeatures/) 和当前账号控制台为准。

参考：[官方 Flask / WSGI 设置](https://help.pythonanywhere.com/pages/Flask/)、[重新加载 Web App](https://help.pythonanywhere.com/pages/ReloadWebApp/)。

## 可选 AI 服务

更新代码本身不会开启付费模型调用。需要启用时，按 [AI 接入配置](docs/AI_SETUP.md#pythonanywhere-配置) 设置 WSGI 环境、私有密钥文件和配额，再 Reload。未配置时界面保留手动核查。
