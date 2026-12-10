# 测试报告

## 验证环境

2026-12-10 在 Windows 上使用独立的 MySQL 8.4.13 实例，应用环境为 Python 3.14.3、Django 5.2.20、mysqlclient 2.3.2、Pillow 12.3.0。另用本机 Chromium 测试实际页面，用 WSL Ubuntu 24.04 对 Nginx 1.24 配置副本进行隔离验证。Nginx 测试副本使用回环端口和临时证书。

## 执行结果

| 检查 | 结果 |
| --- | --- |
| MySQL 迁移与模型漂移检查 | 迁移成功，makemigrations --check --dry-run 无变化 |
| Django 功能与安全回归 | 46 项通过。覆盖账户、文件夹、上传、下载、移动、搜索、配额、分享、审计与权限边界 |
| MySQL 并发用例 | 两次上传争用配额只放行一次；两个访客争用最后一次原件下载仅一次获准，计数为 1 |
| Django 普通与生产检查 | check 和 check --deploy 均无告警 |
| Bandit 1.9.4 | 高危 0、中危 0、低危 0、扫描错误 0 |
| Chromium 浏览器验证 | 注册、登录、文件上传、分享片段交换、密码验证和预览通过，检查了桌面和移动布局 |
| Nginx 配置 | nginx -t 通过，HTTP 跳转 HTTPS、HTTPS 静态资源和错误主机名拒绝通过 |
| 维护命令与前端脚本 | maintain_cloud_drive 在隔离库成功执行，node --check static/share.js 通过 |

首次浏览器验证观察到全站 no-referrer 导致同源表单发送 Origin: null，Django 拒绝该请求。调整为 same-origin 后，浏览器全流程和自动化回归均已通过。共享令牌继续通过 URL 片段和 POST 发送。

## 部署验收状态

目标 Ubuntu 主机上的 Nginx、Gunicorn、systemd 和 MySQL 联调，以及实际证书和备份恢复演练待部署时执行。本地已验证 Django 生产设置与独立 Nginx 配置。GitHub Actions 工作流已纳入仓库，待分支在 GitHub 上运行。

测试方法与用例对应关系见 [测试计划](test-plan.md)和 [威胁模型](threatmodel.md)。

## 特色功能移植回归

在 MySQL 8.4.13 的独立库上从旧版本升级，已有文件元数据、配额和公开分享保持可用。全量 61 项测试通过，包括 15 项新增测试，覆盖回收站恢复、目录回退、重名、清理重试、恢复与清理并发、指定账号分享、个人记录和运维权限。Django 普通检查、生产检查和静态资源收集预检通过。Bandit 高、中、低危结果均为 0。
