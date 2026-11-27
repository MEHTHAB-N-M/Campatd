from datetime import datetime, date
from django.db.models import Count, Q, F
from django.utils import timezone
from django.core.exceptions import PermissionDenied
from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response

from common.permissions import IsTenantMember, get_acting_role
from accounts.models import AuditLog
from attendance.models import AttendanceSession, StudentAttendance, FacultyAttendance, AttendanceAlert
from attendance.serializers import (
    AttendanceSessionSerializer,
    AttendanceSessionDetailSerializer,
    StudentAttendanceSerializer,
    BulkMarkAttendanceSerializer,
    FacultyAttendanceSerializer,
    FacultyPunchSerializer,
    AttendanceAlertSerializer,
)
from attendance.risk_engine import (
    calculate_student_overall_attendance,
    get_scoped_risk_radar,
    get_principal_campus_attendance_summary,
)
from students.models import Student, ParentWardLink, MentorAssignment
from academics.models import Subject, SubjectAssignment, FacultySubject, ClassSection, ClassIncharge


def is_faculty_assigned_to_subject(faculty, subject):
    """Checks if a faculty is assigned to the subject via SubjectAssignment or FacultySubject."""
    today = timezone.now().date()
    has_sa = SubjectAssignment.objects.filter(
        faculty=faculty,
        subject=subject,
        is_active=True,
    ).filter(
        Q(end_date__isnull=True) | Q(end_date__gte=today)
    ).exists()
    if has_sa:
        return True

    has_fs = FacultySubject.objects.filter(
        faculty=faculty,
        subject=subject,
    ).exists()
    return has_fs


class AttendanceSessionViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated, IsTenantMember]
    filterset_fields = ["date", "subject", "semester", "faculty", "session_type"]
    search_fields = ["subject__name", "subject__code", "topic_covered"]

    def get_queryset(self):
        user = self.request.user
        if not user or not user.is_authenticated:
            return AttendanceSession.objects.none()

        acting_role = get_acting_role(self.request)
        if acting_role == "SUPER_ADMIN":
            return AttendanceSession.objects.none()

        qs = AttendanceSession.objects.filter(
            college=user.college
        ).select_related("subject", "semester", "faculty", "faculty__user")

        if acting_role == "STUDENT":
            if hasattr(user, "student_profile"):
                return qs.filter(semester=user.student_profile.current_semester)
            return AttendanceSession.objects.none()
        elif acting_role == "PARENT":
            ward_sem_ids = ParentWardLink.objects.filter(
                parent=user, is_verified=True, is_active=True, college=user.college
            ).values_list("student__current_semester_id", flat=True)
            return qs.filter(semester_id__in=ward_sem_ids)
        elif acting_role == "LAB_FACULTY":
            qs = qs.filter(session_type="LAB")
            if hasattr(user, "faculty_profile"):
                return qs.filter(faculty=user.faculty_profile)
            return AttendanceSession.objects.none()
        elif acting_role == "FACULTY":
            if hasattr(user, "faculty_profile"):
                return qs.filter(faculty=user.faculty_profile)
            return AttendanceSession.objects.none()
        elif acting_role == "CLASS_INCHARGE":
            faculty_profile = getattr(user, "faculty_profile", None)
            if faculty_profile:
                incharge_batch_ids = ClassIncharge.objects.filter(
                    faculty=faculty_profile, is_active=True
                ).values_list("class_section__batch_id", flat=True)
                return qs.filter(semester__batch_id__in=incharge_batch_ids)
            return AttendanceSession.objects.none()
        elif acting_role == "HOD":
            faculty_profile = getattr(user, "faculty_profile", None)
            if faculty_profile and faculty_profile.department:
                return qs.filter(subject__department=faculty_profile.department)

        return qs

    def get_serializer_class(self):
        if self.action in ["retrieve"]:
            return AttendanceSessionDetailSerializer
        return AttendanceSessionSerializer

    def perform_create(self, serializer):
        user = self.request.user
        acting_role = get_acting_role(self.request)
        subject = serializer.validated_data.get("subject")
        target_date = serializer.validated_data.get("date")
        tt_entry = serializer.validated_data.get("timetable_entry")
        class_section = serializer.validated_data.get("class_section")
        faculty = serializer.validated_data.get("faculty") or getattr(user, "faculty_profile", None)

        if acting_role in ["STUDENT", "PARENT"]:
            raise PermissionDenied("Students and Parents cannot create attendance sessions.")

        if acting_role == "SUPER_ADMIN":
            raise PermissionDenied("Super Administrators do not create attendance sessions.")

        if target_date and target_date > timezone.now().date():
            from rest_framework import serializers as drf_serializers
            raise drf_serializers.ValidationError({"date": "Cannot create attendance sessions for future dates."})

        # Validate timetable period if specified
        if tt_entry and target_date:
            if target_date.isoweekday() != tt_entry.day_of_week:
                from rest_framework import serializers as drf_serializers
                raise drf_serializers.ValidationError({"timetable_entry": f"Period does not occur on {target_date.strftime('%A')}."})
            if tt_entry.subject_id != subject.id:
                from rest_framework import serializers as drf_serializers
                raise drf_serializers.ValidationError({"timetable_entry": "Period subject does not match the session subject."})

        if acting_role in ["FACULTY", "LAB_FACULTY"]:
            if not faculty:
                raise PermissionDenied("User does not have an active faculty profile.")
            # Check active, unexpired SubjectAssignment
            has_sa = SubjectAssignment.objects.filter(
                faculty=faculty,
                subject=subject,
                is_active=True,
            ).filter(
                Q(end_date__isnull=True) | Q(end_date__gte=target_date or timezone.now().date())
            )
            if class_section:
                has_sa = has_sa.filter(class_section=class_section)
            elif tt_entry and tt_entry.batch:
                has_sa = has_sa.filter(Q(class_section__batch=tt_entry.batch) | Q(class_section__isnull=True))

            if not has_sa.exists():
                # Legacy FacultySubject fallback
                from academics.models import FacultySubject
                has_fs = FacultySubject.objects.filter(faculty=faculty, subject=subject).exists()
                if not has_fs:
                    raise PermissionDenied("Only faculty with an active, unexpired SubjectAssignment can create attendance sessions.")

            session_type = "LAB" if acting_role == "LAB_FACULTY" else serializer.validated_data.get("session_type", "REGULAR")
            serializer.save(college=user.college, faculty=faculty, session_type=session_type)
        elif acting_role == "HOD":
            faculty_profile = getattr(user, "faculty_profile", None)
            if not faculty_profile or subject.department_id != faculty_profile.department_id:
                raise PermissionDenied("HOD can only create attendance sessions for subjects in their department.")
            serializer.save(college=user.college, faculty=faculty or faculty_profile)
        elif acting_role == "PRINCIPAL":
            serializer.save(college=user.college, faculty=faculty or getattr(user, "faculty_profile", None))
        else:
            raise PermissionDenied("You do not have permission to create attendance sessions.")

    @action(detail=True, methods=["get"])
    def roster(self, request, pk=None):
        """Returns the enrolled student roster for this session's semester, along with current mark status if any."""
        session = self.get_object()
        students = Student.objects.filter(
            college=session.college,
            current_semester=session.semester,
            status="ACTIVE",
        ).select_related("user")

        # Map existing attendance
        existing_attendances = {
            att.student_id: att for att in session.student_attendances.all()
        }

        roster_data = []
        for s in students:
            att = existing_attendances.get(s.id)
            roster_data.append({
                "student_id": str(s.id),
                "student_name": s.user.get_full_name(),
                "roll_number": s.roll_number,
                "status": att.status if att else None,
                "remarks": att.remarks if att else "",
            })
        return Response(roster_data)

    @action(detail=True, methods=["post"])
    def mark_bulk(self, request, pk=None):
        """Allows assigned faculty (or active substitute) to mark/update attendance for all students in one request."""
        session = self.get_object()
        acting_role = get_acting_role(request)
        faculty_profile = getattr(request.user, "faculty_profile", None)

        if acting_role in ["STUDENT", "PARENT", "SUPER_ADMIN"]:
            raise PermissionDenied("You do not have permission to mark attendance.")

        if session.date > timezone.now().date():
            return Response(
                {"detail": "Cannot mark attendance for future dates."},
                status=status.HTTP_400_BAD_REQUEST
            )

        existing_records = {
            att.student_id: att for att in session.student_attendances.all()
        }

        # Corrections rule: If attendance already exists, ONLY the same faculty who conducted it (or Principal) can correct it
        if existing_records and acting_role != "PRINCIPAL":
            if session.faculty != faculty_profile:
                raise PermissionDenied("Corrections are allowed only for the same faculty who conducted this session.")

        # Authorization: assigned subject faculty (or active substitute), HOD in dept, or Principal
        if acting_role in ["FACULTY", "LAB_FACULTY"]:
            if not faculty_profile:
                raise PermissionDenied("Faculty profile required.")
            has_sa = SubjectAssignment.objects.filter(
                faculty=faculty_profile,
                subject=session.subject,
                is_active=True,
            ).filter(
                Q(end_date__isnull=True) | Q(end_date__gte=session.date)
            )
            if session.class_section:
                has_sa = has_sa.filter(class_section=session.class_section)
            if not has_sa.exists():
                from academics.models import FacultySubject
                has_fs = FacultySubject.objects.filter(faculty=faculty_profile, subject=session.subject).exists()
                if not has_fs:
                    raise PermissionDenied("Only the assigned subject faculty or active substitute can mark attendance.")
        elif acting_role == "HOD":
            if not faculty_profile or session.subject.department_id != faculty_profile.department_id:
                raise PermissionDenied("HOD can only mark attendance for subjects in their department.")
        elif acting_role == "PRINCIPAL":
            pass
        else:
            raise PermissionDenied("You do not have permission to mark attendance.")

        serializer = BulkMarkAttendanceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        attendances_data = serializer.validated_data["attendances"]
        records_to_create = []
        records_to_update = []

        ip_addr = request.META.get("HTTP_X_FORWARDED_FOR", request.META.get("REMOTE_ADDR", "")).split(",")[0].strip()

        for item in attendances_data:
            student_id = item["student_id"]
            new_status = item["status"]
            remarks = item.get("remarks", "")

            if student_id in existing_records:
                record = existing_records[student_id]
                if record.status != new_status:
                    # Write audit log for attendance correction
                    AuditLog.objects.create(
                        college=session.college,
                        user=request.user,
                        acting_role=acting_role,
                        action="ATTENDANCE_CORRECTION",
                        resource_type="StudentAttendance",
                        resource_id=str(record.id),
                        ip_address=ip_addr,
                        old_values={
                            "status": record.status,
                            "student_id": str(student_id),
                            "session_id": str(session.id),
                            "date": str(session.date),
                        },
                        new_values={
                            "status": new_status,
                            "student_id": str(student_id),
                            "session_id": str(session.id),
                            "date": str(session.date),
                            "remarks": remarks,
                        },
                    )
                record.status = new_status
                record.remarks = remarks
                record.marked_by = request.user
                records_to_update.append(record)
            else:
                records_to_create.append(
                    StudentAttendance(
                        college=session.college,
                        session=session,
                        student_id=student_id,
                        status=new_status,
                        remarks=remarks,
                        marked_by=request.user,
                    )
                )

        if records_to_create:
            StudentAttendance.objects.bulk_create(records_to_create)
        if records_to_update:
            StudentAttendance.objects.bulk_update(
                records_to_update, ["status", "remarks", "marked_by"]
            )

        return Response({
            "message": f"Successfully updated attendance for {len(attendances_data)} students.",
            "created": len(records_to_create),
            "updated": len(records_to_update),
        })


