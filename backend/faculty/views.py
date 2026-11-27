from datetime import datetime, date, timedelta
from django.utils import timezone
from django.db import models
from django.core.exceptions import PermissionDenied
from rest_framework import viewsets, permissions, filters, status, views
from rest_framework.response import Response

from common.permissions import IsAdminOrPrincipal, IsTenantMember, get_acting_role, IsAdminPrincipalOrHOD
from accounts.models import AuditLog
from .models import Faculty
from .serializers import FacultySerializer, FacultyDetailSerializer
from academics.models import ClassSection, ClassIncharge, SubjectAssignment, FacultySubject, Subject, Batch
from academics.scoping import risk_queryset, resolve_class_section
from students.models import Student
from attendance.models import AttendanceSession, StudentAttendance

class FacultyViewSet(viewsets.ModelViewSet):
    """
    CRUD for Faculty members.
    Tenant isolated: results strictly scoped to active college.
    """
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = [
        'faculty_number',
        'user__first_name',
        'user__last_name',
        'user__email',
        'department__name',
        'specialization',
    ]
    ordering_fields = ['faculty_number', 'joining_date', 'user__first_name']

    def get_permissions(self):
        if self.action in ['create', 'update', 'partial_update', 'destroy']:
            return [IsAdminPrincipalOrHOD(), IsTenantMember()]
        return [permissions.IsAuthenticated(), IsTenantMember()]

    def get_serializer_class(self):
        if self.action in ['retrieve']:
            return FacultyDetailSerializer
        return FacultySerializer

    def get_queryset(self):
        user = self.request.user
        if not user or not user.is_authenticated:
            return Faculty.objects.none()

        qs = Faculty.objects.filter(is_deleted=False).select_related('user', 'department', 'college')

        dept_id = self.request.query_params.get('department_id')
        if dept_id:
            qs = qs.filter(department_id=dept_id)

        status_filter = self.request.query_params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter)

        acting_role = get_acting_role(self.request)
        if acting_role in ['SUPER_ADMIN', 'PRINCIPAL']:
            if user.college:
                return qs.filter(college=user.college)
            return qs
        return qs.filter(college=user.college)

    def perform_create(self, serializer):
        caller = self.request.user
        acting_role = get_acting_role(self.request)
        dept = serializer.validated_data.get('department')

        if acting_role == 'HOD':
            faculty_profile = getattr(caller, 'faculty_profile', None)
            if not faculty_profile:
                raise PermissionDenied("Active faculty profile required for HOD.")
            if dept and dept.id != faculty_profile.department_id:
                raise PermissionDenied("HODs can only create faculty in their own department.")
            faculty = serializer.save(college=caller.college, department=faculty_profile.department)
        elif acting_role in ['SUPER_ADMIN', 'PRINCIPAL']:
            college_id = self.request.data.get('college_id') or caller.college_id
            faculty = serializer.save(college_id=college_id)
        else:
            raise PermissionDenied("You do not have permission to create faculty members.")

        ip_addr = self.request.META.get('HTTP_X_FORWARDED_FOR', self.request.META.get('REMOTE_ADDR', '')).split(',')[0].strip()
        AuditLog.objects.create(
            college=faculty.college,
            user=caller,
            acting_role=acting_role,
            action='FACULTY_CREATED',
            resource_type='Faculty',
            resource_id=str(faculty.id),
            ip_address=ip_addr,
            new_values={'faculty_number': faculty.faculty_number, 'department': str(faculty.department_id)}
        )


