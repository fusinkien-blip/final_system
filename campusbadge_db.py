"""campusbadge_db.py - all SQL lives here (Create / Read / Update / Delete).

Every query uses %s placeholders, e.g.
    cursor.execute("SELECT * FROM students WHERE student_id = %s", (sid,))
so user input is never glued into the SQL text (prevents SQL injection).
"""
from decimal import Decimal, InvalidOperation

from mysql.connector import Error, IntegrityError

from db import get_connection
from exceptions import (
    DatabaseOperationError, DuplicateAttendanceError, DuplicateMembershipError,
    DuplicateStudentError, InvalidDataError, InvalidVolunteerHoursError,
    RecordNotFoundError, StudentNotFoundError,
)
from models import Student, load_badges

DUPLICATE_KEY = 1062
CHECK_FAILED = (4025, 3819)   # MariaDB, MySQL


class CampusBadgeDB:
    def __init__(self, connection=None):
        self._conn = connection or get_connection()

    def close(self):
        self._conn.close()

    # ------------------------------------------------------------------
    # low-level helpers
    # ------------------------------------------------------------------
    def _query(self, sql, params=(), one=False):
        """Run a SELECT. Returns a list of dicts (or one dict / None)."""
        try:
            self._conn.ping(reconnect=True, attempts=2, delay=1)
            cur = self._conn.cursor(dictionary=True)
            cur.execute(sql, params)
            rows = cur.fetchall()
            cur.close()
        except Error as err:
            raise DatabaseOperationError(f"Database error: {err}") from err
        if one:
            return rows[0] if rows else None
        return rows

    def _execute(self, sql, params=(), duplicate_error=None):
        """Run INSERT/UPDATE/DELETE. Returns (last_insert_id, rows_changed)."""
        try:
            self._conn.ping(reconnect=True, attempts=2, delay=1)
            cur = self._conn.cursor()
            cur.execute(sql, params)
            result = (cur.lastrowid, cur.rowcount)
            cur.close()
            return result
        except IntegrityError as err:
            if err.errno == DUPLICATE_KEY and duplicate_error:
                raise duplicate_error from err
            if err.errno in CHECK_FAILED:
                raise InvalidDataError(
                    "A value breaks a database rule (check the dates, hours, "
                    "role and officer position).") from err
            raise DatabaseOperationError(f"Database error: {err}") from err
        except Error as err:
            raise DatabaseOperationError(f"Database error: {err}") from err

    # existence checks give friendly messages instead of raw foreign-key errors
    def _require_student(self, student_id):
        row = self._query("SELECT * FROM students WHERE student_id = %s",
                          (student_id,), one=True)
        if row is None:
            raise StudentNotFoundError(f"Student ID '{student_id}' was not found.")
        return row

    def _require(self, table, id_column, value, label):
        # table / id_column are fixed strings written in this file, never user input
        row = self._query(f"SELECT * FROM {table} WHERE {id_column} = %s",
                          (value,), one=True)
        if row is None:
            raise RecordNotFoundError(f"{label} {value} was not found.")
        return row

    # ------------------------------------------------------------------
    # STUDENTS
    # ------------------------------------------------------------------
    def add_student(self, student_id, full_name, course):
        student = Student(student_id, full_name, course)   # validates input
        self._execute(
            "INSERT INTO students (student_id, full_name, course) VALUES (%s, %s, %s)",
            (student.student_id, student.full_name, student.course),
            duplicate_error=DuplicateStudentError(
                f"Student ID '{student.student_id}' is already registered."))
        return student

    def get_student(self, student_id):
        return Student.from_row(self._require_student(student_id))

    def login(self, student_id, full_name):
        """Login page rule: BOTH Student ID and name must match."""
        row = self._query(
            "SELECT * FROM students WHERE student_id = %s AND LOWER(full_name) = LOWER(%s)",
            (str(student_id).strip(), str(full_name).strip()), one=True)
        if row is None:
            raise StudentNotFoundError("Student ID and name do not match any student.")
        return Student.from_row(row)

    def list_students(self):
        return self._query("SELECT * FROM students ORDER BY full_name")

    def update_student(self, student_id, full_name=None, course=None):
        current = self.get_student(student_id)
        if full_name is not None:
            current.rename(full_name)
        if course is not None:
            current.change_course(course)
        self._execute("UPDATE students SET full_name = %s, course = %s WHERE student_id = %s",
                      (current.full_name, current.course, student_id))
        return current

    def delete_student(self, student_id):
        """Also deletes the student's memberships, attendance, volunteer
        hours and badges (ON DELETE CASCADE)."""
        self._require_student(student_id)
        self._execute("DELETE FROM students WHERE student_id = %s", (student_id,))

    # ------------------------------------------------------------------
    # ORGANIZATIONS
    # ------------------------------------------------------------------
    def add_organization(self, name, description=""):
        if not str(name).strip():
            raise InvalidDataError("Organization name cannot be blank.")
        org_id, _ = self._execute(
            "INSERT INTO organizations (organization_name, description) VALUES (%s, %s)",
            (name.strip(), description),
            duplicate_error=InvalidDataError(f"An organization named '{name}' already exists."))
        return org_id

    def list_organizations(self, student_id=None):
        """All organizations. If student_id is given, each row also has
        `joined` (1/0) so the page can show organizations not yet joined."""
        if student_id is None:
            return self._query("SELECT * FROM organizations ORDER BY organization_name")
        return self._query(
            """SELECT o.*,
                      (m.membership_id IS NOT NULL) AS joined,
                      m.member_role, m.officer_position
                 FROM organizations o
                 LEFT JOIN memberships m
                        ON m.organization_id = o.organization_id AND m.student_id = %s
                ORDER BY o.organization_name""", (student_id,))

    def update_organization(self, organization_id, name=None, description=None):
        row = self._require("organizations", "organization_id", organization_id, "Organization")
        name = row["organization_name"] if name is None else name.strip()
        description = row["description"] if description is None else description
        if not name:
            raise InvalidDataError("Organization name cannot be blank.")
        self._execute(
            "UPDATE organizations SET organization_name = %s, description = %s WHERE organization_id = %s",
            (name, description, organization_id),
            duplicate_error=InvalidDataError(f"An organization named '{name}' already exists."))

    def delete_organization(self, organization_id):
        """Also deletes its memberships, events (and their attendance) and
        volunteer records (ON DELETE CASCADE)."""
        self._require("organizations", "organization_id", organization_id, "Organization")
        self._execute("DELETE FROM organizations WHERE organization_id = %s", (organization_id,))

    # ------------------------------------------------------------------
    # MEMBERSHIPS
    # ------------------------------------------------------------------
    def join_organization(self, student_id, organization_id, role="Member", officer_position=None):
        self._require_student(student_id)
        self._require("organizations", "organization_id", organization_id, "Organization")
        if role not in ("Member", "Officer"):
            raise InvalidDataError("Role must be 'Member' or 'Officer'.")
        if role == "Officer" and not (officer_position or "").strip():
            raise InvalidDataError("An Officer needs an officer position (e.g. President).")
        if role == "Member":
            officer_position = None
        mid, _ = self._execute(
            """INSERT INTO memberships (student_id, organization_id, member_role, officer_position)
               VALUES (%s, %s, %s, %s)""",
            (student_id, organization_id, role, officer_position),
            duplicate_error=DuplicateMembershipError(
                f"Student '{student_id}' already joined organization {organization_id}."))
        return mid

    def get_memberships(self, student_id):
        return self._query(
            """SELECT m.membership_id, o.organization_id, o.organization_name,
                      m.membership_date, m.member_role, m.officer_position
                 FROM memberships m
                 JOIN organizations o ON o.organization_id = m.organization_id
                WHERE m.student_id = %s
                ORDER BY o.organization_name""", (student_id,))

    def update_membership(self, membership_id, role, officer_position=None):
        self._require("memberships", "membership_id", membership_id, "Membership")
        if role == "Officer" and not (officer_position or "").strip():
            raise InvalidDataError("An Officer needs an officer position (e.g. President).")
        if role == "Member":
            officer_position = None
        self._execute(
            "UPDATE memberships SET member_role = %s, officer_position = %s WHERE membership_id = %s",
            (role, officer_position, membership_id))

    def remove_membership(self, membership_id):
        self._require("memberships", "membership_id", membership_id, "Membership")
        self._execute("DELETE FROM memberships WHERE membership_id = %s", (membership_id,))

    # ------------------------------------------------------------------
    # EVENTS
    # ------------------------------------------------------------------
    def add_event(self, organization_id, title, location, start_datetime, end_datetime, description=""):
        self._require("organizations", "organization_id", organization_id, "Organization")
        if not str(title).strip():
            raise InvalidDataError("Event title cannot be blank.")
        if end_datetime <= start_datetime:
            raise InvalidDataError("Event end time must be after the start time.")
        eid, _ = self._execute(
            """INSERT INTO events (organization_id, event_title, event_description,
                                   location, start_datetime, end_datetime)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (organization_id, title.strip(), description, location, start_datetime, end_datetime))
        return eid

    def list_events(self, status=None):
        """status: None (all), 'Upcoming', 'Ongoing' or 'Past'."""
        if status is None:
            return self._query("SELECT * FROM v_events_with_status ORDER BY start_datetime")
        if status not in ("Upcoming", "Ongoing", "Past"):
            raise InvalidDataError("Status must be 'Upcoming', 'Ongoing' or 'Past'.")
        order = "DESC" if status == "Past" else "ASC"
        return self._query(
            f"SELECT * FROM v_events_with_status WHERE event_status = %s ORDER BY start_datetime {order}",
            (status,))

    def update_event(self, event_id, title=None, location=None, start_datetime=None,
                     end_datetime=None, description=None):
        row = self._require("events", "event_id", event_id, "Event")
        title = row["event_title"] if title is None else title.strip()
        location = row["location"] if location is None else location
        start = row["start_datetime"] if start_datetime is None else start_datetime
        end = row["end_datetime"] if end_datetime is None else end_datetime
        description = row["event_description"] if description is None else description
        if not title:
            raise InvalidDataError("Event title cannot be blank.")
        if end <= start:
            raise InvalidDataError("Event end time must be after the start time.")
        self._execute(
            """UPDATE events SET event_title=%s, location=%s, start_datetime=%s,
                      end_datetime=%s, event_description=%s WHERE event_id=%s""",
            (title, location, start, end, description, event_id))

    def delete_event(self, event_id):
        """Deletes the event and its attendance. Volunteer records that
        pointed to it are KEPT (their event_id becomes NULL)."""
        self._require("events", "event_id", event_id, "Event")
        self._execute("DELETE FROM events WHERE event_id = %s", (event_id,))

    # ------------------------------------------------------------------
    # ATTENDANCE
    # ------------------------------------------------------------------
    def record_attendance(self, event_id, student_id):
        self._require_student(student_id)
        self._require("events", "event_id", event_id, "Event")
        aid, _ = self._execute(
            "INSERT INTO event_attendance (event_id, student_id) VALUES (%s, %s)",
            (event_id, student_id),
            duplicate_error=DuplicateAttendanceError(
                f"Student '{student_id}' already checked in to event {event_id}."))
        return aid

    def get_attendance(self, student_id):
        return self._query(
            """SELECT a.attendance_id, e.event_id, e.event_title, a.check_in_datetime
                 FROM event_attendance a JOIN events e ON e.event_id = a.event_id
                WHERE a.student_id = %s ORDER BY a.check_in_datetime DESC""", (student_id,))

    def delete_attendance(self, attendance_id):
        self._require("event_attendance", "attendance_id", attendance_id, "Attendance record")
        self._execute("DELETE FROM event_attendance WHERE attendance_id = %s", (attendance_id,))

    def count_attendance(self, student_id):
        row = self._query("SELECT COUNT(*) AS n FROM event_attendance WHERE student_id = %s",
                          (student_id,), one=True)
        return int(row["n"])

    # ------------------------------------------------------------------
    # VOLUNTEER HOURS
    # ------------------------------------------------------------------
    @staticmethod
    def _validate_hours(hours):
        try:
            value = Decimal(str(hours))
        except InvalidOperation:
            raise InvalidVolunteerHoursError(
                f"Volunteer hours must be a number, but got '{hours}'.") from None
        if not value.is_finite():
            raise InvalidVolunteerHoursError("Volunteer hours must be a real number.")
        if value <= 0:
            raise InvalidVolunteerHoursError(
                f"Volunteer hours must be greater than 0 (you entered {value}).")
        if value > Decimal("999.99"):
            raise InvalidVolunteerHoursError("Volunteer hours cannot be more than 999.99.")
        return value

    def log_volunteer_hours(self, student_id, organization_id, hours, activity, event_id=None):
        value = self._validate_hours(hours)
        if not str(activity).strip():
            raise InvalidDataError("Please describe the volunteer activity.")
        self._require_student(student_id)
        self._require("organizations", "organization_id", organization_id, "Organization")
        if event_id is not None:
            self._require("events", "event_id", event_id, "Event")
        vid, _ = self._execute(
            """INSERT INTO volunteer_hours (student_id, organization_id, event_id, hours, activity_description)
               VALUES (%s, %s, %s, %s, %s)""",
            (student_id, organization_id, event_id, value, activity.strip()))
        return vid

    def get_volunteer_records(self, student_id):
        return self._query(
            """SELECT v.volunteer_id, o.organization_name, v.event_id, v.hours,
                      v.activity_description, v.date_recorded
                 FROM volunteer_hours v
                 JOIN organizations o ON o.organization_id = v.organization_id
                WHERE v.student_id = %s ORDER BY v.date_recorded DESC""", (student_id,))

    def update_volunteer_hours(self, volunteer_id, hours=None, activity=None):
        row = self._require("volunteer_hours", "volunteer_id", volunteer_id, "Volunteer record")
        value = row["hours"] if hours is None else self._validate_hours(hours)
        activity = row["activity_description"] if activity is None else activity.strip()
        if not activity:
            raise InvalidDataError("Please describe the volunteer activity.")
        self._execute(
            "UPDATE volunteer_hours SET hours = %s, activity_description = %s WHERE volunteer_id = %s",
            (value, activity, volunteer_id))

    def delete_volunteer_record(self, volunteer_id):
        self._require("volunteer_hours", "volunteer_id", volunteer_id, "Volunteer record")
        self._execute("DELETE FROM volunteer_hours WHERE volunteer_id = %s", (volunteer_id,))

    def sum_volunteer_hours(self, student_id):
        row = self._query(
            "SELECT COALESCE(SUM(hours), 0) AS total FROM volunteer_hours WHERE student_id = %s",
            (student_id,), one=True)
        return Decimal(row["total"])

    # ------------------------------------------------------------------
    # BADGES
    # ------------------------------------------------------------------
    def get_badge_definitions(self):
        return self._query(
            "SELECT * FROM badge_definitions ORDER BY badge_type, required_attendance_count")

    def count_officer_roles(self, student_id):
        row = self._query(
            "SELECT COUNT(*) AS n FROM memberships WHERE student_id = %s AND member_role = 'Officer'",
            (student_id,), one=True)
        return int(row["n"])

    def student_has_badge(self, student_id, badge_id):
        return self._query(
            "SELECT 1 FROM student_badges WHERE student_id = %s AND badge_id = %s",
            (student_id, badge_id), one=True) is not None

    def add_student_badge(self, student_id, badge_id):
        """True if newly inserted, False if the student already had it."""
        try:
            self._execute("INSERT INTO student_badges (student_id, badge_id) VALUES (%s, %s)",
                          (student_id, badge_id),
                          duplicate_error=DuplicateStudentError("Badge already unlocked."))
            return True
        except DuplicateStudentError:
            return False

    def get_student_badges(self, student_id):
        return self._query(
            """SELECT b.badge_id, b.badge_type, b.badge_title, b.badge_description, sb.date_unlocked
                 FROM student_badges sb JOIN badge_definitions b ON b.badge_id = sb.badge_id
                WHERE sb.student_id = %s ORDER BY sb.date_unlocked""", (student_id,))

    def delete_student_badge(self, student_badge_id):
        self._require("student_badges", "student_badge_id", student_badge_id, "Student badge")
        self._execute("DELETE FROM student_badges WHERE student_badge_id = %s", (student_badge_id,))

    def badge_progress(self, student_id):
        """For each badge: is it unlocked, and how close is the student?"""
        self._require_student(student_id)
        attendance = self.count_attendance(student_id)
        hours = self.sum_volunteer_hours(student_id)
        officer = self.count_officer_roles(student_id)
        owned = {b["badge_id"] for b in self.get_student_badges(student_id)}
        progress = []
        for badge in load_badges(self):
            kind = type(badge).__name__
            if kind == "AttendanceBadge":
                detail = f"{attendance}/{badge.required_count} events"
            elif kind == "VolunteerBadge":
                detail = f"{hours}/{badge.required_hours} hours"
            else:
                detail = f"{officer} officer role(s)"
            progress.append({"badge": badge.title, "type": kind.replace("Badge", ""),
                             "unlocked": badge.badge_id in owned,
                             "earned_now": badge.is_earned(self, student_id),
                             "progress": detail})
        return progress

    # ------------------------------------------------------------------
    # DASHBOARD (one call for the Dashboard page)
    # ------------------------------------------------------------------
    def get_dashboard(self, student_id):
        student = self.get_student(student_id)
        student.check_badges(self)          # unlock anything newly earned
        return {
            "student": {"student_id": student.student_id, "full_name": student.full_name,
                        "course": student.course},
            "organizations": self.get_memberships(student_id),
            "badges": self.get_student_badges(student_id),
            "attendance_total": student.attendance_count(self),
            "attendance_milestone": student.attendance_milestone(self),
            "volunteer_hours": student.volunteer_hours(self),
            "upcoming_events": self.list_events("Upcoming"),
        }
