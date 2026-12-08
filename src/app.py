"""Flask 入口：视图层只做页面渲染和 Cookie 操作，不碰数据库客户端。

这是指导书 A1 的硬约束，答辩时老师会对照检查。
"""
from functools import wraps
from pathlib import Path
from urllib.parse import quote

from flask import Flask, g, make_response, redirect, render_template, request, url_for

from . import config
from .services import auth, chat, system_health

BASE_DIR = Path(__file__).resolve().parent.parent
app = Flask(__name__, template_folder=str(BASE_DIR / "templates"))


@app.get("/health")
def health():
    # 视图层不直接碰存储客户端（指导书 A1），统一由服务层探测
    return system_health.check()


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
        warn=system_health.degraded_warning(),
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
    return render_template(
        "history.html",
        nickname=g.nickname,
        warn=system_health.degraded_warning(),
        **chat.history(page),
    )


@app.get("/logout")
@login_required
def logout():
    # 清理令牌、在线状态与审计全部在服务层完成，视图层只负责跳转和清 Cookie（指导书 A1）
    auth.logout(g.nickname, g.token, request.remote_addr)

    resp = make_response(redirect(url_for("login_view")))
    resp.delete_cookie("chat_token")
    return resp


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
