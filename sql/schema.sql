-- 项目一：Redis 聊天室 —— MySQL 冷区（权威持久层）
-- 运行方式：mysql -u root -p < sql/schema.sql

CREATE DATABASE IF NOT EXISTS chatroom
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_unicode_ci;

USE chatroom;

-- 账号表：昵称唯一性的最终裁决者
CREATE TABLE IF NOT EXISTS users (
  id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  nickname     VARCHAR(32)     NOT NULL COMMENT '昵称，1-32 字符',
  created_at   DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_login_at DATETIME       NULL     COMMENT '最近登录时间',
  status       TINYINT         NOT NULL DEFAULT 1 COMMENT '1=正常 0=停用',
  PRIMARY KEY (id),
  UNIQUE KEY uk_nickname (nickname)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='账号表';

-- 消息表：热消息归档后的永久保存处
CREATE TABLE IF NOT EXISTS messages (
  id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  idempotency_key CHAR(36)       NOT NULL COMMENT '与 Redis 消息体共用同一个幂等键',
  nickname       VARCHAR(32)     NOT NULL COMMENT '冗余存昵称，读历史时不需要 JOIN 账号表',
  content        VARCHAR(500)    NOT NULL,
  sent_at        DATETIME(3)     NOT NULL COMMENT '发送时间，精确到毫秒',
  PRIMARY KEY (id),
  UNIQUE KEY uk_idem (idempotency_key),
  KEY idx_sent_at (sent_at),
  KEY idx_nickname_id (nickname, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='历史消息表';

-- 审计表：登录/登出动作留痕
CREATE TABLE IF NOT EXISTS audit_log (
  id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  nickname   VARCHAR(32) NOT NULL,
  action     VARCHAR(16) NOT NULL COMMENT 'login / logout',
  ip         VARCHAR(64) NOT NULL DEFAULT '',
  created_at DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_nickname_time (nickname, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='登录审计表';
