"""Native authentication-gate and security header middleware for CampuMatch."""

from django.contrib.auth.views import redirect_to_login

from apps.portfolio.sanitizer import PORTFOLIO_CSP


class CampuMatchSecurityAndAuthMiddleware:
    """Enforce SSO login on private routes and hardening headers on public portfolios."""

    PRIVATE_PREFIXES = (
        '/talents/',
        '/execution/',
        '/portfolio/edit/',
        '/manage/',
        '/notifications/',
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)
        is_authenticated = bool(user and user.is_authenticated)
        if not is_authenticated and request.path.startswith(self.PRIVATE_PREFIXES):
            return redirect_to_login(request.get_full_path())

        response = self.get_response(request)
        response.setdefault('X-Content-Type-Options', 'nosniff')

        if request.path.startswith('/portfolio/raw/'):
            response['Content-Security-Policy'] = PORTFOLIO_CSP
        elif request.path.startswith('/@'):
            response.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')

        return response
