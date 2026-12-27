# 测试计划

## 验收范围

[验收用例](test-cases.md)分为功能 F01–F50 和安全 S01–S27。课程要求至少通过 20 项功能和 5 项安全用例，部分验证不计入通过数。源码位置见[执行索引](test-evidence.md)。

| 用例范围 | 需求 | 检查重点 |
| --- | --- | --- |
| F01–F06 | FR01–FR02 | 注册、登录、会话、资料与密码 |
| F07–F16 | FR03–FR06 | 目录、上传、检索、存储键、配额、清理 |
| F17–F24 | FR07–FR10 | 分享、解锁、时效、预览和记录 |
| F25–F30 | FR06–FR11 | 回收站、接收人、后台与权限 |
| F31–F37 | FR12–FR15 | 读接口、分页、签到、积分流水、永久扩容 |
| F38–F42 | FR16–FR19 | 文件内容、指纹、复检与用量核对 |
| F43–F44 | FR20 | 创建交付单、主动签收和历史保留 |
| F45–F50 | FR01、FR03、FR04、FR06、FR09、FR10、FR16、FR20 | 同名账号、批量处理、状态反馈、命名冲突、失败审计与交付历史 |
| S01–S15 | SR01–SR12 | 身份、输入、审计、会话、权限、存储与浏览器输出 |
| S16–S22 | SR13–SR19 | 并发去重、事务回滚、资源上限、敏感文件与复检 |
| S23–S24 | SR20、SR08 | 恢复与发布。S23 使用同一批次备份和第二个空库完成隔离验证，S24 复用已有发布记录 |
| S25–S27 | SR21 | 签收授权、摘要校验、并发和审计一致性 |

## 环境和数据

1. 按 [README](../README.md) 建立虚拟环境，安装 requirements-dev.txt。使用独立的 MySQL 8.x 实例和空开发库，测试账号可创建、销毁专用测试库。将私有目录指向临时路径。
2. 设置独立的 SECRET_KEY、数据库连接参数和明确的 ALLOWED_HOSTS。使用 config.settings.dev 运行回归，生产检查单独指定 config.settings.prod。回归时清空 CLAMD_SOCKET，关闭 CONTENT_OCR，由测试按需覆盖。
3. 准备所有者、其他账号、访客、审计员及超级用户。自动化方法自行创建数据。并发场景使用 TransactionTestCase、独立连接与同步屏障，测试前后不复用业务会话。
4. 使用临时文本、图片和程序生成的文档样本。EXE 场景使用无执行代码的格式样本。引擎命中、断连与超时使用模拟返回值，真实环境联调结果单列。

## 执行步骤

~~~bash
python manage.py makemigrations --check --dry-run
python manage.py migrate --noinput
python manage.py check
python manage.py check --deploy --settings=config.settings.prod --fail-level WARNING
python manage.py test --noinput -v 2
python -m bandit -r core config accounts drive sharing audit points game content_safety manage.py -ll
~~~

按测试标签可单独复测。例如，以下命令检查同一请求编号的并发兑换。

~~~bash
python manage.py test tests.test_points.ConcurrentPointsTests.test_concurrent_same_key_with_enough_for_four -v 2
~~~

## 同批次恢复（S23）

同一版本下准备两个空库、两处私有目录和三个账号。上传内容为 `Course restore sample` 的 UTF-8 文件（无换行），指定接收人并限下载两次。首次下载后暂停写入，同步备份数据库和私有目录，保留原链接。

在新库和新目录恢复备份，切换测试配置。先核对原件 SHA-256、账户用量、配额、下载计数和按主键排序的审计记录。再用原链接测试，其他账号应无法下载，指定账号应仅剩一次机会。见[实测结果](test-report.md#restore-s23)。

## 判定和复测

- 实测符合预期且相关测试全部通过，才判为通过。失败时记录用例、输入、异常、影响范围及修复版本，再做单项和完整回归。
- 缺少现场或日志证据时标为部分验证。模拟测试无法衡量真实病毒库检出率或 OCR 识别率。
- 发布前检查模型与迁移是否一致，确认迁移成功、生产检查无告警、Bandit 无中高危问题。另用完整扫描结果记录低危项的位置与处理意见。
- 完成后销毁测试库和临时目录。保留[报告](test-report.md)、用例和方法索引，按[威胁工作表](threatmodel.md)回填验证范围。
