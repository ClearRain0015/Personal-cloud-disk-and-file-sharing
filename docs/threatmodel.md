# 威胁建模与安全追踪矩阵

风险评级按设计时的固有风险计算。追踪表中的路径指向实现，安全测试编号对应后文验收项与测试代码，执行结果见[测试报告](test-report.md)。

## 范围、资产与信任边界

[数据流图](uml/data-flow.puml) · [滥用用例图](uml/misuse-cases.puml) · [实施计划](implementation-plan.md)

| 边界 | 传输或存放的数据 | 负责控制的组件 |
| --- | --- | --- |
| B1 公网浏览器 ↔ Nginx | 凭据、Session Cookie、共享令牌、上传及下载字节 | HTTPS、域名校验、请求体限制、请求日志过滤 |
| B2 Nginx ↔ Gunicorn/Django | HTTP 转发、代理来源和协议标识 | 本机 Unix socket，覆盖客户端转发标头，只接受可信代理提供的来源 IP 和 HTTPS 标记 |
| B3 Django ↔ MySQL | 业务元数据、Session、哈希、授权判断、事务与审计 | 受限网络、应用与迁移账号分离、ORM、约束与行锁 |
| B4 Django ↔ 私有存储 | 暂存文件、正式文件、随机存储键 | 专用服务用户、目录权限、固定根路径、授权后打开文件 |
| B5 运维人员 ↔ 生产环境 | 发布、配置密钥、服务权限和备份 | 受控 SSH、文件权限、TLS 密钥与运行环境隔离、配置检查与恢复演练 |
| B6 应用响应 ↔ 浏览器执行环境 | 用户提供的显示名、资料、预览和附件 | 模板自动转义、安全下载响应、受限格式预览和安全响应头 |

保护资产包括账号与 Session、用户文件与元数据、分享凭据及其规则、计数与存储配额、日志及服务器密钥。攻击者可能是公网匿名访问者、普通注册用户或拿到旧分享链接的访客。管理员、应用系统账号和运维环境拥有各自的受控权限。

评分采用可能性与影响各 1–3 级，乘积 1–2 为低、3–4 为中、6–9 为高。表中为上线前、控制生效前的固有风险，评审时优先核对高风险对应的服务端控制。

## STRIDE 风险及要求追踪

| 威胁 | 类别 · 边界 · 评级 | 风险场景 | 安全需求与防御 | 代码或配置 | 验证 |
| --- | --- | --- | --- | --- | --- |
| T01 | S 假冒 · B1/B3 · 高 3×3 | 公网访问者反复尝试登录或猜测提取密码 | SR01 使用 Django 哈希与认证，按场景限制账号、链接及 IP 维度的请求，错误信息统一 | `accounts/services.py`、`accounts/models.py`、`sharing/services.py` | S01 |
| T02 | S 假冒 · B1/B2 · 高 2×3 | Session 被固定或泄露，或代理身份来源被伪造 | SR02 登录后轮换 Session，退出失效，生产启用 Secure、HttpOnly、SameSite=Lax，限制 socket、由代理覆盖标头 | `accounts/views.py`、`config/settings/prod.py`、`deploy/nginx/` | S02、S13 |
| T03 | T 篡改 · B1/B3 · 高 3×3 | 恶意输入影响搜索、登录或共享查询 | SR03 使用 Django ORM、字段类型和长度校验，查询参数由 ORM 传递 | `drive/services.py`、`accounts/forms.py`、`sharing/services.py` | S03 |
| T04 | T 篡改 · B1 · 高 2×3 | 第三方站点诱导浏览器提交文件、分享或账户变更 | SR04 启用 CSRF middleware，变更操作和原件计次下载须使用 POST，校验来源 | `config/settings/base.py`、各 App 视图和表单 | S04 |
| T05 | T 篡改 · B4 · 高 3×3 | 非法文件名、类型或异常图像影响存储或解码 | SR05 服务端校验字节、格式、名称及像素，物理键由 UUID 生成，限定在私有根目录 | `drive/validators.py`、`drive/storage.py` | S05、S06 |
| T06 | R 抵赖 · B3 · 中 2×2 | 用户否认删除、撤销或写操作，或审计显示恶意输入 | SR06 记录受控事件与可信 IP，成功业务写入同事务落日志，已知拒绝单独记录，按角色控制日志查询 | `audit/services.py`、`audit/models.py`、`audit/views.py` | S07、S13 |
| T07 | I 信息泄露 · B1/B2/B3 · 高 3×3 | 共享凭据经代理日志、应用日志、引用页或数据库暴露 | SR07 高熵令牌只存摘要，密码仅存哈希。共享令牌经 URL 片段与 POST 传递，避开请求路径。代理与应用不记录请求体，Django 错误报告过滤敏感字段，共享响应禁止缓存，浏览器仅在同源请求中发送来源 | `sharing/services.py`、`sharing/views.py`、`config/settings/prod.py`、`deploy/` | S08 |
| T08 | I 信息泄露 · B4/B5 · 高 2×3 | 私有文件或配置被公开静态资源路由或运维误配暴露 | SR08 分离存储与公开目录，限制文件和环境配置权限，关闭生产 DEBUG，设置精确主机名单和数据库接入范围 | `drive/storage.py`、`config/settings/prod.py`、`deploy/` | S09、S14 |
| T09 | D 拒绝服务 · B1/B4 · 高 3×3 | 超大或大量上传占满缓冲区或正式存储 | SR09 请求大小限制、分块上限、格式像素限制、锁内核验配额、清理暂存和孤儿文件 | `deploy/nginx/`、`drive/validators.py`、`drive/services.py`、drive/management/commands/maintain_cloud_drive.py | S06、S10 |
| T10 | E 权限提升 · B1/B3 · 高 3×3 | 普通账号访问他人文件、目标目录或系统审计页 | SR10 每次按当前用户限定对象查询，校验源目录、目标目录与回收站归属，指定链接复核当前账号，运维入口按角色授权 | `drive/services.py`、`sharing/services.py`、`audit/views.py` | S11 |
| T11 | E 权限提升 · B1/B3 · 高 3×3 | 访客以旧授权访问已撤销或超限链接，或并发突破下载上限 | SR11 每次校验访客授权、文件状态、分享版本、权限、时效及撤销，原件计数在 MySQL 锁内提交 | `sharing/services.py`、`sharing/views.py` | S12、F21–F23 |
| T12 | E 权限提升 · B6 · 高 2×3 | 文件名、资料或预览被浏览器解释成活动内容 | SR12 模板转义，预览只用转义文本及重编码图像，其余下载为附件，启用 `nosniff` | `templates/`、`drive/storage.py`、`sharing/views.py`、`config/settings/base.py` | S15 |

