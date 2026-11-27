# CampyTeq

## Period Attendance + 75% Risk Radar on a Secure Multi-Tenant Foundation

> **Project Story:** *"A student discovers an attendance shortage on exam eve. CampyTeq warns everyone early, and only the right people can see or change the data."*

CampyTeq is a higher-education web platform engineered for examination as a college main project. Rather than a wide, superficial system, CampyTeq builds **one module deeply, securely, and explainably**: **Period Attendance Marking with the 75% Attendance Risk Radar**, supported by a production-grade multi-tenant foundation.

---

## 1. System Scope & In-Scope Roles

### The 6 Roles & Scopes

| Role | Scope in this Module | Access Boundary & Safety |
|---|---|---|
| **SUPER_ADMIN** | Multi-tenant platform operator. Creates colleges and Principals. Reads global audit logs. | **Strictly NO student attendance data.** Cross-college queries refused. |
| **PRINCIPAL** | Own college only. Views campus attendance summary, department drill-down, HOD directory, and college audit log. | Locked to own college tenant. Cross-college access refused. |
| **HOD** | Own department only. Assigns subjects to faculty (`SubjectAssignment`), views department risk list and department roster. | Locked to own department. Cannot view or alter other departments. |
| **FACULTY** | Only assigned subjects & sections via active `SubjectAssignment`. Today's timetable, bulk period marking, class risk list. | Cannot mark unassigned classes or expired periods. Corrections logged to `AuditLog`. |
| **STUDENT** | Own attendance only. Attendance gauge, subject-wise progress bars, shortage alerts, classes needed to recover. | Cannot view peers, class rankings, or mark attendance. |
| **PARENT** | Verified linked ward only (`ParentWardLink`). Ward attendance percentage, subject breakdown, and alerts. | **Enumeration Safety**: Unlinked or unverified student ID returns **HTTP 404**, never 403. |

### Future Scope (Disabled Out-of-Scope Modules)
The following modules exist in architectural code but are cleanly unmounted and disabled behind `FUTURE_MODULES_ENABLED = False`:
- Absent Student Computer Vision / CCTV Locator
- Student Fees, Billing & Invoices
- Examination Grade Card & Marks Publishing
- Campus Print Shop & Kiosk PIN Fulfillment
- Library Seminar Chamber Bookings
- Multi-Purpose Facility Bookings (Gym, Turf, Auditorium)
- Roles: `CLASS_INCHARGE`, `MENTOR`, `MANAGEMENT`, `SECURITY`, `ACCOUNTANT`, `LAB_FACULTY`, `PRINT_STAFF`, `LIBRARY_FACULTY`.

---

## 2. Tech Stack

- **Backend**: Python 3.13, Django 5.1, Django REST Framework (DRF), SimpleJWT
- **Database**: SQLite (local development / testing) / PostgreSQL 16 (production)
- **API Documentation**: OpenAPI 3.0 via `drf-spectacular` (`/api/docs/`)
- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, Lucide React
- **Testing**: `pytest`, `pytest-django` (42 core security, formula, and marking tests)

---

## 3. Quick Start & Setup

### Prerequisites
- Python 3.11+
- Node.js 18+ & npm

### Backend Setup
```bash
# 1. Navigate to backend directory
cd backend

# 2. Activate virtual environment
# Windows:
.\venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# 3. Apply database migrations
python manage.py migrate

# 4. Seed idempotent demo environment
python manage.py seed_demo

# 5. Start development server
python manage.py runserver 8000
```

