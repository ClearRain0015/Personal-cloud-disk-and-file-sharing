# 基于 Django 的个人网盘与可控文件共享系统

Personal Cloud Drive and Controlled File Sharing System

这是安全软件开发课程的小组项目。用户可在个人空间内整理文件，也可以为单个文件创建带有效期、提取密码、下载上限与访问权限的共享链接。

## 功能

| 模块 | 可用功能 |
| --- | --- |
| 账户 | 注册、登录、退出、修改密码、维护资料，支持关闭公开注册，注册、登录和提取密码限速 |
| 个人网盘 | 上传、在线预览、下载、移动、重命名、搜索，管理文件夹和容量，通过回收站恢复或永久删除文件 |
| 积分中心 | 每日签到得 10 分，50 分兑换 100 MiB 永久容量，查看积分与兑换明细 |
| 可控分享 | 同一文件可创建多条链接，分别设置有效期、提取密码、下载上限、接收账号和访问权限，同一请求重复提交只创建一次，可查看最近下载、全部分享动态或撤销链接 |
| 可签收交付 | 指定账号下载后主动签收。交付单保留原名、SHA-256、首次放行和签收时间，撤销后仍可查阅 |
| 内容安全 | 敏感词与隐私识别、文件指纹、病毒扫描、隔离复检、下载确认，配置见[部署手册](docs/deployment.md) |
| 审计 | 查看个人操作记录。运维后台提供账号管理和按权限查看的只读审计 |

公开注册时，系统会在用户名后自动添加全站唯一的随机数字后缀，例如 `小雨#1234`。登录和指定接收账号时请使用完整用户名。原有账号不变。注册和修改账号密码时至少需要 10 个字符，只能使用英文大写字母、小写字母、数字和 `@ _ - ! /` 这五种符号，四类字符各至少一个。

默认配额为每位用户 1 GiB。可多选或拖放上传，每批最多 30 个文件，合计默认不超过 50 MiB。支持 JPEG、PNG、MP4、PDF、DOCX、XLSX、PPTX、ZIP 和经确认的 EXE，也支持 UTF-8 文本、源码和项目配置（如 PY、C、CPP、JSON、YAML）；源码只按纯文本预览，不会执行。超出整批限制时不保存文件。批内逐个校验，部分失败时保留成功项并提示失败原因。后台检测服务负责复杂格式与生产环境扫描。MP4 校验容器结构和视频轨道，不对画面和音频进行内容识别。

上传、文件改名和新建文件夹按本机 Windows 11（NTFS、默认不区分大小写）实测的普通名称规则处理。名称最长 255 个 UTF-16 单元（含扩展名），保留原字符，不做 Unicode 归一化。中文全角冒号、组合字符、表情和零宽连接符均可使用；拒绝 Windows 禁用的半角字符 `\ / : * ? " < > |`、U+0000 至 U+001F、末尾半角空格或英文句点，以及单独的 `NUL`。本机可正常创建的 `NUL.txt`、`COM1.txt` 等不再被历史设备名名单拦截；这些名称在旧版 Windows 上下载时可能需要另存为其他名称。不涵盖扩展路径或目录大小写敏感模式。敏感词、扩展名白名单、容量和文件内容安全审核照旧。

已有部署升级前请备份数据库，并停止 Web 写入，执行 `python manage.py migrate` 后再启动。迁移会扩大名称字段并更新现有重名键，不改原文件名、私有存储对象或共享链接。

只有 JPEG、PNG 和 UTF-8 文本（TXT、MD、CSV、LOG）支持在线预览，分享时可选“仅查看”或“允许下载”。**PDF 仅支持下载原件，不能创建“仅查看”链接。** 分享默认有效期为 24 小时。未指定接收账号时，持有链接的访客无需注册或登录；指定后，访问者须以该账号登录。

回收站内的文件继续占用配额。恢复时优先回到原目录，原目录已删除时回到根目录。移入回收站会使当时已有的分享失效。

## 分批送审与定向交付的两分钟演示

提前上传一张无敏感信息的 PNG 评审图和一份带可提取文字的 PDF 报告，等两份文件检测通过。在文件列表点击“创建分享”。每条链接只在创建成功页显示一次，请复制完整链接，保留 `#` 及其后面的内容。

| 场景 | 发送方设置 | 接收方操作与预期结果 |
| --- | --- | --- |
| 普通分享 · PNG 评审图 | 选择“仅查看”，留空接收账号、提取密码和下载次数上限 | 访客在未登录的无痕窗口打开链接，点击“预览”即可看图，页面没有“下载原件”按钮 |
| 定向交付 · PDF 报告 | 选择“允许下载”，指定助教账号，有效期 24 小时，限下载 1 次，勾选“创建交付单，要求接收人签收” | 其他账号访问被拒。助教登录指定账号，点击“下载原件”，核对报告后回到分享页点击“确认收到” |

**分两批送审**时，同一张 PNG 只上传一次。按上表创建两条链接，A 有效期设为 1 小时，B 设为 24 小时。先用访客窗口确认两条链接都能预览。发送方在“分享记录”中按到期时间找到 A，只撤销 A。访客重新打开两条完整链接，A 已失效，B 仍能预览。发送方可分别查看两条链接的“访问记录”。

**核对签收**时，发送方在“分享记录”中打开 PDF 的“交付单”。服务器允许下载后，交付单显示“已放行下载”。助教点击“确认收到”后，发送方刷新页面可见“已签收”和签收时间。撤销分享后，原链接失效，交付单仍可查阅。撤销无法收回已下载的副本。

可选演示使用只含合成号码 `13800138000` 的测试文本。等待检测完成，先尝试普通公开分享，再改为指定账号，查看下载前风险提示。

首次升级需执行 `python manage.py migrate`。生产环境还需收集静态文件并重启应用，详见[部署手册](docs/deployment.md)。[交付接口](docs/backend-interfaces.md#可签收的交付单)说明各时间字段的含义。

## 架构

[架构导读与函数执行流程](docs/architecture/README.md) · [五页 draw.io XML](docs/architecture/flows.xml) · [Python 与 Django 随堂手册](docs/django-python.md)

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

`main` 已整合 `develop-modular` 和 `develop`。新功能请使用模块化接口，旧版路由的参数转换、响应差异和数据升级说明见[接口对照表](docs/backend-interfaces.md#legacy)与[整合说明](docs/技术文档.md)。