## 安全测试验收项

| 编号 | 要验证的安全属性 |
| --- | --- |
| S01 | 多个请求共享同一登录限速状态，分享提取密码受独立限制，失败信息不泄露账号是否存在 |
| S02 | 登录轮换会话，退出清除会话，生产实时响应携带预期 Cookie 属性 |
| S03 | 搜索和认证中的数据库元字符按输入数据处理，查询不扩大结果范围 |
| S04 | CSRF 防护开启时，缺少有效凭证的状态变更不能执行 |
| S05 | 不合规文件名被拒绝，合法名称不能影响服务端生成的物理路径 |
| S06 | 扩展名与内容不匹配或图像不满足解码和像素条件时拒绝，未遗留可访问对象。客户端 MIME 不影响服务端识别结果 |
| S07 | 权限拒绝、删除与撤销可追踪，普通用户无权读取系统审计或他人的分享访问日志 |
| S08 | 确认打开链接时的 HTTP 请求路径没有令牌，数据库、代理及应用日志没有明文提取密码、Cookie 或原始共享令牌，分享响应包含相应防泄露标头 |
| S09 | 私有存储没有公开映射，访客只有通过授权路径才可能读到目标文件 |
| S10 | 超限和并发上传不会绕过空间配额，失败写入及清理可重试 |
| S11 | 两账户文件隔离、跨所有者移动失败、普通用户被拒绝访问管理员功能 |
| S12 | 链接过期、撤销或失去文件后无法继续读取，跨 Session 无法继承授权，仅查看不能请求原件 |
| S13 | 代理记录正确来源 IP，客户端提供的转发信息不会改变应用信任值 |
| S14 | 生产配置检查、网络监听范围、数据库运行账号权限及私有目录权限符合部署约束 |
| S15 | 用户名称和预览文案以文本显示，文件下载用附件响应，浏览器不得嗅探内容类型 |

## 代码与测试的对应

| 安全用例 | 实现落点 | 验证入口 |
| --- | --- | --- |
| S01、S02 | accounts.services.consume_attempts、AccountLoginView、AccountLogoutView、config.settings.prod | AccountTests 的限速、Session 轮换、退出和 Cookie 测试，SharingTests 的提取限速测试 |
| S03、S04 | drive.views.browse、Django 表单与 CSRF middleware | SharingTests 的标点搜索、分享交换 CSRF 检查，AccountTests 的资料更新 CSRF 检查 |
| S05、S06、S09、S10 | drive.validators、drive.storage、drive.upload_handlers、drive.services.upload_file 和 finish_delete | DriveTests 的名称、格式、上传大小、私有路径、配额与清理测试，QuotaConcurrencyTests |
| S07、S11、S13 | audit.services.client_ip 和 record、drive.services.owned_file 和 owned_folder、sharing.views.access_log | AccountTests 的审计权限、代理来源测试，DriveTests 的文件归属和跨用户移动测试，SharingTests 的访问历史测试 |
| S08、S12 | sharing.services.enter、session_link 和 open_shared_file，config.middleware.ContentPolicyMiddleware | SharingTests 的摘要、过期、撤销、Session、查看权限测试，DownloadConcurrencyTests，以及 RecipientSharingTests 的指定账号及旧链接恢复测试 |
| S14 | config.settings.prod、deploy/nginx 和 deploy/systemd | Django 生产检查及 Ubuntu 配置验收 |
| S15 | sharing.views.preview、templates/sharing/text_preview.html、drive.services.attachment | SharingTests 的文本转义与图像重编码，DriveTests 的附件及 nosniff 测试 |

## 剩余风险与验证范围

- 授权访客仍可转发链接或保存看到的预览。高敏感分享可使用提取密码、短时有效期和撤销控制。浏览器尝试清理地址栏上的令牌片段，客户端仍可能保存用户打开过的完整链接。
- 格式与像素校验不能证明文件内容无害。PDF 仅提供附件下载，安全扫描能力可按课程演练需求后续扩展。
- 服务或存储故障可能中断已授权传输。部署时通过容量监控、失败清理、备份恢复和真实 MySQL 并发测试验证预期行为。
- 审计用于追踪应用层事件。应用或数据库高权限账号失陷时，应依赖受控备份及独立日志采集支持恢复和调查。
