"""Redis key 登记表。

指导书 A3 要求：所有 key 统一前缀并登记在文档中。
代码里也集中写在这里，避免到处手拼字符串拼错。
"""
PREFIX = "chat:"

NICKNAMES = PREFIX + "nicknames"        # Set   昵称原子占位，可从 users 表重建
HOT_MESSAGES = PREFIX + "hot:messages"  # List  最近 200 条热消息，可从 messages 表重建
ONLINE = PREFIX + "online"              # Set   在线昵称集合，易失，不可重建
ACTIVE = PREFIX + "active"              # Hash  昵称 -> 最近活跃时间戳（秒），易失
PENDING = PREFIX + "pending"            # List  待归档消息队列，由归档 Worker 消费


def token_key(token: str) -> str:
    """String，值=昵称，TTL=30 分钟。令牌丢了只能重新登录。"""
    return PREFIX + "token:" + token


def spam_key(nickname: str, content_hash: str) -> str:
    """String，TTL=120 秒。用于"同一昵称短时间内不重复发相同内容"。"""
    return PREFIX + "spam:" + nickname + ":" + content_hash
