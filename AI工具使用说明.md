# AI 工具使用说明

项目使用了 OpenAI 的 ChatGPT 和 Codex。

| 工具名称 | 工具功能 | 使用范围 | 对应材料 |
| --- | --- | --- | --- |
| ChatGPT | 讨论需求与设计，修改文字 | 梳理访问权限、下载限次与签收流程，协助整理汇报提纲和讲稿 | [需求规格说明书](docs/srs.md)、[设计说明书](docs/sdd.md)及汇报准备材料 |
| Codex | 辅助开发和调试 | 用户名后缀与密码校验、批量处理、扫描提示、失败审计、重名检查和交付状态 | [账户](accounts/)、[网盘](drive/)、[分享](sharing/)、[审计](audit/)、[页面](templates/)和[静态资源](static/) |
| Codex | 编写测试、执行检查和修订文档 | 准备样本，执行数据库迁移、Django 回归、Bandit 扫描与恢复演练，校对源码链接、验证状态和文案 | [测试计划](docs/test-plan.md)、[用例](docs/test-cases.md)、[执行索引](docs/test-evidence.md)、[报告](docs/test-report.md)、[威胁工作表](docs/threatmodel.md)和[部署手册](docs/deployment.md) |

## 内容标注方式

本项目按功能和文档集中标注 AI 辅助内容。上表列出各工具参与的工作及对应文件，目录链接用于定位相关模块，未逐行标注。
