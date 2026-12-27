# 威胁建模与安全追踪矩阵

表中列出各项风险对应的代码、配置和测试编号。执行结果见[测试报告](test-report.md)。

## 范围、资产与信任边界

[数据流图](uml/data-flow.puml) · [滥用用例图](uml/misuse-cases.puml)

| 边界 | 传输或存放的数据 | 负责控制的组件 |
| --- | --- | --- |
| B1 公网浏览器 ↔ Nginx | 凭据、Session Cookie、共享令牌、上传及下载字节 | HTTPS、域名校验、请求体限制、请求日志过滤 |
| B2 Nginx ↔ uWSGI/Django | uwsgi 协议、代理来源和协议标识 | 本机 Unix socket，覆盖客户端转发标头，只接受可信代理提供的来源 IP 和 HTTPS 标记 |
| B3 Django ↔ MySQL | 业务元数据、Session、哈希、授权判断、事务与审计 | 受限网络、运行与迁移分权要求、ORM、约束与行锁 |
| B4 Django ↔ 私有存储 | 暂存文件、正式文件、随机存储键 | 专用服务用户、目录权限、固定根路径、授权后打开文件 |
| B5 运维人员 ↔ 生产环境 | 发布、配置密钥、服务权限和备份 | 受控 SSH、文件权限、TLS 密钥与运行环境隔离、配置检查与恢复演练 |
| B6 应用响应 ↔ 浏览器执行环境 | 用户提供的显示名、资料、预览和附件 | 模板自动转义、安全下载响应、受限格式预览和安全响应头 |
| B7 扫描任务 ↔ 本机引擎 | 原件字节、图片、提取文本及引擎版本 | ClamAV 使用 Unix 套接字，OCR 通过标准输入读取图片，扫描结果仅记类别和数量 |
| B8 GitHub ↔ 发布任务 | 跟踪分支、提交号与代码 | 通过 HTTPS 获取受控分支，仅允许快进发布，远端不可达时保留线上版本 |

主要保护对象包括账号与会话、文件及其元数据、分享凭据、配额、日志和服务器密钥。重点检查访客、普通用户及旧链接持有者的访问权限。

评级依据防护前的发生可能性和影响程度，分为高、中、低三级。

![数据流图及信任边界](uml/data-flow.svg)

B7 表示扫描任务与本机检测引擎之间的边界，B8 表示仓库与发布环境之间的边界。备份和恢复归入 B5。

## STRIDE 威胁工作表

2026-12-27 对照[测试报告](test-report.md)复核 22 项威胁。15 项已验证，6 项部分验证，1 项仅做模拟验证。

