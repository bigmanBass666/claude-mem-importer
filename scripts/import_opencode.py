#!/usr/bin/env python3
"""
OpenCode 聊天记录导入 claude-mem
基于 opencode.db (SQLite)，直接写入 SQLite

数据源: ~/.local/share/opencode/opencode.db
目标: ~/.claude-mem/claude-mem.db
"""

import sqlite3
import json
import os
import re
import hashlib
import uuid
from datetime import datetime, timezone
from collections import Counter

# 配置
OPENCODE_DB = os.path.expanduser(r"~\.local\share\opencode\opencode.db")
CLAUDE_MEM_DB = os.path.expanduser(r"~\.claude-mem\claude-mem.db")

# 自动生成的标题（过滤掉）
AUTO_TITLES = {
    "开始", "Review Code Changes", "Read Code Review Diffs",
    "分析重构问题", "你好", "Untitled", "",
}

# Observation 类型关键词
TYPE_KEYWORDS = {
    "bugfix": ["修复", "fix", "bug", "error", "解决", "问题", "错误", "异常", "crash"],
    "feature": ["创建", "新增", "实现", "create", "implement", "添加", "开发", "构建"],
    "refactor": ["重构", "优化", "refactor", "改进", "整理", "clean"],
    "decision": ["选择", "决定", "方案", "架构", "architecture", "decision", "采用"],
    "discovery": ["发现", "了解", "学习", "原来", "learn", "研究", "调研", "探索"],
}


def content_hash(memory_session_id, title, narrative):
    """计算 content_hash"""
    raw = f"{memory_session_id or ''}\x00{title or ''}\x00{narrative or ''}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def path_to_project_name(path):
    """从工作区路径提取项目名"""
    if not path:
        return None
    parts = path.replace("\\", "/").rstrip("/").split("/")
    skip = {"test", "working", "code", "programming_projects", "installations"}
    for part in reversed(parts):
        if part.lower() not in skip and part:
            return part
    return None


def infer_observation_type(user_msg, assistant_reply):
    """推断 observation 类型"""
    combined = (user_msg + " " + assistant_reply).lower()
    scores = {}
    for obs_type, keywords in TYPE_KEYWORDS.items():
        scores[obs_type] = sum(1 for kw in keywords if kw in combined)

    if max(scores.values()) > 0:
        return max(scores, key=scores.get)
    return "change"


def summarize_reply(reply, max_len=200):
    """生成回复摘要"""
    if not reply:
        return ""
    lines = reply.split("\n")
    for line in lines:
        line = line.strip()
        if line and not line.startswith("#") and not line.startswith("```"):
            return line[:max_len]
    return reply[:max_len]


