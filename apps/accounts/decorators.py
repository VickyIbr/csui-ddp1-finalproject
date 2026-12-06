"""Role-based access decorators for campus users, admins, and superadmins."""

from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import ObjectDoesNotExist
from django.http import HttpResponseForbidden

from apps.accounts.models import AccountRole


def _get_account_role(user) -> str | None:
    if not user or not getattr(user, 'is_authenticated', False):
        return None
    try:
        return user.profile.account_role
    except ObjectDoesNotExist:
        if getattr(user, 'is_superuser', False):
            return AccountRole.SUPER_ADMIN
        if getattr(user, 'is_staff', False):
            return AccountRole.ADMIN
        return AccountRole.USER


def user_role_required(view_func):
    """Allow only authenticated USER accounts (block ADMIN and SUPER_ADMIN)."""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if _get_account_role(request.user) != AccountRole.USER:
            return HttpResponseForbidden('Akun pengelola tidak memiliki portofolio atau fitur kolaborasi.')
        return view_func(request, *args, **kwargs)

    return _wrapped


def admin_required(view_func):
    """Allow only authenticated ADMIN or SUPER_ADMIN accounts."""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if _get_account_role(request.user) not in {AccountRole.ADMIN, AccountRole.SUPER_ADMIN}:
            return HttpResponseForbidden('Halaman ini hanya dapat diakses oleh Admin atau Super Admin.')
        return view_func(request, *args, **kwargs)

    return _wrapped


def superadmin_required(view_func):
    """Allow only authenticated SUPER_ADMIN accounts."""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if _get_account_role(request.user) != AccountRole.SUPER_ADMIN:
            return HttpResponseForbidden('Halaman ini hanya dapat diakses oleh Super Admin.')
        return view_func(request, *args, **kwargs)

    return _wrapped
