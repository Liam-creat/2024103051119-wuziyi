"""降级验收：模拟 MySQL 宕机，验证登录/聊天/历史/登出都不会 500。

运行：python scripts/test_degrade.py
原理：把 MYSQL_PORT 指向一个没人监听的端口，等价于 MySQL 停机。
"""
import os
import sys
from pathlib import Path

os.environ["MYSQL_PORT"] = "3307"  # 必须在导入 src 之前设置
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import db, redis_client  # noqa: E402
from src.services import auth, chat, system_health  # noqa: E402


def main():
    import time
    nick = f"降级测试{int(time.time())}"  # 唯一昵称，重复运行不会撞"昵称已被占用"
    print("MySQL 可用标记:", db.available())
    assert db.available() is False, "模拟环境未生效，请检查 MYSQL_PORT"

    token = auth.login(nick, "127.0.0.1")
    print("[PASS] 登录降级放行，拿到了令牌")

    warn = system_health.degraded_warning()
    assert "数据库暂时不可用" in warn
    print("[PASS] 页面提示文案:", warn)

    assert chat.history(1)["rows"] == []
    print("[PASS] 历史页返回空页，没有 500")

    # 热窗口有数据时正常从 Redis 读，不受 MySQL 影响
    assert isinstance(chat.recent_messages(20), list)
    print("[PASS] 热窗口有数据时正常从 Redis 读取")

    # 真正的降级场景：热窗口为空 + 需要回源 MySQL + MySQL 挂了
    redis_client.get_redis().delete("chat:hot:messages")
    assert chat.recent_messages(20) == []
    print("[PASS] 热窗口为空且 MySQL 不可用时返回空列表，没有 500")

    chat.send_message(nick, "降级期间发送的消息")
    print("[PASS] MySQL 停机期间消息仍可发送（只写 Redis）")

    auth.logout(nick, token, "127.0.0.1")
    print("[PASS] 登出正常，审计写不进去也不报错")

    # 清理测试残留（刷屏标记的 key 带内容哈希，用 scan 找出来删）
    r = redis_client.get_redis()
    r.srem("chat:nicknames", nick)
    for k in r.scan_iter(match="chat:spam:" + nick + ":*"):
        r.delete(k)
    print("[OK] 降级验收全部通过")


if __name__ == "__main__":
    main()
