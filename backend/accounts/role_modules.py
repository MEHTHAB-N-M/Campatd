"""
Role-adaptive and backend-driven navigation and module registry.
In accordance with CampyTeq Master Specification (Section 6 & 11).
Returns permitted modules, paths, icons, and actions strictly for the active acting_role.
"""
from django.conf import settings

# Core in-scope 6-role module registry (Attendance + 75% Risk Radar)
CORE_MODULE_REGISTRY = {
    "SUPER_ADMIN": [
        {
            "id": "colleges",
            "title": "Colleges & Tenants",
            "href": "/dashboard/colleges",
            "icon": "Building2",
            "actions": ["create_college", "provision_principal", "manage_tenants"],
        },
        {
            "id": "audit",
            "title": "Global Audit Logs",
            "href": "/dashboard/audit",
            "icon": "ShieldCheck",
            "actions": ["view_global_audit"],
        },
    ],
    "PRINCIPAL": [
        {
            "id": "dashboard",
            "title": "Campus Attendance Summary",
            "href": "/dashboard",
            "icon": "LayoutDashboard",
            "actions": ["view_campus_attendance_kpis", "view_department_summary"],
        },
        {
            "id": "faculty",
            "title": "Department HOD List",
            "href": "/dashboard/faculty",
            "icon": "Users",
            "actions": ["view_hod_list"],
        },
        {
            "id": "audit",
            "title": "College Audit Log",
            "href": "/dashboard/audit",
            "icon": "ShieldCheck",
            "actions": ["view_college_audit"],
        },
    ],
    "HOD": [
        {
            "id": "students",
            "title": "Department Roster",
            "href": "/dashboard/students",
            "icon": "GraduationCap",
            "actions": ["view_department_roster"],
        },
        {
            "id": "timetable",
            "title": "Subject Assignments",
            "href": "/dashboard/timetable",
            "icon": "CalendarCheck",
            "actions": ["assign_subject", "end_subject_assignment", "view_timetable"],
        },
        {
            "id": "attendance",
            "title": "Department Risk List",
            "href": "/dashboard/attendance",
            "icon": "BarChart3",
            "actions": ["view_department_risk_radar", "view_department_attendance"],
        },
    ],
    "FACULTY": [
        {
            "id": "timetable",
            "title": "Today's Timetable",
            "href": "/dashboard/timetable",
            "icon": "CalendarCheck",
            "actions": ["view_assigned_periods"],
        },
        {
            "id": "attendance",
            "title": "Mark Attendance",
            "href": "/dashboard/attendance",
            "icon": "CheckSquare",
            "actions": ["mark_period_attendance", "view_class_risk_radar"],
        },
    ],
    "STUDENT": [
        {
            "id": "attendance",
            "title": "Attendance & 75% Risk Radar",
            "href": "/dashboard/attendance",
            "icon": "BarChart3",
            "actions": ["view_my_attendance_gauge", "view_subject_bars", "view_alerts"],
        },
        {
            "id": "timetable",
            "title": "Class Timetable",
            "href": "/dashboard/timetable",
            "icon": "CalendarCheck",
            "actions": ["view_my_schedule"],
        },
    ],
    "PARENT": [
        {
            "id": "attendance",
            "title": "Ward Attendance & Alerts",
            "href": "/dashboard/attendance",
            "icon": "BarChart3",
            "actions": ["view_ward_attendance", "view_ward_alerts"],
        },
    ],
}


def get_modules_for_role(role, user=None):
    """
    Returns the exact permitted module list for an active role.
    If the role is not recognized, returns an empty list.
    """
    return CORE_MODULE_REGISTRY.get(role, [])
