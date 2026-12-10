# 测试计划

使用真实 MySQL 8.x，测试库与开发库分离。Django TestCase 验证业务流程，TransactionTestCase 使用独立连接验证并发上传及下载。文件测试使用独立临时目录。

~~~bash
python manage.py makemigrations --check --dry-run
python manage.py migrate --noinput
python manage.py check
python manage.py test --noinput
python manage.py check --deploy --settings=config.settings.prod
python -m bandit -r config accounts drive sharing audit -ll
~~~

| 需求 | 设计用例 | 实际测试覆盖 |
| --- | --- | --- |
| FR01–FR02 | F01–F06 | AccountTests，注册、正常和错误登录、退出、改密、资料和限流 |
| FR03–FR05 | F07–F15 | DriveTests，文件夹、上传、下载、重命名、移动、搜索及配额 |
| FR06 | F16 | DriveTests，删除审计、配额回收和清理重试 |
| FR07–FR08 | F17–F23 | SharingTests，链接、密码、权限、过期、撤销及下载次数 |
| FR09–FR10 | F24 | SharingTests 的访问历史和跨账号限制，AccountTests 的审计查看权限 |

[威胁模型](threatmodel.md) 对应安全用例 S01–S15。浏览器测试验证真实表单、令牌交换和预览。Ubuntu 演练检查 Nginx 语法、HTTPS、来源 IP、Secure Cookie、数据库权限、私有目录边界、服务重启和恢复。发布验收要求高危 Bandit 结果为零，功能与安全用例达到课程数量。见 [测试报告](test-report.md)。
