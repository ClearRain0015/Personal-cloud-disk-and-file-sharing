# 第一阶段实施计划

## 1. 仓库基线与交付范围

仓库初始提交 `840d100` 仅跟踪占位 `README.md`。项目 README 已提交到 `main`，`develop` 从该提交开始推进总体设计。本文件保留总体设计及阶段路线。通过评审后的代码与生产配置见[系统设计说明书](sdd.md)和[部署手册](deployment.md)，执行证据见[测试报告](test-report.md)。

一期交付账户与会话、个人网盘、单文件可控共享与审计。用户角色为文件所有者、持有共享链接的访客和具有独立审计权限的管理员。共享访客可以未登录，拥有链接且满足规则时才获得对应文件的访问权限。文件夹共享、在线编辑、断点续传和第三方登录纳入后续范围。

## 2. 系统架构

[用例图](uml/use-cases.puml) · [组件图](uml/components.puml) · [信任边界与 DFD](uml/data-flow.puml) · [部署图](uml/deployment.puml)

| 层 | 设计与职责 |
| --- | --- |
| 浏览器 | Django Templates 输出 HTML，CSS 和原生 JavaScript 提供交互。后端表单负责校验，模板负责转义 |
| Nginx | 公网 HTTPS 入口、HTTP 到 HTTPS 跳转、域名校验、请求大小限制、静态资源和日志过滤。通过只允许代理与应用访问的 Unix socket 转发 |
| Gunicorn / Django | Gunicorn 运行 WSGI。Django 以 URL、表单、服务层、ORM 分层处理认证、所有权、分享和审计 |
| MySQL | MySQL 8.4 LTS、InnoDB、`utf8mb4`、严格 SQL 模式。存储用户、会话、文件元数据、分享、审计与限速计数。应用通过 Django ORM 访问，数据库只接受本地或授权私网连接 |
| 私有文件系统 | 非 Web 根目录，应用服务账号通过受控存储接口读写。分为同一文件系统内的暂存目录与正式目录，便于原子移动。生产目录建议独立于代码和静态资源目录 |

开发和生产使用同一 MySQL 系列，事务与并发验收使用真实 MySQL。应用、MySQL 及文件系统在首版可部署于同一台 Ubuntu 主机。生产由环境变量提供配置，连接远程 MySQL 时使用私网和数据库连接加密。首版由 Django `FileResponse` 流式提供文件，以便直接验证授权和审计；如后续改用 Nginx 内部转发，需要独立验证内部资源不可直接访问。

## 3. Django App 职责与依赖

| App | 计划职责 | 依赖 |
| --- | --- | --- |
| `accounts` | 使用 Django User 和数据库 Session，负责注册、登录、退出、密码修改、用户资料和跨进程认证限速 | Django auth、`audit` |
| `drive` | 管理个人空间、文件夹、文件元数据和配额。负责归属校验、文件校验、存储键解析、磁盘写入和回收 | Django User、`audit` |
| `sharing` | 管理链接、提取密码校验、会话授权、预览、原件下载次数和访问历史 | `drive` 的公开服务、`accounts` 的限速服务、`audit` |
| `audit` | 统一事件类型、记录对象和结果、确定可信来源 IP，供有审计权限的管理员只读查询 | Django User |

普通视图负责认证、HTTP 方法、表单与响应，服务层负责授权、业务规则及事务。文件删除由 `drive` 将状态置为不可读，`sharing` 每次读取文件状态并拒绝已删除文件，因此 `drive` 无需反向依赖 `sharing`。新增用户时由网盘入口惰性创建空间及根目录，在 MySQL 事务内锁定用户行保证仅初始化一次。

## 4. 数据模型与一致性

[实体关系图](uml/entities.puml)

