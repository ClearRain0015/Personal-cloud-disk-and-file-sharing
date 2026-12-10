# 基于 Django 的个人网盘与可控文件共享系统

Personal Cloud Drive and Controlled File Sharing System

本项目是安全软件开发课程的小组作业。用户可在个人空间内管理文件，并为单个文件创建带有效期、提取密码、下载次数上限和访问权限的分享链接。项目同时交付需求、设计、威胁建模、测试与部署文档，记录从安全需求到实现和验证的过程。

**当前进度：第一阶段，需求分析与总体设计。** 业务代码、数据库迁移、测试用例和部署配置将在总体设计确认后按模块提交。以下功能、命令和部署结构描述的是目标版本。

## 功能范围

| 模块 | 功能 |
| --- | --- |
| `accounts` 用户与会话 | 注册、登录、退出、密码修改、资料管理、登录失败处理和会话安全 |
| `drive` 个人网盘 | 文件上传、下载、删除、重命名、移动、列表和搜索，创建和删除文件夹，显示文件元数据与个人用量 |
| `sharing` 可控分享 | 创建及撤销单文件链接，设置有效期、提取密码、下载上限和预览或下载权限，查看共享与访问记录 |
| `audit` 审计 | 记录认证、文件操作、分享访问和权限拒绝等重要事件，按权限查看相关记录 |

一期覆盖单文件共享。文件夹共享作为后续扩展。

## 技术栈与架构

- Python 3.12 和 Django 5.2 LTS。业务访问数据库统一使用 Django ORM，身份认证及 Session 使用 Django 内置机制。
- MySQL 8.x，默认设计基线为 8.4 LTS 和 InnoDB，保存用户、会话、文件元数据、分享规则和审计记录。
- Django Templates、HTML、CSS 和原生 JavaScript。页面由 Django 渲染。
- Ubuntu 生产环境由 Nginx 终止 HTTPS、提供静态资源并转发动态请求。Gunicorn 运行 Django WSGI 应用。
- 文件内容以随机存储标识写入服务器私有目录。所有者下载和分享读取都经 Django 授权。

```text
浏览器 ── HTTPS ── Nginx ── Unix socket ── Gunicorn / Django
                     │                         ├── Django ORM ── MySQL
                     └── 应用静态资源            └── 文件服务 ── 私有存储
```

## 安全设计

- 所有者身份来自当前会话。文件和文件夹的查询、修改与移动均校验归属，分享权限由服务端判定。
- 上传校验文件名、实际字节大小和服务端识别的格式，并检查个人配额。文件通过私有存储服务读取，下载使用附件响应，仅对受支持格式提供受控预览。
- 共享令牌来自密码学安全随机源，数据库只保存令牌哈希。提取密码使用 Django 密码哈希。访问时重新检查过期、撤销和权限，下载次数在 MySQL 事务内扣减。
- 写操作启用 CSRF 校验，模板使用默认转义。生产启用 HTTPS 和安全 Cookie，并对认证与提取密码入口限速。
- 审计记录操作者、事件、时间、IP、对象及结果。应用与代理日志统一过滤密码、Session 标识、完整共享令牌等敏感数据。
- 密钥和数据库凭据注入运行环境。生产关闭 `DEBUG`，限制 `ALLOWED_HOSTS`，分离数据库迁移与应用运行账号。

## 预计目录结构

```text
.
├── manage.py
├── config/            # Django 配置与项目路由
├── accounts/          # 认证、资料、登录防护
├── drive/             # 文件、文件夹、配额与私有存储
├── sharing/           # 共享规则、授权与访问历史
├── audit/             # 审计事件和查询权限
├── templates/
├── static/
├── private_storage/   # 仅本地开发使用，内容由 Git 忽略
├── tests/
├── docs/              # 项目章程、SRS、SDD、威胁模型、测试与部署手册
├── deploy/            # Nginx 与 systemd 示例
├── requirements.txt
├── requirements-dev.txt
├── .env.example
└── README.md
```

## 开发与部署准备

项目骨架提交后，开发者使用 Python 虚拟环境、独立的 MySQL 开发库和私有存储目录。应用从环境变量读取 `SECRET_KEY`、`ALLOWED_HOSTS`、`DB_NAME`、`DB_USER`、`DB_PASSWORD`、`DB_HOST`、`DB_PORT` 和 `PRIVATE_STORAGE_ROOT`。以届时仓库中的 `.env.example` 为准。

设置开发环境变量、创建数据库和启用虚拟环境后，计划使用以下命令。

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
python manage.py migrate
python manage.py check
python manage.py runserver
```

部署手册将说明 Ubuntu 环境准备、MySQL 账号和权限、迁移、静态资源收集、Nginx HTTPS 配置、Gunicorn 的 systemd 服务管理以及备份恢复。Nginx 仅公开应用静态资源，私有文件目录由 Django 文件服务读取。生产使用独立配置运行 `python manage.py check --deploy`。

## 开发路线与验收

1. 评审总体设计、实体关系、业务流程和威胁模型。
2. 建立项目骨架、MySQL 迁移与自动检查，交付账号和会话模块。
3. 实现个人网盘、私有存储、文件夹管理和配额。
4. 实现共享授权、受控预览、并发下载计数和审计查询。
5. 完成安全回归、PlantUML、Ubuntu 部署演练及课程验收材料。

功能测试至少 20 条，安全测试至少 5 条。覆盖身份认证、文件操作、所有权隔离、分享规则和并发计数，以及 XSS、CSRF、SQL 注入、路径穿越、非法文件类型等防御。验收保留 Django 测试、`check`、`check --deploy` 和 Bandit 的实际执行结果，Bandit 高危问题清零后进入发布验收。

## 分支协作

`main` 保存项目说明及后续通过验收的版本。`develop` 用于总体设计和阶段开发。每个模块同步更新测试、设计和安全追踪记录，通过检查后再合并。小组分工由成员确认后记录在项目章程中。

## 设计参考

- [Django 版本支持](https://www.djangoproject.com/download/)
- [Django MySQL 后端说明](https://docs.djangoproject.com/en/5.2/ref/databases/#mysql-notes)
- [Django 生产部署检查清单](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/)
- [OWASP 文件上传安全指南](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html)
