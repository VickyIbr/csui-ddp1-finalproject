from django.urls import path

from apps.talents import views

app_name = 'talents'

urlpatterns = [
    path('edit/', views.profile_edit_view, name='profile_edit'),
    path('username/check/', views.username_check_view, name='username_check'),
    path('availability/', views.availability_update_view, name='availability_update'),
    path('skills/search/', views.skill_autocomplete_view, name='skill_search'),
    path('skills/add/', views.skill_add_view, name='skill_add'),
    path('skills/<int:pk>/toggle-top/', views.skill_toggle_top_view, name='skill_toggle_top'),
    path('skills/<int:pk>/delete/', views.skill_delete_view, name='skill_delete'),
]
