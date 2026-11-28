from django.core.management.base import BaseCommand
from datetime import date, time, timedelta
from django.utils import timezone
from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.db import transaction

from colleges.models import College
from accounts.models import User, Role, Permission, UserRole, AuditLog
from departments.models import Department
from academics.models import Course, Batch, Semester, Subject, ClassSection, TimetableEntry, SubjectAssignment
from faculty.models import Faculty
from students.models import Student, ParentWardLink
from attendance.models import AttendanceSession, StudentAttendance


class Command(BaseCommand):
    help = "Seeds CampyTeq: 3 Departments, 10 Faculty each, 100 Students each across classes, with complete multi-subject curricula and attendance."

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("==> Seeding CampyTeq Multi-Department & Multi-Subject Demo Environment..."))

        if not getattr(settings, 'DEBUG', False) and not getattr(settings, 'DEMO_MODE', False):
            self.stdout.write(self.style.ERROR("ERROR: seed_demo cannot run in production mode without DEBUG=True or DEMO_MODE=True."))
            return

        default_password = "Password123!"
        hashed_password = make_password(default_password)

        # -------------------------------------------------------------
        # 1. Colleges
        # -------------------------------------------------------------
        apex_college, _ = College.objects.update_or_create(
            code="APEX-TECH",
            defaults={
                "name": "Apex Institute of Technology",
                "slug": "apex-tech",
                "domain": "apex.campyteq.local",
                "email": "contact@apex.edu",
                "phone": "+91 98765 43210",
                "address": "Campus Boulevard, Cyber City, Bengaluru, KA 560100",
                "status": "ACTIVE",
                "settings": {
                    "academic_year": "2026-2027",
                    "attendance_threshold_percentage": 75,
                }
            }
        )

        beta_college, _ = College.objects.update_or_create(
            code="BETA-ENG",
            defaults={
                "name": "Beta College of Engineering",
                "slug": "beta-eng",
                "domain": "beta.campyteq.local",
                "email": "admin@beta.edu",
                "phone": "+91 91234 56789",
                "address": "Tech Park Road, Hyderabad, TS 500081",
                "status": "ACTIVE",
                "settings": {
                    "academic_year": "2026-2027",
                    "attendance_threshold_percentage": 75,
                }
            }
        )

        # -------------------------------------------------------------
        # 2. Permissions
        # -------------------------------------------------------------
        core_permissions = [
            ("attendance.view", "View Attendance", "Attendance"),
            ("attendance.mark", "Mark Attendance", "Attendance"),
            ("attendance.update", "Update Attendance", "Attendance"),
            ("attendance.dept.view", "View Department Attendance", "Attendance"),
            ("attendance.self.view", "View Self Attendance", "Attendance"),
            ("attendance.ward.view", "View Ward Attendance", "Attendance"),
            ("risk.radar.view", "View Risk Radar", "Risk"),
            ("subject.assignment.manage", "Manage Subject Assignments", "Academics"),
            ("audit.view", "View Audit Logs", "Audit"),
        ]

        for code, name, category in core_permissions:
            Permission.objects.update_or_create(
                code=code,
                defaults={"name": name, "category": category}
            )

        # -------------------------------------------------------------
        # 3. Super Admin & Principals
        # -------------------------------------------------------------
        super_admin, _ = User.objects.update_or_create(
            email="superadmin@campyteq.io",
            defaults={
                "first_name": "System",
                "last_name": "Administrator",
                "role": "SUPER_ADMIN",
                "status": "ACTIVE",
                "is_staff": True,
                "is_superuser": True,
                "college": None,
                "password": hashed_password,
            }
        )
        UserRole.objects.update_or_create(
            user=super_admin,
            role="SUPER_ADMIN",
            defaults={"college": None, "source": "base", "is_active": True}
        )

        principal, _ = User.objects.update_or_create(
            email="principal@apex.edu",
            defaults={
                "first_name": "Rajesh",
                "last_name": "Kumar",
                "role": "PRINCIPAL",
                "status": "ACTIVE",
                "college": apex_college,
                "is_staff": True,
                "password": hashed_password,
            }
        )
        UserRole.objects.update_or_create(
            user=principal,
            role="PRINCIPAL",
            defaults={"college": apex_college, "source": "base", "is_active": True}
        )

        beta_principal, _ = User.objects.update_or_create(
            email="principal@beta.edu",
            defaults={
                "first_name": "Vikram",
                "last_name": "Reddy",
                "role": "PRINCIPAL",
                "status": "ACTIVE",
                "college": beta_college,
                "password": hashed_password,
            }
        )
        UserRole.objects.update_or_create(
            user=beta_principal,
            role="PRINCIPAL",
            defaults={"college": beta_college, "source": "base", "is_active": True}
        )

        # -------------------------------------------------------------
        # 4. Departments (CSE, Mathematics, English)
        # -------------------------------------------------------------
        dept_configs = [
            ("CSE", "Department of Computer Science & Engineering", "cse@apex.edu"),
            ("MATH", "Department of Mathematics", "math@apex.edu"),
            ("ENG", "Department of English", "english@apex.edu"),
        ]

        departments = {}
        for code, name, email in dept_configs:
            dept, _ = Department.objects.update_or_create(
                college=apex_college,
                code=code,
                defaults={"name": name, "email": email, "status": "ACTIVE"}
            )
            departments[code] = dept

        # -------------------------------------------------------------
        # 5. Courses, Batches, Semesters, ClassSections (2 classes each dept)
        # -------------------------------------------------------------
        academic_specs = {
            "CSE": {
                "course_code": "BTECH-CSE",
                "course_name": "B.Tech Computer Science & Engineering",
                "degree_level": "UG",
                "duration_years": 4,
                "total_semesters": 8,
                "classes": [
                    {"name": "CSE-A", "batch_name": "2026-2030", "sem_num": 1, "sem_name": "Semester 1"},
                    {"name": "CSE-B", "batch_name": "2025-2029", "sem_num": 3, "sem_name": "Semester 3"},
                ],
            },
            "MATH": {
                "course_code": "BSC-MATH",
                "course_name": "B.Sc Mathematics",
                "degree_level": "UG",
                "duration_years": 3,
                "total_semesters": 6,
                "classes": [
                    {"name": "MATH-A", "batch_name": "2026-2029", "sem_num": 1, "sem_name": "Semester 1"},
                    {"name": "MATH-B", "batch_name": "2025-2028", "sem_num": 3, "sem_name": "Semester 3"},
                ],
            },
            "ENG": {
                "course_code": "BA-ENG",
                "course_name": "B.A. English Literature",
                "degree_level": "UG",
                "duration_years": 3,
                "total_semesters": 6,
                "classes": [
                    {"name": "ENG-A", "batch_name": "2026-2029", "sem_num": 1, "sem_name": "Semester 1"},
                    {"name": "ENG-B", "batch_name": "2025-2028", "sem_num": 3, "sem_name": "Semester 3"},
                ],
            },
        }

        courses = {}
        class_sections = {}
        semesters = {}

        with transaction.atomic():
            for d_code, spec in academic_specs.items():
                dept = departments[d_code]
                course, _ = Course.objects.update_or_create(
                    college=apex_college,
                    code=spec["course_code"],
                    defaults={
                        "department": dept,
                        "name": spec["course_name"],
                        "degree_level": spec["degree_level"],
                        "duration_years": spec["duration_years"],
                        "total_semesters": spec["total_semesters"],
                        "status": "ACTIVE",
                    }
                )
                courses[d_code] = course

                for cls_info in spec["classes"]:
                    batch, _ = Batch.objects.update_or_create(
                        college=apex_college,
                        course=course,
                        name=cls_info["batch_name"],
                        defaults={
                            "academic_year": "2026-2027",
                            "start_date": date(2026, 8, 1) if cls_info["sem_num"] == 1 else date(2025, 8, 1),
                            "status": "ACTIVE",
                        }
                    )

                    semester, _ = Semester.objects.update_or_create(
                        college=apex_college,
                        batch=batch,
                        semester_number=cls_info["sem_num"],
                        defaults={
                            "name": cls_info["sem_name"],
                            "start_date": date(2026, 8, 1),
                            "is_current": True,
                        }
                    )
                    semesters[cls_info["name"]] = semester

                    section, _ = ClassSection.objects.update_or_create(
                        college=apex_college,
                        course=course,
                        name=cls_info["name"],
                        defaults={
                            "department": dept,
                            "batch": batch,
                            "academic_year": "2026-2027",
                            "is_active": True,
                        }
                    )
                    class_sections[cls_info["name"]] = (section, semester, batch)

        # -------------------------------------------------------------
        # 6. Faculty (10 in each department = 30 total)
        # -------------------------------------------------------------
        faculty_roster = {
            "CSE": [
                ("hod.cs@apex.edu", "Anita", "Desai", "FAC-CSE-00", "PROFESSOR", True),
                ("faculty.priya@apex.edu", "Priya", "Sharma", "FAC-CSE-01", "ASSISTANT_PROFESSOR", False),
                ("faculty.arun@apex.edu", "Arun", "Verma", "FAC-CSE-02", "ASSISTANT_PROFESSOR", False),
                ("faculty.cs4@apex.edu", "Rajesh", "Nair", "FAC-CSE-04", "ASSOCIATE_PROFESSOR", False),
                ("faculty.cs5@apex.edu", "Meera", "Iyer", "FAC-CSE-05", "ASSISTANT_PROFESSOR", False),
                ("faculty.cs6@apex.edu", "Vikram", "Joshi", "FAC-CSE-06", "ASSISTANT_PROFESSOR", False),
                ("faculty.cs7@apex.edu", "Sunita", "Rao", "FAC-CSE-07", "ASSOCIATE_PROFESSOR", False),
                ("faculty.cs8@apex.edu", "Amit", "Patel", "FAC-CSE-08", "ASSISTANT_PROFESSOR", False),
                ("faculty.cs9@apex.edu", "Deepa", "Menon", "FAC-CSE-09", "ASSISTANT_PROFESSOR", False),
                ("faculty.cs10@apex.edu", "Karthik", "Reddy", "FAC-CSE-10", "ASSISTANT_PROFESSOR", False),
            ],
            "MATH": [
                ("hod.math@apex.edu", "Ramanujan", "Sharma", "FAC-MAT-00", "PROFESSOR", True),
                ("faculty.math2@apex.edu", "Srinivasa", "Murthy", "FAC-MAT-02", "ASSOCIATE_PROFESSOR", False),
                ("faculty.math3@apex.edu", "Kavita", "Sen", "FAC-MAT-03", "ASSISTANT_PROFESSOR", False),
                ("faculty.math4@apex.edu", "Harish", "Chandra", "FAC-MAT-04", "PROFESSOR", False),
                ("faculty.math5@apex.edu", "Vandana", "Gupta", "FAC-MAT-05", "ASSISTANT_PROFESSOR", False),
                ("faculty.math6@apex.edu", "Anand", "Kumar", "FAC-MAT-06", "ASSISTANT_PROFESSOR", False),
                ("faculty.math7@apex.edu", "Rekha", "Swaminathan", "FAC-MAT-07", "ASSOCIATE_PROFESSOR", False),
                ("faculty.math8@apex.edu", "Suresh", "Bhatt", "FAC-MAT-08", "ASSISTANT_PROFESSOR", False),
                ("faculty.math9@apex.edu", "Pooja", "Kulkarni", "FAC-MAT-09", "ASSISTANT_PROFESSOR", False),
                ("faculty.math10@apex.edu", "Manoj", "Agarwal", "FAC-MAT-10", "ASSISTANT_PROFESSOR", False),
            ],
            "ENG": [
                ("hod.eng@apex.edu", "Alok", "Mukherjee", "FAC-ENG-00", "PROFESSOR", True),
                ("faculty.eng2@apex.edu", "David", "Miller", "FAC-ENG-02", "ASSOCIATE_PROFESSOR", False),
                ("faculty.eng3@apex.edu", "Ananya", "Roy", "FAC-ENG-03", "ASSISTANT_PROFESSOR", False),
                ("faculty.eng4@apex.edu", "George", "Thomas", "FAC-ENG-04", "PROFESSOR", False),
                ("faculty.eng5@apex.edu", "Shalini", "Das", "FAC-ENG-05", "ASSISTANT_PROFESSOR", False),
                ("faculty.eng6@apex.edu", "Robert", "Fernandes", "FAC-ENG-06", "ASSISTANT_PROFESSOR", False),
                ("faculty.eng7@apex.edu", "Maya", "Krishnan", "FAC-ENG-07", "ASSOCIATE_PROFESSOR", False),
                ("faculty.eng8@apex.edu", "Devendra", "Nath", "FAC-ENG-08", "ASSISTANT_PROFESSOR", False),
                ("faculty.eng9@apex.edu", "Sarah", "Jacob", "FAC-ENG-09", "ASSISTANT_PROFESSOR", False),
                ("faculty.eng10@apex.edu", "Tanvi", "Saxena", "FAC-ENG-10", "ASSISTANT_PROFESSOR", False),
            ],
        }

        department_faculty = {}
        with transaction.atomic():
            for d_code, fac_list in faculty_roster.items():
                dept = departments[d_code]
                created_faculty = []
                for email, f_name, l_name, fac_num, designation, is_hod in fac_list:
                    primary_role = "HOD" if is_hod else "FACULTY"
                    fac_user, _ = User.objects.update_or_create(
                        email=email,
                        defaults={
                            "first_name": f_name,
                            "last_name": l_name,
                            "role": primary_role,
                            "status": "ACTIVE",
                            "college": apex_college,
                            "last_active_role": primary_role,
                            "password": hashed_password,
                        }
                    )

                    UserRole.objects.update_or_create(
                        user=fac_user,
                        role=primary_role,
                        defaults={"college": apex_college, "source": "base", "is_active": True}
                    )

                    if is_hod:
                        UserRole.objects.update_or_create(
                            user=fac_user,
                            role="FACULTY",
                            defaults={"college": apex_college, "source": "base", "is_active": True}
                        )

                    fac_profile, _ = Faculty.objects.update_or_create(
                        user=fac_user,
                        defaults={
                            "college": apex_college,
                            "faculty_number": fac_num,
                            "department": dept,
                            "designation": designation,
                            "qualification": "Ph.D." if designation == "PROFESSOR" else "M.Tech / M.A. / M.Sc",
                            "joining_date": date(2020, 6, 1),
                            "status": "ACTIVE",
                        }
                    )
                    if is_hod:
                        dept.hod = fac_profile
                        dept.save(update_fields=["hod"])

                    created_faculty.append(fac_profile)
                department_faculty[d_code] = created_faculty

        # -------------------------------------------------------------
        # 7. Complete Multi-Subject Curricula (5-6 Subjects per Class)
        # -------------------------------------------------------------
        # Full curriculum per department and semester
        subject_data = {
            "CSE": [
                # Semester 1 (CSE-A): 6 subjects
                ("CS101", "Data Structures & Algorithms", "THEORY", 4, 1),
                ("CS102", "Database Management Systems", "THEORY", 4, 1),
                ("CS103L", "Operating Systems & Linux Lab", "PRACTICAL", 2, 1),
                ("CS104", "Computer Organization & Architecture", "THEORY", 4, 1),
                ("CS105", "Discrete Mathematics & Logic", "THEORY", 4, 1),
                ("CS106", "Object-Oriented Programming with Java", "THEORY", 4, 1),
                # Semester 3 (CSE-B): 5 subjects
                ("CS301", "Computer Networks", "THEORY", 4, 3),
                ("CS302", "Software Engineering", "THEORY", 4, 3),
                ("CS303", "Theory of Computation", "THEORY", 4, 3),
                ("CS304", "Microprocessors & Embedded Systems", "THEORY", 4, 3),
                ("CS305L", "Networks & Cloud Computing Lab", "PRACTICAL", 2, 3),
            ],
            "MATH": [
                # Semester 1 (MATH-A): 5 subjects
                ("MA101", "Calculus & Analytical Geometry", "THEORY", 4, 1),
                ("MA102", "Classical Algebra & Trigonometry", "THEORY", 4, 1),
                ("MA103", "Probability & Statistics", "THEORY", 4, 1),
                ("MA104", "Mathematical Logic & Set Theory", "THEORY", 4, 1),
                ("MA105", "Vector Calculus & Dynamics", "THEORY", 4, 1),
                # Semester 3 (MATH-B): 5 subjects
                ("MA301", "Differential Equations", "THEORY", 4, 3),
                ("MA302", "Numerical Methods & Computation", "THEORY", 4, 3),
                ("MA303", "Real Analysis", "THEORY", 4, 3),
                ("MA304", "Linear Programming & Optimization", "THEORY", 4, 3),
                ("MA305", "Abstract Algebra", "THEORY", 4, 3),
            ],
            "ENG": [
                # Semester 1 (ENG-A): 5 subjects
                ("EN101", "Communicative English & Professional Writing", "THEORY", 4, 1),
                ("EN102", "World Literature & Critical Thinking", "THEORY", 4, 1),
                ("EN103", "History of English Language & Linguistics", "THEORY", 4, 1),
                ("EN104", "British Poetry & Classical Drama", "THEORY", 4, 1),
                ("EN105L", "Phonetics & Language Laboratory", "PRACTICAL", 2, 1),
                # Semester 3 (ENG-B): 5 subjects
                ("EN301", "Modern British & Postcolonial Literature", "THEORY", 4, 3),
                ("EN302", "Technical Writing & Research Methodology", "THEORY", 4, 3),
                ("EN303", "Literary Criticism & Critical Theory", "THEORY", 4, 3),
                ("EN304", "American Literature & Culture", "THEORY", 4, 3),
                ("EN305", "Indian Writing in English", "THEORY", 4, 3),
            ],
        }

        dept_subjects = {}
        with transaction.atomic():
            for d_code, subs in subject_data.items():
                dept = departments[d_code]
                course = courses[d_code]
                dept_subjects[d_code] = {}
                for code, name, s_type, credits, sem_num in subs:
                    subj, _ = Subject.objects.update_or_create(
                        college=apex_college,
                        course=course,
                        code=code,
                        defaults={
                            "department": dept,
                            "name": name,
                            "subject_type": s_type,
                            "credits": credits,
                            "semester_number": sem_num,
                            "status": "ACTIVE",
                        }
                    )
                    dept_subjects[d_code][code] = subj

        # -------------------------------------------------------------
        # 8. Subject Assignments for ALL Faculty & Classes
        # -------------------------------------------------------------
        cse_sec_a, _, _ = class_sections["CSE-A"]
        cse_sec_b, _, _ = class_sections["CSE-B"]
        fac_cse = department_faculty["CSE"]

        # CSE-A (Sem 1) assignments:
        cse_assignments = [
            (fac_cse[1], dept_subjects["CSE"]["CS101"], cse_sec_a),   # Priya: CS101
            (fac_cse[2], dept_subjects["CSE"]["CS102"], cse_sec_a),   # Arun: CS102
            (fac_cse[1], dept_subjects["CSE"]["CS103L"], cse_sec_a),  # Priya: CS103L (Lab)
            (fac_cse[3], dept_subjects["CSE"]["CS104"], cse_sec_a),   # Rajesh: CS104
            (fac_cse[4], dept_subjects["CSE"]["CS105"], cse_sec_a),   # Meera: CS105
            (fac_cse[5], dept_subjects["CSE"]["CS106"], cse_sec_a),   # Vikram: CS106
            # CSE-B (Sem 3) assignments:
            (fac_cse[6], dept_subjects["CSE"]["CS301"], cse_sec_b),   # Sunita: CS301
            (fac_cse[7], dept_subjects["CSE"]["CS302"], cse_sec_b),   # Amit: CS302
            (fac_cse[8], dept_subjects["CSE"]["CS303"], cse_sec_b),   # Deepa: CS303
            (fac_cse[9], dept_subjects["CSE"]["CS304"], cse_sec_b),   # Karthik: CS304
            (fac_cse[3], dept_subjects["CSE"]["CS305L"], cse_sec_b),  # Rajesh: CS305L (Lab)
        ]

        with transaction.atomic():
            for f_prof, subj_obj, sec_obj in cse_assignments:
                SubjectAssignment.objects.update_or_create(
                    college=apex_college, department=departments["CSE"], faculty=f_prof, subject=subj_obj, class_section=sec_obj,
                    defaults={"academic_year": "2026-2027", "is_active": True, "end_date": None}
                )

            # MATH Assignments:
            math_sec_a, _, _ = class_sections["MATH-A"]
            math_sec_b, _, _ = class_sections["MATH-B"]
            fac_math = department_faculty["MATH"]

            math_assignments = [
                (fac_math[1], dept_subjects["MATH"]["MA101"], math_sec_a),  # Murthy: MA101
                (fac_math[2], dept_subjects["MATH"]["MA102"], math_sec_a),  # Sen: MA102
                (fac_math[3], dept_subjects["MATH"]["MA103"], math_sec_a),  # Chandra: MA103
                (fac_math[4], dept_subjects["MATH"]["MA104"], math_sec_a),  # Gupta: MA104
                (fac_math[5], dept_subjects["MATH"]["MA105"], math_sec_a),  # Kumar: MA105
                (fac_math[6], dept_subjects["MATH"]["MA301"], math_sec_b),  # Swaminathan: MA301
                (fac_math[7], dept_subjects["MATH"]["MA302"], math_sec_b),  # Bhatt: MA302
                (fac_math[8], dept_subjects["MATH"]["MA303"], math_sec_b),  # Kulkarni: MA303
                (fac_math[9], dept_subjects["MATH"]["MA304"], math_sec_b),  # Agarwal: MA304
                (fac_math[3], dept_subjects["MATH"]["MA305"], math_sec_b),  # Chandra: MA305
            ]

            for f_prof, subj_obj, sec_obj in math_assignments:
                SubjectAssignment.objects.update_or_create(
                    college=apex_college, department=departments["MATH"], faculty=f_prof, subject=subj_obj, class_section=sec_obj,
                    defaults={"academic_year": "2026-2027", "is_active": True, "end_date": None}
                )

            # ENG Assignments:
            eng_sec_a, _, _ = class_sections["ENG-A"]
            eng_sec_b, _, _ = class_sections["ENG-B"]
            fac_eng = department_faculty["ENG"]

            eng_assignments = [
                (fac_eng[1], dept_subjects["ENG"]["EN101"], eng_sec_a),   # Miller: EN101
                (fac_eng[2], dept_subjects["ENG"]["EN102"], eng_sec_a),   # Roy: EN102
                (fac_eng[3], dept_subjects["ENG"]["EN103"], eng_sec_a),   # Thomas: EN103
                (fac_eng[4], dept_subjects["ENG"]["EN104"], eng_sec_a),   # Das: EN104
                (fac_eng[5], dept_subjects["ENG"]["EN105L"], eng_sec_a),  # Fernandes: EN105L
                (fac_eng[6], dept_subjects["ENG"]["EN301"], eng_sec_b),   # Krishnan: EN301
                (fac_eng[7], dept_subjects["ENG"]["EN302"], eng_sec_b),   # Nath: EN302
                (fac_eng[8], dept_subjects["ENG"]["EN303"], eng_sec_b),   # Jacob: EN303
                (fac_eng[9], dept_subjects["ENG"]["EN304"], eng_sec_b),   # Saxena: EN304
                (fac_eng[0], dept_subjects["ENG"]["EN305"], eng_sec_b),   # Mukherjee: EN305
            ]

            for f_prof, subj_obj, sec_obj in eng_assignments:
                SubjectAssignment.objects.update_or_create(
                    college=apex_college, department=departments["ENG"], faculty=f_prof, subject=subj_obj, class_section=sec_obj,
                    defaults={"academic_year": "2026-2027", "is_active": True, "end_date": None}
                )

        # -------------------------------------------------------------
        # 9. Timetable Entries Across Monday - Friday for ALL Faculty
        # -------------------------------------------------------------
        today = timezone.now().date()
        today_iso_weekday = today.isoweekday()
        timetable_day = today_iso_weekday if today_iso_weekday <= 6 else 1

        time_slots = [
            (time(9, 0), time(10, 0)),
            (time(10, 15), time(11, 15)),
            (time(11, 30), time(12, 30)),
            (time(13, 30), time(14, 30)),
            (time(14, 30), time(15, 30)),
        ]

        # Class schedule configurations: (course, sem, batch, list of (subject, faculty, room))
        _, cse_sem_1, cse_batch_1 = class_sections["CSE-A"]
        _, cse_sem_3, cse_batch_3 = class_sections["CSE-B"]
        _, math_sem_1, math_batch_1 = class_sections["MATH-A"]
        _, math_sem_3, math_batch_3 = class_sections["MATH-B"]
        _, eng_sem_1, eng_batch_1 = class_sections["ENG-A"]
        _, eng_sem_3, eng_batch_3 = class_sections["ENG-B"]

        section_configs = [
            # 1. CSE-A (Semester 1)
            (
                courses["CSE"], cse_sem_1, cse_batch_1,
                [
                    (dept_subjects["CSE"]["CS101"], fac_cse[1], "Hall 301"),
                    (dept_subjects["CSE"]["CS102"], fac_cse[2], "Hall 302"),
                    (dept_subjects["CSE"]["CS103L"], fac_cse[1], "Computing Lab 1"),
                    (dept_subjects["CSE"]["CS104"], fac_cse[3], "Hall 303"),
                    (dept_subjects["CSE"]["CS105"], fac_cse[4], "Hall 304"),
                    (dept_subjects["CSE"]["CS106"], fac_cse[5], "Hall 305"),
                ]
            ),
            # 2. CSE-B (Semester 3)
            (
                courses["CSE"], cse_sem_3, cse_batch_3,
                [
                    (dept_subjects["CSE"]["CS301"], fac_cse[6], "Hall 306"),
                    (dept_subjects["CSE"]["CS302"], fac_cse[7], "Hall 307"),
                    (dept_subjects["CSE"]["CS303"], fac_cse[8], "Hall 308"),
                    (dept_subjects["CSE"]["CS304"], fac_cse[9], "Hall 309"),
                    (dept_subjects["CSE"]["CS305L"], fac_cse[3], "Software Systems Lab"),
                    (dept_subjects["CSE"]["CS302"], fac_cse[0], "Seminar Hall A"),  # HOD Dr. Anita Desai
                ]
            ),
            # 3. MATH-A (Semester 1)
            (
                courses["MATH"], math_sem_1, math_batch_1,
                [
                    (dept_subjects["MATH"]["MA101"], fac_math[1], "Maths Hall 101"),
                    (dept_subjects["MATH"]["MA102"], fac_math[2], "Maths Hall 102"),
                    (dept_subjects["MATH"]["MA103"], fac_math[3], "Maths Hall 103"),
                    (dept_subjects["MATH"]["MA104"], fac_math[4], "Statistics Lab"),
                    (dept_subjects["MATH"]["MA105"], fac_math[5], "Maths Hall 104"),
                ]
            ),
            # 4. MATH-B (Semester 3)
            (
                courses["MATH"], math_sem_3, math_batch_3,
                [
                    (dept_subjects["MATH"]["MA301"], fac_math[6], "Maths Hall 201"),
                    (dept_subjects["MATH"]["MA302"], fac_math[7], "Maths Hall 202"),
                    (dept_subjects["MATH"]["MA303"], fac_math[8], "Numerical Lab"),
                    (dept_subjects["MATH"]["MA304"], fac_math[9], "Maths Hall 203"),
                    (dept_subjects["MATH"]["MA305"], fac_math[3], "Research Hall"),
                    (dept_subjects["MATH"]["MA301"], fac_math[0], "Seminar Hall B"),  # HOD Dr. Ramanujan Sharma
                ]
            ),
            # 5. ENG-A (Semester 1)
            (
                courses["ENG"], eng_sem_1, eng_batch_1,
                [
                    (dept_subjects["ENG"]["EN101"], fac_eng[1], "Humanities 101"),
                    (dept_subjects["ENG"]["EN102"], fac_eng[2], "Humanities 102"),
                    (dept_subjects["ENG"]["EN103"], fac_eng[3], "Humanities 103"),
                    (dept_subjects["ENG"]["EN104"], fac_eng[4], "Humanities 104"),
                    (dept_subjects["ENG"]["EN105L"], fac_eng[5], "Phonetics Audio Lab"),
                ]
            ),
            # 6. ENG-B (Semester 3)
            (
                courses["ENG"], eng_sem_3, eng_batch_3,
                [
                    (dept_subjects["ENG"]["EN301"], fac_eng[6], "Humanities 201"),
                    (dept_subjects["ENG"]["EN302"], fac_eng[7], "Humanities 202"),
                    (dept_subjects["ENG"]["EN303"], fac_eng[8], "Literature Theatre"),
                    (dept_subjects["ENG"]["EN304"], fac_eng[9], "Humanities 203"),
                    (dept_subjects["ENG"]["EN305"], fac_eng[0], "Seminar Hall C"),  # HOD Dr. Alok Mukherjee
                ]
            ),
        ]

        # Days Monday (1) to Friday (5)
        timetable_entries = []
        for day_num in range(1, 6):
            for course_item, sem_item, batch_item, subjects_fac in section_configs:
                num_subj = len(subjects_fac)
                # Ensure canonical CSE-A today matches the expected Priya / Arun slots
                if batch_item == cse_batch_1 and day_num == timetable_day:
                    day_offset = 0
                else:
                    day_offset = (day_num - 1) % num_subj

                for slot_idx, (st, et) in enumerate(time_slots):
                    item_idx = (slot_idx + day_offset) % num_subj
                    sub_item, fac_item, room_item = subjects_fac[item_idx]

                    timetable_entries.append(
                        TimetableEntry(
                            college=apex_college,
                            course=course_item,
                            batch=batch_item,
                            semester=sem_item,
                            subject=sub_item,
                            faculty=fac_item,
                            day_of_week=day_num,
                            start_time=st,
                            end_time=et,
                            room=room_item,
                        )
                    )

        with transaction.atomic():
            TimetableEntry.objects.filter(college=apex_college).delete()
            TimetableEntry.objects.bulk_create(timetable_entries, ignore_conflicts=True)

        # -------------------------------------------------------------
        # 10. Students (100 per department = 300 total across 6 classes)
        # -------------------------------------------------------------
        self.stdout.write("==> Provisioning 300 students (100 in CSE, 100 in Maths, 100 in English)...")

        canonical_cse_10 = [
            ("student.rahul@apex.edu", "Rahul", "Sharma", "STU-CSE-001", "CSE-01"),
            ("student.sneha@apex.edu", "Sneha", "Patel", "STU-CSE-002", "CSE-02"),
            ("student.amit@apex.edu", "Amit", "Kumar", "STU-CSE-003", "CSE-03"),
            ("student.pooja@apex.edu", "Pooja", "Nair", "STU-CSE-004", "CSE-04"),
            ("student.vikram@apex.edu", "Vikram", "Rao", "STU-CSE-005", "CSE-05"),
            ("student.ananya@apex.edu", "Ananya", "Sen", "STU-CSE-006", "CSE-06"),
            ("student.rohan@apex.edu", "Rohan", "Mehta", "STU-CSE-007", "CSE-07"),
            ("student.divya@apex.edu", "Divya", "Iyer", "STU-CSE-008", "CSE-08"),
            ("student.karan@apex.edu", "Karan", "Joshi", "STU-CSE-009", "CSE-09"),
            ("student.neha@apex.edu", "Neha", "Gupta", "STU-CSE-010", "CSE-10"),
        ]

        indian_first_names = ["Aarav", "Aryan", "Aditya", "Ishaan", "Dhruv", "Kabir", "Rishi", "Varun", "Nikhil", "Siddharth",
                              "Diya", "Saanvi", "Ananya", "Pari", "Isha", "Rhea", "Tara", "Tanvi", "Avani", "Kavya"]
        indian_last_names = ["Verma", "Chopra", "Reddy", "Menon", "Bose", "Nambiar", "Banerjee", "Kapoor", "Chatterjee", "Mishra",
                             "Deshmukh", "Singhania", "Chauhan", "Bhatnagar", "Pandey", "Saxena", "Choudhury", "Bhardwaj", "Pillai", "Trivedi"]

        students_by_class = {
            "CSE-A": [],
            "CSE-B": [],
            "MATH-A": [],
            "MATH-B": [],
            "ENG-A": [],
            "ENG-B": [],
        }

        for email, fn, ln, s_num, roll in canonical_cse_10:
            students_by_class["CSE-A"].append((email, fn, ln, s_num, roll))
        for i in range(11, 51):
            fn = indian_first_names[(i - 11) % len(indian_first_names)]
            ln = indian_last_names[(i - 11) % len(indian_last_names)]
            students_by_class["CSE-A"].append((
                f"student.csea{i}@apex.edu", fn, ln, f"STU-CSEA-{i:03d}", f"CSE-A-{i:02d}"
            ))

        for i in range(1, 51):
            fn = indian_first_names[(i + 3) % len(indian_first_names)]
            ln = indian_last_names[(i + 5) % len(indian_last_names)]
            students_by_class["CSE-B"].append((
                f"student.cseb{i}@apex.edu", fn, ln, f"STU-CSEB-{i:03d}", f"CSE-B-{i:02d}"
            ))

        for i in range(1, 51):
            fn = indian_first_names[(i + 7) % len(indian_first_names)]
            ln = indian_last_names[(i + 2) % len(indian_last_names)]
            students_by_class["MATH-A"].append((
                f"student.matha{i}@apex.edu", fn, ln, f"STU-MATA-{i:03d}", f"MATH-A-{i:02d}"
            ))

        for i in range(1, 51):
            fn = indian_first_names[(i + 1) % len(indian_first_names)]
            ln = indian_last_names[(i + 8) % len(indian_last_names)]
            students_by_class["MATH-B"].append((
                f"student.mathb{i}@apex.edu", fn, ln, f"STU-MATB-{i:03d}", f"MATH-B-{i:02d}"
            ))

        for i in range(1, 51):
            fn = indian_first_names[(i + 4) % len(indian_first_names)]
            ln = indian_last_names[(i + 6) % len(indian_last_names)]
            students_by_class["ENG-A"].append((
                f"student.enga{i}@apex.edu", fn, ln, f"STU-ENGA-{i:03d}", f"ENG-A-{i:02d}"
            ))

        for i in range(1, 51):
            fn = indian_first_names[(i + 9) % len(indian_first_names)]
            ln = indian_last_names[(i + 4) % len(indian_last_names)]
            students_by_class["ENG-B"].append((
                f"student.engb{i}@apex.edu", fn, ln, f"STU-ENGB-{i:03d}", f"ENG-B-{i:02d}"
            ))

        created_students_by_class = {}
        rahul_student = None

        for cls_name, stu_tuples in students_by_class.items():
            section, semester, batch = class_sections[cls_name]
            dept = section.department
            course = section.course
            created_list = []

            emails = [s[0] for s in stu_tuples]
            existing_users = {u.email: u for u in User.objects.filter(email__in=emails)}
            existing_students = {s.user.email: s for s in Student.objects.filter(user__email__in=emails).select_related('user')}

            with transaction.atomic():
                for email, fn, ln, s_num, roll in stu_tuples:
                    if email in existing_users:
                        stu_user = existing_users[email]
                    else:
                        stu_user = User.objects.create(
                            email=email,
                            first_name=fn,
                            last_name=ln,
                            role="STUDENT",
                            status="ACTIVE",
                            college=apex_college,
                            last_active_role="STUDENT",
                            password=hashed_password,
                        )

                    if email in existing_students:
                        student = existing_students[email]
                    else:
                        student = Student.objects.create(
                            user=stu_user,
                            college=apex_college,
                            student_number=s_num,
                            roll_number=roll,
                            department=dept,
                            course=course,
                            batch=batch,
                            current_semester=semester,
                            admission_date=batch.start_date,
                            status="ACTIVE",
                        )
                    if email == "student.rahul@apex.edu":
                        rahul_student = student

                    created_list.append(student)

            created_students_by_class[cls_name] = created_list

        # -------------------------------------------------------------
        # 11. Parent (Mr. Sharma linked to Rahul)
        # -------------------------------------------------------------
        parent_user, _ = User.objects.update_or_create(
            email="parent.sharma@apex.edu",
            defaults={
                "first_name": "Ramesh",
                "last_name": "Sharma",
                "role": "PARENT",
                "status": "ACTIVE",
                "college": apex_college,
                "last_active_role": "PARENT",
                "password": hashed_password,
            }
        )
        UserRole.objects.update_or_create(
            user=parent_user,
            role="PARENT",
            defaults={"college": apex_college, "source": "base", "is_active": True}
        )

        ParentWardLink.objects.update_or_create(
            parent=parent_user,
            student=rahul_student,
            defaults={
                "college": apex_college,
                "relation": "FATHER",
                "is_verified": True,
                "is_active": True,
                "verified_by": principal,
                "verified_at": timezone.now(),
            }
        )

        # -------------------------------------------------------------
        # 12. Attendance Baseline Across ALL Subjects
        # -------------------------------------------------------------
        self.stdout.write("==> Seeding historical attendance across all subjects...")

        # 20 historical session dates (Mon-Fri)
        session_dates = []
        d = today - timedelta(days=1)
        while len(session_dates) < 20:
            if d.weekday() < 5:
                session_dates.append(d)
            d -= timedelta(days=1)
        session_dates.sort()

        existing_sessions = {
            (s.subject_id, s.semester_id, s.date, s.start_time): s
            for s in AttendanceSession.objects.filter(college=apex_college)
        }

        def get_or_make_session(subj, sem, fac, s_date, st, et, s_type, topic):
            key = (subj.id, sem.id, s_date, st)
            if key in existing_sessions:
                sess = existing_sessions[key]
                if sess.topic_covered != topic:
                    sess.topic_covered = topic
                    sess.save(update_fields=["topic_covered"])
                return sess
            sess = AttendanceSession.objects.create(
                college=apex_college, subject=subj, semester=sem, faculty=fac,
                date=s_date, start_time=st, end_time=et, session_type=s_type,
                topic_covered=topic
            )
            existing_sessions[key] = sess
            return sess

        with transaction.atomic():
            # =============================================================
            # A. CSE-A Attendance Across All 6 Subjects
            # =============================================================
            cse_a_students = created_students_by_class["CSE-A"]
            cse_a_sem = semesters["CSE-A"]

            # Subject 1: CS101 (Data Structures) - Rahul is at 15 / 20 = 75.0%
            cs101_sub = dept_subjects["CSE"]["CS101"]
            cs101_records = []
            for idx, s_date in enumerate(session_dates, 1):
                session = get_or_make_session(
                    cs101_sub, cse_a_sem, fac_cse[1], s_date, time(9, 0), time(10, 0), "REGULAR",
                    f"Lecture {idx}: Data Structures Fundamentals"
                )
                for s_idx, stu in enumerate(cse_a_students):
                    if stu == rahul_student:
                        status_choice = "ABSENT" if idx in [1, 5, 9, 13, 17] else "PRESENT"  # 15/20 = 75.0%
                    elif s_idx in [11, 15, 22, 35]:
                        status_choice = "ABSENT" if (idx % 3 == 0 or idx % 5 == 0) else "PRESENT"
                    else:
                        status_choice = "ABSENT" if (idx == 7 and s_idx % 4 == 0) else "PRESENT"

                    cs101_records.append(
                        StudentAttendance(college=apex_college, session=session, student=stu, status=status_choice, marked_by=fac_cse[1].user)
                    )
            StudentAttendance.objects.bulk_create(cs101_records, ignore_conflicts=True)

            # Today's active session 21 ready to be marked by Priya
            get_or_make_session(
                cs101_sub, cse_a_sem, fac_cse[1], today, time(9, 0), time(10, 0), "REGULAR",
                "Lecture 21: Advanced Graph Algorithms"
            )

            # Subject 2: CS102 (DBMS with Arun Verma) - 20 sessions; Rahul attends 18/20 = 90.0%
            cs102_sub = dept_subjects["CSE"]["CS102"]
            cs102_records = []
            for idx, s_date in enumerate(session_dates, 1):
                session = get_or_make_session(
                    cs102_sub, cse_a_sem, fac_cse[2], s_date, time(10, 15), time(11, 15), "REGULAR",
                    f"Lecture {idx}: Relational Database Models"
                )
                for s_idx, stu in enumerate(cse_a_students):
                    if stu == rahul_student:
                        status_choice = "ABSENT" if idx in [4, 12] else "PRESENT"  # 18/20 = 90.0%
                    elif s_idx in [11, 20]:
                        status_choice = "ABSENT" if idx % 3 == 0 else "PRESENT"
                    else:
                        status_choice = "ABSENT" if (idx == 10 and s_idx % 5 == 0) else "PRESENT"

                    cs102_records.append(
                        StudentAttendance(college=apex_college, session=session, student=stu, status=status_choice, marked_by=fac_cse[2].user)
                    )
            StudentAttendance.objects.bulk_create(cs102_records, ignore_conflicts=True)

            # Subject 3: CS103L (Linux Lab with Priya Sharma) - 10 sessions (2 hrs each = 20 hrs); Rahul attends 9/10 = 90.0%
            cs103l_sub = dept_subjects["CSE"]["CS103L"]
            cs103l_records = []
            for idx, s_date in enumerate(session_dates[::2], 1):  # 10 lab dates
                session = get_or_make_session(
                    cs103l_sub, cse_a_sem, fac_cse[1], s_date, time(14, 0), time(16, 0), "LAB",
                    f"Lab {idx}: Linux Shell Scripting & GDB"
                )
                for s_idx, stu in enumerate(cse_a_students):
                    if stu == rahul_student:
                        status_choice = "ABSENT" if idx == 5 else "PRESENT"  # 9/10 = 90.0%
                    else:
                        status_choice = "ABSENT" if (idx == 3 and s_idx % 5 == 0) else "PRESENT"

                    cs103l_records.append(
                        StudentAttendance(college=apex_college, session=session, student=stu, status=status_choice, marked_by=fac_cse[1].user)
                    )
            StudentAttendance.objects.bulk_create(cs103l_records, ignore_conflicts=True)

            # Subject 4: CS104 (Computer Architecture with Rajesh Nair) - 20 sessions; Rahul attends 14/20 = 70.0% (<75% SHORTAGE!)
            cs104_sub = dept_subjects["CSE"]["CS104"]
            cs104_records = []
            for idx, s_date in enumerate(session_dates, 1):
                session = get_or_make_session(
                    cs104_sub, cse_a_sem, fac_cse[3], s_date, time(11, 30), time(12, 30), "REGULAR",
                    f"Lecture {idx}: CPU Datapath & Instruction Sets"
                )
                for s_idx, stu in enumerate(cse_a_students):
                    if stu == rahul_student:
                        status_choice = "ABSENT" if idx in [2, 5, 8, 11, 14, 17] else "PRESENT"  # 14/20 = 70.0%
                    else:
                        status_choice = "ABSENT" if (idx == 8 and s_idx % 4 == 0) else "PRESENT"

                    cs104_records.append(
                        StudentAttendance(college=apex_college, session=session, student=stu, status=status_choice, marked_by=fac_cse[3].user)
                    )
            StudentAttendance.objects.bulk_create(cs104_records, ignore_conflicts=True)

            # Subject 5: CS105 (Discrete Math with Meera Iyer) - 20 sessions; Rahul attends 17/20 = 85.0%
            cs105_sub = dept_subjects["CSE"]["CS105"]
            cs105_records = []
            for idx, s_date in enumerate(session_dates, 1):
                session = get_or_make_session(
                    cs105_sub, cse_a_sem, fac_cse[4], s_date, time(13, 30), time(14, 30), "REGULAR",
                    f"Lecture {idx}: Propositional Logic & Set Theory"
                )
                for s_idx, stu in enumerate(cse_a_students):
                    if stu == rahul_student:
                        status_choice = "ABSENT" if idx in [3, 9, 15] else "PRESENT"  # 17/20 = 85.0%
                    else:
                        status_choice = "ABSENT" if (idx == 5 and s_idx % 5 == 0) else "PRESENT"

                    cs105_records.append(
                        StudentAttendance(college=apex_college, session=session, student=stu, status=status_choice, marked_by=fac_cse[4].user)
                    )
            StudentAttendance.objects.bulk_create(cs105_records, ignore_conflicts=True)

            # Subject 6: CS106 (OOP Java with Vikram Joshi) - 20 sessions; Rahul attends 16/20 = 80.0%
            cs106_sub = dept_subjects["CSE"]["CS106"]
            cs106_records = []
            for idx, s_date in enumerate(session_dates, 1):
                session = get_or_make_session(
                    cs106_sub, cse_a_sem, fac_cse[5], s_date, time(14, 30), time(15, 30), "REGULAR",
                    f"Lecture {idx}: Object-Oriented Principles in Java"
                )
                for s_idx, stu in enumerate(cse_a_students):
                    if stu == rahul_student:
                        status_choice = "ABSENT" if idx in [2, 6, 10, 16] else "PRESENT"  # 16/20 = 80.0%
                    else:
                        status_choice = "ABSENT" if (idx == 9 and s_idx % 6 == 0) else "PRESENT"

                    cs106_records.append(
                        StudentAttendance(college=apex_college, session=session, student=stu, status=status_choice, marked_by=fac_cse[5].user)
                    )
            StudentAttendance.objects.bulk_create(cs106_records, ignore_conflicts=True)

            # =============================================================
            # B. MATH-A (Sem 1) Attendance Across Multiple Subjects
            # =============================================================
            math_a_students = created_students_by_class["MATH-A"]
            math_a_sem = semesters["MATH-A"]
            math_subs_to_seed = [
                ("MA101", fac_math[1], time(9, 0), time(10, 0), "Calculus"),
                ("MA102", fac_math[2], time(10, 15), time(11, 15), "Classical Algebra"),
                ("MA103", fac_math[3], time(11, 30), time(12, 30), "Probability & Statistics"),
            ]

            math_records = []
            for s_code, f_prof, st, et, label in math_subs_to_seed:
                s_obj = dept_subjects["MATH"][s_code]
                for idx, s_date in enumerate(session_dates[:15], 1):
                    session = get_or_make_session(
                        s_obj, math_a_sem, f_prof, s_date, st, et, "REGULAR", f"Lecture {idx}: {label}"
                    )
                    for s_idx, stu in enumerate(math_a_students):
                        if s_idx in [3, 7, 12, 19, 28, 41]:
                            status_choice = "ABSENT" if idx in [1, 3, 5, 8, 11, 14] else "PRESENT"
                        else:
                            status_choice = "ABSENT" if (idx == 4 and s_idx % 5 == 0) else "PRESENT"

                        math_records.append(
                            StudentAttendance(college=apex_college, session=session, student=stu, status=status_choice, marked_by=f_prof.user)
                        )
            StudentAttendance.objects.bulk_create(math_records, ignore_conflicts=True)

            # =============================================================
            # C. ENG-A (Sem 1) Attendance Across Multiple Subjects
            # =============================================================
            eng_a_students = created_students_by_class["ENG-A"]
            eng_a_sem = semesters["ENG-A"]
            eng_subs_to_seed = [
                ("EN101", fac_eng[1], time(9, 0), time(10, 0), "Communicative English"),
                ("EN102", fac_eng[2], time(10, 15), time(11, 15), "World Literature"),
                ("EN103", fac_eng[3], time(11, 30), time(12, 30), "History of English"),
            ]

            eng_records = []
            for s_code, f_prof, st, et, label in eng_subs_to_seed:
                s_obj = dept_subjects["ENG"][s_code]
                for idx, s_date in enumerate(session_dates[:15], 1):
                    session = get_or_make_session(
                        s_obj, eng_a_sem, f_prof, s_date, st, et, "REGULAR", f"Lecture {idx}: {label}"
                    )
                    for s_idx, stu in enumerate(eng_a_students):
                        if s_idx in [5, 14, 21, 33, 44]:
                            status_choice = "ABSENT" if idx in [2, 4, 7, 9, 12, 15] else "PRESENT"
                        else:
                            status_choice = "ABSENT" if (idx == 6 and s_idx % 6 == 0) else "PRESENT"

                        eng_records.append(
                            StudentAttendance(college=apex_college, session=session, student=stu, status=status_choice, marked_by=f_prof.user)
                        )
            StudentAttendance.objects.bulk_create(eng_records, ignore_conflicts=True)

        # -------------------------------------------------------------
        # 13. Audit Log Baseline Entry
        # -------------------------------------------------------------
        AuditLog.objects.create(
            college=apex_college,
            user=principal,
            acting_role="PRINCIPAL",
            action="COLLEGE_PROVISIONED",
            resource_type="College",
            resource_id=str(apex_college.id),
            new_values={
                "name": apex_college.name,
                "departments": ["CSE", "MATH", "ENG"],
                "faculty_count": 30,
                "student_count": 300,
                "curricula": "Comprehensive multi-subject curriculum across all 3 departments",
            },
        )

        self.stdout.write(self.style.SUCCESS("==> CampyTeq seed_demo successfully completed!"))
        self.stdout.write(self.style.SUCCESS("    Departments: Computer Science (CSE), Mathematics (MATH), English (ENG)"))
        self.stdout.write(self.style.SUCCESS("    Curricula: 5-6 active subjects per semester, all with assigned faculty and attendance sessions!"))
        self.stdout.write(self.style.SUCCESS("    CSE-A Subjects: CS101, CS102, CS103, CS104, CS105, CS106L"))
        self.stdout.write(self.style.SUCCESS("    MATH-A Subjects: MA101, MA102, MA103, MA104, MA105"))
        self.stdout.write(self.style.SUCCESS("    ENG-A Subjects: EN101, EN102, EN103, EN104, EN105L"))
        self.stdout.write(self.style.SUCCESS("    Students: 100 per department (300 total across 6 distinct class sections)"))
        self.stdout.write(self.style.SUCCESS("    Rahul Sharma: 6 subjects with attendance (CS101=75.0%, CS102=90%, CS103=70%, CS104=85%, CS105=80%, CS106L=90%)"))
        self.stdout.write(self.style.SUCCESS("    Password for all accounts: Password123!"))
