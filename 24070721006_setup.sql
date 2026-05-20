-- ================================================================
-- PRN_setup.sql
-- Student Performance Analyzer
-- ================================================================

-- ================================================================
-- DATABASE
-- ================================================================

CREATE DATABASE IF NOT EXISTS spa_db 
CHARACTER SET utf8mb4 
COLLATE utf8mb4_unicode_ci;

USE spa_db;

-- ================================================================
-- TABLES
-- ================================================================

CREATE TABLE users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) UNIQUE COLLATE utf8mb4_unicode_ci NOT NULL,
    password_hash CHAR(64) NOT NULL,
    role ENUM('admin','faculty','student') NOT NULL,
    is_active BOOLEAN DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE students (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    department VARCHAR(50) NOT NULL,
    marks INT DEFAULT 0,
    user_id INT,
    enrolled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL,
    CHECK (marks BETWEEN 0 AND 100)
);

CREATE TABLE audit_log (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT,
    action VARCHAR(50) NOT NULL,
    details TEXT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

-- ================================================================
-- VIEWS
-- ================================================================

CREATE VIEW v_student_grades AS
SELECT s.*,
    CASE
        WHEN marks >= 90 THEN 'A'
        WHEN marks >= 75 THEN 'B'
        WHEN marks >= 60 THEN 'C'
        WHEN marks >= 40 THEN 'D'
        ELSE 'F'
    END AS grade
FROM students s;

CREATE VIEW v_dept_summary AS
SELECT department,
    COUNT(*) AS total,
    ROUND(AVG(marks), 2) AS avg_marks,
    MAX(marks) AS highest,
    MIN(marks) AS lowest
FROM students
GROUP BY department;

CREATE VIEW v_top_performers AS
SELECT s.id, s.name, s.department, s.marks,
    CASE
        WHEN marks >= 90 THEN 'A'
        WHEN marks >= 75 THEN 'B'
        WHEN marks >= 60 THEN 'C'
        WHEN marks >= 40 THEN 'D'
        ELSE 'F'
    END AS grade
FROM students s
ORDER BY marks DESC
LIMIT 10;

-- ================================================================
-- STORED PROCEDURES
-- ================================================================

DELIMITER //

CREATE PROCEDURE GetDeptLeaderboard()
BEGIN
    SELECT department,
        ROUND(AVG(marks), 2) AS avg_marks,
        COUNT(*) AS student_count,
        MAX(marks) AS top_score
    FROM students
    GROUP BY department
    ORDER BY avg_marks DESC;
END //

CREATE PROCEDURE GetFullStudentReport()
BEGIN
    SELECT s.id, s.name, s.department, s.marks,
        CASE
            WHEN marks >= 90 THEN 'A'
            WHEN marks >= 75 THEN 'B'
            WHEN marks >= 60 THEN 'C'
            WHEN marks >= 40 THEN 'D'
            ELSE 'F'
        END AS grade,
        s.enrolled_at
    FROM students s
    ORDER BY s.department, s.marks DESC;
END //

DELIMITER ;

-- ================================================================
-- TRIGGERS
-- ================================================================

CREATE TRIGGER after_student_delete
AFTER DELETE ON students
FOR EACH ROW
INSERT INTO audit_log(user_id, action, details)
VALUES (OLD.user_id, 'DELETE_STUDENT',
        CONCAT('Deleted student: ', OLD.name, 
               ' | Dept: ', OLD.department,
               ' | Marks: ', OLD.marks));

-- ================================================================
-- GRANTS
-- ================================================================

CREATE USER IF NOT EXISTS 'spa_admin'@'localhost' IDENTIFIED BY 'admin_pass';
GRANT SELECT,INSERT,UPDATE,DELETE,CREATE,DROP ON spa_db.* TO 'spa_admin'@'localhost';

CREATE USER IF NOT EXISTS 'spa_faculty'@'localhost' IDENTIFIED BY 'faculty_pass';
GRANT SELECT,INSERT,UPDATE ON spa_db.students TO 'spa_faculty'@'localhost';
GRANT SELECT ON spa_db.users TO 'spa_faculty'@'localhost';
GRANT INSERT ON spa_db.audit_log TO 'spa_faculty'@'localhost';

CREATE USER IF NOT EXISTS 'spa_student'@'localhost' IDENTIFIED BY 'student_pass';
GRANT SELECT ON spa_db.students TO 'spa_student'@'localhost';
GRANT SELECT ON spa_db.users TO 'spa_student'@'localhost';

FLUSH PRIVILEGES;

-- ================================================================
-- SAMPLE DATA
-- ================================================================

INSERT INTO users (username, password_hash, role) VALUES
('Dinesh',      SHA2('Dinesh@123', 256), 'admin'),
('Priya',       SHA2('Priya@456',  256), 'faculty'),
('Rohit',       SHA2('Rohit@456',  256), 'faculty'),
('arjun_cse',   SHA2('Arjun@789',  256), 'student'),
('sneha_aiml',  SHA2('Sneha@789',  256), 'student'),
('karan_cst',   SHA2('Karan@789',  256), 'student'),
('meera_cse',   SHA2('Meera@789',  256), 'student'),
('rahul_aiml',  SHA2('Rahul@789',  256), 'student'),
('zoya_cst',    SHA2('Zoya@789',   256), 'student'),
('vivek_cse',   SHA2('Vivek@789',  256), 'student'),
('pooja_cst',   SHA2('Pooja@789',  256), 'student'),
('aarav_aiml',  SHA2('Aarav@789',  256), 'student'),
('ishaan_cse',  SHA2('Ishaan@789', 256), 'student'),
('ananya_cst',  SHA2('Ananya@789', 256), 'student'),
('dev_aiml',    SHA2('Dev@789',    256), 'student');

INSERT INTO students (name, department, marks, user_id) VALUES
('Arjun Malhotra',   'CSE',  95,  4),
('Sneha Iyer',       'AIML', 82,  5),
('Karan Desai',      'CST',  67,  6),
('Meera Nambiar',    'CSE',  78,  7),
('Rahul Bhosale',    'AIML', 45,  8),
('Zoya Siddiqui',    'CST',  92,  9),
('Vivek Krishnan',   'CSE',  35,  10),
('Pooja Patwardhan', 'CST',  61,  11),
('Aarav Shah',       'AIML', 91,  12),
('Ishaan Kapoor',    'CSE',  88,  13),
('Ananya Mehta',     'CST',  55,  14),
('Dev Patel',        'AIML', 63,  15);