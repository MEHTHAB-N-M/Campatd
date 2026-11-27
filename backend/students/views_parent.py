from django.shortcuts import get_object_or_404
from rest_framework import views, permissions, status
from rest_framework.response import Response

from common.permissions import IsTenantMember, get_acting_role
from students.models import Student, ParentWardLink
from attendance.models import AttendanceSession, StudentAttendance
from academics.models import Subject, TimetableEntry

def resolve_verified_ward(parent_user, student_id):
    """
    Resolves ward student strictly from verified and active ParentWardLink.
    Returns 404 (not 403) for any ID that is not linked or unverified.
    """
    link = ParentWardLink.objects.filter(
        parent=parent_user,
        student_id=student_id,
        is_verified=True,
        is_active=True,
        college=parent_user.college
    ).select_related('student__user', 'student__department', 'student__course', 'student__batch').first()

    if not link:
        # Fallback check by roll number or student number if passed
        link = ParentWardLink.objects.filter(
            parent=parent_user,
            student__student_number=student_id,
            is_verified=True,
            is_active=True,
            college=parent_user.college
        ).select_related('student__user', 'student__department', 'student__course', 'student__batch').first()

    if not link:
        return None
    return link.student


class ParentWardsListView(views.APIView):
    """
    GET /api/v1/parent/wards/
    Returns list of verified wards for the authenticated parent (for frontend ward selector).
    """
    permission_classes = [permissions.IsAuthenticated, IsTenantMember]

    def get(self, request):
        user = request.user
        links = ParentWardLink.objects.filter(
            parent=user,
            is_verified=True,
            is_active=True,
            college=user.college
        ).select_related('student__user', 'student__course', 'student__batch')

        results = []
        for l in links:
            s_dict = {
                'id': str(l.student.id),
                'student_id': str(l.student.id),
                'student_number': l.student.student_number,
                'roll_number': l.student.roll_number,
                'name': l.student.user.get_full_name(),
                'relation': l.relation,
                'course': l.student.course.code if l.student.course else '',
                'batch': l.student.batch.name if l.student.batch else '',
            }
            results.append({
                **s_dict,
                'student': s_dict
            })
        return Response(results)


class ParentWardAttendanceView(views.APIView):
    """
    GET /api/v1/parent/wards/{student_id}/attendance/
    Returns ward's attendance percentage, subject-wise attendance, and daily records
    computed dynamically via the canonical Risk Engine.
    Returns 404 for unlinked student IDs.
    """
    permission_classes = [permissions.IsAuthenticated, IsTenantMember]

    def get(self, request, student_id):
        ward = resolve_verified_ward(request.user, student_id)
        if not ward:
            return Response({'detail': 'Linked student ward not found.'}, status=status.HTTP_404_NOT_FOUND)

        from attendance.risk_engine import calculate_student_overall_attendance
        risk_data = calculate_student_overall_attendance(ward, generate_alerts=False)

        records = StudentAttendance.objects.filter(
            student=ward
        ).select_related('session__subject', 'session__semester').order_by('-session__date', '-session__start_time')

        daily = []
        for r in records[:30]:
            daily.append({
                'id': str(r.id),
                'date': r.session.date.isoformat(),
                'subject': r.session.subject.code,
                'time': f"{r.session.start_time.strftime('%H:%M')} - {r.session.end_time.strftime('%H:%M')}",
                'status': r.status
            })

        return Response({
            'student_id': str(ward.id),
            'ward_name': ward.user.get_full_name(),
            'roll_number': ward.roll_number,
            'overall_attendance_pct': risk_data['overall_percentage'],
            'is_defaulter': risk_data['is_defaulter'],
            'classes_needed_to_recover': risk_data['classes_needed_to_recover'],
            'conducted_hours': risk_data['conducted_hours'],
            'attended_hours': risk_data['attended_hours'],
            'subject_wise': risk_data['subject_wise'],
            'daily_records': daily
        })


class ParentWardTimetableView(views.APIView):
    """
    GET /api/v1/parent/wards/{student_id}/timetable/
    Returns ward's weekly class timetable schedule.
    """
    permission_classes = [permissions.IsAuthenticated, IsTenantMember]

    def get(self, request, student_id):
        ward = resolve_verified_ward(request.user, student_id)
        if not ward:
            return Response({'detail': 'Linked student ward not found.'}, status=status.HTTP_404_NOT_FOUND)

        tt_qs = TimetableEntry.objects.filter(
            batch=ward.batch,
            college=request.user.college
        ).select_related('subject', 'faculty__user').order_by('day_of_week', 'start_time')

        items = []
        for entry in tt_qs:
            items.append({
                'id': str(entry.id),
                'day_of_week': entry.day_of_week,
                'day_name': entry.get_day_of_week_display(),
                'subject_code': entry.subject.code,
                'subject_name': entry.subject.name,
                'faculty_name': entry.faculty.user.get_full_name() if entry.faculty else '',
                'start_time': entry.start_time.strftime('%H:%M'),
                'end_time': entry.end_time.strftime('%H:%M'),
                'room': entry.room
            })

        return Response({'ward_name': ward.user.get_full_name(), 'timetable': items})


class ParentWardRemarksView(views.APIView):
    """
    GET /api/v1/parent/wards/{student_id}/remarks/
    Returns faculty instructional remarks (never counseling notes or risk radar).
    """
    permission_classes = [permissions.IsAuthenticated, IsTenantMember]

    def get(self, request, student_id):
        ward = resolve_verified_ward(request.user, student_id)
        if not ward:
            return Response({'detail': 'Linked student ward not found.'}, status=status.HTTP_404_NOT_FOUND)

        # Faculty remarks from attendance feedbacks
        remarks = StudentAttendance.objects.filter(
            student=ward,
            remarks__isnull=False
        ).exclude(remarks='').select_related('session__subject')

        items = []
        for r in remarks:
            items.append({
                'date': r.session.date.isoformat(),
                'subject': r.session.subject.code,
                'remark': r.remarks
            })

        return Response({'ward_name': ward.user.get_full_name(), 'remarks': items})

