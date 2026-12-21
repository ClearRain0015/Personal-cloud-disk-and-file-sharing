# 个人网盘与可控文件共享系统 · 架构导读

**从一份课程报告出发。** 组员把 `报告.pdf` 交给助教，只允许助教下载一次。组员随后改了文件名，助教在手机上打开链接，下载并签收。第二天组员撤销链接。系统要回答四个问题：谁有权下载，拿到的内容是否与提交时一致，最后一次下载由谁使用，撤销后还能查到什么？

**阅读基线**　`main` 整合版 · Django 5.2 / MySQL 8。本文按仓库实现与部署模板说明。线上运行状态另见[部署手册](../deployment.md)与[测试报告](../test-report.md)。

| 可用时间 | 建议路线 |
| --- | --- |
| 3 分钟 | 看图 01、02、04，再读[课堂问答](#qa) |
| 15 分钟 | [威胁模型](#threat) → [上传](#upload) → [内容安全](#safety) → [交付](#share) |
| 30 分钟 | 从[请求入口](#entry)跟读源码，加上[积分事务](#points)、[运维与验证](#ops)，遇到装饰器时打开 [Python 与 Django 手册](../django-python.md) |

每张图下方都附有完整、未压缩的 draw.io XML。支持 XML 图的阅读器可展开对应代码块，其他阅读器直接显示 SVG。用 diagrams.net 打开[五页 XML 合集](flows.xml)可编辑全部新图。仓库原有的[三页系统图](../uml/system.xml)保留了应用架构、积分分支和内容安全流程。

<a id="threat"></a>

## 1　先画信任边界，再决定把检查放在哪里

### 1.1 项目保护什么

| 角色 | 可以做的事 | 程序须独立核对的条件 |
| --- | --- | --- |
| 文件所有者 | 整理目录、下载、分享、撤销、查看历史 | 对象确实归当前账号，文件状态允许操作 |
| 持链访客 | 按链接授权预览或下载 | 令牌持有证明、提取密码、期限、权限、剩余次数 |
| 指定接收人 | 以接收账号访问，可主动签收交付单 | 当前账号 ID 与接收人相同，已经有原件放行记录 |
| 审计员与运维人员 | 按权限查看审计、维护规则、安排复检、管理账号 | 权限分开授予，服务账号与业务账号用途不同 |

系统同时保护原件、文件名、账号会话、链接凭据、用量与积分、签收记录和生产配置。**信任边界**是数据跨越控制主体或权限范围的地方。看图时，沿箭头问一句“上游传来的哪个值，下游还得自己验证？”

![01   信任边界  /  谁把什么交给了谁](boundaries.svg)

<details>
<summary>展开图 01 的 draw.io XML</summary>

```xml
<mxfile host="app.diagrams.net">
<diagram id="boundaries" name="01   信任边界  /  谁把什么交给了谁">
<mxGraphModel grid="1" pageWidth="1020" pageHeight="613">
<root>
<mxCell id="0"/><mxCell id="1" parent="0"/>
<mxCell id="title" value="01   信任边界  /  谁把什么交给了谁" style="text;strokeColor=none;fillColor=none;fontSize=22;align=left;fontStyle=1;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="12" width="960" height="36" as="geometry"/></mxCell>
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

图 01 的箭头表示主要数据交接。完整往返方向见[数据流图 DFD](../uml/data-flow.svg)。B1 至 B8 与[威胁工作表](../threatmodel.md)使用同一套编号。

| 边界 | 例子 | 代码或配置如何处理 |
| --- | --- | --- |
| B1 浏览器到公网入口 | 上传体积、密码、Cookie | [Nginx](../../deploy/nginx/cloud-drive.conf) 终止 HTTPS，限制请求体与速率。Django 继续检查文件字节和会话 |
| B2 代理到应用 | 客户端 IP、请求协议 | Nginx 覆盖转发头，通过本机 socket 到 uWSGI。[生产设置](../../config/settings/prod.py)才启用代理 IP |
| B3 应用到数据库 | 外来 UUID、余额、次数 | ORM 按所有者过滤，约束检查数据形状，行锁协调并发 |
| B4 应用到私有目录 | 原始文件名、字节 | [object_path](../../drive/storage.py#L27)只用独立 UUID 定位原件，公开静态目录与私有目录分离 |
| B5 运维到主机 | 环境变量、备份、代码版本 | systemd 加载环境文件，限制服务的可写路径，恢复需匹配数据库与原件 |
| B6 响应到浏览器 | 用户可控名称和文件内容 | 模板转义、预览限制、附件响应、内容安全策略和禁止缓存 |
| B7 扫描到引擎 | 文件流、图片、提取文本 | 本机 ClamAV 套接字、OCR 标准输入、处理上限、失败重试 |
| B8 仓库到发布 | 更新分支和提交 ID | 部署手册记录快进更新、健康检查及失败时保留旧版本的流程。具体上线版本需在主机核对 |

### 1.2 从 STRIDE 推导代码和测试

STRIDE 把威胁分成六类。先定位资产与边界，再写出可能发生的错误、控制它的函数，以及可以观察到的结果。项目以可能性和影响各 1–3 级相乘，6–9 为高风险。分值描述实施控制前的固有风险。下表按类别覆盖全部 22 个威胁编号，逐项状态见[原工作表](../threatmodel.md)。

| 类别与编号 | 业务问题 | 关键控制 | 验证入口 |
| --- | --- | --- | --- |
| S 假冒 · T01–02 | 换账号后还能沿用授权吗 | 认证、Session、可信代理、限流 | [S01](../test-cases.md#s01) |
| T 篡改 · T03–05、13–14、18、21 | 请求、文件和计数是否对应原意 | 参数绑定、CSRF、文件校验、幂等键、确认签名、发布版本 | [S17](../test-cases.md#s17) |
| R 抵赖 · T06、22 | 下载后谁主动点过签收 | 独立的放行和签收时间，访问记录与审计同事务写入 | [S27](../test-cases.md#s27) |
| I 信息泄露 · T07–08、15 | 令牌或敏感内容是否外流 | 链接片段、摘要、私有存储、按内容限制分享 | [S18](../test-cases.md#s18) |
| D 拒绝服务 · T09、17、20 | 文件和解析任务能否耗尽资源，故障后能否恢复 | 上传、展开和执行时间限制，配额，备份与恢复演练 | [S20](../test-cases.md#s20) · [S23](../test-cases.md#s23) |
| E 权限提升 · T10–12、16、19 | 他人目录、过期链接或待检文件能否被读到 | 所有者过滤、重验授权、预览隔离、策略版本、复检权限 | [S11](../test-cases.md#s11) · [S19](../test-cases.md#s19) |

**跟一条证据链。** T22 提出“把下载当作已签收”的风险。[SR21](../srs.md)要求指定接收人主动签收。[Delivery](../../sharing/models.py#L69)保存两个时间，[receive](../../sharing/services.py#L185)先检查放行记录，再写签收时间。[S27](../test-cases.md#s27)描述并发场景，[E118](../test-evidence.md#e118)链接到测试方法。看到编号时，FR 表示功能需求，SR 表示安全需求，F / S 表示测试场景，E 表示具体自动化方法。

<a id="entry"></a>

## 2　从浏览器进入 Python

### 2.1 三个入口共用一套业务代码

- **开发入口**　[manage.py](../../manage.py)接收 `runserver`、`test`、`migrate` 等命令。[base.py](../../config/settings/base.py)集中定义应用、中间件、模板、MySQL、时区和上传处理器。
- **生产入口**　[systemd](../../deploy/systemd/cloud-drive.service)模板启动 uWSGI，加载 [config.wsgi.application](../../config/wsgi.py)。公网请求经 Nginx 转到 `/run/cloud-drive/uwsgi.sock`。静态 CSS 和 JS 由 Nginx 提供。文件下载经过 Django 授权。
- **后台入口**　systemd 定时调用 Django 管理命令扫描、维护。命令直接使用服务与模型，无须模拟浏览器登录。耗时任务和 Web 请求是不同进程。

这是一个**模块化单体**。账号、网盘和积分各自分目录组织，运行时可以直接调用 Python 函数，并共用一次数据库事务。例如积分扩容直接调用 `drive.services.increase_quota`，无须再发 HTTP 请求。

### 2.2 点开“我的文件”时发生了什么

~~~text
GET /drive/
  → config.urls 以 drive/ 匹配 drive.urls
  → 空子路径选中 drive.views.browse(request, folder_id=None)
  → login_required → require_GET
  → drive.listing.directory_listing(request.user, folder_id, request.GET)
      → ensure_space → 根目录，或 owned_folder → 指定目录
      → folder_trail + 子目录分页 + 文件分页
  → render(request, "drive/browse.html", 上下文)
  → 浏览器收到 HTML，加载 CSS、主题与交互脚本
~~~

[路由表](../../config/urls.py)决定目标，[中间件列表](../../config/settings/base.py)决定通用处理。请求进入时 Session 中间件挂上会话，认证中间件提供 `request.user`。路由解析后，CSRF 中间件在视图执行前检查需要保护的请求。视图装饰器继续检查登录和方法。响应沿中间件链返回，[ContentPolicyMiddleware](../../config/middleware.py#L7)添加 CSP 和私有路由的禁止缓存头。

| URL 前缀 | 从哪里开始读 | 继续跟到哪里 |
| --- | --- | --- |
| `/`、`/account/` | 根路径重定向到网盘。[账号路由](../../accounts/urls.py) | [类视图](../../accounts/views.py) → 表单、认证、限速 |
| `/drive/` | [网盘路由](../../drive/urls.py) | [视图](../../drive/views.py) → [查询](../../drive/listing.py)或[写操作](../../drive/services.py) → [存储](../../drive/storage.py) |
| `/share/` | [分享路由](../../sharing/urls.py) | [视图](../../sharing/views.py) → [授权与交付](../../sharing/services.py) |
| `/points/` | [积分视图](../../points/views.py) | [积分账户与流水](../../points/services.py) → 网盘扩容 |
| `/audit/`、`/ops/` | [日志列表](../../audit/views.py) · [运维站点](../../config/operations.py) | 按角色控制个人记录、全站审计、账号、规则和复检 |
| `/api/v1/` | [同源 JSON 路由与视图](../../config/api.py) | 会话、容量、目录、检测状态、积分概览与流水、签到、兑换 |

**前端与后端怎么接。** [基础模板](../../templates/base.html)提供布局，[app.js](../../static/app.js)处理菜单、拖放、复制链接等，[theme.js](../../static/theme.js)控制主题，[share.js](../../static/share.js)处理分享入口。目录页面和 JSON 复用 `directory_listing`。上传、移动和交付等仍走页面表单与重定向。换前端时请根据[接口手册](../backend-interfaces.md)区分 HTML、JSON 和附件三类响应。

<a id="data"></a>

## 3　数据库里的一份文件，磁盘上的一份原件

![02   数据关系  /  箭头从主体指向关联数据](entities.svg)

<details>
<summary>展开图 02 的 draw.io XML</summary>

```xml
<mxfile host="app.diagrams.net">
<diagram id="entities" name="02   数据关系  /  箭头从主体指向关联数据">
<mxGraphModel grid="1" pageWidth="1020" pageHeight="613">
<root>
<mxCell id="0"/><mxCell id="1" parent="0"/>
<mxCell id="title" value="02   数据关系  /  箭头从主体指向关联数据" style="text;strokeColor=none;fillColor=none;fontSize=22;align=left;fontStyle=1;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="12" width="960" height="36" as="geometry"/></mxCell>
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

图 02 画的是业务关联。外键实际存在哪一端，见[完整实体图](../uml/entities.svg)及 [drive/models.py](../../drive/models.py)、[sharing/models.py](../../sharing/models.py)、[points/models.py](../../points/models.py)。以 `报告.pdf` 为例，以下几个字段承担不同职责。

| 字段 | 回答的问题 | 重命名或撤销后 |
| --- | --- | --- |
| `StoredFile.id` | 在业务里是哪条记录 | 改名、移动后保持 UUID |
| `display_name / name_key` | 用户看见什么，同目录是否重名 | 展示名与规范化名称的摘要一起更新 |
| `storage_key` | 原件在哪 | `objects/前两位/完整十六进制键`，改名不搬动原件 |
| `Scan.sha256` | 扫描的内容是哪一份 | 改名不改变文件字节。交付单另存发送时的摘要和名称 |
| `share_version / file_share_version` | 原有分享是否仍适用 | 入回收站时文件版本加一，恢复后旧链接继续失效 |
| `ShareLink.token_hash` | 来访者是否拿过有效链接 | 首次提交原令牌时按摘要匹配。单独撤销写 `revoked_at` |
| `Scan.policy` | 扫描使用哪套规则 | 规则版本过期需要重新判断访问状态 |

**一个容易混淆的细节。** 交付单保存 `sent_name` 和 `sha256`，没有再复制一份 PDF。下载响应由 [attachment](../../drive/services.py#L269)使用文件当前名称生成。发送时的名称仍可在交付记录中查到，内容则靠摘要核对。

## 4　注册、登录和目录浏览

### 4.1 登录成功前后

1. [RegisterView](../../accounts/views.py#L23)使用继承 `UserCreationForm` 的注册表单。有效时父类保存用户，项目写审计，跳转登录。用户首次使用网盘时才由 [ensure_space](../../drive/services.py#L24)初始化根目录与配额。并发首次进入时，先锁用户行再查一遍，避免各自建根。
2. [AccountLoginView.post](../../accounts/views.py#L60)规范化用户名用于限速。调用 [consume_attempts](../../accounts/services.py#L18)，按 900 秒固定时间窗记录 IP 和用户名维度，每窗分别允许 40、10 次尝试。统计发生在认证之前。提取密码复用同一机制，按 IP 和“链接加 IP”分别为 40、8 次。
3. `AttemptBucket` 使用带密钥的摘要标识对象。超限返回 429，首次超限另记审计。允许时交给 Django `LoginView`，成功建立登录会话，失败写拒绝记录。登录身份由后续请求的 `request.user` 取得。
4. `ProfileView.get_object` 取当前用户，资料字段由 [ProfileForm](../../accounts/forms.py#L17)选择。密码修改交给 `PasswordChangeView`，退出用 POST，视图先留住操作者再调用父类退出并记录。

### 4.2 目录查询为什么单独写在 listing.py

[目录服务](../../drive/listing.py#L68)统一处理页面和 JSON。普通浏览限制当前目录，输入 `q` 后在本人全部可用文件中按显示名搜索，并一起取出所在目录。目录与文件各 25 项，分别用 `directories` 和 `page` 翻页。排序从 `SORTS` 白名单选择，主键作为第二排序键。

[folder_trail](../../drive/listing.py#L20)用 MySQL 8 的递归 CTE 从父目录往上找，参数单独绑定，每批 128 层。每层限定所有者，遇到环、断链或无法回到本人的根目录时拒绝展示。已取得当前目录和根目录后，32 层路径额外查 1 次，132 层查 2 次。这是祖先查询数量，整页还会查文件和分页总数。见 [E133](../test-evidence.md#e133)。

[移动页](../../templates/drive/move.html)用 `?target=目录UUID&page=2` 探索指定目录的直属子目录。[MoveForm](../../drive/forms.py#L20)把提交的 `folder` 限定在当前用户的目录集合中，[move_file](../../drive/services.py#L164)在写入前再次核验源文件、目标目录与重名。

<a id="upload"></a>

## 5　上传、下载与删除

### 5.1 提交报告时，什么时候真正占用配额

![03   上传  /  从表单到私有原件，再到访问决策](upload.svg)

<details>
<summary>展开图 03 的 draw.io XML</summary>

```xml
<mxfile host="app.diagrams.net">
<diagram id="upload" name="03   上传  /  从表单到私有原件，再到访问决策">
<mxGraphModel grid="1" pageWidth="1020" pageHeight="613">
<root>
<mxCell id="0"/><mxCell id="1" parent="0"/>
<mxCell id="title" value="03   上传  /  从表单到私有原件，再到访问决策" style="text;strokeColor=none;fillColor=none;fontSize=22;align=left;fontStyle=1;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="12" width="960" height="36" as="geometry"/></mxCell>
<mxCell id="form" value="01   upload&#xa;UploadForm · 单个文件" style="rounded=1;arcSize=14;whiteSpace=wrap;fillColor=#EAF2FF;strokeColor=#3972C3;strokeWidth=1.6;fontSize=17;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="66" width="282" height="82" as="geometry"/></mxCell>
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

图 03 展示需要后台处理的路径。小文件可能在第 03 步就得到检测结果，提交后下次访问直接走第 10 步。

| 顺序 | 调用 | 这一步解决什么问题 |
| --- | --- | --- |
| 1 | `POST /drive/folder/<uuid>/upload/` → [upload](../../drive/views.py#L61) | 解析 multipart 表单。[UploadSizeLimit](../../drive/upload_handlers.py#L5)按分块字节限制文件，`UploadForm` 读取文件和 EXE 确认框 |
| 2 | [upload_file](../../drive/services.py#L103) → `owned_folder → file_name → expected_type` | 检查目标归属、规范化名称，按后缀选择校验器 |
| 3 | [stage_upload](../../drive/storage.py#L33) → [validate_content](../../drive/validators.py#L42) | 暂存时重新累计字节。拒绝空文件，验证图片解码、文本编码、PDF 或归档特征等 |
| 4 | [prepare](../../content_safety/services.py#L20) | 检查名称与 EXE 上传确认、计算 SHA-256、比对禁用指纹，准备检测记录 |
| 5 | `atomic(durable=True) → _lock_space → owned_folder` | 取得用量行锁后再算剩余空间，复查目录和重名。两次并发上传无法同时花掉同一份可用空间 |
| 6 | [publish](../../drive/storage.py#L52) → `StoredFile.save → Scan.save → space.save → record` | 暂存与正式目录在同一文件系统，使用 `os.replace` 移动原件。写入元数据、检测、用量与审计，成功后重定向回目录 |

默认每批合计 50 MiB、最多 30 个文件，个人初始配额 1 GiB。Nginx 模板限制整份请求 52 MiB，包含表单封装。支持 JPEG、PNG、MP4、PDF、DOCX、XLSX、PPTX、ZIP、EXE 和白名单中的 UTF-8 文本、源码及配置文件。前端选择器的格式列表由后端白名单生成，实际校验在服务端执行。

**故障窗口。** 数据库回滚只覆盖数据库操作。`stage_upload` 在 `finally` 清理暂存路径，上传流程对已发布但写入未完成的对象尝试补偿删除。突然掉电或提交结果不明可能留下孤儿对象，因此还要有离线核对与清理。

### 5.2 文件状态与配额

| 操作 | 函数和状态变化 | 对用户的影响 |
| --- | --- | --- |
| 新建、删除目录 | `create_folder / delete_folder` | 规范化名称，禁止删除根目录与非空目录 |
| 改名、移动 | `rename_file / move_file` | 更新名称或目录引用。改名须保持格式，同目录检查重名 |
| 个人下载 | [download_file](../../drive/services.py#L277) | 锁定本人可用文件，检查策略和确认，打开原件并记录，事务结束后返回附件 |
| 移入回收站 | [trash_file](../../drive/services.py#L178) · READY → TRASHED | 记住原目录，清空当前目录及名称键，分享版本加一，继续占用空间 |
| 恢复 | [restore_file](../../drive/services.py#L197) · TRASHED → READY | 原目录已删除则回根目录，检查同名、隔离状态和原件是否存在，保留增加后的版本号 |
| 直接删除或彻底清理 | [delete_file](../../drive/services.py#L222) → [finish_delete](../../drive/services.py#L246) | 先提交 PENDING_DELETE，再删除原件、归还容量、标成 DELETED。磁盘清理失败时保留占用，维护任务重试 |

因此 **used_bytes = 可用文件 + 回收站文件 + 待清理文件的字节总和**。可用 [check_drive_usage](../../drive/management/commands/check_drive_usage.py)核对。删除后元数据可保留，原件不能从 DELETED 恢复。

<a id="safety"></a>

## 6　为什么上传成功后还不能立即分享

同一个文件有两种状态。`StoredFile.status` 管生命周期，`Scan.state` 管检测。列表能看见一份 READY 文件，下载仍可能因 PENDING 被拒。读这部分代码时，先找判断条件，再看扫描如何改变条件。

### 6.1 检测流水线

~~~text
systemd → python manage.py scan_content --limit 50
  → Command.handle → policy.current → scanning.candidates
  → scanning.scan_one → storage.object_path → services.checked_content
      → fingerprint → 核验原摘要、禁用指纹与缓存条件
      → inspection.inspect_path → antivirus.infected（需要时）
      → extract.extract → pieces → 文本 / PDF / Office / ZIP / 图片 OCR
      → Policy.inspect → 风险级别与分类计数
  → 锁定 StoredFile 和 Scan → 比对 checked_at → 保存结果、更新版本与审计
~~~

- **任务归属**　[drive/scanning.py](../../drive/scanning.py)了解网盘文件、锁与重试。[inspection.py](../../content_safety/inspection.py)只处理路径、类型及规则。[管理命令](../../drive/management/commands/scan_content.py)负责调度。检测数据与文件仍通过一对一关联连接。
- **何时检查**　未配置 ClamAV、未开启 OCR 且格式允许时，图片和符合大小要求的文本可同步处理。生产配置默认启用两种引擎。后台选取缺少结果、策略过期、待检、到期重试或已超过 24 小时的可复检记录。
- **何时复用**　[checked_content](../../content_safety/services.py#L91)在需要引擎的路径上，只复用同一所有者、同类型、同摘要、同策略和同引擎版本、24 小时内的 CLEAN / WARN / PRIVATE 结果。复用检测结果不会合并用户的物理文件。
- **如何匹配**　[Policy.inspect](../../content_safety/policy.py#L85)先做 Unicode 规范化、大小写折叠和格式字符清理，用 Aho–Corasick 自动机匹配多个关键词。例外短语只覆盖落在其范围内的命中。内置[中文词表](../../content_safety/lexicon/README.md)，另查手机、座机、住址、普通护照号、邮箱、凭据、私钥标记、身份证及银行卡特征。`findings` 保存类别或规则 ID 与数量。
- **资源上限**　[extract.py](../../content_safety/extract.py)限制文本总量 200 万字符、归档 200 项及展开 32 MiB、PDF 150 页、OCR 单次 30 秒。开启 OCR 时，扫描页和含图片的混合页由 Poppler 渲染后交给 Tesseract。页面既无原生文本又无法识别时仍会隔离。JPEG、PNG 的 OCR 是另一条处理路径。
- **失败与复检**　明确无法完整检查的 `Incomplete` 进入 BLOCK，其他扫描异常进入 FAILED 并退避重试。提交前复核文件状态与上次检查时间，防止旧任务覆盖新复核。[ScanAdmin.rescan](../../config/operations.py#L76)把经授权选择的文件重新排队。扫描写入 BLOCK 时增加分享版本。

### 6.2 每次读取都要重新作决定

[state_for](../../content_safety/services.py#L37)综合检测记录、禁用指纹、策略版本、当前名称和文件类型。[require_access](../../content_safety/services.py#L55)据此决定能否继续，原件下载还会调用 [verify_download](../../content_safety/services.py#L70)。

| 有效状态 | 对本次操作的影响 |
| --- | --- |
| CLEAN | 继续检查通常的文件与分享权限 |
| WARN | 下载原件前需确认。EXE 上传时还要单独勾选来源确认 |
| PRIVATE | 分享必须指定接收人，下载原件也要确认 |
| PENDING / FAILED | 等待检测完成或重试，暂不开放访问 |
| BLOCK | 隔离，拒绝访问，需复核处理 |

例子：上传只含 `user@example.org` 的合成文本。检测返回 `PRIVATE` 和 `{"email": 1}`。公开分享会失败，指定助教后可以继续。首次下载若触发确认页，服务用 `TimestampSigner` 将会话随机值、账号、文件、分享、摘要、策略和版本等绑定到 300 秒有效的确认凭据。确认页本身不扣次数。见 [E131](../test-evidence.md#e131) 和 [S21](../test-cases.md#s21)。

<a id="share"></a>

## 7　主线案例　助教下载与签收

![04   交付单  /  从链接到两次独立的提交](delivery.svg)

<details>
<summary>展开图 04 的 draw.io XML</summary>

```xml
<mxfile host="app.diagrams.net">
<diagram id="delivery" name="04   交付单  /  从链接到两次独立的提交">
<mxGraphModel grid="1" pageWidth="1020" pageHeight="613">
<root>
<mxCell id="0"/><mxCell id="1" parent="0"/>
<mxCell id="title" value="04   交付单  /  从链接到两次独立的提交" style="text;strokeColor=none;fillColor=none;fontSize=22;align=left;fontStyle=1;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="12" width="960" height="36" as="geometry"/></mxCell>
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
2. [enter](../../sharing/services.py#L126)检查令牌格式、摘要、当前文件、分享与策略。已登录的错误账号在接收人检查处被拒。匿名访客访问指定账号详情时会转登录。
3. [_remember](../../sharing/services.py#L98)在 Session 里按分享 ID 保存持有证明、`granted` 和期限。最多 20 条，有效期取 30 分钟与链接剩余时间中较短者。设置了密码的链接需经 `unlock` 检查密码后再取得授权。
4. [session_link](../../sharing/services.py#L149)在后续访问中重新校验会话、账号和当前链接。[active_at](../../sharing/models.py#L24)要求文件可用、版本相同、未撤销且尚未到期。详情页上的按钮只代表生成页面那一刻的结果。

### 7.3 最后一次下载，两个请求同时到达

`POST /share/access/<share_id>/download/` 经 [download](../../sharing/views.py#L227)进入 [open_shared_file](../../sharing/services.py#L229)。用下面这张表对照代码中的两个 `lock` 参数。

| 时刻 | 请求 A | 请求 B |
| --- | --- | --- |
| 只剩 1 次 | `_authorize_read(lock=False)` 通过 | 同样通过 |
| 计算摘要 | 保留打开的句柄，在事务外读取并回到开头 | 可同时读取，此时发送者也可撤销 |
| A 先取得锁 | `locked_link` 依次锁文件、分享、交付单，重新授权 | 等待行锁 |
| A 放行 | 核对摘要、存储键和文件变更标记，计数加一、记录首次放行和审计，提交 | 取得锁，重查发现次数已用尽，返回 403 |
| 发送 | 事务外返回 `FileResponse` | 无原件，关闭先前打开的句柄 |

这里假设 A 先提交，两者次序可互换。若发送者在摘要计算期间先撤销，第二次授权会失败。若摘要读取后原件发生替换或变更，[same_revision](../../drive/storage.py#L66)比较路径对象、句柄及变更标记。应用按原件发布后不原地改写的方式管理存储。每次交付读取仍需通读原件，优化缩短的是持锁范围。

**普通分享与预览。** 普通分享无需交付单摘要预读，在事务里完成授权并打开原件。预览使用 [preview](../../sharing/views.py#L202)，文本显示前 16,384 字符，图片缩放到 1400 × 1400 以内并转为 PNG。预览写访问记录，不消耗下载次数，也不会产生首次放行时间。交付单预览同样检查摘要。

### 7.4 什么时候能显示“已签收”

| 可观察事件 | 依据 | 能说明什么 |
| --- | --- | --- |
| 已创建 | `ShareLink.created_at` | 发送者生成了链接 |
| 已放行下载 | `Delivery.released_at` | 服务端首次授权原件下载并提交记录。客户端中途断开仍可能有此时间 |
| 已签收 | `Delivery.received_at` | 指定账号在放行后主动确认收到，无法凭此判断是否阅读 |
| 已撤销 | `ShareLink.revoked_at` | 后续访问被阻止，历史保留，已发出的字节无法收回 |

[receive](../../sharing/services.py#L185)是独立的 POST 事务。先锁定并复核授权、文件版本与已记录摘要，再检查 `released_at`。尚未下载返回 409。已用完下载次数仍可签收，因为这里没有再次申请下载。首次签收写时间、访问日志和审计，重复提交沿用首次结果。撤销也按相同顺序加锁。发送者通过 [access_log](../../sharing/views.py#L122)查看交付历史。

**亲自验证**　读 [E139–E142](../test-evidence.md#e139)，依次观察摘要计算中撤销、两个下载争一次额度、原件变更、审计失败回滚。完整交互见[分享时序图](../uml/sharing.svg)。

<a id="points"></a>

## 8　积分和扩容　如何让重试只生效一次

![05   积分  /  两种操作如何识别重复提交](points.svg)

<details>
<summary>展开图 05 的 draw.io XML</summary>

```xml
<mxfile host="app.diagrams.net">
<diagram id="points" name="05   积分  /  两种操作如何识别重复提交">
<mxGraphModel grid="1" pageWidth="1020" pageHeight="613">
<root>
<mxCell id="0"/><mxCell id="1" parent="0"/>
<mxCell id="title" value="05   积分  /  两种操作如何识别重复提交" style="text;strokeColor=none;fillColor=none;fontSize=22;align=left;fontStyle=1;fontColor=#15304B;" vertex="1" parent="1"><mxGeometry x="24" y="12" width="960" height="36" as="geometry"/></mxCell>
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

**规则。** [points/services.py](../../points/services.py)按上海自然日签到，每天 10 分。50 分兑换 100 MiB 永久容量，累计兑换不得超过 1 GiB。1024 ÷ 100 取整为 10 包，实际最多增加 **1000 MiB**。初始配额为默认值时，兑换满后为 2024 MiB。`overview` 以账户余额和剩余整包数计算能否兑换。

- [check_in](../../points/services.py#L39)先确保账户存在，再进入 `_credit_daily`。锁账户后查当日流水，有则返回原记录与 `False`。否则加分并写流水和审计。
- [redeem](../../points/services.py#L61)锁积分账户，先查该账号和 `request_id` 的既有流水，再检查累计上限和余额。新请求扣分并增加累计兑换量，调用 [increase_quota](../../drive/services.py#L50)锁定网盘、增加配额，最后写负分流水和审计。同一外层事务内任一步异常都会回滚相关数据库写入。
- [Entry.Meta](../../points/models.py#L12)提供两组唯一约束。签到按账户与日期，兑换按账户与请求 UUID。行锁协调同时写入，唯一约束保证记录不重复。

**手算一遍。** 第五天签到后余额 50 分。用编号 A 兑换，余额变 0，默认总容量变 1124 MiB。响应丢失后用 A 再发，返回原流水与 `created=false`。换成 B 就是一笔新兑换，API 返回 409。重试判断在余额判断之前，因此第一次成功后余额不足也能查回结果。见[积分测试](../../tests/test_points.py)。

<a id="ops"></a>

## 9　错误、审计与后台运行

### 9.1 从结果反查代码

| 现象 | 首先看哪里 |
| --- | --- |
| 页面跳登录，API 返回 401 | `login_required`、`LoginRequiredMixin` 与 [endpoint](../../config/api.py#L26)的不同响应 |
| 400 或 415 | 表单错误、查询 UUID 转换、兑换 JSON 和媒体类型。路径中的非法 UUID 也可能直接无法匹配路由而得到 404 |
| 403 或 404 | CSRF、错误接收账号、下载次数用尽、[业务异常](../../core/exceptions.py)、失效链接。本人之外的文件与不存在的文件可给出相同 404 |
| 405 / 409 / 429 | HTTP 方法错误 / 当前业务状态冲突 / 访问频率超限 |
| 收到 HTML 确认页 | [share_page](../../sharing/views.py#L30)或个人下载视图捕获 `ConfirmationRequired`，检查提交的确认凭据 |

[全部分享动态](../../sharing/views.py)按文件所有者筛选所有链接的访问事件。分享记录页的 `last_download` 只取成功下载事件的最大时间。接收方是否签收另查 `Delivery.received_at`。

**两份日志的用途。** [ShareAccessLog](../../sharing/models.py#L88)按分享记录打开、解锁、预览、下载和签收。[AuditLog](../../audit/models.py)覆盖账户、文件、积分和运营事件。[log_access](../../sharing/services.py#L174)把访问与审计放在同一事务中。普通资源拒绝由[页面中间件](../../audit/middleware.py)或 JSON 入口各自处理一次。分享拒绝另由 `share_page` 根据能否定位链接决定写哪些记录。

`/audit/me/` 只查本人，`/audit/` 需要 `audit.view_auditlog`。`/ops/` 使用 [OperationsSite](../../config/operations.py)。账号管理限超级用户，后台审计只读，规则编辑和复检分别检查相应权限。规则表单见 [RuleAdmin](../../content_safety/operations.py#L30)。

### 9.2 生产环境有哪些定时工作

| 工作 | 仓库入口 | 要核对的结果 |
| --- | --- | --- |
| 扫描 | [定时器](../../deploy/systemd/cloud-drive-scan.timer)和[服务](../../deploy/systemd/cloud-drive-scan.service) | 开机约 30 秒后启动，上次结束约 30 秒后再运行，每批最多 50 个。任务有内存与时间限制 |
| 日常维护 | [定时器](../../deploy/systemd/cloud-drive-maintenance.timer)和[命令](../../drive/management/commands/maintain_cloud_drive.py) | 每日重试待删除原件，清理旧限流窗口。离线孤儿清理是另一个显式选项，要求应用停机 |
| 配额核对 | `python manage.py check_drive_usage` | 核对各账户用量差异，保留数据供排查 |
| 发布与恢复 | [部署手册](../deployment.md) | 对齐代码提交、环境、依赖、数据库迁移、静态资源和服务版本。恢复需使用同批数据库与私有原件，并核对分享、容量和审计 |

### 9.3 一次改动应该验证哪些层

| 改动 | 相关测试 | 核心断言 |
| --- | --- | --- |
| 登录、角色和缓存 | [账号](../../tests/test_accounts.py) · [响应约定](../../tests/test_review_contracts.py) | 会话、限速、私有响应头 |
| 网盘与接口 | [文件](../../tests/test_drive.py) · [接口](../../tests/test_drive_api.py) · [功能集成](../../tests/test_ported_features.py) | 所有权、配额、清理、目录和恢复 |
| 策略和异常 | [内容安全](../../tests/test_content_safety.py) · [边界](../../tests/test_security_boundaries.py) | 检测、确认、隔离和故障重试 |
| 授权与并发 | [分享](../../tests/test_sharing.py) · [交付](../../tests/test_delivery.py) · [架构](../../tests/test_architecture.py) | 过期、撤销、版本、次数、签收、查询和锁 |
| 积分 | [账户流水](../../tests/test_points.py) | 午夜、重复键、余额竞争与事务回滚 |

[2026-12-16 回归报告](../test-report.md)记录 142 个自动化方法通过。它们对应[44 个功能场景和 27 个安全场景](../test-cases.md)，方法和场景是多对多关系。实际引擎效果、生产日志与权限、资源峰值和同批恢复等还要分别看现场验证状态。

<a id="qa"></a>

## 10　课堂问答与源码阅读顺序

**为什么不用 UUID 直接判断权限？** UUID 标识要查的记录。个人路径还要按所有者过滤，分享路径要核验授权、接收人和链接当前状态。

**为什么改名后仍然能核对交付内容？** 文件名是元数据。交付单保存发送时的名称和 SHA-256，下载时校验实际打开的文件。原件没有随显示名变化。

**为什么回收后恢复，原分享仍不能用？** 旧链接保存版本 n，文件在回收时变成 n+1。恢复只恢复目录和可用状态。

**为什么两次检查授权？** 第一次避免给未授权请求读取原件。计算摘要期间可能发生撤销和并发下载，第二次在锁内确认本次仍可放行。

**为什么不能只靠前端禁用兑换按钮？** 请求可能重试，网页和 JSON 接口也能同时提交。服务端用同一套账户锁、业务键和数据库约束处理。

**建议阅读顺序**　先开 [points/views.py](../../points/views.py) 和 [points/services.py](../../points/services.py)，跟完一次签到。再看 [drive/views.py](../../drive/views.py) 与 [drive/services.py](../../drive/services.py)，最后对着图 04 跟 [sharing/services.py](../../sharing/services.py)。回到[语法手册](../django-python.md)做文末自测。

[仓库首页](../../README.md) · [项目章程](../project-charter.md) · [需求规格](../srs.md) · [系统设计](../sdd.md) · [测试计划](../test-plan.md) · [全部接口](../backend-interfaces.md)
