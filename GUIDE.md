# CampusBadge Database Guide (XAMPP + MySQL + Python)

## What was tested, and what was not

- **Tested:** `campusbadge.sql` was imported into **MariaDB 10.11** (the same database engine XAMPP ships) from the command line. `test_queries.sql` ran without errors. `test_campusbadge.py` passed **35 of 35 checks**. The Flask pages in `app.py` returned correct results with Flask's built-in test client.
- **Not tested:** the phpMyAdmin import screen, Windows, your exact XAMPP version, or the real HTML/CSS pages (only placeholder pages exist). Follow the verify steps in section 6 on your own computer.
- **Not from your documentation:** the numbers `1, 5, 10, 20` (attendance milestones) and `10` volunteer hours are **sample placeholders** so you can test. Replace them with your real requirements (see "Change the thresholds" below).

---

## 1. Simple explanation of the design

The database stores records. Python decides things (who earned which badge).

| Table | What it stores |
|---|---|
| `students` | Student ID, name, course, when the record was created |
| `organizations` | Organization name (unique), description, date created |
| `memberships` | Which student joined which organization, role (`Member` / `Officer`), officer position |
| `events` | Events owned by an organization, with start and end date/time |
| `event_attendance` | A student checking in to an event |
| `volunteer_hours` | Hours (must be > 0), activity, optional event |
| `badge_definitions` | The badges and their requirements (this is also the **settings table**) |
| `student_badges` | Which student unlocked which badge, and when |

Design choices you can explain to your teacher:

- **No duplicates:** `UNIQUE` keys on (student, organization), (event, student) and (student, badge).
- **Upcoming/Past events are calculated** from the dates (view `v_events_with_status`), so a status column can never go out of date.
- **Thresholds are configurable:** they live in `badge_definitions`, not in the Python code.
- **Two layers of checking:** Python gives clear error messages first; the database `CHECK` rules are the safety net.
- **Views** (`v_...`) are saved SELECT queries that make the dashboard queries short. They store no data.

## 2. The SQL script

The complete script is the file **`campusbadge.sql`**. It creates the database, all 8 tables, the 5 views, the badge definitions, and the sample data.

> It starts with `DROP DATABASE IF EXISTS campusbadge;`. Importing it again wipes and rebuilds the database. Delete that line if you ever want to keep your data.

## 3. Relationships and ER diagram

```
 students (PK student_id)
    │1                         │1                    │1                  │1
    │                          │                     │                   │
    ▼ many                     ▼ many                ▼ many              ▼ many
 memberships             event_attendance      volunteer_hours      student_badges
 (UNIQUE student+org)    (UNIQUE event+student)                     (UNIQUE student+badge)
    ▲ many                     ▲ many                ▲ many              ▲ many
    │                          │                     │                   │
    │1                         │1                    │1 (org)            │1
 organizations ──1───many──▶ events ──1──many(opt)──▶ volunteer_hours  badge_definitions
 (PK organization_id)        (PK event_id)
```

Relationships in words:

- A student can join many organizations; an organization has many members. `memberships` connects them.
- An organization has many events; an event belongs to one organization.
- A student attends many events; an event has many attendees. `event_attendance` connects them.
- A volunteer record belongs to one student and one organization, and **optionally** to one event.
- A student can unlock many badges; a badge can be unlocked by many students. `student_badges` connects them.

**What happens when you delete something** (foreign-key rules):

