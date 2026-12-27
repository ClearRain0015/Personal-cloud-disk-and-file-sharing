# 基于 Django 的个人网盘与可控文件共享系统

Personal Cloud Drive and Controlled File Sharing System

这款个人网盘支持文件管理和定向分享。同一份文件可生成多条链接，分别设置权限、期限和下载次数。

## 功能

| 模块 | 可用功能 |
| --- | --- |
| 账户 | 注册、登录、退出、改密和资料管理。可关闭公开注册，限制注册、登录和提取密码的尝试次数 |
| 个人网盘 | 批量上传、移动和回收，搜索、预览、下载、改名、管理目录和恢复文件 |
| 积分中心 | 每日签到得 10 分，50 分兑换 100 MiB 永久容量，查看积分与兑换明细 |
| 可控分享 | 设置期限、提取密码、下载上限、接收账号和权限。可查访问记录、单独撤销链接，重复提交只创建一次 |
| 可签收交付 | 指定账号下载后主动签收。交付单保留原名、SHA-256、首次放行和签收时间，撤销后仍可查阅 |
| 内容安全 | 敏感词与隐私识别、文件指纹、病毒扫描、隔离复检、下载确认，配置见[部署手册](docs/deployment.md) |
| 审计 | 查看个人操作记录。运维后台提供账号管理和按权限查看的只读审计 |

## 账号与文件管理

新账号会自动添加随机数字后缀，如 `小雨#1234`。普通用户可用邮箱或完整用户名登录。未绑定邮箱的老账号可用完整用户名登录后在个人资料补填邮箱。指定分享接收人和管理员登录仍使用用户名。密码至少 10 位，只能使用英文大写字母、小写字母、数字和 `@ _ - ! /`，每类至少一个。

初始空间为 1 GiB。可多选或拖放上传，每批最多 30 个文件，默认合计不超过 50 MiB。超限则取消整批上传，否则逐项校验，保留成功项并提示失败原因。

支持 JPEG、PNG、MP4、PDF、DOCX、XLSX、PPTX、ZIP、经确认的 EXE，以及 UTF-8 文本、源码和配置文件（如 PY、C、CPP、JSON、YAML）。系统将源码当作文本处理，不执行代码。复杂格式和生产环境的文件由后台扫描。MP4 只检查容器结构和视频轨道，不分析画面与音频。

列表自动更新扫描状态。扫描中、等待重试或已隔离的文件无法下载和分享。当页可批量移动或回收，失败时整批回滚。上传、改名和分享失败的原因见“我的操作”。

同一目录下，文件和文件夹不能重名。新建、上传、改名、移动和恢复时均检查冲突。旧数据中的重名项保持原样。

