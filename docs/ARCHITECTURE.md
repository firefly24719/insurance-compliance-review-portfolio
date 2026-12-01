# 从材料到证据，从反馈到版本

## 三个模块与输入输出

| 模块 | 输入 | 处理 | 输出 |
|---|---|---|---|
| Legal Evidence Extractor | 合成文本 + 3条公开法规样例 | 名称/条号规范化、精确条项查询、句子边界定位、依据角色规则 | 条文摘录、版本、连续片段、零起始/右开Unicode偏移、matched或review |
| Source Traceability Agent | 本地HTML + 模拟URL + 预期当事人/文号 | 仅解析article，排除script/style/nav；域名白名单、双重关联、SHA256 | URLDoc、PASS/REVIEW/FAIL、适配后的结构化案例 |
| Safe Knowledge Iteration | 合成案例 + 每账号反馈 + 3条留出查询 | Jaccard评分、隔离反馈、审核、快照、服务内评测、发布守卫 | 个人排序、公共版本、发布事件、回退查询结果 |

## 证据库实际关系

```text
sources ── cases ── evidence ── articles ── laws
              正文     片段/起止/角色   条号/正文/出处  名称/版本
```

执行 `python -m demos.source_traceability_agent` 即运行SQLite JOIN，返回两条关系。只有来源PASS且法律字段完全匹配的合成材料允许入库；hash或字符偏移校验失败则拒绝。

原文偏移指 **HTML正文提取后的URLDoc文本**，不是HTML字节位置，也不是浏览器DOM位置。正文哈希同样针对该URLDoc文本。没有对原始网页做真实性认证。

## 反馈评分

```text
base = Jaccard(set(query_chars), set(case_chars)) + versioned_case_bias
personal = sum(current_user_feedback for exact_normalized_query_and_case)
score = base + personal
```

`bias`只用于演示受污染公共候选如何被留出集阻止，正常基准和合格候选均为0。它是被测候选数据的一部分，不是外部传入的验收指标。字符集合忽略语序，明确不是语义检索。

## 公共版本状态

```text
public_candidate → pending_review → reviewer approval → immutable snapshot
                                                        ↓
                                          service-computed holdout evaluation
                                           ↙ failure             success ↘
                                   publish_blocked                 publish
                                                                    ↓
                                                 rollback → released ancestor
```

个人反馈写入账号专属行，不变更任何公共快照。公共候选放在独立表中，审核批准也不会马上变为活动知识。发布需要：评测绑定快照哈希和留出集哈希、候选父版本仍是活动版本、3条留出查询全部命中且不低于父版本。回退是切换实际查询用的快照，不只改变状态标签；个人反馈保留为独立层。

留出集与反馈输入分离，并拒绝把完全相同的留出查询用作公共反馈。本仓库公开整个合成留出集，它不是秘密盲测，不能阻止开发者看见标签或反复调参；这里只验证分离和门禁代码。

## 可信边界

这是本地单进程演示。actor角色是程序内配置，不是身份认证；调用者能操作Python对象或SQLite文件时不在安全隔离保证范围内。没有多租户服务或生产部署承诺。演示不包含大模型、GPU、向量库、LangChain或Neo4j。