class StudentAttendanceViewSet(viewsets.ModelViewSet):
    serializer_class = StudentAttendanceSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMember]
    filterset_fields = ["session", "student", "status"]

    def perform_create(self, serializer):
        user = self.request.user
        acting_role = get_acting_role(self.request)
        if acting_role in ["STUDENT", "PARENT", "SUPER_ADMIN"]:
            raise PermissionDenied("You do not have permission to mark attendance records.")
        session = serializer.validated_data.get("session")
        if session.date > timezone.now().date():
            from rest_framework import serializers as drf_serializers
            raise drf_serializers.ValidationError({"date": "Cannot mark attendance for future dates."})
        faculty_profile = getattr(user, "faculty_profile", None)
        if acting_role in ["FACULTY", "LAB_FACULTY"]:
            if not faculty_profile or session.faculty != faculty_profile:
                raise PermissionDenied("Only the assigned session faculty can mark attendance for this session.")
        serializer.save(college=user.college, marked_by=user)

    def perform_update(self, serializer):
        user = self.request.user
        acting_role = get_acting_role(self.request)
        instance = self.get_object()
        session = instance.session

        if acting_role in ["STUDENT", "PARENT", "SUPER_ADMIN"]:
            raise PermissionDenied("You do not have permission to modify attendance records.")

        faculty_profile = getattr(user, "faculty_profile", None)
        if acting_role != "PRINCIPAL":
            if not faculty_profile or session.faculty != faculty_profile:
                raise PermissionDenied("Corrections are allowed only for the same faculty who conducted this session.")

        old_status = instance.status
        new_status = serializer.validated_data.get("status", old_status)
        new_remarks = serializer.validated_data.get("remarks", instance.remarks)

        record = serializer.save(marked_by=user)

        if old_status != new_status:
            ip_addr = self.request.META.get("HTTP_X_FORWARDED_FOR", self.request.META.get("REMOTE_ADDR", "")).split(",")[0].strip()
            AuditLog.objects.create(
                college=session.college,
                user=user,
                acting_role=acting_role,
                action="ATTENDANCE_CORRECTION",
                resource_type="StudentAttendance",
                resource_id=str(record.id),
                ip_address=ip_addr,
                old_values={
                    "status": old_status,
                    "student_id": str(record.student_id),
                    "roll_number": record.student.roll_number,
                    "date": str(session.date),
                    "session_id": str(session.id),
                },
                new_values={
                    "status": new_status,
                    "student_id": str(record.student_id),
                    "roll_number": record.student.roll_number,
                    "date": str(session.date),
                    "session_id": str(session.id),
                    "remarks": new_remarks,
                },
            )

    def get_queryset(self):
        user = self.request.user
        if not user or not user.is_authenticated:
            return StudentAttendance.objects.none()

        acting_role = get_acting_role(self.request)
        if acting_role == "SUPER_ADMIN":
            return StudentAttendance.objects.none()

        qs = StudentAttendance.objects.filter(
            college=user.college
        ).select_related(
            "session", "session__subject", "student", "student__user", "marked_by"
        )

        if acting_role == "STUDENT":
            if hasattr(user, "student_profile"):
                return qs.filter(student=user.student_profile)
            return StudentAttendance.objects.none()
        elif acting_role == "PARENT":
            ward_ids = ParentWardLink.objects.filter(
                parent=user, is_verified=True, is_active=True, college=user.college
            ).values_list("student_id", flat=True)
            return qs.filter(student_id__in=ward_ids)
        elif acting_role == "MENTOR":
            if hasattr(user, "faculty_profile"):
                assigned_student_ids = MentorAssignment.objects.filter(
                    mentor=user.faculty_profile, is_active=True
                ).values_list("student_id", flat=True)
                return qs.filter(student_id__in=assigned_student_ids)
            return StudentAttendance.objects.none()
        elif acting_role == "CLASS_INCHARGE":
            if hasattr(user, "faculty_profile"):
                incharge_batch_ids = ClassIncharge.objects.filter(
                    faculty=user.faculty_profile, is_active=True
                ).values_list("class_section__batch_id", flat=True)
                return qs.filter(student__batch_id__in=incharge_batch_ids)
            return StudentAttendance.objects.none()
        elif acting_role in ["FACULTY", "LAB_FACULTY"]:
            if hasattr(user, "faculty_profile"):
                return qs.filter(session__faculty=user.faculty_profile)
            return StudentAttendance.objects.none()
        elif acting_role == "HOD":
            if hasattr(user, "faculty_profile") and user.faculty_profile.department:
                return qs.filter(student__department=user.faculty_profile.department)

        return qs

    @action(detail=False, methods=["get"])
    def summary(self, request):
        """
        Returns subject-wise and overall attendance percentage for a student
        computed via the canonical 75% Risk Radar engine.
        Includes recovery classes needed if < 75%.
        """
        user = request.user
        acting_role = get_acting_role(request)
        student_id = request.query_params.get("student_id")

        if acting_role == "SUPER_ADMIN":
            raise PermissionDenied("Super Administrators do not have access to student attendance data.")

        if acting_role == "STUDENT":
            if hasattr(user, "student_profile"):
                student = user.student_profile
            else:
                return Response({"error": "Student profile not found"}, status=status.HTTP_404_NOT_FOUND)
        elif acting_role == "PARENT":
            if not student_id:
                return Response({"error": "student_id is required"}, status=status.HTTP_400_BAD_REQUEST)
            # Rule 8: Parent requesting unlinked student ID gets 404, never 403
            is_linked = ParentWardLink.objects.filter(
                parent=user, student_id=student_id, is_verified=True, is_active=True, college=user.college
            ).exists()
            if not is_linked:
                return Response({"error": "Ward not found or unverified"}, status=status.HTTP_404_NOT_FOUND)
            try:
                student = Student.objects.get(id=student_id, college=user.college)
            except Student.DoesNotExist:
                return Response({"error": "Student not found"}, status=status.HTTP_404_NOT_FOUND)
        elif student_id:
            try:
                student = Student.objects.get(id=student_id, college=user.college)
            except Student.DoesNotExist:
                return Response({"error": "Student not found"}, status=status.HTTP_404_NOT_FOUND)
        else:
            return Response({"error": "student_id is required for staff queries"}, status=status.HTTP_400_BAD_REQUEST)

        summary_data = calculate_student_overall_attendance(student, generate_alerts=True)
        return Response(summary_data)

    @action(detail=False, methods=["get"])
    def defaulters(self, request):
        """
        Returns the 75% Risk Radar list of students with overall attendance strictly below 75%,
        scoped strictly to the caller's active role.
        """
        user = request.user
        acting_role = get_acting_role(request)
        class_section_id = request.query_params.get("class_section_id")

        risk_list = get_scoped_risk_radar(user, acting_role=acting_role, class_section_id=class_section_id)
        return Response(risk_list)

    @action(detail=False, methods=["get"], url_path="campus-summary")
    def campus_summary(self, request):
        """Principal institutional attendance overview drill-down by department."""
        acting_role = get_acting_role(request)
        if acting_role not in ["PRINCIPAL", "SUPER_ADMIN"]:
            raise PermissionDenied("Only Principals can view institutional campus attendance summaries.")
        data = get_principal_campus_attendance_summary(request.user)
        return Response(data)


