"""Redis 客户端：全局一个实例，redis-py 自带连接池。

decode_responses=True 表示取出来的值是 str 而不是 bytes，
否则答辩演示时满屏 b'xxx' 很不好看。
"""
import redis

from . import config

_client = redis.Redis(
    host=config.REDIS_HOST,
    port=config.REDIS_PORT,
    db=config.REDIS_DB,
    decode_responses=True,
    socket_connect_timeout=2,
    protocol=2,  # 本机 Redis 5 只支持 RESP2，显式指定避免警告
)


def get_redis():
    return _client


def ping() -> bool:
    try:
        return _client.ping()
    except Exception:
        return False