| 编号 | 类型 · 边界 · 风险 | 场景 | 安全需求与对策 | 代码或配置 | 测试 | 状态 | 验证范围与待办 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| T01 | S 假冒 · B1/B3 · 高 | 公网访问者反复尝试登录或猜测提取密码 | SR01 使用 Django 哈希与认证，按场景限制账号、链接及 IP 维度的请求，错误信息统一 | `accounts/services.py`、`accounts/models.py`、`sharing/services.py` | [S01](test-cases.md#s01) | 已验证 | 本地回归通过 |
| T02 | S 假冒 · B1/B2 · 高 | Session 被固定或泄露，或代理身份来源被伪造 | SR02 登录后轮换 Session，退出失效，生产启用 Secure、HttpOnly、SameSite=Lax，限制 socket、由代理覆盖标头 | `accounts/views.py`、`config/settings/prod.py`、`deploy/nginx/` | [S02](test-cases.md#s02)、[S13](test-cases.md#s13) | 部分验证 | 应用会话通过，现场来源比对未做 |
| T03 | T 篡改 · B1/B3 · 高 | 恶意输入影响搜索、登录或共享查询 | SR03 使用 Django ORM、字段类型和长度校验，查询参数由 ORM 传递 | `drive/services.py`、`drive/listing.py`、`accounts/forms.py`、`sharing/services.py` | [S03](test-cases.md#s03) | 已验证 | 本地回归通过 |
| T04 | T 篡改 · B1 · 高 | 第三方站点诱导浏览器提交文件、分享或账户变更 | SR04 启用 CSRF middleware，变更操作和原件计次下载须使用 POST，校验来源 | `config/settings/base.py`、各 App 视图和表单 | [S04](test-cases.md#s04) | 已验证 | 本地回归通过 |
| T05 | T 篡改 · B4 · 高 | 非法文件名、类型或异常图像影响存储或解码 | SR05 服务端校验字节、格式、名称及像素，物理键由 UUID 生成，限定在私有根目录 | `drive/validators.py`、`drive/storage.py` | [S05](test-cases.md#s05)、[S06](test-cases.md#s06) | 已验证 | 本地回归通过 |
| T06 | R 抵赖 · B3 · 中 | 用户否认删除、撤销或写操作，或审计显示恶意输入 | SR06 记录受控事件与可信 IP，成功业务写入同事务落日志，已知拒绝单独记录，按角色控制日志查询 | `audit/services.py`、`audit/models.py`、`audit/views.py` | [S07](test-cases.md#s07)、[S13](test-cases.md#s13) | 部分验证 | [失败操作审计](test-evidence.md#e191)及角色隔离通过，现场来源待核 |
| T07 | I 信息泄露 · B1/B2/B3 · 高 | 共享凭据经代理日志、应用日志、引用页或数据库暴露 | SR07 高熵令牌只存摘要，密码仅存哈希。共享令牌经 URL 片段与 POST 传递，避开请求路径。代理与应用不记录请求体，Django 错误报告过滤敏感字段，共享响应禁止缓存，浏览器仅在同源请求中发送来源 | `sharing/services.py`、`sharing/views.py`、`config/settings/prod.py`、`deploy/` | [S08](test-cases.md#s08) | 部分验证 | 摘要和页面通过，生产日志待核 |
| T08 | I 信息泄露 · B4/B5 · 高 | 私有文件或配置被公开静态资源路由或运维误配暴露 | SR08 分离存储与公开目录，限制文件和环境配置权限，关闭生产 DEBUG，设置精确主机名单和数据库接入范围 | `drive/storage.py`、`config/settings/prod.py`、`deploy/` | [S09](test-cases.md#s09)、[S14](test-cases.md#s14) | 部分验证 | 目录检查通过，数据库分权待落实 |
| T09 | D 拒绝服务 · B1/B4 · 高 | 超大或大量上传占满缓冲区或正式存储 | SR09 请求大小限制、分块上限、格式像素限制、锁内核验配额、清理暂存和孤儿文件 | `deploy/nginx/`、`drive/validators.py`、`drive/services.py`、drive/management/commands/maintain_cloud_drive.py | [S06](test-cases.md#s06)、[S10](test-cases.md#s10) | 已验证 | 本地回归通过 |
| T10 | E 权限提升 · B1/B3 · 高 | 普通账号访问他人文件、目标目录或系统审计页 | SR10 每次按当前用户限定对象查询，校验源目录、目标目录与回收站归属，指定链接复核当前账号，运维入口按角色授权 | `drive/services.py`、`sharing/services.py`、`audit/views.py` | [S11](test-cases.md#s11) | 已验证 | 本地回归通过 |
| T11 | E 权限提升 · B1/B3 · 高 | 访客以旧授权访问已撤销或超限链接，或并发突破下载上限 | SR11 每次校验访客授权、文件状态、分享版本、权限、时效及撤销，原件计数在 MySQL 锁内提交 | `sharing/services.py`、`sharing/views.py` | [S12](test-cases.md#s12)、[F21](test-cases.md#f21)–[F23](test-cases.md#f23) | 已验证 | 本地回归通过 |
| T12 | E 权限提升 · B6 · 高 | 文件名、资料或预览被浏览器解释成活动内容 | SR12 模板转义，预览只用转义文本及重编码图像，其余下载为附件，启用 `nosniff` | `templates/`、`drive/storage.py`、`sharing/views.py`、`config/settings/base.py` | [S15](test-cases.md#s15) | 已验证 | 本地回归通过 |
| T13 | T 篡改 · B1/B3 · 中 | 同一账号从页面和接口同时签到，多领积分 | SR13 上海日期与账号唯一，写入前锁定账户 | `points/services.py`、`points/models.py` | [S16](test-cases.md#s16) | 已验证 | 本地回归通过 |
| T14 | T 篡改 · B1/B3 · 高 | 兑换重试重复扣分，或并发超发容量 | SR14 先按请求编号查历史，余额、容量和审计在同一事务更新 | `points/services.py`、`drive/services.py` | [S17](test-cases.md#s17) | 已验证 | 本地回归通过 |
| T15 | I 信息泄露 · B3/B7 · 高 | 敏感文字经变体或图片流出，或检测结果泄露原文 | SR15 规范化匹配、OCR、按类别计数，限制公开分享 | `content_safety/policy.py`、`config/api.py` | [S18](test-cases.md#s18) | 已验证 | 本地回归通过 |
| T16 | E 权限提升 · B3/B4/B7 · 高 | 引擎故障、旧策略或错误缓存导致未审核原件可读 | SR16 校验文件摘要、规则版本、复用范围及扫描状态，失败延迟重试 | `content_safety/services.py` | [S19](test-cases.md#s19) | 模拟验证 | 故障与病毒命中使用模拟引擎 |
| T17 | D 拒绝服务 · B4/B7 · 高 | 复杂文档、归档或图片耗尽内存和处理时间 | SR17 限制展开量、条目、页数及处理时间，隔离不能完整检查的内容 | `content_safety/extract.py`、`deploy/systemd/cloud-drive-scan.service` | [S20](test-cases.md#s20) | 部分验证 | 小样本及模拟超时通过，资源峰值未测 |
| T18 | T 篡改 · B1/B3 · 中 | 其他会话或原件误用已有确认，确认前即扣次数 | SR18 签名绑定当前下载和有效期，确认通过后才计次 | `content_safety/services.py`、`sharing/services.py` | [S21](test-cases.md#s21) | 已验证 | 本地回归通过 |
| T19 | E 权限提升 · B1/B3 · 高 | 无权人员改动规则，或复检覆盖最新结果 | SR19 复检需要变更权限，锁定文件并复核扫描时间，记录操作 | `content_safety/operations.py`、`content_safety/services.py` | [S22](test-cases.md#s22) | 已验证 | 本地回归通过 |
| T20 | D 拒绝服务 · B5 · 高 | 回退时文件和数据库版本不一致，已授权文件无法读取 | SR20 保存版本和同批次备份，在独立环境核对授权、文件与容量 | `docs/deployment.md` | [S23](test-cases.md#s23) | 已验证 | [S23 隔离恢复](test-report.md#restore-s23)核对文件、原链接、配额和审计。范围限同版本恢复 |
| T21 | T 篡改 · B5/B8 · 高 | 意外变更进入部署分支，或发布时远端不可达 | SR08 限制部署权限，快进检查与发布健康检查，拉取失败保留当前版本 | 云端 cloud-drive-update.service、`docs/deployment.md` | [S14](test-cases.md#s14)、[S24](test-cases.md#s24) | 部分验证 | 拉取超时已核对，远端分支权限及故障回退待验 |
| T22 | R 抵赖 · B1/B3/B4 · 高 | 将预览或下载当作签收，替换原件或重复提交签收 | SR21 核对接收账号、版本和摘要，先放行再主动签收，串行更新签收及审计 | `sharing/services.py`、`sharing/models.py` | [S25](test-cases.md#s25)、[S26](test-cases.md#s26)、[S27](test-cases.md#s27) | 已验证 | 记录接收账号确认收件的行为，无法证明阅读情况 |

## 场景与验证

![滥用用例](uml/misuse-cases.svg)

- T11　文件移入回收站时分享版本加一。即使恢复原件，旧链接仍然失效。见 F28、S12。
- T14　余额仅够兑换一次时，两笔不同编号的请求只能成功一笔。同编号重试返回原流水。见 S17。
- T15 至 T17　扫描任务经 B7 提取图片文字。识别出手机号后仅允许定向分享。OCR 超时则暂停读取并重试。见 S18 至 S20。

## 剩余风险与验证范围

1. 接收人可以保留已下载的副本。撤销只影响后续访问，敏感资料优先指定接收账号并缩短有效期。
2. 关键词和 OCR 会漏检或误判。复检需要权限并留痕。无法提取文本的 PDF 与无法完整解析的归档进入隔离，内容提取规则见[安全设计](sdd.md)。
3. 应用审计用于追溯事件。数据库和主机高权限账号仍能影响记录，需限制管理权限并保留独立备份。
4. Git 快进检查不能验证提交内容本身。部署分支应限制写入权限。应用代码回退也不会自动撤销数据库迁移。
5. [安全需求](srs.md)与[测试方法](test-evidence.md)可按编号查阅。S23 已完成隔离恢复，T21 仍需验证线上回退。