class AttendanceAlertViewSet(viewsets.ModelViewSet):
    """
    CRUD/Listing for in-app 75% Attendance Alerts.
    - Student: sees own alerts.
    - Parent: sees alerts for verified linked ward only.
    - Faculty: sees alerts for students in assigned classes.
    - HOD: sees alerts for department students.
    - Principal: sees all alerts in college.
    - Super Admin: no access.
    """
    serializer_class = AttendanceAlertSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMember]

    def get_queryset(self):
        user = self.request.user
        acting_role = get_acting_role(self.request)

        if acting_role == "SUPER_ADMIN":
            return AttendanceAlert.objects.none()

        qs = AttendanceAlert.objects.filter(college=user.college).select_related("student__user", "subject")

        if acting_role == "STUDENT":
            if hasattr(user, "student_profile"):
                return qs.filter(student=user.student_profile)
            return AttendanceAlert.objects.none()

        if acting_role == "PARENT":
            ward_ids = ParentWardLink.objects.filter(
                parent=user, is_verified=True, is_active=True, college=user.college
            ).values_list("student_id", flat=True)
            return qs.filter(student_id__in=ward_ids)

        if acting_role in ["FACULTY", "LAB_FACULTY"]:
            faculty_profile = getattr(user, "faculty_profile", None)
            if not faculty_profile:
                return AttendanceAlert.objects.none()
            assigned_sections = SubjectAssignment.objects.filter(
                faculty=faculty_profile, is_active=True
            ).values_list("class_section_id", flat=True)
            assigned_batches = ClassSection.objects.filter(
                id__in=assigned_sections
            ).values_list("batch_id", flat=True)
            return qs.filter(student__batch_id__in=assigned_batches)

        if acting_role == "HOD":
            faculty_profile = getattr(user, "faculty_profile", None)
            if faculty_profile and faculty_profile.department:
                return qs.filter(student__department=faculty_profile.department)
            return AttendanceAlert.objects.none()

        if acting_role == "PRINCIPAL":
            return qs

        return AttendanceAlert.objects.none()

    @action(detail=True, methods=["post"], url_path="mark-read")
    def mark_read(self, request, pk=None):
        alert = self.get_object()
        alert.is_read = True
        alert.save()
        return Response({"success": True, "message": "Alert marked as read."})



