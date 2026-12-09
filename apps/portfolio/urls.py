from django.urls import path

from apps.portfolio import views

app_name = 'portfolio'

urlpatterns = [
    path('edit/', views.portfolio_editor_view, name='editor'),
    path('identity/', views.portfolio_identity_update_view, name='identity_update'),
    path('projects/add/', views.portfolio_project_add_view, name='project_add'),
    path('projects/reorder/', views.portfolio_project_reorder_view, name='project_reorder'),
    path('projects/<uuid:pk>/edit/', views.portfolio_project_edit_view, name='project_edit'),
    path('projects/<uuid:pk>/delete/', views.portfolio_project_delete_view, name='project_delete'),
    path('projects/<uuid:pk>/visibility/', views.portfolio_project_visibility_view, name='project_visibility'),
    path(
        'projects/<uuid:pk>/showcase-visibility/',
        views.portfolio_project_showcase_visibility_view,
        name='project_showcase_visibility',
    ),
    path('projects/<uuid:pk>/images/add/', views.portfolio_project_image_add_view, name='project_image_add'),
    path('projects/images/<uuid:pk>/delete/', views.portfolio_project_image_delete_view, name='project_image_delete'),
    path('raw/<str:slug>/', views.portfolio_sandbox_raw_view, name='raw'),
]
