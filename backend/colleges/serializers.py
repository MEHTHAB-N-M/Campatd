from rest_framework import serializers
from .models import College

class CollegeSerializer(serializers.ModelSerializer):
    principal_name = serializers.SerializerMethodField()
    principal_email = serializers.SerializerMethodField()
    total_students = serializers.SerializerMethodField()
    total_faculty = serializers.SerializerMethodField()
    total_departments = serializers.SerializerMethodField()

    class Meta:
        model = College
        fields = [
            'id',
            'name',
            'code',
            'slug',
            'domain',
            'email',
            'phone',
            'address',
            'status',
            'logo_url',
            'settings',
            'principal_name',
            'principal_email',
            'total_students',
            'total_faculty',
            'total_departments',
            'created_at',
            'updated_at'
        ]
        read_only_fields = ['id', 'slug', 'created_at', 'updated_at']

    def get_principal_name(self, obj):
        p = obj.users.filter(role="PRINCIPAL", is_deleted=False).first()
        return p.get_full_name() if p else "Unassigned"

    def get_principal_email(self, obj):
        p = obj.users.filter(role="PRINCIPAL", is_deleted=False).first()
        return p.email if p else "—"

    def get_total_students(self, obj):
        from students.models import Student
        return Student.objects.filter(college=obj, status="ACTIVE", is_deleted=False).count()

    def get_total_faculty(self, obj):
        from faculty.models import Faculty
        return Faculty.objects.filter(college=obj, status="ACTIVE", is_deleted=False).count()

    def get_total_departments(self, obj):
        from departments.models import Department
        return Department.objects.filter(college=obj, status="ACTIVE", is_deleted=False).count()


class CollegeDetailSerializer(CollegeSerializer):
    total_users = serializers.SerializerMethodField()

    class Meta(CollegeSerializer.Meta):
        fields = CollegeSerializer.Meta.fields + ['total_users']

    def get_total_users(self, obj):
        return obj.users.filter(is_deleted=False).count()
