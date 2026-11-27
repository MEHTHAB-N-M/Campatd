import pytest
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import User, UserRole, AuditLog
from colleges.models import College


@pytest.mark.django_db
class TestCollegeDeletion:
    """
    Verification tests for College tenant deletion:
    - Super Admin can soft-delete college.
    - Soft-deletion preserves audit log integrity (status='INACTIVE', is_deleted=True).
    - Immutable AuditLog entry with action='COLLEGE_DELETED' is recorded.
    - Subsequent college list and detail queries exclude the deleted college.
    - Non-Super-Admin roles (Principal, Faculty, etc.) are strictly refused (403).
    - Unauthenticated requests are rejected (401).
    """

    def setup_method(self):
        self.client = APIClient()

        # 1. Create a college to be tested
        self.college = College.objects.create(
            name="Testing Institute of Science",
            code="TIS-01",
            slug="tis-01",
            domain="tis.edu",
            status="ACTIVE"
        )

        # 2. Super Admin user
        self.superadmin = User.objects.create_superuser(
            email="superadmin_test@campyteq.io",
            password="Password123!",
            first_name="Global",
            last_name="Admin"
        )

        # 3. Principal user
        self.principal = User.objects.create_user(
            email="principal_test@tis.edu",
            password="Password123!",
            college=self.college,
            role="PRINCIPAL",
            first_name="Dr.",
            last_name="Principal"
        )

        # 4. Faculty user
        self.faculty = User.objects.create_user(
            email="faculty_test@tis.edu",
            password="Password123!",
            college=self.college,
            role="FACULTY",
            first_name="Prof.",
            last_name="Teacher"
        )

    def _token(self, user, active_role):
        refresh = RefreshToken.for_user(user)
        refresh["active_role"] = active_role
        return str(refresh.access_token)

    def test_superadmin_can_delete_college(self):
        """Super Admin can soft-delete a college; an immutable audit record is created."""
        token = self._token(self.superadmin, "SUPER_ADMIN")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        initial_audit_count = AuditLog.objects.filter(action="COLLEGE_DELETED").count()

        resp = self.client.delete(f"/api/v1/colleges/{self.college.id}/")
        assert resp.status_code == status.HTTP_204_NO_CONTENT

        # Verify soft-delete state in database
        self.college.refresh_from_db()
        assert self.college.is_deleted is True
        assert self.college.status == "INACTIVE"
        assert self.college.deleted_at is not None

        # Verify immutable audit log entry
        new_audit_count = AuditLog.objects.filter(action="COLLEGE_DELETED").count()
        assert new_audit_count == initial_audit_count + 1

        audit = AuditLog.objects.filter(action="COLLEGE_DELETED", resource_id=str(self.college.id)).first()
        assert audit is not None
        assert audit.acting_role == "SUPER_ADMIN"
        assert audit.user == self.superadmin
        assert audit.new_values.get("is_deleted") is True
        assert audit.new_values.get("status") == "INACTIVE"

        # Verify college is excluded from active listings
        list_resp = self.client.get("/api/v1/colleges/")
        assert list_resp.status_code == status.HTTP_200_OK
        results = list_resp.data if isinstance(list_resp.data, list) else list_resp.data.get("results", [])
        college_ids = [c["id"] for c in results]
        assert str(self.college.id) not in college_ids

        # Verify detail query returns 404
        detail_resp = self.client.get(f"/api/v1/colleges/{self.college.id}/")
        assert detail_resp.status_code == status.HTTP_404_NOT_FOUND

    def test_principal_cannot_delete_college(self):
        """Principals cannot delete their own or any college (403 Forbidden)."""
        token = self._token(self.principal, "PRINCIPAL")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        resp = self.client.delete(f"/api/v1/colleges/{self.college.id}/")
        assert resp.status_code == status.HTTP_403_FORBIDDEN

        # Verify college was not modified
        self.college.refresh_from_db()
        assert self.college.is_deleted is False
        assert self.college.status == "ACTIVE"

    def test_faculty_cannot_delete_college(self):
        """Faculty cannot delete a college (403 Forbidden)."""
        token = self._token(self.faculty, "FACULTY")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        resp = self.client.delete(f"/api/v1/colleges/{self.college.id}/")
        assert resp.status_code == status.HTTP_403_FORBIDDEN

    def test_unauthenticated_cannot_delete_college(self):
        """Unauthenticated requests are rejected (401 Unauthorized)."""
        resp = self.client.delete(f"/api/v1/colleges/{self.college.id}/")
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED
