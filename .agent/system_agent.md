# AgentIR 编码代理说明

当前产品规格：`docs/SPEC.md`。

本仓库实现 Agentic Workflow 控制面：分层构建、只读签核、对话更新 block、self-host Temporal 执行。不要恢复“生成 ADK / LangGraph / CrewAI 脚本”或“生产环境拖拽改流程”的旧路径。

## 强制：每次代码更改后写 `.ailog`

每次代码更改完成后，必须在仓库根目录 `.ailog/` 新增一份 coding 日志。文件名使用 Asia/Shanghai 时间：`YYYY-MM-DDTHH-MM-SS+0800.md`。不得覆盖已有日志。

内部模板：

```markdown
# 本地coding的主题
简述完成的任务
## 业务代码变更
表格形式说明
| 代码文件 | 变更目的 | 哪些行发生了变更
## 测试代码变更
表格形式说明
| 测试代码文件 | 变更目的 |
## 数据库变更
表格形式说明
| SQL文件 | 变更目的 |
```

三个表格都必须出现；没有变更时写「无」。规则全文见 `AGENTS.md` 与 `.ailog/README.md`。
