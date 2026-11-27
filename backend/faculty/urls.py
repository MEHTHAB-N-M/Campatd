from django.urls import path
from rest_framework.routers import DefaultRouter
from .views import (
    FacultyViewSet,
    FacultyClassesView,
    FacultyClassRiskRadarView,
    FacultyClassAttendanceView,
)

router = DefaultRouter()
router.register(r'', FacultyViewSet, basename='faculty')

urlpatterns = [
    path('classes/', FacultyClassesView.as_view(), name='faculty-classes'),
    path('classes/<str:pk>/risk-radar/', FacultyClassRiskRadarView.as_view(), name='faculty-class-risk-radar'),
    path('classes/<str:pk>/attendance/', FacultyClassAttendanceView.as_view(), name='faculty-class-attendance'),
] + router.urls