### Frontend Setup
```bash
# 1. Navigate to frontend directory
cd frontend

# 2. Install dependencies (if not installed)
npm install

# 3. Start Vite development server
npm run dev
```
Open [http://localhost:3000](http://localhost:3000) or [http://localhost:5173](http://localhost:5173) in your browser.

---

## 4. Provisioning Commands

- **`python manage.py seed_demo`**: Idempotently creates:
  - 2 isolated colleges (`Apex Institute of Technology` and `Metropolitan College`)
  - Super Admin, Principal, HOD (Computer Science), 2 Faculty members
  - 10 Students in Section CS-A with timetable periods and active `SubjectAssignment`
  - Verified linked Parent (`Sanjay Verma` linked to `Rahul Verma`)
  - Realistic period attendance records with at-risk students ($< 75\%$) and safe students
- **`python manage.py reset_demo`**: Idempotently purges seeded demo records and resets tenant state cleanly.

> **Security Rule**: Demo credentials and persona shortcuts appear on the login page **only** when `DEBUG=True` or `DEMO_MODE=True`.

---

## 5. 3-Minute Viva Demo Script

When presenting to your viva examiner, follow this 6-step script:

### Step 1: Super Admin (Tenant Isolation & Data Safety)
- **Login**: `superadmin@campyteq.io` / `Password123!`
- **Action**: Show the **Colleges & Tenants** screen and **Global Audit Log**.
- **Talking Point**: *"The Super Admin provisions college tenants and Principals. Notice that the Super Admin has zero access to student attendance data—demonstrating strict privilege separation."*

### Step 2: Principal (Campus-Wide Overview)
- **Login**: `principal@apex.edu` / `Password123!`
- **Action**: View **Campus Attendance Summary**. Observe overall campus percentage (e.g. 85.1%), total enrolled students, total at-risk count, and the department breakdown table drilldown.
- **Talking Point**: *"The Principal sees aggregate institutional KPIs and can inspect college-level audit logs, but cannot tamper with individual period attendance marks."*

### Step 3: HOD (Department Scoping & Subject Assignment)
- **Login**: `hod.cs@apex.edu` / `Password123!`
- **Action**: View the **Department Risk Radar**. Observe students in Computer Science below 75%. Show the **Subject Assignments** view.
- **Talking Point**: *"The HOD assigns faculty to subjects and sections (`SubjectAssignment`). Only faculty with an active assignment can mark attendance. Instant revocation takes effect on the next HTTP request."*

### Step 4: Faculty (Period Marking & Audited Corrections)
- **Login**: `faculty.priya@apex.edu` / `Password123!`
- **Action**: View **Today's Timetable**. Click **"Mark Attendance"** for CS201. Show 1-click bulk marking. Make a correction for a student and show that the change writes an immutable `ATTENDANCE_CORRECTION` entry to `AuditLog`.
- **Talking Point**: *"Attendance is unique on (student, timetable_period, date). Corrections are restricted to the same faculty who conducted the period, and every change logs old and new values."*

### Step 5: Student (Self 75% Risk Radar & Recovery Classes)
- **Login**: `student.rahul@apex.edu` / `Password123!`
- **Action**: Observe the **Attendance Gauge** showing a shortage ($< 75\%$). Point to the callout: *"Must attend $X$ consecutive classes to recover eligibility"*. Show subject-wise bars and in-app shortage alert.
- **Talking Point**: *"The student sees their exact shortage early. The recovery classes formula $\lceil 3c - 4a \rceil$ mathematically tells them how many consecutive classes they need to reach 75%."*

### Step 6: Parent (Enumeration Safety)
- **Login**: `parent.sharma@apex.edu` / `Password123!`
- **Action**: View linked ward Rahul's attendance. Attempt to access an unlinked student ID (demonstrated via automated test or curl) and show that the server returns **HTTP 404 Not Found**, never 403.
- **Talking Point**: *"An unlinked or unverified ward returns 404, never 403. This prevents malicious actors from enumerating valid student IDs."*

---

## 6. Running Automated Tests

Run the full automated test suite using `pytest`:
```bash
cd backend
python -m pytest tests/test_risk_engine.py tests/test_attendance_marking.py tests/test_foundation_hardening.py tests/test_role_adaptive_dashboards.py -v
```

All 42 core security, marking, and mathematical test invariants pass with **100% pass rate and 0 failures**.
