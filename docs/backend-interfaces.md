# 后端接口与前端接入手册

适用版本为 `main` 整合版。旧前端迁移请先看[新旧接口对照表](#legacy)。路径以应用部署在站点根目录为例。本文记录浏览器可用的 HTTP 入口、表单字段、响应行为和 Django 模板上下文。

## 1. 前端接入方式

页面路由输出 Django 渲染的 HTML、重定向或文件内容。**要重写界面并保留 Python 后端，可以在 `templates/` 和 `static/` 中替换页面、样式及脚本**，继续使用现有 URL 名称、模板变量和表单字段。模板通过 `{% url ... %}` 生成地址，通过 `{% static ... %}` 加载资源。

同源前端可通过以下 JSON 接口读取会话、目录和容量，通过页面表单提交上传、移动和分享等操作。

### 同源 JSON 查询接口（v1）

以站点根目录的 `/api/v1/` 为前缀，使用浏览器现有的 Django Session。这三个 GET 请求无需 CSRF 字段。响应为 `application/json`，带 `Cache-Control: private, no-store`。用户可通过原登录页面建立会话。

| 方法与路径 | URL 名称 | 用途 |
| --- | --- | --- |
| GET `/api/v1/session/` | `api:session` | 查询登录状态。匿名返回 `{"authenticated":false,"user":null}`；登录后如 `{"authenticated":true,"user":{"id":7,"username":"lin"}}`。两者都是 200。 |
| GET `/api/v1/drive/space/` | `api:space` | 查询本人空间。返回根目录 UUID、总配额、已用和可用字节。新账号首次读取会初始化根目录和默认配额。 |
| GET `/api/v1/drive/folders/` | `api:folders` | 列出本人根目录。可选 `folder_id` 指定子目录，`page` 翻文件页，`directories` 翻文件夹页，`q` 按文件名搜索，`sort` 指定排序。 |

**空间示例**（剩余量为总配额减去已用量）

~~~json
{"root_folder_id":"a5e7434a-aca2-42cb-8661-d62fb581dba3","quota_bytes":1073741824,"used_bytes":2048,"available_bytes":1073739776}
~~~

移入回收站后文件继续占用容量，永久删除并完成清理后释放。所有容量字段使用字节，1 MiB = 1,048,576 字节。

**目录响应示例**

~~~json
{
  "folder": {"id":"a5e7434a-aca2-42cb-8661-d62fb581dba3","name":"我的文件","parent_id":null},
  "trail": [{"id":"a5e7434a-aca2-42cb-8661-d62fb581dba3","name":"我的文件","parent_id":null}],
  "query": "",
  "folders": {"items":[],"page":1,"pages":1,"total":0},
  "files": {
    "items":[{"id":"e78668b1-db19-43a9-ab00-6ed84ef453a6","name":"会议记录.txt","folder_id":"a5e7434a-aca2-42cb-8661-d62fb581dba3","size_bytes":2048,"content_type":"text/plain","created_at":"2026-12-11T03:00:00Z"}],
    "page":1,"pages":1,"total":1
  }
}
~~~

`trail` 按根目录到当前目录排列。子目录条目与 `folder` 的字段相同。网页与 JSON 接口共用 `sort` 参数。默认值 `default` 或无效值按文件夹名称升序、文件创建时间倒序排列。`name` 和 `reverse` 按名称升序和降序排列，`recent` 和 `oldest` 按创建时间倒序和升序排列。`largest` 和 `smallest` 按文件大小降序和升序排列，文件夹仍按名称升序排列。排序先于分页。两组列表独立分页，每页 25 条，页码从 1 开始；非整数取第一页，整数超出范围取最后一页。空列表的 `pages` 为 1。提供非空 `q` 时在本人全部可用文件中搜索，`folders.items` 为空，文件的 `folder_id` 可用于定位。后端会去掉查询词首尾空白，再取前 120 个字符。

这三个入口使用 GET。受保护接口的会话失效时返回 401，示例为 `{"error":{"code":"login_required","message":"请先登录。"}}`。目录编号格式错误返回 400（`invalid_folder_id`），目录不存在或不属于当前用户返回 404（`folder_not_found`）。其他方法到达视图时返回 405（`method_not_allowed`，`Allow: GET`）；缺少 CSRF 令牌的写请求可能先由站点中间件返回 403。

**前端示例**（在已部署应用的同源页面或浏览器控制台运行）

~~~javascript
async function loadDrive(folderId) {
  const url = new URL("/api/v1/drive/folders/", location.origin);
  if (folderId) url.searchParams.set("folder_id", folderId);
  const response = await fetch(url, {credentials: "same-origin"});
  const data = await response.json();
  if (response.status === 401) {
    location.assign("/account/login/?next=" + encodeURIComponent(location.pathname + location.search));
    return;
  }
  if (!response.ok) throw new Error(data.error.message);
  console.table(data.files.items);
  return data;
}
loadDrive();
~~~

文件下载、上传和分享沿用后续章节列出的路由和表单。

### 积分签到与容量兑换（v1）

每日按上海时间零点换日，签到得 10 分。每次花 50 分永久增加 100 MiB，累计上限为 1 GiB。按整包兑换最多 10 次，共 1000 MiB。剩余的 24 MiB 不足一包。积分只影响总容量，单文件大小限制仍由上传配置决定。

| 方法与路径 | URL 名称 | 接入说明 |
| --- | --- | --- |
| GET `/api/v1/points/` | `api:points` | 当前账号的余额、今日状态、兑换规则和可用于 POST 的 `csrf_token`。 |
| GET `/api/v1/points/history/?page=1` | `api:points_history` | 本人签到和兑换流水，按流水 ID 倒序，每页 25 条。返回 `items`、`page`、`pages`、`total`，每一项与下方 `entry` 格式相同。 |
| POST `/api/v1/points/check-in/` | `api:check_in` | 无需请求体。同一账号同一天只入账一次。签到流水的 `checkin_date` 为本地日期，`request_id` 为 null，`points` 为 10，`granted_bytes` 为 0。 |
| POST `/api/v1/points/redeem/` | `api:redeem` | 使用 `application/json` 提交 `{"request_id":"7aff9ef8-0486-4fc3-92c3-97b8d54430a1"}`。服务端确定积分成本和扩容量。 |

**余额概览示例**

~~~json
{
  "today":"2026-12-12","checked_in":true,"balance":50,"redeemed_bytes":0,
  "packs_left":10,"daily_points":10,"pack_cost":50,"pack_bytes":104857600,
  "limit_bytes":1073741824,"can_redeem":true,"csrf_token":"示例令牌"
}
~~~

**成功兑换示例**

~~~json
{
  "created":true,
  "entry":{
    "id":6,"points":-50,"balance_after":0,"granted_bytes":104857600,
    "request_id":"7aff9ef8-0486-4fc3-92c3-97b8d54430a1",
    "checkin_date":null,"created_at":"2026-12-12T04:00:00Z"
  }
}
~~~

**处理重复提交**。一次兑换意图生成一个 UUID，提交前保存，重复点击、超时重试和刷新恢复时复用它。用户明确发起下一笔兑换时才换 UUID。首次成功和重复请求都返回 200，首次 `created=true`，同日重复签到或同账号重放已成功的兑换返回 `created=false` 与原流水。即使余额已经用尽或已到上限，也能取回原结果。`balance_after` 是当时的余额，操作后重新查询积分概览与 `/api/v1/drive/space/` 获取最新值。

**同源调用示例**。先登录并从积分概览取得 CSRF 令牌。下方函数接收由调用方保存的兑换编号。

~~~javascript
async function redeemPack(requestId) {
  const summary = await fetch("/api/v1/points/");
  if (!summary.ok) throw new Error("请重新登录");
  const {csrf_token} = await summary.json();
  const response = await fetch("/api/v1/points/redeem/", {
    method: "POST",
    headers: {"Content-Type": "application/json", "X-CSRFToken": csrf_token},
    body: JSON.stringify({request_id: requestId})
  });
  if (response.status === 403) throw new Error("请刷新页面后重试");
  const data = await response.json();
  if (!response.ok) throw new Error(data.error.message);
  return data;
}
~~~

所有积分接口要求登录。未登录返回 401，写请求缺失 CSRF 令牌可能先收到 Django 的 403 页面。兑换请求格式错误返回 400（`invalid_request_id`）或 415（`invalid_content_type`）。余额不足和超过整包上限均返回 409，错误码分别为 `insufficient_points`、`limit_reached`。失败的兑换不扣分、不占用请求编号。

**页面和表单**。GET `/points/`（`points:index`）展示 `summary`、`space`、`page_obj` 和本页生成的 `request_id`。POST `/points/check-in/`（`points:check_in`）执行签到，POST `/points/redeem/`（`points:redeem`）提交隐藏字段 `request_id`。两者均使用 CSRF 表单令牌，处理后跳回积分中心。

### 文件检测、限制分享与下载确认

GET `/api/v1/drive/files/statuses/`（`api:scan_statuses`）接受 1 至 25 个重复的 `file` UUID 参数，按 UUID 返回 `state`、`label`、`available`、`reason`。只返回本人未回收的文件。列表按当前策略计算状态，下载和分享仍由后端独立校验。

GET `/api/v1/drive/files/{file_id}/safety/`（`api:file_safety`）读取本人正常文件或回收站文件的检测结果。未登录返回 401，文件已删除、无权访问或不存在返回 404。上传完成后可以查询此接口，在待检时显示状态并定时刷新。

~~~json
{
  "state": "private",
  "checked_at": "2026-12-12T09:00:00Z",
  "findings": {"phone": 2, "rule_8": 1},
  "name_findings": {},
  "requires_confirmation": true,
  "duplicate": false
}
~~~

`findings` 和 `name_findings` 分别统计正文和名称的命中次数。只返回类别、规则编号和数量。`duplicate` 仅比较本人可用文件的 SHA-256。`checked_at` 可为 null。

新增的命中键如下，未命中时省略。客户端应保留对其他规则编号和类别的兼容。有效状态以 `state` 为准。

| 键 | 含义 |
| --- | --- |
| `passport` | 疑似中国普通护照号码，匹配 G 或 E 加 8 位数字、E 加一位英文字母（排除 I/O）再加 7 位数字 |
| `address` | 疑似中文住址，要求地址标签或行政区划线索、道路或小区等名称及门牌或楼栋数字 |
| `landline` | 带区号且有分隔符或区号括号的固定电话 |
| `lexicon_cheating`、`lexicon_fraud`、`lexicon_weapons`、`lexicon_adult` | [内置词表](../content_safety/lexicon/README.md)分类命中，默认限制为指定账号分享 |

这些模式只识别文本特征，不核验证件真伪、地址归属或号码持有人。OCR 和原生文本都可能产生匹配，计数表示命中次数，不代表人数。

| state | 前端处理 |
| --- | --- |
| `pending` | 等待检测或规则变更后等待复检。 |
| `failed` | 检测暂未完成，后台会重试。 |
| `block` | 已隔离，联系管理员复核。以上三种状态均限制下载、预览和分享。 |
| `clean` | 按正常权限访问。 |
| `warn` | 下载前须确认。EXE 即使通过病毒扫描仍需确认。 |
| `private` | 创建分享时必须填写 `recipient`，下载前须确认。 |

**上传**。EXE 需在用户确认来源后提交 `confirm_executable=on`，缺少确认返回 400。受限文件上传成功后仍占用空间。通过检测前可删除。已隔离文件的恢复也受限制。

**下载**。文件所有者先 GET 原下载地址，访客仍用 POST。需要确认时返回 200 HTML 确认表单，附件则带 `Content-Disposition: attachment`。用户确认后，将表单的 `confirmation` 和 CSRF 字段 POST 到原地址。确认凭证有效期为 5 分钟，绑定当前会话、文件、分享、版本及检测结果。无效或过期时重新显示确认表单。确认页不计入下载次数。每次读取分享都复核当前策略，隔离后旧链接失效。

**运维**。`/ops/content_safety/rule/` 管理关键词、例外短语、扩展名和 SHA-256 禁用列表。可在关键词表单中每行添加一条，最多 500 条。例外短语只覆盖其范围内的关键词。规则变更会触发复检。`/ops/content_safety/scan/` 按状态查看最近一次检测、命中和重试信息，有修改权限的运维人员可选择文件重新检测。重新检测通过后解除隔离。

### 页面与表单的通用请求与响应

| 项目 | 约定 |
| --- | --- |
| 路径 | 使用表中带尾部斜线的地址。`{folder_id}`、`{file_id}`、`{share_id}` 为后端生成的带连字符 UUID，分别用于目录、文件、分享。`{share_id}` 和分享令牌用途不同。 |
| 身份 | Django Session Cookie `sessionid`。页面和表单请求使用同一站点的浏览器会话。生产 Cookie 为 Secure，按 HTTPS 接入。 |
| CSRF | 每个 POST 携带 `csrfmiddlewaretoken`，或用 `X-CSRFToken` 请求头提交同一令牌。Django 模板使用 `{% csrf_token %}`，JavaScript 可读取当前表单内的隐藏字段。`csrftoken` Cookie 为 HttpOnly。登录会轮换令牌，登录后从新页面取值。 |
| 编码 | 普通表单使用 `application/x-www-form-urlencoded`，文件上传使用 `multipart/form-data`。浏览器使用 `FormData` 上传时，由浏览器生成包含 boundary 的 Content-Type。下表的 POST 字段不再重复列公共 CSRF 字段。 |
| 响应 | 页面通常为 `200 text/html`。部分写操作用 `302 Location` 跳转，Django messages 在目标页面显示反馈。某些表单失败也返回 `200` 或 `302`，按各路由的响应处理。 |
| 错误 | 登录要求通常为 `302` 跳登录页并携带 `next`；CSRF 或访问规则拒绝可为 `403`；资源不存在、归属不符或链接失效可为 `404`；明确限制方法的视图对其他方法返回 `405`；限流返回 `429`。生产反代可在超出请求体上限时直接返回 `413`。 |
| 文件 | 附件响应是 `200` 文件流，`Content-Type` 取识别后的格式，`Content-Disposition` 指定附件名。所有者下载使用链接，分享下载使用 POST 表单。 |
| 浏览器策略 | 页面资源和表单目标使用同源地址，脚本放入静态文件。分享页面以及文件附件使用禁止保存响应的缓存策略。 |

HTTP 表中列的是业务用法。Django 通用页面可额外处理 HEAD/OPTIONS 等框架方法。

## 2. 首页与账号

登录成功后默认跳 `/`，再进入 `/drive/`。受保护页面跳转登录时，将服务器生成的 `next` 继续带入登录表单，Django 校验跳转地址。

| 方法和路径 | URL 名称 | 权限及输入 | 响应 |
| --- | --- | --- | --- |
| GET `/` | `home` | 任意 | `302 → /drive/` |
| GET、POST `/account/register/` | `accounts:register` | `DRIVE_PUBLIC_REGISTRATION=1` 时向访客开放。关闭返回 `404`，已登录且开启时跳回网盘。每 IP 每 10 分钟最多提交 10 次，超出返回 `429`。POST `username`、`password1`、`password2`，可选 `email`。基础用户名最长 141 字符，可重名。系统附加全站唯一的 `#` 和 4 位随机数字，碰撞多次后扩为 6 或 8 位。注册和改密均要求至少 10 位，仅允许英文大写字母、小写字母、数字、特殊符号（`@_-!/`），每类至少一位，并保留 Django 的相似度和常见密码检查。 | GET `200` 表单。注册成功 `302 → /account/login/`，提示用于登录和接收分享的完整用户名。校验失败 `200` 表单错误。 |
| GET、POST `/account/login/` | `accounts:login` | 任意。POST `username`（邮箱或完整用户名）、`password`，可选 `next`；GET 也可携带 `next`。旧 `/login/` 行为相同。 | GET `200` 表单。成功 `302` 到安全的 `next` 或 `/`；失败 `200` 表单错误；应用限流 `429`，含 `Retry-After: 900`。 |
| POST `/account/logout/` | `accounts:logout` | 当前会话，可选 `next`。 | 清理会话，通常 `302 → /account/login/`。有效的 `next` 可指定同站跳转。 |
| GET、POST `/account/profile/` | `accounts:profile` | 已登录。POST `first_name`、`last_name`、`email`，均可为空，姓名各最长 150 字符。 | GET `200` 本人表单。保存成功 `302` 回资料页，错误 `200` 表单。 |
| GET、POST `/account/password/` | `accounts:password` | 已登录。POST `old_password`、`new_password1`、`new_password2`。 | GET `200` 表单。成功 `302 → /account/profile/`，当前登录保持有效；错误 `200` 表单。 |

普通登录时去掉标识符首尾空白，优先按原规则匹配已有用户名；只有未匹配用户名时才按有效邮箱查询，不区分大小写。历史重复邮箱不能用于登录，可先用完整用户名登录再修改资料。注册或修改资料时表单会检查新填写的邮箱是否已被使用，邮箱仍为可选且不做所有权验证。匹配到同一账号的邮箱和用户名共用账号限流；独立管理员入口仍用用户名。

## 3. 个人网盘与回收站

本组入口要求登录，并按当前用户读取或修改自己的文件和目录。文件夹列表和文件列表分别分页，每页 25 条。GET 查询 `q` 会去掉首尾空白并截取前 120 个字符，在本人所有可用文件中按文件名搜索。搜索时不展示子文件夹列表。

| 方法和路径 | URL 名称 | 参数 | 响应 |
| --- | --- | --- | --- |
| GET `/drive/` | `drive:index` | 可选 query `q`、`page`（文件）、`directories`（文件夹）、`sort`（排序）。 | `200` 根目录、列表或搜索结果。首次进入可初始化根目录。 |
| GET `/drive/folder/{folder_id}/` | `drive:folder` | 同上。 | `200` 指定目录或搜索结果。 |
| POST `/drive/folder/{folder_id}/create/` | `drive:create_folder` | `name`，最长 255 个 UTF-16 单元，与同目录文件或子文件夹重名时失败。 | 成功 `302` 回父目录。校验错误 `400` 表单。 |
| POST `/drive/folder/{folder_id}/delete/` | `drive:delete_folder` | 空正文表单。操作对象为非根空目录。 | 成功 `302` 到父目录。目录非空或为根目录时 `302` 回原目录，附错误提示。 |
| POST `/drive/folder/{folder_id}/upload/` | `drive:upload` | multipart 重复字段 `file`，一次 1 至 30 个文件。EXE 需 `confirm_executable=on`。每账号每 10 分钟最多提交 30 次，超出返回 `429`。 | 成功 `302` 回该目录。单文件校验错误返回 `400`。批量按顺序逐个校验并保存，`302` 回目录显示成功数和失败原因。请求超过总大小限制时整批拒绝并跳回目录，反代可能先返回 `413`。 |
| GET `/drive/file/{file_id}/` | `drive:detail` | 本人正常文件。 | `200` 详情页。UTF-8 文本最多显示 262,144 个字符，按纯文本转义。待检、检测失败或阻断时不返回预览内容。跨账号或回收站文件 `404`。 |
| GET `/drive/file/{file_id}/image/` | `drive:image` | 本人可访问的 JPEG 或 PNG。 | `200 image/png`，长边最多 1400 像素，重新编码。无权访问、检测未通过或类型不符返回 `404`。 |
| GET、POST `/drive/file/{file_id}/download/` | `drive:download` | 可用文件。 | `200` 附件流或确认页。文件不可访问或内容缺失时 `404`。 |
| GET、POST `/drive/file/{file_id}/rename/` | `drive:rename` | POST `name`，最长 255 个 UTF-16 单元，扩展名须与原格式匹配。 | GET `200` 表单。成功 `302` 到所在目录，错误 `200` 表单。 |
| GET、POST `/drive/file/{file_id}/move/` | `drive:move` | GET 可选 `target`（目录 UUID，默认文件所在目录）与 `page`（子目录页码）。POST 的 `folder` 仍为目标目录 UUID。 | GET 返回当前目录路径及每页 25 个子目录，目标无效或无权查看时返回 404。成功 `302` 到目标目录，错误 `200` 表单。 |
| POST `/drive/file/{file_id}/trash/` | `drive:send_to_trash` | 空正文表单。对象为可用文件。 | `302` 回原目录。文件移入回收站并继续占用空间，已有分享失效。 |
| POST `/drive/batch/` | `drive:batch` | 重复字段 `file`（1 至 25 个本人文件 UUID），`action=move` 或 `trash`。 | 跳转到目标选择页或整批移入回收站。 |
| GET、POST `/drive/batch/move/` | `drive:batch_move` | 查询参数 `file` 保留所选 UUID，可选 `target` 和 `page`。POST 提交 `folder`。 | 目标目录重名时整批回滚并显示原因。 |
| GET `/drive/trash/` | `drive:trash` | 可选 query `page`。 | `200` 本人回收站，按移入时间倒序，每页 25 条。 |
| POST `/drive/file/{file_id}/restore/` | `drive:restore` | 空正文表单。对象为回收站文件。 | `302` 到原目录，原目录已删除时到根目录。重名或文件暂不可用时 `302` 回回收站并提示。恢复后旧分享仍失效。 |
| GET `/drive/file/{file_id}/purge/confirm/` | `drive:confirm_purge` | 本人回收站文件。 | `200` 确认页。取消返回回收站，确认后 POST 到下一行的地址。 |
| POST `/drive/file/{file_id}/purge/` | `drive:purge` | 空正文表单。对象为回收站文件。 | `302 → /drive/trash/`。文件进入清理流程，物理删除完成后返还配额。 |
| POST `/drive/file/{file_id}/delete/` | `drive:delete` | 空正文表单。对象为可用文件。 | `302` 回原目录，直接进入永久清理流程。常规可撤回操作使用 `trash` 路由。 |

上传弹窗使用相同表单并指定 `Accept: application/json`，返回 `folder` 跳转地址和按选择顺序排列的 `results`。每项含 `name`、`ok`，成功时附 `status`，失败时附 `reason`。原有 HTML 表单响应保持不变。

上传默认每批 50 MiB、个人配额 1 GiB。后端按扩展名（不区分大小写）和内容校验，支持以下格式：

- 图片与视频：`.jpg`、`.jpeg`、`.png`、`.mp4`；图片最多 2,000 万像素。
- 文档与归档：`.pdf`、`.docx`、`.xlsx`、`.pptx`、`.zip`、`.exe`；上传 EXE 须确认来源。PPTX 使用与 Word、Excel 一致的后台安全扫描流程，不提供幻灯片预览。
- UTF-8 文本：`.txt`、`.md`、`.csv`、`.log`。
- UTF-8 源码与配置：`.py`、`.c`、`.h`、`.cc`、`.cpp`、`.cxx`、`.hh`、`.hpp`、`.hxx`、`.cs`、`.java`、`.js`、`.jsx`、`.ts`、`.tsx`、`.go`、`.rs`、`.sql`、`.html`、`.css`、`.xml`、`.json`、`.yaml`、`.yml`、`.toml`、`.ini`。按 `text/plain` 存储类型及预览，不执行、不渲染为网页。

新建目录、上传、重命名、移动和恢复均在网盘锁内检查目标目录内的文件和子目录重名。用于上传的物理存储键由服务器管理，前端只使用文件 UUID。开发和生产配置入口见[部署手册](deployment.md)。

上传、文件改名和新建文件夹按本机 Windows 11（NTFS、默认不区分大小写）实测的普通名称规则处理。名称最长 255 个 UTF-16 单元（含扩展名），保留原字符，不做 Unicode 归一化。中文全角冒号、组合字符、表情和零宽连接符均可使用；拒绝 Windows 禁用的半角字符 `\ / : * ? " < > |`、U+0000 至 U+001F、末尾半角空格或英文句点，以及单独的 `NUL`。本机可正常创建的 `NUL.txt`、`COM1.txt` 等不再被历史设备名名单拦截；这些名称在旧版 Windows 上下载时可能需要另存为其他名称。不涵盖扩展路径或目录大小写敏感模式。敏感词、扩展名白名单、容量和文件内容安全审核照旧。

`page` 和 `directories` 使用 Django `Paginator.get_page()`。无法解析的页码取第一页，越界页码取最后一页。

## 4. 共享管理与访客访问

### 所有者入口

要求登录，权限由文件归属确定。分享列表和访问记录按 `page` 分页，每页 25 条，页码回退与网盘列表相同。

| 方法和路径 | URL 名称 | 参数 | 响应 |
| --- | --- | --- | --- |
| GET `/share/` | `sharing:history` | 可选 query `page`。 | `200` 本人分享列表，包括规则、接收账号、次数、状态与 `last_download`（最近成功放行时间，无记录时为空）。 |
| GET `/share/activity/` | `sharing:activity` | 可选 query `page`。 | `200` 本人发出的所有分享的访问记录，按时间倒序，每页 25 条，含文件、访问者、操作、结果、来源 IP，可查看单条分享详情。 |
| GET、POST `/share/create/{file_id}/` | `sharing:create` | GET 表单。POST 使用下表字段。 | GET 及校验失败 `200` 创建表单；成功 `200` 生成结果页，重复请求 `302 → /share/`。完整地址在该页一次性提供，现有界面由 `#share-address` 展示。 |
| GET `/share/history/{share_id}/` | `sharing:access_log` | 可选 query `page`。 | `200` 本人分享的访问记录。若创建时要求签收，同页展示交付单。非所有者返回 `404`。 |
| POST `/share/revoke/{share_id}/` | `sharing:revoke` | 空正文表单。 | `302 → /share/`。可传 `return_to=delivery` 返回交付单。重复撤销保留首次撤销时间。 |

| 创建字段 | 必填 | 值与规则 |
| --- | --- | --- |
| `request_id` | 否 | UUID，页面由隐藏字段生成。自建前端建议用 `crypto.randomUUID()`，同一次提交重试时保持不变。 |
| `permission` | 是 | `view` 仅预览，`download` 允许下载。表单初始为 `download`。 |
| `expires_hours` | 是 | 1～720 的整数，单位小时。表单初始为 24。 |
| `password` | 否 | 留空免提取密码，填写时 6～128 字符。 |
| `max_downloads` | 否 | 1～1,000,000 的整数，留空不限次。仅查看链接留空。 |
| `recipient` | 否 | 最长 150 字符，填写其他可用账号的用户名。留空为持链接访问。 |
| `require_receipt` | 否 | 勾选提交 `on`，同时要求 `permission=download` 和其他有效账号 `recipient`。省略时沿用普通分享。 |

**重复提交**　服务端在文件行锁内按 `(file_id, request_id)` 查重，数据库唯一约束保证同一文件、同一编号只建一条分享。新旧入口共享编号。重试通过表单校验后跳回分享记录，既不重发原始令牌，也不修改接收人、有效期或签收要求。修改规则后主动创建另一条链接要换编号。未传编号的新版客户端仍可使用，每次有效提交都会新建。若第一次响应丢失，可撤销该条记录后重新创建。

JPEG、PNG 和 UTF-8 文本支持预览。PDF 可创建下载分享。创建成功时应从响应页取得 `address`，历史页提供规则和记录。

### 访客入口

| 方法和路径 | URL 名称 | 参数与授权 | 响应 |
| --- | --- | --- | --- |
| GET `/share/open/#<token>` | `sharing:enter` | 浏览器路径为 `/share/open/`，`#` 后是令牌片段。 | `200` 入口 HTML，脚本读取片段。 |
| POST `/share/open/` | `sharing:enter` | 表单 `token`，长度 43，另带 CSRF，沿用同一会话。 | 成功 `302 → /share/access/{share_id}/` 并保存本次链接凭证。无效或失效 `404`。若已登录且账号与指定接收者不符，`403`。 |
| GET `/share/access/{share_id}/` | `sharing:detail` | 会话中已有该链接凭证。指定账号链接要求对应账号登录。 | `200` 共享详情或提取密码表单。指定账号访客未登录时 `302` 到登录页，登录后回详情；账号不匹配 `403`；凭证过期、缺少或链接失效 `404`。 |
| POST `/share/access/{share_id}/unlock/` | `sharing:unlock` | `password`，最多 128 字符，会话和账号要求同详情。 | 验证成功或已解锁时 `302` 回详情；表单或密码错误 `403` 带表单；应用限流 `429`，含 `Retry-After: 900`。 |
| GET `/share/access/{share_id}/preview/` | `sharing:preview` | 已获访问授权，且类型支持预览。 | `200 text/html` 文本预览（最多 16,384 字符），或 `200 image/png` 重编码后的图片（最长边最多 1,400 像素）。未解锁或类型不支持时 `403`。 |
| POST `/share/access/{share_id}/download/` | `sharing:download` | 首次空正文表单，二次确认携带 `confirmation`，已获访问授权，须允许下载且仍有额度。 | `200` 附件流或确认页。仅查看、未解锁或次数用完时 `403`，失效或文件缺失时 `404`。 |
| POST `/share/access/{share_id}/receive/` | `sharing:receive` | 使用当前会话和 CSRF 表单，在指定账号下载原件后提交，无额外字段。 | 首次或重复成功均 `302` 回详情。未放行原件时 `409` 返回含提示的详情。缺少凭证、链接失效或普通分享返回 `404`，错误账号或未解锁返回 `403`。有凭证但未登录时跳转登录页。 |

### 可签收的交付单

发送者创建链接后自行转发，交付单入口复用 `sharing:access_log`。展示交付文件名 `delivery.sent_name`、SHA-256 `delivery.sha256`、接收账号 `share.recipient`、当前风险 `risk.label`、分享规则和分页日志。文件改名后仍显示交付原名。时间均由服务端记录。

| 时间字段 | 含义 |
| --- | --- |
| `share.created_at` | 已生成链接，需自行转发。 |
| `share.first_open` | 已访问，取首次成功打开链接的时间，不含拒绝事件。该时间不表示接收人已完成身份验证。 |
| `delivery.released_at` | 首次放行原件。预览和风险提示页不会触发。 |
| `delivery.received_at` | 接收人点击“确认收到”的时间。签收后隐藏按钮，重复提交保持首次记录。 |
| `share.revoked_at` | 撤销后保留历史，停止后续访问及签收。 |

下载返回附件，浏览器可能保留原详情页。接收人下载后可在该页直接确认。前端不得在下载请求完成时自动签收。最后一次下载用完后仍能签收，无需再次下载。若链接仍有效而浏览器会话已失效，重新打开原链接并完成身份及密码校验。签收只确认收件，不表示已阅读。

后端在查看、解锁、预览和下载时重新核对账号与链接状态。链接凭证在会话内的期限是链接剩余时长与 30 分钟中的较短者，超时可重新打开原始链接。预览不消耗下载次数。服务器确认原件可打开后在事务内记一次下载，再开始发送数据，前端应把下载按钮作为用户主动操作。

重做入口页时，可复用 [share.js](../static/share.js)。保留 `form#share-entry`、隐藏字段 `token`、CSRF 字段和 `#share-status`。自写脚本时按现有顺序读取 URL 片段、清理地址栏中的片段，再将令牌提交到固定 POST 入口。浏览器的 HTTP GET 不携带片段。

## 5. 审计与运维后台

### 面向应用页面的审计

| 方法和路径 | URL 名称 | 权限及输入 | 响应 |
| --- | --- | --- | --- |
| GET `/audit/me/` | `audit:mine` | 已登录，可选 `page`。 | `200` 当前账号的操作日志。 |
| GET `/audit/` | `audit:history` | `audit.view_auditlog` 权限，可选 `page`。 | `200` 全局日志；已登录但无该权限时 `403`。 |

审计列表每页 30 条，按时间倒序。无效或越界页码返回 `404`，Django 也接受 `page=last`。系统审计和个人记录共用模板。

<a id="ops"></a>

### Django Admin 入口

`/ops/` 使用项目注册的 Django Admin，面向活跃工作人员。账号管理需要超级用户，审计模型需要查看权限，编辑表单以 Django Admin 当前生成的字段和控件为准。普通登录模板和旧版 `/login/` 均显示“用户登录”和“管理员登录”两个入口。重写前端时链接到 `{% url 'operations:login' %}`，服务端用 `AdminAuthenticationForm` 校验启用状态与工作人员身份。后台登录成功、拒绝及首次限流记录的 `object_type` 为 `operations`。

后台入口只对已启用且具有 `is_staff` 的用户开放。超级用户可分配工作人员及模型权限。普通工作人员仅能看到有权查看的模块。对分享和跑酷模型，授予相应的修改权限只开放下表中的专项操作，后台表单无法任意改写记录。

| 方法和路径 | 用途与响应 |
| --- | --- |
| GET `/ops/`、`/ops/auth/`、`/ops/audit/` | 后台首页与模块页。未登录跳转到 `/ops/login/?next=…`。已登录的普通账号跟随跳转后返回 `403`。 |
| GET、POST `/ops/login/` | GET 展示管理员登录。POST 提交 `username`、`password`、CSRF 和可选 `next`。成功 `302` 回站内运维页，默认 `/ops/`。无效账号或非工作人员返回 `200` 和表单错误，限流返回 `429`。与普通登录共用账号及 IP 计数。已登录的工作人员访问此入口直接返回后台。 |
| GET `/ops/drive/drivespace/` | `drive.view_drivespace` 查看每个账号的已用和总容量。 |
| GET `/ops/points/pointsaccount/`、`/ops/points/entry/` | 分别需要 `points.view_pointsaccount`、`points.view_entry`。查询积分余额、已兑换容量和逐笔流水。 |
| GET `/ops/sharing/delivery/` | `sharing.view_delivery` 核对交付名称、摘要、接收人、放行与签收时间。 |
| GET、POST `/ops/sharing/sharelink/` | `sharing.view_sharelink` 查看规则与计数。`sharing.change_sharelink` 可执行 `revoke`，撤销立即影响后续访问，保留原签收记录。 |
| GET、POST `/ops/game/runner/` | `game.view_runner` 查询玩家成绩、金币和库存。`game.change_runner` 可执行 `reset_alias`，恢复玩家编号，保留当前进度、最高分和资产。 |
| GET、POST `/ops/content_safety/rule/`、`/ops/content_safety/scan/` | 按权限维护规则或批量 `rescan`。复检重新排队，待检期间文件不能下载或分享。 |
| POST `/ops/logout/` | 复用项目退出，通常 `302` 到项目登录。 |
| GET、POST `/ops/password_change/` | 工作人员修改自己的密码，表单 `old_password`、`new_password1`、`new_password2`。成功跳转到下行。 |
| GET `/ops/password_change/done/` | 改密完成页。 |
| GET `/ops/auth/user/` | 超级用户查看账号列表，Django Admin 提供查询、过滤和分页。 |
| GET、POST `/ops/auth/user/add/` | 超级用户创建账号，表单包括 `username`、可用密码选项与密码确认。 |
| GET、POST `/ops/auth/user/{id}/change/` | 超级用户查看与编辑账号资料、状态和权限。 |
| GET、POST `/ops/auth/user/{id}/password/` | 超级用户设置账号密码，使用该页面生成的密码表单。 |
| GET `/ops/auth/user/{id}/history/` | 超级用户查看 Django Admin 的对象变更历史。 |
| GET `/ops/audit/auditlog/` | 有审计查看权限的工作人员查看审计列表，可按操作和结果过滤。 |
| GET `/ops/audit/auditlog/{id}/change/`、`/ops/audit/auditlog/{id}/history/` | 查看审计对象和后台历史，变更页为只读。 |

Admin 路由的 `{id}` 为对象主键。框架还注册以下辅助路径。

- 分享撤销和昵称重置使用后台列表页表单。勾选同一页的记录，提交 `action`、一个或多个 `_selected_action` 及 CSRF 字段，返回确认页。确认页再次 POST 所选编号、操作名和 `confirm=yes`。每次请求均检查权限。操作记录写入 `audit.AuditLog`。普通用户的撤销接口仍只允许本人撤销自己的分享。
- `/ops/auth/user/{id}/` 与 `/ops/audit/auditlog/{id}/` 是对应 `change/` 的重定向入口。
- `/ops/auth/user/{id}/delete/`、`/ops/audit/auditlog/add/`、`/ops/audit/auditlog/{id}/delete/` 由模型权限拒绝。审计变更页的 POST 同样被拒绝。
- `/ops/jsi18n/` 提供后台用的 i18n JavaScript。`/ops/autocomplete/` 是 Django Admin 的辅助组件入口，取决于模型字段配置。`/ops/r/{content_type_id}/{object_id}/` 是框架对象跳转入口。
- `/ops/` 下还有 Django Admin 的兜底路由，用于处理未知路径。静态资源位于 `/static/`，应用和 Admin 的脚本、样式从该前缀加载。

## 6. 模板可用的数据

下面是现有页面收到的 Django 上下文。它们是服务端对象和表单数据，供模板渲染。

| 模板 | 主要变量 |
| --- | --- |
| `base.html` | `request`、`user`、`perms`、`messages`。用 `user.is_authenticated` 判断登录导航，`messages` 显示跳转反馈。 |
| `accounts/form.html` | `form`、`title`、`action`；登录有 `next`，限流有 `notice`，管理员入口设置 `operator_login`，特定页面设置 `login_page`、`registration` 或 `profile`。 |
| `drive/browse.html` | `space`、`folder`、`trail`（根到当前目录的面包屑）、`page_obj`（文件）、`folder_page`（子目录）、`query`。 |
| `drive/form.html` | `title`、`form`、`action`、`back`（返回目录 UUID）；上传错误页带 `upload`。 |
| `drive/detail.html`、`drive/purge.html` | 两页都有 `file`。详情页还提供 `risk`，可预览时提供 `image` 或 `text`、`truncated`。 |
| `drive/trash.html` | `page_obj` 为回收站文件列表。 |
| `sharing/create.html`、`sharing/created.html` | 创建表单为 `file`、`form`；成功页为 `share`、`address`。 |
| `sharing/history.html`、`sharing/access_log.html` | 分享列表为 `page_obj`、`now`；访问记录为 `share`、`page_obj`、`delivery`、`risk`、`now`。 |
| `sharing/detail.html` | `share`、`granted`、`form`、`can_preview`、`can_download`、`downloads_available`、`delivery`、`risk`。`granted` 成立后再展示文件信息和可用操作。 |
| `sharing/text_preview.html`、`sharing/unavailable.html` | 文本预览为 `name`、`text`、`truncated`；共享错误页为 `reason`。 |
| `audit/history.html` | `heading`、`object_list`、`page_obj`、`paginator`、`is_paginated`。 |

| 对象 | 前端常用展示字段 |
| --- | --- |
| `DriveSpace` | `root_folder_id`、`used_bytes`、`quota_bytes`，容量单位为字节。 |
| `Folder` | `pk`、`name`、`parent_id`、`created_at`。 |
| `StoredFile` | `pk`、`display_name`、`detected_type`、`size_bytes`、`created_at`、`updated_at`、`folder_id`、`status`。回收站还可读 `trashed_from`、`trashed_at`。 |
| `ShareLink` | `pk`、`file`、可空的 `recipient`、`permission`、`created_at`、`expires_at`、`revoked_at`、`max_downloads`、`download_count`、`file_is_shareable`。 |
| `ShareAccessLog` | 可空的 `user`、`action`、`result`、`ip`、`created_at`。 |
| `AuditLog` | 可空的 `actor`、`event`、`result`、`object_type`、`object_id`、`ip`、`created_at`。 |

时间可在模板中用 `date` 过滤器格式化，默认时区为 Asia/Shanghai。`Page` 对象可循环读取项目，也可使用 `number`、`paginator.num_pages`、`has_next` 和 `has_previous` 等分页信息。用 `{% querystring page=page_obj.next_page_number %}` 可保留查找条件。

<a id="legacy"></a>

## 从 develop 迁移旧前端

[旧路由适配器](../config/legacy.py)复用模块化视图与会话。下表中的 `{id}` 是文件 UUID，撤销行使用分享 UUID。POST 使用同源表单、会话 Cookie 和 CSRF 令牌。除上传使用 multipart 外，表单可用 `application/x-www-form-urlencoded`。页面接口返回 HTML 或跳转。新前端优先使用上文列出的带命名空间的 URL。

| 旧入口 | 主入口 | 转接行为 |
| --- | --- | --- |
| GET `/` | `/drive/` | `302` 进入个人根目录 |
| GET、POST `/login/`、`/register/`，POST `/logout/` | `/account/login/`、`/account/register/`、`/account/logout/` | 使用账号模块的表单和注册开关，共享限流计数 |
| POST `/files/upload/` | `/drive/folder/{folder_id}/upload/` | 自动选本人根目录。提交 `file`，成功后跳转目录 |
| GET `/files/{id}/`、`/files/{id}/image/` | `/drive/file/{id}/`、`/drive/file/{id}/image/` | 详情页和 PNG 预览，均检查所有权与检测结果 |
| GET、POST `/files/{id}/download/` | `/drive/file/{id}/download/` | 原件或风险确认页，需确认时按页面提示提交 |
| POST `/files/{id}/rename/`、`trash/`、`restore/` | `/drive/file/{id}/` 下的同名操作 | 重命名提交 `name`，后两项为空表单。恢复不会重启旧分享 |
| GET `/trash/`，GET、POST `/files/{id}/purge/` | `/drive/trash/`、`/drive/file/{id}/purge/confirm/`、`/drive/file/{id}/purge/` | GET 显示列表或确认页，POST 才永久删除 |
| POST `/files/{id}/share/` | `/share/create/{file_id}/` | 见下方字段示例。首次成功 `201`，无效表单 `400`，重复提交 `302 → /share/` |
| GET `/shares/`，POST `/shares/{share_id}/revoke/` | `/share/`、`/share/revoke/{share_id}/` | 列表提供最近放行时间。撤销保留访问与签收记录 |
| GET `/events/`、`/ops/` | `/audit/me/`、`/ops/` | 本人操作与其他人对本人分享的访问分开展示，后者从“全部分享动态”进入。运维后台沿用权限检查 |
| GET `/s/{token}/` 及其 `image/`、`download/` 子路径 | `/share/open/` | 返回过渡页，脚本清除路径中的令牌并通过 CSRF 表单交换会话。访客再选择预览或下载，GET 不扣次数 |

**同一次定向分享的两种写法**　以下是表单字段示例，实际请求还需 CSRF。每次选择一套字段，混用会触发表单错误。

~~~text
POST /files/{id}/share/
request_id=7aff9ef8-0486-4fc3-92c3-97b8d54430a1&audience=account&username=assistant&hours=24

POST /share/create/{id}/
request_id=7aff9ef8-0486-4fc3-92c3-97b8d54430a1&recipient=assistant&permission=download&expires_hours=24
~~~

旧版必填 `request_id`、`hours`（1、24、168）和 `audience`。`account` 需要其他有效账号 `username`，`public` 对应留空接收人。旧版固定允许下载。提取密码、限次、仅预览和签收使用新版表单。两种入口都执行内容策略，敏感文件不能通过旧表单公开分享。

新链接统一为 `/share/open/#<token>`。旧路径要求浏览器启用 JavaScript，令牌必须匹配当前 MySQL 中的有效分享。原 SQLite 数据和令牌不会随代码合并导入，参见[升级说明](技术文档.md)。

## 7. 最小前端示例

在 `drive/browse.html` 中，用当前目录对象生成上传表单。

~~~html
<form method="post" enctype="multipart/form-data" action="{% url 'drive:upload' folder.pk %}">
  {% csrf_token %}
  <label for="file">选择文件</label>
  <input id="file" type="file" name="file" accept="{{ upload_extensions|join:',' }}" multiple required>
  <label><input type="checkbox" name="confirm_executable"> 上传 EXE 时确认来源可信</label>
  <button type="submit">上传</button>
</form>
~~~

在 `sharing/detail.html` 中，用 POST 表单触发原件下载。

~~~html
{% if granted and can_download and downloads_available %}
<form method="post" action="{% url 'sharing:download' share.pk %}">
  {% csrf_token %}
  <button type="submit">下载原件</button>
</form>
{% endif %}
~~~

需要拦截普通表单提交时，在同源静态脚本中使用 `fetch(form.action, {method: "POST", credentials: "same-origin", body: new FormData(form)})`。隐藏 CSRF 字段会随表单提交。`fetch` 默认跟随重定向，最终状态和 URL 可从 `response.status`、`response.url` 获取，表单错误和消息仍呈现在 HTML 中。大文件的下载和分享创建宜优先沿用浏览器表单流程，避免前端把整份附件读入内存或重复提交。

路由实现见 [总路由](../config/urls.py)、[账号](../accounts/urls.py)、[网盘](../drive/urls.py)、[共享](../sharing/urls.py)、[审计](../audit/urls.py)和[运维配置](../config/operations.py)。
