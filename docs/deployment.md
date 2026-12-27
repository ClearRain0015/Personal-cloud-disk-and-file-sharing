# Ubuntu 部署手册

新机部署采用 Ubuntu 24.04、Python 3.12 和 MySQL 8.4 LTS。请将示例域名 `drive.example.com` 换成实际域名。对外开放 80/443，SSH 仅允许运维地址访问，MySQL 只监听本机。

<a id="deployment-scope"></a>
## 部署图与适用环境

![课堂验收环境部署图](uml/deployment.svg)

[部署图源文件](uml/deployment.puml)沿用 2026-12-13 课堂验收时的配置。各环境的版本和用途如下。

| 用途 | 运行环境 | 代码来源与验证范围 |
| --- | --- | --- |
| 课堂验收记录 | Ubuntu 22.04、Python 3.10、MySQL 8.0 | 图中的 `develop-modular` 为当时更新分支。本次没有登录云主机复核 |
| 新机部署方案 | Ubuntu 24.04、Python 3.12、MySQL 8.4 LTS | 使用本包源码，按下文配置 Nginx、uWSGI、扫描服务和维护任务。若从 Git 部署，先确认版本与提交包一致 |
| 本次本地复核 | Windows、Python 3.14.7、MySQL 8.0.46 | 使用提交包源码及 Django 测试客户端，验证迁移、自动化测试与[备份恢复](test-report.md#restore-s23) |

本地复现请参照[环境变量示例](../.env.example)和[运行步骤](../README.md)。自动发布和证书续期由云主机负责，包内不含真实凭据。

## 切换到 main 整合版

课堂验收时自动更新任务跟踪 `develop-modular`。切换到 `main` 前，先在独立环境验证，再修改发布任务跟踪的分支。

1. 备份数据库和私有目录。MySQL 环境先执行 `python manage.py migrate`，再用 `python manage.py showmigrations` 确认所有迁移均已生效，包括 `sharing.0005_delivery_windows_name_length`。SQLite 旧项目需另建 MySQL 库，导入并核对历史数据。
2. 公开注册默认开启，设置 `DRIVE_PUBLIC_REGISTRATION=0` 可关闭。执行 `collectstatic` 后重启应用。
3. 参照 [Nginx 模板](../deploy/nginx/cloud-drive.conf)在 `http` 上下文更新 `map` 和日志格式，检查 HTTP 与 HTTPS 站点的访问日志均隐藏 `/s/` 下的令牌。执行 `nginx -t` 后重新加载配置。旧路径会把令牌发给反向代理，外层代理及错误日志也要单独检查。新建分享统一使用带 `#` 的链接。

## 运行环境升级要求

2026-12-16 复查发现，课堂机上次验收使用的 Python 3.10 无法安装 [Pillow 13.0.0](https://pypi.org/project/pillow/13.0.0/)。依赖清单为旧环境保留 12.3.0，该版本仍有[公开安全公告](https://pypi.org/pypi/pillow/12.3.0/json)。旧环境执行 Git 更新无法消除这项风险。新部署采用 Python 3.12，课堂机在下次对公网开放前应先升级运行环境。

在独立环境准备 Python 3.12、同版本的 uWSGI Python 插件及新虚拟环境。先核对备份可恢复，再按下文安装、检查和切换。用应用与扫描服务各自的解释器执行 `.venv/bin/python -c "import sys, PIL; print(sys.version, PIL.__version__)"`，确认 Pillow 为 13.0.0。验证上传、后台检测、图片预览和原件下载，保留原环境供回滚。不要直接覆盖运行中的虚拟环境。

## 课堂环境配置与回滚方案

课堂云主机使用 IP 证书，需保留证书路径、80 端口验证目录及自动续期任务。下文的域名示例用于新主机。

| 项目 | 课堂环境 |
| --- | --- |
| 系统 | Ubuntu 22.04，Python 3.10，Nginx 1.18，uWSGI 2.0.20，MySQL 8.0 |
| 入口 | HTTP 80 保留 ACME 验证路径，其他请求跳转到 HTTPS 443。静态资源由 Nginx 读取，动态请求由 uWSGI 的两个工作进程处理 |
| 运行目录 | /opt/cloud-drive 指向当前版本，环境变量从 /etc/cloud-drive/app.env 注入。私有文件保存在 /var/lib/cloud-drive |
| 后台任务 | cloud-drive-scan.timer 执行内容检测，cloud-drive-maintenance.timer 每日维护，certbot-ip.timer 在开机后和每 6 小时检查续期 |
| 更新 | cloud-drive-update.timer 开机约 90 秒后开始检查，此后约每 5 分钟从 develop-modular 拉取可快进的提交。执行 systemctl start cloud-drive-update.service 可立即检查 |

云端 Git 拉取超时时，发布任务会通过 GitHub 官方 API 核对提交号。若有新提交或无法核对，则重试 Git 拉取。只有 Git 拉取成功且提交可快进才会切换版本。可用 `journalctl -u cloud-drive-update.service -n 30 --no-pager` 查看结果。

手动切换前记录 `readlink -f /opt/cloud-drive` 和 `cat /opt/cloud-drive/.revision`，备份 Nginx 站点、systemd 单元和同一时点的数据库与私有文件。发布任务仅自动备份数据库到 /var/backups/cloud-drive，不能替代文件备份。

回滚时先停止 cloud-drive-update.timer，确认没有发布任务正在运行。若仅代码变更且数据库兼容，将 /opt/cloud-drive 链接切回记录的旧版本。若数据库不兼容，先暂停写入、扫描和维护，隔离验证同批次备份后再恢复数据及文件。若入口协议有变化，必须成对恢复 Nginx 配置和 systemd 单元。

~~~bash
sudo systemctl daemon-reload
sudo nginx -t && sudo systemctl restart cloud-drive && sudo systemctl reload nginx
sudo systemctl is-active cloud-drive nginx mysql
sudo journalctl -u cloud-drive -n 20 --no-pager
~~~

检查 HTTPS 的 /api/v1/session/ 返回 200，验证登录、上传、下载和分享。恢复扫描和维护任务，确认远端已修复后再启动发布定时器。

## 1. 安装依赖与准备目录

在干净的 Ubuntu 主机配置 [MySQL 官方 APT 仓库](https://dev.mysql.com/doc/mysql-apt-repo-quick-guide/en/)，选择 mysql-8.4-lts 软件源，再安装以下依赖。

~~~bash
sudo apt update
sudo apt install nginx uwsgi-core uwsgi-plugin-python3 mysql-server certbot python3.12-venv python3.12-dev \
  build-essential pkg-config libmysqlclient-dev
sudo adduser --system --group --home /var/lib/cloud-drive cloud-drive
sudo install -d -m 0750 /etc/cloud-drive
sudo install -d -o cloud-drive -g cloud-drive -m 0700 /var/lib/cloud-drive
~~~

将已验收的代码检出到 /opt/cloud-drive。代码及其虚拟环境由部署账号更新，cloud-drive 服务账号需要读取及执行权限。应用私有目录在 /var/lib/cloud-drive。

~~~bash
cd /opt/cloud-drive
python3.12 -m venv .venv
.venv/bin/python -m pip install --upgrade 'pip>=26.2'
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
sudo install -d -o cloud-drive -g www-data -m 0755 /opt/cloud-drive/staticfiles
~~~

## 2. 初始化 MySQL

在 MySQL 服务端配置中设置 bind-address=127.0.0.1，并重启 mysql。通过本机的 MySQL 管理账号执行以下 SQL，将两个密码占位值换成独立的随机密码。开发环境可使用单独的开发账号和数据库。

~~~sql
CREATE DATABASE cloud_drive CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER 'cloud_drive_app'@'127.0.0.1' IDENTIFIED BY '<runtime password>';
CREATE USER 'cloud_drive_migrate'@'127.0.0.1' IDENTIFIED BY '<migration password>';
GRANT SELECT, INSERT, UPDATE, DELETE ON cloud_drive.* TO 'cloud_drive_app'@'127.0.0.1';
GRANT ALL PRIVILEGES ON cloud_drive.* TO 'cloud_drive_migrate'@'127.0.0.1';
~~~

SQL 仅用于运维初始化，应用请求的数据访问由 Django ORM 完成。若数据库位于独立私网主机，应限制来访地址，并配置数据库 TLS 和受信 CA。单机部署使用此处的回环地址。

## 3. 注入环境并执行迁移

创建仅 root 可读的 /etc/cloud-drive/app.env 和 /etc/cloud-drive/migrate.env，权限设为 0600。用 Python 的 secrets 模块生成 SECRET_KEY，配置文件本身放在 Git 之外。

~~~ini
DJANGO_SETTINGS_MODULE=config.settings.prod
SECRET_KEY=<random secret>
ALLOWED_HOSTS=drive.example.com
DB_NAME=cloud_drive
DB_USER=cloud_drive_app
DB_PASSWORD=<runtime password>
DB_HOST=127.0.0.1
DB_PORT=3306
PRIVATE_STORAGE_ROOT=/var/lib/cloud-drive
~~~

migrate.env 采用相同配置，只将 DB_USER、DB_PASSWORD 换成迁移账号的凭据。若需要调整整批上传的总字节上限，将 UPLOAD_MAX_BYTES 与 Nginx client_max_body_size 同步，给 multipart 留出开销。

~~~bash
sudo systemd-run --wait --pipe --uid=cloud-drive \
  -p WorkingDirectory=/opt/cloud-drive -p EnvironmentFile=/etc/cloud-drive/migrate.env \
  /opt/cloud-drive/.venv/bin/python manage.py migrate --noinput

sudo systemd-run --wait --pipe --uid=cloud-drive \
  -p WorkingDirectory=/opt/cloud-drive -p EnvironmentFile=/etc/cloud-drive/app.env \
  /opt/cloud-drive/.venv/bin/python manage.py collectstatic --noinput

sudo systemd-run --wait --pipe --uid=cloud-drive \
  -p WorkingDirectory=/opt/cloud-drive -p EnvironmentFile=/etc/cloud-drive/app.env \
  /opt/cloud-drive/.venv/bin/python manage.py check --deploy
~~~

首次部署可用相同 EnvironmentFile 执行 manage.py createsuperuser 创建运维超级用户。运维后台为 /ops/，账号管理限超级用户，审计查看需要 audit.view_auditlog 权限。系统审计页为 /audit/。

## 4. 启动 uWSGI 与 Nginx

将 [uWSGI 服务及维护单元](../deploy/systemd/)复制到 /etc/systemd/system/，由 systemd 管理应用和每日清理。应用进程使用 cloud-drive 用户，Nginx 通过 www-data 组连接 /run/cloud-drive/uwsgi.sock（0660）。使用与系统 Python 插件相同版本的解释器创建虚拟环境。Nginx 加载 uwsgi_params，通过 uwsgi_pass 转发给 config.wsgi:application。私有目录权限为 0700，套接字组权限仅用于转发。

~~~bash
sudo install -m 0644 deploy/systemd/cloud-drive.service /etc/systemd/system/
sudo install -m 0644 deploy/systemd/cloud-drive-maintenance.service /etc/systemd/system/
sudo install -m 0644 deploy/systemd/cloud-drive-maintenance.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now cloud-drive.service cloud-drive-maintenance.timer
~~~

先获取域名 TLS 证书。采用 Certbot standalone 时，确认域名已解析且公网 80 端口可以验证，并在申请证书期间释放该端口。若使用课程平台提供的证书，将证书和私钥路径替换为实际位置。

~~~bash
sudo systemctl stop nginx
sudo certbot certonly --standalone -d drive.example.com
~~~

复制 [Nginx 配置](../deploy/nginx/cloud-drive.conf)到 /etc/nginx/sites-available/cloud-drive，在该副本中更新域名和证书路径，然后启用站点。

~~~bash
sudo ln -s /etc/nginx/sites-available/cloud-drive /etc/nginx/sites-enabled/cloud-drive
sudo nginx -t
sudo systemctl enable --now nginx
sudo systemctl reload nginx
~~~

静态映射只指向 /opt/cloud-drive/staticfiles/。浏览器对私有文件的请求由 Django 授权。Nginx 为 Django 提供可信的代理协议和客户端 IP 头，请求日志只记录方法、路径和状态等元数据。证书续期可采用服务提供方的自动续期流程；使用 standalone 续期时，应配置维护窗口及 nginx 启停钩子，再用 certbot renew --dry-run 验证。

## 内容检测服务

生产环境使用本机 clamd 的 Unix 套接字与 Tesseract。以 Ubuntu 24.04 为例，部署时先安装组件，再按本文的 systemd 环境执行迁移。病毒库由 freshclam 更新，确认首次同步成功后启动 clamd。将 /etc/clamav/clamd.conf 的 StreamMaxLength 和 MaxFileSize 调至至少 50M，MaxScanSize 至少 100M，启用 AlertExceedsMax，确保 cloud-drive 账号可访问套接字。若 clamd 默认关闭版本查询，在本机套接字上启用 EnableVersionCommand，扫描器需要读取病毒库版本。部署目录使用 /opt/cloud-drive，私有文件留在 /var/lib/cloud-drive。

~~~bash
sudo apt install clamav-daemon clamav-freshclam tesseract-ocr tesseract-ocr-chi-sim tesseract-ocr-eng poppler-utils
/usr/bin/pdftoppm -v
/usr/bin/tesseract --list-langs
sudo usermod -aG clamav cloud-drive
sudo systemctl enable --now clamav-freshclam
sudo systemctl enable --now clamav-daemon
sudo systemctl restart clamav-daemon
sudo install -m 0644 deploy/systemd/cloud-drive-scan.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now cloud-drive-scan.timer
sudo systemctl start cloud-drive-scan.service
sudo journalctl -u cloud-drive-scan.service -n 30
~~~

应用与任务使用相同的 DJANGO_SETTINGS_MODULE=config.settings.prod。默认 CLAMD_SOCKET=/run/clamav/clamd.ctl、CONTENT_OCR=1、OCR_LANG=chi_sim+eng。开发设置默认使用应用内的文本和图片基础校验。EXE、ZIP 和 Office 始终要求 clamd，PDF 需要后台提取文本。缺少扫描引擎时相关文件保持受限。

PDF OCR 复用 `CONTENT_OCR`。生产默认开启，本地开发默认关闭。在 Linux 扫描环境检查上述两个命令和 `chi_sim`、`eng` 语言包。启用时，无文本页和含图片的页面经 Poppler 渲染后送入本机 Tesseract，纯文本页直接提取。未启用时仅解析文字层，无可提取文字的页面仍会隔离。图文混排中的图片需要启用 OCR 才能检查。扫描服务需能执行 `/usr/bin/pdftoppm` 与 `/usr/bin/tesseract`。

部署本版前先安装依赖，将 `content_safety/lexicon/` 随代码发布，重启 Web 进程，并用相同配置运行扫描任务。词表和检测算法的版本变化会触发旧记录复检。可上传只包含合成地址“家庭住址：示例路123号”的扫描 PDF，等待检测后核对 `findings.address` 和 `private`，确认普通公开分享被拒。

手动执行 `python manage.py scan_content --limit 50` 可处理一批文件。首次升级后的历史文件和策略版本变化的文件需复检后开放。定时器在上轮任务结束 30 秒后继续处理，优先处理未检测记录。失败后按 2 分钟起步退避，最长 6 小时。定时任务也会复核超过 24 小时的可用结果。运维人员可在隔离区手动发起复检。

对每份文件最多提取 200 万字符。PDF 最多 150 页，按可提取文本检测，加密或缺失可读取文本的页面进入隔离复核。OCR 支持 JPEG 和 PNG。ZIP 最多 200 个条目、解压后合计 32 MiB，仅解析 UTF-8 文本及启用 OCR 时的图片。DOCX/XLSX/PPTX 读取包内 XML（含幻灯片文本）。加密、嵌套和无法覆盖的条目进入隔离。隔离采用私有存储加访问控制，永久删除完成后释放配额。

## 5. 验收、维护和恢复

~~~bash
curl -I http://drive.example.com/
curl -I https://drive.example.com/account/login/
sudo systemctl status cloud-drive
sudo journalctl -u cloud-drive -n 50
sudo systemctl restart cloud-drive
sudo systemctl stop cloud-drive
sudo systemctl start cloud-drive
~~~

- 使用不同账号核对文件归属、分享历史权限和审计日志，使用匿名访客核对提取密码、撤销及下载限次。
- 在 HTTPS 浏览器确认 Session Cookie 安全属性。核对 Nginx 日志、审计 IP 以及 uWSGI 套接字的属组与权限。
- 运行 `python manage.py check_drive_usage` 可只读核对所有已初始化网盘的已用字节与文件元数据。正常、回收站和待清理文件计入合计。输出 `checked` 和 `differences`；发现差额时列出账号 ID、登记字节和文件合计，并以非零状态退出。命令不会修正配额或扫描磁盘内容。
- 日常维护由 cloud-drive-maintenance.timer 重试待清理文件并删除过期会话和限速窗口。清理孤儿文件前先停应用和维护任务，再用同一环境执行 manage.py maintain_cloud_drive --prune-orphans-offline。
- 一致备份可在维护窗口停写，再生成 MySQL 逻辑备份和私有存储归档，连同版本与权限清单保存到访问受限的备份位置。演练恢复时将同一批次的数据库和文件恢复到隔离环境，验证文件完整、授权仍生效、配额与日志一致。
- 更新时备份后执行迁移与静态收集，再重启服务。需要回滚时匹配代码、迁移状态和同批次的数据与私有文件。