| You delete... | Also automatically deleted | Kept |
|---|---|---|
| a **student** | their memberships, attendance, volunteer hours, badges | organizations, events |
| an **organization** | its memberships, events (and those events' attendance), volunteer records for it | students |
| an **event** | its attendance records | volunteer hours stay; their `event_id` becomes `NULL` |
| a **badge definition** | the `student_badges` rows for it | students |
| a **membership** | nothing else | student, organization |

This is `ON DELETE CASCADE` (delete the children too) and `ON DELETE SET NULL` (keep the row, clear the link). It means you can never be left with an attendance record for a student who no longer exists.

## 4. Sample data (all made up)

- 6 students (`2024-0001` to `2024-0006`), 3 organizations, 6 events (4 past, 2 upcoming, calculated from the moment you import), 7 memberships, 7 attendance records, 4 volunteer records.
- `2024-0001` Ana Reyes is an **Officer (President)** of Coding Club. `2024-0003` Carla Mendoza is an **Officer** of Community Outreach and has 10.5 volunteer hours.
- `2024-0006` Fred Navarro joined nothing, which is useful for testing the Organizations page.
- `student_badges` starts **empty on purpose**. Badges are awarded by the Python classes.

## 5. SQL test queries

All of them are in **`test_queries.sql`**: dashboard info, membership list, upcoming/past events, attendance totals and milestones, volunteer totals, badge progress, and four statements that **should fail** (duplicate membership, duplicate attendance, zero hours, negative hours). In phpMyAdmin, select `campusbadge` on the left, open the **SQL** tab, paste one query, and press **Go**.

## 6. Install XAMPP, import, and verify

**Where to save files:** create one folder, for example `C:\campusbadge\`, and put **all** the downloaded files in it: `campusbadge.sql`, `db.py`, `exceptions.py`, `models.py`, `campusbadge_db.py`, `file_processing.py`, `test_campusbadge.py`, `app.py`, `test_queries.sql`, plus the `templates` and `static` folders. (The Python files must stay in the same folder because they import each other.)

1. Download XAMPP from apachefriends.org and install it (the defaults are fine).
2. Open the **XAMPP Control Panel**. Click **Start** next to **MySQL**. It turns green. (You can start Apache too, since phpMyAdmin needs it. Flask does not need it.)
3. Click **Admin** next to MySQL, or open `http://localhost/phpmyadmin`.
4. Click the **Import** tab at the top. Click **Choose File** and select `campusbadge.sql`. Leave the other options alone and click **Import** at the bottom.
5. **Verify:** the left sidebar should now list a database **campusbadge**. Click it. You should see 8 tables and 5 views (13 items). Then open the **SQL** tab and run:
   ```sql
   SELECT COUNT(*) FROM students;      -- expect 6
   SELECT COUNT(*) FROM badge_definitions;  -- expect 6
   ```
   Click a table and open **Structure** to see its columns and keys. Open **Designer** (on the database's **More** menu) to see the relationship lines.

## 7. Connect Python to the XAMPP database

1. Install Python 3.9+ and open a terminal (Command Prompt) in `C:\campusbadge`.
2. Install the connector: `pip install mysql-connector-python`
3. Check the connection: `python db.py`. You should see `Connected! Server version: ...`.

`db.py` holds the settings (`host 127.0.0.1`, `user root`, empty password). If you set a root password in XAMPP, put it in `DB_CONFIG["password"]`.

Minimal usage:

```python
from campusbadge_db import CampusBadgeDB
db = CampusBadgeDB()
print(db.get_dashboard("2024-0001"))
db.close()
```

**Running the website with Flask next to XAMPP:** XAMPP keeps MySQL running on port 3306. Flask is a separate Python program on port 5000. In the terminal run `pip install flask`, then `python app.py`, and open `http://127.0.0.1:5000`. Log in with `2024-0001` and `Ana Reyes`. The pages are real files now:

| File | What it is |
|---|---|
| `templates/base.html` | Shared layout and navigation bar |
| `templates/login.html` | Login page (Student ID + name) |
| `templates/dashboard.html` | Dashboard: info, badges, badge progress, organizations, upcoming events |
| `templates/organizations.html` | All organizations, with Joined / Not joined and a search box |
| `templates/events.html` | Upcoming / Past tabs, each event shows its organization |
| `static/style.css` | All the styling |
| `static/app.js` | Small JavaScript: the events tabs and the organization search box |

There is **no PHP** in CampusBadge on purpose: Flask (Python) replaces it, because your project requires Python. Edit the HTML and CSS freely; keep the `{{ ... }}` and `{% ... %}` parts, which insert the database values.

## 8. Insert, view, update, delete in Python

Everything is in `campusbadge_db.py` (class `CampusBadgeDB`), using `%s` placeholders so user input can never change the SQL (this blocks SQL injection).

| | Create | Read | Update | Delete |
|---|---|---|---|---|
| Students | `add_student` | `get_student`, `list_students`, `login` | `update_student` | `delete_student` |
| Organizations | `add_organization` | `list_organizations` | `update_organization` | `delete_organization` |
| Memberships | `join_organization` | `get_memberships` | `update_membership` | `remove_membership` |
| Events | `add_event` | `list_events("Upcoming"/"Past")` | `update_event` | `delete_event` |
| Attendance | `record_attendance` | `get_attendance`, `count_attendance` | (delete and re-add) | `delete_attendance` |
| Volunteer | `log_volunteer_hours` | `get_volunteer_records`, `sum_volunteer_hours` | `update_volunteer_hours` | `delete_volunteer_record` |
| Badges | `Student.check_badges(db)` | `get_student_badges`, `badge_progress` | edit `badge_definitions` | `delete_student_badge` |

Example, with the error handling your documentation asks for:

```python
from datetime import datetime, timedelta
from campusbadge_db import CampusBadgeDB
from exceptions import CampusBadgeError

db = CampusBadgeDB()
try:
    db.add_student("2024-0100", "Gina Lopez", "BS Information Technology")   # Create
    db.join_organization("2024-0100", 1)
    db.log_volunteer_hours("2024-0100", 2, 0, "Test")        # raises InvalidVolunteerHoursError
except CampusBadgeError as err:
    print("Problem:", err)                                   # clear message for the user
db.update_student("2024-0100", course="BS Computer Science") # Update
print(db.get_student("2024-0100"))                           # Read
db.delete_student("2024-0100")                               # Delete
```

**OOP classes (`models.py`):** `Student`, `Organization`, `Event`, `Badge` (abstract), `AttendanceBadge`, `LeadershipBadge`, `VolunteerBadge`. Data is kept in private attributes (Encapsulation); `Badge` forces every badge type to define `is_earned()` (Abstraction).

> **Check against your documentation:** your documentation lists Inheritance and Polymorphism as removed, but Python's abstract class works by having the three badge classes extend `Badge`. Ask your teacher whether this is acceptable. If not, the alternative is three independent classes that each define `is_earned()` and `award()` themselves (more repeated code, but no inheritance).

**File processing (`file_processing.py`):** `export_table_csv`, `backup_to_json`, `restore_from_json`, `import_students_csv` (CSV header must be `student_id,full_name,course`).

```python
from campusbadge_db import CampusBadgeDB
from file_processing import backup_to_json, export_table_csv
db = CampusBadgeDB()
export_table_csv(db, "students", "students.csv")
backup_to_json(db, "backup.json")
```

## 9. Test the three badge types

**Automatic test:** run `python test_campusbadge.py` in your folder. It creates temporary `TEST...` records, checks every rule, then deletes them. Expected last line: `All 35 checks passed.`

**Manual test in Python** (using the sample data):

```python
from campusbadge_db import CampusBadgeDB
db = CampusBadgeDB()

# Attendance: Ana (2024-0001) has attended 3 events
ana = db.get_student("2024-0001")
print(ana.attendance_count(db), ana.attendance_milestone(db))   # 3  Getting Started
print(ana.check_badges(db))                                     # titles unlocked now

# Leadership: Carla (2024-0003) is an Officer; Dan (2024-0004) only attends
print(db.get_student("2024-0003").check_badges(db))   # includes 'Organization Officer'
print(db.get_student("2024-0004").check_badges(db))   # no Leadership badge

# Volunteer: Carla has 10.5 hours, the sample requirement is 10
print(db.badge_progress("2024-0003"))
```

What you should see with the sample values:

- **Attendance:** 1 to 4 events gives `Getting Started`; 5 gives `Active Member`; 10 gives `Consistent Member`; 20 gives `Legendary Attendee`. Record more attendance (`db.record_attendance(event_id, student_id)`) and run `check_badges` again.
- **Leadership:** only officer memberships unlock it. Attending events never does.
- **Volunteer:** unlocks when total hours reach the required number. Carla (10.5) qualifies; Ana (5) does not until you log 5 more.
- Running `check_badges` twice never creates a duplicate badge.

**Change the thresholds** (in phpMyAdmin's SQL tab, or edit the table directly):

```sql
UPDATE badge_definitions SET required_attendance_count = 3 WHERE badge_title = 'Active Member';
UPDATE badge_definitions SET required_volunteer_hours = 20 WHERE badge_title = 'Volunteer Badge';
```

## 10. Common errors and fixes

| Error | Cause | Fix |
|---|---|---|
| `Could not connect to MySQL` / `Can't connect to MySQL server on '127.0.0.1:3306'` | MySQL not started | Click **Start** next to MySQL in the XAMPP Control Panel |
| MySQL turns red or stops right away in XAMPP | Port 3306 used by another MySQL (for example Windows' own service) | Stop the other service, or change the XAMPP port and set the same `port` in `db.py` |
| `Unknown database 'campusbadge'` | Script not imported | Redo section 6, step 4 |
| `Access denied for user 'root'` | You set a root password | Put it in `DB_CONFIG["password"]` in `db.py` |
| `ModuleNotFoundError: mysql` | Connector not installed (or installed for another Python) | `pip install mysql-connector-python`; try `python -m pip install ...` |
| `ModuleNotFoundError: models` (or `db`, `exceptions`) | Running from the wrong folder | Open the terminal **inside** `C:\campusbadge` |
| phpMyAdmin import gives a syntax error near `DEFAULT (CURRENT_DATE)` or `CHECK` | Very old XAMPP (MariaDB older than 10.2.1) | Update XAMPP to a current version |
| `#1062 Duplicate entry` | The unique rule did its job (duplicate student, membership, attendance or badge) | Not a bug. In Python this becomes `DuplicateStudentError`, `DuplicateMembershipError`, etc. |
| `#1451` / `#1452` foreign key error | Parent record missing, or deleted in the wrong order | Create the student/organization/event first. The Python methods check this and give a clearer message |
| `#4025 CONSTRAINT ... failed` | A rule such as hours above 0 was broken | Fix the value. Python checks this first with a friendlier message |
| `Student ID and name do not match any student` | Typo at login | Check the exact ID and name (name capitals do not matter) |
| Import says "file too large" | Not for this file, but if you see it with other files | Raise `upload_max_filesize` in `php.ini`, then restart Apache |
| `Address already in use` when running `app.py` | Port 5000 busy | Run `app.run(port=5001)` |
