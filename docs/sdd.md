# 系统设计说明书

Nginx 处理 HTTPS 和 /static/，应用请求通过 Unix socket 交给 Gunicorn。Django 服务端渲染模板，通过 ORM 访问 MySQL，通过 drive.storage 访问私有文件系统。

[组件图](uml/components.puml) · [系统用例](uml/use-cases.puml) · [数据流](uml/data-flow.puml) · [部署图](uml/deployment.puml)

| 模块 | 入口与职责 |
| --- | --- |
| config | settings/base.py 管理通用配置，dev.py 与 prod.py 分离环境，urls.py 装配路由。middleware.py 统一内容安全策略和分享缓存策略 |
| accounts | views.py 使用 Django auth 处理 Session 与密码，services.consume_attempts 在 MySQL 中维护跨进程限速窗口 |
| drive | views.py 渲染网盘，services.py 处理所有权、文件操作及份额。validators.py 识别内容，storage.py 负责物理路径和原子移动 |
| content_safety | 维护规则、文件指纹、检测结果及复检任务，统一控制下载、预览和分享。见[检测活动图](uml/content-safety.puml) |
| points | 每日签到、余额和流水查询、永久扩容。积分中心与同源 API 共同调用 services.py |
| sharing | services.py 处理令牌摘要、授权时限、撤销和原件次数。views.py 负责表单、预览、附件和共享历史 |
| audit | services.record 写入结构化事件，middleware.AccessAuditMiddleware 记录对象及权限拒绝，views.py 提供个人操作记录及受权限控制的系统日志 |

## 数据与事务

DriveSpace 以 User 为主键，每位用户唯一登记一个根目录，所有可用文件都归属一个 Folder。目录与文件的显示名经 Unicode 规范化，以规范化结果的 SHA-256 作为名称索引键。Folder、StoredFile 和 ShareLink 的主标识为 UUID。物理存储键独立于文件 UUID 与显示名。[实体关系图](uml/entities.puml)

上传先暂存和识别格式，再锁定 DriveSpace 行并复核目录、名称和配额。暂存与正式目录位于同一文件系统，磁盘移动后提交可用文件元数据。移入回收站时保留存储和原目录引用，清空现用目录及名称键，并递增文件分享版本。恢复时检查原目录或根目录是否有同名文件。永久删除使用待清理状态和可重试的存储清理，完成后返还配额。

浏览器通过 URL 片段取得分享令牌，经受 CSRF 保护的 POST 提交。Session 保存最多 20 条当前分享的持有证明与授权状态，并使用绝对期限。每次访问都重查文件分享版本和指定用户名对应的账号 ID。原件下载按 StoredFile → ShareLink 加锁，在锁内检查当前状态；成功打开文件后计次，事务提交后开始发送。

积分账户按需初始化。签到按上海日期去重，兑换按用户和请求 UUID 去重。两类操作均锁定 PointsAccount 后查询历史流水。新兑换在同一事务中扣分、增加累计兑换量、调用 drive.increase_quota 锁定 DriveSpace 并扩容，最后写入积分流水和审计。check_drive_usage 核对可用、回收站和待清理文件的合计占用。

内容检测结果与文件生命周期独立。上传时在同一事务中保存文件元数据、用量和检测结果。扫描任务在文件锁外提取内容，在提交时复核文件及检测记录，避免覆盖新复核请求。策略变更后已有文件先进入待检状态。分享访问复核接收人和检测状态，下载确认通过后才打开文件和计次。

[签到与兑换时序](uml/points.puml) · [可编辑的系统与积分流程图（draw.io XML）](uml/system.xml) · [前端接入手册](backend-interfaces.md)

[认证时序](uml/login.puml) · [文件活动](uml/file-activity.puml) · [上传与下载](uml/file-transfer.puml) · [共享时序](uml/sharing.puml)

## 安全控制

文本预览走模板转义，图像预览缩放后重编码为 PNG。所有权通过 ORM 条件限定，审计权限由 Django Permission 判定，分享权只授予具体文件。运维后台复用账号登录，账号管理限超级用户，审计日志为只读。跨站请求省略来源，浏览器同源表单保留 Django CSRF 所需来源信息。部署对象与权限见 [部署手册](deployment.md)，安全需求与代码和测试的对应见 [威胁模型](threatmodel.md)。
