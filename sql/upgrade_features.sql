-- ============================================================================
-- 校园二手交易管理系统 · 图片上传 / 管理员审核 / 模拟收银台数据库升级
-- 适用数据库：campus_market（MySQL 8.0）
-- 说明：
--   1. items 表增加 image_path VARCHAR(255) DEFAULT NULL（已存在则跳过）。
--   2. users 表增加 is_admin TINYINT DEFAULT 0（已存在则跳过）。
--   3. 确保管理员账号 admin 存在：密码 123456、credit_score=100、is_admin=1。
--      若 admin 已存在，则将密码重置为 123456 并设为管理员（按需求执行）。
--   4. 不删除、不重建任何表，保留所有现有用户、物品与订单数据。
--
-- 执行方式（Windows PowerShell 示例）：
--   mysql -h localhost -P 3306 -u root -p --default-character-set=utf8mb4 `
--         -D campus_market -e "source sql/upgrade_features.sql"
-- ============================================================================

-- 第 1 步：items.image_path，仅在字段不存在时添加。
SET @image_path_exists = (
    SELECT COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'items'
      AND COLUMN_NAME = 'image_path'
);

SET @add_image_path_sql = IF(
    @image_path_exists = 0,
    'ALTER TABLE `items` ADD COLUMN `image_path` VARCHAR(255) DEFAULT NULL',
    'SELECT ''image_path 字段已存在，跳过 ADD COLUMN'' AS migration_notice'
);

PREPARE add_image_path_stmt FROM @add_image_path_sql;
EXECUTE add_image_path_stmt;
DEALLOCATE PREPARE add_image_path_stmt;

-- 第 2 步：users.is_admin，仅在字段不存在时添加。
SET @is_admin_exists = (
    SELECT COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'users'
      AND COLUMN_NAME = 'is_admin'
);

SET @add_is_admin_sql = IF(
    @is_admin_exists = 0,
    'ALTER TABLE `users` ADD COLUMN `is_admin` TINYINT DEFAULT 0',
    'SELECT ''is_admin 字段已存在，跳过 ADD COLUMN'' AS migration_notice'
);

PREPARE add_is_admin_stmt FROM @add_is_admin_sql;
EXECUTE add_is_admin_stmt;
DEALLOCATE PREPARE add_is_admin_stmt;

-- 第 3 步：管理员账号 admin。
-- 以下密码哈希由 Werkzeug 3.1.9 的
-- werkzeug.security.generate_password_hash('123456') 生成（scrypt，随机盐）。
-- 若 admin 不存在则创建；若已存在则更新密码、信用分为 100 并设为管理员。
INSERT INTO `users` (`username`, `student_id`, `contact`, `credit_score`, `password_hash`, `is_admin`)
SELECT 'admin', NULL, NULL, 100, 'scrypt:32768:8:1$iCIK3M4LRgffn0Ki$77cd865bb0aecc7a2f963b72cd2e468a970d591d58057f34c95a018015ae75bdaefc11b7f93c05db6bd2dcdaad7875424188379eca388e001ec7340e332248c6', 1
FROM DUAL
WHERE NOT EXISTS (
    SELECT 1 FROM `users` WHERE `username` = 'admin'
);

UPDATE `users`
SET `password_hash` = 'scrypt:32768:8:1$iCIK3M4LRgffn0Ki$77cd865bb0aecc7a2f963b72cd2e468a970d591d58057f34c95a018015ae75bdaefc11b7f93c05db6bd2dcdaad7875424188379eca388e001ec7340e332248c6',
    `credit_score` = 100,
    `is_admin` = 1
WHERE `username` = 'admin';
