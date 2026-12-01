# 保鉴智审 · Insurance Compliance Review Portfolio

**个人技术作品集｜法律知识工程、来源追溯与安全知识迭代**

本仓库展示围绕保险合规审查问题构建的三个独立、可运行的 Python/SQLite 演示。重点不是复刻完整竞赛产品，而是把法律依据、原文证据、来源可信度、用户反馈和知识版本管理拆成可检查的工程机制。

## 项目背景与个人角色

原竞赛项目“保鉴智审”获第五届中国研究生金融科技创新大赛全国二等奖（团队）。本人在团队中担任队长、法律知识层负责人和决赛答辩人，主要负责法律知识层、案例—法规关系及证据/来源治理，参与法律字段接入、人工复核、跨模块协调与交付验收。

本仓库是围绕相关问题独立重建的技术演示，**不是竞赛产品源码，也不是原产品的完整复现**。安全知识迭代模块是对个人/公共反馈治理概念的通用独立实现，不复现竞赛产品的生产代码、模型、参数或数据。团队模型、完整产品工程、原始语料及内部数据库属于团队协作成果，不在本仓库中。当前演示由 AI 辅助开发；本人负责问题定义、范围与验收要求，并应能够解释实现逻辑和技术取舍。

## 获奖证明

![第五届中国研究生金融科技创新大赛二等奖证书节选](assets/award_excerpt.png)

*获奖证书脱敏展示件：保留证书整体版式、本人姓名、作品名称、奖项、颁发机构、印章、日期及官方验真二维码；其他团队成员姓名、指导教师姓名和证书编号作明确的局部遮盖。二维码指向赛事官方验真页面；扫码后的具体展示内容以主办方页面为准，本次未能独立核验其返回字段。完整原件由本人留存。*

## 三个可运行模块

| 模块 | 要解决的问题 | 实现机制 | 示例输出 |
|---|---|---|---|
| Legal Evidence Extractor | 条号命中不等于证据有效 | 法规名称/条号规范化、条项精确匹配、连续原文片段、依据角色与复核状态 | [法律字段 JSON](examples/legal_output.json) |
| Source Traceability Agent | 官方域名不等于正文属于该案件 | 本地 HTML fixture、主体/文号核对、正文 SHA256、URLDoc、PASS/REVIEW/FAIL、SQLite 关系查询 | [来源到证据链 JSON](examples/source_pipeline.json) |
| Safe Knowledge Iteration | 个人反馈不能污染公共知识 | 账号隔离、公共候选审核、候选快照、留出集发布守卫、发布与回退 | [反馈与版本事件 JSON](examples/safe_iteration.json) |

所有处罚文本、网页和账号均为合成 fixture；法规样例来自公开法规并注明来源。来源代理不发起网络请求，样例 URL 不代表真实监管网页已被抓取或验证。

## 快速运行

要求 Python **3.10+**，仅使用标准库，无需安装第三方依赖。在仓库根目录运行：

```bash
python run_all.py
python verify_delivery.py
```

也可单独运行：

```bash
python -m demos.legal_evidence_extractor
python -m demos.source_traceability_agent
python -m demos.safe_knowledge_iteration
python -m unittest discover -s tests -v
python -m compileall -q demos tests run_all.py
```

本地验证快照：**24 tests，0 failures，0 errors**。测试覆盖合成机制，不代表生产准确率、法律判断正确率或真实检索性能。详见 [VALIDATION.md](docs/VALIDATION.md)。

## 可以实际观察到的机制

- **来源与证据链：** 合成 HTML → URLDoc → 法律字段抽取 → SQLite 中的案例、法规、条文、证据和来源 JOIN。
- **个人化隔离：** 用户 A 的反馈只改变 A 的指定查询排序；用户 B 的排序不变；关闭个人化后 A 恢复公共排序。
- **公共知识治理：** 未审核候选不能进入公共版本；未通过留出集门禁的候选不能发布；成功发布后可回退至既有版本，并恢复实际查询结果。

反馈评分使用字符集合 Jaccard 与显式反馈权重，是可解释的演示规则，不是语义检索或神经排序模型。

![业务与技术数据流](assets/architecture.svg)

![实际运行结果摘要](assets/demo_results/summary.svg)

## 贡献边界与复现说明

- [个人贡献与团队成果边界](docs/PERSONAL_CONTRIBUTIONS.md)
- [公开版贡献证据矩阵](docs/PROJECT_EVIDENCE.md)
- [架构与数据流](docs/ARCHITECTURE.md)
- [技术面试讲解](docs/INTERVIEW_NOTES.md)
- [运行验证与已知限制](docs/VALIDATION.md)
- [公开法规及合成数据来源](fixtures/PUBLIC_SOURCES.md)

本仓库不包含真实赛题数据、真实处罚案例、内部案例—法条映射、团队源码、内部数据库、运行日志、模型权重、凭据或团队成员的独立个人资料。获奖证书展示件保留本人姓名与官方验真二维码；其他团队成员姓名、指导教师姓名和证书编号在图片中作局部遮盖。二维码保留用于官方核验；扫码页面的实际展示字段由主办方平台决定，本次未能独立核验。历史项目成果仅作必要的定性背景说明，不公开内部数据规模、阶段统计或原始证据台账。

## 使用与许可

本仓库用于个人技术展示。当前未附加开源许可证；公开可见不等于授予复制、修改或再分发许可。需要复用代码时，请先联系作者取得许可。
