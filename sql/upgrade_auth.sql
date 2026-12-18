-- ============================================================================
-- 校园二手交易管理系统 · 认证功能数据库升级
-- 适用数据库：campus_market（MySQL 8.0）
-- 说明：
--   1. 为 users 表增加 password_hash VARCHAR(255) NOT NULL（字段已存在则跳过）。
--   2. 为原有 4 位用户设置默认密码 123456。
--   3. 本脚本可重复执行：不会删除或重建任何表，也不会覆盖已设置的密码哈希。
--
-- 执行方式：
--   mysql -h localhost -P 3306 -u root -p --default-character-set=utf8mb4 \
--         campus_market < sql/upgrade_auth.sql
-- ============================================================================

-- 第 1 步：仅在字段不存在时添加 password_hash。
SET @password_hash_exists = (
    SELECT COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'users'
      AND COLUMN_NAME = 'password_hash'
);

SET @add_password_hash_sql = IF(
    @password_hash_exists = 0,
    'ALTER TABLE `users` ADD COLUMN `password_hash` VARCHAR(255) NOT NULL',
    'SELECT ''password_hash 字段已存在，跳过 ADD COLUMN'' AS migration_notice'
);

PREPARE add_password_hash_stmt FROM @add_password_hash_sql;
EXECUTE add_password_hash_stmt;
DEALLOCATE PREPARE add_password_hash_stmt;

-- 第 2 步：为原有 4 位用户写入默认密码 123456 的哈希。
-- 下列 4 个哈希均由 Werkzeug 3.1.9 的
-- werkzeug.security.generate_password_hash('123456') 独立生成（scrypt，随机盐）。
-- WHERE 中的空哈希条件保证：重复执行脚本时不会重置已经使用中的密码。
UPDATE `users`
SET `password_hash` = 'scrypt:32768:8:1$MTDklgKbcAQzQf6q$37fcba4132363b043655aad2da356de63247ae64aea257d3926c8ff7d5fb9565142c253bdac3505510f3019fab62cc664fc20e6b680f7d9aa9fc95a996f7c018'
WHERE `id` = 1 AND `password_hash` = '';

UPDATE `users`
SET `password_hash` = 'scrypt:32768:8:1$HFDVaNxI2osYFstG$88f9b6813564b72f451129bd51258d42ee77757db80f4fd952f5168a6255ddbe4a4bcdd69099ef3dcc51fac1961c2eee2e7db09190fd4c85ee092a141ae4a871'
WHERE `id` = 2 AND `password_hash` = '';

UPDATE `users`
SET `password_hash` = 'scrypt:32768:8:1$yp5xafMAQ9gbfPUU$06b70b78cd48197b5ebba84114e76c82f96a1987fd7bea1e4cb142fc5d66ac1a6e5768a85694786cdcd60515a5550e8906a0b9728a34422eb9e357e8862d3e6c'
WHERE `id` = 3 AND `password_hash` = '';

UPDATE `users`
SET `password_hash` = 'scrypt:32768:8:1$VHL5LmrXpvKbGFXA$306e877e842f30f7508e1ff917ae1b3c54392d454d5b127fba16165f5d1f3cc31c5c7a98ce41261b57b3de138385ed7b8e787b48e0672619ecc1c301959d6d7b'
WHERE `id` = 4 AND `password_hash` = '';
