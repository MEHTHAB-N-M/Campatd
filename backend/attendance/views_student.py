from rest_framework import views, permissions, status
from rest_framework.response import Response

from common.permissions import IsTenantMember, get_acting_role
from academics.models import Subject
from students.models import Student
from attendance.models import AttendanceSession, StudentAttendance
from attendance.risk_engine import calculate_student_overall_attendance

class StudentAttendanceSelfView(views.APIView):
    """
    GET /api/v1/student/attendance/
    Student self-only attendance view:
    - Overall attendance percentage (computed via Risk Engine)
    - Subject-wise attendance percentage with 75% risk flag
    - Classes needed to recover to reach >= 75%
    - Daily/period records (Present, Absent, Late, Excused)
    - Never shows peer data, rankings, or class averages with names.
    """
    permission_classes = [permissions.IsAuthenticated, IsTenantMember]

    def get(self, request):
        user = request.user
        acting_role = get_acting_role(request)

        student = getattr(user, 'student_profile', None)
        if not student:
            # Fallback lookup by user
            student = Student.objects.filter(user=user).first()

        if not student:
            return Response({'detail': 'Student profile not associated with this account.'}, status=status.HTTP_404_NOT_FOUND)

        # 1. Calculate overall and subject-wise metrics via canonical Risk Engine
        # Also triggers in-app alert generation if student crossed below 75%
        risk_data = calculate_student_overall_attendance(student, generate_alerts=True)
        overall_pct = risk_data['overall_percentage']
        is_defaulter = risk_data['is_defaulter']
        recovery_classes = risk_data['classes_needed_to_recover']
        subject_breakdown = risk_data['subject_wise']

        # 2. Daily / period logs
        records = StudentAttendance.objects.filter(
            student=student
        ).select_related('session__subject', 'session__semester').order_by('-session__date', '-session__start_time')

        daily_records = []
        for r in records[:50]:  # Recent 50 records
            daily_records.append({
                'id': str(r.id),
                'date': r.session.date.isoformat(),
                'subject_code': r.session.subject.code,
                'subject_name': r.session.subject.name,
                'time_slot': f"{r.session.start_time.strftime('%H:%M')} - {r.session.end_time.strftime('%H:%M')}",
                'status': r.status,
                'remarks': r.remarks or ''
            })

        return Response({
            'student_id': str(student.id),
            'student_number': student.student_number,
            'roll_number': student.roll_number,
            'overall_attendance_percentage': overall_pct,
            'is_defaulter': is_defaulter,
            'classes_needed_to_recover': recovery_classes,
            'conducted_hours': risk_data['conducted_hours'],
            'attended_hours': risk_data['attended_hours'],
            'subject_wise': subject_breakdown,
            'daily_records': daily_records,
        })
