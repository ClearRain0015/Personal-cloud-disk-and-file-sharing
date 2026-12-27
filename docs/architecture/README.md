# 个人网盘与可控文件共享系统架构

以课程报告为例，组员指定助教接收 PDF，限下载一次。即使中途改名，助教仍能核对原件。签收后撤销链接，交付记录仍可查。

项目使用 Django 5.2 和 MySQL 8。部署配置及实测结果见[部署手册](../deployment.md)和[测试报告](../test-report.md)。

| 主题 | 相关章节 |
| --- | --- |
| 总览 | 图 01、02、04 及[关键设计](#qa) |
| 文件与分享 | [威胁模型](#threat)、[上传](#upload)、[内容安全](#safety)、[交付](#share) |
| 服务实现 | [请求入口](#entry)、[积分事务](#points)、[运维与验证](#ops) |

各图附有 SVG 和 draw.io XML，可用 diagrams.net 编辑[五张流程图](flows.xml)。[系统图](../uml/system.xml)另含应用架构、积分和内容检测流程。

<a id="threat"></a>

## 1　信任边界与权限检查

### 1.1 角色与权限

| 角色 | 可以做的事 | 程序须独立核对的条件 |
| --- | --- | --- |
| 文件所有者 | 整理目录、下载、分享、撤销、查看历史 | 对象确实归当前账号，文件状态允许操作 |
| 持链访客 | 按链接授权预览或下载 | 令牌持有证明、提取密码、期限、权限、剩余次数 |
| 指定接收人 | 以接收账号访问，可主动签收交付单 | 当前账号 ID 与接收人相同，已经有原件放行记录 |
| 审计员与运维人员 | 按权限查看审计、维护规则、安排复检、管理账号 | 权限分开授予，服务账号与业务账号用途不同 |

系统保护文件及名称、会话与分享凭据、配额与积分、签收记录和生产配置。数据跨越权限边界时，接收方要重新核验来源和授权。

![01   信任边界  /  数据流向与权限检查](boundaries.svg)

<details>
<summary>展开图 01 的 draw.io XML</summary>

```xml
<mxfile host="app.diagrams.net">
<diagram id="boundaries" name="01   信任边界  /  数据流向与权限检查">
<mxGraphModel grid="1" pageWidth="1020" pageHeight="613">
<root>
<mxCell id="0"/><mxCell id="1" parent="0"/>
<mxCell id="title" value="01   信任边界  /  数据流向与权限检查" style="text;strokeColor=none;fillColor=none;fontSize=22;align=left;fontStyle=1;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="12" width="960" height="36" as="geometry"/></mxCell>
<mxCell id="browser" value="浏览器 · B1 / B6&#xa;凭据、原件与页面" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#EAF2FF;strokeColor=#3972C3;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="66" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="front" value="Nginx · HTTPS&#xa;覆盖代理标头、限制请求体" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#EAF2FF;strokeColor=#3972C3;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="369" y="66" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="assets" value="静态资源&#xa;/static/ · CSS / JS" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#E0F6F2;strokeColor=#087B74;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="714" y="66" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="git" value="GitHub · B8&#xa;受控分支与提交号" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#F0ECFF;strokeColor=#7355BA;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="203" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="web" value="uWSGI → Django · B2&#xa;Unix socket · 业务服务" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#EAF2FF;strokeColor=#3972C3;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="369" y="203" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="db" value="MySQL · B3&#xa;会话、元数据、流水、审计" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#E0F6F2;strokeColor=#087B74;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="714" y="203" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="ops" value="运维与发布 · B5&#xa;配置、版本与备份" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#F0ECFF;strokeColor=#7355BA;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="340" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="disk" value="私有目录 · B4&#xa;暂存区与随机键原件" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#E0F6F2;strokeColor=#087B74;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="369" y="340" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="worker" value="scan_content&#xa;读取待检记录与私有原件" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#FFF3DF;strokeColor=#B86A10;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="714" y="340" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="engine" value="检测引擎 · B7&#xa;ClamAV / Tesseract" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#FFF3DF;strokeColor=#B86A10;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="714" y="477" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="edge0" edge="1" parent="1" source="browser" target="front" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge1" edge="1" parent="1" source="front" target="assets" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge2" edge="1" parent="1" source="front" target="web" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge3" edge="1" parent="1" source="web" target="db" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge4" edge="1" parent="1" source="web" target="disk" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge5" edge="1" parent="1" source="git" target="ops" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge6" edge="1" parent="1" source="ops" target="disk" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge7" edge="1" parent="1" source="db" target="worker" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge8" edge="1" parent="1" source="disk" target="worker" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge9" edge="1" parent="1" source="worker" target="engine" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
</root>
</mxGraphModel>
</diagram>
</mxfile>
```

</details>

图 01 标出主要数据流。完整路径见[数据流图](../uml/data-flow.svg)，B1 至 B8 对应[威胁工作表](../threatmodel.md)中的信任边界。

| 边界 | 例子 | 检查方式 |
| --- | --- | --- |
| B1 浏览器到公网入口 | 上传体积、密码、Cookie | [Nginx](../../deploy/nginx/cloud-drive.conf) 终止 HTTPS，限制请求体与速率。Django 继续检查文件字节和会话 |
| B2 代理到应用 | 客户端 IP、请求协议 | Nginx 覆盖转发头，通过本机 socket 到 uWSGI。[生产设置](../../config/settings/prod.py)才启用代理 IP |
| B3 应用到数据库 | 外来 UUID、余额、次数 | ORM 按所有者过滤，约束检查数据形状，行锁协调并发 |
| B4 应用到私有目录 | 原始文件名、字节 | [object_path](../../drive/storage.py#L27)只用独立 UUID 定位原件，公开静态目录与私有目录分离 |
| B5 运维到主机 | 环境变量、备份、代码版本 | systemd 加载环境文件，限制服务的可写路径，恢复需匹配数据库与原件 |
| B6 响应到浏览器 | 用户可控名称和文件内容 | 模板转义、预览限制、附件响应、内容安全策略和禁止缓存 |
| B7 扫描到引擎 | 文件流、图片、提取文本 | 本机 ClamAV 套接字、OCR 标准输入、处理上限、失败重试 |
| B8 仓库到发布 | 更新分支和提交 ID | 部署手册记录快进更新、健康检查及失败时保留旧版本的流程。具体上线版本需在主机核对 |

### 1.2 STRIDE 威胁分类与验证

[威胁工作表](../threatmodel.md)按 STRIDE 六类列出 22 项威胁及其风险等级。

| 类别与编号 | 风险 | 防护措施 | 测试 |
| --- | --- | --- | --- |
| S 假冒 · T01–02 | 切换账号后沿用旧授权 | 认证、Session、可信代理、限流 | [S01](../test-cases.md#s01) |
| T 篡改 · T03–05、13–14、18、21 | 请求、原件或计数遭篡改 | 参数绑定、CSRF、文件校验、幂等键、确认签名、发布版本 | [S17](../test-cases.md#s17) |
| R 抵赖 · T06、22 | 下载和签收记录混淆 | 独立的放行和签收时间，访问记录与审计同事务写入 | [S27](../test-cases.md#s27) |
| I 信息泄露 · T07–08、15 | 令牌或敏感内容泄露 | 链接片段、摘要、私有存储、按内容限制分享 | [S18](../test-cases.md#s18) |
| D 拒绝服务 · T09、17、20 | 资源耗尽或故障后无法恢复 | 上传、展开和执行时间限制，配额，备份与恢复演练 | [S20](../test-cases.md#s20) · [S23](../test-cases.md#s23) |
| E 权限提升 · T10–12、16、19 | 越权读取或绕过检测 | 所有者过滤、重验授权、预览隔离、策略版本、复检权限 | [S11](../test-cases.md#s11) · [S19](../test-cases.md#s19) |

T22 涉及下载放行与签收的区别。[SR21](../srs.md)要求接收人主动签收。[Delivery](../../sharing/models.py#L69)分别保存两个时间，[receive](../../sharing/services.py#L190)核对放行记录后才写入签收时间。并发验证见 [S27](../test-cases.md#s27) 和 [E118](../test-evidence.md#e118)。

<a id="entry"></a>

## 2　请求处理

### 2.1 应用入口

- **开发入口**　[manage.py](../../manage.py)接收 `runserver`、`test`、`migrate` 等命令。[base.py](../../config/settings/base.py)集中定义应用、中间件、模板、MySQL、时区和上传处理器。
- **生产入口**　[systemd](../../deploy/systemd/cloud-drive.service)模板启动 uWSGI，加载 [config.wsgi.application](../../config/wsgi.py)。公网请求经 Nginx 转到 `/run/cloud-drive/uwsgi.sock`。静态 CSS 和 JS 由 Nginx 提供。文件下载经过 Django 授权。
- **后台入口**　systemd 定时调用 Django 管理命令扫描、维护。命令直接使用服务与模型，无须模拟浏览器登录。耗时任务和 Web 请求是不同进程。

账号、网盘和积分模块在同一 Django 应用中运行，可共用数据库事务。例如，积分兑换直接调用 `drive.services.increase_quota` 扩容，无需额外的 HTTP 请求。

### 2.2 “我的文件”页面请求

浏览器请求 `GET /drive/` 时，`drive.views.browse` 检查登录状态和请求方法，再由 `directory_listing` 查询当前目录、导航路径及分页数据。未指定目录时进入根目录，最后渲染 `drive/browse.html`。

[路由表](../../config/urls.py)指定处理请求的视图。[中间件](../../config/settings/base.py)加载会话和用户信息，并在视图执行前检查 CSRF。[ContentPolicyMiddleware](../../config/middleware.py#L7)为响应添加 CSP，禁止缓存私有页面。

| URL 前缀 | 从哪里开始读 | 继续跟到哪里 |
| --- | --- | --- |
| `/`、`/account/` | 根路径重定向到网盘。[账号路由](../../accounts/urls.py) | [类视图](../../accounts/views.py) → 表单、认证、限速 |
| `/drive/` | [网盘路由](../../drive/urls.py) | [视图](../../drive/views.py) → [查询](../../drive/listing.py)或[写操作](../../drive/services.py) → [存储](../../drive/storage.py) |
| `/share/` | [分享路由](../../sharing/urls.py) | [视图](../../sharing/views.py) → [授权与交付](../../sharing/services.py) |
| `/points/` | [积分视图](../../points/views.py) | [积分账户与流水](../../points/services.py) → 网盘扩容 |
| `/audit/`、`/ops/` | [日志列表](../../audit/views.py) · [运维站点](../../config/operations.py) | 按角色控制个人记录、全站审计、账号、规则和复检 |
| `/api/v1/` | [同源 JSON 路由与视图](../../config/api.py) | 会话、容量、目录、检测状态、积分概览与流水、签到、兑换 |

[基础模板](../../templates/base.html)定义布局，[app.js](../../static/app.js)负责菜单、拖放和复制链接，[theme.js](../../static/theme.js)切换主题，[share.js](../../static/share.js)处理分享入口。目录页面和 JSON 接口共用 `directory_listing`。上传表单可逐项返回 JSON 结果。其他响应格式见[接口手册](../backend-interfaces.md)。

<a id="data"></a>

## 3　文件记录与原件存储

![02   数据关系  /  主要实体及其关联](entities.svg)

<details>
<summary>展开图 02 的 draw.io XML</summary>

```xml
<mxfile host="app.diagrams.net">
<diagram id="entities" name="02   数据关系  /  主要实体及其关联">
<mxGraphModel grid="1" pageWidth="1020" pageHeight="613">
<root>
<mxCell id="0"/><mxCell id="1" parent="0"/>
<mxCell id="title" value="02   数据关系  /  主要实体及其关联" style="text;strokeColor=none;fillColor=none;fontSize=22;align=left;fontStyle=1;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="12" width="960" height="36" as="geometry"/></mxCell>
<mxCell id="space" value="DriveSpace · 每人至多 1 个&#xa;配额、占用、根目录" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#E0F6F2;strokeColor=#087B74;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="66" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="user" value="User · 登录身份&#xa;文件所有者 / 接收人" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#EAF2FF;strokeColor=#3972C3;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="369" y="66" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="acct" value="PointsAccount · 至多 1 个&#xa;余额、累计扩容" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#F0ECFF;strokeColor=#7355BA;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="714" y="66" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="folder" value="Folder · 目录树&#xa;parent 指回自身表" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#E0F6F2;strokeColor=#087B74;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="203" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="file" value="StoredFile · 多个&#xa;名称、存储键、分享版本" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#EAF2FF;strokeColor=#3972C3;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="369" y="203" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="entry" value="Entry · 多笔流水&#xa;签到日 / 兑换 UUID" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#F0ECFF;strokeColor=#7355BA;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="714" y="203" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="scan" value="Scan · 至多 1 条&#xa;内容摘要、状态、策略版本" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#FFF3DF;strokeColor=#B86A10;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="340" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="share" value="ShareLink · 多条&#xa;接收人、权限、限次" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#EAF2FF;strokeColor=#3972C3;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="369" y="340" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="access" value="ShareAccessLog · 多条&#xa;访问人、操作、结果" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#E0F6F2;strokeColor=#087B74;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="714" y="340" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="delivery" value="Delivery · 可选 1 张&#xa;原名、摘要、放行与签收" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#FFF3DF;strokeColor=#B86A10;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="369" y="477" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="edge0" edge="1" parent="1" source="user" target="space" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge1" edge="1" parent="1" source="user" target="acct" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge2" edge="1" parent="1" source="space" target="folder" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge3" edge="1" parent="1" source="user" target="file" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge4" edge="1" parent="1" source="acct" target="entry" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge5" edge="1" parent="1" source="folder" target="file" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge6" edge="1" parent="1" source="file" target="scan" style="exitX=0.18;exitY=1;entryX=0.8200000000000001;entryY=0;edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge7" edge="1" parent="1" source="file" target="share" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge8" edge="1" parent="1" source="share" target="access" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge9" edge="1" parent="1" source="share" target="delivery" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
</root>
</mxGraphModel>
</diagram>
</mxfile>
```

</details>

图 02 展示业务关系。外键和字段定义见[实体图](../uml/entities.svg)、[网盘模型](../../drive/models.py)、[分享模型](../../sharing/models.py)及[积分模型](../../points/models.py)。

| 字段 | 用途 | 更新规则 |
| --- | --- | --- |
| `StoredFile.id` | 文件标识 | 改名、移动后保持 UUID |
| `display_name / name_key` | 文件名与重名检查 | 保留原名，按 NTFS 大小写映射计算重名键 |
| `storage_key` | 存储路径 | `objects/前两位/完整十六进制键`，改名不搬动原件 |
| `Scan.sha256` | 原件摘要 | 改名不改变文件字节。交付单另存发送时的摘要和名称 |
| `share_version / file_share_version` | 链接版本检查 | 入回收站时文件版本加一，恢复后旧链接继续失效 |
| `ShareLink.token_hash` | 链接凭据校验 | 首次提交原令牌时按摘要匹配。单独撤销写 `revoked_at` |
| `Scan.policy` | 扫描规则版本 | 规则版本过期需要重新判断访问状态 |

交付单只保存原名 `sent_name` 和摘要 `sha256`，无需复制原件。改名后，[attachment](../../drive/services.py#L276)用当前文件名生成下载响应，交付单仍显示原名。

## 4　注册、登录和目录浏览

### 4.1 登录成功前后

1. [RegisterView](../../accounts/views.py#L26)通过注册表单创建带随机后缀的账号，记录注册事件后跳转到登录页。首次进入网盘时，[ensure_space](../../drive/services.py#L26)锁定用户行，确认尚无个人空间后再创建根目录并分配配额。
2. [AccountLoginView.post](../../accounts/views.py#L70)规范化用户名用于限速。调用 [consume_attempts](../../accounts/services.py#L43)，按 900 秒固定时间窗记录 IP 和用户名维度，每窗分别允许 40、10 次尝试。统计发生在认证之前。提取密码复用同一机制，按 IP 和“链接加 IP”分别为 40、8 次。
3. `AttemptBucket` 使用带密钥的摘要标识对象。超限返回 429，首次超限另记审计。允许时交给 Django `LoginView`，成功建立登录会话，失败写拒绝记录。登录身份由后续请求的 `request.user` 取得。
4. `ProfileView.get_object` 取当前用户，资料字段由 [ProfileForm](../../accounts/forms.py#L132)选择。密码修改交给 `PasswordChangeView`，退出用 POST，视图先留住操作者再调用父类退出并记录。

### 4.2 目录查询与分页

[目录服务](../../drive/listing.py#L68)统一处理页面和 JSON。普通浏览限制当前目录，输入 `q` 后在本人全部可用文件中按显示名搜索，并一起取出所在目录。目录与文件各 25 项，分别用 `directories` 和 `page` 翻页。排序从 `SORTS` 白名单选择，主键作为第二排序键。

[folder_trail](../../drive/listing.py#L20)用 MySQL 8 的递归 CTE 从父目录往上找，参数单独绑定，每批 128 层。每层限定所有者，遇到环、断链或无法回到本人的根目录时拒绝展示。已取得当前目录和根目录后，32 层路径额外查 1 次，132 层查 2 次。这是祖先查询数量，整页还会查文件和分页总数。见 [E133](../test-evidence.md#e133)。

[移动页](../../templates/drive/move.html)用 `?target=目录UUID&page=2` 探索指定目录的直属子目录。[MoveForm](../../drive/forms.py#L20)把提交的 `folder` 限定在当前用户的目录集合中，[move_file](../../drive/services.py#L172)在写入前再次核验源文件、目标目录与重名。

<a id="upload"></a>

## 5　上传、下载与删除

### 5.1 上传校验与配额扣减

![03   上传  /  文件校验、存储与访问控制](upload.svg)

<details>
<summary>展开图 03 的 draw.io XML</summary>

```xml
<mxfile host="app.diagrams.net">
<diagram id="upload" name="03   上传  /  文件校验、存储与访问控制">
<mxGraphModel grid="1" pageWidth="1020" pageHeight="613">
<root>
<mxCell id="0"/><mxCell id="1" parent="0"/>
<mxCell id="title" value="03   上传  /  文件校验、存储与访问控制" style="text;strokeColor=none;fillColor=none;fontSize=22;align=left;fontStyle=1;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="12" width="960" height="36" as="geometry"/></mxCell>
<mxCell id="form" value="01   upload&#xa;UploadForm · 逐项校验" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#EAF2FF;strokeColor=#3972C3;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="66" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="stage" value="02   stage_upload&#xa;分块暂存、累计字节" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#EAF2FF;strokeColor=#3972C3;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="369" y="66" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="prep" value="03   validate_content&#xa;prepare · 类型、策略、摘要" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#EAF2FF;strokeColor=#3972C3;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="714" y="66" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="commit" value="06   提交数据库&#xa;文件、检测、容量、审计" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#E0F6F2;strokeColor=#087B74;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="203" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="pub" value="05   publish&#xa;同文件系统移动原件" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#E0F6F2;strokeColor=#087B74;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="369" y="203" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="lock" value="04   _lock_space&#xa;复查目录、配额与重名" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#E0F6F2;strokeColor=#087B74;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="714" y="203" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="scan" value="07   需要后台扫描时&#xa;candidates → scan_one" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#FFF3DF;strokeColor=#B86A10;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="340" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="inspect" value="08   checked_content&#xa;指纹、引擎、提取与匹配" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#FFF3DF;strokeColor=#B86A10;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="369" y="340" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="recheck" value="09   复核后写回&#xa;文件锁与检测记录锁" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#E0F6F2;strokeColor=#087B74;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="714" y="340" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="deny" value="拒绝访问&#xa;待检、失败、隔离" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#FCEAED;strokeColor=#B64256;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="477" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="state" value="10   访问时重新判断&#xa;require_access 调用 state_for" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#F0ECFF;strokeColor=#7355BA;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="369" y="477" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="allow" value="按状态继续&#xa;授权、指定账号、风险确认" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#F0ECFF;strokeColor=#7355BA;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="714" y="477" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="edge0" edge="1" parent="1" source="form" target="stage" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge1" edge="1" parent="1" source="stage" target="prep" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge2" edge="1" parent="1" source="prep" target="lock" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge3" edge="1" parent="1" source="lock" target="pub" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge4" edge="1" parent="1" source="pub" target="commit" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge5" edge="1" parent="1" source="commit" target="scan" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge6" edge="1" parent="1" source="scan" target="inspect" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge7" edge="1" parent="1" source="inspect" target="recheck" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge8" edge="1" parent="1" source="recheck" target="state" style="exitX=0.18;exitY=1;entryX=0.8200000000000001;entryY=0;edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge9" edge="1" parent="1" source="state" target="deny" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge10" edge="1" parent="1" source="state" target="allow" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
</root>
</mxGraphModel>
</diagram>
</mxfile>
```

</details>

图 03 展示异步检测流程。支持同步检测的小文件可在第 03 步取得结果，下次访问直接进入第 10 步。

| 顺序 | 调用 | 处理内容 |
| --- | --- | --- |
| 1 | `POST /drive/folder/<uuid>/upload/` → [upload](../../drive/views.py#L79) | 解析 multipart 表单。[UploadSizeLimit](../../drive/upload_handlers.py#L41)按分块字节限制文件，`UploadForm` 读取文件和 EXE 确认框 |
| 2 | [upload_file](../../drive/services.py#L113) → `owned_folder → file_name → expected_type` | 检查目标归属、校验名称，按后缀选择校验器 |
| 3 | [stage_upload](../../drive/storage.py#L33) → [validate_content](../../drive/validators.py#L112) | 暂存时重新累计字节。拒绝空文件，验证图片解码、文本编码、PDF 或归档特征等 |
| 4 | [prepare](../../content_safety/services.py#L20) | 检查名称与 EXE 上传确认、计算 SHA-256、比对禁用指纹，准备检测记录 |
| 5 | `atomic(durable=True) → _lock_space → owned_folder` | 在空间行锁内复核目录、重名和剩余容量，防止并发上传超出配额 |
| 6 | [publish](../../drive/storage.py#L52) → `StoredFile.save → Scan.save → space.save → record` | 暂存与正式目录在同一文件系统，使用 `os.replace` 移动原件。写入元数据、检测、用量与审计，成功后重定向回目录 |

默认每批合计 50 MiB、最多 30 个文件，个人初始配额 1 GiB。Nginx 模板限制整份请求 52 MiB，包含表单封装。支持 JPEG、PNG、MP4、PDF、DOCX、XLSX、PPTX、ZIP、EXE 和白名单中的 UTF-8 文本、源码及配置文件。前端选择器的格式列表由后端白名单生成，实际校验在服务端执行。

数据库回滚无法撤销磁盘写入。`stage_upload` 在 `finally` 中清理暂存文件。原件已移入正式目录但数据库写入失败时，服务会尝试删除原件。断电等异常仍可能留下孤立文件，需停机核对后清理。

### 5.2 文件状态与配额

| 操作 | 函数和状态变化 | 对用户的影响 |
| --- | --- | --- |
| 新建、删除目录 | `create_folder / delete_folder` | 校验名称，禁止删除根目录与非空目录 |
| 改名、移动 | `rename_file / move_file` | 更新名称或目录引用。改名须保持格式，同目录检查重名 |
| 个人下载 | [download_file](../../drive/services.py#L285) | 锁定本人可用文件，检查策略和确认，打开原件并记录，事务结束后返回附件 |
| 移入回收站 | [trash_file](../../drive/services.py#L185) · READY → TRASHED | 记住原目录，清空当前目录及名称键，分享版本加一，继续占用空间 |
| 恢复 | [restore_file](../../drive/services.py#L204) · TRASHED → READY | 原目录已删除则回根目录，检查同名、隔离状态和原件是否存在，保留增加后的版本号 |
| 直接删除或彻底清理 | [delete_file](../../drive/services.py#L229) → [finish_delete](../../drive/services.py#L253) | 先提交 PENDING_DELETE，再删除原件、归还容量、标成 DELETED。磁盘清理失败时保留占用，维护任务重试 |

`used_bytes` 统计可用、已回收及待清理文件的总字节数，可用 [check_drive_usage](../../drive/management/commands/check_drive_usage.py) 核对。文件进入 DELETED 状态后，数据库可能保留记录，但原件无法恢复。

<a id="safety"></a>

## 6　文件检测与访问限制

`StoredFile.status` 记录文件的生命周期，`Scan.state` 记录检测进度。文件进入 READY 后即可出现在列表里。若检测仍处于 PENDING，系统会暂时禁用下载和分享。

### 6.1 扫描流程

systemd 定时执行 `python manage.py scan_content --limit 50`。后台按当前策略选择文件，检查指纹和缓存，提取内容并统计命中项。写回前锁定文件与扫描记录，核对 `checked_at`，再更新结果、版本和审计记录。

- **任务分工**　[管理命令](../../drive/management/commands/scan_content.py)调度扫描，[drive/scanning.py](../../drive/scanning.py)管理文件锁与重试，[inspection.py](../../content_safety/inspection.py)按路径、类型和规则检查内容。每份文件对应一条检测记录。
- **扫描时机**　未配置 ClamAV、未开启 OCR 且格式允许时，图片和符合大小要求的文本可同步处理。生产配置默认启用两种引擎。后台选取缺少结果、策略过期、待检、到期重试或已超过 24 小时的可复检记录。
- **结果复用**　[checked_content](../../content_safety/services.py#L105)在需要引擎的路径上，只复用同一所有者、同类型、同摘要、同策略和同引擎版本、24 小时内的 CLEAN / WARN / PRIVATE 结果。复用检测结果不会合并用户的物理文件。
- **关键词匹配**　[Policy.inspect](../../content_safety/policy.py#L118)先做 Unicode 规范化、大小写折叠和格式字符清理，用 Aho–Corasick 自动机匹配多个关键词。例外短语只覆盖落在其范围内的命中。内置[中文词表](../../content_safety/lexicon/README.md)，另查手机、座机、住址、普通护照号、邮箱、凭据、私钥标记、身份证及银行卡特征。`findings` 保存类别或规则 ID 与数量。
- **资源上限**　[extract.py](../../content_safety/extract.py)限制文本总量 200 万字符、归档 200 项及展开 32 MiB、PDF 150 页、OCR 单次 30 秒。开启 OCR 时，扫描页和含图片的混合页由 Poppler 渲染后交给 Tesseract。页面既无原生文本又无法识别时仍会隔离。JPEG、PNG 的 OCR 是另一条处理路径。
- **失败与复检**　明确无法完整检查的 `Incomplete` 进入 BLOCK，其他扫描异常进入 FAILED 并退避重试。提交前复核文件状态与上次检查时间，防止旧任务覆盖新复核。[ScanAdmin.rescan](../../config/operations.py#L125)把经授权选择的文件重新排队。扫描写入 BLOCK 时增加分享版本。

### 6.2 读取前的权限检查

[state_for](../../content_safety/services.py#L37)综合检测记录、禁用指纹、策略版本、当前名称和文件类型。[require_access](../../content_safety/services.py#L69)据此决定能否继续，原件下载还会调用 [verify_download](../../content_safety/services.py#L84)。

| 有效状态 | 对本次操作的影响 |
| --- | --- |
| CLEAN | 继续检查通常的文件与分享权限 |
| WARN | 下载原件前需确认。EXE 上传时还要单独勾选来源确认 |
| PRIVATE | 分享必须指定接收人，下载原件也要确认 |
| PENDING / FAILED | 等待检测完成或重试，暂不开放访问 |
| BLOCK | 隔离，拒绝访问，需复核处理 |

例子：上传只含 `user@example.org` 的合成文本。检测返回 `PRIVATE` 和 `{"email": 1}`。公开分享会失败，指定助教后可以继续。首次下载若触发确认页，服务用 `TimestampSigner` 将会话随机值、账号、文件、分享、摘要、策略和版本等绑定到 300 秒有效的确认凭据。确认页本身不扣次数。见 [E131](../test-evidence.md#e131) 和 [S21](../test-cases.md#s21)。

<a id="share"></a>

## 7　报告的定向交付与签收

![04   交付单  /  下载授权与签收](delivery.svg)

<details>
<summary>展开图 04 的 draw.io XML</summary>

```xml
<mxfile host="app.diagrams.net">
<diagram id="delivery" name="04   交付单  /  下载授权与签收">
<mxGraphModel grid="1" pageWidth="1020" pageHeight="613">
<root>
<mxCell id="0"/><mxCell id="1" parent="0"/>
<mxCell id="title" value="04   交付单  /  下载授权与签收" style="text;strokeColor=none;fillColor=none;fontSize=22;align=left;fontStyle=1;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="12" width="960" height="36" as="geometry"/></mxCell>
<mxCell id="make" value="01   create_link&#xa;接收人、版本、摘要" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#EAF2FF;strokeColor=#3972C3;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="66" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="enter" value="02   enter / unlock&#xa;会话持有证明、提取密码" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#EAF2FF;strokeColor=#3972C3;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="369" y="66" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="pre" value="03   _authorize_read&#xa;账号、内容、次数与确认" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#EAF2FF;strokeColor=#3972C3;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="714" y="66" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="auth" value="06   再次授权&#xa;复核版本、摘要与文件对象" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#E0F6F2;strokeColor=#087B74;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="203" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="lock" value="05   locked_link&#xa;文件 → 分享 → 交付单" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#E0F6F2;strokeColor=#087B74;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="369" y="203" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="read" value="04   事务外读取&#xa;保留句柄、计算 SHA-256" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#FFF3DF;strokeColor=#B86A10;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="714" y="203" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="release" value="07   _record_release&#xa;计次、首次放行、日志" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#E0F6F2;strokeColor=#087B74;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="340" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="send" value="08   FileResponse&#xa;提交后发送原件" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#EAF2FF;strokeColor=#3972C3;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="369" y="340" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="receive" value="09   receive · 单独 POST&#xa;接收人主动确认" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#F0ECFF;strokeColor=#7355BA;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="714" y="340" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="timeline" value="11   access_log&#xa;查看交付历史" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#EAF2FF;strokeColor=#3972C3;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="369" y="477" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="save" value="10   再次锁定并复核&#xa;首次签收时间与审计" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#F0ECFF;strokeColor=#7355BA;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="714" y="477" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="edge0" edge="1" parent="1" source="make" target="enter" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge1" edge="1" parent="1" source="enter" target="pre" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge2" edge="1" parent="1" source="pre" target="read" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge3" edge="1" parent="1" source="read" target="lock" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge4" edge="1" parent="1" source="lock" target="auth" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge5" edge="1" parent="1" source="auth" target="release" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge6" edge="1" parent="1" source="release" target="send" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge7" edge="1" parent="1" source="send" target="receive" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge8" edge="1" parent="1" source="receive" target="save" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge9" edge="1" parent="1" source="save" target="timeline" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
</root>
</mxGraphModel>
</diagram>
</mxfile>
```

</details>

### 7.1 发送者创建链接

旧版地址由 [legacy.py](../../config/legacy.py) 转交现有视图。旧分享字段先经 `ClassicShareForm` 转换，随后与新版入口共用下述校验和事务。自建前端可查阅[接口对照](../backend-interfaces.md#legacy)。

[create](../../sharing/views.py#L57)先查询本人的文件，[ShareForm](../../sharing/forms.py#L9)把接收用户名解析为有效的其他账号。默认有效期 24 小时，可设 1–720 小时。交付单要求指定接收人且允许下载。仅查看链接只适用于可预览格式，不能设置原件下载次数。

[create_link](../../sharing/services.py#L45)在事务中锁文件。若该文件已有相同 `request_id`，直接返回已有分享并跳转分享记录。新请求重查访问策略，生成随机令牌。`ShareLink` 保存令牌摘要、可选密码哈希、接收人和当时的文件分享版本。勾选交付单时，`Delivery` 再保存文件名与扫描摘要。页面一次性组成 `/share/open/#令牌`。创建时间表示链接已生成，系统没有对外邮件送达凭证。

### 7.2 接收者打开链接

1. 浏览器 GET `/share/open/`。井号后的片段留在浏览器。[share.js](../../static/share.js)读取令牌，清掉地址栏片段，再随 CSRF 表单 POST。仅复制清理后的地址无法在新会话中取得持有证明。
2. [enter](../../sharing/services.py#L131)检查令牌格式、摘要、当前文件、分享与策略。已登录的错误账号在接收人检查处被拒。匿名访客访问指定账号详情时会转登录。
3. [_remember](../../sharing/services.py#L103)在 Session 里按分享 ID 保存持有证明、`granted` 和期限。最多 20 条，有效期取 30 分钟与链接剩余时间中较短者。设置了密码的链接需经 `unlock` 检查密码后再取得授权。
4. [session_link](../../sharing/services.py#L154)在后续访问中重新校验会话、账号和当前链接。[active_at](../../sharing/models.py#L65)要求文件可用、版本相同、未撤销且尚未到期。详情页上的按钮只代表生成页面那一刻的结果。

### 7.3 仅剩一次下载机会时的并发处理

原件下载请求 `POST /share/access/<share_id>/download/` 由 [download](../../sharing/views.py#L241) 转交 [open_shared_file](../../sharing/services.py#L234)。两次权限检查的加锁方式如下。

| 时刻 | 请求 A | 请求 B |
| --- | --- | --- |
| 只剩 1 次 | `_authorize_read(lock=False)` 通过 | 同样通过 |
| 计算摘要 | 保留打开的句柄，在事务外读取并回到开头 | 可同时读取，此时发送者也可撤销 |
| A 先取得锁 | `locked_link` 依次锁文件、分享、交付单，重新授权 | 等待行锁 |
| A 放行 | 核对摘要、存储键和文件变更标记，计数加一、记录首次放行和审计，提交 | 取得锁，重查发现次数已用尽，返回 403 |
| 发送 | 事务外返回 `FileResponse` | 无原件，关闭先前打开的句柄 |

表中假设 A 先提交。若发件人在计算摘要期间撤销链接，第二次授权会失败。[same_revision](../../drive/storage.py#L66)通过路径、句柄和变更标记检查原件是否被替换。交付下载仍需读完整份文件，但计算摘要时不占用数据库行锁。

普通分享在事务内授权并打开原件。交付单预览另需核对摘要。[预览](../../sharing/views.py#L216)最多显示 16,384 个字符，图片转为 PNG，宽高均不超过 1400 像素。预览只记访问日志，不计下载次数或放行时间。

### 7.4 交付状态与签收条件

| 交付状态 | 记录依据 | 含义 |
| --- | --- | --- |
| 已生成链接 | `ShareLink.created_at` | 发送人需自行转发链接 |
| 已访问 | 首次成功打开的访问记录 | 链接已打开，接收人身份仍需单独验证 |
| 已放行下载 | `Delivery.released_at` | 服务端首次授权原件下载并提交记录。客户端中途断开仍可能有此时间 |
| 已签收 | `Delivery.received_at` | 指定账号在放行后主动确认收到，无法凭此判断是否阅读 |
| 已撤销 | `ShareLink.revoked_at` | 后续访问被阻止，历史保留，已发出的字节无法收回 |

[receive](../../sharing/services.py#L190)是独立的 POST 事务。先锁定并复核授权、文件版本与已记录摘要，再检查 `released_at`。尚未下载返回 409。已用完下载次数仍可签收，因为这里没有再次申请下载。首次签收写时间、访问日志和审计，重复提交沿用首次结果。撤销也按相同顺序加锁。发送者通过 [access_log](../../sharing/views.py#L136)查看交付历史。

[E139 至 E142](../test-evidence.md#e139)分别验证计算摘要时撤销、并发下载、原件变更和审计失败回滚。完整流程见[分享时序图](../uml/sharing.svg)。

<a id="points"></a>

## 8　签到与积分兑换的重复请求处理

![05   积分  /  签到与兑换去重](points.svg)

<details>
<summary>展开图 05 的 draw.io XML</summary>

```xml
<mxfile host="app.diagrams.net">
<diagram id="points" name="05   积分  /  签到与兑换去重">
<mxGraphModel grid="1" pageWidth="1020" pageHeight="613">
<root>
<mxCell id="0"/><mxCell id="1" parent="0"/>
<mxCell id="title" value="05   积分  /  签到与兑换去重" style="text;strokeColor=none;fillColor=none;fontSize=22;align=left;fontStyle=1;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="12" width="960" height="36" as="geometry"/></mxCell>
<mxCell id="page" value="网页表单&#xa;points.views" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#EAF2FF;strokeColor=#3972C3;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="66" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="service" value="points.services&#xa;两种入口共用业务逻辑" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#EAF2FF;strokeColor=#3972C3;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="369" y="66" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="api" value="JSON 请求&#xa;config.api" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#EAF2FF;strokeColor=#3972C3;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="714" y="66" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="day" value="签到 · _credit_daily&#xa;锁账户，查上海当日流水" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#E0F6F2;strokeColor=#087B74;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="203" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="old" value="已有流水&#xa;返回原记录，created=False" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#F0ECFF;strokeColor=#7355BA;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="369" y="203" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="uuid" value="兑换 · redeem&#xa;锁账户，查本次请求 UUID" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#E0F6F2;strokeColor=#087B74;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="714" y="203" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="credit" value="首次签到&#xa;余额增加 10 分" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#E0F6F2;strokeColor=#087B74;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="340" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="ok" value="流水与审计一起提交&#xa;返回记录，created=True" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#E0F6F2;strokeColor=#087B74;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="369" y="340" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="debit" value="新请求 · 检查整包额度&#xa;检查余额是否足够" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#E0F6F2;strokeColor=#087B74;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="714" y="340" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="inc" value="满足条件 · increase_quota&#xa;扣 50 分，扩容 100 MiB" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#E0F6F2;strokeColor=#087B74;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="369" y="477" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="error" value="余额或整包额度不足&#xa;拒绝新兑换，API 返回 409" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#FCEAED;strokeColor=#B64256;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="714" y="477" width="282" height="82" as="geometry"/></mxCell>
<mxCell id="edge0" edge="1" parent="1" source="page" target="service" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge1" edge="1" parent="1" source="api" target="service" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge2" edge="1" parent="1" source="service" target="day" style="exitX=0.18;exitY=1;entryX=0.8200000000000001;entryY=0;edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge3" edge="1" parent="1" source="service" target="uuid" style="exitX=0.8200000000000001;exitY=1;entryX=0.18;entryY=0;edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge4" edge="1" parent="1" source="day" target="old" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge5" edge="1" parent="1" source="uuid" target="old" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge6" edge="1" parent="1" source="day" target="credit" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge7" edge="1" parent="1" source="credit" target="ok" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge8" edge="1" parent="1" source="uuid" target="debit" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge9" edge="1" parent="1" source="debit" target="inc" style="exitX=0.18;exitY=1;entryX=0.8200000000000001;entryY=0;edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge10" edge="1" parent="1" source="inc" target="ok" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
<mxCell id="edge11" edge="1" parent="1" source="debit" target="error" style="edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;strokeWidth=2;strokeColor=#547089;"><mxGeometry relative="1" as="geometry"/></mxCell>
</root>
</mxGraphModel>
</diagram>
</mxfile>
```

</details>

[积分服务](../../points/services.py)按上海时间计算签到日期。每天签到得 10 分，每 50 分可永久扩容 100 MiB，最多兑换 10 次。

- [check_in](../../points/services.py#L39) 锁定账户后查询当天流水。已签到则返回原记录，否则加分并写入流水和审计。
- [redeem](../../points/services.py#L61) 先按账户和请求编号查重，再核对余额与上限。扣分、[扩容](../../drive/services.py#L52)、记账与审计在同一事务内完成，失败时一并回滚。
- [Entry.Meta](../../points/models.py#L27) 按账户和日期限制重复签到，按账户和请求 UUID 限制重复兑换。

兑换超时后沿用原请求编号，系统返回原流水和 `created=false`，不会重复扣分。详见[积分测试](../../tests/test_points.py)。

<a id="ops"></a>

## 9　错误、审计与后台运行

### 9.1 请求结果与错误处理

| 现象 | 首先看哪里 |
| --- | --- |
| 页面跳登录，API 返回 401 | `login_required`、`LoginRequiredMixin` 与 [endpoint](../../config/api.py#L26)的不同响应 |
| 400 或 415 | 表单错误、查询 UUID 转换、兑换 JSON 和媒体类型。路径中的非法 UUID 也可能直接无法匹配路由而得到 404 |
| 403 或 404 | CSRF、错误接收账号、下载次数用尽、[业务异常](../../core/exceptions.py)、失效链接。本人之外的文件与不存在的文件可给出相同 404 |
| 405 / 409 / 429 | HTTP 方法错误 / 当前业务状态冲突 / 访问频率超限 |
| 收到 HTML 确认页 | [share_page](../../sharing/views.py#L30)或个人下载视图捕获 `ConfirmationRequired`，检查提交的确认凭据 |

[全部分享动态](../../sharing/views.py)按文件所有者筛选所有链接的访问事件。分享记录页的 `last_download` 只取成功下载事件的最大时间。接收方是否签收另查 `Delivery.received_at`。

[ShareAccessLog](../../sharing/models.py#L88)按分享记录打开、解锁、预览、下载和签收。[AuditLog](../../audit/models.py)覆盖账户、文件、积分和运营事件。[log_access](../../sharing/services.py#L179)把访问与审计放在同一事务中。普通资源拒绝由[页面中间件](../../audit/middleware.py)或 JSON 入口各自处理一次。分享拒绝另由 `share_page` 根据能否定位链接决定写哪些记录。

`/audit/me/` 只查本人，`/audit/` 需要 `audit.view_auditlog`。`/ops/` 使用 [OperationsSite](../../config/operations.py)。账号管理限超级用户，后台审计只读，规则编辑和复检分别检查相应权限。规则表单见 [RuleAdmin](../../content_safety/operations.py#L30)。

### 9.2 生产环境的定时任务

| 工作 | 仓库入口 | 要核对的结果 |
| --- | --- | --- |
| 扫描 | [定时器](../../deploy/systemd/cloud-drive-scan.timer)和[服务](../../deploy/systemd/cloud-drive-scan.service) | 开机约 30 秒后启动，上次结束约 30 秒后再运行，每批最多 50 个。任务有内存与时间限制 |
| 日常维护 | [定时器](../../deploy/systemd/cloud-drive-maintenance.timer)和[命令](../../drive/management/commands/maintain_cloud_drive.py) | 每日重试待删除原件，清理旧限流窗口。离线孤儿清理是另一个显式选项，要求应用停机 |
| 配额核对 | `python manage.py check_drive_usage` | 核对各账户用量差异，保留数据供排查 |
| 发布与恢复 | [部署手册](../deployment.md) | 对齐代码提交、环境、依赖、数据库迁移、静态资源和服务版本。恢复需使用同批数据库与私有原件，并核对分享、容量和审计 |

### 9.3 模块与回归测试

| 改动 | 相关测试 | 核心断言 |
| --- | --- | --- |
| 登录、角色和缓存 | [账号](../../tests/test_accounts.py) · [响应约定](../../tests/test_review_contracts.py) | 会话、限速、私有响应头 |
| 网盘与接口 | [文件](../../tests/test_drive.py) · [接口](../../tests/test_drive_api.py) · [功能集成](../../tests/test_ported_features.py) | 所有权、配额、清理、目录和恢复 |
| 策略和异常 | [内容安全](../../tests/test_content_safety.py) · [边界](../../tests/test_security_boundaries.py) | 检测、确认、隔离和故障重试 |
| 授权与并发 | [分享](../../tests/test_sharing.py) · [交付](../../tests/test_delivery.py) · [架构](../../tests/test_architecture.py) | 过期、撤销、版本、次数、签收、查询和锁 |
| 积分 | [账户流水](../../tests/test_points.py) | 午夜、重复键、余额竞争与事务回滚 |

[测试报告](../test-report.md)记录了课程提交包 223 项自动化测试。[验收用例](../test-cases.md)按场景分为 50 项功能测试和 27 项安全测试。S23 已完成隔离恢复，线上日志、账号分权和发布回退仍需现场核验。

<a id="qa"></a>

## 10　源码索引

签到与兑换见 [points/views.py](../../points/views.py) 和 [points/services.py](../../points/services.py)，文件操作见 [drive/views.py](../../drive/views.py) 和 [drive/services.py](../../drive/services.py)，交付逻辑见 [sharing/services.py](../../sharing/services.py)。

[仓库首页](../../README.md) · [项目章程](../project-charter.md) · [需求规格](../srs.md) · [系统设计](../sdd.md) · [测试计划](../test-plan.md) · [全部接口](../backend-interfaces.md)
