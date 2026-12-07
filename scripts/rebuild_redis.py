"""Redis 被清空后的重建脚本：python scripts/rebuild_redis.py

只重建"可重建"的数据：昵称集合 + 最近 200 条热消息。
令牌和在线状态不可重建，重建后需要重新登录。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import db, keys, redis_client  # noqa: E402
from src.services.chat import _pack  # noqa: E402


def main():
    r = redis_client.get_redis()
    conn = db.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT nickname FROM users")
            nicknames = [row["nickname"] for row in cur.fetchall()]
            cur.execute(
                "SELECT idempotency_key, nickname, content, sent_at "
                "FROM messages ORDER BY id DESC LIMIT 200"
            )
            rows = cur.fetchall()
    finally:
        conn.close()

    r.delete(keys.NICKNAMES)
    for nick in nicknames:
        r.sadd(keys.NICKNAMES, nick)

    r.delete(keys.HOT_MESSAGES)
    for row in reversed(rows):
        r.lpush(keys.HOT_MESSAGES, _pack({
            "key": row["idempotency_key"],
            "nickname": row["nickname"],
            "content": row["content"],
            "sent_at": row["sent_at"].strftime("%Y-%m-%d %H:%M:%S"),
        }))

    print(f"[OK] 重建昵称 {len(nicknames)} 个，热消息 {len(rows)} 条")
    print("[提示] 令牌与在线状态不可重建，请重新登录")


if __name__ == "__main__":
    main()
