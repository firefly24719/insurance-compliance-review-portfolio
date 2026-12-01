# 数据与公开法规来源

- source_document.html / source_list.html：本次手工合成的HTML，非监管网站下载。
- seed_cases.json：3条合成检索案例，bias均为0。
- holdout.json：3条作者合成并标注的公开留出查询，与公共反馈输入分开。不是人工专家测试集。
- demos/legal_evidence_extractor/fixtures/：保留Round 1合成文本及法规样例。

法规样例从[市场监管总局公开的《中华人民共和国保险法》2015修正版](https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/bgt/art/2023/art_4c715a53f3d4402c89f62ae77809f638.html)核对，核对日期2026-12-01：第86条整条、第131条第4项、第170条第1项。未下载整个法规库。版本固定，非现行效力承诺。

第131条第4项摘录对应官方页面中的“给予或者承诺给予投保人、被保险人或者受益人保险合同约定以外的利益”。示例仅用于条项匹配演示，不构成对具体案件的法律适用意见。

模拟URL中的portfolio-fixture路径是虚构文书定位标识，**未访问、未下载、未证实存在**。所有URLDoc的network_verified均为false。
