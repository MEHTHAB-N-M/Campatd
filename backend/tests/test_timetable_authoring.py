import pytest
from datetime import date, time
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken

from colleges.models import College
from accounts.models import User, UserRole, AuditLog
from departments.models import Department
from academics.models import Course, Batch, Semester, Subject, TimetableEntry
from faculty.models import Faculty


@pytest.mark.django_db
class TestHODTimetableAuthoring:
    """
    Verifies that Head of Department (HOD) can author, view, filter,
    update, and delete timetable entries for all faculty in their department,
    with row-level tenant and department isolation, and immutable audit logs.
    """

    def setup_method(self):
        self.client = APIClient()

        # 1. College
        self.college = College.objects.create(
            name="Apex Institute of Technology",
            code="APEX-TT",
            slug="apex-tt",
            status="ACTIVE"
        )

        # 2. Departments
        self.dept_cs = Department.objects.create(
            college=self.college,
            name="Computer Science & Engineering",
            code="CSE",
            status="ACTIVE"
        )
        self.dept_math = Department.objects.create(
            college=self.college,
            name="Mathematics",
            code="MATH",
            status="ACTIVE"
        )

        # 3. HOD User (CS)
        self.hod_user = User.objects.create_user(
            email="hod.cs@apex.edu",
            password="Password123!",
            role="HOD",
            college=self.college,
            first_name="Anita",
            last_name="Desai"
        )
        self.hod_faculty = Faculty.objects.create(
            user=self.hod_user,
            college=self.college,
            faculty_number="FAC-HOD-01",
            department=self.dept_cs,
            designation="PROFESSOR",
            qualification="Ph.D. CS",
            joining_date=date(2018, 1, 1),
            status="ACTIVE"
        )
        self.dept_cs.hod = self.hod_faculty
        self.dept_cs.save(update_fields=["hod"])

        # 4. Faculty 1 in CS (Priya)
        self.priya_user = User.objects.create_user(
            email="faculty.priya@apex.edu",
            password="Password123!",
            role="FACULTY",
            college=self.college,
            first_name="Priya",
            last_name="Sharma"
        )
        self.priya_faculty = Faculty.objects.create(
            user=self.priya_user,
            college=self.college,
            faculty_number="FAC-CSE-01",
            department=self.dept_cs,
            designation="ASSISTANT_PROFESSOR",
            qualification="M.Tech CSE",
            joining_date=date(2021, 6, 1),
            status="ACTIVE"
        )

        # 5. Faculty 2 in CS (Arun)
        self.arun_user = User.objects.create_user(
            email="faculty.arun@apex.edu",
            password="Password123!",
            role="FACULTY",
            college=self.college,
            first_name="Arun",
            last_name="Verma"
        )
        self.arun_faculty = Faculty.objects.create(
            user=self.arun_user,
            college=self.college,
            faculty_number="FAC-CSE-02",
            department=self.dept_cs,
            designation="ASSISTANT_PROFESSOR",
            qualification="M.Tech CSE",
            joining_date=date(2022, 1, 1),
            status="ACTIVE"
        )

        # 6. Academic structure in CS
        self.course_cs = Course.objects.create(
            college=self.college,
            department=self.dept_cs,
            name="B.Tech Computer Science",
            code="BTECH-CSE",
            duration_years=4,
            total_semesters=8
        )
        self.batch_cs = Batch.objects.create(
            college=self.college,
            course=self.course_cs,
            name="2026-2030 Batch (CSE)",
            academic_year="2026-2027",
            start_date=date(2026, 8, 1)
        )
        self.sem_cs = Semester.objects.create(
            college=self.college,
            batch=self.batch_cs,
            semester_number=1,
            name="Semester 1",
            is_current=True
        )
        self.subj_cs101 = Subject.objects.create(
            college=self.college,
            department=self.dept_cs,
            course=self.course_cs,
            name="Programming Fundamentals",
            code="CS101",
            credits=4,
            semester_number=1
        )
        self.subj_cs102 = Subject.objects.create(
            college=self.college,
            department=self.dept_cs,
            course=self.course_cs,
            name="Discrete Mathematics for CS",
            code="CS102",
            credits=4,
            semester_number=1
        )

        # 7. Academic structure in MATH (Other Department)
        self.course_math = Course.objects.create(
            college=self.college,
            department=self.dept_math,
            name="B.Sc Mathematics",
            code="BSC-MATH",
            duration_years=3,
            total_semesters=6
        )
        self.batch_math = Batch.objects.create(
            college=self.college,
            course=self.course_math,
            name="2026-2029 Batch (MATH)",
            academic_year="2026-2027",
            start_date=date(2026, 8, 1)
        )
        self.sem_math = Semester.objects.create(
            college=self.college,
            batch=self.batch_math,
            semester_number=1,
            name="Semester 1",
            is_current=True
        )
        self.subj_ma101 = Subject.objects.create(
            college=self.college,
            department=self.dept_math,
            course=self.course_math,
            name="Calculus I",
            code="MA101",
            credits=4,
            semester_number=1
        )

    def _token(self, user, active_role):
        refresh = RefreshToken.for_user(user)
        refresh["active_role"] = active_role
        return str(refresh.access_token)

    def test_hod_can_create_timetable_slot_for_all_faculty(self):
        """HOD can create a timetable slot for any faculty member in their department."""
        token = self._token(self.hod_user, "HOD")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        initial_audit_count = AuditLog.objects.filter(action="TIMETABLE_ENTRY_CREATED").count()

        payload = {
            "course": str(self.course_cs.id),
            "batch": str(self.batch_cs.id),
            "semester": str(self.sem_cs.id),
            "subject": str(self.subj_cs101.id),
            "faculty": str(self.priya_faculty.id),
            "day_of_week": 1,  # Monday
            "start_time": "09:00",
            "end_time": "10:00",
            "room": "Hall 301"
        }

        resp = self.client.post("/api/v1/academics/timetable/", payload)
        assert resp.status_code == status.HTTP_201_CREATED
        entry_id = resp.data["id"]

        # Verify database record
        entry = TimetableEntry.objects.get(id=entry_id)
        assert entry.subject == self.subj_cs101
        assert entry.faculty == self.priya_faculty
        assert entry.room == "Hall 301"

        # Verify audit log recorded
        assert AuditLog.objects.filter(action="TIMETABLE_ENTRY_CREATED", resource_id=entry_id).exists()

    def test_hod_can_filter_timetable_by_faculty(self):
        """HOD can view and filter timetable entries by faculty_id."""
        token = self._token(self.hod_user, "HOD")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        # Slot 1 for Priya
        t1 = TimetableEntry.objects.create(
            college=self.college,
            course=self.course_cs,
            batch=self.batch_cs,
            semester=self.sem_cs,
            subject=self.subj_cs101,
            faculty=self.priya_faculty,
            day_of_week=1,
            start_time=time(9, 0),
            end_time=time(10, 0),
            room="Hall 301"
        )

        # Slot 2 for Arun
        t2 = TimetableEntry.objects.create(
            college=self.college,
            course=self.course_cs,
            batch=self.batch_cs,
            semester=self.sem_cs,
            subject=self.subj_cs102,
            faculty=self.arun_faculty,
            day_of_week=1,
            start_time=time(10, 15),
            end_time=time(11, 15),
            room="Hall 302"
        )

        # 1. Query all for Monday
        res_all = self.client.get("/api/v1/academics/timetable/?day_of_week=1")
        assert res_all.status_code == status.HTTP_200_OK
        results = res_all.data if isinstance(res_all.data, list) else res_all.data.get("results", [])
        entry_ids = [e["id"] for e in results]
        assert str(t1.id) in entry_ids
        assert str(t2.id) in entry_ids

        # 2. Filter by Priya's faculty ID
        res_priya = self.client.get(f"/api/v1/academics/timetable/?day_of_week=1&faculty_id={self.priya_faculty.id}")
        assert res_priya.status_code == status.HTTP_200_OK
        results_priya = res_priya.data if isinstance(res_priya.data, list) else res_priya.data.get("results", [])
        priya_ids = [e["id"] for e in results_priya]
        assert str(t1.id) in priya_ids
        assert str(t2.id) not in priya_ids

    def test_hod_can_update_and_delete_slot(self):
        """HOD can update and delete timetable entries in their department."""
        token = self._token(self.hod_user, "HOD")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        slot = TimetableEntry.objects.create(
            college=self.college,
            course=self.course_cs,
            batch=self.batch_cs,
            semester=self.sem_cs,
            subject=self.subj_cs101,
            faculty=self.priya_faculty,
            day_of_week=2,
            start_time=time(11, 30),
            end_time=time(12, 30),
            room="Hall 301"
        )

        # Update room
        patch_resp = self.client.patch(f"/api/v1/academics/timetable/{slot.id}/", {"room": "Advanced CS Lab"})
        assert patch_resp.status_code == status.HTTP_200_OK
        slot.refresh_from_db()
        assert slot.room == "Advanced CS Lab"
        assert AuditLog.objects.filter(action="TIMETABLE_ENTRY_UPDATED", resource_id=str(slot.id)).exists()

        # Delete slot
        del_resp = self.client.delete(f"/api/v1/academics/timetable/{slot.id}/")
        assert del_resp.status_code == status.HTTP_204_NO_CONTENT
        assert not TimetableEntry.objects.filter(id=slot.id).exists()
        assert AuditLog.objects.filter(action="TIMETABLE_ENTRY_DELETED", resource_id=str(slot.id)).exists()

    def test_hod_cannot_author_timetable_for_other_department(self):
        """HOD cannot author timetable slots for another department's course (refused with 403)."""
        token = self._token(self.hod_user, "HOD")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        payload = {
            "course": str(self.course_math.id),
            "batch": str(self.batch_math.id),
            "semester": str(self.sem_math.id),
            "subject": str(self.subj_ma101.id),
            "faculty": str(self.priya_faculty.id),
            "day_of_week": 1,
            "start_time": "09:00",
            "end_time": "10:00",
            "room": "Maths Hall 101"
        }

        resp = self.client.post("/api/v1/academics/timetable/", payload)
        assert resp.status_code == status.HTTP_403_FORBIDDEN
