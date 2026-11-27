from django.contrib import admin
from .models import AuditLog, User, UserRole, Role, Permission

@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """
    Append-only immutable audit log view in Django Admin.
    Modifications, updates, and deletions are strictly disabled.
    """
    list_display = ('timestamp', 'college', 'user', 'acting_role', 'action', 'resource_type', 'resource_id', 'ip_address')
    list_filter = ('action', 'acting_role', 'college')
    search_fields = ('user__email', 'action', 'resource_type', 'resource_id', 'ip_address')
    readonly_fields = [f.name for f in AuditLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ('email', 'first_name', 'last_name', 'role', 'status', 'college', 'is_active')
    list_filter = ('role', 'status', 'college')
    search_fields = ('email', 'first_name', 'last_name')


@admin.register(UserRole)
class UserRoleAdmin(admin.ModelAdmin):
    list_display = ('user', 'college', 'role', 'source', 'is_active', 'created_at')
    list_filter = ('role', 'is_active', 'source', 'college')
    search_fields = ('user__email', 'role')
