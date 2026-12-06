from django.urls import path

from apps.core.views import (
    LandingPageView,
    announcement_detail_view,
    announcement_list_view,
    notification_list_view,
    notification_read_all_view,
    notification_read_view,
)

app_name = 'core'

urlpatterns = [
    path('', LandingPageView.as_view(), name='landing'),
    path('notifications/', notification_list_view, name='notification_list'),
    path('notifications/<uuid:pk>/read/', notification_read_view, name='notification_read'),
    path('notifications/read-all/', notification_read_all_view, name='notification_read_all'),
    path('announcements/', announcement_list_view, name='announcement_list'),
    path('announcements/<slug:slug>/', announcement_detail_view, name='announcement_detail'),
]
