# 本地知识库目录

将私域知识文件放在本目录后,调用 `/api/kb/reindex` 重建索引即可被行程规划使用。

建议结构:

- `city_guides/`: 城市玩法与内部经验
- `policies/`: 差旅制度、预算规则
- `suppliers/`: 合作酒店、地接资源
- `emergency/`: 紧急联系人、医疗资源

支持格式: `.md`, `.txt`, `.json`, `.csv`

请求 `/api/trip/plan` 时默认启用本地知识库增强:

- `use_private_kb`: 是否启用,默认 `true`
- `kb_scope`: 限定检索目录,如 `["city_guides", "policies"]`
