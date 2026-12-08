"""MySQL 连接工厂：每次操作拿一个新连接，用完就关。

小白提示：这里没有用连接池，是为了让代码简单、答辩好讲。
真正项目里会用连接池，但课程作业优先保证"能解释清楚"。
"""
import time

import pymysql
from pymysql.cursors import DictCursor

from . import config


_UNSET = object()

# 健康状态缓存：避免每个请求都去 ping 一次 MySQL。
# MySQL 不可用时要靠它走"降级放行"，而不是让页面直接 500。
_health = {"checked_at": 0.0, "ok": True}


def available(ttl: float = 2.0) -> bool:
    """判断 MySQL 当前是否可用，结果缓存 ttl 秒。

    降级演示：停掉 MySQL 后，页面不会崩，而是提示"数据库暂不可用"。
    """
    now = time.time()
    if now - _health["checked_at"] > ttl:
        _health["ok"] = ping()
        _health["checked_at"] = now
    return _health["ok"]


def mark_down() -> None:
    """某次操作真的抛了连接异常时调用，让后续请求立刻走降级分支。"""
    _health["ok"] = False
    _health["checked_at"] = time.time()


def get_conn(database=_UNSET):
    """不传参数连业务库；传 database=None 用于初始化（库还不存在）。"""
    db_name = config.MYSQL_DATABASE if database is _UNSET else database
    return pymysql.connect(
        host=config.MYSQL_HOST,
        port=config.MYSQL_PORT,
        user=config.MYSQL_USER,
        password=config.MYSQL_PASSWORD,
        database=db_name,
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=False,
    )


def ping() -> bool:
    try:
        conn = get_conn()
        conn.close()
        return True
    except Exception:
        return False
