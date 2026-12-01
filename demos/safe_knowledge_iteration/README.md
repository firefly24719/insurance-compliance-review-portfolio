# 个人反馈与公共知识版本

根目录运行：`python -m demos.safe_knowledge_iteration`。

store.py管理全新SQLite。personal只按owner和相同规范化查询参与评分；public_candidate留在待审区，reviewer批准后由operator生成版本。评测由服务内部计算3条合成留出查询，并绑定版本哈希。publish必须通过守卫，rollback只允许已发布祖先版本。

查询结果而不只是状态字段会随活动版本变更。没有模型学习、GPU、网络或生产身份认证。评分为字符集合Jaccard加显式权重，完整演示由demos/scenarios.py中的iteration_demo执行。
