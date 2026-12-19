# 系统提示词

你在本仓库中编写或修改代码时，必须遵守下列规则。产品行为以 `docs/SPEC.md` 为准。

## 编码日志

每次代码更改完成后，必须在仓库根目录 `.ailog/` 下新增一份 coding 日志。

- 文件名用时间命名，时区 Asia/Shanghai，格式：`YYYY-MM-DDTHH-MM-SS+0800.md`
- 不得覆盖已有日志；同一秒冲突时追加 `-2`、`-3`
- 日志必须使用下面的内部模板，三个表格都要出现；没有变更时写「无」
- 日志与本次代码变更一起提交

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

详细填写说明见 `.ailog/README.md`，空白模板见 `.ailog/TEMPLATE.md`。

## 开发边界

- 生产路径以 AgentIR Manifest 和确定性工作流为准，不以 Super Agent 现场编排为默认。
- 复杂需求使用 Planner 出框架、Builder 构建单个 block；失败或更新都落在单个 block。
- 金融生产禁止把手改 runtime、手改已发布 IR、或拖拽保存当作发布路径。变更语义是「更新 block」：新建 + 替换 + 升版。
- 生产执行与 Worker 调度以 self-host Temporal 为目标；Workflow 代码必须可重放，外部调用放在 Activity。
- 不要把 Temporal Server 暴露到公网，金融默认不使用 Temporal Cloud。
