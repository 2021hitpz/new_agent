#!/usr/bin/env python
"""E2E 测试：使用 MockProvider 验证完整 Agent Loop 闭环。

流程：
1. 在 Worker 工作区写一个测试文件
2. POST /sessions/{key}/send → MockProvider 第 1 轮返回 tool_call(ls)
3. SM dispatch_tool → core-tool-server /tools/invoke → Worker /fs/list
4. core-tool-server 回调 SM /tool-result → DECR counter → 第 2 轮 LLM
5. MockProvider 第 2 轮返回最终文本 → session 回到 idle
6. 验证 messages 表的消息序列
"""
import asyncio
import json
import sys
import time

import httpx

SM_URL = "http://127.0.0.1:28081"
AM_URL = "http://127.0.0.1:28080"
WORKER_URL = "http://127.0.0.1:28082"
CTS_URL = "http://127.0.0.1:38083"
SESSION_KEY = "c27205608970a76c"


async def main():
    async with httpx.AsyncClient(timeout=30.0) as client:
        # 1. 在 Worker 写测试文件
        print("=== 步骤 1: 写测试文件到 Worker ===")
        resp = await client.post(
            f"{WORKER_URL}/fs/write",
            json={"path": "e2e_test_marker.txt", "content": "e2e test file\n"},
        )
        print(f"  fs/write status={resp.status_code} body={resp.text[:100]}")
        assert resp.status_code == 200, "写入测试文件失败"

        # 2. 发送消息
        print("\n=== 步骤 2: POST /send ===")
        resp = await client.post(
            f"{SM_URL}/api/v1/sessions/{SESSION_KEY}/send",
            json={"content": "列出当前目录文件", "source": "send"},
        )
        try:
            body = resp.json()
        except Exception:
            body = resp.text[:200]
        print(f"  send status={resp.status_code} body={body}")
        assert resp.status_code == 200, "发送消息失败"

        # 3. 轮询 session 状态直到 idle
        print("\n=== 步骤 3: 等待 Agent Loop 完成 ===")
        max_wait = 15
        for i in range(max_wait):
            await asyncio.sleep(1)
            # 查 session 状态（通过 AM）
            resp = await client.get(
                f"{AM_URL}/api/v1/sessions/{SESSION_KEY}"
            )
            if resp.status_code != 200:
                print(f"  [{i}s] AM 查询失败: {resp.status_code}")
                continue
            sdata = resp.json()
            status = sdata.get("status", "?")
            print(f"  [{i+1}s] session status = {status}")
            if status == "idle":
                print("  ✓ Agent Loop 完成")
                break
        else:
            print(f"  ✗ 超时 {max_wait}s 未完成")
            # 继续查看 messages

        # 4. 查看消息历史
        print("\n=== 步骤 4: 检查消息历史 ===")
        resp = await client.get(
            f"{SM_URL}/api/v1/sessions/{SESSION_KEY}/messages"
        )
        if resp.status_code != 200:
            print(f"  查询消息失败: {resp.status_code} {resp.text[:200]}")
            # 直接查 DB
            import sqlite3
            conn = sqlite3.connect("loop_agent.db")
            c = conn.cursor()
            c.execute(
                "SELECT seq, role, content, tool_calls_json, tool_call_id "
                "FROM messages WHERE session_key=? ORDER BY seq",
                (SESSION_KEY,),
            )
            msgs = c.fetchall()
            conn.close()
        else:
            msgs_raw = resp.json().get("messages", [])
            msgs = [
                (m.get("seq"), m.get("role"), m.get("content"),
                 m.get("tool_calls_json"), m.get("tool_call_id"))
                for m in msgs_raw
            ]

        print(f"  消息总数: {len(msgs)}")
        for seq, role, content, tc_json, tc_id in msgs:
            tc_str = ""
            if tc_json:
                try:
                    tcs = json.loads(tc_json) if isinstance(tc_json, str) else tc_json
                    names = [t.get("function", {}).get("name", "?") for t in tcs]
                    tc_str = f" tool_calls={names}"
                except Exception:
                    pass
            if tc_id:
                tc_str += f" tool_call_id={tc_id}"
            preview = (content or "")[:80].replace("\n", "\\n")
            print(f"  seq={seq} role={role}{tc_str}")
            if preview:
                print(f"    content: {preview}")

        # 5. 验证消息序列
        print("\n=== 步骤 5: 验证消息序列 ===")
        roles = [m[1] for m in msgs]
        print(f"  角色序列: {roles}")

        ok = True
        # 期望: user → assistant(with tool_call) → tool → assistant(final)
        if len(msgs) < 4:
            print(f"  ✗ 消息数不足: {len(msgs)} < 4")
            ok = False
        else:
            if msgs[0][1] != "user":
                print(f"  ✗ 第 1 条不是 user: {msgs[0][1]}")
                ok = False
            if msgs[1][1] != "assistant":
                print(f"  ✗ 第 2 条不是 assistant: {msgs[1][1]}")
                ok = False
            # 第 2 条应有 tool_calls
            tc = msgs[1][3]
            if tc:
                tcs = json.loads(tc) if isinstance(tc, str) else tc
                names = [t.get("function", {}).get("name", "") for t in tcs]
                if "ls" not in names:
                    print(f"  ✗ assistant 未调用 ls: {names}")
                    ok = False
                else:
                    print(f"  ✓ assistant 调用了工具: {names}")
            if msgs[2][1] != "tool":
                print(f"  ✗ 第 3 条不是 tool: {msgs[2][1]}")
                ok = False
            else:
                tool_content = msgs[2][2] or ""
                if "e2e_test_marker" in tool_content:
                    print(f"  ✓ tool 结果包含测试文件名")
                else:
                    print(f"  ? tool 结果未包含测试文件名: {tool_content[:80]}")
            if msgs[3][1] != "assistant":
                print(f"  ✗ 第 4 条不是 assistant: {msgs[3][1]}")
                ok = False
            else:
                final_text = msgs[3][2] or ""
                if "文件列表" in final_text or "mock" in final_text.lower():
                    print(f"  ✓ 最终 assistant 回复: {final_text[:80]}")

        print(f"\n{'='*50}")
        print(f"结果: {'✓ 通过' if ok else '✗ 失败'}")
        print(f"{'='*50}")
        return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
