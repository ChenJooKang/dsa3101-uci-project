USE uci;

-- 1. Drop existing tables (optional safety step)

DROP TABLE IF EXISTS time_off_records;
DROP TABLE IF EXISTS earned_claim_status;
DROP TABLE IF EXISTS supervisor_action_history;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS notifications;
DROP TABLE IF EXISTS global_settings;

-- 2. Create Tables

CREATE TABLE time_off_records (
  id INT AUTO_INCREMENT PRIMARY KEY,
  title VARCHAR(255) NULL,
  request_type VARCHAR(100) NULL,
  hours_to_clear VARCHAR(50) NULL,
  date_earned DATE NULL,
  hours_earned DECIMAL(6,2) NULL,
  leave_description VARCHAR(255) NULL,
  staff_name VARCHAR(100) NULL,
  responder_email VARCHAR(120) NULL,
  start_date DATE NULL,
  end_date DATE NULL,
  start_time TIME NULL,
  end_time TIME NULL,
  approval_status VARCHAR(50) NULL,
  supervisor_name VARCHAR(100) NULL,
  supervisor_email VARCHAR(120) NULL,
  expiry_date DATE NULL,
  created_date DATETIME NULL,
  hours_to_clear_num DECIMAL(6,2) NULL,
  leave_duration_days INT NULL,
  is_application TINYINT NULL,
  balance_after_claim DECIMAL(8,2) NULL,
  cumulative_balance DECIMAL(8,2) NULL,
  approval_flag TINYINT NULL,
  attachment_path VARCHAR(255)
);

CREATE TABLE earned_claim_status (
  staff_name VARCHAR(100) NULL,
  date_earned DATE NULL,
  expiry_date DATE NULL,
  hours_earned DECIMAL(6,2) NULL,
  hours_used DECIMAL(6,2) NULL,
  remaining_hours DECIMAL(6,2) NULL,
  claim_status VARCHAR(50) NULL,
  approval_status VARCHAR(20) NULL,
  supervisor_name VARCHAR(100) NULL,
  leave_description TEXT NULL
);

CREATE TABLE supervisor_action_history (
  id INT AUTO_INCREMENT PRIMARY KEY,
  record_id INT NOT NULL,
  staff_name VARCHAR(100),
  supervisor_name VARCHAR(100),
  action_type VARCHAR(50),  -- 'Approved', 'Rejected', 'Auto Extended', etc.
  action_reason VARCHAR(255) NULL,
  old_expiry_date DATE NULL,
  new_expiry_date DATE NULL,
  action_timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE users (
	id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(100) NOT NULL UNIQUE,
    password_hash VARCHAR(256) NOT NULL,
    -- ENUM is used to restrict the values to just these 3 categories
    user_role ENUM('staff', 'supervisor', 'admin') NOT NULL
);

CREATE TABLE notifications (
    id INT AUTO_INCREMENT PRIMARY KEY,
    staff_name VARCHAR(100),
    message TEXT,
    is_read BOOLEAN DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE global_settings (
	id INT AUTO_INCREMENT PRIMARY KEY,
    setting_key VARCHAR(100) NOT NULL UNIQUE,
    setting_value VARCHAR(100)
);

-- Initialise default values for `global_settings` table

INSERT INTO global_settings(setting_key, setting_value)
VALUES
  ('min_hours', '1'),
  ('max_staff_day', '3'),
  ('expiry_months', '3'),
  ('notify_days', '14');
-- 3. Import Data from CSV Files

-- 3.1 Import time_off_records
LOAD DATA INFILE '/var/lib/mysql-files/cleaned_time_off_data.csv'
INTO TABLE time_off_records
FIELDS TERMINATED BY ','
OPTIONALLY ENCLOSED BY '"'
LINES TERMINATED BY '\n'
IGNORE 1 ROWS
(
  title,
  request_type,
  hours_to_clear,
  @date_earned,
  @hours_earned,
  leave_description,
  staff_name,
  responder_email,
  @start_date,
  @end_date,
  approval_status,
  supervisor_name,
  supervisor_email,
  @expiry_date,
  @created_date,
  @hours_to_clear_num,
  @leave_duration_days,
  @is_application,
  @balance_after_claim,
  @cumulative_balance,
  @approval_flag
)
SET
  date_earned         = NULLIF(@date_earned, ''),
  hours_earned        = NULLIF(@hours_earned, ''),
  start_date          = NULLIF(@start_date, ''),
  end_date            = NULLIF(@end_date, ''),
  expiry_date         = NULLIF(@expiry_date, ''),
  created_date        = NULLIF(@created_date, ''),
  hours_to_clear_num  = NULLIF(@hours_to_clear_num, ''),
  leave_duration_days = NULLIF(@leave_duration_days, ''),
  is_application      = NULLIF(@is_application, ''),
  balance_after_claim = NULLIF(@balance_after_claim, ''),
  cumulative_balance  = NULLIF(@cumulative_balance, ''),
  approval_flag       = NULLIF(@approval_flag, '');

-- 3.2 Import earned_claim_status

LOAD DATA INFILE '/var/lib/mysql-files/earned_claim_status.csv'
INTO TABLE earned_claim_status
FIELDS TERMINATED BY ',' 
OPTIONALLY ENCLOSED BY '"'
LINES TERMINATED BY '\r\n'   -- handles Windows-style newlines
IGNORE 1 LINES
(
  staff_name,
  @date_earned,
  @expiry_date,
  @hours_earned,
  @hours_used,
  @remaining_hours,
  claim_status,
  approval_status,
  supervisor_name,
  leave_description
)
SET
  date_earned     = STR_TO_DATE(@date_earned, '%d-%m-%y'),
  expiry_date     = STR_TO_DATE(@expiry_date, '%d-%m-%y'),
  hours_earned    = NULLIF(@hours_earned, ''),
  hours_used      = NULLIF(@hours_used, ''),
  remaining_hours = NULLIF(@remaining_hours, '');


-- 4. Verification Queries (optional)
SHOW TABLES;

SELECT 
  (SELECT COUNT(*) FROM time_off_records) AS time_off_records_rows,
  (SELECT COUNT(*) FROM earned_claim_status) AS earned_claim_status_rows;
