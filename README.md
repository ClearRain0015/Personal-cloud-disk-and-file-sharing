# 基于 Django 的个人网盘与可控文件共享系统

Personal Cloud Drive and Controlled File Sharing System

这是安全软件开发课程的小组项目。用户可在个人空间内整理文件，也可以为单个文件创建带有效期、提取密码、下载上限与访问权限的共享链接。

## 功能

| 模块 | 可用功能 |
| --- | --- |
| 账户 | 注册、登录、退出、修改密码、维护资料，登录和提取密码限速 |
| 个人网盘 | 上传、下载、移动、重命名、搜索，管理文件夹和容量，通过回收站恢复或永久删除文件 |
| 积分中心 | 每日签到得 10 分，50 分兑换 100 MiB 永久容量，查看积分与兑换明细 |
| 可签收交付 | 指定账号下载后主动签收。交付单保留原名、SHA-256、首次放行和签收时间，撤销后仍可查阅 |
| 可控分享 | 创建及撤销单文件链接，设置有效期、密码、下载上限、接收账号和预览或下载权限，查询访问记录 |
| 内容安全 | 敏感词与隐私识别、文件指纹、病毒扫描、隔离复检、下载确认，配置见[部署手册](docs/deployment.md) |
| 审计 | 查看个人操作记录。运维后台提供账号管理和按权限查看的只读审计 |

默认配额为每位用户 1 GiB，单次上传上限为 50 MiB。支持 JPEG、PNG、UTF-8 文本、PDF、DOCX、XLSX、ZIP 和经确认的 EXE。后台检测服务负责复杂格式与生产环境扫描。图片和文本可预览，PDF 可作为附件下载。共享仅查看权限允许打开受控预览。分享默认有效期为 24 小时。指定接收账号后，访问者须以该账号登录。

回收站内的文件继续占用配额。恢复时优先回到原目录，原目录已删除时回到根目录。移入回收站会使当时已有的分享失效。

## 向助教交付报告的两分钟演示

1. 组员在文件列表选择“更多”中的“创建分享”。选择允许下载，指定助教账号，有效期 24 小时、限下载 1 次，勾选“创建交付单”，生成并复制完整链接。
2. 在另一个已登录账号的窗口打开链接，确认访问被拒。用助教账号打开同一链接，下载原件。
3. 组员刷新“分享记录”中的交付单，进度显示已放行下载。助教核对文件后点击“确认收到”，组员刷新后可看到签收时间。
4. 组员在交付单撤销分享。助教重新打开链接验证失效，组员仍可查看原记录。
5. 可选演示使用只含合成号码 `13800138000` 的测试文本。等待检测完成，先尝试普通公开分享，再改为指定账号，查看下载前风险提示。

首次升级需执行 `python manage.py migrate`。生产环境还需收集静态文件并重启应用，详见[部署手册](docs/deployment.md)。[交付接口](docs/backend-interfaces.md#可签收的交付单)说明各时间字段的含义。

## 架构

~~~text
浏览器 ── HTTPS ── Nginx ── Unix socket ── uWSGI / Django
                     │                         ├── Django ORM ── MySQL
                     └── 应用静态资源            └── 文件服务 ── 私有存储
~~~

应用以 Django 5.2 LTS 为核心，前端使用模板、CSS 和原生 JavaScript，数据库为 MySQL 8.x。文件内容写入私有目录，服务器使用独立的随机标识定位文件。原始共享令牌保留在链接片段中，数据库保存其摘要。Django 在每次读取前检查当前权限、文件状态、分享时效及撤销情况，MySQL 行锁保护配额与并发下载计数。

## 本地运行

1. 准备 Python 3.12 或兼容此依赖版本的 Python 3.14，并创建 MySQL 8.x 开发库和开发账号。自动化测试还需要创建及删除独立测试库的权限。
2. 创建虚拟环境，安装依赖。Ubuntu 需要 MySQL 客户端开发库及编译工具，Windows 使用对应的 mysqlclient wheel。
3. 按 [.env.example](.env.example) 在当前 shell 注入 SECRET_KEY、DB_NAME、DB_USER、DB_PASSWORD。默认连接 127.0.0.1:3306，文件保存到项目的 private_storage/。
4. 执行迁移，然后打开浏览器访问本机 8000 端口。注册后可上传文件和创建分享。

~~~bash
python -m venv .venv
# Linux: source .venv/bin/activate
# PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python manage.py migrate
python manage.py runserver
~~~

## 测试与部署

~~~bash
python manage.py test --noinput
python manage.py check
python manage.py check --deploy --settings=config.settings.prod
python -m bandit -r core config accounts drive sharing audit points content_safety manage.py -ll
~~~

生产配置需要与证书匹配的域名或公网 IP、密钥及绝对私有目录路径。按 [Ubuntu 部署手册](docs/deployment.md)安装 Nginx、uWSGI 与 MySQL，并配置 HTTPS、数据库角色、静态目录和 systemd 服务。

## 课程资料

| 资料 | 内容 |
| --- | --- |
| [后端接口与前端接入手册](docs/backend-interfaces.md) | 同源 JSON、页面表单、文件下载与前端调用示例 |
| [项目章程](docs/project-charter.md) | 范围、角色与阶段交付 |
| [需求规格 SRS](docs/srs.md) | 功能、非功能与安全需求 |
| [系统设计 SDD](docs/sdd.md) | 模块、[类图](docs/uml/classes.svg)、事务、业务流程与安全设计 |
| [实施计划](docs/implementation-plan.md) | 第一阶段通过评审的实施路线 |
| [威胁模型](docs/threatmodel.md) | [信任边界图](docs/uml/data-flow.svg)、22 项 STRIDE 风险及验证状态 |
| [测试计划](docs/test-plan.md)与[报告](docs/test-report.md) | [71 条用例明细](docs/test-cases.md)、[自动化执行索引](docs/test-evidence.md)与验收状态 |

main 保存项目说明及通过验收的版本。develop-modular 以模块化 MySQL 版本为基础，集成来自原 develop 的特色功能。
