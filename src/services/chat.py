"""F3/F4/F5/F6/F7：热消息读写、刷屏判定、在线状态、历史分页。

关键设计：
- 发送请求只写 Redis（热窗口 + 待归档队列），立即返回 —— Write-Behind。
- 读热消息先读 Redis，为空才回源 MySQL 并只回填最近 200 条 —— Cache-Aside。
- 刷屏判定用 SET ... NX EX 一条命令完成"判断 + 占位 + 过期"，不用先查后写。
"""
import hashlib
import json
import time
import uuid
from datetime import datetime

from .. import config, db, keys, redis_client


class SpamBlocked(Exception):
    def __init__(self, seconds: int):
        self.seconds = seconds
        super().__init__(f"120 秒内不要重复发送相同内容，请等待 {seconds} 秒")


def _content_hash(content: str) -> str:
    return hashlib.sha1(content.encode("utf-8")).hexdigest()[:16]


def _pack(msg: dict) -> str:
    return json.dumps(msg, ensure_ascii=False)


def _unpack(raw: str) -> dict:
    return json.loads(raw)


def _backfill_hot() -> None:
    """Redis 热窗口为空时，从 MySQL 最近 200 条回填（不灌全量历史）。"""
    r = redis_client.get_redis()
    conn = db.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT idempotency_key, nickname, content, sent_at "
                "FROM messages ORDER BY id DESC LIMIT 200"
            )
            rows = cur.fetchall()
    finally:
        conn.close()

    r.delete(keys.HOT_MESSAGES)
    # rows 是新->旧；反过来逐条 LPUSH，最终列表头才是最新消息
    for row in reversed(rows):
        r.lpush(keys.HOT_MESSAGES, _pack({
            "key": row["idempotency_key"],
            "nickname": row["nickname"],
            "content": row["content"],
            "sent_at": row["sent_at"].strftime("%Y-%m-%d %H:%M:%S"),
        }))


def recent_messages(limit: int = 20) -> list[dict]:
    r = redis_client.get_redis()
    if not r.exists(keys.HOT_MESSAGES):
        try:
            _backfill_hot()
        except Exception:
            # MySQL 不可用：降级为空首屏，页面上由 system_health 给出提示
            db.mark_down()
            return []
    return [_unpack(x) for x in r.lrange(keys.HOT_MESSAGES, 0, limit - 1)]


def send_message(nickname: str, content: str) -> dict:
    content = (content or "").strip()
    if not content:
        raise ValueError("消息不能为空")
    if len(content) > 500:
        raise ValueError("单条消息不能超过 500 字")

    r = redis_client.get_redis()

    # 原子占位：NX 表示只有 key 不存在时才设置，EX 自动过期
    skey = keys.spam_key(nickname, _content_hash(content))
    if not r.set(skey, "1", ex=config.SPAM_TTL, nx=True):
        ttl = r.ttl(skey)
        raise SpamBlocked(ttl if ttl > 0 else config.SPAM_TTL)

    msg = {
        "key": str(uuid.uuid4()),  # 幂等键，与 MySQL 唯一索引共用同一个值
        "nickname": nickname,
        "content": content,
        "sent_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    packed = _pack(msg)

    # 一次管线执行 4 条命令：写热窗口、控长、放入待归档队列、刷新活跃时间
    pipe = r.pipeline()
    pipe.lpush(keys.HOT_MESSAGES, packed)
    pipe.ltrim(keys.HOT_MESSAGES, 0, config.HOT_WINDOW_SIZE - 1)
    pipe.lpush(keys.PENDING, packed)
    pipe.hset(keys.ACTIVE, nickname, int(time.time()))
    pipe.execute()
    return msg


def online_users() -> list[str]:
    return sorted(redis_client.get_redis().smembers(keys.ONLINE))


def clean_stale_online() -> int:
    """10 分钟无活动视为离线。由归档 Worker 定时调用。"""
    r = redis_client.get_redis()
    now = int(time.time())
    removed = 0
    for nickname, ts in r.hgetall(keys.ACTIVE).items():
        if now - int(ts) > config.OFFLINE_TIMEOUT:
            r.srem(keys.ONLINE, nickname)
            r.hdel(keys.ACTIVE, nickname)
            removed += 1
    return removed


def history(page: int) -> dict:
    """历史消息走 MySQL，不走缓存；每页 20 条。MySQL 不可用时返回空页并降级。"""
    if page < 1:
        page = 1
    empty = {
        "rows": [],
        "page": page,
        "total": 0,
        "has_older": False,
        "has_newer": page > 1,
    }

    conn = None
    try:
        conn = db.get_conn()
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM messages")
            total = cur.fetchone()["n"]
            cur.execute(
                "SELECT idempotency_key, nickname, content, sent_at "
                "FROM messages ORDER BY id DESC LIMIT %s OFFSET %s",
                (config.PAGE_SIZE, (page - 1) * config.PAGE_SIZE),
            )
            rows = cur.fetchall()
    except Exception:
        # 降级：库停了也不让历史页 500，返回空页并让页面提示
        db.mark_down()
        return empty
    finally:
        if conn is not None:
            conn.close()

    return {
        "rows": rows,
        "page": page,
        "total": total,
        "has_older": total > page * config.PAGE_SIZE,
        "has_newer": page > 1,
    }
