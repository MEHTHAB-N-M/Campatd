from django.urls import path
from .views_parent import (
    ParentWardsListView,
    ParentWardAttendanceView,
    ParentWardTimetableView,
    ParentWardRemarksView,
)

urlpatterns = [
    path('wards/', ParentWardsListView.as_view(), name='parent-wards-list'),
    path('wards/<str:student_id>/attendance/', ParentWardAttendanceView.as_view(), name='parent-ward-attendance'),
    path('wards/<str:student_id>/timetable/', ParentWardTimetableView.as_view(), name='parent-ward-timetable'),
    path('wards/<str:student_id>/remarks/', ParentWardRemarksView.as_view(), name='parent-ward-remarks'),
]
