-- 校园二手书交易平台 · 注册登录模块建表脚本
-- 在 Navicat 中：新建查询 -> 粘贴本文件全部内容 -> 直接执行即可（会自动创建并选中库）

CREATE DATABASE IF NOT EXISTS `campus_book_db`
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;

USE `campus_book_db`;

CREATE TABLE IF NOT EXISTS `user` (
  `id`                   INT          NOT NULL AUTO_INCREMENT,
  `student_id`           VARCHAR(32)  NOT NULL COMMENT '学号',
  `email`                VARCHAR(120) NOT NULL COMMENT '邮箱',
  `password_hash`        VARCHAR(255) NOT NULL COMMENT '密码哈希',
  `nickname`             VARCHAR(50)  NOT NULL COMMENT '昵称',
  `avatar`               VARCHAR(255) DEFAULT NULL COMMENT '头像URL',
  `college`              VARCHAR(100) DEFAULT NULL COMMENT '学院',
  `major`                VARCHAR(100) DEFAULT NULL COMMENT '专业',
  `grade`                VARCHAR(20)  DEFAULT NULL COMMENT '年级',
  `is_student_verified`  TINYINT(1)   DEFAULT 0 COMMENT '学生认证状态',
  `email_verified`       TINYINT(1)   DEFAULT 0 COMMENT '邮箱是否已验证',
  `credit_score`         INT          DEFAULT 100 COMMENT '信用分',
  `status`               VARCHAR(20)  DEFAULT 'active' COMMENT 'active/disabled',
  `failed_login_attempts` INT         DEFAULT 0 COMMENT '连续登录失败次数',
  `locked_until`         DATETIME     DEFAULT NULL COMMENT '锁定截止时间',
  `last_login_ip`        VARCHAR(64)  DEFAULT NULL,
  `last_login_at`        DATETIME     DEFAULT NULL,
  `email_code`           VARCHAR(10)  DEFAULT NULL COMMENT '邮箱验证码',
  `email_code_expire`    DATETIME     DEFAULT NULL,
  `created_at`           DATETIME     DEFAULT CURRENT_TIMESTAMP,
  `updated_at`           DATETIME     DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_student_id` (`student_id`),
  UNIQUE KEY `uk_email` (`email`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户表';


CREATE TABLE IF NOT EXISTS `token_blocklist` (
  `id`         INT       NOT NULL AUTO_INCREMENT,
  `jti`        VARCHAR(36) NOT NULL,
  `created_at` DATETIME  DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_jti` (`jti`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='失效令牌黑名单';


-- ===================== 书籍模块 =====================

CREATE TABLE IF NOT EXISTS `category` (
  `id`         INT      NOT NULL AUTO_INCREMENT,
  `name`       VARCHAR(50) NOT NULL COMMENT '分类名称',
  `parent_id`  INT      DEFAULT NULL COMMENT '父分类ID',
  `sort`       INT      DEFAULT 0 COMMENT '排序权重',
  PRIMARY KEY (`id`),
  KEY `idx_parent` (`parent_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='书籍分类';

CREATE TABLE IF NOT EXISTS `book` (
  `id`              INT        NOT NULL AUTO_INCREMENT,
  `title`           VARCHAR(200) NOT NULL COMMENT '书名',
  `author`          VARCHAR(100) DEFAULT NULL COMMENT '作者',
  `isbn`            VARCHAR(20)  DEFAULT NULL COMMENT 'ISBN',
  `publisher`       VARCHAR(100) DEFAULT NULL COMMENT '出版社',
  `cover_url`       VARCHAR(512) DEFAULT NULL COMMENT '封面图URL',
  `price`           DECIMAL(10,2) NOT NULL COMMENT '售价',
  `original_price`  DECIMAL(10,2) DEFAULT NULL COMMENT '原价',
  `condition`       VARCHAR(20)  NOT NULL COMMENT '品相',
  `category_id`     INT          DEFAULT NULL COMMENT '分类',
  `description`     TEXT         DEFAULT NULL COMMENT '书籍描述',
  `campus`          VARCHAR(100) DEFAULT NULL COMMENT '交易校区/地点',
  `status`          VARCHAR(20)  DEFAULT 'on_sale' COMMENT 'on_sale/sold/off_shelf',
  `seller_id`       INT          NOT NULL COMMENT '卖家',
  `views`           INT          DEFAULT 0 COMMENT '浏览量',
  `created_at`      DATETIME     DEFAULT CURRENT_TIMESTAMP,
  `updated_at`      DATETIME     DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_seller` (`seller_id`),
  KEY `idx_category` (`category_id`),
  KEY `idx_isbn` (`isbn`),
  KEY `idx_created` (`created_at`),
  CONSTRAINT `fk_book_seller`   FOREIGN KEY (`seller_id`)   REFERENCES `user`(`id`),
  CONSTRAINT `fk_book_category` FOREIGN KEY (`category_id`) REFERENCES `category`(`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='二手书商品';

-- 演示用分类数据（执行一次即可，重复执行因 IF NOT EXISTS 不会冲突）
INSERT IGNORE INTO `category` (`id`, `name`, `parent_id`, `sort`) VALUES
  (1, '教材课本',   NULL, 1),
  (2, '考研考公',   NULL, 2),
  (3, '文学小说',   NULL, 3),
  (4, '计算机/编程', NULL, 4),
  (5, '外语学习',   NULL, 5),
  (6, '其他闲置',   NULL, 6);

