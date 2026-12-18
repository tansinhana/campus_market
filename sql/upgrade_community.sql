-- ============================================================================
-- 校园二手交易管理系统 · 收藏 / 评论 / 私信 / 钱包 / 收款码配置数据库升级
-- 适用数据库：campus_market（MySQL 8.0）
-- 说明：
--   1. 使用 CREATE TABLE IF NOT EXISTS 创建 favorites、comments、messages、
--      site_settings 四张表；不删除、不重建任何已有表，保留全部现有数据。
--   2. orders.order_status 保持默认值“已下单”。
--   3. site_settings 默认写入当前收款码相对路径 static/pay_qr.png；
--      重复执行不会覆盖管理员已经更换的收款码配置。
--
-- 执行方式（Windows PowerShell 示例）：
--   mysql -h localhost -P 3306 -u root -p --default-character-set=utf8mb4 `
--         -D campus_market -e "source sql/upgrade_community.sql"
-- ============================================================================

-- 收藏表：同一用户对同一物品只能收藏一次。
CREATE TABLE IF NOT EXISTS `favorites` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `user_id` INT NOT NULL,
    `item_id` INT NOT NULL,
    `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_user_item` (`user_id`, `item_id`),
    CONSTRAINT `fk_favorites_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`),
    CONSTRAINT `fk_favorites_item` FOREIGN KEY (`item_id`) REFERENCES `items` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 评论表。
CREATE TABLE IF NOT EXISTS `comments` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `item_id` INT NOT NULL,
    `user_id` INT NOT NULL,
    `content` TEXT NOT NULL,
    `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    CONSTRAINT `fk_comments_item` FOREIGN KEY (`item_id`) REFERENCES `items` (`id`),
    CONSTRAINT `fk_comments_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 私信表：item_id 可选，用于把聊天与某个物品关联起来。
CREATE TABLE IF NOT EXISTS `messages` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `sender_id` INT NOT NULL,
    `receiver_id` INT NOT NULL,
    `item_id` INT DEFAULT NULL,
    `content` TEXT NOT NULL,
    `is_read` TINYINT DEFAULT 0,
    `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    CONSTRAINT `fk_messages_sender` FOREIGN KEY (`sender_id`) REFERENCES `users` (`id`),
    CONSTRAINT `fk_messages_receiver` FOREIGN KEY (`receiver_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 站点配置表：当前使用 pay_qr_path 保存收款码相对路径。
CREATE TABLE IF NOT EXISTS `site_settings` (
    `setting_key` VARCHAR(64) NOT NULL,
    `setting_value` VARCHAR(255) NOT NULL,
    `updated_at` DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`setting_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 默认收款码：static/pay_qr.png；若管理员已更换，则保留现有配置。
INSERT IGNORE INTO `site_settings` (`setting_key`, `setting_value`)
VALUES ('pay_qr_path', 'static/pay_qr.png');
