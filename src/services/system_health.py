"""健康检查与降级提示。

视图层要展示"数据库不可用"的提示，但指导书 A1 规定视图层不得调用存储客户端，
所以探测和文案统一收在这个服务层里。
"""
from .. import db, redis_client


def check() -> dict:
    """给 /health 用的双库探活结果。"""
    return {
        "mysql": db.ping(),
        "redis": redis_client.ping(),
    }


def degraded_warning() -> str:
    """MySQL 不可用时给页面显示的一句提示；正常时返回空串，模板不渲染。"""
    if db.available():
        return ""
    return "数据库暂时不可用：消息只写入缓存，暂不会归档为历史记录；恢复后聊天不受影响"
