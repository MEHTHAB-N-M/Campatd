"""
CampyTeq 75% Attendance Risk Radar Engine
=========================================

Mathematical Specification & Ground Rules:
------------------------------------------
1. Running Attendance Percentage:
       P = (attended_hours / conducted_hours) * 100

2. 75% Risk Radar Condition:
       At Risk := P < ATTENDANCE_RISK_THRESHOLD (75.0%)
       Edge case: P == 75.0% is NOT at risk. Only strictly below 75.0% (e.g. 74.99%) is flagged.

3. Classes Needed to Recover:
       Let c = conducted_hours, a = attended_hours, T = target threshold (75).
       If a student attends x consecutive upcoming 1-hour sessions:
           (a + x) / (c + x) >= T / 100
           100*(a + x) >= T*(c + x)
           (100 - T)*x >= T*c - 100*a
           x >= (T*c - 100*a) / (100 - T)
       For T = 75:
           x >= (75*c - 100*a) / 25
           x >= 3*c - 4*a
       Therefore:
           classes_needed = max(0, math.ceil((T * c - 100.0 * a) / (100.0 - T)))

4. Combining Lecture and Lab Hours:
       Lecture sessions (REGULAR, EXTRA, TUTORIAL): 1.0 hour (or duration).
       Lab practical sessions (LAB): 2.0 hours (or duration).
       Weight is computed per session: total conducted hours = sum of session weights,
       total attended hours = sum of attended session weights.

5. Edge Cases:
       - conducted_hours == 0: Clean state, returns 100.0%, is_at_risk=False, classes_needed=0.
       - Zero division: Handled safely, returns 100.0%.
       - Rounding: Standard round to 2 decimal places.
"""

import math
from datetime import datetime, date
from django.db.models import Q
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from attendance.models import AttendanceSession, StudentAttendance, AttendanceAlert
from academics.models import Subject, SubjectAssignment, ClassSection
from students.models import Student, ParentWardLink
from common.permissions import get_acting_role

# Configurable constants
ATTENDANCE_RISK_THRESHOLD = 75.0
CRITICAL_RISK_THRESHOLD = 65.0


def calculate_attendance_percentage(attended_hours: float, conducted_hours: float, round_digits: int = 2) -> float:
    """
    Computes running attendance percentage: (attended_hours / conducted_hours) * 100.
    Edge case: if conducted_hours == 0, returns 100.0% (no classes conducted yet).
    """
    if conducted_hours <= 0:
        return 100.0
    pct = (attended_hours / conducted_hours) * 100.0
    return round(pct, round_digits)


def is_at_risk(percentage: float, threshold: float = ATTENDANCE_RISK_THRESHOLD) -> bool:
    """
    Returns True if attendance is strictly below the threshold.
    Exactly 75.0% is NOT at risk (75.0 < 75.0 is False).
    74.99% IS at risk.
    """
    return percentage < threshold


def calculate_classes_needed_to_recover(attended_hours: float, conducted_hours: float, threshold: float = ATTENDANCE_RISK_THRESHOLD) -> int:
    """
    Calculates consecutive upcoming classes the student must attend to reach the threshold:
    Formula: ceil((T * conducted - 100 * attended) / (100 - T))
    Returns 0 if student is not at risk or already at/above threshold.
    """
    if conducted_hours <= 0:
        return 0
    pct = (attended_hours / conducted_hours) * 100.0
    if pct >= threshold:
        return 0

    numerator = (threshold * conducted_hours) - (100.0 * attended_hours)
    denominator = 100.0 - threshold
    if denominator <= 0:
        return 0

    needed = math.ceil(numerator / denominator)
    return max(0, needed)


def get_session_duration_hours(session: AttendanceSession) -> float:
    """
    Computes duration/weight of a session:
    - Lab sessions: 2.0 hours (unless explicitly timed).
    - Regular lectures: 1.0 hour (unless explicitly timed).
    """
    if session.start_time and session.end_time:
        ref_date = date.today()
        t1 = datetime.combine(ref_date, session.start_time)
        t2 = datetime.combine(ref_date, session.end_time)
        diff_hours = (t2 - t1).total_seconds() / 3600.0
        if diff_hours > 0:
            return round(diff_hours, 2)
    return 2.0 if session.session_type == AttendanceSession.SessionType.LAB else 1.0


