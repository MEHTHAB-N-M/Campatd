import pytest
from datetime import date, time, timedelta
from django.utils import timezone
from django.conf import settings
from rest_framework.test import APIClient

from colleges.models import College
from accounts.models import User
from departments.models import Department
from academics.models import Course, Batch, Semester, Subject, TimetableEntry, FacultySubject
from faculty.models import Faculty
from students.models import Student

@pytest.mark.django_db
class TestAcademicsWorkflow:
    def setup_method(self):
        self.client = APIClient()

        # College
        self.college = College.objects.create(name="Apex Tech", code="APEX-ACAD", slug="apex-acad", status="ACTIVE")

        # Users
        self.principal = User.objects.create_user(
            email="principal@apex.edu", password="Password123!", role="PRINCIPAL", college=self.college, first_name="Rajesh"
        )
        self.faculty_user = User.objects.create_user(
            email="faculty@apex.edu", password="Password123!", role="FACULTY", college=self.college, first_name="Priya"
        )
        self.student_user = User.objects.create_user(
            email="student@apex.edu", password="Password123!", role="STUDENT", college=self.college, first_name="Rahul"
        )

        # Hierarchy
        self.dept = Department.objects.create(college=self.college, name="Computer Science", code="CSE", status="ACTIVE")
        self.faculty = Faculty.objects.create(
            user=self.faculty_user, college=self.college, faculty_number="FAC-01", department=self.dept,
            designation="PROFESSOR", qualification="Ph.D.", joining_date=date(2020, 1, 1), status="ACTIVE"
        )
        self.course = Course.objects.create(
            college=self.college, department=self.dept, name="B.Tech CSE", code="BTECH-CSE", duration_years=4, total_semesters=8
        )
        self.batch = Batch.objects.create(
            college=self.college, course=self.course, name="2026-2030", academic_year="2026-2027", start_date=date(2026, 8, 1)
        )
        self.semester = Semester.objects.create(
            college=self.college, batch=self.batch, semester_number=1, name="Sem 1", is_current=True
        )
        self.student = Student.objects.create(
            user=self.student_user, college=self.college, student_number="STU-01", roll_number="CSE-01",
            department=self.dept, course=self.course, batch=self.batch, current_semester=self.semester,
            admission_date=date(2026, 8, 1), status="ACTIVE"
        )

        # Subject
        self.subject = Subject.objects.create(
            college=self.college, department=self.dept, course=self.course,
            name="Data Structures", code="CS101", credits=4, semester_number=1
        )
        FacultySubject.objects.create(
            college=self.college,
            faculty=self.faculty,
            subject=self.subject,
            batch=self.batch,
            academic_year="2026-2027"
        )

    def test_timetable_today_endpoint(self):
        """Student should retrieve today's class schedule for their batch."""
        today_dow = timezone.now().isoweekday()
        target_day = 1 if today_dow > 6 else today_dow

        TimetableEntry.objects.create(
            college=self.college, course=self.course, batch=self.batch, semester=self.semester,
            subject=self.subject, faculty=self.faculty, day_of_week=target_day,
            start_time=time(9, 0), end_time=time(10, 0), room="Hall 304"
        )

        self.client.force_authenticate(user=self.student_user)
        res = self.client.get('/api/v1/academics/timetable/today/')
        assert res.status_code == 200
        assert res.data['total'] >= 1
        assert res.data['classes'][0]['room'] == "Hall 304"
        assert res.data['classes'][0]['subject_code'] == "CS101"
