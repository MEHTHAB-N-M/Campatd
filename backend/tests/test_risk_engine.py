import pytest
from datetime import date, time, timedelta
from rest_framework.test import APIClient
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken
from django.utils import timezone

from accounts.models import User, UserRole, AuditLog
from colleges.models import College
from departments.models import Department
from academics.models import Course, Batch, Semester, Subject, ClassSection, TimetableEntry, SubjectAssignment
from students.models import Student, ParentWardLink
from faculty.models import Faculty
from attendance.models import AttendanceSession, StudentAttendance, AttendanceAlert
from attendance.risk_engine import (
    calculate_attendance_percentage,
    is_at_risk,
    calculate_classes_needed_to_recover,
    calculate_student_overall_attendance,
)


@pytest.mark.django_db
class TestRiskEngine:
    """
    Phase E: Comprehensive test suite for 75% Risk Radar Engine and In-App Alerts.
    Verifies:
    1. Mathematical rules:
       - Running %: (attended / conducted) * 100
       - At risk: strictly < 75.0% (75.0% is NOT at risk; 74.99% is)
       - Recovery classes formula: ceil((T*c - 100*a) / (100 - T)) = max(0, ceil(3c - 4a)) for T=75
       - Combining lecture (1 hr) and lab (2 hrs) weights
       - Zero conducted classes returns 100.0%, 0 recovery, no divide-by-zero
    2. Role-based scoping of 75% Risk Radar (/api/v1/attendance/records/defaulters/):
       - Super Admin: refused (403 PermissionDenied, no student data)
       - Student / Parent: refused on institutional list (403)
       - Faculty: assigned class sections only
       - HOD: own department only
       - Principal: college-wide summary and all departments
    3. Principal campus summary drilldown (/api/v1/attendance/records/campus-summary/):
       - Principal: 200 OK with department metrics
       - Non-Principal: 403 Forbidden
    4. In-App AttendanceAlerts:
       - Created when crossing below 75%
       - Scoped viewing for Student, Parent, Faculty, HOD, Principal
       - Student can mark alert as read via /mark-read/
    5. Student self view & Parent ward view:
       - Student self view returns calculated metrics & recovery classes
       - Parent sees linked ward's metrics; unlinked student returns 404
    """

    def setup_method(self):
        self.client = APIClient()

        # 1. College
        self.college = College.objects.create(
            name="Apex Institute of Technology",
            code="APEX-TECH",
            slug="apex-tech",
            status="ACTIVE"
        )

        # 2. Departments
        self.dept_cs = Department.objects.create(
            college=self.college,
            name="Computer Science & Engineering",
            code="CSE",
            status="ACTIVE"
        )
        self.dept_ec = Department.objects.create(
            college=self.college,
            name="Electronics & Communication",
            code="ECE",
            status="ACTIVE"
        )

        # 3. Courses
        self.course_cs = Course.objects.create(
            college=self.college,
            department=self.dept_cs,
            name="B.Tech Computer Science",
            code="CS-BTECH",
            duration_years=4,
            total_semesters=8
        )
        self.course_ec = Course.objects.create(
            college=self.college,
            department=self.dept_ec,
            name="B.Tech Electronics",
            code="EC-BTECH",
            duration_years=4,
            total_semesters=8
        )

        # 4. Batches & Semesters
        self.batch_cs = Batch.objects.create(
            college=self.college,
            course=self.course_cs,
            name="2026-2030-CS",
            academic_year="2026-2027",
            start_date=date(2026, 8, 1)
        )
        self.batch_ec = Batch.objects.create(
            college=self.college,
            course=self.course_ec,
            name="2026-2030-EC",
            academic_year="2026-2027",
            start_date=date(2026, 8, 1)
        )

        self.sem_cs = Semester.objects.create(
            college=self.college,
            batch=self.batch_cs,
            semester_number=3,
            name="Semester 3 CS",
            is_current=True
        )
        self.sem_ec = Semester.objects.create(
            college=self.college,
            batch=self.batch_ec,
            semester_number=3,
            name="Semester 3 EC",
            is_current=True
        )

        # 5. Sections
        self.section_cs = ClassSection.objects.create(
            college=self.college,
            department=self.dept_cs,
            course=self.course_cs,
            batch=self.batch_cs,
            name="CSE Section A",
            academic_year="2026-2027"
        )
        self.section_ec = ClassSection.objects.create(
            college=self.college,
            department=self.dept_ec,
            course=self.course_ec,
            batch=self.batch_ec,
            name="ECE Section A",
            academic_year="2026-2027"
        )

        # 6. Subjects
        self.subj_cs_theory = Subject.objects.create(
            college=self.college,
            department=self.dept_cs,
            course=self.course_cs,
            name="Data Structures",
            code="CS201",
            semester_number=3,
            subject_type="THEORY",
            credits=4
        )
        self.subj_cs_lab = Subject.objects.create(
            college=self.college,
            department=self.dept_cs,
            course=self.course_cs,
            name="DS Lab",
            code="CS201L",
            semester_number=3,
            subject_type="PRACTICAL",
            credits=2
        )
        self.subj_ec = Subject.objects.create(
            college=self.college,
            department=self.dept_ec,
            course=self.course_ec,
            name="Signals and Systems",
            code="EC201",
            semester_number=3,
            subject_type="THEORY",
            credits=4
        )

        # 7. Super Admin
        self.super_admin = User.objects.create_user(
            email="superadmin@campyteq.edu",
            password="Password123!",
            first_name="Global",
            last_name="SuperAdmin",
            role="SUPER_ADMIN",
            status="ACTIVE"
        )

        # 8. Principal
        self.principal_user = User.objects.create_user(
            email="principal@apex.edu",
            password="Password123!",
            first_name="Dr.",
            last_name="Principal",
            role="PRINCIPAL",
            college=self.college,
            status="ACTIVE"
        )

        # 9. HOD CS
        self.hod_cs_user = User.objects.create_user(
            email="hod.cs@apex.edu",
            password="Password123!",
            first_name="HOD",
            last_name="ComputerScience",
            role="HOD",
            college=self.college,
            status="ACTIVE"
        )
        self.hod_cs_fac = Faculty.objects.create(
            user=self.hod_cs_user,
            college=self.college,
            department=self.dept_cs,
            faculty_number="FAC-HOD-CS",
            joining_date=date(2020, 1, 1),
            designation="PROFESSOR"
        )

        # 10. Faculty Priya (Assigned to CS201 in Section CS-A)
        self.faculty_priya = User.objects.create_user(
            email="priya@apex.edu",
            password="Password123!",
            first_name="Priya",
            last_name="Sharma",
            role="FACULTY",
            college=self.college,
            status="ACTIVE"
        )
        self.faculty_profile_priya = Faculty.objects.create(
            user=self.faculty_priya,
            college=self.college,
            department=self.dept_cs,
            faculty_number="FAC-CS-01",
            joining_date=date(2022, 1, 1),
            designation="ASSISTANT_PROFESSOR"
        )
        self.assignment_priya = SubjectAssignment.objects.create(
            college=self.college,
            department=self.dept_cs,
            faculty=self.faculty_profile_priya,
            subject=self.subj_cs_theory,
            class_section=self.section_cs,
            is_active=True
        )

        # 11. Student 1 (CS At-Risk student)
        self.student_user_1 = User.objects.create_user(
            email="rahul.verma@apex.edu",
            password="Password123!",
            first_name="Rahul",
            last_name="Verma",
            role="STUDENT",
            college=self.college,
            status="ACTIVE"
        )
        self.student_1 = Student.objects.create(
            user=self.student_user_1,
            college=self.college,
            department=self.dept_cs,
            course=self.course_cs,
            batch=self.batch_cs,
            current_semester=self.sem_cs,
            student_number="STU-CS-001",
            roll_number="CS2601",
            admission_date=date(2026, 8, 1),
            status="ACTIVE"
        )

        # 12. Student 2 (CS Safe student)
        self.student_user_2 = User.objects.create_user(
            email="sneha.patel@apex.edu",
            password="Password123!",
            first_name="Sneha",
            last_name="Patel",
            role="STUDENT",
            college=self.college,
            status="ACTIVE"
        )
        self.student_2 = Student.objects.create(
            user=self.student_user_2,
            college=self.college,
            department=self.dept_cs,
            course=self.course_cs,
            batch=self.batch_cs,
            current_semester=self.sem_cs,
            student_number="STU-CS-002",
            roll_number="CS2602",
            admission_date=date(2026, 8, 1),
            status="ACTIVE"
        )

        # 13. Student 3 (EC Department student)
        self.student_user_3 = User.objects.create_user(
            email="arun.kumar@apex.edu",
            password="Password123!",
            first_name="Arun",
            last_name="Kumar",
            role="STUDENT",
            college=self.college,
            status="ACTIVE"
        )
        self.student_3 = Student.objects.create(
            user=self.student_user_3,
            college=self.college,
            department=self.dept_ec,
            course=self.course_ec,
            batch=self.batch_ec,
            current_semester=self.sem_ec,
            student_number="STU-EC-001",
            roll_number="EC2601",
            admission_date=date(2026, 8, 1),
            status="ACTIVE"
        )

        # 14. Parent linked to Student 1
        self.parent_user = User.objects.create_user(
            email="parent.rahul@gmail.com",
            password="Password123!",
            first_name="Sanjay",
            last_name="Verma",
            role="PARENT",
            college=self.college,
            status="ACTIVE"
        )
        self.parent_link = ParentWardLink.objects.create(
            college=self.college,
            parent=self.parent_user,
            student=self.student_1,
            relation="FATHER",
            is_verified=True,
            is_active=True,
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
    # 1. Mathematical Formulas and Edge Cases
    # -------------------------------------------------------------------------

    def test_exact_75_percent_is_not_at_risk(self):
        """Rule: Exactly 75.0% is NOT at risk (75.0 < 75.0 is False)."""
        assert is_at_risk(75.0) is False
        assert is_at_risk(75.01) is False
        assert is_at_risk(80.0) is False

    def test_74_99_percent_is_at_risk(self):
        """Rule: 74.99% IS at risk (74.99 < 75.0 is True)."""
        assert is_at_risk(74.99) is True
        assert is_at_risk(70.0) is True
        assert is_at_risk(0.0) is True

    def test_recovery_classes_needed_formula(self):
        """
        Rule: Formula x = ceil((T*c - 100*a) / (100 - T)).
        For T = 75, x = max(0, ceil(3*c - 4*a)).
        - 20 conducted, 15 attended -> 75% -> recovery 0.
        - 20 conducted, 14 attended -> 70% -> 3(20) - 4(14) = 60 - 56 = 4 classes needed.
          Verifying: attending 4 consecutive classes yields (14 + 4) / (20 + 4) = 18 / 24 = 75.0%.
        """
        assert calculate_classes_needed_to_recover(attended_hours=15.0, conducted_hours=20.0) == 0
        assert calculate_classes_needed_to_recover(attended_hours=14.0, conducted_hours=20.0) == 4

        # Verify math
        a_new = 14.0 + 4
        c_new = 20.0 + 4
        assert calculate_attendance_percentage(a_new, c_new) == 75.0

    def test_zero_conducted_hours_edge_case(self):
        """Edge case: 0 conducted hours returns 100.0%, no risk, 0 recovery classes."""
        pct = calculate_attendance_percentage(0.0, 0.0)
        assert pct == 100.0
        assert is_at_risk(pct) is False
        assert calculate_classes_needed_to_recover(0.0, 0.0) == 0

    def test_combining_lecture_and_lab_hours(self):
        """
        Rule: Combines lecture (1.0 hour) and lab (2.0 hours) sessions into conducted/attended hours.
        - Student 1 attends 1 lecture (1 hr), but misses 1 lab session (2 hrs).
        - Conducted: 3.0 hours. Attended: 1.0 hour.
        - Percentage: 1.0 / 3.0 * 100 = 33.33%.
        """
        today = timezone.now().date()

        # Lecture session (1.0 hour)
        lec_session = AttendanceSession.objects.create(
            college=self.college,
            faculty=self.faculty_profile_priya,
            subject=self.subj_cs_theory,
            semester=self.sem_cs,
            session_type="REGULAR",
            date=today - timedelta(days=2),
            start_time=time(9, 0),
            end_time=time(10, 0),
        )
        StudentAttendance.objects.create(
            college=self.college, session=lec_session, student=self.student_1, status="PRESENT"
        )

        # Lab session (2.0 hours)
        lab_session = AttendanceSession.objects.create(
            college=self.college,
            faculty=self.faculty_profile_priya,
            subject=self.subj_cs_lab,
            semester=self.sem_cs,
            session_type="LAB",
            date=today - timedelta(days=1),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )
        StudentAttendance.objects.create(
            college=self.college, session=lab_session, student=self.student_1, status="ABSENT"
        )

        overall = calculate_student_overall_attendance(self.student_1, generate_alerts=False)
        assert overall["overall_conducted_hours"] == 3.0
        assert overall["overall_attended_hours"] == 1.0
        assert overall["overall_percentage"] == 33.33
        assert overall["is_at_risk"] is True
        # classes needed: 3(3) - 4(1) = 9 - 4 = 5 classes
        assert overall["classes_needed_to_recover"] == 5

    # -------------------------------------------------------------------------
    # 2. Scoped 75% Risk Radar Endpoints
    # -------------------------------------------------------------------------

    def test_super_admin_refused_from_risk_radar(self):
        """Rule: Super Admin has NO access to student attendance data (403 PermissionDenied)."""
        token = self._get_token_for(self.super_admin, "SUPER_ADMIN")
        res = self.client.get(
            "/api/v1/attendance/records/defaulters/",
            HTTP_AUTHORIZATION=f"Bearer {token}"
        )
        assert res.status_code == status.HTTP_403_FORBIDDEN

    def test_student_and_parent_refused_from_institutional_radar(self):
        """Rule: Students and Parents cannot query the institutional risk radar endpoint."""
        token_s = self._get_token_for(self.student_user_1, "STUDENT")
        res_s = self.client.get(
            "/api/v1/attendance/records/defaulters/",
            HTTP_AUTHORIZATION=f"Bearer {token_s}"
        )
        assert res_s.status_code == status.HTTP_403_FORBIDDEN

        token_p = self._get_token_for(self.parent_user, "PARENT")
        res_p = self.client.get(
            "/api/v1/attendance/records/defaulters/",
            HTTP_AUTHORIZATION=f"Bearer {token_p}"
        )
        assert res_p.status_code == status.HTTP_403_FORBIDDEN

    def test_faculty_sees_only_assigned_class_defaulters(self):
        """
        Rule: Faculty only sees defaulters in sections assigned to them via SubjectAssignment.
        - Student 1 (CS) is at risk (< 75%).
        - Student 3 (EC) is at risk (< 75%).
        - Faculty Priya should only see Student 1, NOT Student 3.
        """
        today = timezone.now().date()

        # Session where Student 1 was absent in CS-A
        s1_sess = AttendanceSession.objects.create(
            college=self.college,
            faculty=self.faculty_profile_priya,
            subject=self.subj_cs_theory,
            semester=self.sem_cs,
            session_type="REGULAR",
            date=today - timedelta(days=2),
            start_time=time(9, 0),
            end_time=time(10, 0),
            class_section=self.section_cs,
        )
        StudentAttendance.objects.create(
            college=self.college, session=s1_sess, student=self.student_1, status="ABSENT"
        )

        # Session where Student 3 was absent in EC
        s3_sess = AttendanceSession.objects.create(
            college=self.college,
            faculty=self.faculty_profile_priya,
            subject=self.subj_ec,
            semester=self.sem_ec,
            session_type="REGULAR",
            date=today - timedelta(days=2),
            start_time=time(9, 0),
            end_time=time(10, 0),
            class_section=self.section_ec,
        )
        StudentAttendance.objects.create(
            college=self.college, session=s3_sess, student=self.student_3, status="ABSENT"
        )

        token = self._get_token_for(self.faculty_priya, "FACULTY")
        res = self.client.get(
            "/api/v1/attendance/records/defaulters/",
            HTTP_AUTHORIZATION=f"Bearer {token}"
        )
        assert res.status_code == status.HTTP_200_OK

        returned_student_ids = [d["student_id"] for d in res.data]
        assert str(self.student_1.id) in returned_student_ids
        assert str(self.student_3.id) not in returned_student_ids

    def test_hod_sees_only_own_department_defaulters(self):
        """
        Rule: HOD only sees defaulters from their own department.
        - CS HOD sees Student 1 (CS), but NOT Student 3 (EC).
        """
        today = timezone.now().date()

        sess_cs = AttendanceSession.objects.create(
            college=self.college,
            faculty=self.faculty_profile_priya,
            subject=self.subj_cs_theory,
            semester=self.sem_cs,
            session_type="REGULAR",
            date=today - timedelta(days=1),
            start_time=time(9, 0),
            end_time=time(10, 0),
        )
        StudentAttendance.objects.create(
            college=self.college, session=sess_cs, student=self.student_1, status="ABSENT"
        )

        sess_ec = AttendanceSession.objects.create(
            college=self.college,
            faculty=self.faculty_profile_priya,
            subject=self.subj_ec,
            semester=self.sem_ec,
            session_type="REGULAR",
            date=today - timedelta(days=1),
            start_time=time(9, 0),
            end_time=time(10, 0),
        )
        StudentAttendance.objects.create(
            college=self.college, session=sess_ec, student=self.student_3, status="ABSENT"
        )

        token = self._get_token_for(self.hod_cs_user, "HOD")
        res = self.client.get(
            "/api/v1/attendance/records/defaulters/",
            HTTP_AUTHORIZATION=f"Bearer {token}"
        )
        assert res.status_code == status.HTTP_200_OK

        returned_student_ids = [d["student_id"] for d in res.data]
        assert str(self.student_1.id) in returned_student_ids
        assert str(self.student_3.id) not in returned_student_ids

    def test_principal_sees_college_wide_defaulters_and_campus_summary(self):
        """
        Rule: Principal sees college-wide defaulters and campus summary breakdown.
        """
        today = timezone.now().date()

        sess_cs = AttendanceSession.objects.create(
            college=self.college,
            faculty=self.faculty_profile_priya,
            subject=self.subj_cs_theory,
            semester=self.sem_cs,
            session_type="REGULAR",
            date=today - timedelta(days=1),
            start_time=time(9, 0),
            end_time=time(10, 0),
        )
        StudentAttendance.objects.create(
            college=self.college, session=sess_cs, student=self.student_1, status="ABSENT"
        )

        sess_ec = AttendanceSession.objects.create(
            college=self.college,
            faculty=self.faculty_profile_priya,
            subject=self.subj_ec,
            semester=self.sem_ec,
            session_type="REGULAR",
            date=today - timedelta(days=1),
            start_time=time(9, 0),
            end_time=time(10, 0),
        )
        StudentAttendance.objects.create(
            college=self.college, session=sess_ec, student=self.student_3, status="ABSENT"
        )

        token = self._get_token_for(self.principal_user, "PRINCIPAL")

        # Defaulters list includes both departments
        res_def = self.client.get(
            "/api/v1/attendance/records/defaulters/",
            HTTP_AUTHORIZATION=f"Bearer {token}"
        )
        assert res_def.status_code == status.HTTP_200_OK
        ids = [d["student_id"] for d in res_def.data]
        assert str(self.student_1.id) in ids
        assert str(self.student_3.id) in ids

        # Campus summary endpoint
        res_sum = self.client.get(
            "/api/v1/attendance/records/campus-summary/",
            HTTP_AUTHORIZATION=f"Bearer {token}"
        )
        assert res_sum.status_code == status.HTTP_200_OK
        assert res_sum.data["college_name"] == "Apex Institute of Technology"
        assert "departments" in res_sum.data
        dept_names = [d["department_name"] for d in res_sum.data["departments"]]
        assert "Computer Science & Engineering" in dept_names

    def test_principal_summary_forbidden_to_non_principal(self):
        """Rule: Campus summary endpoint is forbidden to Faculty, HOD, and Student."""
        for user, role in [
            (self.faculty_priya, "FACULTY"),
            (self.hod_cs_user, "HOD"),
            (self.student_user_1, "STUDENT"),
            (self.parent_user, "PARENT"),
        ]:
            token = self._get_token_for(user, role)
            res = self.client.get(
                "/api/v1/attendance/records/campus-summary/",
                HTTP_AUTHORIZATION=f"Bearer {token}"
            )
            assert res.status_code == status.HTTP_403_FORBIDDEN

    # -------------------------------------------------------------------------
    # 3. In-App AttendanceAlerts & Read Actions
    # -------------------------------------------------------------------------

    def test_alert_generation_and_student_read_action(self):
        """
        - When Student 1 falls below 75%, an AttendanceAlert is created.
        - Student queries /api/v1/attendance/alerts/ and sees their alert.
        - Student marks the alert as read via POST /api/v1/attendance/alerts/{id}/mark-read/.
        """
        today = timezone.now().date()

        sess = AttendanceSession.objects.create(
            college=self.college,
            faculty=self.faculty_profile_priya,
            subject=self.subj_cs_theory,
            semester=self.sem_cs,
            session_type="REGULAR",
            date=today - timedelta(days=1),
            start_time=time(9, 0),
            end_time=time(10, 0),
        )
        StudentAttendance.objects.create(
            college=self.college, session=sess, student=self.student_1, status="ABSENT"
        )

        token_s = self._get_token_for(self.student_user_1, "STUDENT")

        # Student checks self attendance view -> triggers alert generation
        res_self = self.client.get(
            "/api/v1/student/attendance/",
            HTTP_AUTHORIZATION=f"Bearer {token_s}"
        )
        assert res_self.status_code == status.HTTP_200_OK
        assert res_self.data["is_defaulter"] is True
        assert res_self.data["overall_attendance_percentage"] == 0.0

        # Query alerts
        res_alerts = self.client.get(
            "/api/v1/attendance/alerts/",
            HTTP_AUTHORIZATION=f"Bearer {token_s}"
        )
        assert res_alerts.status_code == status.HTTP_200_OK
        # Handle paginated or unpaginated response
        alerts_list = res_alerts.data["results"] if "results" in res_alerts.data else res_alerts.data
        assert len(alerts_list) >= 1
        alert = alerts_list[0]
        assert alert["is_read"] is False
        assert "Below 75%" in alert["title"]

        # Mark read
        res_read = self.client.post(
            f"/api/v1/attendance/alerts/{alert['id']}/mark-read/",
            HTTP_AUTHORIZATION=f"Bearer {token_s}"
        )
        assert res_read.status_code == status.HTTP_200_OK
        assert res_read.data["success"] is True

        # Verify alert is now marked read
        alert_obj = AttendanceAlert.objects.get(id=alert["id"])
        assert alert_obj.is_read is True

    def test_parent_ward_view_and_unlinked_ward_404(self):
        """
        - Parent queries /api/v1/parent/wards/{ward_id}/attendance/ and sees ward's attendance.
        - Parent querying unlinked student returns 404, NEVER 403 or 200.
        """
        today = timezone.now().date()

        sess = AttendanceSession.objects.create(
            college=self.college,
            faculty=self.faculty_profile_priya,
            subject=self.subj_cs_theory,
            semester=self.sem_cs,
            session_type="REGULAR",
            date=today - timedelta(days=1),
            start_time=time(9, 0),
            end_time=time(10, 0),
        )
        StudentAttendance.objects.create(
            college=self.college, session=sess, student=self.student_1, status="ABSENT"
        )

        token_p = self._get_token_for(self.parent_user, "PARENT")

        # Linked verified ward
        res_ward = self.client.get(
            f"/api/v1/parent/wards/{self.student_1.id}/attendance/",
            HTTP_AUTHORIZATION=f"Bearer {token_p}"
        )
        assert res_ward.status_code == status.HTTP_200_OK
        assert res_ward.data["is_defaulter"] is True
        assert res_ward.data["overall_attendance_pct"] == 0.0

        # Unlinked student returns 404
        res_unlinked = self.client.get(
            f"/api/v1/parent/wards/{self.student_3.id}/attendance/",
            HTTP_AUTHORIZATION=f"Bearer {token_p}"
        )
        assert res_unlinked.status_code == status.HTTP_404_NOT_FOUND
