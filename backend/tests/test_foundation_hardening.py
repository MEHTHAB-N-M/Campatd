import pytest
from datetime import date, timedelta
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import User, UserRole, AuditLog
from colleges.models import College
from departments.models import Department
from academics.models import Course, Batch, Semester, Subject, ClassSection, SubjectAssignment
from academics.scoping import risk_queryset, is_faculty_assigned
from students.models import Student, ParentWardLink
from faculty.models import Faculty


@pytest.mark.django_db
class TestFoundationHardening:
    """
    Phase C: Comprehensive tests for Multi-Tenant Isolation, Active-Role RBAC,
    Instant Revocation, Audited Role Switching, Parent Enumeration Safety,
    and Immutable AuditLog.
    """

    def setup_method(self):
        self.client = APIClient()

        # 1. Colleges
        self.college_a = College.objects.create(
            name="Apex Institute of Technology",
            code="APEX-TECH",
            slug="apex-tech",
            status="ACTIVE"
        )
        self.college_b = College.objects.create(
            name="Beta College of Engineering",
            code="BETA-ENG",
            slug="beta-eng",
            status="ACTIVE"
        )

        # 2. Departments
        self.dept_cs_a = Department.objects.create(
            college=self.college_a,
            name="Computer Science & Engineering",
            code="CSE-A",
            status="ACTIVE"
        )
        self.dept_me_b = Department.objects.create(
            college=self.college_b,
            name="Mechanical Engineering",
            code="MECH-B",
            status="ACTIVE"
        )

        # 3. Super Admin (Global, no college)
        self.superadmin = User.objects.create_superuser(
            email="superadmin@campyteq.io",
            password="Password123!",
            first_name="Global",
            last_name="SuperAdmin"
        )

        # 4. Principals
        self.principal_a = User.objects.create_user(
            email="principal@apex.edu",
            password="Password123!",
            first_name="Prakash",
            last_name="Menon",
            role="PRINCIPAL",
            college=self.college_a,
            status="ACTIVE"
        )
        self.principal_b = User.objects.create_user(
            email="principal@beta.edu",
            password="Password123!",
            first_name="Balaji",
            last_name="Rao",
            role="PRINCIPAL",
            college=self.college_b,
            status="ACTIVE"
        )

        # 5. HOD of CSE (Apex) - Also holds FACULTY role
        self.hod_a = User.objects.create_user(
            email="hod.cse@apex.edu",
            password="Password123!",
            first_name="Anita",
            last_name="Deshmukh",
            role="HOD",
            college=self.college_a,
            status="ACTIVE"
        )
        # Give HOD an additional FACULTY role to test active-role switching
        UserRole.objects.create(
            user=self.hod_a,
            college=self.college_a,
            role="FACULTY",
            source="assignment",
            is_active=True
        )
        self.faculty_profile_hod = Faculty.objects.create(
            user=self.hod_a,
            college=self.college_a,
            department=self.dept_cs_a,
            faculty_number="FAC-HOD-01",
            joining_date=date(2024, 1, 1),
            designation="PROFESSOR"
        )

        # 6. Faculty (Apex)
        self.faculty_user_a = User.objects.create_user(
            email="priya.sharma@apex.edu",
            password="Password123!",
            first_name="Priya",
            last_name="Sharma",
            role="FACULTY",
            college=self.college_a,
            status="ACTIVE"
        )
        self.faculty_profile_a = Faculty.objects.create(
            user=self.faculty_user_a,
            college=self.college_a,
            department=self.dept_cs_a,
            faculty_number="FAC-CS-01",
            joining_date=date(2024, 6, 1),
            designation="ASSISTANT_PROFESSOR"
        )

        # 7. Academic structure for College A
        self.course_a = Course.objects.create(
            college=self.college_a,
            department=self.dept_cs_a,
            name="B.Tech Computer Science",
            code="CS-BTECH",
            duration_years=4,
            total_semesters=8
        )
        self.batch_a = Batch.objects.create(
            college=self.college_a,
            course=self.course_a,
            name="2026-2030",
            academic_year="2026-2027",
            start_date=date(2026, 8, 1)
        )
        self.section_a = ClassSection.objects.create(
            college=self.college_a,
            department=self.dept_cs_a,
            course=self.course_a,
            batch=self.batch_a,
            name="CSE Section A",
            academic_year="2026-2027"
        )
        self.subject_ds = Subject.objects.create(
            college=self.college_a,
            department=self.dept_cs_a,
            course=self.course_a,
            name="Data Structures",
            code="CS201",
            semester_number=3
        )

        # 8. Student in College A
        self.student_user_a = User.objects.create_user(
            email="rahul.verma@apex.edu",
            password="Password123!",
            first_name="Rahul",
            last_name="Verma",
            role="STUDENT",
            college=self.college_a,
            status="ACTIVE"
        )
        self.student_a = Student.objects.create(
            user=self.student_user_a,
            college=self.college_a,
            department=self.dept_cs_a,
            course=self.course_a,
            batch=self.batch_a,
            student_number="APEX-STU-001",
            roll_number="CS2601",
            admission_date=date(2026, 8, 1)
        )

        # 9. Another student in College A (Unlinked)
        self.student_user_unlinked = User.objects.create_user(
            email="sneha.patel@apex.edu",
            password="Password123!",
            first_name="Sneha",
            last_name="Patel",
            role="STUDENT",
            college=self.college_a,
            status="ACTIVE"
        )
        self.student_unlinked = Student.objects.create(
            user=self.student_user_unlinked,
            college=self.college_a,
            department=self.dept_cs_a,
            course=self.course_a,
            batch=self.batch_a,
            student_number="APEX-STU-002",
            roll_number="CS2602",
            admission_date=date(2026, 8, 1)
        )

        # 10. Parent (Linked & Verified for student_a only)
        self.parent_user = User.objects.create_user(
            email="parent.rahul@gmail.com",
            password="Password123!",
            first_name="Sanjay",
            last_name="Verma",
            role="PARENT",
            college=self.college_a,
            status="ACTIVE"
        )
        self.ward_link_verified = ParentWardLink.objects.create(
            college=self.college_a,
            parent=self.parent_user,
            student=self.student_a,
            relation="FATHER",
            is_verified=True,
            is_active=True,
            verified_by=self.principal_a,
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
    # 1. Multi-Tenant Isolation
    # -------------------------------------------------------------------------
    def test_principal_cannot_access_or_modify_other_college_resources(self):
        token_a = self._get_token_for(self.principal_a, "PRINCIPAL")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_a}")

        # Principal A lists departments: should ONLY see College A departments
        res = self.client.get("/api/v1/departments/")
        assert res.status_code == status.HTTP_200_OK
        dept_ids = [d["id"] for d in (res.data.get("results") if isinstance(res.data, dict) else res.data)]
        assert str(self.dept_cs_a.id) in dept_ids
        assert str(self.dept_me_b.id) not in dept_ids

    def test_cross_college_student_access_is_denied(self):
        token_b = self._get_token_for(self.principal_b, "PRINCIPAL")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_b}")

        # Principal B tries to retrieve Student A (belonging to College A)
        res = self.client.get(f"/api/v1/students/{self.student_a.id}/")
        assert res.status_code == status.HTTP_404_NOT_FOUND

    # -------------------------------------------------------------------------
    # 2. Active-Role RBAC & Role Switching
    # -------------------------------------------------------------------------
    def test_only_active_role_determines_permissions_never_union(self):
        # HOD user holds both HOD and FACULTY.
        # When acting as FACULTY, user cannot author subject assignments (requires HOD/Principal)
        token_faculty_mode = self._get_token_for(self.hod_a, "FACULTY")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_faculty_mode}")

        res = self.client.post("/api/v1/academics/subject-assignments/", {
            "department": str(self.dept_cs_a.id),
            "faculty": str(self.faculty_profile_a.id),
            "subject": str(self.subject_ds.id),
            "class_section": str(self.section_a.id),
            "is_active": True,
        })
        # Must be refused (403 Forbidden) because acting role is FACULTY, not HOD!
        assert res.status_code == status.HTTP_403_FORBIDDEN

    def test_audited_role_switching_success_and_rejection_of_unheld_role(self):
        token = self._get_token_for(self.hod_a, "HOD")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        # Attempt to switch to a role NOT held (e.g., PRINCIPAL)
        res_fail = self.client.post("/api/v1/accounts/switch-role/", {"role": "PRINCIPAL"})
        assert res_fail.status_code == status.HTTP_403_FORBIDDEN
        assert "do not hold" in res_fail.data.get("detail", "").lower()

        # Switch to held role (FACULTY)
        res_ok = self.client.post("/api/v1/accounts/switch-role/", {"role": "FACULTY"})
        assert res_ok.status_code == status.HTTP_200_OK
        assert res_ok.data["active_role"] == "FACULTY"
        assert "access" in res_ok.data

        # Verify AuditLog recorded the ROLE_SWITCH
        audit = AuditLog.objects.filter(
            user=self.hod_a,
            action="ROLE_SWITCH"
        ).first()
        assert audit is not None
        assert audit.acting_role == "FACULTY"
        assert audit.new_values.get("active_role") == "FACULTY"
        assert audit.old_values.get("active_role") == "HOD"

    # -------------------------------------------------------------------------
    # 3. Instant Revocation
    # -------------------------------------------------------------------------
    def test_deactivating_user_role_takes_effect_on_next_request_without_relogin(self):
        token = self._get_token_for(self.hod_a, "HOD")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        payload = {
            "department": str(self.dept_cs_a.id),
            "faculty": str(self.faculty_profile_a.id),
            "subject": str(self.subject_ds.id),
            "class_section": str(self.section_a.id),
            "is_active": True,
        }

        # First request works: active HOD can author subject assignment
        res1 = self.client.post("/api/v1/academics/subject-assignments/", payload)
        assert res1.status_code == status.HTTP_201_CREATED

        # Deactivate HOD role in UserRole
        UserRole.objects.filter(user=self.hod_a, role="HOD").update(is_active=False)

        # Next request with the SAME token must be refused immediately (instant revocation)!
        res2 = self.client.post("/api/v1/academics/subject-assignments/", payload)
        assert res2.status_code == status.HTTP_403_FORBIDDEN

    def test_instant_revocation_of_subject_assignment(self):
        # Assign Priya to Data Structures in Section A
        assignment = SubjectAssignment.objects.create(
            college=self.college_a,
            department=self.dept_cs_a,
            faculty=self.faculty_profile_a,
            subject=self.subject_ds,
            class_section=self.section_a,
            is_active=True
        )

        today = timezone.now().date()
        assert is_faculty_assigned(self.faculty_profile_a, self.subject_ds, self.section_a, today) is True

        scope_type, subject_ids = risk_queryset(self.faculty_user_a, self.section_a)
        assert scope_type == "subject"
        assert self.subject_ds.id in subject_ids

        # Revoke assignment: set is_active=False
        assignment.is_active = False
        assignment.save()

        # Immediate revocation: is_faculty_assigned is False
        assert is_faculty_assigned(self.faculty_profile_a, self.subject_ds, self.section_a, today) is False

        # Scoping function raises PermissionDenied immediately
        from django.core.exceptions import PermissionDenied
        with pytest.raises(PermissionDenied):
            risk_queryset(self.faculty_user_a, self.section_a)

    def test_expired_subject_assignment_is_revoked(self):
        # Assignment with end_date in the past
        yesterday = timezone.now().date() - timedelta(days=1)
        SubjectAssignment.objects.create(
            college=self.college_a,
            department=self.dept_cs_a,
            faculty=self.faculty_profile_a,
            subject=self.subject_ds,
            class_section=self.section_a,
            end_date=yesterday,
            is_active=True
        )

        today = timezone.now().date()
        assert is_faculty_assigned(self.faculty_profile_a, self.subject_ds, self.section_a, today) is False

        from django.core.exceptions import PermissionDenied
        with pytest.raises(PermissionDenied):
            risk_queryset(self.faculty_user_a, self.section_a)

    # -------------------------------------------------------------------------
    # 4. Super Admin Boundaries
    # -------------------------------------------------------------------------
    def test_super_admin_can_read_global_audit_logs_but_denied_student_data(self):
        token_sa = self._get_token_for(self.superadmin, "SUPER_ADMIN")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_sa}")

        # Super Admin sees all audit logs
        AuditLog.objects.create(
            college=self.college_a,
            user=self.principal_a,
            acting_role="PRINCIPAL",
            action="TEST_LOG_A"
        )
        AuditLog.objects.create(
            college=self.college_b,
            user=self.principal_b,
            acting_role="PRINCIPAL",
            action="TEST_LOG_B"
        )

        res_audit = self.client.get("/api/v1/accounts/audit-logs/")
        assert res_audit.status_code == status.HTTP_200_OK
        actions = [log["action"] for log in (res_audit.data.get("results") if isinstance(res_audit.data, dict) else res_audit.data)]
        assert "TEST_LOG_A" in actions
        assert "TEST_LOG_B" in actions

        # Super Admin has NO student academic data access (empty results)
        res_students = self.client.get("/api/v1/students/")
        assert res_students.status_code == status.HTTP_200_OK
        results = res_students.data.get("results") if isinstance(res_students.data, dict) else res_students.data
        assert len(results) == 0

    # -------------------------------------------------------------------------
    # 5. Principal Scoped Audit Logs
    # -------------------------------------------------------------------------
    def test_principal_sees_only_own_college_audit_logs(self):
        token_pa = self._get_token_for(self.principal_a, "PRINCIPAL")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_pa}")

        AuditLog.objects.create(
            college=self.college_a,
            user=self.principal_a,
            acting_role="PRINCIPAL",
            action="APEX_ACTION"
        )
        AuditLog.objects.create(
            college=self.college_b,
            user=self.principal_b,
            acting_role="PRINCIPAL",
            action="BETA_ACTION"
        )

        res = self.client.get("/api/v1/accounts/audit-logs/")
        assert res.status_code == status.HTTP_200_OK
        actions = [log["action"] for log in (res.data.get("results") if isinstance(res.data, dict) else res.data)]
        assert "APEX_ACTION" in actions
        assert "BETA_ACTION" not in actions

    # -------------------------------------------------------------------------
    # 6. Parent Enumeration Safety
    # -------------------------------------------------------------------------
    def test_parent_sees_linked_ward_but_gets_404_for_unlinked_ward(self):
        token_parent = self._get_token_for(self.parent_user, "PARENT")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_parent}")

        # Linked verified ward: 200 OK
        res_linked = self.client.get(f"/api/v1/students/{self.student_a.id}/")
        assert res_linked.status_code == status.HTTP_200_OK
        assert res_linked.data["roll_number"] == "CS2601"

        # Unlinked student in same college: MUST return 404 (NEVER 403)
        res_unlinked = self.client.get(f"/api/v1/students/{self.student_unlinked.id}/")
        assert res_unlinked.status_code == status.HTTP_404_NOT_FOUND

    def test_parent_gets_404_if_ward_link_is_unverified(self):
        # Mark the link as unverified
        self.ward_link_verified.is_verified = False
        self.ward_link_verified.save()

        token_parent = self._get_token_for(self.parent_user, "PARENT")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_parent}")

        # Even for their own child, if link is not verified -> 404
        res = self.client.get(f"/api/v1/students/{self.student_a.id}/")
        assert res.status_code == status.HTTP_404_NOT_FOUND

    # -------------------------------------------------------------------------
    # 7. Immutable AuditLog
    # -------------------------------------------------------------------------
    def test_audit_log_records_cannot_be_deleted_or_updated(self):
        log = AuditLog.objects.create(
            college=self.college_a,
            user=self.principal_a,
            acting_role="PRINCIPAL",
            action="SECURITY_CHECK"
        )

        # Instance delete attempt raises PermissionError
        with pytest.raises(PermissionError, match="strictly immutable"):
            log.delete()

        # Instance update attempt raises PermissionError
        log.action = "TAMPERED_ACTION"
        with pytest.raises(PermissionError, match="cannot be updated"):
            log.save()

        # QuerySet bulk delete raises PermissionError
        with pytest.raises(PermissionError, match="strictly immutable"):
            AuditLog.objects.filter(id=log.id).delete()

        # QuerySet bulk update raises PermissionError
        with pytest.raises(PermissionError, match="cannot be updated"):
            AuditLog.objects.filter(id=log.id).update(action="TAMPERED_BULK")
