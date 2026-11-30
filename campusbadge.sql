-- =====================================================================
-- campusbadge.sql
-- CampusBadge - Organization Membership & Badge Tracker
-- Import in phpMyAdmin: Import tab -> choose this file -> Go.
-- Works on XAMPP's MariaDB (CHECK constraints need MariaDB 10.2.1+ / MySQL 8.0.16+).
--
-- WARNING: the DROP DATABASE line below deletes any existing "campusbadge"
-- database. Remove it if you want to keep existing data.
-- =====================================================================

DROP DATABASE IF EXISTS campusbadge;
CREATE DATABASE campusbadge
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
USE campusbadge;

-- ---------------------------------------------------------------------
-- A. students
-- student_id is VARCHAR because school IDs usually look like '2024-0001'.
-- ---------------------------------------------------------------------
CREATE TABLE students (
  student_id  VARCHAR(20)  NOT NULL,
  full_name   VARCHAR(100) NOT NULL,
  course      VARCHAR(100) NOT NULL,
  created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (student_id),
  CONSTRAINT chk_students_name CHECK (CHAR_LENGTH(TRIM(full_name)) > 0)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- B. organizations
-- ---------------------------------------------------------------------
CREATE TABLE organizations (
  organization_id   INT UNSIGNED NOT NULL AUTO_INCREMENT,
  organization_name VARCHAR(100) NOT NULL,
  description       TEXT         NULL,
  date_created      DATE         NOT NULL DEFAULT (CURRENT_DATE),
  PRIMARY KEY (organization_id),
  UNIQUE KEY uq_organization_name (organization_name)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- C. memberships
-- One student can join one organization only once (uq_membership).
-- An 'Officer' must have an officer_position; a 'Member' must not.
-- ---------------------------------------------------------------------
CREATE TABLE memberships (
  membership_id    INT UNSIGNED NOT NULL AUTO_INCREMENT,
  student_id       VARCHAR(20)  NOT NULL,
  organization_id  INT UNSIGNED NOT NULL,
  membership_date  DATE         NOT NULL DEFAULT (CURRENT_DATE),
  member_role      ENUM('Member','Officer') NOT NULL DEFAULT 'Member',
  officer_position VARCHAR(80)  NULL,
  PRIMARY KEY (membership_id),
  UNIQUE KEY uq_membership (student_id, organization_id),
  CONSTRAINT fk_memberships_student
    FOREIGN KEY (student_id) REFERENCES students (student_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_memberships_org
    FOREIGN KEY (organization_id) REFERENCES organizations (organization_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT chk_officer_position CHECK (
    (member_role = 'Officer' AND officer_position IS NOT NULL AND CHAR_LENGTH(TRIM(officer_position)) > 0)
    OR (member_role = 'Member' AND officer_position IS NULL)
  )
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- D. events
-- "Upcoming" / "Past" is calculated from start/end time (see views below),
-- so there is no status column that could go out of date.
-- ---------------------------------------------------------------------
CREATE TABLE events (
  event_id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
  organization_id   INT UNSIGNED NOT NULL,
  event_title       VARCHAR(150) NOT NULL,
  event_description TEXT         NULL,
  location          VARCHAR(150) NOT NULL,
  start_datetime    DATETIME     NOT NULL,
  end_datetime      DATETIME     NOT NULL,
  PRIMARY KEY (event_id),
  KEY idx_events_start (start_datetime),
  CONSTRAINT fk_events_org
    FOREIGN KEY (organization_id) REFERENCES organizations (organization_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT chk_event_times CHECK (end_datetime > start_datetime)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- E. event_attendance
-- One check-in per student per event (uq_attendance).
-- ---------------------------------------------------------------------
CREATE TABLE event_attendance (
  attendance_id    INT UNSIGNED NOT NULL AUTO_INCREMENT,
  event_id         INT UNSIGNED NOT NULL,
  student_id       VARCHAR(20)  NOT NULL,
  check_in_datetime DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (attendance_id),
  UNIQUE KEY uq_attendance (event_id, student_id),
  CONSTRAINT fk_attendance_event
    FOREIGN KEY (event_id) REFERENCES events (event_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_attendance_student
    FOREIGN KEY (student_id) REFERENCES students (student_id)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- F. volunteer_hours
-- hours must be > 0 (chk_volunteer_hours).
-- event_id is optional; if the event is deleted the hours are KEPT and
-- event_id becomes NULL (ON DELETE SET NULL).
-- ---------------------------------------------------------------------
CREATE TABLE volunteer_hours (
  volunteer_id    INT UNSIGNED  NOT NULL AUTO_INCREMENT,
  student_id      VARCHAR(20)   NOT NULL,
  organization_id INT UNSIGNED  NOT NULL,
  event_id        INT UNSIGNED  NULL,
  hours           DECIMAL(5,2)  NOT NULL,
  activity_description VARCHAR(255) NOT NULL,
  date_recorded   DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (volunteer_id),
  CONSTRAINT fk_volunteer_student
    FOREIGN KEY (student_id) REFERENCES students (student_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_volunteer_org
    FOREIGN KEY (organization_id) REFERENCES organizations (organization_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_volunteer_event
    FOREIGN KEY (event_id) REFERENCES events (event_id)
    ON DELETE SET NULL ON UPDATE CASCADE,
  CONSTRAINT chk_volunteer_hours CHECK (hours > 0)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- G. badge_definitions
-- This table doubles as the settings table: change the thresholds here
-- (required_attendance_count / required_volunteer_hours) and nothing
-- else needs to change.
--   Attendance : needs required_attendance_count, no volunteer hours
--   Leadership : needs neither (it is based on officer role)
--   Volunteer  : needs required_volunteer_hours, no attendance count
-- ---------------------------------------------------------------------
CREATE TABLE badge_definitions (
  badge_id                  INT UNSIGNED NOT NULL AUTO_INCREMENT,
  badge_type                ENUM('Attendance','Leadership','Volunteer') NOT NULL,
  badge_title               VARCHAR(80)  NOT NULL,
  badge_description         VARCHAR(255) NOT NULL,
  required_attendance_count INT UNSIGNED NULL,
  required_volunteer_hours  DECIMAL(6,2) NULL,
  PRIMARY KEY (badge_id),
  UNIQUE KEY uq_badge_title (badge_title),
  CONSTRAINT chk_badge_requirements CHECK (
    (badge_type = 'Attendance' AND required_attendance_count IS NOT NULL
        AND required_attendance_count > 0 AND required_volunteer_hours IS NULL)
    OR (badge_type = 'Leadership' AND required_attendance_count IS NULL
        AND required_volunteer_hours IS NULL)
    OR (badge_type = 'Volunteer' AND required_volunteer_hours IS NOT NULL
        AND required_volunteer_hours > 0 AND required_attendance_count IS NULL)
  )
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- H. student_badges
-- ---------------------------------------------------------------------
CREATE TABLE student_badges (
  student_badge_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  student_id       VARCHAR(20)  NOT NULL,
  badge_id         INT UNSIGNED NOT NULL,
  date_unlocked    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (student_badge_id),
  UNIQUE KEY uq_student_badge (student_id, badge_id),
  CONSTRAINT fk_sb_student
    FOREIGN KEY (student_id) REFERENCES students (student_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_sb_badge
    FOREIGN KEY (badge_id) REFERENCES badge_definitions (badge_id)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB;

-- =====================================================================
-- VIEWS (read-only helpers for the Dashboard / Events pages)
-- =====================================================================

-- Events with the organization name and a calculated status.
CREATE VIEW v_events_with_status AS
SELECT e.event_id, e.event_title, e.event_description, e.location,
       e.start_datetime, e.end_datetime,
       o.organization_id, o.organization_name,
       CASE
         WHEN e.start_datetime > NOW() THEN 'Upcoming'
         WHEN e.end_datetime   < NOW() THEN 'Past'
         ELSE 'Ongoing'
       END AS event_status
FROM events e
JOIN organizations o ON o.organization_id = e.organization_id;

-- Attendance total per student (students with 0 attendance still appear).
CREATE VIEW v_attendance_totals AS
SELECT s.student_id, s.full_name, COUNT(a.attendance_id) AS attendance_count
FROM students s
LEFT JOIN event_attendance a ON a.student_id = s.student_id
GROUP BY s.student_id, s.full_name;

-- Volunteer hours total per student.
CREATE VIEW v_volunteer_totals AS
SELECT s.student_id, s.full_name,
       COALESCE(SUM(v.hours), 0) AS total_volunteer_hours
FROM students s
LEFT JOIN volunteer_hours v ON v.student_id = s.student_id
GROUP BY s.student_id, s.full_name;

-- Highest attendance milestone reached (NULL if none reached yet).
CREATE VIEW v_attendance_milestones AS
SELECT t.student_id, t.full_name, t.attendance_count,
       (SELECT b.badge_title
          FROM badge_definitions b
         WHERE b.badge_type = 'Attendance'
           AND b.required_attendance_count <= t.attendance_count
         ORDER BY b.required_attendance_count DESC
         LIMIT 1) AS attendance_milestone
FROM v_attendance_totals t;

-- Combined progress overview used by the dashboard.
CREATE VIEW v_student_progress AS
SELECT t.student_id, t.full_name, s.course,
       t.attendance_count, m.attendance_milestone,
       v.total_volunteer_hours,
       (SELECT COUNT(*) FROM memberships ms
         WHERE ms.student_id = t.student_id) AS organizations_joined,
       (SELECT COUNT(*) FROM memberships ms
         WHERE ms.student_id = t.student_id
           AND ms.member_role = 'Officer') AS officer_roles,
       (SELECT COUNT(*) FROM student_badges sb
         WHERE sb.student_id = t.student_id) AS badges_unlocked
FROM v_attendance_totals t
JOIN students s ON s.student_id = t.student_id
JOIN v_attendance_milestones m ON m.student_id = t.student_id
JOIN v_volunteer_totals v ON v.student_id = t.student_id;

-- =====================================================================
-- BADGE DEFINITIONS (CONFIGURABLE PLACEHOLDERS)
-- Your documentation names the four attendance milestones and the three
-- badge types, but gives NO numbers. The numbers below (1, 5, 10, 20 and
-- 10 hours) are SAMPLE VALUES I chose so you can test. Replace them with
-- your real requirements:
--   UPDATE badge_definitions SET required_attendance_count = 3
--    WHERE badge_title = 'Active Member';
-- =====================================================================
INSERT INTO badge_definitions
  (badge_type, badge_title, badge_description, required_attendance_count, required_volunteer_hours)
VALUES
  ('Attendance','Getting Started',  'Attended your first events.',            1,  NULL),
  ('Attendance','Active Member',    'Attending events regularly.',            5,  NULL),
  ('Attendance','Consistent Member','Consistently attending events.',        10,  NULL),
  ('Attendance','Legendary Attendee','A true campus event regular.',         20,  NULL),
  ('Leadership','Organization Officer','Holds an officer position in an organization.', NULL, NULL),
  ('Volunteer', 'Volunteer Badge',  'Reached the required volunteer hours.', NULL, 10.00);

-- =====================================================================
-- SAMPLE DATA FOR TESTING (all values are made up)
-- Event dates are relative to the moment you import, so there are always
-- both past and upcoming events.
-- =====================================================================
INSERT INTO students (student_id, full_name, course) VALUES
  ('2024-0001', 'Ana Reyes',      'BS Information Technology'),
  ('2024-0002', 'Ben Santos',     'BS Computer Science'),
  ('2024-0003', 'Carla Mendoza',  'BS Information Systems'),
  ('2024-0004', 'Dan Villanueva', 'BS Information Technology'),
  ('2024-0005', 'Ella Cruz',      'BS Computer Science'),
  ('2024-0006', 'Fred Navarro',   'BS Information Technology');

INSERT INTO organizations (organization_name, description, date_created) VALUES
  ('Coding Club',        'Students who enjoy programming and building projects.', '2023-08-15'),
  ('Community Outreach', 'Volunteer programs and community service activities.',  '2022-06-01'),
  ('Campus Arts Society','Art, music, and cultural events on campus.',            '2021-09-10');

INSERT INTO memberships (student_id, organization_id, membership_date, member_role, officer_position) VALUES
  ('2024-0001', 1, '2024-08-20', 'Officer', 'President'),
  ('2024-0001', 2, '2024-09-01', 'Member',  NULL),
  ('2024-0002', 1, '2024-08-22', 'Member',  NULL),
  ('2024-0002', 3, '2024-09-05', 'Member',  NULL),
  ('2024-0003', 2, '2024-08-25', 'Officer', 'Volunteer Coordinator'),
  ('2024-0004', 1, '2024-09-02', 'Member',  NULL),
  ('2024-0005', 3, '2024-09-10', 'Member',  NULL);
-- Student 2024-0006 has not joined any organization (tests the Organizations page).

INSERT INTO events (organization_id, event_title, event_description, location, start_datetime, end_datetime) VALUES
  (1, 'Intro to Python Workshop', 'Beginner workshop.',       'Computer Lab 1', DATE_SUB(NOW(), INTERVAL 40 DAY), DATE_ADD(DATE_SUB(NOW(), INTERVAL 40 DAY), INTERVAL 3 HOUR)),
  (1, 'Hackathon Night',          'Overnight coding event.',  'Auditorium',     DATE_SUB(NOW(), INTERVAL 30 DAY), DATE_ADD(DATE_SUB(NOW(), INTERVAL 30 DAY), INTERVAL 8 HOUR)),
  (2, 'Tree Planting Day',        'Community tree planting.', 'City Park',      DATE_SUB(NOW(), INTERVAL 20 DAY), DATE_ADD(DATE_SUB(NOW(), INTERVAL 20 DAY), INTERVAL 5 HOUR)),
  (3, 'Open Mic Afternoon',       'Music and poetry.',        'Student Plaza',  DATE_SUB(NOW(), INTERVAL 10 DAY), DATE_ADD(DATE_SUB(NOW(), INTERVAL 10 DAY), INTERVAL 3 HOUR)),
  (1, 'Web Dev Bootcamp',         'HTML, CSS, and Flask.',    'Computer Lab 2', DATE_ADD(NOW(), INTERVAL 7 DAY),  DATE_ADD(DATE_ADD(NOW(), INTERVAL 7 DAY), INTERVAL 4 HOUR)),
  (2, 'Food Drive',               'Collecting donations.',    'Gymnasium',      DATE_ADD(NOW(), INTERVAL 14 DAY), DATE_ADD(DATE_ADD(NOW(), INTERVAL 14 DAY), INTERVAL 4 HOUR));

INSERT INTO event_attendance (event_id, student_id, check_in_datetime) VALUES
  (1, '2024-0001', DATE_SUB(NOW(), INTERVAL 40 DAY)),
  (2, '2024-0001', DATE_SUB(NOW(), INTERVAL 30 DAY)),
  (3, '2024-0001', DATE_SUB(NOW(), INTERVAL 20 DAY)),
  (1, '2024-0002', DATE_SUB(NOW(), INTERVAL 40 DAY)),
  (4, '2024-0002', DATE_SUB(NOW(), INTERVAL 10 DAY)),
  (3, '2024-0003', DATE_SUB(NOW(), INTERVAL 20 DAY)),
  (2, '2024-0004', DATE_SUB(NOW(), INTERVAL 30 DAY));

INSERT INTO volunteer_hours (student_id, organization_id, event_id, hours, activity_description) VALUES
  ('2024-0001', 2, 3,    5.00, 'Planted trees and set up the venue.'),
  ('2024-0003', 2, 3,    6.50, 'Led the planting crew.'),
  ('2024-0003', 2, NULL, 4.00, 'Packed relief goods.'),
  ('2024-0002', 3, NULL, 2.00, 'Helped set up the stage.');

-- student_badges is intentionally left empty: the Python badge classes
-- calculate and award badges (see models.py / campusbadge_db.py).
