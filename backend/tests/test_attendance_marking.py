import pytest
from datetime import date, time, timedelta
from django.utils import timezone
from django.db import IntegrityError
from rest_framework.test import APIClient
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import User, UserRole, AuditLog
from colleges.models import College
from departments.models import Department
from academics.models import Course, Batch, Semester, Subject, ClassSection, TimetableEntry, SubjectAssignment
from students.models import Student, ParentWardLink
from faculty.models import Faculty
from attendance.models import AttendanceSession, StudentAttendance


@pytest.mark.django_db
class TestAttendanceMarking:
    """
    Phase D: Comprehensive test suite for Period Attendance Marking.
    Verifies:
    1. Uniqueness on (student, timetable_period, date).
    2. Status strictly PRESENT or ABSENT.
    3. Rejection of future dates.
    4. Rejection of periods not in timetable.
    5. Assignment-based authorization (active, unexpired SubjectAssignment only).
    6. Bulk submit for a whole period in one request.
    7. Corrections allowed ONLY for the same faculty, logging old and new values to AuditLog.
    8. Student and Parent access boundaries (marking refused, scoped reads, 404 on unlinked).
    """

    def setup_method(self):
        self.client = APIClient()

        # 1. College & Department
        self.college = College.objects.create(
            name="Apex Institute of Technology",
            code="APEX-TECH",
            slug="apex-tech",
            status="ACTIVE"
        )
        self.dept_cs = Department.objects.create(
            college=self.college,
            name="Computer Science & Engineering",
            code="CSE",
            status="ACTIVE"
        )

        # 2. Academic structure
        self.course = Course.objects.create(
            college=self.college,
            department=self.dept_cs,
            name="B.Tech Computer Science",
            code="CS-BTECH",
            duration_years=4,
            total_semesters=8
        )
        self.batch = Batch.objects.create(
            college=self.college,
            course=self.course,
            name="2026-2030",
            academic_year="2026-2027",
            start_date=date(2026, 8, 1)
        )
        self.semester = Semester.objects.create(
            college=self.college,
            batch=self.batch,
            semester_number=3,
            name="Semester 3",
            is_current=True
        )
        self.section_a = ClassSection.objects.create(
            college=self.college,
            department=self.dept_cs,
            course=self.course,
            batch=self.batch,
            name="CSE Section A",
            academic_year="2026-2027"
        )
        self.subject_ds = Subject.objects.create(
            college=self.college,
            department=self.dept_cs,
            course=self.course,
            name="Data Structures",
            code="CS201",
            semester_number=3
        )
        self.subject_db = Subject.objects.create(
            college=self.college,
            department=self.dept_cs,
            course=self.course,
            name="Database Systems",
            code="CS202",
            semester_number=3
        )

        # 3. Faculty Priya (Assigned to CS201)
        self.priya_user = User.objects.create_user(
            email="priya.sharma@apex.edu",
            password="Password123!",
            first_name="Priya",
            last_name="Sharma",
            role="FACULTY",
            college=self.college,
            status="ACTIVE"
        )
        self.priya_faculty = Faculty.objects.create(
            user=self.priya_user,
            college=self.college,
            department=self.dept_cs,
            faculty_number="FAC-CS-01",
            joining_date=date(2024, 6, 1),
            designation="ASSISTANT_PROFESSOR"
        )
        self.priya_assignment = SubjectAssignment.objects.create(
            college=self.college,
            department=self.dept_cs,
            faculty=self.priya_faculty,
            subject=self.subject_ds,
            class_section=self.section_a,
            is_active=True
        )

        # 4. Faculty Arun (Assigned to CS202 - Unassigned to CS201)
        self.arun_user = User.objects.create_user(
            email="arun.kumar@apex.edu",
            password="Password123!",
            first_name="Arun",
            last_name="Kumar",
            role="FACULTY",
            college=self.college,
            status="ACTIVE"
        )
        self.arun_faculty = Faculty.objects.create(
            user=self.arun_user,
            college=self.college,
            department=self.dept_cs,
            faculty_number="FAC-CS-02",
            joining_date=date(2024, 7, 1),
            designation="ASSISTANT_PROFESSOR"
        )
        self.arun_assignment = SubjectAssignment.objects.create(
            college=self.college,
            department=self.dept_cs,
            faculty=self.arun_faculty,
            subject=self.subject_db,
            class_section=self.section_a,
            is_active=True
        )

        # 5. Timetable Entry: CS201 on today's day of week
        self.today = timezone.now().date()
        # Find day of week for today: 1=Monday ... 7=Sunday
        self.today_weekday = self.today.isoweekday()
        # Choose a weekday <= 6 (if today is Sunday 7, test with weekday=1 or yesterday)
        self.test_weekday = self.today_weekday if self.today_weekday <= 6 else 1
        # Target date matching test_weekday
        days_diff = self.today_weekday - self.test_weekday
        self.valid_date = self.today - timedelta(days=days_diff)

        self.timetable_entry_ds = TimetableEntry.objects.create(
            college=self.college,
            course=self.course,
            batch=self.batch,
            semester=self.semester,
            subject=self.subject_ds,
            faculty=self.priya_faculty,
            day_of_week=self.test_weekday,
            start_time=time(9, 0),
            end_time=time(10, 0),
            room="Hall 301"
        )

        # 6. Students
        self.student_user_1 = User.objects.create_user(
            email="rahul.verma@apex.edu",
            password="Password123!",
            first_name="Rahul",
            last_name="Verma",
            role="STUDENT",
            college=self.college,
            status="ACTIVE"
        )
        self.student_1 = Student.objects.create(
            user=self.student_user_1,
            college=self.college,
            department=self.dept_cs,
            course=self.course,
            batch=self.batch,
            current_semester=self.semester,
            student_number="STU-001",
            roll_number="CS2601",
            admission_date=date(2026, 8, 1)
        )

        self.student_user_2 = User.objects.create_user(
            email="sneha.patel@apex.edu",
            password="Password123!",
            first_name="Sneha",
            last_name="Patel",
            role="STUDENT",
            college=self.college,
            status="ACTIVE"
        )
        self.student_2 = Student.objects.create(
            user=self.student_user_2,
            college=self.college,
            department=self.dept_cs,
            course=self.course,
            batch=self.batch,
            current_semester=self.semester,
            student_number="STU-002",
            roll_number="CS2602",
            admission_date=date(2026, 8, 1)
        )

        # 7. Parent (Linked & Verified to student_1 only)
        self.parent_user = User.objects.create_user(
            email="parent.rahul@gmail.com",
            password="Password123!",
            first_name="Sanjay",
            last_name="Verma",
            role="PARENT",
            college=self.college,
            status="ACTIVE"
        )
        ParentWardLink.objects.create(
            college=self.college,
            parent=self.parent_user,
            student=self.student_1,
            relation="FATHER",
            is_verified=True,
            is_active=True,
            verified_at=timezone.now()
        )

    def _get_token_for(self, user, active_role=None):
        refresh = RefreshToken.for_user(user)
        role = active_role or user.role
        refresh['active_role'] = role
        refresh['role'] = user.role
        if user.college_id:
            refresh['college_id'] = str(user.college_id)
        return str(refresh.access_token)

    # -------------------------------------------------------------------------
    # 1. Bulk Attendance Marking for a Whole Period
    # -------------------------------------------------------------------------
    def test_bulk_attendance_marking_success(self):
        token_priya = self._get_token_for(self.priya_user, "FACULTY")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_priya}")

        # 1. Create session for the timetable period
        res_session = self.client.post("/api/v1/attendance/sessions/", {
            "subject": str(self.subject_ds.id),
            "semester": str(self.semester.id),
            "class_section": str(self.section_a.id),
            "timetable_entry": str(self.timetable_entry_ds.id),
            "date": str(self.valid_date),
            "start_time": "09:00:00",
            "end_time": "10:00:00",
            "session_type": "REGULAR",
            "topic_covered": "Binary Trees"
        })
        assert res_session.status_code == status.HTTP_201_CREATED, res_session.data
        session_id = res_session.data["id"]

        # 2. Bulk mark attendance for the period in one request
        res_mark = self.client.post(f"/api/v1/attendance/sessions/{session_id}/mark_bulk/", {
            "attendances": [
                {"student_id": str(self.student_1.id), "status": "PRESENT", "remarks": "On time"},
                {"student_id": str(self.student_2.id), "status": "ABSENT", "remarks": "Unexcused"},
            ]
        }, format="json")
        assert res_mark.status_code == status.HTTP_200_OK
        assert res_mark.data["created"] == 2

        # 3. Verify records
        r1 = StudentAttendance.objects.get(session_id=session_id, student=self.student_1)
        assert r1.status == "PRESENT"
        assert r1.marked_by == self.priya_user

        r2 = StudentAttendance.objects.get(session_id=session_id, student=self.student_2)
        assert r2.status == "ABSENT"

    # -------------------------------------------------------------------------
    # 2. Uniqueness on (student, timetable period, date)
    # -------------------------------------------------------------------------
    def test_uniqueness_on_student_period_and_date(self):
        session = AttendanceSession.objects.create(
            college=self.college,
            subject=self.subject_ds,
            semester=self.semester,
            class_section=self.section_a,
            timetable_entry=self.timetable_entry_ds,
            faculty=self.priya_faculty,
            date=self.valid_date,
            start_time=time(9, 0),
            end_time=time(10, 0),
            session_type="REGULAR"
        )

        # First record succeeds
        StudentAttendance.objects.create(
            college=self.college,
            session=session,
            student=self.student_1,
            status="PRESENT",
            marked_by=self.priya_user
        )

        # Duplicate record for same (student, session) violates uniqueness constraint
        with pytest.raises(IntegrityError):
            StudentAttendance.objects.create(
                college=self.college,
                session=session,
                student=self.student_1,
                status="ABSENT",
                marked_by=self.priya_user
            )

    # -------------------------------------------------------------------------
    # 3. Status must be strictly PRESENT or ABSENT
    # -------------------------------------------------------------------------
    def test_invalid_status_rejected(self):
        token_priya = self._get_token_for(self.priya_user, "FACULTY")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_priya}")

        session = AttendanceSession.objects.create(
            college=self.college,
            subject=self.subject_ds,
            semester=self.semester,
            class_section=self.section_a,
            timetable_entry=self.timetable_entry_ds,
            faculty=self.priya_faculty,
            date=self.valid_date,
            start_time=time(9, 0),
            end_time=time(10, 0),
            session_type="REGULAR"
        )

        # Submit invalid status e.g. "LATE" or "RANDOM"
        res = self.client.post(f"/api/v1/attendance/sessions/{session.id}/mark_bulk/", {
            "attendances": [
                {"student_id": str(self.student_1.id), "status": "UNKNOWN_STATUS"}
            ]
        }, format="json")
        assert res.status_code == status.HTTP_400_BAD_REQUEST

    # -------------------------------------------------------------------------
    # 4. Reject future dates
    # -------------------------------------------------------------------------
    def test_future_dates_rejected(self):
        token_priya = self._get_token_for(self.priya_user, "FACULTY")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_priya}")

        tomorrow = self.today + timedelta(days=1)
        res = self.client.post("/api/v1/attendance/sessions/", {
            "subject": str(self.subject_ds.id),
            "semester": str(self.semester.id),
            "class_section": str(self.section_a.id),
            "date": str(tomorrow),
            "start_time": "09:00:00",
            "end_time": "10:00:00",
            "session_type": "REGULAR"
        })
        assert res.status_code == status.HTTP_400_BAD_REQUEST
        assert "future" in str(res.data).lower()

    # -------------------------------------------------------------------------
    # 5. Reject periods not in timetable
    # -------------------------------------------------------------------------
    def test_periods_not_in_timetable_rejected(self):
        token_priya = self._get_token_for(self.priya_user, "FACULTY")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_priya}")

        # Choose a date whose day of week differs from timetable_entry_ds
        other_day_offset = 1 if self.valid_date.isoweekday() != 7 else 2
        wrong_date = self.valid_date - timedelta(days=other_day_offset)

        res = self.client.post("/api/v1/attendance/sessions/", {
            "subject": str(self.subject_ds.id),
            "semester": str(self.semester.id),
            "class_section": str(self.section_a.id),
            "timetable_entry": str(self.timetable_entry_ds.id),
            "date": str(wrong_date),
            "start_time": "09:00:00",
            "end_time": "10:00:00",
            "session_type": "REGULAR"
        })
        assert res.status_code == status.HTTP_400_BAD_REQUEST
        assert "timetable_entry" in res.data or "period" in str(res.data).lower()

    # -------------------------------------------------------------------------
    # 6. Assignment-Based Authorization
    # -------------------------------------------------------------------------
    def test_unassigned_faculty_cannot_mark_attendance(self):
        # Arun is assigned to CS202, NOT CS201
        token_arun = self._get_token_for(self.arun_user, "FACULTY")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_arun}")

        res = self.client.post("/api/v1/attendance/sessions/", {
            "subject": str(self.subject_ds.id),
            "semester": str(self.semester.id),
            "class_section": str(self.section_a.id),
            "date": str(self.valid_date),
            "start_time": "09:00:00",
            "end_time": "10:00:00",
            "session_type": "REGULAR"
        })
        assert res.status_code == status.HTTP_403_FORBIDDEN
        assert "SubjectAssignment" in str(res.data) or "permission" in str(res.data).lower()

    def test_expired_substitute_assignment_refused(self):
        # Create substitute assignment for Arun on CS201 with end_date in the past
        yesterday = self.today - timedelta(days=1)
        SubjectAssignment.objects.create(
            college=self.college,
            department=self.dept_cs,
            faculty=self.arun_faculty,
            subject=self.subject_ds,
            class_section=self.section_a,
            end_date=yesterday,
            is_active=True
        )

        token_arun = self._get_token_for(self.arun_user, "FACULTY")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_arun}")

        res = self.client.post("/api/v1/attendance/sessions/", {
            "subject": str(self.subject_ds.id),
            "semester": str(self.semester.id),
            "class_section": str(self.section_a.id),
            "date": str(self.today),
            "start_time": "09:00:00",
            "end_time": "10:00:00",
            "session_type": "REGULAR"
        })
        assert res.status_code == status.HTTP_403_FORBIDDEN

    # -------------------------------------------------------------------------
    # 7. Corrections: ONLY same faculty, Audited
    # -------------------------------------------------------------------------
    def test_corrections_allowed_only_for_same_faculty_with_audit_log(self):
        # 1. Priya marks session with student_1 ABSENT
        session = AttendanceSession.objects.create(
            college=self.college,
            subject=self.subject_ds,
            semester=self.semester,
            class_section=self.section_a,
            faculty=self.priya_faculty,
            date=self.valid_date,
            start_time=time(9, 0),
            end_time=time(10, 0),
            session_type="REGULAR"
        )
        StudentAttendance.objects.create(
            college=self.college,
            session=session,
            student=self.student_1,
            status="ABSENT",
            marked_by=self.priya_user
        )

        # 2a. Another faculty (Arun) attempts correction: refused (scoped 404/403)
        token_arun = self._get_token_for(self.arun_user, "FACULTY")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_arun}")

        res_arun_fail = self.client.post(f"/api/v1/attendance/sessions/{session.id}/mark_bulk/", {
            "attendances": [
                {"student_id": str(self.student_1.id), "status": "PRESENT", "remarks": "Arun correction"}
            ]
        }, format="json")
        assert res_arun_fail.status_code in [status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND]

        # 2b. HOD (who has department scope over the session) attempts correction: refused with 403
        hod_user = User.objects.create_user(
            email="hod.cse.test@apex.edu",
            password="Password123!",
            role="HOD",
            college=self.college,
            status="ACTIVE"
        )
        Faculty.objects.create(
            user=hod_user,
            college=self.college,
            department=self.dept_cs,
            faculty_number="FAC-HOD-TEST",
            joining_date=date(2024, 1, 1),
            designation="PROFESSOR"
        )
        token_hod = self._get_token_for(hod_user, "HOD")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_hod}")

        res_hod_fail = self.client.post(f"/api/v1/attendance/sessions/{session.id}/mark_bulk/", {
            "attendances": [
                {"student_id": str(self.student_1.id), "status": "PRESENT", "remarks": "HOD override"}
            ]
        }, format="json")
        assert res_hod_fail.status_code == status.HTTP_403_FORBIDDEN
        assert "same faculty" in str(res_hod_fail.data).lower()

        # 3. Priya (same faculty) corrects status to PRESENT: SUCCEEDS
        token_priya = self._get_token_for(self.priya_user, "FACULTY")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_priya}")

        res_priya_ok = self.client.post(f"/api/v1/attendance/sessions/{session.id}/mark_bulk/", {
            "attendances": [
                {"student_id": str(self.student_1.id), "status": "PRESENT", "remarks": "Late arrival admitted"}
            ]
        }, format="json")
        assert res_priya_ok.status_code == status.HTTP_200_OK

        # 4. Verify AuditLog entry was written with old and new values
        audit = AuditLog.objects.filter(
            action="ATTENDANCE_CORRECTION",
            resource_type="StudentAttendance"
        ).first()
        assert audit is not None
        assert audit.acting_role == "FACULTY"
        assert audit.user == self.priya_user
        assert audit.old_values["status"] == "ABSENT"
        assert audit.new_values["status"] == "PRESENT"
        assert "Late arrival admitted" in audit.new_values.get("remarks", "")

    # -------------------------------------------------------------------------
    # 8. Student and Parent Access Boundaries
    # -------------------------------------------------------------------------
    def test_student_cannot_mark_attendance(self):
        token_student = self._get_token_for(self.student_user_1, "STUDENT")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_student}")

        res = self.client.post("/api/v1/attendance/sessions/", {
            "subject": str(self.subject_ds.id),
            "semester": str(self.semester.id),
            "date": str(self.valid_date),
            "start_time": "09:00:00",
            "end_time": "10:00:00",
        })
        assert res.status_code == status.HTTP_403_FORBIDDEN

    def test_student_and_parent_scoped_attendance_views(self):
        session = AttendanceSession.objects.create(
            college=self.college,
            subject=self.subject_ds,
            semester=self.semester,
            class_section=self.section_a,
            faculty=self.priya_faculty,
            date=self.valid_date,
            start_time=time(9, 0),
            end_time=time(10, 0),
            session_type="REGULAR"
        )
        att_1 = StudentAttendance.objects.create(
            college=self.college,
            session=session,
            student=self.student_1,
            status="PRESENT",
            marked_by=self.priya_user
        )
        att_2 = StudentAttendance.objects.create(
            college=self.college,
            session=session,
            student=self.student_2,
            status="ABSENT",
            marked_by=self.priya_user
        )

        # 1. Student 1 queries attendance records: sees only own record
        token_student_1 = self._get_token_for(self.student_user_1, "STUDENT")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_student_1}")

        res_list = self.client.get("/api/v1/attendance/records/")
        assert res_list.status_code == status.HTTP_200_OK
        ids = [r["id"] for r in (res_list.data.get("results") if isinstance(res_list.data, dict) else res_list.data)]
        assert str(att_1.id) in ids
        assert str(att_2.id) not in ids

        # Student 1 direct lookup of Student 2's attendance record -> 404
        res_lookup = self.client.get(f"/api/v1/attendance/records/{att_2.id}/")
        assert res_lookup.status_code == status.HTTP_404_NOT_FOUND

        # 2. Parent queries attendance:
        token_parent = self._get_token_for(self.parent_user, "PARENT")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_parent}")

        # Linked ward attendance -> 200 OK
        res_ward = self.client.get(f"/api/v1/parent/wards/{self.student_1.id}/attendance/")
        assert res_ward.status_code == status.HTTP_200_OK

        # Unlinked ward attendance -> 404 Not Found (NEVER 403)
        res_unlinked = self.client.get(f"/api/v1/parent/wards/{self.student_2.id}/attendance/")
        assert res_unlinked.status_code == status.HTTP_404_NOT_FOUND
