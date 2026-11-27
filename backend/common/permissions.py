from rest_framework import permissions
from accounts.models import UserRole


def get_acting_role(request):
    """
    Resolves and re-validates the single active role for the current request.
    Enforces specification rules:
    - Permissions come only from request.user.active_role (in JWT claim or header).
    - Re-validated against the live UserRole row on EVERY request.
    - Never the union of roles.
    - Instant revocation: Deactivating a UserRole takes effect immediately on the next request.
    """
    if not request or not hasattr(request, 'user') or not request.user or not request.user.is_authenticated:
        return None

    # Cached on request object within the same request lifecycle only
    if hasattr(request, 'acting_role') and request.acting_role is not None:
        return request.acting_role

    role = None
    # 1. From decoded JWT payload if available
    auth = getattr(request, 'auth', None)
    if isinstance(auth, dict):
        role = auth.get('active_role')
    elif hasattr(auth, 'get'):
        try:
            role = auth.get('active_role')
        except Exception:
            pass

    # 2. From request header
    if not role:
        role = request.headers.get('X-Active-Role') or request.META.get('HTTP_X_ACTIVE_ROLE')

    # 3. From user's last_active_role or default
    if not role:
        role = request.user.last_active_role or request.user.get_default_active_role()

    # Instant revocation check: re-validate against live UserRole row on every request
    if role:
        is_held = UserRole.objects.filter(
            user=request.user,
            role=role,
            is_active=True
        ).exists()
        if not is_held:
            # Role assignment revoked or inactive! Deny access in this role.
            role = None

    request.acting_role = role
    request.user.active_role = role
    return role


class IsSuperAdmin(permissions.BasePermission):
    """Allows access strictly if acting role is Super Admin and actively held."""
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        acting_role = get_acting_role(request)
        return acting_role == 'SUPER_ADMIN'


class IsPrincipal(permissions.BasePermission):
    """Allows access strictly if acting role is Principal and actively held."""
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        acting_role = get_acting_role(request)
        return acting_role == 'PRINCIPAL'


class IsAdminOrPrincipal(permissions.BasePermission):
    """Allows access if acting role is either Super Admin or Principal."""
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        acting_role = get_acting_role(request)
        return acting_role in ['SUPER_ADMIN', 'PRINCIPAL']


class IsAdminPrincipalOrHOD(permissions.BasePermission):
    """Allows access if acting role is Super Admin, Principal, or HOD."""
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        acting_role = get_acting_role(request)
        return acting_role in ['SUPER_ADMIN', 'PRINCIPAL', 'HOD']


class IsHOD(permissions.BasePermission):
    """Allows access strictly if acting role is HOD and actively held."""
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        acting_role = get_acting_role(request)
        return acting_role == 'HOD'


class IsFaculty(permissions.BasePermission):
    """Allows access strictly if acting role is Faculty and actively held."""
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        acting_role = get_acting_role(request)
        return acting_role == 'FACULTY'


class IsStudent(permissions.BasePermission):
    """Allows access strictly if acting role is Student and actively held."""
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        acting_role = get_acting_role(request)
        return acting_role == 'STUDENT'


class IsParent(permissions.BasePermission):
    """Allows access strictly if acting role is Parent and actively held."""
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        acting_role = get_acting_role(request)
        return acting_role == 'PARENT'


class IsLibraryFaculty(permissions.BasePermission):
    """Allows access strictly to Library Faculty."""
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        acting_role = get_acting_role(request)
        return acting_role == 'LIBRARY_FACULTY'


class IsTenantMember(permissions.BasePermission):
    """
    Enforces strict multi-tenant isolation:
    1. Authenticated user must belong to an active college (unless Super Admin).
    2. Any accessed object with a `college` attribute must match user's college.
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        acting_role = get_acting_role(request)
        if acting_role == 'SUPER_ADMIN':
            return True
        return bool(request.user.college and request.user.college.is_active)

    def has_object_permission(self, request, view, obj):
        acting_role = get_acting_role(request)
        if acting_role == 'SUPER_ADMIN':
            return True
        if hasattr(obj, 'college_id'):
            return obj.college_id == request.user.college_id
        if hasattr(obj, 'college'):
            return obj.college == request.user.college
        return True


class HasGranularPermission(permissions.BasePermission):
    """
    Checks if the user has specific granular permission code(s).
    Enforces specification rule:
    - Only the ACTIVE role grants permissions, never the union of held roles.
    - Re-checks on every request that the active role is still active in UserRole,
      so a revoked assignment loses access immediately.
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False

        acting_role = get_acting_role(request)
        if not acting_role:
            return False

        # Super Admin override
        if acting_role == 'SUPER_ADMIN':
            return True

        required_perm = getattr(view, 'required_permission', None)
        if not required_perm:
            return True

        # Fetch permissions strictly granted to the active role
        active_role_perms = request.user.get_all_permissions_list(acting_role=acting_role)

        if isinstance(required_perm, (list, tuple)):
            return any(perm in active_role_perms for perm in required_perm)
        return required_perm in active_role_perms


class IsLinkedParent(permissions.BasePermission):
    """
    Object-level permission verifying that a parent is actively and verifiably linked to the student ward.
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        acting_role = get_acting_role(request)
        if acting_role in ['PRINCIPAL', 'SUPER_ADMIN']:
            return True
        return acting_role == 'PARENT'

    def has_object_permission(self, request, view, obj):
        from students.models import ParentWardLink
        acting_role = get_acting_role(request)
        if acting_role in ['PRINCIPAL', 'SUPER_ADMIN']:
            return True

        student = getattr(obj, 'student', obj)
        return ParentWardLink.objects.filter(
            parent=request.user,
            student=student,
            college=request.user.college,
            is_verified=True,
            is_active=True
        ).exists()
