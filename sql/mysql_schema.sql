-- =============================================================================
-- Kisii University Library Management System (COMP 330)
-- Complete MySQL 8.0+ Relational Schema (All 9 Backend Functional Architectures)
-- =============================================================================
-- HOW TO USE IN MYSQL WORKBENCH:
--   Recommended (for Django):
--     1. Run only `sql/01_create_database.sql` in MySQL Workbench to create the
--        empty database `kisii_library_db`.
--     2. Run `python manage.py migrate` so Django creates all tables (including
--        django_migrations, auth_permission, django_admin_log, token_blacklist)
--        and tracks migration state cleanly.
--     3. Run `python manage.py seed_library` to populate sample data.
--
--   Standalone SQL / ER Diagram Inspection:
--     Open this file in MySQL Workbench and execute it against a fresh schema,
--     then use Database -> Reverse Engineer to visualize the complete EER diagram.
-- =============================================================================

CREATE DATABASE IF NOT EXISTS `libo_db`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `libo_db`;

SET FOREIGN_KEY_CHECKS = 0;

-- -----------------------------------------------------------------------------
-- ARCHITECTURE 2: Authentication & Authorization (accounts)
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS `accounts_user` (
  `id` CHAR(32) NOT NULL,
  `password` VARCHAR(128) NOT NULL,
  `last_login` DATETIME(6) NULL,
  `is_superuser` TINYINT(1) NOT NULL DEFAULT 0,
  `email` VARCHAR(254) NOT NULL,
  `username` VARCHAR(150) NOT NULL,
  `first_name` VARCHAR(150) NOT NULL DEFAULT '',
  `last_name` VARCHAR(150) NOT NULL DEFAULT '',
  `role` VARCHAR(20) NOT NULL DEFAULT 'member',
  `reg_no` VARCHAR(50) NULL,
  `phone_number` VARCHAR(25) NOT NULL DEFAULT '',
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `is_staff` TINYINT(1) NOT NULL DEFAULT 0,
  `is_verified` TINYINT(1) NOT NULL DEFAULT 0,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_accounts_user_email` (`email`),
  UNIQUE KEY `uq_accounts_user_username` (`username`),
  UNIQUE KEY `uq_accounts_user_reg_no` (`reg_no`),
  KEY `idx_user_role_active` (`role`, `is_active`),
  KEY `idx_accounts_user_created` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `accounts_api_key` (
  `id` CHAR(32) NOT NULL,
  `name` VARCHAR(120) NOT NULL,
  `prefix` VARCHAR(16) NOT NULL,
  `key_hash` VARCHAR(128) NOT NULL,
  `owner_id` CHAR(32) NOT NULL,
  `scopes` JSON NOT NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `expires_at` DATETIME(6) NULL,
  `last_used_at` DATETIME(6) NULL,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_accounts_api_key_prefix` (`prefix`),
  UNIQUE KEY `uq_accounts_api_key_hash` (`key_hash`),
  KEY `idx_apikey_prefix_active` (`prefix`, `is_active`),
  KEY `idx_apikey_owner` (`owner_id`),
  CONSTRAINT `fk_apikey_owner`
    FOREIGN KEY (`owner_id`) REFERENCES `accounts_user` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `accounts_oauth2_client` (
  `id` CHAR(32) NOT NULL,
  `name` VARCHAR(120) NOT NULL,
  `client_id` VARCHAR(80) NOT NULL,
  `client_secret_hash` VARCHAR(128) NOT NULL,
  `owner_id` CHAR(32) NOT NULL,
  `allowed_grants` JSON NOT NULL,
  `scopes` JSON NOT NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_oauth2_client_id` (`client_id`),
  KEY `idx_oauth2_owner` (`owner_id`),
  KEY `idx_oauth2_active` (`is_active`),
  CONSTRAINT `fk_oauth2_owner`
    FOREIGN KEY (`owner_id`) REFERENCES `accounts_user` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- ARCHITECTURE 3 & 4 (Part 1): Core Library Catalog (catalog)
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS `catalog_category` (
  `id` CHAR(32) NOT NULL,
  `name` VARCHAR(120) NOT NULL,
  `slug` VARCHAR(140) NOT NULL,
  `description` LONGTEXT NOT NULL,
  `dewey_code` VARCHAR(32) NOT NULL DEFAULT '',
  `parent_id` CHAR(32) NULL,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_catalog_category_name` (`name`),
  UNIQUE KEY `uq_catalog_category_slug` (`slug`),
  KEY `idx_category_dewey` (`dewey_code`),
  KEY `idx_category_parent` (`parent_id`),
  CONSTRAINT `fk_category_parent`
    FOREIGN KEY (`parent_id`) REFERENCES `catalog_category` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `catalog_author` (
  `id` CHAR(32) NOT NULL,
  `first_name` VARCHAR(100) NOT NULL,
  `last_name` VARCHAR(100) NOT NULL,
  `biography` LONGTEXT NOT NULL,
  `nationality` VARCHAR(100) NOT NULL DEFAULT '',
  `birth_year` SMALLINT UNSIGNED NULL,
  `death_year` SMALLINT UNSIGNED NULL,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_author_full_name` (`last_name`, `first_name`),
  KEY `idx_author_first_name` (`first_name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `catalog_book` (
  `id` CHAR(32) NOT NULL,
  `isbn` VARCHAR(20) NOT NULL,
  `title` VARCHAR(255) NOT NULL,
  `subtitle` VARCHAR(255) NOT NULL DEFAULT '',
  `description` LONGTEXT NOT NULL,
  `publisher` VARCHAR(200) NOT NULL DEFAULT '',
  `publication_year` SMALLINT UNSIGNED NULL,
  `edition` VARCHAR(50) NOT NULL DEFAULT '',
  `language` VARCHAR(50) NOT NULL DEFAULT 'English',
  `page_count` INT UNSIGNED NULL,
  `cover_image_url` VARCHAR(200) NOT NULL DEFAULT '',
  `category_id` CHAR(32) NULL,
  `total_copies` INT UNSIGNED NOT NULL DEFAULT 1,
  `available_copies` INT UNSIGNED NOT NULL DEFAULT 1,
  `shelf_location` VARCHAR(64) NOT NULL DEFAULT '',
  `status` VARCHAR(20) NOT NULL DEFAULT 'available',
  `tags` JSON NOT NULL,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_catalog_book_isbn` (`isbn`),
  KEY `idx_book_title_status` (`title`, `status`),
  KEY `idx_book_category_status` (`category_id`, `status`),
  KEY `idx_book_year_lang` (`publication_year`, `language`),
  KEY `idx_book_shelf` (`shelf_location`),
  CONSTRAINT `fk_book_category`
    FOREIGN KEY (`category_id`) REFERENCES `catalog_category` (`id`) ON DELETE SET NULL,
  CONSTRAINT `chk_book_available_lte_total`
    CHECK (`available_copies` <= `total_copies`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `catalog_book_authors` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `book_id` CHAR(32) NOT NULL,
  `author_id` CHAR(32) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_book_author` (`book_id`, `author_id`),
  KEY `idx_book_authors_author` (`author_id`),
  CONSTRAINT `fk_book_authors_book`
    FOREIGN KEY (`book_id`) REFERENCES `catalog_book` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_book_authors_author`
    FOREIGN KEY (`author_id`) REFERENCES `catalog_author` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- ARCHITECTURE 3 & 4 (Part 2): Library Members (members)
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS `members_member` (
  `id` CHAR(32) NOT NULL,
  `user_id` CHAR(32) NOT NULL,
  `member_code` VARCHAR(32) NOT NULL,
  `reg_no` VARCHAR(50) NULL,
  `member_type` VARCHAR(20) NOT NULL DEFAULT 'student',
  `faculty` VARCHAR(150) NOT NULL DEFAULT '',
  `department` VARCHAR(150) NOT NULL DEFAULT '',
  `phone_number` VARCHAR(25) NOT NULL DEFAULT '',
  `address` LONGTEXT NOT NULL,
  `status` VARCHAR(20) NOT NULL DEFAULT 'active',
  `max_borrow_limit` SMALLINT UNSIGNED NOT NULL DEFAULT 5,
  `loan_period_days` SMALLINT UNSIGNED NOT NULL DEFAULT 14,
  `verified_with_registry` TINYINT(1) NOT NULL DEFAULT 0,
  `verified_at` DATETIME(6) NULL,
  `membership_expires_at` DATETIME(6) NULL,
  `suspension_reason` LONGTEXT NOT NULL,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_member_user` (`user_id`),
  UNIQUE KEY `uq_member_code` (`member_code`),
  UNIQUE KEY `uq_member_reg_no` (`reg_no`),
  KEY `idx_member_status_type` (`status`, `member_type`),
  KEY `idx_member_regno_status` (`reg_no`, `status`),
  CONSTRAINT `fk_member_user`
    FOREIGN KEY (`user_id`) REFERENCES `accounts_user` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- ARCHITECTURE 3 & 4 (Part 3): Circulation — Loans, Reservations, Fines
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS `circulation_loan` (
  `id` CHAR(32) NOT NULL,
  `book_id` CHAR(32) NOT NULL,
  `member_id` CHAR(32) NOT NULL,
  `issued_by_id` CHAR(32) NULL,
  `returned_to_id` CHAR(32) NULL,
  `borrowed_at` DATETIME(6) NOT NULL,
  `due_date` DATETIME(6) NOT NULL,
  `returned_at` DATETIME(6) NULL,
  `renewal_count` SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  `max_renewals` SMALLINT UNSIGNED NOT NULL DEFAULT 2,
  `status` VARCHAR(20) NOT NULL DEFAULT 'active',
  `notes` LONGTEXT NOT NULL,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_loan_member_status` (`member_id`, `status`),
  KEY `idx_loan_book_status` (`book_id`, `status`),
  KEY `idx_loan_status_due` (`status`, `due_date`),
  KEY `idx_loan_issued_by` (`issued_by_id`),
  KEY `idx_loan_returned_to` (`returned_to_id`),
  CONSTRAINT `fk_loan_book`
    FOREIGN KEY (`book_id`) REFERENCES `catalog_book` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_loan_member`
    FOREIGN KEY (`member_id`) REFERENCES `members_member` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_loan_issued_by`
    FOREIGN KEY (`issued_by_id`) REFERENCES `accounts_user` (`id`) ON DELETE SET NULL,
  CONSTRAINT `fk_loan_returned_to`
    FOREIGN KEY (`returned_to_id`) REFERENCES `accounts_user` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `circulation_reservation` (
  `id` CHAR(32) NOT NULL,
  `book_id` CHAR(32) NOT NULL,
  `member_id` CHAR(32) NOT NULL,
  `queue_position` INT UNSIGNED NOT NULL DEFAULT 1,
  `status` VARCHAR(20) NOT NULL DEFAULT 'pending',
  `reserved_at` DATETIME(6) NOT NULL,
  `notified_at` DATETIME(6) NULL,
  `expires_at` DATETIME(6) NULL,
  `notes` LONGTEXT NOT NULL,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_res_book_status_pos` (`book_id`, `status`, `queue_position`),
  KEY `idx_res_member_status` (`member_id`, `status`),
  KEY `idx_res_expires` (`expires_at`),
  CONSTRAINT `fk_reservation_book`
    FOREIGN KEY (`book_id`) REFERENCES `catalog_book` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_reservation_member`
    FOREIGN KEY (`member_id`) REFERENCES `members_member` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `circulation_fine` (
  `id` CHAR(32) NOT NULL,
  `loan_id` CHAR(32) NULL,
  `member_id` CHAR(32) NOT NULL,
  `amount` DECIMAL(10, 2) NOT NULL,
  `paid_amount` DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
  `currency` VARCHAR(10) NOT NULL DEFAULT 'KES',
  `reason` VARCHAR(20) NOT NULL DEFAULT 'overdue',
  `status` VARCHAR(20) NOT NULL DEFAULT 'unpaid',
  `assessed_at` DATETIME(6) NOT NULL,
  `paid_at` DATETIME(6) NULL,
  `waived_by_id` CHAR(32) NULL,
  `waiver_reason` LONGTEXT NOT NULL,
  `notes` LONGTEXT NOT NULL,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_fine_member_status` (`member_id`, `status`),
  KEY `idx_fine_loan_reason` (`loan_id`, `reason`),
  KEY `idx_fine_waived_by` (`waived_by_id`),
  CONSTRAINT `fk_fine_loan`
    FOREIGN KEY (`loan_id`) REFERENCES `circulation_loan` (`id`) ON DELETE SET NULL,
  CONSTRAINT `fk_fine_member`
    FOREIGN KEY (`member_id`) REFERENCES `members_member` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_fine_waived_by`
    FOREIGN KEY (`waived_by_id`) REFERENCES `accounts_user` (`id`) ON DELETE SET NULL,
  CONSTRAINT `chk_fine_amount_non_negative` CHECK (`amount` >= 0),
  CONSTRAINT `chk_fine_paid_non_negative` CHECK (`paid_amount` >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- ARCHITECTURE 5: Payments Integration (M-Pesa Daraja)
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS `payments_mpesa_transaction` (
  `id` CHAR(32) NOT NULL,
  `fine_id` CHAR(32) NOT NULL,
  `member_id` CHAR(32) NOT NULL,
  `initiated_by_id` CHAR(32) NULL,
  `phone_number` VARCHAR(20) NOT NULL,
  `amount` DECIMAL(10, 2) NOT NULL,
  `currency` VARCHAR(10) NOT NULL DEFAULT 'KES',
  `account_reference` VARCHAR(64) NOT NULL,
  `transaction_desc` VARCHAR(255) NOT NULL DEFAULT '',
  `merchant_request_id` VARCHAR(128) NOT NULL DEFAULT '',
  `checkout_request_id` VARCHAR(128) NULL,
  `mpesa_receipt_number` VARCHAR(64) NOT NULL DEFAULT '',
  `result_code` INT NULL,
  `result_desc` LONGTEXT NOT NULL,
  `status` VARCHAR(20) NOT NULL DEFAULT 'initiated',
  `reconciled` TINYINT(1) NOT NULL DEFAULT 0,
  `raw_request` JSON NOT NULL,
  `raw_callback` JSON NOT NULL,
  `completed_at` DATETIME(6) NULL,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_mpesa_checkout_request_id` (`checkout_request_id`),
  KEY `idx_mpesa_member_status` (`member_id`, `status`),
  KEY `idx_mpesa_fine_status` (`fine_id`, `status`),
  KEY `idx_mpesa_chk_reconciled` (`checkout_request_id`, `reconciled`),
  KEY `idx_mpesa_receipt` (`mpesa_receipt_number`),
  KEY `idx_mpesa_initiated_by` (`initiated_by_id`),
  CONSTRAINT `fk_mpesa_fine`
    FOREIGN KEY (`fine_id`) REFERENCES `circulation_fine` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_mpesa_member`
    FOREIGN KEY (`member_id`) REFERENCES `members_member` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_mpesa_initiated_by`
    FOREIGN KEY (`initiated_by_id`) REFERENCES `accounts_user` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- ARCHITECTURE 6: External & Mocked Integrations (integrations)
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS `integrations_mock_student_record` (
  `id` CHAR(32) NOT NULL,
  `reg_no` VARCHAR(50) NOT NULL,
  `full_name` VARCHAR(200) NOT NULL,
  `email` VARCHAR(254) NOT NULL DEFAULT '',
  `phone_number` VARCHAR(25) NOT NULL DEFAULT '',
  `faculty` VARCHAR(150) NOT NULL DEFAULT '',
  `department` VARCHAR(150) NOT NULL DEFAULT '',
  `program` VARCHAR(150) NOT NULL DEFAULT '',
  `year_of_study` SMALLINT UNSIGNED NOT NULL DEFAULT 1,
  `enrollment_status` VARCHAR(20) NOT NULL DEFAULT 'active',
  `is_eligible` TINYINT(1) NOT NULL DEFAULT 1,
  `metadata` JSON NOT NULL,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_mock_student_reg_no` (`reg_no`),
  KEY `idx_mock_student_reg_status` (`reg_no`, `enrollment_status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `integrations_isbn_metadata_cache` (
  `id` CHAR(32) NOT NULL,
  `isbn` VARCHAR(20) NOT NULL,
  `source` VARCHAR(50) NOT NULL DEFAULT 'openlibrary',
  `title` VARCHAR(255) NOT NULL,
  `subtitle` VARCHAR(255) NOT NULL DEFAULT '',
  `authors` JSON NOT NULL,
  `publisher` VARCHAR(200) NOT NULL DEFAULT '',
  `publication_year` SMALLINT UNSIGNED NULL,
  `page_count` INT UNSIGNED NULL,
  `language` VARCHAR(50) NOT NULL DEFAULT 'English',
  `description` LONGTEXT NOT NULL,
  `cover_image_url` VARCHAR(200) NOT NULL DEFAULT '',
  `subjects` JSON NOT NULL,
  `raw_payload` JSON NOT NULL,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_isbn_cache_isbn` (`isbn`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- ARCHITECTURE 7: AI Features (ai_features)
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS `ai_chat_session` (
  `id` CHAR(32) NOT NULL,
  `user_id` CHAR(32) NOT NULL,
  `title` VARCHAR(200) NOT NULL DEFAULT 'Library Assistant Chat',
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `context_metadata` JSON NOT NULL,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_chat_session_user` (`user_id`),
  KEY `idx_chat_session_active` (`is_active`),
  CONSTRAINT `fk_chat_session_user`
    FOREIGN KEY (`user_id`) REFERENCES `accounts_user` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `ai_chat_message` (
  `id` CHAR(32) NOT NULL,
  `session_id` CHAR(32) NOT NULL,
  `role` VARCHAR(20) NOT NULL,
  `content` LONGTEXT NOT NULL,
  `intent` VARCHAR(64) NOT NULL DEFAULT '',
  `referenced_books` JSON NOT NULL,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_chat_msg_session_created` (`session_id`, `created_at`),
  KEY `idx_chat_msg_intent` (`intent`),
  CONSTRAINT `fk_chat_message_session`
    FOREIGN KEY (`session_id`) REFERENCES `ai_chat_session` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `ai_interaction_log` (
  `id` CHAR(32) NOT NULL,
  `user_id` CHAR(32) NULL,
  `feature` VARCHAR(32) NOT NULL,
  `input_payload` JSON NOT NULL,
  `output_summary` JSON NOT NULL,
  `latency_ms` DOUBLE NOT NULL DEFAULT 0.0,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_ai_log_feature_created` (`feature`, `created_at`),
  KEY `idx_ai_log_user` (`user_id`),
  CONSTRAINT `fk_ai_log_user`
    FOREIGN KEY (`user_id`) REFERENCES `accounts_user` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- ARCHITECTURE 8: Notifications (notifications)
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS `notifications_notification` (
  `id` CHAR(32) NOT NULL,
  `recipient_user_id` CHAR(32) NULL,
  `recipient_member_id` CHAR(32) NULL,
  `channel` VARCHAR(20) NOT NULL DEFAULT 'email',
  `notification_type` VARCHAR(30) NOT NULL DEFAULT 'general',
  `recipient_address` VARCHAR(255) NOT NULL,
  `subject` VARCHAR(255) NOT NULL DEFAULT '',
  `message` LONGTEXT NOT NULL,
  `status` VARCHAR(20) NOT NULL DEFAULT 'pending',
  `provider` VARCHAR(64) NOT NULL DEFAULT '',
  `provider_response` JSON NOT NULL,
  `error_message` LONGTEXT NOT NULL,
  `retry_count` SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  `sent_at` DATETIME(6) NULL,
  `read_at` DATETIME(6) NULL,
  `metadata` JSON NOT NULL,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_notif_user_status` (`recipient_user_id`, `status`),
  KEY `idx_notif_channel_status` (`channel`, `status`),
  KEY `idx_notif_type_created` (`notification_type`, `created_at`),
  KEY `idx_notif_member` (`recipient_member_id`),
  CONSTRAINT `fk_notif_user`
    FOREIGN KEY (`recipient_user_id`) REFERENCES `accounts_user` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_notif_member`
    FOREIGN KEY (`recipient_member_id`) REFERENCES `members_member` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- ARCHITECTURE 9: Background Jobs & Observability (jobs)
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS `jobs_execution_log` (
  `id` CHAR(32) NOT NULL,
  `job_name` VARCHAR(120) NOT NULL,
  `trigger_source` VARCHAR(20) NOT NULL DEFAULT 'celery_beat',
  `triggered_by_id` CHAR(32) NULL,
  `status` VARCHAR(20) NOT NULL DEFAULT 'running',
  `started_at` DATETIME(6) NOT NULL,
  `finished_at` DATETIME(6) NULL,
  `duration_ms` DOUBLE NOT NULL DEFAULT 0.0,
  `result_summary` JSON NOT NULL,
  `error_message` LONGTEXT NOT NULL,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_job_name_status` (`job_name`, `status`),
  KEY `idx_job_started_at` (`started_at`),
  KEY `idx_job_triggered_by` (`triggered_by_id`),
  CONSTRAINT `fk_job_triggered_by`
    FOREIGN KEY (`triggered_by_id`) REFERENCES `accounts_user` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

SET FOREIGN_KEY_CHECKS = 1;
