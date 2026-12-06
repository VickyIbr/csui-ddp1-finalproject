from django.urls import path

from apps.accounts.views import (
    dev_login_view,
    login_choice_view,
    profile_view,
    sso_callback,
    sso_login,
    sso_logout,
)

app_name = 'accounts'

urlpatterns = [
    path('login/', login_choice_view, name='login'),
    path('sso/', sso_login, name='sso_login'),
    path('callback/', sso_callback, name='callback'),
    path('logout/', sso_logout, name='logout'),
    path('profile/', profile_view, name='profile'),
    path('dev-login/', dev_login_view, name='dev_login'),
]