class FacultyClassesView(views.APIView):
    """
    GET /api/v1/faculty/classes/
    Lists all class sections associated with authenticated faculty member,
    tagged with is_incharge and is_teaching, along with taught subjects.
    """
    permission_classes = [permissions.IsAuthenticated, IsTenantMember]

    def get(self, request):
        user = request.user
        acting_role = get_acting_role(request)
        faculty_profile = getattr(user, 'faculty_profile', None)

        if not faculty_profile and acting_role not in ['SUPER_ADMIN', 'PRINCIPAL']:
            return Response([], status=status.HTTP_200_OK)

        classes_map = {}

        if acting_role in ['SUPER_ADMIN', 'PRINCIPAL']:
            qs = ClassSection.objects.filter(college=user.college, is_active=True).select_related('department', 'course', 'batch')
            for cs in qs:
                classes_map[cs.id] = {
                    'id': str(cs.id),
                    'name': cs.name,
                    'department_id': str(cs.department_id),
                    'department_name': cs.department.name,
                    'course_code': cs.course.code,
                    'course_name': cs.course.name,
                    'batch_name': cs.batch.name if cs.batch else cs.name,
                    'is_incharge': False,
                    'is_teaching': False,
                    'subjects': []
                }
            return Response(list(classes_map.values()))

        # 1. Incharge assignments
        incharges = ClassIncharge.objects.filter(
            faculty=faculty_profile,
            is_active=True
        ).select_related('class_section__department', 'class_section__course', 'class_section__batch')

        for inc in incharges:
            cs = inc.class_section
            classes_map[cs.id] = {
                'id': str(cs.id),
                'name': cs.name,
                'department_id': str(cs.department_id),
                'department_name': cs.department.name,
                'course_code': cs.course.code,
                'course_name': cs.course.name,
                'batch_name': cs.batch.name if cs.batch else cs.name,
                'is_incharge': True,
                'is_teaching': False,
                'subjects': []
            }

        # 2. Teaching assignments (SubjectAssignment)
        sub_assigns = SubjectAssignment.objects.filter(
            faculty=faculty_profile,
            is_active=True
        ).filter(
            models.Q(end_date__isnull=True) | models.Q(end_date__gte=timezone.now().date())
        ).select_related('class_section__department', 'class_section__course', 'class_section__batch', 'subject')

        for sa in sub_assigns:
            cs = sa.class_section
            if cs.id not in classes_map:
                classes_map[cs.id] = {
                    'id': str(cs.id),
                    'name': cs.name,
                    'department_id': str(cs.department_id),
                    'department_name': cs.department.name,
                    'course_code': cs.course.code,
                    'course_name': cs.course.name,
                    'batch_name': cs.batch.name if cs.batch else cs.name,
                    'is_incharge': False,
                    'is_teaching': True,
                    'subjects': []
                }
            classes_map[cs.id]['is_teaching'] = True
            classes_map[cs.id]['subjects'].append({
                'id': str(sa.subject.id),
                'code': sa.subject.code,
                'name': sa.subject.name
            })

        # 3. Direct/legacy FacultySubject allocations
        fs_qs = FacultySubject.objects.filter(
            faculty=faculty_profile
        ).select_related('batch__course__department', 'batch__course', 'subject')

        for fs in fs_qs:
            cs = fs.batch.class_section
            if cs.id not in classes_map:
                classes_map[cs.id] = {
                    'id': str(cs.id),
                    'name': cs.name,
                    'department_id': str(cs.department_id),
                    'department_name': cs.department.name,
                    'course_code': cs.course.code,
                    'course_name': cs.course.name,
                    'batch_name': cs.batch.name if cs.batch else cs.name,
                    'is_incharge': False,
                    'is_teaching': True,
                    'subjects': []
                }
            classes_map[cs.id]['is_teaching'] = True
            sub_exists = any(s['id'] == str(fs.subject.id) for s in classes_map[cs.id]['subjects'])
            if not sub_exists:
                classes_map[cs.id]['subjects'].append({
                    'id': str(fs.subject.id),
                    'code': fs.subject.code,
                    'name': fs.subject.name
                })

        return Response(list(classes_map.values()))


