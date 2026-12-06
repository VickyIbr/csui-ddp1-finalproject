from django.urls import path

from apps.core.views import (
    LandingPageView,
    announcement_detail_view,
    announcement_list_view,
)

app_name = 'core'

urlpatterns = [
    path('', LandingPageView.as_view(), name='landing'),
    path('announcements/', announcement_list_view, name='announcement_list'),
    path('announcements/<slug:slug>/', announcement_detail_view, name='announcement_detail'),
]
