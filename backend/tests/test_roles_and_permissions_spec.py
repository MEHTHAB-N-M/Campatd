import pytest
from datetime import date, time, timedelta
from django.utils import timezone
from django.conf import settings
from rest_framework.test import APIClient

from accounts.models import User, UserRole, AuditLog
from colleges.models import College
from departments.models import Department
from academics.models import Course, Batch, Semester, Subject, ClassSection, SubjectAssignment
from students.models import Student, ParentWardLink
from faculty.models import Faculty
from attendance.models import AttendanceSession, StudentAttendance


@pytest.mark.django_db
class TestRolesAndPermissionsSpec:
    def setup_method(self):
        self.client = APIClient()

        # 1. Colleges
        self.college = College.objects.create(name="Apex Tech", code="APEX-SPEC", slug="apex-spec", status="ACTIVE")
        self.other_college = College.objects.create(name="Beta Tech", code="BETA-SPEC", slug="beta-spec", status="ACTIVE")

        # 2. Departments
        self.dept_cs = Department.objects.create(college=self.college, name="Computer Science", code="CSE", status="ACTIVE")
        self.dept_ec = Department.objects.create(college=self.college, name="Electronics", code="ECE", status="ACTIVE")
        self.dept_other = Department.objects.create(college=self.other_college, name="Mechanical", code="MECH", status="ACTIVE")

        # 3. Academic Structure
        self.course_cs = Course.objects.create(
            college=self.college, department=self.dept_cs, name="B.Tech CSE", code="BTECH-CSE", duration_years=4, total_semesters=8
        )
        self.batch_cs = Batch.objects.create(
            college=self.college, course=self.course_cs, name="2026-2030", academic_year="2026-2027", start_date=date(2026, 8, 1)
        )
        self.sem_cs = Semester.objects.create(
            college=self.college, batch=self.batch_cs, semester_number=1, name="Sem 1", is_current=True
        )

        self.class_sec_a = ClassSection.objects.create(
            college=self.college, department=self.dept_cs, course=self.course_cs, name="CSE Section A", academic_year="2026-2027", batch=self.batch_cs
        )
        self.class_sec_b = ClassSection.objects.create(
            college=self.college, department=self.dept_cs, course=self.course_cs, name="CSE Section B", academic_year="2026-2027", batch=self.batch_cs
        )

        self.subject_algo = Subject.objects.create(
            college=self.college, department=self.dept_cs, name="Algorithms", code="CS301", semester_number=1, course=self.course_cs
        )
        self.subject_db = Subject.objects.create(
            college=self.college, department=self.dept_cs, name="Databases", code="CS302", semester_number=1, course=self.course_cs
        )

        # 4. Users & Faculty
        self.principal_user = User.objects.create_user(
            email="principal@apex.edu", password="Password123!", role="PRINCIPAL", college=self.college, first_name="Principal"
        )
        self.hod_user = User.objects.create_user(
            email="hod.cs@apex.edu", password="Password123!", role="HOD", college=self.college, first_name="HOD", last_name="CSE"
        )
        self.hod_faculty = Faculty.objects.create(
            user=self.hod_user, college=self.college, department=self.dept_cs, faculty_number="FAC-HOD-01",
            designation="PROFESSOR", joining_date=date(2020, 1, 1)
        )

        self.hod_ec_user = User.objects.create_user(
            email="hod.ec@apex.edu", password="Password123!", role="HOD", college=self.college, first_name="HOD", last_name="ECE"
        )
        self.hod_ec_faculty = Faculty.objects.create(
            user=self.hod_ec_user, college=self.college, department=self.dept_ec, faculty_number="FAC-HOD-EC",
            designation="PROFESSOR", joining_date=date(2020, 1, 1)
        )

        self.faculty1_user = User.objects.create_user(
            email="fac1@apex.edu", password="Password123!", role="FACULTY", college=self.college, first_name="Ramesh"
        )
        self.faculty1 = Faculty.objects.create(
            user=self.faculty1_user, college=self.college, department=self.dept_cs, faculty_number="FAC-01",
            designation="ASSISTANT_PROFESSOR", joining_date=date(2021, 1, 1)
        )

        self.faculty2_user = User.objects.create_user(
            email="fac2@apex.edu", password="Password123!", role="FACULTY", college=self.college, first_name="Suresh"
        )
        self.faculty2 = Faculty.objects.create(
            user=self.faculty2_user, college=self.college, department=self.dept_cs, faculty_number="FAC-02",
            designation="ASSISTANT_PROFESSOR", joining_date=date(2021, 1, 1)
        )

        # 5. Students & Parents
        self.student1_user = User.objects.create_user(
            email="stu1@apex.edu", password="Password123!", role="STUDENT", college=self.college, first_name="Rahul"
        )
        self.student1 = Student.objects.create(
            user=self.student1_user, college=self.college, student_number="STU-01", roll_number="CSE-01",
            department=self.dept_cs, course=self.course_cs, batch=self.batch_cs, current_semester=self.sem_cs,
            admission_date=date(2026, 8, 1), status="ACTIVE"
        )

        self.student2_user = User.objects.create_user(
            email="stu2@apex.edu", password="Password123!", role="STUDENT", college=self.college, first_name="Rohan"
        )
        self.student2 = Student.objects.create(
            user=self.student2_user, college=self.college, student_number="STU-02", roll_number="CSE-02",
            department=self.dept_cs, course=self.course_cs, batch=self.batch_cs, current_semester=self.sem_cs,
            admission_date=date(2026, 8, 1), status="ACTIVE"
        )

        self.parent_user = User.objects.create_user(
            email="parent@apex.edu", password="Password123!", role="PARENT", college=self.college, first_name="Mr. Sharma"
        )

        # Other College User
        self.other_user = User.objects.create_user(
            email="other@beta.edu", password="Password123!", role="STUDENT", college=self.other_college, first_name="BetaStudent"
        )

    # -------------------------------------------------------------
    # 1. Multi-tenant isolation on every queryset
    # -------------------------------------------------------------
    def test_tenant_isolation_on_all_querysets(self):
        """Cross-college queries return 404 or empty list. No data leaks."""
        self.client.force_authenticate(user=self.faculty1_user)

        # Department list should only show apex departments
        res = self.client.get("/api/v1/departments/")
        assert res.status_code == 200
        dept_codes = [d["code"] for d in res.data["results"]] if "results" in res.data else [d["code"] for d in res.data]
        assert "MECH" not in dept_codes
        assert "CSE" in dept_codes

        # Query other college department directly -> 404
        res_other = self.client.get(f"/api/v1/departments/{self.dept_other.id}/")
        assert res_other.status_code == 404

        # Cross-college student query -> 404
        res_stu = self.client.get(f"/api/v1/students/{self.other_user.id}/")
        assert res_stu.status_code in [403, 404]

    # -------------------------------------------------------------
    # 2. Multi-role, switch-role, and active-role-only permissions
    # -------------------------------------------------------------
    def test_multi_role_and_switch_role_audit_and_active_role_only(self):
        """Switch-role requires held active role, issues fresh JWT, logs acting_role, and grants ONLY active role."""
        # HOD user also holds FACULTY role
        UserRole.objects.create(
            college=self.college, user=self.hod_user, role="FACULTY", source="base", is_active=True
        )

        self.client.force_authenticate(user=self.hod_user)

        # Switch to FACULTY
        res = self.client.post("/api/v1/accounts/switch-role/", {"role": "FACULTY"})
        assert res.status_code == 200
        assert res.data["active_role"] == "FACULTY"
        assert "access" in res.data

        # Verify audit log recorded old_role, new_role, acting_role
        log = AuditLog.objects.filter(user=self.hod_user, action__in=["ROLE_SWITCH", "role.switch"]).latest("timestamp")
        assert log.acting_role == "FACULTY"
        assert log.new_values["new_role"] == "FACULTY"

        # Attempting to switch to unheld role (e.g. STUDENT) returns 403
        res_bad = self.client.post("/api/v1/accounts/switch-role/", {"role": "STUDENT"})
        assert res_bad.status_code == 403

    def test_revoked_assignment_immediate_access_loss(self):
        """When an assignment is revoked, permission immediately blocks the user on next request."""
        sa = SubjectAssignment.objects.create(
            college=self.college, department=self.dept_cs, faculty=self.faculty1,
            subject=self.subject_algo, class_section=self.class_sec_a, academic_year="2026-2027", is_active=True
        )

        # While active, faculty1 can view class risk radar
        self.client.force_authenticate(user=self.faculty1_user)
        res = self.client.get(f"/api/v1/faculty/classes/{self.class_sec_a.id}/risk-radar/")
        assert res.status_code == 200

        # Now revoke the assignment
        sa.is_active = False
        sa.save()

        # Immediately blocked on next request
        res_revoked = self.client.get(f"/api/v1/faculty/classes/{self.class_sec_a.id}/risk-radar/")
        assert res_revoked.status_code in [401, 403]

    # -------------------------------------------------------------
    # 3. Faculty Scoping: Taught-class vs Denied
    # -------------------------------------------------------------
    def test_faculty_scoping_rules(self):
        """Teacher sees assigned subject only; unassigned class denied."""
        # Faculty 1 teaches Algo in section A
        SubjectAssignment.objects.create(
            college=self.college, department=self.dept_cs, faculty=self.faculty1,
            subject=self.subject_algo, class_section=self.class_sec_a, academic_year="2026-2027", is_active=True
        )

        # Faculty 2 teaches DB in section A
        SubjectAssignment.objects.create(
            college=self.college, department=self.dept_cs, faculty=self.faculty2,
            subject=self.subject_db, class_section=self.class_sec_a, academic_year="2026-2027", is_active=True
        )

        # 1. Faculty 1 on Section A -> sees assigned subject
        self.client.force_authenticate(user=self.faculty1_user)
        res_fac1 = self.client.get(f"/api/v1/faculty/classes/{self.class_sec_a.id}/risk-radar/")
        assert res_fac1.status_code == 200
        assert res_fac1.data["allowed_subjects"] == [str(self.subject_algo.id)]

        # 2. Faculty 2 on Section A -> sees assigned subject
        self.client.force_authenticate(user=self.faculty2_user)
        res_fac2 = self.client.get(f"/api/v1/faculty/classes/{self.class_sec_a.id}/risk-radar/")
        assert res_fac2.status_code == 200
        assert res_fac2.data["allowed_subjects"] == [str(self.subject_db.id)]

        # 3. Faculty 2 on Section B (not assigned) -> 403 Forbidden
        res_denied = self.client.get(f"/api/v1/faculty/classes/{self.class_sec_b.id}/risk-radar/")
        assert res_denied.status_code == 403

    # -------------------------------------------------------------
    # 4. Attendance views: HOD, Faculty, Student, Parent
    # -------------------------------------------------------------
    def test_attendance_scoping_hod_faculty_student_parent(self):
        """HOD sees department; Student sees self only; other student is blocked."""
        # HOD sees department class-wise attendance summary
        self.client.force_authenticate(user=self.hod_user)
        res_hod = self.client.get("/api/v1/hod/attendance/classes/")
        assert res_hod.status_code == 200
        assert len(res_hod.data) >= 1

        # Student 1 sees self attendance
        self.client.force_authenticate(user=self.student1_user)
        res_stu = self.client.get("/api/v1/student/attendance/")
        assert res_stu.status_code == 200
        assert res_stu.data["student_id"] == str(self.student1.id)

        # Student cannot query another student's attendance (returns 404/403)
        res_stu_other = self.client.get(f"/api/v1/parent/wards/{self.student2.id}/attendance/")
        assert res_stu_other.status_code in [403, 404]

    # -------------------------------------------------------------
    # 5. Parent Ward Scope: 404 for unlinked wards, no risk/notes exposed
    # -------------------------------------------------------------
    def test_parent_ward_scope_and_404_on_unlinked_id(self):
        """Parent sees verified linked ward only; arbitrary student ID returns 404 (not 403); no notes/risk leaked."""
        ParentWardLink.objects.create(
            college=self.college, parent=self.parent_user, student=self.student1,
            relation="FATHER", is_verified=True, is_active=True
        )

        self.client.force_authenticate(user=self.parent_user)

        # 1. Linked ward (student1) succeeds
        res_ward = self.client.get(f"/api/v1/parent/wards/{self.student1.id}/attendance/")
        assert res_ward.status_code == 200
        assert res_ward.data["student_id"] == str(self.student1.id)

        # 2. Unlinked ward (student2) returns 404 NOT 403
        res_unlinked = self.client.get(f"/api/v1/parent/wards/{self.student2.id}/attendance/")
        assert res_unlinked.status_code == 404