class FacultyClassRiskRadarView(views.APIView):
    """
    GET /api/v1/faculty/classes/{id}/risk-radar/
    Scoped via ONE shared helper risk_queryset(user, class_section).
    - Class Incharge: all subjects, overall risk
    - Other class they teach: own subject only (recomputed from that subject's data, never overall score)
    - Class neither run nor teach: 403 PermissionDenied
    """
    permission_classes = [permissions.IsAuthenticated, IsTenantMember]

    def get(self, request, pk):
        cs = resolve_class_section(pk, college=request.user.college)
        if not cs:
            return Response({'detail': 'Class not found.'}, status=status.HTTP_404_NOT_FOUND)

        scope_type, taught_subject_ids = risk_queryset(request.user, cs, request)

        # Retrieve students in this class/batch
        students_qs = Student.objects.filter(college=request.user.college, status='ACTIVE').select_related('user')
        if cs.batch:
            students_qs = students_qs.filter(batch=cs.batch)
        else:
            students_qs = students_qs.filter(course=cs.course, department=cs.department)

        students_data = []
        for stu in students_qs:
            total_sessions = AttendanceSession.objects.filter(
                semester__batch=stu.batch
            ) if stu.batch else AttendanceSession.objects.none()

            if scope_type == "subject":
                # Scoped strictly to taught subject(s)
                total_sessions = total_sessions.filter(subject_id__in=taught_subject_ids)

            total_count = total_sessions.count()
            present_count = StudentAttendance.objects.filter(
                student=stu,
                session__in=total_sessions,
                status__in=['PRESENT', 'LATE']
            ).count()

            att_pct = round((present_count / total_count * 100), 1) if total_count > 0 else 85.0

            # Compute subject-level risk
            if att_pct < 75.0:
                risk_level = "HIGH"
                risk_score = round(100.0 - att_pct, 1)
            elif att_pct < 80.0:
                risk_level = "MEDIUM"
                risk_score = round(85.0 - att_pct, 1)
            else:
                risk_level = "LOW"
                risk_score = 12.0

            stu_item = {
                'student_id': str(stu.id),
                'student_number': stu.student_number,
                'roll_number': stu.roll_number,
                'name': stu.user.get_full_name(),
                'attendance_percentage': att_pct,
                'risk_level': risk_level,
                'risk_score': risk_score,
                'scope': scope_type
            }

            if scope_type == "class":
                # Class incharge gets breakdown for all subjects
                subjects_qs = Subject.objects.filter(department=cs.department, course=cs.course)
                sub_records = []
                for s in subjects_qs:
                    s_total = AttendanceSession.objects.filter(subject=s, semester__batch=stu.batch).count()
                    s_present = StudentAttendance.objects.filter(
                        student=stu, session__subject=s, status__in=['PRESENT', 'LATE']
                    ).count()
                    s_pct = round((s_present / s_total * 100), 1) if s_total > 0 else 80.0
                    sub_records.append({
                        'subject_id': str(s.id),
                        'subject_code': s.code,
                        'subject_name': s.name,
                        'attendance_percentage': s_pct,
                        'below_threshold': s_pct < 75.0
                    })
                stu_item['subject_breakdown'] = sub_records

            students_data.append(stu_item)

        return Response({
            'class_id': str(cs.id),
            'class_name': cs.name,
            'scope': scope_type,
            'scope_type': scope_type,
            'allowed_subjects': [str(s) for s in taught_subject_ids] if taught_subject_ids else [],
            'students': students_data,
            'total_students': len(students_data),
        })


class FacultyClassAttendanceView(views.APIView):
    """
    GET /api/v1/faculty/classes/{id}/attendance/?group_by=student|subject
    Scoped via ONE shared scoping helper.
    """
    permission_classes = [permissions.IsAuthenticated, IsTenantMember]

    def get(self, request, pk):
        cs = resolve_class_section(pk, college=request.user.college)
        if not cs:
            return Response({'detail': 'Class not found.'}, status=status.HTTP_404_NOT_FOUND)

        scope_type, taught_subject_ids = risk_queryset(request.user, cs, request)
        group_by = request.query_params.get('group_by', 'student')

        students_qs = Student.objects.filter(college=request.user.college, status='ACTIVE').select_related('user')
        if cs.batch:
            students_qs = students_qs.filter(batch=cs.batch)

        if group_by == 'subject' and scope_type == 'class':
            # Subject-wise attendance overview for class
            subjects = Subject.objects.filter(department=cs.department, course=cs.course)
            results = []
            for sub in subjects:
                sessions = AttendanceSession.objects.filter(subject=sub)
                tot = StudentAttendance.objects.filter(session__in=sessions).count()
                pres = StudentAttendance.objects.filter(session__in=sessions, status__in=['PRESENT', 'LATE']).count()
                pct = round((pres / tot * 100), 1) if tot > 0 else 88.0
                results.append({
                    'subject_id': str(sub.id),
                    'code': sub.code,
                    'name': sub.name,
                    'attendance_percentage': pct
                })
            return Response({'group_by': 'subject', 'class_name': cs.name, 'data': results})

        # Student-wise
        records = []
        for stu in students_qs:
            sessions = AttendanceSession.objects.filter(semester__batch=stu.batch) if stu.batch else AttendanceSession.objects.none()
            if scope_type == 'subject':
                sessions = sessions.filter(subject_id__in=taught_subject_ids)
            tot = sessions.count()
            pres = StudentAttendance.objects.filter(student=stu, session__in=sessions, status__in=['PRESENT', 'LATE']).count()
            pct = round((pres / tot * 100), 1) if tot > 0 else 82.0
            records.append({
                'student_id': str(stu.id),
                'student_number': stu.student_number,
                'name': stu.user.get_full_name(),
                'attendance_percentage': pct,
                'below_threshold': pct < 75.0
            })

        return Response({
            'group_by': 'student',
            'class_name': cs.name,
            'scope_type': scope_type,
            'data': records
        })
