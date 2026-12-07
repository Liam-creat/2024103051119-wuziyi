"""F1 验收：10 个线程同时用同一个昵称登录，只能成功 1 次。

运行：python scripts/test_f1.py
输出可作为答辩过程证据截图。
"""
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import db  # noqa: E402
from src.services import auth  # noqa: E402

NICK = f"并发测试{int(time.time())}"


def try_login(_):
    try:
        auth.login(NICK, "127.0.0.1")
        return True
    except (auth.NicknameTaken, ValueError):
        return False


def main():
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(try_login, range(10)))

    conn = db.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM users WHERE nickname=%s", (NICK,))
            rows = cur.fetchone()["n"]
    finally:
        conn.close()

    print(f"昵称: {NICK}")
    print(f"10 次并发登录成功次数: {sum(results)}")
    print(f"users 表同名行数: {rows}")
    assert sum(results) == 1 and rows == 1, "F1 验收失败"
    print("[PASS] F1 并发唯一性通过")


if __name__ == "__main__":
    main()
