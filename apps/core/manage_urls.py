from django.urls import path

from apps.core import manage_views

app_name = 'manage'

urlpatterns = [
    path('', manage_views.manage_dashboard_view, name='dashboard'),
    path('announcements/', manage_views.manage_announcements_view, name='announcements'),
    path(
        'announcements/<int:pk>/delete/',
        manage_views.manage_announcement_delete_view,
        name='announcement_delete',
    ),
    path(
        'announcements/toggle/',
        manage_views.manage_announcements_toggle_view,
        name='announcements_toggle',
    ),
    path('moderation/', manage_views.manage_moderation_view, name='moderation'),
    path(
        'moderation/projects/<int:pk>/takedown/',
        manage_views.manage_project_takedown_view,
        name='project_takedown',
    ),
    path(
        'moderation/projects/<int:pk>/restore/',
        manage_views.manage_project_restore_view,
        name='project_restore',
    ),
    path(
        'moderation/portfolios/<int:pk>/takedown/',
        manage_views.manage_portfolio_takedown_view,
        name='portfolio_takedown',
    ),
    path(
        'moderation/portfolios/<int:pk>/restore/',
        manage_views.manage_portfolio_restore_view,
        name='portfolio_restore',
    ),
    path('catalog/', manage_views.manage_catalog_view, name='catalog'),
    path('catalog/skills/<int:pk>/delete/', manage_views.manage_skill_delete_view, name='skill_delete'),
    path('catalog/categories/<int:pk>/delete/', manage_views.manage_category_delete_view, name='category_delete'),
    path('admins/', manage_views.manage_admins_view, name='admins'),
    path('admins/<int:pk>/update/', manage_views.manage_admin_update_view, name='admin_update'),
    path(
        'admins/<int:pk>/reset-password/',
        manage_views.manage_admin_reset_password_view,
        name='admin_reset_password',
    ),
]
