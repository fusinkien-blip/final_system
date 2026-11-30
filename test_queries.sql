-- =====================================================================
-- test_queries.sql - run these in phpMyAdmin (select the campusbadge
-- database -> SQL tab -> paste ONE query at a time -> Go).
-- Student '2024-0001' is the sample student used below.
-- =====================================================================

-- 1. Verify all tables exist (expect 8 tables + 5 views)
SHOW FULL TABLES FROM campusbadge;

-- 2. Dashboard: student info
SELECT student_id, full_name, course, created_at
FROM students WHERE student_id = '2024-0001';

-- 3. Dashboard: joined organizations (membership list)
SELECT o.organization_name, m.membership_date, m.member_role, m.officer_position
FROM memberships m
JOIN organizations o ON o.organization_id = m.organization_id
WHERE m.student_id = '2024-0001';

-- 4. Organizations page: ALL organizations, with Joined / Not joined for this student
SELECT o.organization_name, o.description,
       IF(m.membership_id IS NULL, 'Not joined', 'Joined') AS status
FROM organizations o
LEFT JOIN memberships m
       ON m.organization_id = o.organization_id AND m.student_id = '2024-0001'
ORDER BY o.organization_name;

-- 5. Events page: upcoming events
SELECT event_title, organization_name, location, start_datetime
FROM v_events_with_status WHERE event_status = 'Upcoming' ORDER BY start_datetime;

-- 6. Events page: past events (newest first)
SELECT event_title, organization_name, location, start_datetime
FROM v_events_with_status WHERE event_status = 'Past' ORDER BY start_datetime DESC;

-- 7. Attendance totals + milestone for every student
SELECT student_id, full_name, attendance_count, attendance_milestone
FROM v_attendance_milestones ORDER BY attendance_count DESC;

-- 8. Volunteer hours totals
SELECT * FROM v_volunteer_totals ORDER BY total_volunteer_hours DESC;

-- 9. Badge progress (one row per student) and requirements to compare against
SELECT * FROM v_student_progress;
SELECT badge_type, badge_title, required_attendance_count, required_volunteer_hours
FROM badge_definitions ORDER BY badge_type, required_attendance_count;

-- 10. Badges a student has unlocked (empty until Python awards them)
SELECT b.badge_type, b.badge_title, sb.date_unlocked
FROM student_badges sb JOIN badge_definitions b ON b.badge_id = sb.badge_id
WHERE sb.student_id = '2024-0001';

-- 11. These should FAIL with an error (proves the rules work). Run one at a time.
-- INSERT INTO memberships (student_id, organization_id) VALUES ('2024-0001', 1);      -- duplicate membership
-- INSERT INTO event_attendance (event_id, student_id) VALUES (1, '2024-0001');        -- duplicate attendance
-- INSERT INTO volunteer_hours (student_id, organization_id, hours, activity_description)
--        VALUES ('2024-0001', 1, 0, 'test');                                           -- zero hours
-- INSERT INTO volunteer_hours (student_id, organization_id, hours, activity_description)
--        VALUES ('2024-0001', 1, -3, 'test');                                          -- negative hours