| 实体 | 核心字段与关系 | 约束和索引 |
| --- | --- | --- |
| `User` | Django 内置账号，用户名、密码哈希、资料、权限组 | 使用内置唯一用户名和权限控制 |
| `DriveSpace` | `owner` 一对一、`root_folder` 一对一、`quota_bytes`、`used_bytes` | 根目录作为受保护引用；配额和已用量为非负 |
| `Folder` | UUID、`owner`、自关联 `parent`、`name`、`name_key`、创建时间 | `(parent_id, name_key)` 唯一；`(owner_id, parent_id)` 查询索引。根目录由 `DriveSpace` 唯一登记 |
| `StoredFile` | UUID、`owner`、可空的 `folder`、显示名、`name_key`、随机 `storage_key`、识别类型、字节数、状态、时间戳 | `storage_key` 唯一；`(folder_id, name_key)` 唯一；`(owner_id, status, created_at)` 索引 |
| `ShareLink` | UUID、`file`、`token_hash`、可选 `password_hash`、权限、过期和撤销时间、下载上限与计数 | 令牌哈希唯一；按 `file_id, created_at` 索引；上限为空表示不限次，计数非负且不超过设定上限 |
| `ShareAccessLog` | `share`、可空的用户、IP、动作、结果、时间 | `(share_id, created_at)` 索引；所有者查询时经文件归属过滤 |
| `AuditLog` | 可空的操作者、事件、IP、对象类型、对象 ID、结果、时间 | 对象引用以受控类型和标识保存，保留历史；按时间和事件索引 |
| `AttemptBucket` | 限速场景、归一化标识的摘要、时间窗及计数 | 组合唯一；按窗口结束时间回收。登录和分享提取使用独立限速场景 |

- 根目录仅由初始化服务创建，各目录下文件和子文件夹分别判重。正常名称统一做 Unicode 规范化、大小写折叠和长度检查，使用可预测的比较规则。用非空根目录承载根文件，避免依赖 MySQL 对空值的唯一约束来判重。文件进入删除流程时清空 `folder` 和 `name_key`，以释放名称并允许空文件夹删除。保留原显示名及审计对象标识，使用数据库检查约束保证可用文件同时具备文件夹和名称键。
- 服务层验证文件、源目录和目标目录属于同一所有者。文件夹仅允许删除空的非根目录；文件夹操作和上传、移动使用空间行锁协调，避免向刚删除的目录写入。普通账号的数量统计和搜索均带所有者条件。
- 涉及多把锁时按 `DriveSpace → StoredFile → ShareLink` 的顺序获取。共享下载锁定文件和共享行，访问并发场景使用 MySQL 事务测试。
- 文件逻辑删除后立即停止新授权，保留元数据、链接和历史。物理文件清除后通过新的事务释放对应配额，状态转换保证重复清理只释放一次。管理员按维护流程对暂存、孤儿文件或待清理记录进行核对，孤儿文件清理时暂停写入，避免清理正在提交的文件。

## 5. 主要业务流程

### 账户与会话

[登录时序图](uml/login.puml)

- 注册时使用 Django 表单、内置密码验证器和自带哈希。登录时对 IP 与账号标识分别限速，错误响应避免区分账号是否存在。使用 Django 登录 API 管理 Session 轮换，退出及密码修改使用内置流程和 CSRF 校验。
- 普通用户只能编辑自己的资料和密码。首版使用用户名登录，电子邮箱仅作为个人资料。管理权限由专用权限与角色控制，使用文件分享不会获得管理身份。

### 个人文件操作

[文件活动图](uml/file-activity.puml) · [上传与下载时序图](uml/file-transfer.puml)

1. 上传请求先由 Nginx 限制请求大小。Django 认证、校验 CSRF、校验目标目录所有权，然后分块写入暂存区并限制实收字节数。
2. 校验名称、扩展名和实际内容，按服务端识别结果记录类型。设定一期可调默认值为单文件 50 MiB、每用户 1 GiB，Nginx 请求体留出 multipart 开销。允许 JPEG、PNG、UTF-8 文本和 PDF。图像使用 Pillow 校验可解码性及像素上限，文本必须通过 UTF-8 解码，PDF 使用头部与结束标记做格式检查并仅允许附件下载。
3. 服务用随机 UUID 存储键生成物理路径，校验路径边界。在锁定空间行的事务内复检目标目录、名称和配额，将暂存文件移动到正式位置，再提交可用元数据和审计事件。确认事务回滚时移除已移动的文件，提交结果不明时由维护命令核对后处理。
4. 重命名和移动只修改元数据。下载按会话所有者查询可用文件，由存储服务打开后发送附件。文件名用于受控的下载响应头，下载启用 `nosniff`。删除先修改可用状态，随后执行可重试清理。

