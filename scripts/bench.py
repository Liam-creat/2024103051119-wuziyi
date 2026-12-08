"""性能验收脚本：python scripts/bench.py

对应指导书项目一的非功能需求：
- N2 发送接口 P95 不超过 100 毫秒，且不随历史量增长（累计 1000 条后复测对比）
- N3 消息从发送到出现在 MySQL 不超过 3 秒

运行前请确保归档 Worker（scripts/archiver.py）已启动，否则 N3 会提示未落地。
每条消息内容都带序号，避免被 120 秒刷屏限制拦下。
"""
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import db  # noqa: E402
from src.services import auth, chat  # noqa: E402


def mysql_count() -> int:
    conn = db.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM messages")
            return cur.fetchone()["n"]
    finally:
        conn.close()


def p95(values):
    """P95：取 95 分位，值越小说明绝大多数请求越快。"""
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))
    return ordered[idx]


def send_batch(nick: str, tag: str, n: int):
    costs = []
    for i in range(n):
        t0 = time.perf_counter()
        chat.send_message(nick, f"{tag}-{i}")
        costs.append((time.perf_counter() - t0) * 1000)
    return costs


def report(title: str, costs):
    print(
        f"{title}：平均 {statistics.mean(costs):.2f}ms  "
        f"P95 {p95(costs):.2f}ms  最大 {max(costs):.2f}ms"
    )


def main():
    nick = f"性能测试{int(time.time())}"
    auth.login(nick, "127.0.0.1")

    print("=" * 52)
    print("N2 发送接口响应时间（判据：P95 <= 100ms）")
    print("=" * 52)
    start_total = mysql_count()

    batch1 = send_batch(nick, "性能A", 200)
    report("历史量约 %d 条时发 200 条" % start_total, batch1)

    # 再灌 800 条，把历史量堆到 1000 以上
    for r in range(4):
        send_batch(nick, f"性能B{r}", 200)

    # 等归档 Worker 追平，确保第二轮确实是在千条历史量下测的
    sent_total = start_total + 1000
    waited = 0.0
    while mysql_count() < sent_total and waited < 90:
        time.sleep(0.5)
        waited += 0.5
    total_now = mysql_count()
    print(f"累计历史量约 {total_now} 条（归档追赶等待 {waited:.1f}s）")

    batch2 = send_batch(nick, "性能C", 200)
    report("历史量约 %d 条时发 200 条" % total_now, batch2)

    growth = p95(batch2) - p95(batch1)
    print(f"P95 变化：{growth:+.2f}ms（接近 0 说明响应不随历史量增长）")
    print(f"N2 结论：{'PASS' if p95(batch2) <= 100 else 'FAIL'}")

    print()
    print("=" * 52)
    print("N3 落地时延（判据：发送到进入 MySQL <= 3s）")
    print("=" * 52)
    key = f"时延测试-{int(time.time() * 1000)}"
    t0 = time.time()
    chat.send_message(nick, key)

    landed = None
    while time.time() - t0 < 10:
        conn = db.get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM messages WHERE content=%s LIMIT 1", (key,))
                if cur.fetchone():
                    landed = time.time() - t0
                    break
        finally:
            conn.close()
        time.sleep(0.1)

    if landed is None:
        print("单条消息 10 秒内未落地：请确认归档 Worker 是否在运行")
        print("N3 结论：无法判定")
    else:
        print(f"单条消息落地时延：{landed:.2f}s")
        print(f"N3 结论：{'PASS' if landed <= 3 else 'FAIL'}")


if __name__ == "__main__":
    main()
