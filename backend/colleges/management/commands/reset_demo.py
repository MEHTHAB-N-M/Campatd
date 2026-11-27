from django.core.management.base import BaseCommand
from django.core.management import call_command
from colleges.models import College
from accounts.models import User, AuditLog, UserRole
from departments.models import Department
from academics.models import Course, Batch, Semester, Subject, ClassSection, TimetableEntry, SubjectAssignment, ClassIncharge, FacultySubject
from faculty.models import Faculty
from students.models import Student, ParentWardLink, Guardian, StudentGuardian, MentorAssignment, MenteeCounselingNote
from attendance.models import AttendanceSession, StudentAttendance

class Command(BaseCommand):
    help = "Resets CampyTeq demo environment and re-seeds it to pristine initial state."

    def handle(self, *args, **options):
        self.stdout.write(self.style.WARNING("==> Resetting CampyTeq Demo Environment..."))

        demo_codes = ["APEX-TECH", "BETA-ENG", "METRO-SCI"]
        colleges = College.objects.filter(code__in=demo_codes)

        from django.db import connection
        with connection.cursor() as cursor:
            for tbl in ['payroll_payslip', 'payroll_salarystructure']:
                try:
                    cursor.execute(f"DELETE FROM {tbl}")
                except Exception:
                    pass

        # 1. Clean out-of-scope legacy models first if present in the database
        legacy_apps = [
            ("exams.models", ["Result", "ExamSubject", "Exam"]),
            ("assignments.models", ["AssignmentSubmission", "Assignment"]),
            ("fees.models", ["PaymentReceipt", "Payment", "StudentInvoice", "FeeStructure", "FeeCategory"]),
            ("communication.models", ["Announcement", "Notification", "Document"]),
            ("leave.models", ["LeaveRequest"]),
            ("printshop.models", ["PrintOrder", "PrintPricing"]),
            ("library.models", ["LibraryBooking"]),
            ("facilities.models", ["FacilityBooking", "Facility"]),
            ("cameras.models", ["Camera", "CameraZone"]),
            ("tracking.models", ["TrackingAccessLog", "StudentLatestLocation", "DetectionEvent", "BiometricProfile", "FaceEnrollment"]),
            ("analytics.models", ["StudentAIAnalysis", "InstitutionalMetric"]),
        ]
        for mod_name, model_names in legacy_apps:
            try:
                import importlib
                mod = importlib.import_module(mod_name)
                for m_name in model_names:
                    if hasattr(mod, m_name):
                        m_cls = getattr(mod, m_name)
                        for col in colleges:
                            if hasattr(m_cls, 'college'):
                                m_cls.objects.filter(college=col).delete()
                            else:
                                m_cls.objects.all().delete()
            except Exception:
                pass

        for col in colleges:
            self.stdout.write(f"Cleaning demo data for college: {col.code}...")
            # Clean attendance first
            StudentAttendance.objects.filter(college=col).delete()
            from attendance.models import FacultyAttendance
            FacultyAttendance.objects.filter(college=col).delete()
            AttendanceSession.objects.filter(college=col).delete()

            # Clean mentoring and counseling
            MenteeCounselingNote.objects.filter(college=col).delete()
            MentorAssignment.objects.filter(college=col).delete()
            StudentGuardian.objects.filter(student__college=col).delete()
            Guardian.objects.filter(college=col).delete()

            # Clean academic links and timetable
            SubjectAssignment.objects.filter(college=col).delete()
            FacultySubject.objects.filter(college=col).delete()
            ClassIncharge.objects.filter(college=col).delete()
            TimetableEntry.objects.filter(college=col).delete()

            # Clean students and parent links
            ParentWardLink.objects.filter(college=col).delete()
            Student.objects.filter(college=col).update(mentor=None)
            Student.objects.filter(college=col).delete()

            # Clean sections, subjects, semesters, batches, courses
            ClassSection.objects.filter(college=col).delete()
            Subject.objects.filter(college=col).delete()
            Semester.objects.filter(college=col).delete()
            Batch.objects.filter(college=col).delete()
            Course.objects.filter(college=col).delete()

            # Clean faculty and departments
            Department.objects.filter(college=col).update(hod=None)
            Faculty.objects.filter(college=col).delete()
            Department.objects.filter(college=col).delete()


            # Clean audit logs (using direct raw SQL execution for demo reset)
            from django.db import connection
            with connection.cursor() as cursor:
                cursor.execute('DELETE FROM "accounts_auditlog" WHERE "college_id" = %s', [str(col.id)])

            # Clean college users and roles
            UserRole.objects.filter(college=col).delete()
            User.objects.filter(college=col).delete()

        # Clean super admin
        UserRole.objects.filter(user__email="superadmin@campyteq.io").delete()
        User.objects.filter(email="superadmin@campyteq.io").delete()

        self.stdout.write(self.style.NOTICE("==> Re-seeding demo baseline..."))
        call_command('seed_demo')
        self.stdout.write(self.style.SUCCESS("==> Demo environment successfully reset to baseline!"))