### 可控分享

[共享时序图](uml/sharing.puml)

1. 所有者提交待共享文件、权限、有效期和下载上限。默认有效期 24 小时，上限 30 天，允许设定提取密码。允许下载时可选择不限次或设定正整数次数，仅查看链接不配置原件下载上限。服务用密码学随机源生成 32 字节随机令牌，经 URL 安全编码后一次性展示完整链接。MySQL 仅保存 SHA-256 摘要与可选的 Django 密码哈希。遗失完整链接时可撤销并创建新链接。
2. 共享链接将令牌放在 URL 的片段部分。浏览器加载固定入口，使用同源原生 JavaScript 读取片段、清理地址栏，并通过带 CSRF 凭证的表单 POST 提交令牌。首版分享入口需要 JavaScript。服务校验令牌摘要和规则，将持有证明写入服务端 Session，并跳转到共享页面。代理及应用不记录共享表单请求体，Django 错误报告过滤令牌字段。无需提取密码时可根据持有证明建立授权。需要提取密码时，访客经受限速和 CSRF 保护的表单提交。授权绑定当前 Session 与单条共享，有效期取链接余下时长与 30 分钟的较小值。
3. 每次预览与下载重查 Session 授权、文件状态、有效期、撤销状态和权限。预览只显示服务端重新编码的限尺寸 JPEG/PNG，或模板转义后的定长纯文本。PDF 只支持下载。允许下载权限可对受支持格式同时提供预览。仅查看限制原件下载接口，浏览器仍可保存其收到的预览内容。
4. 原件下载通过带 CSRF 的 POST。事务按顺序锁定文件及链接、校验可用次数、成功打开文件后更新计数并记录访问，事务提交后才发送响应。计数口径为一次已获准发起的原件传输，浏览器中途断开也保留计数。仅预览访问不占用下载额度。
5. 所有者可查看链接状态及访问记录，并使用 POST 撤销链接。撤销生效后拒绝新的授权和读取，已经开始的流式响应可结束。分享页面、下载及错误响应启用 `Cache-Control: no-store` 和 `Referrer-Policy: same-origin`。

### 审计

认证、写操作、私有文件下载、共享访问、撤销和权限拒绝统一记录事件。内容包括可信 IP、操作者、事件、时间、必要的对象标识和结果。业务写操作与成功审计记录同事务提交，拒绝事件按限速和去重策略单独记录。审计日志使用受控字段，所有者可查看自己链接的访问历史，具备独立审计权限的管理员可以只读查看系统审计日志。

## 6. 目录和依赖

```text
config/settings/{base,dev,prod}.py
accounts/{models,forms,services,views,urls}.py
drive/{models,forms,services,storage,validators,views,urls}.py
sharing/{models,forms,services,views,urls}.py
audit/{models,services,views}.py
templates/                # 按 App 分目录，公共布局统一复用
static/                   # 应用静态资源
private_storage/          # 仅本地使用，内容排除在 Git 之外
tests/                    # 功能、授权、上传及并发回归
docs/uml/                 # PlantUML 源文件
deploy/{nginx,systemd}/   # Nginx、systemd 配置示例
requirements.txt
requirements-dev.txt
.env.example
manage.py
```

