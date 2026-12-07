from django.urls import path

from apps.projects import views, views_recruitment

app_name = 'projects'

urlpatterns = [
    path('', views.project_list_view, name='list'),
    path('create/', views.project_create_view, name='create'),
    path('my-recruitment/', views_recruitment.my_recruitment_view, name='my_recruitment'),
    path('<uuid:pk>/', views.project_detail_view, name='detail'),
    path('<uuid:pk>/edit/', views.project_edit_view, name='edit'),
    path('<uuid:pk>/delete/', views.project_delete_view, name='delete'),
    path('<uuid:pk>/transition/', views.project_transition_view, name='transition'),
    path('<uuid:pk>/reviews/submit/', views.peer_review_submit_view, name='peer_review_submit'),
    path('<uuid:pk>/roles/add/', views.role_add_view, name='role_add'),
    path('<uuid:pk>/roles/<uuid:role_id>/delete/', views.role_delete_view, name='role_delete'),
    path('<uuid:pk>/leave/', views.leave_project_view, name='leave'),
    path('roles/<uuid:role_id>/apply/', views_recruitment.apply_to_role_view, name='apply'),
    path('roles/<uuid:role_id>/matches/', views_recruitment.role_matches_view, name='role_matches'),
    path('roles/<uuid:role_id>/invite/', views_recruitment.invite_to_role_view, name='invite'),
    path('applications/<uuid:app_id>/withdraw/', views_recruitment.withdraw_application_view, name='withdraw_application'),
    path('applications/<uuid:app_id>/decide/', views_recruitment.decide_application_view, name='decide_application'),
    path('invitations/<uuid:inv_id>/respond/', views_recruitment.respond_invitation_view, name='respond_invitation'),
]
