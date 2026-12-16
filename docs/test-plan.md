# 测试计划

## 验收范围

[逐项用例与结果](test-cases.md)按 F01–F44 和 S01–S27 编号。[执行索引](test-evidence.md)列出每个 Django 测试方法及源码行号。课程要求至少 20 条功能、5 条安全用例，统计时只计算完整通过的用例。一个场景可由多个方法共同验证，一个方法也可为多个场景提供证据。

| 用例范围 | 需求 | 检查重点 |
| --- | --- | --- |
| F01–F06 | FR01–FR02 | 注册、登录、会话、资料与密码 |
| F07–F16 | FR03–FR06 | 目录、上传、检索、存储键、配额、清理 |
| F17–F24 | FR07–FR10 | 分享、解锁、时效、预览和记录 |
| F25–F30 | FR06–FR11 | 回收站、接收人、后台与权限 |
| F31–F37 | FR12–FR15 | 读接口、分页、签到、积分流水、永久扩容 |
| F38–F42 | FR16–FR19 | 文件内容、指纹、复检与用量核对 |
| F43–F44 | FR20 | 创建交付单、主动签收和历史保留 |
| S01–S15 | SR01–SR12 | 身份、输入、审计、会话、权限、存储与浏览器输出 |
| S16–S22 | SR13–SR19 | 并发去重、事务回滚、资源上限、敏感文件与复检 |
| S23–S24 | SR20、SR08 | 恢复与发布。S23 仅定义第四阶段的验收条件，S24 复用已有记录 |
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
python -m bandit -r core config accounts drive sharing audit points content_safety manage.py -ll
~~~

定位单项失败时，按索引将测试标签传给 Django。例如以下命令重跑同一兑换编号的并发测试。

~~~bash
python manage.py test tests.test_points.ConcurrentPointsTests.test_concurrent_same_key_with_enough_for_four -v 2
~~~

## 判定和复测

- 通过要求实际结果符合预期，且对应自动化方法均为 ok。失败时记录测试标签、输入、异常、影响范围和修复版本，再重跑该用例及完整回归。
- 缺少现场、权限或日志证据时标为部分验证。未执行的恢复演练独立列出。模拟测试不代表真实病毒库检出率或 OCR 识别率。
- 发布检查要求模型无漂移、迁移可执行、生产检查无告警、Bandit 无中高危发现。低危项需记录位置、判断与处置。使用完整 Bandit 输出复核低危项。
- 完成后销毁测试库和临时目录。保留[报告](test-report.md)、用例和方法索引，按[威胁工作表](threatmodel.md)回填验证范围。