| 依赖 | 用途 |
| --- | --- |
| Python 3.12 | 统一开发与生产主版本，使用该系列安全补丁 |
| Django 5.2 LTS | Web、模板、ORM、表单、认证、密码哈希、会话、CSRF、测试。启动项目时锁定实际验证的补丁版本 |
| `mysqlclient` | Django MySQL 后端驱动，按 Django 兼容版本选择。Ubuntu 构建时需 MySQL 客户端开发库、`pkg-config` 和编译工具 |
| Pillow | 校验 JPEG/PNG 的可解码性与尺寸，重编码生成受控预览 |
| Gunicorn | Ubuntu 生产 WSGI 服务器，作为 Linux 平台依赖 |
| Bandit | 开发与 CI 的 Python 静态安全检查 |

用 Python 标准库提供秘密随机数、令牌摘要及路径操作。开发 shell 与 systemd 分别注入运行配置，`.env.example` 仅提供变量及占位值。PlantUML 与 Java 用于生成图，属于文档工具。

## 7. 实施顺序与阶段验收

| 阶段 | 工作内容 | 进入下一阶段的条件 |
| --- | --- | --- |
| 1. 总体设计 | 核对仓库，确定范围、模块边界、实体、主要流程、安全和部署方案 | 小组确认设计和可调默认值，明确章程中的成员分工 |
| 2. 骨架与认证 | Django 配置分层、MySQL 连接与迁移、`.env.example`、CI 基础检查、账户与限速、审计基础设施 | 使用干净 MySQL 跑通迁移，账号相关测试及 Django 检查通过 |
| 3. 网盘 | 目录、列表和搜索、上传与下载、删除、重命名、移动、配额、私有存储及清理 | 两个账号隔离，上传校验、配额、清理重试和文件状态用例通过 |
| 4. 分享 | 单文件链接、过期与撤销、提取密码、预览和下载权限、原件次数、访问记录 | 分享场景、MySQL 并发计数和审计敏感信息检查通过 |
| 5. 验收与部署 | 完成项目章程、SRS、SDD、威胁模型、测试计划与报告、Ubuntu 部署手册，按实现校准 UML 和追踪矩阵 | 功能和安全测试达标，部署检查和 Bandit 达标，备份恢复与 HTTPS 演练完成 |

部署手册应覆盖专用 Linux 服务用户、MySQL 权限与迁移账号、私有存储权限、`collectstatic`、Nginx TLS 与代理、Gunicorn 的 systemd 启停及回滚。上线前应演练 MySQL 数据与私有文件的一致备份和恢复。

## 8. 测试与验收口径

以下编号为计划用例。用 Django `TestCase` 执行业务测试，用真实 MySQL、`TransactionTestCase` 和独立连接验证行锁与并发次数。生产配置检查和代理边界在 Ubuntu 部署演练中验证。

| 编号 | 功能测试 |
| --- | --- |
| F01–F05 | 注册、正确登录、错误登录、退出、修改密码与会话更新 |
| F06–F10 | 修改本人资料、创建文件夹、删除空文件夹、非空文件夹保护、正常文件上传 |
| F11–F15 | 所有者下载、重命名、移动、搜索及列表元数据、配额统计与超限处理 |
| F16–F20 | 文件删除和配额回收、创建并访问共享、过期拒绝、正确与错误提取密码、撤销拒绝 |
| F21–F24 | 下载次数用完、预览与原件权限分别校验、并发最后一次下载仅一次获准、共享及系统审计查询 |

安全用例、对应控制和追踪编号见 [威胁模型](threatmodel.md)。验收运行 `python manage.py test`、`python manage.py check`、生产配置下的 `python manage.py check --deploy`，以及 `bandit -r config accounts drive sharing audit`。测试报告记录执行环境、提交、通过/失败数和观察到的结果，Bandit 高危问题清零后验收。

## 参考

- [Django 5.2 数据库后端说明](https://docs.djangoproject.com/en/5.2/ref/databases/#mysql-notes)
- [Django 5.2 生产部署检查清单](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/)
- [MySQL 8.4 LTS 发布说明](https://dev.mysql.com/doc/refman/8.4/en/mysql-releases.html)
- [OWASP 文件上传安全指南](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html)
