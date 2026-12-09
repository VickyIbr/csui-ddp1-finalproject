from django.urls import path

from apps.support.views import feedback_view

app_name = 'support'

urlpatterns = [
    path('feedback/', feedback_view, name='feedback'),
]
