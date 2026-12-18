-- =============================================================================
-- Kisii University Library Management System (COMP 330)
-- Step 1: Create MySQL Database (Run this in MySQL Workbench BEFORE `migrate`)
-- =============================================================================

CREATE DATABASE IF NOT EXISTS `libo_db`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

-- Optional: Create a dedicated non-root MySQL user for Django
-- (Uncomment and replace the password if you prefer not to use root)
-- CREATE USER IF NOT EXISTS 'library_user'@'localhost' IDENTIFIED BY 'ChangeMeStrongPass123!';
-- GRANT ALL PRIVILEGES ON `libo_db`.* TO 'library_user'@'localhost';
-- GRANT ALL PRIVILEGES ON `test_libo_db`.* TO 'library_user'@'localhost';
-- FLUSH PRIVILEGES;

USE `libo_db`;
SELECT DATABASE() AS active_database, VERSION() AS mysql_version;