def calculate_student_subject_attendance(student: Student, subject: Subject) -> dict:
    """
    Computes a student's attendance metrics for a single subject,
    properly weighting lecture and lab hours.
    """
    sessions = AttendanceSession.objects.filter(
        college=student.college,
        subject=subject,
    )
    if student.current_semester:
        sessions = sessions.filter(semester=student.current_semester)
    elif student.batch:
        sessions = sessions.filter(semester__batch=student.batch)

    conducted_sessions = list(sessions)
    total_conducted_count = len(conducted_sessions)
    total_conducted_hours = sum(get_session_duration_hours(s) for s in conducted_sessions)

    attended_records = StudentAttendance.objects.filter(
        session__in=conducted_sessions,
        student=student,
        status="PRESENT"
    ).select_related("session")

    total_attended_count = attended_records.count()
    total_attended_hours = sum(get_session_duration_hours(r.session) for r in attended_records)

    percentage = calculate_attendance_percentage(total_attended_hours, total_conducted_hours)
    at_risk = is_at_risk(percentage)
    needed = calculate_classes_needed_to_recover(total_attended_hours, total_conducted_hours)

    return {
        "subject_id": str(subject.id),
        "subject_code": subject.code,
        "subject_name": subject.name,
        "credits": subject.credits,
        "conducted_sessions": total_conducted_count,
        "attended_sessions": total_attended_count,
        "conducted_hours": total_conducted_hours,
        "attended_hours": total_attended_hours,
        "percentage": percentage,
        "is_low_attendance": at_risk,
        "is_at_risk": at_risk,
        "classes_needed_to_recover": needed,
    }


def calculate_student_overall_attendance(student: Student, generate_alerts: bool = True) -> dict:
    """
    Computes overall attendance summary across all subjects for a student.
    Combines lecture and lab hours across all subjects.
    Optionally creates in-app AttendanceAlert if below 75%.
    """
    subjects_qs = Subject.objects.filter(
        college=student.college,
        department=student.department,
        course=student.course,
    )
    if student.current_semester:
        subjects_qs = subjects_qs.filter(semester_number=student.current_semester.semester_number)

    subjects = list(subjects_qs)
    subject_summaries = []
    total_conducted_all_hours = 0.0
    total_attended_all_hours = 0.0
    total_conducted_sessions = 0
    total_attended_sessions = 0

    for subj in subjects:
        sub_summary = calculate_student_subject_attendance(student, subj)
        subject_summaries.append(sub_summary)
        total_conducted_all_hours += sub_summary["conducted_hours"]
        total_attended_all_hours += sub_summary["attended_hours"]
        total_conducted_sessions += sub_summary["conducted_sessions"]
        total_attended_sessions += sub_summary["attended_sessions"]

    overall_percentage = calculate_attendance_percentage(total_attended_all_hours, total_conducted_all_hours)
    overall_at_risk = is_at_risk(overall_percentage)
    overall_needed = calculate_classes_needed_to_recover(total_attended_all_hours, total_conducted_all_hours)

    # In-app alert generation when below 75%
    if generate_alerts and overall_at_risk and total_conducted_all_hours > 0:
        alert_type = (
            AttendanceAlert.AlertType.CRITICAL_SHORTAGE
            if overall_percentage < CRITICAL_RISK_THRESHOLD
            else AttendanceAlert.AlertType.SHORTAGE_WARNING
        )
        title = f"Attendance Warning: {overall_percentage}% (Below 75%)"
        message = (
            f"Your current overall attendance is {overall_percentage}%, which is below the mandatory 75% threshold. "
            f"You need to attend {overall_needed} consecutive classes to recover eligibility."
        )
        # Update or create alert to avoid duplicate unread alerts
        AttendanceAlert.objects.update_or_create(
            college=student.college,
            student=student,
            subject=None,
            is_read=False,
            defaults={
                "title": title,
                "message": message,
                "attendance_percentage": overall_percentage,
                "conducted_hours": total_conducted_all_hours,
                "attended_hours": total_attended_all_hours,
                "classes_needed_to_recover": overall_needed,
            }
        )

    return {
        "student_id": str(student.id),
        "student_name": student.user.get_full_name(),
        "roll_number": student.roll_number,
        "overall_conducted_sessions": total_conducted_sessions,
        "overall_attended_sessions": total_attended_sessions,
        "overall_conducted_hours": total_conducted_all_hours,
        "overall_attended_hours": total_attended_all_hours,
        "conducted_hours": total_conducted_all_hours,
        "attended_hours": total_attended_all_hours,
        "overall_conducted": total_conducted_sessions,  # Backward compatibility
        "overall_attended": total_attended_sessions,    # Backward compatibility
        "overall_percentage": overall_percentage,
        "is_defaulter": overall_at_risk,
        "is_at_risk": overall_at_risk,
        "classes_needed_to_recover": overall_needed,
        "subjects": subject_summaries,
        "subject_wise": subject_summaries,
    }


