"""F1 昵称登录：实时判定放 Redis，最终唯一性由 MySQL 唯一索引裁决。

答辩要点：
- 为什么用 SADD 而不是"先 SISMEMBER 再 SADD"？
  因为后者是两个命令，并发时两个请求都会看到"不存在"，导致两个人都抢到同一个昵称。
  SADD 是单条原子命令，返回 1 表示抢到了，返回 0 表示已存在。
- 为什么还要往 MySQL users 表插一行？
  因为 Redis 断电/被清空会丢数据，MySQL 才是权威库；唯一索引是最终裁决。
"""
import secrets
import time

import pymysql

from .. import config, db, keys, redis_client


class NicknameTaken(Exception):
    pass


def login(nickname: str, ip: str) -> str:
    """抢占昵称、落库、签发令牌。成功返回 token，失败抛 NicknameTaken。"""
    nickname = (nickname or "").strip()
    if not 1 <= len(nickname) <= 32:
        raise ValueError("昵称需为 1 至 32 位字符")

    r = redis_client.get_redis()

    # 1) 原子占位：一条命令完成"判断 + 写入"
    if r.sadd(keys.NICKNAMES, nickname) != 1:
        raise NicknameTaken("昵称已被占用，请换一个")

    # 2) 权威库落账号；唯一索引是最终防线
    conn = db.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO users (nickname, last_login_at) VALUES (%s, NOW())",
                (nickname,),
            )
        conn.commit()
    except pymysql.err.IntegrityError:
        conn.rollback()
        # MySQL 说重名，说明 Redis 集合与库不一致（例如 Redis 曾被清空后未重建）
        r.srem(keys.NICKNAMES, nickname)
        raise NicknameTaken("昵称已被占用，请换一个")
    finally:
        conn.close()

    # 3) 会话令牌存 Redis，带 30 分钟过期；Cookie 里只放这个随机串
    token = secrets.token_urlsafe(24)
    r.set(keys.token_key(token), nickname, ex=config.SESSION_TTL)

    # 4) 在线状态与活跃时间是易失状态，只放 Redis
    r.sadd(keys.ONLINE, nickname)
    r.hset(keys.ACTIVE, nickname, int(time.time()))

    # 5) 登录审计落 MySQL
    conn = db.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO audit_log (nickname, action, ip) VALUES (%s, 'login', %s)",
                (nickname, ip or ""),
            )
        conn.commit()
    finally:
        conn.close()

    return token


def resolve_nickname(token: str | None) -> str | None:
    """F2 用：Cookie 里的令牌换昵称；没有或过期返回 None。"""
    if not token:
        return None
    return redis_client.get_redis().get(keys.token_key(token))


def touch(token: str | None) -> None:
    """每次请求刷新令牌 TTL，实现"30 分钟无操作才重新登录"。"""
    if token:
        redis_client.get_redis().expire(keys.token_key(token), config.SESSION_TTL)
