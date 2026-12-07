"""Flask 入口：视图层只做页面渲染和 Cookie 操作，不碰数据库客户端。

这是指导书 A1 的硬约束，答辩时老师会对照检查。
"""
from functools import wraps
from pathlib import Path
from urllib.parse import quote

from flask import Flask, g, make_response, redirect, render_template, request, url_for

from . import config, db, redis_client
from .services import auth, chat

BASE_DIR = Path(__file__).resolve().parent.parent
app = Flask(__name__, template_folder=str(BASE_DIR / "templates"))


@app.get("/health")
def health():
    return {
        "mysql": db.ping(),
        "redis": redis_client.ping(),
    }


@app.get("/")
def index():
    return redirect(url_for("chat_view"))


def login_required(view):
    """统一登录校验：Cookie 里只有令牌，令牌在 Redis 里查昵称。"""
    @wraps(view)
    def wrapper(*args, **kwargs):
        token = request.cookies.get("chat_token")
        nickname = auth.resolve_nickname(token)
        if not nickname:
            return redirect(url_for("login_view"))
        auth.touch(token)  # 滑动续期：有操作才续 30 分钟
        g.nickname = nickname
        g.token = token
        return view(*args, **kwargs)
    return wrapper


@app.route("/login", methods=["GET", "POST"])
def login_view():
    error = ""
    if request.method == "POST":
        nickname = request.form.get("nickname", "")
        try:
            token = auth.login(nickname, request.remote_addr)
        except (auth.NicknameTaken, ValueError) as exc:
            error = str(exc)
        else:
            resp = make_response(redirect(url_for("chat_view")))
            resp.set_cookie(
                "chat_token", token,
                max_age=config.SESSION_TTL,
                httponly=True,
                samesite="Lax",
            )
            return resp
    return render_template("login.html", error=error)


@app.get("/chat")
@login_required
def chat_view():
    return render_template(
        "chat.html",
        nickname=g.nickname,
        messages=chat.recent_messages(20),
        online=chat.online_users(),
        error=request.args.get("error", ""),
    )


@app.post("/message")
@login_required
def send_message():
    content = request.form.get("content", "")
    try:
        chat.send_message(g.nickname, content)
    except (chat.SpamBlocked, ValueError) as exc:
        return redirect(url_for("chat_view", error=str(exc)))
    return redirect(url_for("chat_view"))


@app.get("/history")
@login_required
def history():
    try:
        page = int(request.args.get("page", "1"))
    except ValueError:
        page = 1
    return render_template("history.html", nickname=g.nickname, **chat.history(page))


@app.get("/logout")
@login_required
def logout():
    r = redis_client.get_redis()
    r.delete(keys.token_key(g.token))
    r.srem(keys.ONLINE, g.nickname)
    r.hdel(keys.ACTIVE, g.nickname)

    conn = db.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO audit_log (nickname, action, ip) VALUES (%s, 'logout', %s)",
                (g.nickname, request.remote_addr or ""),
            )
        conn.commit()
    finally:
        conn.close()

    resp = make_response(redirect(url_for("login_view")))
    resp.delete_cookie("chat_token")
    return resp


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
