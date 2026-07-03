-- LS_Project MySQL 9.7.0 migration script
-- Generated from app_data/*.sqlite3 in this repository.
-- This script creates LS_Project, migrates business data, and intentionally omits account sessions.

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

CREATE DATABASE IF NOT EXISTS `LS_Project` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE `LS_Project`;

DROP TABLE IF EXISTS `order_attachments`;
DROP TABLE IF EXISTS `bom_components`;
DROP TABLE IF EXISTS `role_permissions`;
DROP TABLE IF EXISTS `users`;
DROP TABLE IF EXISTS `bom_records`;
DROP TABLE IF EXISTS `roles`;
DROP TABLE IF EXISTS `inventory_items`;
DROP TABLE IF EXISTS `orders`;
DROP TABLE IF EXISTS `suppliers`;

CREATE TABLE `orders` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `created_at` VARCHAR(64) NOT NULL DEFAULT '',
  `order_number` VARCHAR(255) NOT NULL,
  `total_amount` VARCHAR(64) NOT NULL,
  `source_pdf` VARCHAR(512) NOT NULL,
  `header_json` LONGTEXT NOT NULL,
  `generated_files_json` LONGTEXT NOT NULL,
  `draft_json` LONGTEXT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `order_attachments` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `created_at` VARCHAR(64) NOT NULL DEFAULT '',
  `order_id` BIGINT UNSIGNED NOT NULL,
  `kind` VARCHAR(64) NOT NULL,
  `filename` VARCHAR(512) NOT NULL,
  `stored_filename` VARCHAR(512) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_order_attachments_order_id` (`order_id`),
  CONSTRAINT `fk_order_attachments_order_id` FOREIGN KEY (`order_id`) REFERENCES `orders` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `inventory_items` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `created_at` VARCHAR(64) NOT NULL DEFAULT '',
  `category` VARCHAR(64) NOT NULL,
  `name` VARCHAR(255) NOT NULL,
  `code` VARCHAR(255) NOT NULL,
  `specification` VARCHAR(512) NOT NULL DEFAULT '',
  `supplier_id` BIGINT UNSIGNED NOT NULL,
  `supplier_name` VARCHAR(255) NOT NULL,
  `unit` VARCHAR(64) NOT NULL,
  `quantity` VARCHAR(64) NOT NULL,
  `remark` VARCHAR(1024) NOT NULL DEFAULT '',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_inventory_items_code` (`code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `bom_records` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `parent_item_id` BIGINT UNSIGNED NOT NULL,
  `product_model` VARCHAR(255) NOT NULL,
  `remark` VARCHAR(1024) NOT NULL DEFAULT '',
  `created_at` VARCHAR(64) NOT NULL DEFAULT '',
  `updated_at` VARCHAR(64) NOT NULL DEFAULT '',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_bom_records_parent_model` (`parent_item_id`, `product_model`),
  CONSTRAINT `fk_bom_records_parent_item_id` FOREIGN KEY (`parent_item_id`) REFERENCES `inventory_items` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `bom_components` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `bom_id` BIGINT UNSIGNED NOT NULL,
  `parent_item_id` BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `section` VARCHAR(64) NOT NULL DEFAULT '',
  `component_item_id` BIGINT UNSIGNED NOT NULL,
  `quantity` VARCHAR(64) NOT NULL,
  `loss_rate` VARCHAR(64) NOT NULL DEFAULT '0',
  `remark` VARCHAR(1024) NOT NULL DEFAULT '',
  PRIMARY KEY (`id`),
  KEY `idx_bom_components_bom_id` (`bom_id`),
  KEY `idx_bom_components_parent_item_id` (`parent_item_id`),
  KEY `idx_bom_components_component_item_id` (`component_item_id`),
  CONSTRAINT `fk_bom_components_bom_id` FOREIGN KEY (`bom_id`) REFERENCES `bom_records` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_bom_components_parent_item_id` FOREIGN KEY (`parent_item_id`) REFERENCES `inventory_items` (`id`),
  CONSTRAINT `fk_bom_components_component_item_id` FOREIGN KEY (`component_item_id`) REFERENCES `inventory_items` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `roles` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `name` VARCHAR(255) NOT NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` VARCHAR(64) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_roles_name` (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `users` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `username` VARCHAR(255) NOT NULL,
  `password_hash` VARCHAR(255) NOT NULL,
  `name` VARCHAR(255) NOT NULL,
  `phone` VARCHAR(64) NOT NULL DEFAULT '',
  `email` VARCHAR(255) NOT NULL DEFAULT '',
  `role_id` BIGINT UNSIGNED NOT NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `is_superuser` TINYINT(1) NOT NULL DEFAULT 0,
  `created_at` VARCHAR(64) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_users_username` (`username`),
  KEY `idx_users_role_id` (`role_id`),
  CONSTRAINT `fk_users_role_id` FOREIGN KEY (`role_id`) REFERENCES `roles` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `role_permissions` (
  `role_id` BIGINT UNSIGNED NOT NULL,
  `codename` VARCHAR(255) NOT NULL,
  PRIMARY KEY (`role_id`, `codename`),
  CONSTRAINT `fk_role_permissions_role_id` FOREIGN KEY (`role_id`) REFERENCES `roles` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `suppliers` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `created_at` VARCHAR(64) NOT NULL DEFAULT '',
  `company_name` VARCHAR(255) NOT NULL,
  `contact_name` VARCHAR(255) NOT NULL,
  `phone` VARCHAR(64) NOT NULL,
  `address` VARCHAR(512) NOT NULL,
  `tax_number` VARCHAR(128) NOT NULL DEFAULT '',
  `account_number` VARCHAR(128) NOT NULL DEFAULT '',
  `bank_branch` VARCHAR(255) NOT NULL DEFAULT '',
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Data from app_data/orders.sqlite3:orders (1 rows)
INSERT INTO `orders` (`id`, `created_at`, `order_number`, `total_amount`, `source_pdf`, `header_json`, `generated_files_json`, `draft_json`) VALUES
  (1, '2026-06-29 00:37:34', 'LS-LC0688L02FBI0', '50000.00', '', '{"contract_title": "委外加工订单", "order_number": "LS-LC0688L02FBI0", "order_date": "2026/06/29", "customer_name": "立诚创新", "product_size": "6.88", "product_model": "LC0688L02FBI0", "order_type": "总成", "order_quantity": "5000", "delivery_date": "2026/07/02", "buyer_signature_date": "2026/06/29", "supplier_signature_date": "", "buyer_name": "深圳市隆深显示科技有限公司", "buyer_contact": "戴晓文", "buyer_tel": "18928414874", "buyer_address": "深圳市宝安区沙井街道共和社区新和大道丽城工业园E栋南面楼房1栋501", "supplier_name": "深圳市鑫品德电子科技有限公司", "supplier_contact": "刘亿良", "supplier_tel": "13590252271", "supplier_address": "深圳市宝安区沙井街道共和社区新和大道丽城科技工业园N栋九楼", "payment_terms": "", "delivery_address": ""}', '{"docx": "/downloads/隆深-鑫品德-LC0688L02FBI0.docx"}', '{"header": {"contract_title": "委外加工订单", "order_number": "LS-LC0688L02FBI0", "order_date": "2026/06/29", "customer_name": "立诚创新", "product_size": "6.88", "product_model": "LC0688L02FBI0", "order_type": "总成", "order_quantity": "5000", "delivery_date": "2026/07/02", "buyer_signature_date": "2026/06/29", "supplier_signature_date": "", "buyer_name": "深圳市隆深显示科技有限公司", "buyer_contact": "戴晓文", "buyer_tel": "18928414874", "buyer_address": "深圳市宝安区沙井街道共和社区新和大道丽城工业园E栋南面楼房1栋501", "supplier_name": "深圳市鑫品德电子科技有限公司", "supplier_contact": "刘亿良", "supplier_tel": "13590252271", "supplier_address": "深圳市宝安区沙井街道共和社区新和大道丽城科技工业园N栋九楼", "payment_terms": "", "delivery_address": ""}, "line_items": [{"index": "1", "product_name": "总成加工", "description": "LC0688L02FBI0", "unit": "PCS", "quantity": "5000", "unit_price": "10", "amount": "50000.00", "delivery_date": "2026/07/02", "remark": ""}], "remark": "BOE6.88长条屏+FL51277；上0.15IPS防静电，下0.15光片；1.1mm盖板；三菱OCA", "package_remark": "", "total_amount": "50000.00", "output_filename": "隆深-鑫品德-LC0688L02FBI0", "explanation_lines": [], "source_pdf": "", "generated_files": {"docx": "/downloads/隆深-鑫品德-LC0688L02FBI0.docx"}, "field_confidence": {}, "warnings": []}');

-- Data from app_data/orders.sqlite3:order_attachments (0 rows)
-- order_attachments: no rows to migrate.

-- Data from app_data/inventory.sqlite3:inventory_items (13 rows)
INSERT INTO `inventory_items` (`id`, `created_at`, `category`, `name`, `code`, `specification`, `supplier_id`, `supplier_name`, `unit`, `quantity`, `remark`) VALUES
  (1, '2026-06-29 23:31:33', 'ZC', 'ZC', 'LS-001-4.3-LC043012JBI0-ZC', '4.3外挂总成，IPS上沙下光', 7, '深圳市隆深显示科技有限公司', 'PCS', '0', ''),
  (2, '2026-06-29 23:33:22', 'LCD', 'LCD', 'QV043WVQ-N40-DQP0', '60.46*102.57*3.88mm;BOE4.3"IPS  480*800;QV043WVQ-N40-DQP0', 5, '深圳市沛宏实业有限公司', 'PCS', '0', ''),
  (3, '2026-06-29 23:33:49', '下POL', '下POL', 'POL-U043I000S', '规格：58.86*96.7*0.15mm；IPS片，90度，光片;', 8, '深圳市鑫浩然电子科技有限公司', 'PCS', '0', ''),
  (4, '2026-06-29 23:35:15', '上POL', '上POL', 'POL-D043I090G', '规格：58.86*96.7*0.15mm；IPS片，0度，细纱片;', 8, '深圳市鑫浩然电子科技有限公司', 'PCS', '0', ''),
  (5, '2026-06-29 23:35:49', 'IC', 'IC', 'JD9161C-A1', 'JD9161C-A1', 5, '深圳市沛宏实业有限公司', 'PCS', '0', ''),
  (6, '2026-06-29 23:36:07', 'FPC', 'FPC', '2YKB15955A0', '', 2, '深圳市赛缘电子有限公司', 'PCS', '0', ''),
  (7, '2026-06-29 23:37:20', 'BL', 'BL', 'CDX43009A', '', 9, '深圳市创德鑫科技有限公司', 'PCS', '0', ''),
  (8, '2026-06-30 23:10:26', 'FOG', 'FOG', 'LS-001-4.3-LC043012JBI0-FOG', '', 10, '深圳市倬凯科技有限公司', 'PCS', '0', ''),
  (9, '2026-06-30 23:10:38', 'COG', 'COG', 'LS-001-4.3-LC043012JBI0-COG', '', 10, '深圳市倬凯科技有限公司', 'PCS', '0', ''),
  (10, '2026-06-30 23:10:48', 'POG', 'POG', 'LS-001-4.3-LC043012JBI0-POG', '', 10, '深圳市倬凯科技有限公司', 'PCS', '0', ''),
  (11, '2026-06-30 23:10:57', 'LCM', 'LCM', 'LS-001-4.3-LC043012JBI0-LCM', '', 10, '深圳市倬凯科技有限公司', 'PCS', '0', ''),
  (12, '2026-06-30 23:15:10', 'OCA', 'OCA', 'LS-001-4.3-LC043012JBI0-OCA', '4.3寸全贴合OCA', 7, '深圳市隆深显示科技有限公司', 'PCS', '0', 'BOM演示物料'),
  (13, '2026-06-30 23:15:10', '盖板', '盖板', 'LS-001-4.3-LC043012JBI0-TP', '4.3寸盖板/TP', 7, '深圳市隆深显示科技有限公司', 'PCS', '0', 'BOM演示物料');

-- Data from app_data/inventory.sqlite3:bom_records (6 rows)
INSERT INTO `bom_records` (`id`, `parent_item_id`, `product_model`, `remark`, `created_at`, `updated_at`) VALUES
  (2, 1, 'LC043012JBI0', '演示：总成多级BOM', '2026-06-30 23:15:10', '2026-07-01 00:05:32'),
  (3, 11, 'LC043012JBI0', '演示：LCM由FOG和背光组成', '2026-06-30 23:15:10', '2026-06-30 23:15:10'),
  (4, 8, 'LC043012JBI0', '演示：FOG由COG、FPC、硅胶组成', '2026-06-30 23:15:10', '2026-06-30 23:15:10'),
  (5, 9, 'LC043012JBI0', '演示：COG由POG和IC组成', '2026-06-30 23:15:10', '2026-06-30 23:15:10'),
  (6, 10, 'LC043012JBI0', '演示：POG由LCD和上下POL组成', '2026-06-30 23:15:10', '2026-06-30 23:15:10'),
  (7, 11, 'LC043012JBI0-LCM', '', '2026-07-01 00:04:29', '2026-07-01 00:04:29');

-- Data from app_data/inventory.sqlite3:bom_components (35 rows)
-- Data note: the current SQLite snapshot contains one component row whose bom_id is no longer present
-- and four component rows whose component_item_id points to missing demo material IDs. The rows are kept
-- unchanged so this script preserves the source data exactly; FOREIGN_KEY_CHECKS is disabled during import.
INSERT INTO `bom_components` (`id`, `bom_id`, `parent_item_id`, `section`, `component_item_id`, `quantity`, `loss_rate`, `remark`) VALUES
  (2, 1, 0, '', 11, '1', '0', ''),
  (7, 3, 11, '', 8, '1', '1', '1个LCM需要1个FOG'),
  (8, 3, 11, '', 7, '1', '0', '背光'),
  (9, 4, 8, '', 9, '1', '1', '1个FOG需要1个COG'),
  (10, 4, 8, '', 6, '1', '0', '排线'),
  (11, 4, 8, '', 14, '0.002', '0', '每个FOG约用0.002瓶硅胶'),
  (12, 5, 9, '', 10, '1', '0', '1个COG需要1个POG'),
  (13, 5, 9, '', 5, '1', '0', '驱动IC'),
  (14, 6, 10, '', 2, '1', '0', '玻璃'),
  (15, 6, 10, '', 4, '1', '0', '上偏光片'),
  (16, 6, 10, '', 3, '1', '0', '下偏光片'),
  (17, 7, 11, 'LCM', 8, '1', '0', ''),
  (18, 7, 11, 'LCM', 7, '1', '0', ''),
  (19, 7, 8, 'FOG', 9, '1', '0', ''),
  (20, 7, 8, 'FOG', 6, '1', '0', ''),
  (21, 7, 8, 'FOG', 14, '1', '0', ''),
  (22, 7, 9, 'COG', 10, '1', '0', ''),
  (23, 7, 9, 'COG', 5, '1', '0', ''),
  (24, 7, 10, 'POG', 4, '1', '0', ''),
  (25, 7, 10, 'POG', 3, '1', '0', ''),
  (26, 7, 10, 'POG', 2, '1', '0', ''),
  (27, 2, 1, 'ZC', 11, '1', '2', '1个总成需要1个LCM，预留2%损耗'),
  (28, 2, 1, 'ZC', 12, '1', '3', '全贴合OCA，预留3%损耗'),
  (29, 2, 1, 'ZC', 13, '1', '1', '盖板/TP，预留1%损耗'),
  (30, 2, 1, 'ZC', 15, '1', '0', '标签、保护膜等其他辅料'),
  (31, 2, 11, 'LCM', 8, '1', '0', ''),
  (32, 2, 11, 'LCM', 7, '1', '0', ''),
  (33, 2, 8, 'FOG', 6, '1', '0', ''),
  (34, 2, 8, 'FOG', 9, '1', '0', ''),
  (35, 2, 8, 'FOG', 14, '1', '0', ''),
  (36, 2, 9, 'COG', 10, '1', '0', ''),
  (37, 2, 9, 'COG', 5, '1', '0', ''),
  (38, 2, 10, 'POG', 4, '1', '0', ''),
  (39, 2, 10, 'POG', 3, '1', '0', ''),
  (40, 2, 10, 'POG', 2, '1', '0', '');

-- Data from app_data/accounts.sqlite3:roles (4 rows)
INSERT INTO `roles` (`id`, `name`, `is_active`, `created_at`) VALUES
  (1, '管理员', 1, '2026-06-23T16:16:04.852680+00:00'),
  (2, '采购部', 1, '2026-06-28T15:11:23.953506+00:00'),
  (3, '仓库管理', 1, '2026-06-28T15:11:31.668236+00:00'),
  (4, '生产/计划', 1, '2026-06-28T15:11:59.401550+00:00');

-- Data from app_data/accounts.sqlite3:users (2 rows)
INSERT INTO `users` (`id`, `username`, `password_hash`, `name`, `phone`, `email`, `role_id`, `is_active`, `is_superuser`, `created_at`) VALUES
  (1, 'admin', 'cd59b1f7563e0bf59f8728e5da9de10c$7076c1da85aa4789b49919019225865cc4bb97e74b9dc317fb8efd683aeb9895', '系统管理员', '', '', 1, 1, 1, '2026-06-23T16:16:04.871349+00:00'),
  (2, 'Dxwen', 'fab71da60bcdad75e2a9f0fcd2a6c275$cf6b34cfa663341f39495226b7fddc262b149f3417382bfe5037c4e58bbb6208', '戴晓文', '17673654771', '1924167890@qq.com', 2, 1, 0, '2026-06-25T14:59:34.433082+00:00');

-- Data from app_data/accounts.sqlite3:role_permissions (16 rows)
INSERT INTO `role_permissions` (`role_id`, `codename`) VALUES
  (1, 'action_permissions_save'),
  (1, 'action_roles_delete'),
  (1, 'action_roles_save'),
  (1, 'action_users_delete'),
  (1, 'action_users_reset_password'),
  (1, 'action_users_save'),
  (1, 'nav_accounts_permissions'),
  (1, 'nav_accounts_roles'),
  (1, 'nav_accounts_users'),
  (1, 'nav_contract_history'),
  (1, 'nav_contract_new'),
  (1, 'nav_production_bom'),
  (1, 'nav_production_inventory'),
  (1, 'nav_reconciliation'),
  (2, 'nav_contract_history'),
  (2, 'nav_contract_new');

-- Data from app_data/suppliers.sqlite3:suppliers (11 rows)
INSERT INTO `suppliers` (`id`, `created_at`, `company_name`, `contact_name`, `phone`, `address`, `tax_number`, `account_number`, `bank_branch`) VALUES
  (1, '2026-06-27 22:47:42', '深圳市晨旭光电有限公司', '刘伟', '17815171086', '深圳市南山区南头街道大汪山社区桃园东路1号西海明珠花园F座2011-3', '91440300MAEW3BHB6M', '15628170100049', '平安银行深圳平湖支行'),
  (2, '2026-06-27 22:48:36', '深圳市赛缘电子有限公司', '伍总/陈小姐', '18684589833', '深圳市宝安区燕罗街道川社区长堤路4号汇威科技园厂房B5栋402', '', '', ''),
  (3, '2026-06-27 22:50:43', '深圳市昊灿光电科技有限公司', '潘小姐', '19328737206', '东莞市塘厦镇田心永发工业城丁栋2楼兰15013626791(退货信息)', '', '', ''),
  (4, '2026-06-27 22:55:18', '深圳市双禹盛泰科技有限公司', '刘旭', '18927425255', '深圳市宝安区石岩街道塘头社区塘头一号路创维创新谷6#楼6#-0908', '', '', ''),
  (5, '2026-06-29 23:06:59', '深圳市沛宏实业有限公司', '刘一', '13631665874', '随便填的测试地址', '', '', ''),
  (6, '2026-06-29 23:08:18', '深圳市安达通光电有限公司', '陈志强', '18320750206', '深圳市光明区汇业路8号汇业科技园2A307', '', '', ''),
  (7, '2026-06-29 23:32:52', '深圳市隆深显示科技有限公司', '戴晓文', '18928414874', '宝安区沙井街道丽城工业园N栋三楼', '', '', ''),
  (8, '2026-06-29 23:34:44', '深圳市鑫浩然电子科技有限公司', '易庆林', '13800000001', '测试地址', '', '', ''),
  (9, '2026-06-29 23:36:59', '深圳市创德鑫光电科技有限公司', '张杰中', '19065184188', '广东省深圳市宝安区石岩街道创业路罗租社区第五工业区3栋4楼', '', '', ''),
  (10, '2026-06-30 10:00:06', '深圳市倬凯科技有限公司', '钟先勇', '158802633080', '深圳市宝安区福永街道合一凤凰智慧港2栋123', '', '443066072013008127949', '交通银行股份有限公司深圳松岗支行'),
  (12, '2026-07-02 15:43:09', '自制', '戴晓文', '18728414874', '深圳市宝安区沙井街道丽城工业园', '', '', '');

ALTER TABLE `orders` AUTO_INCREMENT = 2;
ALTER TABLE `order_attachments` AUTO_INCREMENT = 1;
ALTER TABLE `inventory_items` AUTO_INCREMENT = 14;
ALTER TABLE `bom_records` AUTO_INCREMENT = 8;
ALTER TABLE `bom_components` AUTO_INCREMENT = 41;
ALTER TABLE `roles` AUTO_INCREMENT = 5;
ALTER TABLE `users` AUTO_INCREMENT = 3;
ALTER TABLE `suppliers` AUTO_INCREMENT = 13;

SET FOREIGN_KEY_CHECKS = 1;

-- Verification queries:
-- SELECT COUNT(*) FROM `orders`; -- expected 1
-- SELECT COUNT(*) FROM `inventory_items`; -- expected 13
-- SELECT COUNT(*) FROM `bom_records`; -- expected 6
-- SELECT COUNT(*) FROM `bom_components`; -- expected 35
-- SELECT COUNT(*) FROM `roles`; -- expected 4
-- SELECT COUNT(*) FROM `users`; -- expected 2
-- SELECT COUNT(*) FROM `role_permissions`; -- expected 16
-- SELECT COUNT(*) FROM `suppliers`; -- expected 11
