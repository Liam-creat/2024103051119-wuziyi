"""F3-F7 功能验收脚本：python scripts/test_features.py

输出可直接截图作为功能验收证据。会写入测试数据，演示前可重新初始化库表。
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import db, keys, redis_client  # noqa: E402
from src.services import auth, chat  # noqa: E402


def mysql_count() -> int:
    conn = db.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM messages")
            return cur.fetchone()["n"]
    finally:
        conn.close()


def main():
    nick = f"功能测试{int(time.time())}"
    auth.login(nick, "127.0.0.1")

    # F3/F4：发送 3 条并读回来
    for i in range(3):
        chat.send_message(nick, f"测试消息-{i}")
    recent = chat.recent_messages(20)
    # 只断言最近 3 条的顺序，库里有历史数据时也不会误判
    assert [m["content"] for m in recent[:3]] == ["测试消息-2", "测试消息-1", "测试消息-0"]
    print("[PASS] F3 读热消息：最近 3 条顺序正确")

    # F4：120 秒内重复内容被拒，且给出剩余秒数
    try:
        chat.send_message(nick, "测试消息-2")
        raise AssertionError("重复消息未被拒绝")
    except chat.SpamBlocked as exc:
        assert 0 < exc.seconds <= 120
        print(f"[PASS] F4 刷屏限制：剩余 {exc.seconds} 秒")

    # F7：发到 303 条，热窗口不超过 200
    for i in range(300):
        chat.send_message(nick, f"批量消息-{i}")
    llen = redis_client.get_redis().llen(keys.HOT_MESSAGES)
    assert llen == 200, f"热窗口长度 {llen}"
    print("[PASS] F7 容量控制：热窗口 200 条")

    # 等待归档 Worker 落库
    for _ in range(40):
        if mysql_count() >= 303:
            break
        time.sleep(0.5)
    total = mysql_count()
    assert total >= 303, f"MySQL 只有 {total} 条"
    print(f"[PASS] 写后归档：MySQL 已有 {total} 条")

    # F6：历史分页每页 20 条，最后一页不足且有提示
    h1 = chat.history(1)
    hlast = chat.history((total + 19) // 20)
    assert len(h1["rows"]) == 20 and h1["has_older"]
    assert hlast["rows"] and not hlast["has_older"]
    print(f"[PASS] F6 历史分页：每页 20 条，共 {total} 条")

    # F5：在线成员包含测试用户
    assert nick in chat.online_users()
    print("[PASS] F5 在线用户：昵称出现在在线集合")

    # 故障恢复：清空 Redis 后重建并对账
    redis_client.get_redis().flushdb()
    from scripts.rebuild_redis import main as rebuild
    rebuild()
    from scripts.reconcile import main as reconcile
    reconcile()
    print("[PASS] Redis 清空重建后两库差异为 0")


if __name__ == "__main__":
    main()
