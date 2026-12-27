# 中文敏感词表

[zh.tsv](zh.tsv) 随项目发布，扫描时完全离线。词条来自 [Konsheng/Sensitive-lexicon 的固定版本](https://github.com/konsheng/Sensitive-lexicon/tree/68a595fb24d31bd9f882c081b4252443a69ac57b/Vocabulary)，采用 [MIT 许可](LICENSE)。上游版权归 Konsheng 所有。本项目筛选、规范化、去重并重新划分类别。

| 接口键 | 条数 | 上游文件和筛选方向 |
| --- | ---: | --- |
| `lexicon_cheating` | 10 | 广告类型、民生词库、补充词库中的代写和售卖答案等短语 |
| `lexicon_fraud` | 15 | 同上，涉及代开发票、非法金融和博彩招揽等 |
| `lexicon_weapons` | 140 | 涉枪涉爆中的器械交易类短语 |
| `lexicon_adult` | 12 | 色情类型、色情词库中的成人内容招揽等短语 |

只保留 4–16 个汉字的选定短语，剔除“网络”“招聘”等容易出现在普通文档中的词。初版共 177 条，UTF-8、LF 的 SHA-256 为 `a7c186aa304b6b1f72be293943c68c0222dcb7183ce62fddb20660df9734e39d`。

## 匹配与维护

每行由类别、制表符和短语组成。类别为 cheating、fraud、weapons 或 adult。[Policy](../policy.py) 对文件名和正文做规范化匹配。默认动作是 `private`，只记录类别和次数，重叠词可能分别计数。

- 运维后台添加同名启用关键词可覆盖内置动作，命中改记 `rule_编号`。停用这条覆盖规则会恢复内置动作。允许特定语境时使用例外短语，例如“抵制代写论文”，同一文档里其他位置的“代写论文”仍会命中。
- 更新时记录上游提交号，核对授权，筛除容易误报的词，再按原格式更新词表和版本记录。
- 替换词表后重启 Web 进程并重新运行扫描任务。词表摘要参与策略版本，旧结果需复检。验证见 [中文策略与扫描测试](../../tests/test_chinese_content.py)。
