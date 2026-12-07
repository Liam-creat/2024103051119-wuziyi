"""MySQL 连接工厂：每次操作拿一个新连接，用完就关。

小白提示：这里没有用连接池，是为了让代码简单、答辩好讲。
真正项目里会用连接池，但课程作业优先保证"能解释清楚"。
"""
import pymysql
from pymysql.cursors import DictCursor

from . import config


_UNSET = object()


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
