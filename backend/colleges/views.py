from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django.utils import timezone
from accounts.models import AuditLog
from common.permissions import IsSuperAdmin, IsAdminOrPrincipal, IsTenantMember, get_acting_role
from .models import College
from .serializers import CollegeSerializer, CollegeDetailSerializer

class CollegeViewSet(viewsets.ModelViewSet):
    """
    CRUD for institutional Colleges.
    - SUPER_ADMIN: Can create, delete, and list all colleges.
    - PRINCIPAL: Can view and manage their own college profile.
    - Regular tenant users: Can view their current college profile.
    """
    queryset = College.objects.filter(is_deleted=False)
    serializer_class = CollegeSerializer

    def get_permissions(self):
        if self.action in ['create', 'destroy']:
            return [IsSuperAdmin()]
        if self.action in ['update', 'partial_update']:
            return [IsAdminOrPrincipal(), IsTenantMember()]
        return [permissions.IsAuthenticated()]

    def get_serializer_class(self):
        if self.action in ['retrieve', 'current']:
            return CollegeDetailSerializer
        return CollegeSerializer

    def get_queryset(self):
        user = self.request.user
        if not user or not user.is_authenticated:
            return College.objects.none()
        acting_role = get_acting_role(self.request)
        if acting_role == 'SUPER_ADMIN':
            return College.objects.filter(is_deleted=False)
        if user.college_id:
            return College.objects.filter(id=user.college_id, is_deleted=False)
        return College.objects.none()

    def perform_destroy(self, instance):
        """
        Soft-deletes a college tenant to preserve immutable AuditLog records.
        Records an immutable audit entry for compliance.
        """
        user = self.request.user
        college_name = instance.name
        college_code = instance.code
        college_id = str(instance.id)

        instance.status = 'INACTIVE'
        instance.is_deleted = True
        instance.deleted_at = timezone.now()
        instance.save(update_fields=['status', 'is_deleted', 'deleted_at'])

        AuditLog.objects.create(
            college=instance,
            user=user if user and user.is_authenticated else None,
            acting_role=get_acting_role(self.request) or 'SUPER_ADMIN',
            action="COLLEGE_DELETED",
            resource_type="College",
            resource_id=college_id,
            old_values={"name": college_name, "code": college_code, "status": "ACTIVE"},
            new_values={"status": "INACTIVE", "is_deleted": True},
        )

    @action(detail=False, methods=['get'])
    def current(self, request):
        """Returns the currently authenticated user's college profile."""
        if not request.user.college:
            if request.user.role in ['SUPER_ADMIN', 'PRINCIPAL']:
                active_college = getattr(request, 'college', None)
                if active_college:
                    return Response(self.get_serializer(active_college).data)
                first_college = College.objects.filter(is_deleted=False).first()
                if first_college:
                    serializer = self.get_serializer(first_college)
                    return Response(serializer.data)
            return Response(
                {'detail': 'User is not associated with an active college.'},
                status=status.HTTP_404_NOT_FOUND
            )
        serializer = self.get_serializer(request.user.college)
        return Response(serializer.data)
