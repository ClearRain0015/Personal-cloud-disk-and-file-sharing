# 从 Python 读懂 Django · 网盘项目随堂手册

适合已经会写函数、类和循环，第一次阅读 Django 项目的人。示例取自 `develop-modular` 的 `716a1f1`，使用 Django 5.2。建议把编辑器分成两栏，左边放这份文档，右边打开对应的 `.py`。系统整体设计见[架构导读](architecture/README.md)。

**今天的目标**　能解释这一小段代码由谁调用、为什么有两个 `@`、变量来自哪里、数据库在哪里改变、浏览器最后看到什么。

```python
@login_required
@require_POST
def check_in(request):
    entry, created = services.check_in(request)
    messages.success(request, f"签到成功，获得 {entry.points} 积分。" if created else "今天已签到。")
    return redirect("points:index")
```

原文见 [points/views.py](../points/views.py#L30)。先猜一遍，读到[第 9 节](#trace)再回来看。

| 时间 | 阅读路线 |
| --- | --- |
| 课前 5 分钟 | [速查](#quick) → [装饰器顺序](#decorator) → [完整签到](#trace) |
| 有 20 分钟 | 加读 [URL 和视图](#url)、[表单](#forms)、[模型](#models)、[ORM](#orm)、[事务](#tx) |
| 想自己动手 | [模板](#templates) → [类视图](#cbv) → [中间件、命令与测试](#test) → [练习与答案](#quiz) |

标为“可直接运行”的例子只依赖 Python 标准库。其他片段用于对照源码，省略了部分导入或上下文。框内的 `...` 表示省去与当前知识点无关的代码。

<a id="quick"></a>

## 0　上课时先翻这一页

| 看到的写法 | 先把它读成一句话 | 属于哪一层 |
| --- | --- | --- |
| `from . import services` | 从当前包导入 services 模块 | Python |
| `from drive import services as drive` | 在本文件中用 drive 指代 drive.services | Python |
| `@login_required` | 把下面的函数交给登录检查器包装 | `@` 是 Python，包装器来自 Django |
| `@endpoint("POST")` | 用 POST 配置制造一个装饰器，再包装函数 | 项目自己写的 Python |
| `request.user` | 当前请求对应的用户或匿名用户 | Django 认证中间件 |
| `request.POST.get("name")` | 从表单字段取一个值，缺失默认 None | Django QueryDict |
| `entry, created = ...` | 把返回的两个值分别放到变量里 | Python 解包 |
| `_, created = ...` | 第一个值也接住，只是后面不用 | Python 命名习惯 |
| `*, confirmed=False` | 这个参数只能按名称传 | Python 函数签名 |
| `**form.cleaned_data` | 将验证后的字典展开成关键字实参 | Python 调用语法 |
| `objects.filter(owner=user)` | 先描述“只选这个人的记录” | Django ORM |
| `owner_id / pk` | 只取外键值 / 当前模型主键 | Django 模型 |
| `file__owner / status__in` | 沿关联查字段 / 判断值是否属于集合 | Django 查询约定 |
| `self / super()` | 当前实例 / 从继承顺序的下一站查方法 | Python |
| `class Meta:` | 在类里再定义一个配置类 | Python 语法，Django 解释含义 |
| `with transaction.atomic():` | 把这段数据库操作当成一次成败 | Python 上下文管理器与 Django 事务 |
| `{% url 'points:index' %}` | 按路由名生成链接 | Django 模板语言 |

**最常用的阅读动作**　先看导入，再看调用处。`services.check_in` 中的 `services` 在积分视图指 `points.services`，在分享视图指 `sharing.services`。在 VS Code 里按 F12 跳定义，Shift+F12 看引用。遇到模型自动生成的 `entries`、`get_state_display()`，回到字段的 `related_name` 或 `choices` 找来源。

<a id="decorator"></a>

## 1　装饰器　先把 @ 去掉

### 1.1 函数也能放进变量

下面的例子可直接运行。留意 `greet` 与 `greet("小林")` 的区别。

```python
def greet(name):
    return f"你好，{name}"

alias = greet
print(alias is greet)      # True
print(alias("小林"))       # 你好，小林
```

`alias = greet` 保存函数对象。加括号才调用函数。路由里写 `path("check-in/", views.check_in, ...)` 是把函数交给 Django 保管；收到请求后框架才调用它。

### 1.2 写一个有返回值的装饰器

可直接运行。先用纸遮住输出，猜猜“包装”和“进入”各打印几次。

```python
from functools import wraps

def trace(func):
    print("包装", func.__name__)

    @wraps(func)
    def wrapped(*args, **kwargs):
        print("进入", func.__name__)
        result = func(*args, **kwargs)
        print("返回", result)
        return result

    return wrapped

@trace
def add(a, b=1):
    return a + b

print(add(3, b=4))
print(add(9))
```

```text
包装 add
进入 add
返回 7
7
进入 add
返回 10
10
```

把 `@trace` 删除，在定义后写 `add = trace(add)`，效果相同。右侧先取得原函数，`trace` 返回 `wrapped`，左侧名字 `add` 随后指向包装函数。`wrapped` 在外层函数结束后仍记得 `func`，这叫**闭包**。

- `return wrapped` 返回函数，让它以后接收请求。`return wrapped()` 会现在就执行，通常缺参数。
- `return result` 把视图结果传回框架。漏掉它会得到 `None`。
- `@wraps(func)` 保留原函数名称、文档等元信息，并提供 `__wrapped__`，方便调试与检查。
- 如果原函数抛出异常，例子中的“返回”不会执行。必须执行的清理逻辑应放在 `finally` 或上下文管理器里。

### 1.3 两个装饰器谁先执行

原例见 [drive.views.browse](../drive/views.py#L27)。

```python
@login_required
@require_GET
def browse(request, folder_id=None):
    return render(request, "drive/browse.html",
                  directory_listing(request.user, folder_id, request.GET))
```

等价地，保留未经装饰的函数体，再执行下面这一句。

```python
browse = login_required(require_GET(browse))
```

**定义时从下往上包装，请求时从外往里调用。** 先把原函数交给 `require_GET`，再用 `login_required` 包住结果。请求进入这条链后，未登录用户先被引导登录。已登录但方法不符时，内层可以返回 405。两层都通过才运行函数体。中间件仍可能在这条链之前结束请求，例如缺少 CSRF 凭据的 POST。

### 1.4 装饰器后面为什么还有一对括号

[config/api.py](../config/api.py#L26)有三层函数。下面保留了真实结构，省去返回头、审计与异常转换。

```python
def endpoint(method="GET", *, public=False):
    def decorate(view):
        @never_cache
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if request.method != method:
                return error("method_not_allowed", f"请使用 {method} 请求。", 405)
            if not public and not request.user.is_authenticated:
                return error("login_required", "请先登录。", 401)
            return view(request, *args, **kwargs)
        return wrapped
    return decorate

@endpoint("POST")
def check_in(request):
    entry, created = points.check_in(request)
    return JsonResponse({"created": created, "entry": entry_info(entry)})
```

| 时间 | 表达式 | 结果 |
| --- | --- | --- |
| 导入模块时 | `endpoint("POST")` | 返回 `decorate`，记住方法为 POST、公开标志为 False |
| 原视图定义后 | `decorate(原始视图)` | 返回包过 `never_cache` 的 `wrapped`，记住原视图 |
| 每次请求时 | `check_in(request)` | 包装层检查请求，满足条件才调用原视图 |
| 业务执行后 | `JsonResponse(...)` | 返回浏览器可读取的 JSON 响应 |

记成 `check_in = endpoint("POST")(check_in)`。第一对括号传配置，第二对传函数。`@endpoint()` 采用 GET 且默认要求登录，`@endpoint(public=True)` 用于查询当前登录状态。项目的 [share_page](../sharing/views.py#L30)也使用这套结构，闭包里多记了一个当前操作 `action`，用来区分预览、解锁、下载或签收。

### 1.5 项目中的装饰器速查

| 写法 | 做的事 | 观察点 |
| --- | --- | --- |
| `@login_required` | 检查页面登录态 | 和 JSON 的 401 区分 |
| `@require_POST`、`@require_GET` | 限制请求方法 | 登录与方法分两层检查 |
| `@require_http_methods(["GET", "POST"])` | 一个视图允许两种方法 | 分享创建 GET 显示表单，POST 提交 |
| `@never_cache` | 给响应添加禁止缓存相关头 | 不会替你做授权 |
| `@sensitive_post_parameters()` | 标记需要在 Django 错误报告中过滤的 POST 参数 | 不会自动清洗自定义日志 |
| `@transaction.atomic` | 调用函数时进入数据库事务范围 | 见[第 8 节](#tx) |
| `@property` | 读取属性时执行方法 | `link.file_is_shareable` 不写括号 |
| `@contextmanager` | 将含一次 `yield` 的生成器包装成可用于 `with` 的对象 | 暂存文件的生命周期 |
| `@lru_cache(maxsize=4)` | 按参数缓存最近几组计算结果 | [compile_policy](../content_safety/policy.py#L81)缓存本进程编译的规则 |
| `@method_decorator(..., name="dispatch")` | 把函数装饰器应用到类视图的指定方法 | [注册视图](../accounts/views.py#L23) |
| `@action(..., permissions=["change"])` | 声明后台批量操作及其权限 | [重新检测](../config/operations.py#L76) |
| `@override_settings(...)` | 测试期间临时替换配置 | 退出测试作用域后恢复 |

## 2　把容易误认为 Django 的 Python 语法拆开

### 2.1 星号出现在定义处与调用处

可直接运行。这里的 `fake_share` 是教学函数。

```python
def fake_share(owner, *files, permission, **options):
    return owner, files, permission, options

data = {"permission": "download", "max_downloads": 1}
print(fake_share("组员", "报告.pdf", "附录.txt", **data))
# ('组员', ('报告.pdf', '附录.txt'), 'download', {'max_downloads': 1})
```

- 定义时 `*files` 收集额外位置参数，得到元组。`**options` 收集剩余关键字参数，得到字典。
- 调用时 `*序列` 逐个传位置参数，`**字典` 按键名传关键字参数。已经匹配 `permission` 的值不会再放入 `options`。
- 单独的 `*` 不接收数据。[owned_file](../drive/services.py#L68)的签名是 `owned_file(owner, file_id, *, lock=False, status=FileStatus.READY)`。要写 `owned_file(user, fid, lock=True)`，第三个位置直接传 `True` 会引发 `TypeError`。
- 实际分享一次只针对一个文件。[create](../sharing/views.py#L57)调用 `services.create_link(request, file_id, **form.cleaned_data)`。把该字典的键和 [create_link](../sharing/services.py#L45)中星号后的形参一一对齐，就知道数据从哪里来。

### 2.2 解包、条件表达式和字典合并

```python
entry, created = services.check_in(request)
_, created = services.redeem(request, request_id)
message = "成功" if created else "这笔操作已经处理过"
data = {**points.overview(request.user), "csrf_token": get_token(request)}
```

`return entry, True` 实际返回一个二元组。解包时变量数要匹配。`_` 是普通变量，表示读者可以略过它。条件表达式只计算命中的分支。字典显示里的 `**` 展开键值对，右侧同名键覆盖左侧。对比函数调用，给同一形参重复传值会报错。

### 2.3 上下文管理器、yield 和 finally

先读 [stage_upload](../drive/storage.py#L33)，再读调用它的 [upload_file](../drive/services.py#L103)。下面是控制流示意。

```python
from contextlib import contextmanager

@contextmanager
def staged():
    print("准备暂存文件")
    try:
        yield "临时路径", 128
    finally:
        print("清理暂存路径")

with staged() as (path, size):
    print(path, size)
```

可直接运行。顺序是“准备 → 进入 with 的代码块 → 清理”。`yield` 把值交给 `as` 并暂停，退出块时继续。即使块内抛异常，`finally` 也会执行。项目中成功发布后原暂存路径已被移走，`unlink(missing_ok=True)` 允许路径已不存在。

另一个 `yield` 用法见 [pieces](../content_safety/extract.py#L116)。普通生成器可多次产出片段，`yield from archive_text(...)` 逐项转交子生成器的结果。`extract` 消费片段、累计字符并拼接。这里没有 `@contextmanager` 的单次交接约束。

<a id="url"></a>

## 3　URL 如何变成一次 Python 函数调用

```python
# config/urls.py
path("drive/", include("drive.urls"))

# drive/urls.py
path("file/<uuid:file_id>/move/", views.move, name="move")

# drive/views.py
@login_required
@require_http_methods(["GET", "POST"])
def move(request, file_id):
    ...
```

假设访问 `/drive/file/12345678-1234-4234-8234-123456789abc/move/?page=2`。

1. Django 先匹配 `drive/`，把余下路径交给 [drive.urls](../drive/urls.py)。
2. `<uuid:file_id>` 既限定 URL 形状，又将字符串转换为 `uuid.UUID`。等价调用形状为 `views.move(request, file_id=转换结果)`。查询参数 `page` 不参与路径匹配。
3. `request.GET.get("page")` 得到字符串 `"2"`。即使 HTTP 方法是 POST，地址栏里的查询参数仍从 `GET` 读取。
4. `app_name = "drive"` 加上 `name="move"` 组成 `drive:move`。`reverse("drive:move", kwargs={"file_id": fid})` 得到 URL 字符串，`redirect("drive:move", file_id=fid)` 返回重定向响应。`reverse_lazy` 会推迟解析，适合在类属性定义时使用。

| 请求中有什么 | Python 中从哪里取 | 类型或用途 |
| --- | --- | --- |
| 访问用户 | `request.user` | 登录用户或匿名对象，用 `is_authenticated` 判断 |
| 查询参数 | `request.GET` | QueryDict，可用 `.getlist("key")` 取同名多值 |
| 浏览器表单 | `request.POST` | 表单字段，多数初始为字符串 |
| 文件上传 | `request.FILES` | 上传文件对象，支持 `chunks()` |
| JSON | `json.loads(request.body)` | 兑换接口检查 `content_type` 后解析原始字节 |
| 跨请求的数据 | `request.session` | 类字典，存储分享授权等；浏览器携带会话 Cookie |
| 路由信息 | `request.resolver_match` | 已匹配时可读取命名空间等 |

**返回方式。** `render` 把模板和上下文字典生成 HTML。`redirect` 通常返回 302，让浏览器另发请求。`JsonResponse` 把字典编码成 JSON。`FileResponse` 按文件流发送内容。`messages.success` 把提示存起来，页面跳转后也能显示。浏览器收到响应时，服务中的事务可能已经提交。

<a id="forms"></a>

## 4　表单如何把字符串变成业务参数

### 4.1 为什么不直接把 request.POST 传给服务

看 [drive.views.upload](../drive/views.py#L61) 的核心部分。

```python
form = UploadForm(request.POST, request.FILES)
if form.is_valid():
    stored = services.upload_file(
        request, folder_id, form.cleaned_data["file"],
        confirmed=form.cleaned_data["confirm_executable"],
    )
```

[UploadForm](../drive/forms.py#L15)声明 `file = forms.FileField(...)` 和 `confirm_executable = forms.BooleanField(required=False, ...)`。字段声明告诉 Django 如何提取、转换、验证输入。未选中的可选复选框可以变成 Python 的 `False`。文件要通过 `multipart/form-data` 提交，上传对象来自 `request.FILES`。

| 调用 | 发生的事 |
| --- | --- |
| `ShareForm(owner=user)` | 未绑定输入，适合 GET 首次展示 |
| `ShareForm(request.POST, owner=user)` | 绑定提交数据。即使提交空字典，也应按一次提交处理 |
| `form.is_valid()` | 触发字段转换、字段校验和整个表单的组合校验 |
| `form.cleaned_data` | 校验通过的字段值。整体无效时不应据此执行写操作 |
| `form.errors`、`form.add_error("file", exc)` | 读取表单错误，或把业务阶段的异常放回对应字段 |

项目用 `request.POST if request.method == "POST" else None`，这样空的 POST 也能得到必填项错误。简单写 `request.POST or None` 会把空提交当成未绑定表单。

### 4.2 三个看起来像自动执行的函数

打开 [ShareForm](../sharing/forms.py#L9)，对照下面的调用顺序。

1. `__init__(..., owner=None, ...)` 是 Python 构造过程的一部分。`super().__init__` 初始化父类表单，`self.owner` 保存当前操作者。
2. `clean_recipient` 由 Django 按 `clean_字段名` 的约定找到。字段先得到用户名字符串，该方法把它换成活动用户对象或 `None`。所以服务端可以直接读 `recipient.pk`。
3. `clean` 做跨字段检查。例如勾选交付单必须有接收账号且允许下载。某个字段先前失败时可能不在字典里，所以看到 `cleaned.get(...)` 和 `"recipient" in cleaned`。

再看 [MoveForm](../drive/forms.py#L20)。`ModelChoiceField` 初始候选集合为 `Folder.objects.none()`。实例化时改为本人目录。表单提交隐藏的 UUID，校验后得到 `Folder` 对象，视图用 `form.cleaned_data["folder"].pk` 把主键交给服务。隐藏字段只是页面显示方式，服务里还会重新检查归属。

`forms.Form` 只定义输入与验证规则，保存由业务代码负责。`forms.ModelForm` 根据模型和 `Meta.fields` 生成对应字段，通常还能调用 `save()`。对比 [ProfileForm](../accounts/forms.py#L17)字段白名单和 [NameForm](../drive/forms.py#L7)自定义校验。

<a id="models"></a>

## 5　模型类里为什么没有自己写 __init__

Django 读取类上声明的字段，建立表结构和实例访问规则。看 [ShareLink](../sharing/models.py#L24)的节选。

```python
class ShareLink(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    file = models.ForeignKey("drive.StoredFile", on_delete=models.PROTECT, related_name="shares")
    permission = models.CharField(max_length=8, choices=SharePermission.choices)
    created_at = models.DateTimeField(auto_now_add=True)
```

| 语法 | 读法 |
| --- | --- |
| `models.Model` | 继承模型基类。Django 负责实例化、字段访问与持久化 |
| `default=uuid.uuid4` | 传入可调用对象，每次需要默认值时调用。写成 `uuid.uuid4()` 会在导入时先算出一个固定值 |
| `primary_key=True` | 指定主键。`obj.pk` 总能表示主键，未必存在 `obj.id` |
| `null=True`、`blank=True` | 前者允许数据库 NULL，后者允许表单等验证流程接受空值 |
| `auto_now_add / auto_now` | 创建时记录时间 / 保存对应字段时更新时间 |
| `choices=...` | 约束可选值并提供显示名。如 `scan.state` 是存储值，`scan.get_state_display()` 给出中文标签 |
| `default=dict` | 为每个实例创建独立字典。见 [Scan.findings](../content_safety/models.py#L54) |
| `class Meta` | 定义默认排序、索引、唯一性、检查约束等元数据 |
| `def __str__(self)` | `str(obj)` 或表单选项显示对象时使用的文字 |

**模型实例什么时候真的写库？** `StoredFile(...)` 只构造对象。`stored.save(force_insert=True)` 要求插入新行。`objects.create(...)` 通常把构造和插入合在一起。`save(update_fields=["balance"])` 只更新列出的字段。普通 `save()` 不会自动替你做完整的 `full_clean()`。验证、服务检查和数据库约束承担不同职责。

### 5.1 外键的两个方向

| 表达式 | 结果 | 为什么 |
| --- | --- | --- |
| `link.file_id` | 文件主键 | 分享行已经保存该值 |
| `link.file` | StoredFile 对象 | 外键正向访问，尚未缓存时可能查库 |
| `stored.shares.all()` | 这个文件创建的多条分享 | `related_name="shares"` 产生反向管理器 |
| `link.accesses.count()` | 访问记录条数 | 可能包含拒绝、预览、解锁，不能代替 `download_count` |
| `getattr(link, "delivery", None)` | 交付单对象或 None | 一对一关联可缺失，直接访问缺失的反向关联可能抛异常 |
| `account.entries.create(...)` | 新建一条指向该账户的流水 | 反向管理器自动补上账户外键 |
| `folder.children.all()` | 直接子目录 | `Folder.parent` 用 `"self"` 建立同一张表内的关系 |

`on_delete` 描述被引用对象被 ORM 删除时的处理。`PROTECT` 阻止删除仍被引用的对象，`SET_NULL` 把引用置空，`CASCADE` 连同依赖对象一起删。移入回收站只是修改文件状态。原目录被删除时，`trashed_from` 的 `SET_NULL` 让恢复逻辑可以退回根目录。

### 5.2 为什么有的方法不用括号

```python
@property
def file_is_shareable(self):
    return (
        self.file.status == FileStatus.READY
        and self.file.share_version == self.file_share_version
    )

def active_at(self, now):
    return self.file_is_shareable and self.revoked_at is None and now < self.expires_at
```

这是 [ShareLink](../sharing/models.py#L24)里的两个方法。`link.file_is_shareable` 访问时计算布尔值。`link.active_at(timezone.now())` 是普通方法，还要传入时间。只写 `link.active_at` 得到绑定方法本身，不能用它的真假代替授权判断。

<a id="orm"></a>

## 6　ORM　用 Python 描述 SQL

ORM 把模型、字段和 Python 表达式翻译成数据库操作。先看 [config.api.file_safety](../config/api.py#L143) 的查询，再对照下面的示意 SQL。

```python
stored = StoredFile.objects.select_related("safety").filter(
    pk=file_id, owner=request.user, status__in=[FileStatus.READY, FileStatus.TRASHED],
).first()
```

```sql
SELECT f.*, s.*
FROM drive_storedfile AS f
LEFT JOIN content_safety_scan AS s ON s.file_id = f.id
WHERE f.id = ? AND f.owner_id = ? AND f.status IN ('ready', 'trashed')
LIMIT 1
```

这是表达查询含义的简写。Django 实际生成的列名、排序和参数占位符取决于后端。`objects` 是管理器，`filter` 构造 QuerySet，多个关键字相当于 AND。`select_related` 将一对一的检测记录一起查出。`first()` 才取第一条或 None。

### 6.1 双下划线从左到右读

| 查询片段 | 翻译 |
| --- | --- |
| `filter(owner=user)` | 外键等于这个用户，也可按 `owner_id=user.pk` 写 |
| `filter(file__owner=user)` | 沿 file 外键到文件表，再看 owner |
| `filter(safety__sha256=digest)` | 沿反向一对一到检测记录，比较摘要 |
| `filter(display_name__icontains=q)` | 名称包含搜索词，按忽略大小写的查询方式匹配 |
| `filter(checked_at__gt=cutoff)` | 检查时间大于截止值 |
| `filter(retry_at__lte=now)` | 重试时间小于等于当前时间 |
| `filter(revoked_at__isnull=True)` | 撤销时间是 SQL NULL |
| `exclude(pk=file_id)` | 排除当前文件，常见于改名时查重 |
| `order_by("-created_at", "-pk")` | 先按时间倒序，同时间再按主键倒序 |

`__init__` 是 Python 特殊方法，`file__owner` 是 Django 解析的查询参数名。把后者读成“沿着 file 找 owner”就容易分清。

### 6.2 QuerySet 什么时候查询数据库

```python
qs = StoredFile.objects.filter(owner=user)    # 构造查询
qs = qs.filter(status=FileStatus.READY)       # 继续添加条件
page = qs.order_by("-created_at", "pk")[:25] # 普通切片仍可延迟求值
rows = list(page)                             # 真正取出结果
```

| 目标 | 用法 | 结果或代价 |
| --- | --- | --- |
| 必须恰好一条 | `.get(pk=...)` | 缺失抛 `DoesNotExist`，多条抛 `MultipleObjectsReturned` |
| 可有可无 | `.first()` | 对象或 None |
| 只问有没有 | `.exists()` | 布尔值，适合重名判断 |
| 只要数量 | `.count()` | 通常用 COUNT，已完整缓存时可复用缓存 |
| 少数列 | `.values("state")` 或 `.values_list("pk", flat=True)` | 字典序列或单列值序列 |
| 逐批处理 | `.iterator(chunk_size=200)` | 迭代时不保留常规 QuerySet 结果缓存 |
| 读一页 | `Paginator(qs, 25).get_page(value)` | Page 对象，有 `number`、`has_next()`、`paginator.count` |
| 按条件批量写 | `.update(state=...)` | 直接发 UPDATE，不逐个调用实例 `save()` |

**为什么循环里可能突然多出几十次查询？** 查 25 个文件后逐个访问 `item.folder.name`，如果关联未加载，可能再查 25 次。普通目录里这些文件的目录相同，可复用当前目录。跨目录搜索使用 `select_related("folder")`。多值关系如每个文件的多条分享，可考虑 `prefetch_related("shares")` 分批取回后在 Python 中关联。后者是对照写法。

### 6.3 Q、F、Exists、OuterRef 究竟代表谁

```python
Q(max_downloads__isnull=True) | Q(
    max_downloads__gt=0, download_count__lte=F("max_downloads")
)
```

这是[下载计数约束](../sharing/models.py#L24)的核心。`Q` 是一个可以组合的条件，`|` 表示或，`&` 表示且，`~` 表示取反。`F("max_downloads")` 指当前行另一列的值。整句表示“允许不限次，或者上限为正且已用次数不超过上限”。写成 Python 的 `or` 会先在本地判断对象真假，无法构造预期查询树。

再看 [overview](../points/services.py#L20)。

```python
today = timezone.localdate()
checkins = Entry.objects.filter(account_id=OuterRef("pk"), checkin_date=today)
account = PointsAccount.objects.filter(owner=owner).annotate(
    checked=Exists(checkins)
).first()
```

把它念成“找该用户的积分账户，再加一个临时布尔值 checked，表示这个账户今天有没有签到流水”。`OuterRef("pk")` 指外层积分账户的主键，`Exists` 只判断子查询是否存在记录。`annotate` 把计算结果加到这次取出的对象上，不会新增数据库列。这个带外层引用的子查询需要嵌入外层查询才能求值。

**读到原生 SQL 怎么办？** [folder_trail](../drive/listing.py#L20)使用 `Folder.objects.raw` 执行递归查询。先看起点是哪个父目录，再看递归部分如何沿 `parent_id` 向上走。所有者条件和 128 层批次限制都在 SQL 里，参数与 SQL 文本分开传入。

## 7　异常如何变成页面和状态码

| 写法 | 由谁接住 | 用户看到什么 |
| --- | --- | --- |
| `raise ValidationError(...)` | 表单或视图的 `except` | 字段提示、消息或业务冲突 |
| `raise FolderUnavailable()` | HTML 的异常中间件或 JSON 的 `endpoint` | 404，API 保留 `folder_not_found`，拒绝行为写审计 |
| `raise ConfirmationRequired(stored, token)` | 下载视图或 `share_page` | 确认页面，本次尚未放行原件 |

`except ValidationError as exc` 将异常对象绑定到 `exc`。`raise ResourceUnavailable(...) from exc` 用业务异常向上传递语义并保留底层原因。单独一个 `raise` 在异常处理块内重新抛出原异常。`finally` 负责无论成功或异常都应执行的收尾，例如关闭无法交付给响应的文件句柄。

<a id="tx"></a>

## 8　事务、锁、唯一约束和幂等

下面三句经常一起出现，各自解决的问题不同。

```python
@transaction.atomic
def _credit_daily(request, today):
    account = PointsAccount.objects.select_for_update().get(owner=request.user)
    existing = account.entries.filter(checkin_date=today).first()
    if existing:
        return existing, False
    # 后续代码增加余额、保存流水与审计
    ...
```

- **事务**回答“中间失败，前面写的怎么办”。`@transaction.atomic` 覆盖整个函数。`with transaction.atomic():` 只包住所选代码块。正常退出将完成该层，异常离开该层则回滚对应写入。嵌套时内层通常使用保存点，最终提交由最外层决定。
- **行锁**回答“两个请求同时看到余额 50 怎么办”。`select_for_update()` 先描述加锁查询，`.get()` 执行时在当前事务里取得积分账户行锁。另一笔需要同一行锁的请求等待，再按最新状态判断。
- **唯一约束**回答“表里能不能出现两条同日流水”。[Entry.Meta](../points/models.py#L12)限制账户与签到日、账户与请求 UUID 的组合。
- **幂等**回答“客户端没收到第一次响应，重发怎么办”。命中旧流水时返回相同流水和 `False`，没有重复加分或扩容。

`atomic(durable=True)` 在这里用来要求该块处于最外层事务边界，避免离开代码块后外面还有普通事务尚未提交。它并不管理文件系统或网络传输。见 [upload_file](../drive/services.py#L103)的补偿清理和 [open_shared_file](../sharing/services.py#L229)的事务外摘要计算。

**阅读陷阱。** 在 `atomic` 内捕获异常再正常返回，事务管理器可能看到的是正常退出。需要依靠回滚的代码通常在目标事务块外捕获异常。数据库错误还可能使当前事务无法继续查询。项目中的 `return existing, False` 则是特意安排的正常路径。

<a id="trace"></a>

## 9　把开头的签到函数完整跑一遍

### 9.1 从按钮跟到数据库

```text
templates/points/index.html       form 提交，带 CSRF 隐藏字段
  → config/urls.py                匹配 points/
  → points/urls.py                匹配 check-in/，找到 views.check_in
  → points/views.py               登录检查 → POST 检查 → 进入函数体
  → points/services.py            check_in 取上海日期，get_or_create 账户
  → points/services.py            _credit_daily 进入事务、锁账户、查当日流水
      已有 → 返回 (原流水, False)
      没有 → balance += 10 → save → entries.create → record → 返回 (新流水, True)
  → points/views.py               解包，选择提示文字，返回 302
  → 浏览器 GET /points/            index 重查概览、容量和流水，生成 HTML
```

同名函数要看模块名。`points.views.check_in` 接收 HTTP 请求并返回响应。`points.services.check_in` 复用请求中的身份，返回业务结果。`config.api.check_in` 同样调用后者，把结果包装成 JSON。三个函数可以同名，依靠各自模块区分。

### 9.2 用具体值代入

| 观察变量 | 第一次签到 | 当天再从 API 签一次 |
| --- | --- | --- |
| 操作前余额 | 0 | 10 |
| `existing` | None | 第一次的流水对象 |
| `entry.points` | 10 | 10，取自已有流水 |
| `created` | True | False |
| 实际余额变化 | +10 | 0 |
| 账户当日流水条数 | 1 | 1 |

这就是开头代码为什么检查 `created`。如果只读 `entry.points`，第二次请求也会读到 10，提示就可能误报重复发分。

### 9.3 再跟一次兑换

[页面](../points/views.py#L19)提供 `uuid4()` 作为一次兑换的编号。表单走 `UUIDField().clean(...)`，JSON 入口走 `json.loads` 和 `UUID(...)`。两路最后调用同一个 [redeem](../points/services.py#L61)。

假设余额 50，同一编号 A 连发两次。第一笔扣分并扩容，第二笔先命中 A 的原流水，所以返回 `created=False`。若换了新编号 B，当前余额已经不足，API 返回 409。**重发同一次操作要复用原编号。** 每次重试都新建 UUID，服务会把它视为另一笔业务。

<a id="templates"></a>

## 10　模板里的双花括号和百分号

[积分模板](../templates/points/index.html)的精简片段如下。

```html
{% if summary.checked_in %}
  <strong>今天已签到</strong>
{% else %}
  <form method="post" action="{% url 'points:check_in' %}">
    {% csrf_token %}
    <button>签到领 {{ summary.daily_points }} 分</button>
  </form>
{% endif %}
```

| 语法 | 作用 |
| --- | --- |
| `{{ summary.daily_points }}` | 输出上下文里的值。这里 summary 是字典，模板可用点号查键 |
| `{% if ... %} ... {% endif %}` | 服务端判断条件，浏览器只收到选中的 HTML |
| `{% for item in page_obj %} ... {% empty %} ... {% endfor %}` | 循环展示，空集合时显示提示 |
| `{{ space.quota_bytes\|filesizeformat }}` | 过滤器将字节格式化，数据库仍保存整数 |
| `{% url 'points:redeem' %}` | 按命名空间与路由名构造 URL |
| `{% csrf_token %}` | 输出防跨站请求伪造的隐藏字段。它和业务用的 `request_id` 用途不同 |
| `{% extends "base.html" %}`、`{% block content %}` | 复用父模板布局，在子模板填入内容 |
| `{% include "pagination.html" %}` | 插入另一个模板，复用翻页控件 |

`render(request, "points/index.html", {"summary": ...})` 把 Python 数据交给模板。模板语言没有任意 Python 代码的执行能力，默认会转义普通用户文本。前端 JS 在浏览器收到页面后才运行。例如 [share.js](../static/share.js)可以读取 `location.hash`，最初处理 GET 请求的 Django 视图无法直接从请求路径取到井号后的片段。

<a id="cbv"></a>

## 11　为什么登录页面写成 class

项目同时使用函数视图和类视图。函数视图适合直接写处理步骤，类视图适合复用登录、表单编辑和列表分页等现成流程。

```python
# accounts/urls.py
path("login/", AccountLoginView.as_view(), name="login")

# accounts/views.py 的结构示意
class AccountLoginView(LoginView):
    def post(self, request, *args, **kwargs):
        # 项目先检查限流
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        record(self.request, Event.LOGIN, actor=form.get_user())
        return response
```

1. 模块加载时，`as_view()` 返回一个可调用对象给路由表。与前面传 `views.check_in` 一样，最终都得到一个供框架调用的入口。
2. 请求到来时创建视图实例，`setup` 关联 `self.request` 等属性，`dispatch` 根据 GET / POST 选择对应方法。
3. `AccountLoginView.post` 先运行项目限流，允许时再用 `super().post(...)` 继续父类流程。父类验证表单后调用 `self.form_valid` 或 `self.form_invalid`，因此会回到本项目覆盖的方法。
4. `response = super().form_valid(form)` 保留 Django 的登录处理和响应，项目再记审计，最后返回该响应。

**Mixin 怎么读？** [ProfileView](../accounts/views.py#L110)继承 `LoginRequiredMixin, UpdateView`。登录检查排在更新视图前面。`get_object` 返回当前用户，父类用它构建编辑表单。`super()` 根据方法解析顺序继续查找，并不固定指某个指定类。可在已配置的 Django shell 查看 `ProfileView.__mro__`。

| 类 | 框架负责 | 项目改了什么 |
| --- | --- | --- |
| `RegisterView(CreateView)` | 显示、校验、保存新对象 | 注册表单、审计、成功提示与跳转 |
| `AccountPasswordView(PasswordChangeView)` | Django 密码变更流程 | 事务、审计和成功页 |
| `PersonalActivityView(LoginRequiredMixin, ListView)` | 登录检查、列表及分页 | 覆盖 `get_queryset`，只查本人 |
| `AuditListView(PermissionRequiredMixin, ListView)` | 权限检查、列表及分页 | 指定 `audit.view_auditlog`，关联加载操作者 |

<a id="test"></a>

## 12　中间件、设置、管理命令和测试

### 12.1 为什么调用实例时会执行 __call__

```python
class ContentPolicyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        # 项目在此设置 CSP 和私有响应的缓存头
        return response
```

`obj(request)` 可以触发 `obj.__call__(request)`。框架初始化中间件时传入下一层 `get_response`。每次请求先执行调用前的代码，获得响应后再执行调用后的代码。把它与装饰器对照，二者都能包住一次调用。中间件在 [MIDDLEWARE](../config/settings/base.py)统一装配，装饰器通常只应用于选中的视图。

[AccessAuditMiddleware](../audit/middleware.py#L10)还提供 `process_exception` 钩子。视图抛出业务异常时，它记录拒绝并将资源不可用转成 HTTP 404。API 的包装器已经捕获同类异常并返回 JSON，外层不会再次收到这个异常。见 [E138](test-evidence.md#e138)。

### 12.2 项目是怎样启动的

| 入口 | 读法 |
| --- | --- |
| [manage.py](../manage.py) | `if __name__ == "__main__"` 表示直接执行此脚本。`os.environ.setdefault` 在尚未指定时设置开发配置 |
| [config/wsgi.py](../config/wsgi.py) | 默认选择生产配置，`get_wsgi_application()` 构造供 uWSGI 调用的入口 |
| [config/settings/base.py](../config/settings/base.py) | `INSTALLED_APPS` 注册应用，`ROOT_URLCONF` 指向路由表，`TEMPLATES` 指定模板目录和上下文处理器 |
| [config/settings/prod.py](../config/settings/prod.py) | `from .base import *` 载入通用设置，再覆盖生产专用项 |
| [scan_content.py](../drive/management/commands/scan_content.py) | Django 按目录和模块名发现管理命令。`Command(BaseCommand)` 中 `add_arguments` 声明参数，`handle` 执行业务 |

**模型与迁移。** 修改 `models.py` 是改 Python 声明。`makemigrations` 根据模型变化生成迁移文件，`migrate` 把待执行的迁移应用到选中的数据库。单纯阅读项目无需执行迁移。想了解迁移状态可在已配置的本地开发环境使用 `python manage.py showmigrations`。

### 12.3 如何读一个自动化测试

[tests/test_points.py](../tests/test_points.py)里有下列断言，已压缩为关键几行。

```python
first = self.client.post(reverse("api:check_in")).json()
self.assertTrue(first["created"])
duplicate = self.client.post(reverse("api:check_in")).json()
self.assertEqual(duplicate, {"created": False, "entry": first["entry"]})
self.assertEqual(PointsAccount.objects.get().balance, 10)
self.assertEqual(Entry.objects.count(), 1)
```

`setUp` 在每个测试前准备用户，`force_login` 设置测试登录态。`self.client` 是 Django 测试客户端，可以调用路由，不必另开 Web 服务器。先断言响应，再检查数据库余额和流水条数。普通测试客户端默认放宽 CSRF 检查，专门验证 CSRF 时使用 `Client(enforce_csrf_checks=True)`。

| 测试工具 | 在项目中的用途 |
| --- | --- |
| `SimpleTestCase` | 默认不访问数据库。例如单独检测一份临时文本 |
| `TestCase` | 常规模型、视图与表单，测试间隔离数据 |
| `TransactionTestCase` | 需要观察真实事务提交、多个连接及行锁时使用 |
| `patch("sharing.services.stream_fingerprint", ...)` | 临时替换分享服务实际查找的函数，控制摘要计算的暂停时机 |
| `assertNumQueries(1)` | 只统计上下文代码块内的查询，例如祖先路径查询 |
| `Barrier`、`ThreadPoolExecutor` | 让两个请求同时到达关键位置，测试最后一次下载和并发扣分 |

已按[仓库说明](../README.md)配置好本地虚拟环境、独立开发库和测试建库权限后，可在仓库根目录运行下列命令。测试使用独立测试库。

```powershell
python manage.py check
python manage.py test tests.test_points.PointsTests.test_daily_reward_and_replay_across_form_and_api
python manage.py test tests.test_architecture
```

### 12.4 不改数据也能做的源码实验

在上述本地环境输入 `python manage.py shell`，再逐行输入这些语句。下面只观察路由、继承顺序与查询结构。

```python
from django.urls import resolve, reverse
from accounts.views import ProfileView
from drive.models import StoredFile, FileStatus

print(reverse("points:check_in"))
match = resolve("/points/check-in/")
print(match.view_name, match.func.__name__)
print(ProfileView.__mro__)
print(StoredFile._meta.pk.name)
qs = StoredFile.objects.filter(status=FileStatus.READY)
print(qs.query)
```

依次关注 `/points/check-in/`、`points:check_in`、`check_in`、登录混入类的顺序、`id` 和 SQL 的 WHERE 部分。打印 `qs.query` 是检查生成的查询结构。改为打印 `list(qs)` 就会求值并读出数据。

<a id="quiz"></a>

## 13　课前自测

先口头回答，再展开答案。时间紧可以只做前四题。

1. `@a` 在上，`@b("POST")` 在下。去掉两个装饰器后，函数 `f` 该怎么重新赋值？
2. `form.cleaned_data["recipient"]` 为什么可以继续取 `.pk`，而表单里填的是用户名？
3. 已下载一次的交付单，为什么可以继续签收却不能再下载？
4. 同一编号重试兑换时，为什么要先查历史再判断余额？
5. `StoredFile.objects.filter(folder_id=fid)` 与 `StoredFile.objects.filter(folder__owner=user)` 关注的对象有什么不同？
6. 一个上传流程中，数据库报错后，已经通过 `os.replace` 移动的文件会自动回到暂存区吗？
7. `link.file_is_shareable` 和 `link.active_at` 都不写括号，得到的分别是什么？
8. 如果想把每天签到改成 15 分，先看哪几处？

<details>
<summary>展开参考答案</summary>

1. `f = a(b("POST")(f))`。调用时先进入 a 返回的外层包装。
2. [clean_recipient](../sharing/forms.py#L9)查到有效用户对象并返回。可选字段留空时仍需处理 None。
3. 假设上限为一次且授权仍有效，下载检查 `download_count`，签收检查已有放行时间。它们是两条不同的业务路径。
4. 第一次成功可能已经用光余额。先查原流水才能把重试识别为同一笔已完成的请求。
5. 前者比较文件上保存的目录主键，后者沿外键检查目录的所有者。在个人网盘查询中还应明确检查文件归属。
6. 不会。数据库事务不回滚磁盘操作，上传流程需要补偿清理，异常中断还需维护核对。
7. 前者通过 `@property` 返回布尔值。后者是绑定方法，要传入当前时间调用它才得到判断结果。
8. 从 [DAILY_POINTS](../points/services.py) 开始，跟到 `_credit_daily`、`overview` 和积分模板。再看 [test_points.py](../tests/test_points.py) 里的余额、累计天数与并发断言，并同步需求和使用说明。

</details>

**最后记住三个问题**　这个名字从哪里导入？这一行得到的是函数、查询描述还是实际结果？这次状态变化在哪个事务里提交？把这三个问题带回[架构图与执行流程](architecture/README.md)，就可以独立跟读大部分代码。
