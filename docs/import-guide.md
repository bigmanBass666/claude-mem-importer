# 多 IDE 导入完整指南

## 架构概览

```
IDE 本地数据库
  → import_<platform>.py (直接写入 SQLite)
  → ~/.claude-mem/claude-mem.db
  → Web UI (localhost:37777)
```

## 支持的 IDE

### Trae

**数据源**：
- 路径: `%APPDATA%\Trae CN\ModularData\ai-agent\database.db`
- 加密: SQLCipher 4
- 解密后导出: `trae_full_data.json`

**导入命令**：
```bash
python scripts/import_trae.py --source /path/to/trae_full_data.json
```

### OpenCode

**数据源**：
- 路径: `~/.local/share/opencode/opencode.db`
- 格式: SQLite (未加密)

**导入命令**：
```bash
python scripts/import_opencode.py
```

## 数据库 Schema

### sdk_sessions (会话表)
| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 自增主键 |
| content_session_id | TEXT UNIQUE | 源平台的 session ID |
| memory_session_id | TEXT UNIQUE | claude-mem 内部分配的 UUID |
| project | TEXT | 项目目录名 |
| platform_source | TEXT | 平台来源 (claude/codex/trae/opencode) |
| user_prompt | TEXT | 首条用户提示 |
| started_at | TEXT | ISO 8601 时间戳 |
| started_at_epoch | INTEGER | Unix 毫秒时间戳 |

### observations (观察表)
| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 自增主键 |
| memory_session_id | TEXT FK | 关联 sdk_sessions |
| project | TEXT | 项目名 |
| type | TEXT | 8 种类型之一 |
| title | TEXT | 简短标题 |
| subtitle | TEXT | 一句话解释 |
| narrative | TEXT | 完整描述 |
| content_hash | TEXT | SHA-256 去重哈希 |

## Observation 类型

| 类型 | 描述 |
|------|------|
| `bugfix` | 修复 bug |
| `feature` | 新功能 |
| `refactor` | 重构 |
| `change` | 通用修改 |
| `discovery` | 学习/发现 |
| `decision` | 架构决策 |
| `security_alert` | 安全问题 |
| `security_note` | 安全相关 |

## content_hash 算法

```python
import hashlib
def content_hash(memory_session_id, title, narrative):
    return hashlib.sha256(
        f"{memory_session_id or ''}\x00{title or ''}\x00{narrative or ''}".encode()
    ).hexdigest()[:16]
```

## 添加新 IDE 的步骤

1. **分析数据源**: 找到聊天记录的存储位置和格式
2. **编写导入脚本**: 参考 `import_opencode.py`
3. **设置 platform_source**: 使用唯一的平台标识
4. **提取关键数据**: 用户消息、时间戳、项目标识
5. **验证**: 在 viewer 中检查数据是否正确显示

## 验证检查清单

- [ ] 所有 session 有有意义的 project 名
- [ ] 所有 observation 的 project 与 session 一致
- [ ] 时间戳在合理范围内（不是导入时间）
- [ ] content_hash 正确计算
- [ ] FTS5 索引包含数据
- [ ] Viewer 显示正确
