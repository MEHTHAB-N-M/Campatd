from django.core.exceptions import PermissionDenied
from django.db import models
from django.utils import timezone
from common.permissions import get_acting_role
from academics.models import ClassSection, ClassIncharge, SubjectAssignment, Batch
from faculty.models import Faculty

def resolve_class_section(class_or_id, college=None):
    """Resolves a ClassSection from a ClassSection instance, Batch instance, or ID/UUID."""
    if isinstance(class_or_id, ClassSection):
        return class_or_id
    if isinstance(class_or_id, Batch):
        return class_or_id.class_section

    # ID lookup
    cs = ClassSection.objects.filter(id=class_or_id).first()
    if cs:
        return cs
    batch = Batch.objects.filter(id=class_or_id).first()
    if batch:
        return batch.class_section
    return None


def risk_queryset(user, class_section, request=None):
    """
    ONE shared scoping helper for Risk Radar, attendance and marks.
    Enforces exact specification rules:
    - Own class (class incharge mode): returns ("class", None)
    - Other class they teach: returns ("subject", [subject_id, ...])
    - Class they neither run nor teach: raises PermissionDenied
    """
    if not user or not user.is_authenticated:
        raise PermissionDenied("Authentication required.")

    acting_role = get_acting_role(request) if request else getattr(user, 'acting_role', None) or user.get_default_active_role()

    # Super Admin has NO routine student data access
    if acting_role == 'SUPER_ADMIN':
        raise PermissionDenied("Super Administrators do not have access to routine student academic data.")

    # Principal has full institutional class scope
    if acting_role == 'PRINCIPAL':
        return ("class", None)

    cs = resolve_class_section(class_section, college=user.college)
    if not cs:
        raise PermissionDenied("Target class/section does not exist.")

    faculty_profile = getattr(user, 'faculty_profile', None)
    if not faculty_profile:
        raise PermissionDenied("User does not have an active faculty profile.")

    # 1. HOD scope check
    if acting_role == 'HOD':
        if faculty_profile and (faculty_profile.department_id == cs.department_id or (cs.department and cs.department.hod_id == faculty_profile.id)):
            return ("class", None)
        raise PermissionDenied("HODs can only access classes within their department.")

    # 2. Check if user is active CLASS_INCHARGE of this class section
    if acting_role == 'CLASS_INCHARGE':
        is_incharge = ClassIncharge.objects.filter(
            faculty=faculty_profile,
            class_section=cs,
            is_active=True
        ).exists()
        # Also check if linked via batch
        if not is_incharge and cs.batch:
            is_incharge = ClassIncharge.objects.filter(
                faculty=faculty_profile,
                class_section__batch=cs.batch,
                is_active=True
            ).exists()

        if is_incharge:
            return ("class", None)

    # 3. Check if user teaches subjects in this class section via active SubjectAssignment
    taught_subject_ids = list(SubjectAssignment.objects.filter(
        faculty=faculty_profile,
        class_section=cs,
        is_active=True
    ).filter(
        models.Q(end_date__isnull=True) | models.Q(end_date__gte=timezone.now().date())
    ).values_list('subject_id', flat=True))

    if taught_subject_ids:
        return ("subject", taught_subject_ids)

    # 4. If neither running nor teaching this class: denied!
    raise PermissionDenied("You neither run nor teach this class.")


def is_faculty_assigned(faculty, subject, class_section, check_date=None):
    """
    Single canonical helper: checks if a faculty member has an active,
    unexpired SubjectAssignment for a given subject and class section on check_date.
    Instant revocation: if is_active=False or end_date < check_date, returns False immediately.
    """
    if not faculty or not subject or not class_section:
        return False
    target_date = check_date or timezone.now().date()
    return SubjectAssignment.objects.filter(
        faculty=faculty,
        subject=subject,
        class_section=class_section,
        is_active=True
    ).filter(
        models.Q(end_date__isnull=True) | models.Q(end_date__gte=target_date)
    ).exists()
