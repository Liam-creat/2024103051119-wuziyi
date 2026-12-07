"""两库对账：python scripts/reconcile.py

输出差异清单，差异为 0 才算恢复成功。不自动修复，只报告。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import db, keys, redis_client  # noqa: E402


def main():
    r = redis_client.get_redis()
    conn = db.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT nickname FROM users")
            db_nicks = {row["nickname"] for row in cur.fetchall()}
            cur.execute(
                "SELECT idempotency_key FROM messages ORDER BY id DESC LIMIT 200"
            )
            db_keys = [row["idempotency_key"] for row in cur.fetchall()]
    finally:
        conn.close()

    redis_nicks = r.smembers(keys.NICKNAMES)
    redis_keys = [
        json.loads(x)["key"] for x in r.lrange(keys.HOT_MESSAGES, 0, -1)
    ]

    nick_diff = db_nicks ^ redis_nicks
    key_diff = set(db_keys) ^ set(redis_keys)

    print(f"MySQL 账号数: {len(db_nicks)} / Redis 昵称集合: {len(redis_nicks)}")
    print(f"MySQL 最近200条: {len(db_keys)} / Redis 热窗口: {len(redis_keys)}")
    print(f"昵称差异: {len(nick_diff)}")
    print(f"热消息差异: {len(key_diff)}")
    if nick_diff or key_diff:
        print("[FAIL] 存在差异，请检查")
        print("昵称差异明细:", sorted(nick_diff))
        print("消息差异明细:", sorted(key_diff))
        sys.exit(1)
    print("[PASS] 两库差异为 0")


if __name__ == "__main__":
    main()