class FacultyAttendanceViewSet(viewsets.ModelViewSet):
    serializer_class = FacultyAttendanceSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMember]
    filterset_fields = ["date", "faculty", "status"]

    def get_queryset(self):
        user = self.request.user
        qs = FacultyAttendance.objects.filter(
            college=user.college
        ).select_related("faculty", "faculty__user", "faculty__department")

        acting_role = get_acting_role(self.request)
        if acting_role in ["FACULTY", "LAB_FACULTY"]:
            if hasattr(user, "faculty_profile"):
                return qs.filter(faculty=user.faculty_profile)
            return FacultyAttendance.objects.none()
        return qs

    @action(detail=False, methods=["get"])
    def today(self, request):
        """Returns the authenticated faculty member's punch status for today."""
        user = request.user
        if not hasattr(user, "faculty_profile"):
            return Response({"error": "Faculty profile required"}, status=status.HTTP_400_BAD_REQUEST)

        today_date = timezone.localdate() if hasattr(timezone, "localdate") else date.today()
        record = FacultyAttendance.objects.filter(
            faculty=user.faculty_profile, date=today_date
        ).first()

        if record:
            return Response(FacultyAttendanceSerializer(record).data)
        return Response({
            "is_punched_in": False,
            "is_punched_out": False,
            "date": str(today_date),
            "record": None,
        })

    @action(detail=False, methods=["post"])
    def check_in(self, request):
        """Records check-in punch for authenticated faculty."""
        user = request.user
        if not hasattr(user, "faculty_profile"):
            return Response({"error": "Faculty profile required"}, status=status.HTTP_400_BAD_REQUEST)

        serializer = FacultyPunchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        now = timezone.localtime() if hasattr(timezone, "localtime") else datetime.now()
        today_date = now.date()
        current_time = now.time()

        record, created = FacultyAttendance.objects.get_or_create(
            college=user.college,
            faculty=user.faculty_profile,
            date=today_date,
            defaults={
                "check_in": current_time,
                "punch_source": serializer.validated_data.get("punch_source", "WEB_PORTAL"),
                "remarks": serializer.validated_data.get("remarks", ""),
                "status": "PRESENT",
            },
        )

        if not created and not record.check_in:
            record.check_in = current_time
            record.punch_source = serializer.validated_data.get("punch_source", "WEB_PORTAL")
            record.save()

        return Response(FacultyAttendanceSerializer(record).data, status=status.HTTP_200_OK)

    @action(detail=False, methods=["post"])
    def check_out(self, request):
        """Records check-out punch and computes working duration."""
        user = request.user
        if not hasattr(user, "faculty_profile"):
            return Response({"error": "Faculty profile required"}, status=status.HTTP_400_BAD_REQUEST)

        now = timezone.localtime() if hasattr(timezone, "localtime") else datetime.now()
        today_date = now.date()
        current_time = now.time()

        record = FacultyAttendance.objects.filter(
            faculty=user.faculty_profile, date=today_date
        ).first()

        if not record:
            return Response(
                {"error": "Cannot check out without a valid check-in today"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        record.check_out = current_time
        record.save()  # Triggers calculate_working_minutes in model save()

        return Response(FacultyAttendanceSerializer(record).data, status=status.HTTP_200_OK)
