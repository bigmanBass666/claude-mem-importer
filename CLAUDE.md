# claude-mem-importer

将多个 IDE 的历史聊天记录批量导入 Claude-Mem 记忆系统。

## 项目目标

为 Claude-Mem 提供多 IDE 数据导入支持，如同官方支持 Claude Code 一样。

## 架构

```
IDE 本地数据库
  → 解密/解析
  → import_<platform>.py (直接写入 SQLite)
  → ~/.claude-mem/claude-mem.db
  → Web UI (localhost:37777)
```

## 核心文件

| 文件 | 说明 |
|------|------|
| `scripts/import_trae.py` | Trae 导入脚本 |
| `scripts/import_opencode.py` | OpenCode 导入脚本 |
| `scripts/base_importer.py` | 共享导入逻辑 |
| `docs/import-guide.md` | 导入完整指南 |
| `docs/add-new-ide.md` | 添加新 IDE 指南 |

## 使用方法

```bash
# 干跑验证
python scripts/import_trae.py --dry-run
python scripts/import_opencode.py --dry-run

# 执行导入
python scripts/import_trae.py
python scripts/import_opencode.py
```

## Git 规范

每完成一次修改，做一次 git 提交。
