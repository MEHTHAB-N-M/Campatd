import pytest
from django.core.management import call_command
from colleges.models import College
from accounts.models import User, UserRole
from academics.models import SubjectAssignment, TimetableEntry, Subject, ClassSection
from students.models import Student, ParentWardLink
from attendance.models import AttendanceSession, StudentAttendance
from accounts.role_modules import get_modules_for_role

@pytest.mark.django_db
class TestDemoProvisioning:
    def test_seed_demo_idempotence_and_structure(self):
        # 1. Run seed_demo
        call_command('seed_demo')

        # 2. Verify College
        apex = College.objects.get(code="APEX-TECH")
        assert apex.name == "Apex Institute of Technology"

        # 3. Verify Users and Active Roles
        super_admin = User.objects.get(email="superadmin@campyteq.io")
        principal = User.objects.get(email="principal@apex.edu")
        hod = User.objects.get(email="hod.cs@apex.edu")
        priya = User.objects.get(email="faculty.priya@apex.edu")
        arun = User.objects.get(email="faculty.arun@apex.edu")
        rahul = User.objects.get(email="student.rahul@apex.edu")
        parent = User.objects.get(email="parent.sharma@apex.edu")

        assert super_admin.role == "SUPER_ADMIN"
        assert principal.role == "PRINCIPAL"
        assert hod.role == "HOD"
        assert priya.role == "FACULTY"
        assert arun.role == "FACULTY"
        assert rahul.role == "STUDENT"
        assert parent.role == "PARENT"

        # HOD holds both HOD and FACULTY roles in UserRole
        hod_roles = set(UserRole.objects.filter(user=hod, is_active=True).values_list('role', flat=True))
        assert "HOD" in hod_roles
        assert "FACULTY" in hod_roles

        # 4. Verify SubjectAssignments
        priya_assignments = SubjectAssignment.objects.filter(faculty__user=priya, is_active=True)
        assigned_subject_codes = set(priya_assignments.values_list('subject__code', flat=True))
        assert "CS101" in assigned_subject_codes
        assert "CS103L" in assigned_subject_codes

        arun_assignments = SubjectAssignment.objects.filter(faculty__user=arun, is_active=True)
        assert "CS102" in set(arun_assignments.values_list('subject__code', flat=True))

        # 5. Verify Parent-Ward Link
        rahul_student = Student.objects.get(user=rahul)
        link = ParentWardLink.objects.get(parent=parent, student=rahul_student)
        assert link.is_verified is True
        assert link.is_active is True

        # 6. Verify Attendance Baseline (Rahul has 15/20 = 75.0% on CS101)
        sub_cs101 = Subject.objects.get(college=apex, code="CS101")
        sessions = AttendanceSession.objects.filter(college=apex, subject=sub_cs101)
        past_sessions = [s for s in sessions if s.topic_covered and "Lecture 21" not in s.topic_covered]
        assert len(past_sessions) == 20

        rahul_attendances = StudentAttendance.objects.filter(
            student=rahul_student,
            session__in=past_sessions
        )
        assert rahul_attendances.count() == 20
        present_count = rahul_attendances.filter(status="PRESENT").count()
        assert present_count == 15
        absent_count = rahul_attendances.filter(status="ABSENT").count()
        assert absent_count == 5

        # 7. Idempotence: Running seed_demo second time does not duplicate entities
        call_command('seed_demo')
        assert College.objects.filter(code="APEX-TECH").count() == 1
        assert User.objects.filter(email="student.rahul@apex.edu").count() == 1
        assert Student.objects.filter(user=rahul).count() == 1
        assert SubjectAssignment.objects.filter(faculty__user=priya, subject__code="CS101").count() == 1

    def test_role_modules_navigation_trimming(self):
        # In-scope 6 roles return curated navigation
        for role in ["SUPER_ADMIN", "PRINCIPAL", "HOD", "FACULTY", "STUDENT", "PARENT"]:
            modules = get_modules_for_role(role)
            assert len(modules) > 0

        # Out-of-scope roles return empty navigation
        for role in ["ACCOUNTANT", "SECURITY", "PRINT_STAFF", "LIBRARY_FACULTY", "LAB_FACULTY", "CLASS_INCHARGE", "MENTOR"]:
            modules = get_modules_for_role(role)
            assert modules == []

    def test_reset_demo_restores_baseline(self):
        call_command('reset_demo')
        apex = College.objects.get(code="APEX-TECH")
        assert Student.objects.filter(college=apex).count() == 300
        assert SubjectAssignment.objects.filter(college=apex, is_active=True).count() >= 3
