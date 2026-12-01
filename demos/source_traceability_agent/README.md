# 来源代理与证据关系库

根目录运行：`python -m demos.source_traceability_agent`。

agent.py只读本地fixture；official_domain是URL形态判定，network_verified固定为false。HTML正文提取后核对预期当事人/文号，计算SHA256，按PASS/REVIEW/FAIL分流。

adapt调用法律抽取器，knowledge.py将可接受结果写入新SQLite；relations实际执行案例、来源、证据、条文与法规JOIN。没有用JSON假装数据库输出。SHA256针对提取正文，偏移也针对这一正文。
