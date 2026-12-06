from django.urls import path

from apps.execution import views

app_name = 'execution'

urlpatterns = [
    path('<uuid:project_id>/', views.workspace_view, name='workspace'),
    path('<uuid:project_id>/milestones/create/', views.milestone_create_view, name='milestone_create'),
    path('milestones/<uuid:milestone_id>/toggle/', views.milestone_toggle_view, name='milestone_toggle'),
    path('<uuid:project_id>/review/open/', views.open_review_view, name='open_review'),
    path('<uuid:project_id>/review/submit/', views.peer_review_submit_view, name='peer_review_submit'),
    path('<uuid:project_id>/finish/', views.mark_finished_view, name='mark_finished'),
]