文件名按 Windows 11 默认 NTFS 规则比较，含扩展名最长 255 个 UTF-16 单元。允许的字符和兼容性限制见[文件命名规则](docs/backend-interfaces.md#file-names)。

升级前先备份数据库、暂停写入，再执行 `python manage.py migrate`。迁移会更新名称索引，保留原名、原件和已有链接。

## 分享与预览

JPEG、PNG 和 UTF-8 文本（TXT、MD、CSV、LOG）支持“仅查看”或“允许下载”。**PDF 只能下载原件。** 链接默认有效期为 24 小时。未指定接收人时，访客可凭链接访问。指定后须用对应账号登录。

移入回收站后，文件仍占用空间，原分享链接失效。恢复时优先放回原目录，原目录已删除则放回根目录。

## 网盘内 3D 跑酷试玩

登录后从左侧“个人中心”进入“奶龙快跑”。积分、道具和排行榜规则见[试玩与部署说明](docs/runner.md)。

## 管理员登录与运维

在登录页选择“管理员登录”，使用已启用的工作人员账号进入运维中心。普通用户从“用户登录”进入网盘。两类登录共用限流和会话机制。超级用户可在“认证和授权 → 用户”中设置工作人员状态和具体权限。自助注册只创建普通账号。

运维中心可按授权查看空间用量、积分流水、跑酷成绩和交付记录。处理违规分享时，在“分享管理”中勾选记录，选择“撤销所选分享”并确认。处理不合适的榜单昵称时，在“跑酷成绩与道具”中选择“重置排行榜昵称”。两项操作均写入审计日志，保留交付凭证及游戏资产。完整路由与授权范围见[运维接口](docs/backend-interfaces.md#ops)。

## 分享与签收演示

上传一张不含敏感信息的 PNG 评审图和一份可提取文字的 PDF 报告。检测通过后点击“创建分享”。链接只显示一次，复制时请保留 `#` 及其后的内容。

| 场景 | 发送方设置 | 接收方操作与预期结果 |
| --- | --- | --- |
| 普通分享 · PNG 评审图 | 选择“仅查看”，留空接收账号、提取密码和下载次数上限 | 访客在未登录的无痕窗口打开链接，点击“预览”即可看图，页面没有“下载原件”按钮 |
| 定向交付 · PDF 报告 | 选择“允许下载”，指定助教账号，有效期 24 小时，限下载 1 次，勾选“创建交付单，要求接收人签收” | 其他账号访问被拒。助教登录指定账号，点击“下载原件”，核对报告后回到分享页点击“确认收到” |

**分批送审**　为同一张图创建两条链接，A 有效期 1 小时，B 有效期 24 小时。确认访客可预览后，在“分享记录”中撤销 A。此时 A 失效，B 仍可预览，两条链接各自保留访问记录。

**核对签收**　发送人自行转发 PDF 链接。交付单依次显示“已生成链接”“已访问”“已放行下载”。助教点击“确认收到”后，刷新交付单即可查看签收时间。撤销链接会保留交付记录，无法收回已下载的副本。

**敏感信息提示**　用只含测试号码 `13800138000` 的文本分别尝试公开分享和指定账号分享，检查下载前的风险提示。

生产环境升级后还需收集静态文件并重启应用，见[部署手册](docs/deployment.md)。交付时间字段见[交付接口](docs/backend-interfaces.md#可签收的交付单)。

## 架构

[架构导读与函数执行流程](docs/architecture/README.md) · [五页 draw.io XML](docs/architecture/flows.xml)

~~~text
浏览器 ── HTTPS ── Nginx ── Unix socket ── uWSGI / Django
                     │                         ├── Django ORM ── MySQL
                     └── 应用静态资源            └── 文件服务 ── 私有存储
~~~

前端使用 Django 模板、CSS 和原生 JavaScript。Django 5.2 通过随机存储键读取私有文件，每次访问都检查权限、文件状态和链接有效性。原始令牌在链接片段中，数据库只保存摘要。MySQL 8.x 通过行锁控制配额和下载计数。

## 本地运行

1. 准备 Python 3.12 或 3.14，创建 MySQL 8.x 开发库和账号。运行测试还需创建和删除独立测试库的权限。
2. 创建虚拟环境，安装依赖。Ubuntu 需要 MySQL 客户端开发库及编译工具，Windows 使用对应的 mysqlclient wheel。
3. 参照 [.env.example](.env.example) 设置 `SECRET_KEY`、`DB_NAME`、`DB_USER` 和 `DB_PASSWORD`。默认连接 `127.0.0.1:3306`，私有文件保存在 `private_storage/`。
4. 执行迁移并启动服务，在浏览器打开 `http://127.0.0.1:8000/`。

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
python -m bandit -r core config accounts drive sharing audit points game content_safety manage.py -ll
~~~

生产配置需要与证书匹配的域名或公网 IP、密钥及绝对私有目录路径。按 [Ubuntu 部署手册](docs/deployment.md)安装 Nginx、uWSGI 与 MySQL，并配置 HTTPS、数据库角色、静态目录和 systemd 服务。

## 课程资料

| 资料 | 内容 |
| --- | --- |
| [后端接口与前端接入手册](docs/backend-interfaces.md) | 同源 JSON、页面表单、文件下载与前端调用示例 |
| [项目章程](docs/project-charter.md) | 范围、角色与阶段交付 |
| [需求规格 SRS](docs/srs.md) | 功能、非功能与安全需求 |
| [系统设计 SDD](docs/sdd.md) | 模块、[类图](docs/uml/classes.svg)、事务、业务流程与安全设计 |
| [威胁模型](docs/threatmodel.md) | [信任边界图](docs/uml/data-flow.svg)、22 项 STRIDE 风险及验证状态 |
| [测试计划](docs/test-plan.md)与[报告](docs/test-report.md) | [77 条用例明细](docs/test-cases.md)、[223 项自动化测试索引](docs/test-evidence.md)与验收状态 |
| [部署手册](docs/deployment.md) | [课堂验收部署图](docs/uml/deployment.svg)、配置清单、部署步骤与回滚方案 |
| [AI 工具使用说明](AI工具使用说明.md) | 工具名称、功能、使用范围与标注方式 |

旧版路由的参数和响应差异见[接口对照表](docs/backend-interfaces.md#legacy)。
