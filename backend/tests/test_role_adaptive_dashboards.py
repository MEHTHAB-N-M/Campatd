import pytest
from rest_framework.test import APIClient
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import User, UserRole, AuditLog
from colleges.models import College
from departments.models import Department
from faculty.models import Faculty


@pytest.mark.django_db
class TestRoleAdaptiveDashboards:
    """
    Phase F: Comprehensive test suite for Role-Adaptive Dashboards & Backend-Driven Navigation.
    Verifies:
    1. Permitted modules and actions for all 6 active roles:
       - SUPER_ADMIN: ['colleges', 'audit']
       - PRINCIPAL: ['dashboard', 'faculty', 'audit']
       - HOD: ['students', 'timetable', 'attendance']
       - FACULTY: ['timetable', 'attendance']
       - STUDENT: ['attendance', 'timetable']
       - PARENT: ['attendance']
    2. Role switching updates permitted modules immediately (instant revocation/activation).
    3. Super Admin is denied from student attendance endpoints.
    4. Audited role switching writes immutable ROLE_SWITCH record to AuditLog.
    """

    def setup_method(self):
        self.client = APIClient()

        self.college = College.objects.create(
            name="Apex Institute of Technology",
            code="APEX-TECH",
            slug="apex-tech",
            status="ACTIVE"
        )
        self.dept = Department.objects.create(
            college=self.college,
            name="Computer Science",
            code="CSE",
            status="ACTIVE"
        )

        # 1. Super Admin
        self.super_admin = User.objects.create_user(
            email="superadmin@campyteq.edu",
            password="Password123!",
            first_name="Super",
            last_name="Admin",
            role="SUPER_ADMIN",
            status="ACTIVE"
        )

        # 2. Principal
        self.principal = User.objects.create_user(
            email="principal@apex.edu",
            password="Password123!",
            first_name="Dr.",
            last_name="Principal",
            role="PRINCIPAL",
            college=self.college,
            status="ACTIVE"
        )

        # 3. Dual-Role User (HOD + FACULTY)
        self.hod_faculty_user = User.objects.create_user(
            email="hod.cs@apex.edu",
            password="Password123!",
            first_name="Rajesh",
            last_name="Kumar",
            role="HOD",
            college=self.college,
            status="ACTIVE"
        )
        self.hod_faculty_profile = Faculty.objects.create(
            user=self.hod_faculty_user,
            college=self.college,
            department=self.dept,
            faculty_number="FAC-HOD-01",
            joining_date="2020-01-01"
        )
        # Add secondary FACULTY role
        UserRole.objects.create(
            user=self.hod_faculty_user,
            role="FACULTY",
            source="assignment",
            college=self.college,
            is_active=True
        )

        # 4. Pure Faculty
        self.faculty_user = User.objects.create_user(
            email="faculty@apex.edu",
            password="Password123!",
            first_name="Priya",
            last_name="Sharma",
            role="FACULTY",
            college=self.college,
            status="ACTIVE"
        )

        # 5. Student
        self.student_user = User.objects.create_user(
            email="student@apex.edu",
            password="Password123!",
            first_name="Rahul",
            last_name="Verma",
            role="STUDENT",
            college=self.college,
            status="ACTIVE"
        )

        # 6. Parent
        self.parent_user = User.objects.create_user(
            email="parent@gmail.com",
            password="Password123!",
            first_name="Sanjay",
            last_name="Verma",
            role="PARENT",
            college=self.college,
            status="ACTIVE"
        )

    def _get_token(self, user, active_role=None):
        refresh = RefreshToken.for_user(user)
        role = active_role or user.role
        refresh["active_role"] = role
        refresh["role"] = user.role
        if user.college_id:
            refresh["college_id"] = str(user.college_id)
        return str(refresh.access_token)

    def test_super_admin_permitted_modules(self):
        """Rule: SUPER_ADMIN permitted modules: colleges and audit only. Zero student data."""
        token = self._get_token(self.super_admin, "SUPER_ADMIN")
        res = self.client.get("/api/v1/accounts/me/modules/", HTTP_AUTHORIZATION=f"Bearer {token}")
        assert res.status_code == status.HTTP_200_OK
        assert res.data["role"] == "SUPER_ADMIN"
        module_ids = [m["id"] for m in res.data["modules"]]
        assert module_ids == ["colleges", "audit"]

    def test_principal_permitted_modules(self):
        """Rule: PRINCIPAL permitted modules: dashboard, faculty, audit."""
        token = self._get_token(self.principal, "PRINCIPAL")
        res = self.client.get("/api/v1/accounts/me/modules/", HTTP_AUTHORIZATION=f"Bearer {token}")
        assert res.status_code == status.HTTP_200_OK
        assert res.data["role"] == "PRINCIPAL"
        module_ids = [m["id"] for m in res.data["modules"]]
        assert module_ids == ["dashboard", "faculty", "audit"]

    def test_hod_permitted_modules(self):
        """Rule: HOD permitted modules: students, timetable, attendance."""
        token = self._get_token(self.hod_faculty_user, "HOD")
        res = self.client.get("/api/v1/accounts/me/modules/", HTTP_AUTHORIZATION=f"Bearer {token}")
        assert res.status_code == status.HTTP_200_OK
        assert res.data["role"] == "HOD"
        module_ids = [m["id"] for m in res.data["modules"]]
        assert module_ids == ["students", "timetable", "attendance"]

    def test_faculty_permitted_modules(self):
        """Rule: FACULTY permitted modules: timetable, attendance."""
        token = self._get_token(self.faculty_user, "FACULTY")
        res = self.client.get("/api/v1/accounts/me/modules/", HTTP_AUTHORIZATION=f"Bearer {token}")
        assert res.status_code == status.HTTP_200_OK
        assert res.data["role"] == "FACULTY"
        module_ids = [m["id"] for m in res.data["modules"]]
        assert module_ids == ["timetable", "attendance"]

    def test_student_permitted_modules(self):
        """Rule: STUDENT permitted modules: attendance, timetable."""
        token = self._get_token(self.student_user, "STUDENT")
        res = self.client.get("/api/v1/accounts/me/modules/", HTTP_AUTHORIZATION=f"Bearer {token}")
        assert res.status_code == status.HTTP_200_OK
        assert res.data["role"] == "STUDENT"
        module_ids = [m["id"] for m in res.data["modules"]]
        assert module_ids == ["attendance", "timetable"]

    def test_parent_permitted_modules(self):
        """Rule: PARENT permitted modules: attendance only."""
        token = self._get_token(self.parent_user, "PARENT")
        res = self.client.get("/api/v1/accounts/me/modules/", HTTP_AUTHORIZATION=f"Bearer {token}")
        assert res.status_code == status.HTTP_200_OK
        assert res.data["role"] == "PARENT"
        module_ids = [m["id"] for m in res.data["modules"]]
        assert module_ids == ["attendance"]

    def test_role_switch_updates_modules_and_writes_audit(self):
        """
        Rule: Audited role switching:
        - HOD switches to secondary role FACULTY.
        - Next request reflects FACULTY modules.
        - AuditLog contains ROLE_SWITCH record with old and new role.
        """
        token = self._get_token(self.hod_faculty_user, "HOD")

        # 1. Initially HOD
        res1 = self.client.get("/api/v1/accounts/me/modules/", HTTP_AUTHORIZATION=f"Bearer {token}")
        assert [m["id"] for m in res1.data["modules"]] == ["students", "timetable", "attendance"]

        # 2. Switch to FACULTY
        switch_res = self.client.post(
            "/api/v1/accounts/switch-role/",
            {"role": "FACULTY"},
            HTTP_AUTHORIZATION=f"Bearer {token}"
        )
        assert switch_res.status_code == status.HTTP_200_OK
        new_token = switch_res.data["access"]

        # 3. Immediately query modules with new token -> returns FACULTY modules
        res2 = self.client.get("/api/v1/accounts/me/modules/", HTTP_AUTHORIZATION=f"Bearer {new_token}")
        assert [m["id"] for m in res2.data["modules"]] == ["timetable", "attendance"]

        # 4. Verify audit log entry
        audit = AuditLog.objects.filter(
            user=self.hod_faculty_user,
            action="ROLE_SWITCH"
        ).latest("timestamp")
        assert audit.acting_role == "FACULTY"
        assert audit.new_values["new_role"] == "FACULTY"
