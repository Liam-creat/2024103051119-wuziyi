# 用 Redis 开发一个聊天室网站

课程实训项目一。50 人以内内部聊天室：输入昵称进入，显示最近消息与在线人数，
同一昵称短时间内不能重复发送相同内容，更早的消息仍可翻查，服务或缓存重启后历史不丢。

## 架构类型

分层单体（Layered Monolith）+ 旁路缓存（Cache-Aside）+ 热冷分层存储。

- Redis：实时状态与热消息（毫秒级，可重建/可丢弃）
- MySQL：账号、历史消息、审计日志（权威持久层，不可替代）

详细学习记录见 `docs/00-学习笔记.md`，架构与数据架构说明见 `docs/01-架构与数据架构.md`。

## 目录结构

```
chatroom/
├── src/            源码（app.py 入口，services/ 服务层）
├── templates/      Jinja2 页面
├── sql/            建库建表脚本
├── docs/           学习笔记、架构与数据架构说明
├── scripts/        初始化与验证脚本
├── requirements.txt
├── .env.example    配置模板（真实 .env 不提交）
└── .gitignore
```

## 运行步骤

1. 启动本机 MySQL 8.0 与 Redis 5.0（Redis 可用 Windows 绿色版，启动 `redis-server.exe` 即可）。
2. 初始化库表：`python scripts/init_db.py`
3. 安装依赖：`pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/`
4. 复制 `.env.example` 为 `.env`，填入本机数据库密码。
5. 启动：`python -m src.app`，浏览器打开 http://127.0.0.1:5000
6. 另开一个终端启动归档 Worker：`python scripts/archiver.py`（不启动则消息只留在 Redis）
7. 健康检查：http://127.0.0.1:5000/health

## 功能验收对照表

| 编号 | 需求 | 状态 |
|---|---|---|
| F1 | 昵称登录，1-32 位，重复拒绝 | 已实现，`python scripts/test_f1.py` 验证 |
| F2 | 会话保持，30 分钟无操作重新登录 | 已实现（Redis 令牌 + 滑动续期） |
| F3 | 进入聊天室显示最近 20 条 | 已实现（Redis 优先，空则回源回填） |
| F4 | 发送与 120 秒刷屏限制 | 已实现（SET NX EX 原子占位） |
| F5 | 在线人数与昵称列表，10 分钟超时 | 已实现（Worker 定时清理） |
| F6 | 历史消息分页，每页 20 条 | 已实现（MySQL 倒序分页） |
| F7 | 热窗口不超过 200 条 | 已实现（LTRIM 控长） |

## 运维脚本

| 脚本 | 用途 |
|---|---|
| `scripts/init_db.py` | 初始化 MySQL 库表 |
| `scripts/archiver.py` | 归档 Worker，把 Redis 消息写入 MySQL |
| `scripts/rebuild_redis.py` | Redis 清空后从 MySQL 重建昵称与热窗口 |
| `scripts/reconcile.py` | 两库对账，差异必须为 0 |
| `scripts/bench.py` | 性能验收：N2 发送响应 P95、N3 落地时延 |
| `scripts/test_degrade.py` | MySQL 不可用时的降级验收（登录/历史/登出不 500） |
| `scripts/test_f1.py` | F1 并发唯一性验证 |

## 故障降级演示（答辩现场可演）

停掉 MySQL 服务后，页面不会报 500，而是：

- 登录：降级放行，只占 Redis 昵称位，不落账号表
- 聊天页与历史页顶部出现黄色提示条：数据库暂时不可用，消息只写入缓存、暂不归档
- 消息仍可正常发送（只写 Redis），MySQL 恢复后归档 Worker 会自动补写
- 登出：清理 Redis 会话正常执行，审计写不进去也不阻断

恢复 MySQL 后重新访问页面，提示条自动消失。实现见 `src/db.py` 的 `available()` 与 `src/services/system_health.py`。

## Trae 使用说明

编码、运行、调试、版本管理均在 Trae 内完成；编辑与终端截图、源代码管理面板截图、
GitHub 仓库页截图、AI 对话记录需留存作为过程证据。提交信息使用 `feat:` / `fix:` / `docs:` 前缀。