def main():
    import argparse
    parser = argparse.ArgumentParser(description="OpenCode 聊天记录导入 claude-mem")
    parser.add_argument("--dry-run", action="store_true", help="只分析不导入")
    parser.add_argument("--source", type=str, default=OPENCODE_DB, help="源数据库路径")
    parser.add_argument("--db", type=str, default=CLAUDE_MEM_DB, help="目标数据库路径")
    args = parser.parse_args()

    # Phase 0: 预检
    print("=== Phase 0: 预检 ===")
    if not os.path.exists(args.source):
        print(f"错误: 源数据库不存在: {args.source}")
        return

    print(f"源数据库: {args.source}")
    print(f"目标数据库: {args.db}")

    # Phase 1: 数据加载
    print("\n=== Phase 1: 数据加载 ===")
    src_conn = sqlite3.connect(args.source)
    src_cursor = src_conn.cursor()

    # 加载项目
    src_cursor.execute("SELECT id, worktree, name FROM project")
    projects = {row[0]: {"worktree": row[1], "name": row[2]} for row in src_cursor.fetchall()}
    print(f"加载 {len(projects)} 个项目")

    # 加载会话
    src_cursor.execute("""
        SELECT id, project_id, title, time_created, time_updated,
               agent, model, tokens_input, tokens_output
        FROM session
        ORDER BY time_created DESC
    """)
    sessions = src_cursor.fetchall()
    print(f"加载 {len(sessions)} 个会话")

    # 加载消息和 parts
    src_cursor.execute("""
        SELECT m.id, m.session_id, m.time_created, m.data,
               GROUP_CONCAT(p.data, '|||SEPARATOR|||') as parts_data
        FROM message m
        LEFT JOIN part p ON m.id = p.message_id
        GROUP BY m.id
        ORDER BY m.time_created ASC
    """)
    messages_with_parts = src_cursor.fetchall()
    print(f"加载 {len(messages_with_parts)} 条消息")

    # Phase 2-4: 处理每个会话
    print("\n=== Phase 2-4: 处理会话 ===")

    dst_conn = sqlite3.connect(args.db)
    dst_cursor = dst_conn.cursor()

    # Phase 0: 清理旧数据
    if not args.dry_run:
        print("清理旧 opencode 数据...")
        dst_cursor.execute("DELETE FROM observations WHERE memory_session_id IN (SELECT memory_session_id FROM sdk_sessions WHERE platform_source='opencode')")
        deleted_obs = dst_cursor.rowcount
        dst_cursor.execute("DELETE FROM user_prompts WHERE content_session_id IN (SELECT content_session_id FROM sdk_sessions WHERE platform_source='opencode')")
        deleted_prompts = dst_cursor.rowcount
        dst_cursor.execute("DELETE FROM sdk_sessions WHERE platform_source='opencode'")
        deleted_sessions = dst_cursor.rowcount
        print(f"  删除: {deleted_sessions} sessions, {deleted_obs} observations, {deleted_prompts} user_prompts")

    # 按 session_id 分组消息
    session_messages = {}
    for msg_id, session_id, time_created, data, parts_data in messages_with_parts:
        if session_id not in session_messages:
            session_messages[session_id] = []
        session_messages[session_id].append({
            "id": msg_id,
            "time_created": time_created,
            "data": json.loads(data) if data else {},
            "parts": [json.loads(p) for p in parts_data.split("|||SEPARATOR|||")] if parts_data else []
        })

    # 统计
    total_sessions = 0
    total_obs = 0
    total_prompts = 0

    for session in sessions:
        session_id, project_id, title, time_created, time_updated, agent, model, tokens_in, tokens_out = session

        # 获取项目信息
        project_info = projects.get(project_id, {})
        worktree = project_info.get("worktree", "")
        project_name = path_to_project_name(worktree) or f"project-{project_id[:8]}"

        # 获取消息
        messages = session_messages.get(session_id, [])
        if not messages:
            continue

        # 生成 memory_session_id
        memory_sid = str(uuid.uuid4())

        # 时间戳（OpenCode 使用 Unix 毫秒）
        dt_start = datetime.fromtimestamp(time_created / 1000, tz=timezone.utc).isoformat() if time_created else ""
        dt_end = datetime.fromtimestamp(time_updated / 1000, tz=timezone.utc).isoformat() if time_updated else ""

        # 提取首条用户消息作为 user_prompt
        first_user_msg = ""
        for msg in messages:
            if msg["data"].get("role") == "user":
                for part in msg["parts"]:
                    if part.get("type") == "text" and part.get("text"):
                        first_user_msg = part["text"][:500]
                        break
                if first_user_msg:
                    break

        # Phase 2: 创建 session
        if not args.dry_run:
            dst_cursor.execute("""
                INSERT INTO sdk_sessions (content_session_id, memory_session_id, project,
                    platform_source, user_prompt, started_at, started_at_epoch, completed_at,
                    completed_at_epoch, status)
                VALUES (?, ?, ?, 'opencode', ?, ?, ?, ?, ?, 'completed')
            """, (session_id, memory_sid, project_name, first_user_msg,
                  dt_start, time_created, dt_end, time_updated))
        total_sessions += 1

        # Phase 3: 生成 observations（按轮次）
        turns = []
        current_turn = {"user": None, "assistant_replies": []}

        for msg in messages:
            role = msg["data"].get("role", "")
            text = ""
            for part in msg["parts"]:
                if part.get("type") == "text":
                    text += part.get("text", "")

            if role == "user":
                if current_turn["user"] is not None:
                    turns.append(current_turn)
                current_turn = {"user": text, "user_ts": msg["time_created"], "assistant_replies": []}
            elif role == "assistant" and text.strip():
                current_turn["assistant_replies"].append(text)

        if current_turn["user"] is not None:
            turns.append(current_turn)

        # 为每个轮次生成 observation
        for turn in turns:
            user_text = turn.get("user", "")
            assistant_replies = turn.get("assistant_replies", [])
            assistant_text = "\n\n".join(assistant_replies[:3])

            if not user_text or len(user_text.strip()) < 3:
                continue
            if not assistant_text.strip():
                continue

            # 推断类型
            obs_type = infer_observation_type(user_text, assistant_text)

            # 生成 title
            title = user_text[:50].replace("\n", " ").strip()

            # 生成 subtitle
            subtitle = summarize_reply(assistant_text, 100)

            # 生成 narrative
            narrative = f"用户请求: {user_text[:200]}\n\nAI 回复摘要: {subtitle}"

            # 计算 content_hash
            ch = content_hash(memory_sid, title, narrative)

            # 时间戳
            ts = turn.get("user_ts", time_created)
            dt = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).isoformat() if ts else dt_start

            if not args.dry_run:
                dst_cursor.execute("""
                    INSERT INTO observations (memory_session_id, project, type, title, subtitle,
                        narrative, content_hash, created_at, created_at_epoch)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (memory_sid, project_name, obs_type, title, subtitle,
                      narrative, ch, dt, ts))
            total_obs += 1

        # Phase 4: 写入 user_prompts
        prompt_num = 0
        for msg in messages:
            if msg["data"].get("role") == "user":
                text = ""
                for part in msg["parts"]:
                    if part.get("type") == "text":
                        text += part.get("text", "")
                if text and len(text.strip()) >= 3:
                    prompt_num += 1
                    ts = msg["time_created"]
                    dt = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).isoformat() if ts else dt_start

                    if not args.dry_run:
                        dst_cursor.execute("""
                            INSERT INTO user_prompts (content_session_id, prompt_number,
                                prompt_text, created_at, created_at_epoch)
                            VALUES (?, ?, ?, ?, ?)
                        """, (session_id, prompt_num, text[:2000], dt, ts))
                    total_prompts += 1

    # Phase 5: 验证
    print("\n=== Phase 5: 验证 ===")

    if not args.dry_run:
        # 重建 FTS5
        print("重建 FTS5 索引...")
        dst_cursor.execute("INSERT INTO observations_fts(observations_fts) VALUES('rebuild')")
        dst_cursor.execute("INSERT INTO user_prompts_fts(user_prompts_fts) VALUES('rebuild')")

        dst_conn.commit()

        # 统计验证
        dst_cursor.execute("SELECT COUNT(*) FROM sdk_sessions WHERE platform_source='opencode'")
        db_sessions = dst_cursor.fetchone()[0]
        dst_cursor.execute("SELECT COUNT(*) FROM observations WHERE memory_session_id IN (SELECT memory_session_id FROM sdk_sessions WHERE platform_source='opencode')")
        db_obs = dst_cursor.fetchone()[0]
        dst_cursor.execute("SELECT COUNT(*) FROM user_prompts WHERE content_session_id IN (SELECT content_session_id FROM sdk_sessions WHERE platform_source='opencode')")
        db_prompts = dst_cursor.fetchone()[0]

        print(f"数据库验证:")
        print(f"  Sessions: {db_sessions} (预期 {total_sessions})")
        print(f"  Observations: {db_obs} (预期 {total_obs})")
        print(f"  User Prompts: {db_prompts} (预期 {total_prompts})")

        # 项目名验证
        dst_cursor.execute("SELECT project, COUNT(*) FROM sdk_sessions WHERE platform_source='opencode' GROUP BY project ORDER BY COUNT(*) DESC")
        print(f"\n项目分布:")
        for proj, cnt in dst_cursor.fetchall():
            print(f"  {proj}: {cnt} sessions")

    src_conn.close()
    dst_conn.close()

    print(f"\n=== 完成 ===")
    print(f"处理: {total_sessions} sessions, {total_obs} observations, {total_prompts} user_prompts")
    if args.dry_run:
        print("(dry-run 模式，未写入数据库)")


if __name__ == "__main__":
    main()
