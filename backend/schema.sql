-- ITETS schema — MySQL 8, InnoDB, utf8mb4.
-- Re-runnable: drops and recreates every table (data is lost).
-- Statements are plain ';'-terminated (no DELIMITER blocks) so this file can be
-- run by the mysql client or split on ';' by db.run_sql_file().

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS audit_log;
DROP TABLE IF EXISTS history_event;
DROP TABLE IF EXISTS assignment;
DROP TABLE IF EXISTS equipment;
DROP TABLE IF EXISTS app_user;
DROP TABLE IF EXISTS employee;
DROP TABLE IF EXISTS location;
DROP TABLE IF EXISTS department;
SET FOREIGN_KEY_CHECKS = 1;

CREATE TABLE department (
  id   INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(80)  NOT NULL,
  UNIQUE KEY uq_department_name (name)
) ENGINE=InnoDB;

CREATE TABLE location (
  id   INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(80)  NOT NULL,
  UNIQUE KEY uq_location_name (name)
) ENGINE=InnoDB;

-- NFR-08 privacy: name, department and work email only. No phone, address or birth date.
CREATE TABLE employee (
  id            INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  full_name     VARCHAR(120) NOT NULL,
  email         VARCHAR(160) NOT NULL,
  department_id INT UNSIGNED NOT NULL,
  active        BOOLEAN      NOT NULL DEFAULT TRUE,
  UNIQUE KEY uq_employee_email (email),
  KEY ix_employee_name (full_name),
  CONSTRAINT fk_employee_department FOREIGN KEY (department_id) REFERENCES department (id)
) ENGINE=InnoDB;

CREATE TABLE app_user (
  id            INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  username      VARCHAR(60)  NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  role          ENUM('admin','staff','viewer') NOT NULL,
  active        BOOLEAN      NOT NULL DEFAULT TRUE,
  created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_app_user_username (username)
) ENGINE=InnoDB;

-- Nullable columns exist only so imported legacy records can be incomplete;
-- the API still requires them on create/edit.
CREATE TABLE equipment (
  asset_tag         VARCHAR(20) NOT NULL PRIMARY KEY,
  serial_number     VARCHAR(50) NULL,
  device_type       VARCHAR(40) NULL,
  `condition`       ENUM('New','Good','Fair','Poor') NULL,
  purchase_date     DATE NULL,
  warranty_end_date DATE NULL,
  lifecycle_status  ENUM('Available','Assigned','Under maintenance','Retired','Lost') NOT NULL,
  location_id       INT UNSIGNED NULL,
  created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_equipment_serial (serial_number),       -- many NULLs allowed
  KEY ix_equipment_status (lifecycle_status),
  KEY ix_equipment_type (device_type),
  KEY ix_equipment_warranty (warranty_end_date),
  CONSTRAINT fk_equipment_location FOREIGN KEY (location_id) REFERENCES location (id)
) ENGINE=InnoDB;

CREATE TABLE assignment (
  id            INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  asset_tag     VARCHAR(20)  NOT NULL,
  employee_id   INT UNSIGNED NULL,
  department_id INT UNSIGNED NULL,
  assigned_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  assigned_by   VARCHAR(60)  NOT NULL,
  returned_at   DATETIME     NULL,
  returned_by   VARCHAR(60)  NULL,
  -- exactly one holder: an employee XOR a department
  CONSTRAINT chk_assignment_one_holder CHECK ((employee_id IS NULL) <> (department_id IS NULL)),
  -- DB rule 1: at most one active (unreturned) assignment per asset.
  -- Returned rows get NULL here, and a UNIQUE key allows many NULLs.
  active_tag VARCHAR(20) AS (IF(returned_at IS NULL, asset_tag, NULL)) STORED,
  UNIQUE KEY one_active_assignment (active_tag),
  KEY ix_assignment_tag (asset_tag),
  KEY ix_assignment_employee (employee_id),
  KEY ix_assignment_department (department_id),
  CONSTRAINT fk_assignment_equipment  FOREIGN KEY (asset_tag)     REFERENCES equipment (asset_tag),
  CONSTRAINT fk_assignment_employee   FOREIGN KEY (employee_id)   REFERENCES employee (id),
  CONSTRAINT fk_assignment_department FOREIGN KEY (department_id) REFERENCES department (id)
) ENGINE=InnoDB;

CREATE TABLE history_event (
  id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  asset_tag  VARCHAR(20) NOT NULL,
  event_type VARCHAR(40) NOT NULL,
  details    JSON        NOT NULL,
  actor      VARCHAR(60) NOT NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  KEY ix_history_tag_time (asset_tag, created_at),
  CONSTRAINT fk_history_equipment FOREIGN KEY (asset_tag) REFERENCES equipment (asset_tag)
) ENGINE=InnoDB;

-- Sign-ins (success and failure) and user-account changes.
CREATE TABLE audit_log (
  id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  actor      VARCHAR(60)  NOT NULL,
  action     VARCHAR(60)  NOT NULL,
  target     VARCHAR(255) NULL,
  created_at DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  KEY ix_audit_time (created_at)
) ENGINE=InnoDB;

-- DB rule 2: history_event and audit_log are append-only.
CREATE TRIGGER history_event_no_update BEFORE UPDATE ON history_event FOR EACH ROW
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'history_event is append-only: UPDATE is not allowed';

CREATE TRIGGER history_event_no_delete BEFORE DELETE ON history_event FOR EACH ROW
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'history_event is append-only: DELETE is not allowed';

CREATE TRIGGER audit_log_no_update BEFORE UPDATE ON audit_log FOR EACH ROW
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'audit_log is append-only: UPDATE is not allowed';

CREATE TRIGGER audit_log_no_delete BEFORE DELETE ON audit_log FOR EACH ROW
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'audit_log is append-only: DELETE is not allowed';