def get_scoped_risk_radar(caller_user, acting_role: str = None, class_section_id: str = None) -> list:
    """
    Returns the 75% Risk Radar list strictly scoped according to caller's active role:
    - SUPER_ADMIN: Refused (raises PermissionDenied: Super Admin has NO student attendance data).
    - PRINCIPAL: Campus-wide risk list across all departments.
    - HOD: Own department risk list only.
    - FACULTY: Only students in classes/subjects actively assigned to them.
    - STUDENT: Refused (students only query self summary).
    - PARENT: Refused (parents only query linked ward).
    """
    role = acting_role or getattr(caller_user, "active_role", None) or caller_user.role

    if role == "SUPER_ADMIN":
        raise PermissionDenied("Super Administrators do not have access to routine student attendance data.")

    if role in ["STUDENT", "PARENT"]:
        raise PermissionDenied("Students and Parents do not have access to institutional risk radar lists.")

    students_qs = Student.objects.filter(
        college=caller_user.college,
        status="ACTIVE"
    ).select_related("user", "department", "course", "batch", "current_semester")

    if role == "FACULTY":
        faculty_profile = getattr(caller_user, "faculty_profile", None)
        if not faculty_profile:
            return []
        # Get class sections actively assigned to this faculty
        assigned_section_ids = SubjectAssignment.objects.filter(
            faculty=faculty_profile,
            is_active=True
        ).filter(
            Q(end_date__isnull=True) | Q(end_date__gte=timezone.now().date())
        ).values_list("class_section_id", flat=True)

        assigned_batch_ids = ClassSection.objects.filter(
            id__in=assigned_section_ids
        ).values_list("batch_id", flat=True)

        students_qs = students_qs.filter(batch_id__in=assigned_batch_ids)

    elif role == "HOD":
        faculty_profile = getattr(caller_user, "faculty_profile", None)
        if not faculty_profile or not faculty_profile.department:
            return []
        students_qs = students_qs.filter(department=faculty_profile.department)

    elif role == "PRINCIPAL":
        # College-wide scope
        pass
    else:
        return []

    if class_section_id:
        cs = ClassSection.objects.filter(id=class_section_id, college=caller_user.college).first()
        if cs and cs.batch_id:
            students_qs = students_qs.filter(batch_id=cs.batch_id)

    risk_list = []
    for s in students_qs:
        summary = calculate_student_overall_attendance(s, generate_alerts=False)
        if summary["is_at_risk"]:
            risk_list.append({
                "student_id": summary["student_id"],
                "student_name": summary["student_name"],
                "roll_number": summary["roll_number"],
                "department_name": s.department.name if s.department else "N/A",
                "semester_name": s.current_semester.name if s.current_semester else "N/A",
                "attendance_percentage": summary["overall_percentage"],
                "conducted_sessions": summary["overall_conducted_sessions"],
                "attended_sessions": summary["overall_attended_sessions"],
                "missed_sessions": summary["overall_conducted_sessions"] - summary["overall_attended_sessions"],
                "conducted_hours": summary["overall_conducted_hours"],
                "attended_hours": summary["overall_attended_hours"],
                "classes_needed_to_recover": summary["classes_needed_to_recover"],
                "subjects": summary["subjects"],
            })

    return risk_list


def get_principal_campus_attendance_summary(principal_user) -> dict:
    """
    Principal institutional attendance overview:
    - Total students enrolled.
    - College-wide average attendance %.
    - Total students at risk (< 75%).
    - Department-wise breakdown with drill-down metrics.
    """
    college = principal_user.college
    from departments.models import Department
    departments = Department.objects.filter(college=college, status="ACTIVE")

    all_students = list(Student.objects.filter(college=college, status="ACTIVE").select_related("department"))
    dept_map = {d.id: [] for d in departments}

    for s in all_students:
        if s.department_id in dept_map:
            dept_map[s.department_id].append(s)

    dept_summaries = []
    total_college_students = len(all_students)
    college_pct_sum = 0.0
    college_at_risk_count = 0

    for d in departments:
        dept_students = dept_map.get(d.id, [])
        d_count = len(dept_students)
        d_at_risk = 0
        d_pct_sum = 0.0

        for st in dept_students:
            summary = calculate_student_overall_attendance(st, generate_alerts=False)
            d_pct_sum += summary["overall_percentage"]
            if summary["is_at_risk"]:
                d_at_risk += 1

        d_avg = round(d_pct_sum / d_count, 2) if d_count > 0 else 100.0
        college_pct_sum += d_pct_sum
        college_at_risk_count += d_at_risk

        dept_summaries.append({
            "department_id": str(d.id),
            "department_name": d.name,
            "department_code": d.code,
            "total_students": d_count,
            "at_risk_count": d_at_risk,
            "average_attendance_percentage": d_avg,
        })

    college_avg = round(college_pct_sum / total_college_students, 2) if total_college_students > 0 else 100.0

    return {
        "college_name": college.name,
        "college_code": college.code,
        "total_students": total_college_students,
        "overall_attendance_percentage": college_avg,
        "total_at_risk_count": college_at_risk_count,
        "departments": dept_summaries,
    }
