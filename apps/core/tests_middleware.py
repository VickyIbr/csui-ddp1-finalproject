from django.contrib.auth.models import AnonymousUser, User
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase

from apps.core.middleware import CampuMatchSecurityAndAuthMiddleware
from apps.portfolio.sanitizer import PORTFOLIO_CSP


class CampuMatchMiddlewareTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.middleware = CampuMatchSecurityAndAuthMiddleware(lambda req: HttpResponse('ok'))

    def test_private_prefixes_redirect_anonymous_users_to_login(self):
        for path in (
            '/talents/edit/',
            '/portfolio/edit/',
            '/portfolio/edit/studio/',
            '/portfolio/edit/studio/save/',
            '/manage/',
            '/notifications/',
            '/support/feedback/',
            '/support/help/',
        ):
            request = self.factory.get(path)
            request.user = AnonymousUser()
            response = self.middleware(request)
            self.assertEqual(response.status_code, 302)
            self.assertEqual(response['Location'], f'/accounts/login/?next={path}')

    def test_private_prefixes_allow_authenticated_users(self):
        user = User(username='tirta')
        for path in (
            '/talents/edit/',
            '/portfolio/edit/',
            '/portfolio/edit/studio/',
            '/portfolio/edit/studio/save/',
            '/manage/',
            '/notifications/',
            '/support/feedback/',
            '/support/help/',
        ):
            request = self.factory.get(path)
            request.user = user
            response = self.middleware(request)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response['X-Content-Type-Options'], 'nosniff')

    def test_public_paths_and_portfolio_security_headers(self):
        for path in (
            '/',
            '/accounts/login/',
            '/projects/',
            '/projects/1/',
            '/people/',
            '/announcements/',
            '/showcase/',
            '/showcase/00000000-0000-4000-8000-000000000001/',
        ):
            request = self.factory.get(path)
            request.user = AnonymousUser()
            response = self.middleware(request)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response['X-Content-Type-Options'], 'nosniff')
            self.assertNotIn('Content-Security-Policy', response)

        raw_req = self.factory.get('/portfolio/raw/tirta/')
        raw_req.user = AnonymousUser()
        raw_res = self.middleware(raw_req)
        self.assertEqual(raw_res.status_code, 200)
        self.assertEqual(raw_res['Content-Security-Policy'], PORTFOLIO_CSP)
        self.assertEqual(raw_res['X-Content-Type-Options'], 'nosniff')

        pub_req = self.factory.get('/@tirta/')
        pub_req.user = AnonymousUser()
        pub_res = self.middleware(pub_req)
        self.assertEqual(pub_res.status_code, 200)
        self.assertEqual(pub_res['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(pub_res['Referrer-Policy'], 'strict-origin-when-cross-origin')
