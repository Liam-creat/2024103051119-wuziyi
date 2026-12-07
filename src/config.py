"""配置：只从 .env 读取，不把密码写进源码。"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "chatroom")

REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))

# 业务常量：答辩时老师会问这些数字为什么是这个值
SESSION_TTL = 1800      # 30 分钟无操作重新登录
SPAM_TTL = 120          # 120 秒内相同内容视为刷屏
HOT_WINDOW_SIZE = 200   # Redis 热窗口最多保留 200 条
PAGE_SIZE = 20          # 历史分页每页 20 条
OFFLINE_TIMEOUT = 600   # 10 分钟无活动视为离线
