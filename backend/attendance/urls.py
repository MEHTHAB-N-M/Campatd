from rest_framework.routers import DefaultRouter
from attendance.views import (
    AttendanceSessionViewSet,
    StudentAttendanceViewSet,
    FacultyAttendanceViewSet,
    AttendanceAlertViewSet,
)

router = DefaultRouter()
router.register(r"sessions", AttendanceSessionViewSet, basename="attendance-sessions")
router.register(r"students", StudentAttendanceViewSet, basename="student-attendance")
router.register(r"records", StudentAttendanceViewSet, basename="attendance-records")
router.register(r"alerts", AttendanceAlertViewSet, basename="attendance-alerts")
router.register(r"faculty", FacultyAttendanceViewSet, basename="faculty-attendance")

urlpatterns = router.urls

