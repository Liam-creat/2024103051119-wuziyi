"""归档 Worker：把 Redis 待归档队列里的消息批量、幂等地写入 MySQL。

运行：python scripts/archiver.py
这是"写后异步落库 Write-Behind"的另一半；不启动它，消息只留在 Redis 热窗口。
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import db, keys, redis_client  # noqa: E402


def archive_one(r, conn, raw: str) -> bool:
    msg = json.loads(raw)
    with conn.cursor() as cur:
        # execute 的返回值就是受影响行数，在 with 块内取，避免依赖已关闭的游标
        affected = cur.execute(
            "INSERT IGNORE INTO messages (idempotency_key, nickname, content, sent_at) "
            "VALUES (%s, %s, %s, %s)",
            (msg["key"], msg["nickname"], msg["content"], msg["sent_at"]),
        )
    conn.commit()
    return affected == 1


def main():
    r = redis_client.get_redis()
    conn = db.get_conn()
    last_cleanup = time.time()
    print("[Worker] 已启动，等待归档消息 ...", flush=True)
    try:
        while True:
            item = r.brpop(keys.PENDING, timeout=1)
            if item is None:
                if time.time() - last_cleanup > 30:
                    from src.services.chat import clean_stale_online
                    n = clean_stale_online()
                    if n:
                        print(f"[Worker] 清理离线用户 {n} 人", flush=True)
                    last_cleanup = time.time()
                continue
            _, raw = item
            try:
                inserted = archive_one(r, conn, raw)
                print(f"[Worker] 归档一条 {'成功' if inserted else '重复已忽略'}", flush=True)
            except Exception as exc:
                conn.rollback()
                r.lpush(keys.PENDING, raw)  # 失败放回队列，等待重试
                print(f"[Worker] 归档失败，已放回队列: {exc}", flush=True)
                time.sleep(1)
    except KeyboardInterrupt:
        print("\n[Worker] 已停止")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
