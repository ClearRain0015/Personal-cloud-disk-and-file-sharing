# 个人网盘

《安全开发模型及安全编程》小组项目。用 Django 实现私有文件管理和可撤销的文件分享。

## 在 Windows 启动

在 PowerShell 进入本目录后运行以下命令。首次启动前安装 Python 3.12 或更新版本。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8765
```

打开 [本机网盘](http://127.0.0.1:8765/)，注册后即可上传文件。需要使用运维后台时，执行以下命令创建管理员，然后访问 `/ops/`。

```powershell
.\.venv\Scripts\python.exe manage.py createsuperuser
```

本地数据默认保存在 `.local/`。SQLite 保存账户、文件归属、分享状态和操作记录，原文件保存在 `.local/files/`。单文件上限 20 MiB，每个用户 200 MiB，回收站中的文件继续占用空间。

## 演示路径

1. 注册两个账号。用第一个账号上传一个 UTF-8 文本文件或一张 PNG、JPEG 图片，打开文件页查看预览。
2. 创建一条「持链接的任何人」分享。复制链接，在隐私窗口打开并下载。
3. 创建一条「指定账号」分享，填入第二个账号的用户名。同一链接在匿名窗口打不开，登录第二个账号后可以打开。
4. 回到第一个账号，在分享管理撤销链接，然后用第二个账号再次访问。接着将文件移入回收站并恢复，验证原分享仍失效。
5. 查看操作记录。下载记录表示服务端已放行请求，客户端接收文件的进度由浏览器管理。

分享链接只在创建结果页显示一次。预览支持不超过 256 KiB 的 UTF-8 文本（`.txt`、`.md`、`.csv`、`.log`）和不超过 5 MiB 的 PNG、JPEG。文本按普通文本显示，图片经解码后缩放并重新编码。

## 权限与回归检查

| 请求 | 放行条件 | 实现位置 |
| --- | --- | --- |
| 文件详情、下载、预览、重命名 | 当前用户拥有该文件，文件处于正常状态 | `drive/services.py` 的 `owned_files`，`drive/views.py` 的各入口 |
| 分享详情、预览、下载 | 链接在有效期内、未撤销、原文件正常；指定账号分享还要求当前用户匹配 | `drive/services.py` 的 `share_access` |
| 撤销、移入回收站和恢复 | 仅所有者可操作，状态变更走带 CSRF 校验的 POST | `drive/services.py` 的 `change_file`、`revoke_share` |
| 账户管理和全局审计 | 运维后台仅对工作人员开放，账户管理限超级用户，审计记录按权限只读 | `drive/admin.py` |

匿名访问的凭证是链接。应用仅保存随机令牌摘要，分享响应设为禁止缓存，Django 日志过滤分享路径。撤销对提交成功后的新请求生效。所有者可以阅读自己的操作记录，运维后台可查看登录失败等全局事件。

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test
```

用例使用独立数据库和临时目录，覆盖账号、对象级隔离、匿名分享和指定账号分享、撤销、恢复、预览、CSRF、输入转义和超限上传。组内可把指定接收人和撤销测试的运行结果纳入答辩证据链。

## 演示环境部署

- 使用生产 WSGI 服务加载 `config.wsgi:application`。环境变量 `DRIVE_MODE=production` 关闭调试，`DRIVE_SECRET_KEY` 从部署环境注入，`DRIVE_HOSTS` 填写实际域名。生产模式默认关闭注册，可在运维后台预建演示账号，或用 `DRIVE_PUBLIC_REGISTRATION=1` 启用注册。
- 在 Nginx 终止 HTTPS，限制上传请求体为 `21m`，对登录和匿名分享路由配置请求频率上限。若反向代理与应用通过本机回环通信，代理应覆盖 `X-Forwarded-Proto` 和 `X-Real-IP`，应用可设置 `DRIVE_TRUST_PROXY=1` 读取它们。代理的访问日志和错误采集应过滤 `/s/` 下的原始 URL。
- 运行 `manage.py collectstatic --noinput` 后，将 `.local/static/` 映射为公开 `/static/`。通过 `DRIVE_DATA_DIR` 可指定数据目录，数据库和私有文件目录应位于任何公开映射之外。部署后应检查下载入口、HTTPS 和代理日志中的实际行为。
- 使用生产配置执行 `manage.py check --deploy`。若部署域名和子域都长期支持 HTTPS，可设置 `DRIVE_HSTS_SUBDOMAINS=1`。确认接受预加载策略后可设置 `DRIVE_HSTS_PRELOAD=1`。两个选项根据实际域名条件决定。
- 备份时暂停写入，配套保存数据库和私有文件目录。恢复演练后，验证文件所有权、分享状态与预览访问。当前配置面对单机演示环境，SQLite 写事务串行处理。

[Django 部署检查清单](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/)
