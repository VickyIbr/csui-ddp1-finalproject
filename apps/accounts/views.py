"""Views for multi-auth login (SSO UI + internal admin email), profile router, and dev mock login."""

from xml.sax.saxutils import escape

from django.conf import settings
from django.contrib import auth
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import NoReverseMatch, reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.accounts.cas import (
    CasError,
    build_login_url,
    build_logout_url,
    parse_cas_response,
    validate_ticket,
)
from apps.accounts.forms import AdminEmailLoginForm
from apps.accounts.services import authenticate_internal_admin, sync_sso_user


def _get_safe_next_url(request, candidate: str | None, fallback: str = '') -> str:
    if candidate and url_has_allowed_host_and_scheme(
        url=candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return fallback


def _safe_reverse(viewname: str, fallback: str = '/') -> str:
    try:
        return reverse(viewname)
    except NoReverseMatch:
        return fallback


def _default_dashboard_url(user) -> str:
    profile = getattr(user, 'profile', None)
    if profile is not None and profile.is_admin_role:
        return _safe_reverse('manage:dashboard', '/')
    if getattr(user, 'is_superuser', False) or getattr(user, 'is_staff', False):
        return _safe_reverse('manage:dashboard', '/')
    return reverse('talents:profile_edit')


def _post_sso_redirect(request, user, explicit_next: str | None) -> str:
    safe_next = _get_safe_next_url(request, explicit_next, '')
    if safe_next:
        return safe_next
    profile = getattr(user, 'profile', None)
    if profile is not None and not profile.is_profile_complete:
        return reverse('talents:profile_edit')
    return reverse('talents:profile_edit')


def _get_service_url(request) -> str:
    configured = getattr(settings, 'SSO_UI_SERVICE_URL', '').strip()
    if configured:
        return configured
    return request.build_absolute_uri(reverse('accounts:callback'))


def login_choice_view(request):
    """Render dual login page (SSO UI for users, Email/Password for internal admins)."""
    next_candidate = request.POST.get('next') or request.GET.get('next') or ''
    safe_next = _get_safe_next_url(request, next_candidate, '')

    if request.user.is_authenticated:
        return redirect(safe_next or _default_dashboard_url(request.user))

    if request.method == 'POST':
        form = AdminEmailLoginForm(request.POST)
        error_message = ''
        status_code = 400
        if form.is_valid():
            user, error_message = authenticate_internal_admin(
                request,
                form.cleaned_data['email'],
                form.cleaned_data['password'],
            )
            if user is not None:
                auth.login(request, user, backend='django.contrib.auth.backends.ModelBackend')
                return redirect(safe_next or _default_dashboard_url(user))
            status_code = 401

        return render(
            request,
            'accounts/login.html',
            {
                'form': form,
                'next_url': safe_next,
                'error_message': error_message,
                'show_admin_tab': True,
            },
            status=status_code,
        )

    return render(
        request,
        'accounts/login.html',
        {
            'form': AdminEmailLoginForm(),
            'next_url': safe_next,
            'error_message': '',
            'show_admin_tab': False,
        },
    )


def sso_login(request):
    """Redirect user to SSO UI CAS login (or dev login when enabled in DEBUG)."""
    request.session['sso_next'] = _get_safe_next_url(request, request.GET.get('next'), '')
    if settings.DEBUG and settings.SSO_UI_DEV_LOGIN and request.GET.get('cas') != '1':
        return redirect('accounts:dev_login')

    login_url = build_login_url(
        settings.SSO_UI_CAS_URL,
        _get_service_url(request),
        renew=request.GET.get('renew') == '1',
    )
    return redirect(login_url)


def sso_callback(request):
    """Validate CAS service ticket, synchronize user profile, and establish session."""
    ticket = request.GET.get('ticket', '').strip()
    if not ticket:
        return render(
            request,
            'accounts/auth_error.html',
            {
                'error_title': 'Tiket SSO Tidak Ditemukan',
                'error_message': 'Permintaan callback SSO UI tidak menyertakan parameter tiket yang valid.',
            },
            status=400,
        )

    try:
        cas_user = validate_ticket(
            ticket,
            _get_service_url(request),
            cas_url=settings.SSO_UI_CAS_URL,
            version=settings.SSO_UI_CAS_VERSION,
            timeout=settings.SSO_UI_TIMEOUT_SECONDS,
        )
        user = sync_sso_user(cas_user)
    except CasError as exc:
        return render(
            request,
            'accounts/auth_error.html',
            {
                'error_title': 'Autentikasi SSO UI Gagal',
                'error_message': str(exc),
            },
            status=401,
        )

    if not user.is_active:
        return render(
            request,
            'accounts/auth_error.html',
            {
                'error_title': 'Akun Tidak Aktif',
                'error_message': 'Akunmu sedang dinonaktifkan sehingga belum dapat masuk ke CampuMatch.',
            },
            status=403,
        )

    auth.login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    explicit_next = request.session.pop('sso_next', '')
    return redirect(_post_sso_redirect(request, user, explicit_next))


@require_POST
def sso_logout(request):
    """Log out locally and optionally redirect to global SSO UI CAS logout."""
    auth.logout(request)
    use_cas_logout = request.POST.get('cas_logout') == '1' or settings.SSO_UI_LOGOUT_CAS
    if use_cas_logout:
        return_url = request.build_absolute_uri(reverse('core:landing'))
        return redirect(build_logout_url(settings.SSO_UI_CAS_URL, return_url))
    return redirect('core:landing')


@login_required
def profile_view(request):
    """Route authenticated users to their role-appropriate dashboard."""
    return redirect(_default_dashboard_url(request.user))


def dev_login_view(request):
    """DEBUG-only mock login form routed through the real CAS XML parser."""
    if not (settings.DEBUG and settings.SSO_UI_DEV_LOGIN):
        raise Http404()

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        nama = request.POST.get('nama', '').strip()
        email = request.POST.get('email', '').strip()

        if not username:
            return render(
                request,
                'accounts/dev_login.html',
                {
                    'error_message': 'Username SSO wajib diisi.',
                    'form_data': request.POST,
                },
                status=400,
            )

        xml_payload = (
            '<cas:serviceResponse xmlns:cas="http://www.yale.edu/tp/cas">'
            '<cas:authenticationSuccess>'
            f'<cas:user>{escape(username)}</cas:user>'
            '<cas:attributes>'
            f'<cas:nama>{escape(nama or username)}</cas:nama>'
            f'<cas:email>{escape(email)}</cas:email>'
            '</cas:attributes>'
            '</cas:authenticationSuccess>'
            '</cas:serviceResponse>'
        )
        try:
            cas_user = parse_cas_response(xml_payload, '2.0')
            user = sync_sso_user(cas_user)
        except CasError as exc:
            return render(
                request,
                'accounts/auth_error.html',
                {
                    'error_title': 'Autentikasi SSO UI Gagal',
                    'error_message': str(exc),
                },
                status=401,
            )
        if not user.is_active:
            return render(
                request,
                'accounts/auth_error.html',
                {
                    'error_title': 'Akun Tidak Aktif',
                    'error_message': 'Akunmu sedang dinonaktifkan sehingga belum dapat masuk ke CampuMatch.',
                },
                status=403,
            )

        auth.login(request, user, backend='django.contrib.auth.backends.ModelBackend')
        explicit_next = request.session.pop('sso_next', '')
        return redirect(_post_sso_redirect(request, user, explicit_next))

    return render(request, 'accounts/dev_login.html', {'form_data': {}})
