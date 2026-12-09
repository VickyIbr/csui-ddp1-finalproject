from django.urls import path

from apps.support.views import feedback_view, help_request_view

app_name = 'support'

urlpatterns = [
    path('feedback/', feedback_view, name='feedback'),
    path('help/', help_request_view, name='help'),
]
