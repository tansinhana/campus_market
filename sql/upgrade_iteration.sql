-- ============================================================================
-- 校园二手交易管理系统 · 集中迭代升级数据库迁移
-- 适用数据库：campus_market（MySQL 8.0）
-- 说明：
--   1. orders 增加 expires_at / seller_confirmed，并统一订单状态：
--        旧状态 '已完成' → '交易成功'；'已下单' → '待付款' 并补上
--        expires_at = order_time + 20 分钟；'已取消' → '已失效'。
--   2. 新增 admin_applications、notifications 表（IF NOT EXISTS）。
--   3. comments 增加 image_path。
--   4. 全部语句可重复执行：不删除、不重建任何表，不删除或覆盖已有业务数据。
--
-- 执行方式（Windows PowerShell 示例）：
--   python migrate.py
-- 或：
--   mysql -h localhost -P 3306 -u root -p --default-character-set=utf8mb4 `
--         -D campus_market -e "source sql/upgrade_iteration.sql"
-- ============================================================================

-- ---------------------------------------------------------------------------
-- 一、orders：过期时间、卖家确认标记、默认状态
-- ---------------------------------------------------------------------------

SET @orders_expires_at_exists = (
    SELECT COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'orders'
      AND COLUMN_NAME = 'expires_at'
);
SET @migration_sql = IF(
    @orders_expires_at_exists = 0,
    'ALTER TABLE `orders` ADD COLUMN `expires_at` DATETIME NULL DEFAULT NULL',
    'SELECT ''orders.expires_at 已存在，跳过 ADD COLUMN'' AS migration_notice'
);
PREPARE migration_stmt FROM @migration_sql;
EXECUTE migration_stmt;
DEALLOCATE PREPARE migration_stmt;

SET @orders_seller_confirmed_exists = (
    SELECT COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'orders'
      AND COLUMN_NAME = 'seller_confirmed'
);
SET @migration_sql = IF(
    @orders_seller_confirmed_exists = 0,
    'ALTER TABLE `orders` ADD COLUMN `seller_confirmed` TINYINT DEFAULT 0',
    'SELECT ''orders.seller_confirmed 已存在，跳过 ADD COLUMN'' AS migration_notice'
);
PREPARE migration_stmt FROM @migration_sql;
EXECUTE migration_stmt;
DEALLOCATE PREPARE migration_stmt;

-- 新订单默认状态为“待付款”（仅修改列默认值，不改变已有订单状态）。
ALTER TABLE `orders` MODIFY COLUMN `order_status` VARCHAR(20) DEFAULT '待付款';

-- 兼容已有订单数据：只改状态，不删除旧订单。
UPDATE `orders`
SET `order_status` = '交易成功', `seller_confirmed` = 1
WHERE `order_status` = '已完成';

UPDATE `orders`
SET `order_status` = '已失效'
WHERE `order_status` = '已取消';

UPDATE `orders`
SET `order_status` = '待付款',
    `expires_at` = COALESCE(`expires_at`, DATE_ADD(COALESCE(`order_time`, NOW()), INTERVAL 20 MINUTE))
WHERE `order_status` = '已下单';

-- 兜底：待付款订单必须有合理的过期时间（已存在则保留）。
UPDATE `orders`
SET `expires_at` = DATE_ADD(COALESCE(`order_time`, NOW()), INTERVAL 20 MINUTE)
WHERE `order_status` = '待付款' AND `expires_at` IS NULL;

-- 惰性过期查询使用 (order_status, expires_at) 索引，仅在缺失时创建。
SET @orders_expire_index_exists = (
    SELECT COUNT(*)
    FROM information_schema.STATISTICS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'orders'
      AND INDEX_NAME = 'idx_orders_status_expires'
);
SET @migration_sql = IF(
    @orders_expire_index_exists = 0,
    'CREATE INDEX `idx_orders_status_expires` ON `orders` (`order_status`, `expires_at`)',
    'SELECT ''idx_orders_status_expires 已存在，跳过 CREATE INDEX'' AS migration_notice'
);
PREPARE migration_stmt FROM @migration_sql;
EXECUTE migration_stmt;
DEALLOCATE PREPARE migration_stmt;

-- ---------------------------------------------------------------------------
-- 二、comments：评论图片相对路径
-- ---------------------------------------------------------------------------

SET @comments_image_path_exists = (
    SELECT COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'comments'
      AND COLUMN_NAME = 'image_path'
);
SET @migration_sql = IF(
    @comments_image_path_exists = 0,
    'ALTER TABLE `comments` ADD COLUMN `image_path` VARCHAR(255) DEFAULT NULL',
    'SELECT ''comments.image_path 已存在，跳过 ADD COLUMN'' AS migration_notice'
);
PREPARE migration_stmt FROM @migration_sql;
EXECUTE migration_stmt;
DEALLOCATE PREPARE migration_stmt;

-- ---------------------------------------------------------------------------
-- 三、admin_applications：普通用户申请管理员
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS `admin_applications` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `user_id` INT NOT NULL,
    `reason` VARCHAR(255) DEFAULT NULL,
    `status` VARCHAR(20) DEFAULT '待审批',
    `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
    `reviewed_at` DATETIME DEFAULT NULL,
    `reviewer_id` INT DEFAULT NULL,
    PRIMARY KEY (`id`),
    KEY `idx_admin_applications_user` (`user_id`),
    KEY `idx_admin_applications_status` (`status`),
    CONSTRAINT `fk_admin_applications_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------------
-- 四、notifications：收藏商品的新评论通知
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS `notifications` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `user_id` INT NOT NULL,
    `item_id` INT DEFAULT NULL,
    `title` VARCHAR(100) DEFAULT NULL,
    `content` VARCHAR(255) DEFAULT NULL,
    `link_url` VARCHAR(255) DEFAULT NULL,
    `is_read` TINYINT DEFAULT 0,
    `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    KEY `idx_notifications_user_read` (`user_id`, `is_read`),
    KEY `idx_notifications_item` (`item_id`),
    CONSTRAINT `fk_notifications_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------------------
-- 五、announcements：管理员公告 / 通知
--    is_active：1 发布显示，0 隐藏；仅 is_active=1 的公告在前台展示。
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS `announcements` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `title` VARCHAR(100) NOT NULL,
    `content` TEXT NOT NULL,
    `is_active` TINYINT DEFAULT 1 COMMENT '1发布显示 0隐藏',
    `created_by` INT NOT NULL,
    `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    KEY `idx_announcements_active_created` (`is_active`, `created_at`),
    KEY `idx_announcements_creator` (`created_by`),
    CONSTRAINT `fk_announcements_creator` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
