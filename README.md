# claude-mem-importer

将多个 IDE 的历史聊天记录批量导入 [claude-mem](https://github.com/thedotmack/claude-mem) 记忆系统。

## 支持的 IDE

| IDE | 数据源 | 状态 |
|-----|--------|------|
| **Trae** | database.db (SQLCipher 加密) | ✅ 完整支持 |
| **OpenCode** | opencode.db (SQLite) | ✅ 完整支持 |
| **Codex** | 待实现 | 🔧 规划中 |

## 功能

- 从多个 IDE 的本地数据库提取完整对话
- 自动推断项目名、精确时间戳、observation 类型分类
- 支持批量导入和增量更新
- 导入后可在 claude-mem Web UI 中按平台浏览

## 快速开始

```bash
# Trae 导入
python scripts/import_trae.py

# OpenCode 导入
python scripts/import_opencode.py

# 查看结果
# http://localhost:37777 → 点击 Trae/OpenCode 标签
```

## 文档

- [导入完整指南](docs/import-guide.md) — 架构、schema、踩坑总结
- [添加新 IDE](docs/add-new-ide.md) — 如何添加新的 IDE 支持

## 许可

MIT
