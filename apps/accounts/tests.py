from decimal import Decimal
import json
import urllib.error
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.contrib.messages.middleware import MessageMiddleware
from django.contrib.sessions.middleware import SessionMiddleware
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from apps.accounts.cas import (
    CAS_BASE_DEFAULT,
    MAX_CAS_RESPONSE_BYTES,
    CasError,
    CasUser,
    build_login_url,
    build_logout_url,
    build_validate_url,
    normalize_cas_url,
    parse_cas_response,
    validate_ticket,
)
from apps.accounts.models import AccountRole, UserProfile
from apps.accounts.org_mapper import (
    get_org_map,
    get_study_programs_by_faculty,
    get_ui_faculty_choices,
    map_org_code,
)
from apps.accounts.services import (
    authenticate_internal_admin,
    generate_default_slug,
    sync_sso_user,
)
from apps.talents.validators import validate_social_links


class _FakeHTTPResponse:
    def __init__(self, body: bytes, status: int = 200):
        self._body = body
        self.status = status

    def read(self, n: int = -1) -> bytes:
        if n < 0:
            return self._body
        return self._body[:n]

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class OrgMapperTests(SimpleTestCase):
    def test_resolves_full_and_short_csui_codes(self):
        full_cs = map_org_code('01.00.12.01')
        self.assertIsNotNone(full_cs)
        self.assertEqual(full_cs.fakultas, 'Fakultas Ilmu Komputer')
        self.assertEqual(full_cs.faculty, 'Fakultas Ilmu Komputer')
        self.assertEqual(full_cs.faculty_en, 'Faculty of Computer Science')
        self.assertEqual(full_cs.fak, 'Fasilkom')
        self.assertEqual(full_cs.fac, 'CS')
        self.assertEqual(full_cs.prodi, 'Ilmu Komputer')
        self.assertEqual(full_cs.major, 'Computer Science')
        self.assertEqual(full_cs.study_program, 'Ilmu Komputer')
        self.assertEqual(full_cs.program_type, 'S1')
        self.assertEqual(full_cs.educational_program, 'S1 Reguler (Undergraduate Program)')

        short_cs = map_org_code('12')
        self.assertIsNotNone(short_cs)
        self.assertEqual(short_cs.study_program, 'Ilmu Komputer')
        self.assertEqual(short_cs.program_type, 'S1')

        short_si = map_org_code('13')
        self.assertIsNotNone(short_si)
        self.assertEqual(short_si.study_program, 'Sistem Informasi')

        self.assertEqual(map_org_code('06.00.12.01').study_program, 'Sistem Informasi')
        self.assertIsNone(map_org_code('99.99.99.99'))
        self.assertIsNone(map_org_code(None))
        self.assertEqual(len(get_org_map()), 331)


class CasClientTests(SimpleTestCase):
    def test_url_builders(self):
        service = 'https://campumatch.cs.ui.ac.id/accounts/callback/'
        self.assertEqual(normalize_cas_url('https://sso.ui.ac.id/cas2/'), CAS_BASE_DEFAULT)

        login_url = build_login_url(CAS_BASE_DEFAULT, service)
        self.assertIn('https://sso.ui.ac.id/cas2/login?', login_url)
        self.assertIn('service=https%3A%2F%2Fcampumatch.cs.ui.ac.id%2Faccounts%2Fcallback%2F', login_url)

        renew_gateway = build_login_url(CAS_BASE_DEFAULT, service, renew=True, gateway=True)
        self.assertIn('renew=true', renew_gateway)
        self.assertIn('gateway=true', renew_gateway)

        logout_url = build_logout_url(CAS_BASE_DEFAULT, 'https://campumatch.cs.ui.ac.id/')
        self.assertEqual(
            logout_url,
            'https://sso.ui.ac.id/cas2/logout?url=https%3A%2F%2Fcampumatch.cs.ui.ac.id%2F',
        )

        self.assertIn('/cas2/validate?', build_validate_url('https://sso.ui.ac.id/cas2/', service, 'ST-1', '1.0'))
        self.assertIn('/cas2/serviceValidate?', build_validate_url(CAS_BASE_DEFAULT, service, 'ST-2', '2.0'))
        self.assertIn('/cas2/p3/serviceValidate?', build_validate_url(CAS_BASE_DEFAULT, service, 'ST-3', '3.0'))

        with self.assertRaises(CasError):
            normalize_cas_url('ftp://sso.ui.ac.id/cas2')

    def test_parses_cas2_namespaced_xml_and_leading_zero_npm(self):
        xml = """
        <cas:serviceResponse xmlns:cas="http://www.yale.edu/tp/cas">
          <cas:authenticationSuccess>
            <cas:user>budi.santoso</cas:user>
            <cas:attributes>
              <cas:nama>Budi Santoso</cas:nama>
              <cas:npm> 0606888572 </cas:npm>
              <cas:peran_user>mahasiswa</cas:peran_user>
              <cas:kd_org>01.00.12.01</cas:kd_org>
              <cas:email>budi@ui.ac.id</cas:email>
            </cas:attributes>
          </cas:authenticationSuccess>
        </cas:serviceResponse>
        """
        user = parse_cas_response(xml, '2.0')
        self.assertEqual(user.username, 'budi.santoso')
        self.assertEqual(user.nama, 'Budi Santoso')
        self.assertEqual(user.npm, '0606888572')
        self.assertEqual(user.nip, '')
        self.assertEqual(user.role, 'mahasiswa')
        self.assertEqual(user.kd_org, '01.00.12.01')
        self.assertEqual(user.email, 'budi@ui.ac.id')
        self.assertIsNotNone(user.org)
        self.assertEqual(user.org.study_program, 'Ilmu Komputer')

    def test_preserves_18_digit_nip_duplicate_mail_and_unmapped_org(self):
        xml = """
        <serviceResponse>
          <authenticationSuccess>
            <user>dr.staff</user>
            <attributes>
              <name>Dr. Staff</name>
              <nip>198001012005011009</nip>
              <role>dosen</role>
              <kd_org>99.99.99.99</kd_org>
              <mail>staff@ui.ac.id</mail>
              <mail>alt@ui.ac.id</mail>
            </attributes>
          </authenticationSuccess>
        </serviceResponse>
        """
        user = parse_cas_response(xml, '2.0')
        self.assertEqual(user.nip, '198001012005011009')
        self.assertEqual(user.email, 'staff@ui.ac.id')
        self.assertIsNone(user.org)
        self.assertEqual(user.kd_org, '99.99.99.99')

    def test_parses_cas1_plain_text_and_cas3_json(self):
        cas1 = parse_cas_response('yes\nraditya.dika\n', '1.0')
        self.assertEqual(cas1.username, 'raditya.dika')
        self.assertEqual(cas1.nama, 'raditya.dika')

        with self.assertRaises(CasError) as ctx:
            parse_cas_response('no\n', '1.0')
        self.assertEqual(ctx.exception.code, 'INVALID_TICKET')

        cas3_json = json.dumps(
            {
                'serviceResponse': {
                    'authenticationSuccess': {
                        'user': 'siti.aminah',
                        'attributes': {
                            'nama': ['Siti Aminah'],
                            'npm': ['2406123456'],
                            'kd_org': ['06.00.12.01'],
                        },
                    }
                }
            }
        )
        cas3 = parse_cas_response(cas3_json, '3.0')
        self.assertEqual(cas3.username, 'siti.aminah')
        self.assertEqual(cas3.org.study_program, 'Sistem Informasi')

    def test_parses_auth_failure_and_malformed_xml(self):
        failure_xml = """
        <cas:serviceResponse xmlns:cas="http://www.yale.edu/tp/cas">
          <cas:authenticationFailure code="INVALID_TICKET">Ticket ST-BAD not recognized</cas:authenticationFailure>
        </cas:serviceResponse>
        """
        with self.assertRaises(CasError) as ctx:
            parse_cas_response(failure_xml, '2.0')
        self.assertEqual(ctx.exception.code, 'INVALID_TICKET')
        self.assertIn('Ticket ST-BAD not recognized', str(ctx.exception))

        with self.assertRaises(CasError) as bad_xml:
            parse_cas_response('<cas:serviceResponse><broken>', '2.0')
        self.assertEqual(bad_xml.exception.code, 'INVALID_RESPONSE')

    def test_validate_ticket_handles_network_http_and_size_errors(self):
        service = 'https://campumatch.cs.ui.ac.id/accounts/callback/'

        with self.assertRaises(CasError):
            validate_ticket('', service)

        def opener_502(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 502, 'Bad Gateway', hdrs=None, fp=None)

        with self.assertRaises(CasError) as err_502:
            validate_ticket('ST-502', service, opener=opener_502)
        self.assertIn('502', str(err_502.exception))

        def opener_timeout(req, timeout):
            raise urllib.error.URLError('timed out')

        with self.assertRaises(CasError) as err_timeout:
            validate_ticket('ST-TIME', service, opener=opener_timeout)
        self.assertEqual(err_timeout.exception.code, 'CAS_UNAVAILABLE')

        def opener_huge(req, timeout):
            return _FakeHTTPResponse(b'x' * (MAX_CAS_RESPONSE_BYTES + 1))

        with self.assertRaises(CasError) as err_huge:
            validate_ticket('ST-HUGE', service, opener=opener_huge)
        self.assertEqual(err_huge.exception.code, 'RESPONSE_TOO_LARGE')


class SyncSSOUserTests(TestCase):
    def test_first_login_provisions_user_with_slim_sso_sync_and_dot_slug(self):
        cas_user = CasUser(
            username='john.doe',
            nama='John Doe',
            npm='2406123456',
            role='mahasiswa',
            kd_org='01.00.12.01',
            email='john.doe@ui.ac.id',
            org=map_org_code('01.00.12.01'),
        )
        user = sync_sso_user(cas_user)

        self.assertFalse(user.has_usable_password())
        self.assertEqual(user.first_name, 'John')
        self.assertEqual(user.last_name, 'Doe')
        self.assertEqual(user.email, 'john.doe@ui.ac.id')
        self.assertEqual(user.profile.account_role, AccountRole.USER)
        self.assertEqual(user.profile.display_name, 'John Doe')
        self.assertEqual(user.profile.slug, 'john.doe')
        # Slim SSO sync must not populate faculty/study_program and dropped legacy fields must stay absent
        self.assertFalse(hasattr(user.profile, 'npm'))
        self.assertFalse(hasattr(user.profile, 'nip'))
        self.assertEqual(user.profile.faculty, '')
        self.assertEqual(user.profile.study_program, '')

    def test_sso_login_dedupes_email_derived_slug_collisions(self):
        first = sync_sso_user(
            CasUser(username='john.doe1', nama='John One', email='john.doe@ui.ac.id')
        )
        second = sync_sso_user(
            CasUser(username='john.doe2', nama='John Two', email='john.doe@ui.ac.id')
        )
        self.assertEqual(first.profile.slug, 'john.doe')
        self.assertEqual(second.profile.slug, 'john.doe2')
        self.assertEqual(generate_default_slug('admin@ui.ac.id'), 'admin2')

    def test_relogin_overwrites_display_name_while_preserving_slug_and_manual_faculty(self):
        User = get_user_model()
        user = User.objects.create_user(username='budi.santoso', password='!')
        UserProfile.objects.create(
            user=user,
            display_name='Budi Lama',
            slug='budi.custom',
            faculty='Fakultas Ilmu Komputer',
            study_program='Sistem Informasi',
        )

        updated_cas = CasUser(
            username='budi.santoso',
            nama='Budi Santoso',
            npm='2406123456',
            role='mahasiswa',
            kd_org='01.00.12.01',
            email='budi.santoso@ui.ac.id',
            org=map_org_code('01.00.12.01'),
        )
        synced = sync_sso_user(updated_cas)
        synced.profile.refresh_from_db()

        self.assertEqual(synced.profile.display_name, 'Budi Santoso')
        self.assertEqual(synced.profile.slug, 'budi.custom')
        self.assertEqual(synced.profile.faculty, 'Fakultas Ilmu Komputer')
        self.assertEqual(synced.profile.study_program, 'Sistem Informasi')

    def test_blank_username_raises_cas_error(self):
        with self.assertRaises(CasError) as ctx:
            sync_sso_user(CasUser(username='   ', nama='No User'))
        self.assertEqual(ctx.exception.code, 'INVALID_USER')

    def test_sso_cannot_downgrade_admin_or_collide_email_or_mutate_inactive_user(self):
        User = get_user_model()
        admin = User.objects.create_user(
            username='admin.ops',
            email='admin.ops@ui.ac.id',
            password='StrongPassword123!',
            is_staff=True,
        )
        UserProfile.objects.create(
            user=admin,
            account_role=AccountRole.ADMIN,
            display_name='Admin Ops',
        )

        # Matching username of an existing ADMIN must raise CasError without downgrading role
        with self.assertRaises(CasError) as conflict_ctx:
            sync_sso_user(CasUser(username='admin.ops', nama='Attacker', email='admin.ops@ui.ac.id'))
        self.assertEqual(conflict_ctx.exception.code, 'ADMIN_ACCOUNT_CONFLICT')
        admin.refresh_from_db()
        admin.profile.refresh_from_db()
        self.assertEqual(admin.profile.account_role, AccountRole.ADMIN)
        self.assertTrue(admin.is_staff)

        # Matching email of an existing ADMIN on another SSO username must not steal/collide email
        other_sso = sync_sso_user(
            CasUser(username='other.sso', nama='Other SSO', email='admin.ops@ui.ac.id')
        )
        self.assertNotEqual(other_sso.email.lower(), 'admin.ops@ui.ac.id')

        # Pre-existing legacy email collision must not lock out internal admin email login
        legacy_sso = User.objects.create_user(username='legacy.sso', email='admin.ops@ui.ac.id')
        UserProfile.objects.create(user=legacy_sso, account_role=AccountRole.USER)
        authed, err = authenticate_internal_admin(None, 'admin.ops@ui.ac.id', 'StrongPassword123!')
        self.assertEqual(err, '')
        self.assertEqual(authed.pk, admin.pk)

        # Deactivated USER must not be mutated during CAS login
        blocked = User.objects.create_user(
            username='blocked.sso',
            first_name='Blocked',
            last_name='Original',
            email='blocked.orig@ui.ac.id',
            is_active=False,
        )
        blocked_profile = UserProfile.objects.create(
            user=blocked,
            account_role=AccountRole.USER,
            display_name='Blocked Original',
            slug='blocked.orig',
        )
        returned = sync_sso_user(
            CasUser(username='blocked.sso', nama='New Name', email='new.blocked@ui.ac.id')
        )
        self.assertEqual(returned.pk, blocked.pk)
        blocked.refresh_from_db()
        blocked_profile.refresh_from_db()
        self.assertEqual(blocked.first_name, 'Blocked')
        self.assertEqual(blocked.email, 'blocked.orig@ui.ac.id')
        self.assertEqual(blocked_profile.display_name, 'Blocked Original')

    def test_generate_default_slug_strips_trailing_dot_on_30_char_boundary(self):
        from apps.talents.validators import validate_public_slug

        slug = generate_default_slug(('a' * 29) + '.bbb@ui.ac.id')
        self.assertEqual(validate_public_slug(slug), slug)
        self.assertFalse(slug.endswith('.'))


class MultiAuthAndSSOViewsTests(TestCase):
    def test_login_choice_page_renders_sso_and_discreet_email_form_without_signup(self):
        response = self.client.get(reverse('accounts:login'))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode('utf-8')
        self.assertIn(reverse('accounts:sso_login'), html)
        self.assertIn('SSO UI', html)
        self.assertIn('>Email<', html.replace('\n', '').replace(' ', ''))
        self.assertNotIn('Admin Internal', html)
        self.assertNotIn('Email Internal', html)
        self.assertNotIn('Pilih jalur masuk sesuai peranmu di kampus.', html)
        self.assertNotIn('Gunakan akun SSO UI milikmu', html)
        self.assertNotIn('Daftar Akun', html)
        self.assertNotIn('Register', html)

    def test_email_login_allows_admin_and_rejects_sso_user(self):
        User = get_user_model()
        sso_user = sync_sso_user(
            CasUser(username='andi.user', nama='Andi User', email='andi.user@ui.ac.id')
        )
        # Even if password were set manually, USER role must be rejected
        sso_user.set_password('secret1234')
        sso_user.save()

        user_attempt = self.client.post(
            reverse('accounts:login'),
            {'email': 'andi.user@ui.ac.id', 'password': 'secret1234'},
        )
        self.assertEqual(user_attempt.status_code, 401)
        self.assertIsNone(self.client.session.get('_auth_user_id'))

        admin_user = User.objects.create_user(
            username='admin.internal',
            email='admin.internal@ui.ac.id',
            password='StrongPassword123!',
            is_staff=True,
        )
        UserProfile.objects.create(
            user=admin_user,
            account_role=AccountRole.ADMIN,
            display_name='Admin Internal',
        )

        admin_res = self.client.post(
            reverse('accounts:login'),
            {'email': 'admin.internal@ui.ac.id', 'password': 'StrongPassword123!'},
        )
        self.assertEqual(admin_res.status_code, 302)
        self.assertTrue(admin_res.wsgi_request.user.is_authenticated)

        authed, err = authenticate_internal_admin(None, 'andi.user@ui.ac.id', 'secret1234')
        self.assertIsNone(authed)
        self.assertEqual(err, 'Email atau kata sandi tidak valid.')

    @override_settings(DEBUG=False, SSO_UI_DEV_LOGIN=False)
    def test_sso_login_redirects_to_cas_and_validates_next(self):
        response = self.client.get(reverse('accounts:sso_login'), {'next': '/recruitments/'})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response['Location'].startswith('https://sso.ui.ac.id/cas2/login?'))
        self.assertIn('service=', response['Location'])
        self.assertNotIn('next=', response['Location'].split('service=')[1])
        self.assertEqual(self.client.session['sso_next'], '/recruitments/')

        for unsafe_next in ('//evil.com', 'https://evil.com/phish'):
            self.client.get(reverse('accounts:sso_login'), {'next': unsafe_next})
            self.assertEqual(self.client.session['sso_next'], '')

    def test_callback_missing_ticket_returns_400_with_alert(self):
        response = self.client.get(reverse('accounts:callback'))
        self.assertEqual(response.status_code, 400)
        self.assertIn('role="alert"', response.content.decode('utf-8'))

    def test_callback_cas_error_returns_401_with_alert(self):
        with patch('apps.accounts.views.validate_ticket', side_effect=CasError('INVALID_TICKET', 'bad')):
            response = self.client.get(reverse('accounts:callback'), {'ticket': 'ST-BAD'})
        self.assertEqual(response.status_code, 401)
        self.assertIn('role="alert"', response.content.decode('utf-8'))

    def test_callback_valid_ticket_logs_in_and_redirects_to_profile_edit_when_incomplete(self):
        cas_user = CasUser(
            username='budi.santoso',
            nama='Budi Santoso',
            email='budi@ui.ac.id',
        )
        with patch('apps.accounts.views.validate_ticket', return_value=cas_user):
            response = self.client.get(reverse('accounts:callback'), {'ticket': 'ST-OK'})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], '/talents/edit/')
        self.assertTrue(response.wsgi_request.user.is_authenticated)
        self.assertEqual(response.wsgi_request.user.profile.slug, 'budi')

    def test_callback_inactive_user_returns_403_and_stays_anonymous(self):
        User = get_user_model()
        User.objects.create_user(username='blocked.user', password='!', is_active=False)

        cas_user = CasUser(username='blocked.user', nama='Blocked User')
        with patch('apps.accounts.views.validate_ticket', return_value=cas_user):
            response = self.client.get(reverse('accounts:callback'), {'ticket': 'ST-INACTIVE'})

        self.assertEqual(response.status_code, 403)
        self.assertIn('role="alert"', response.content.decode('utf-8'))
        self.assertIsNone(self.client.session.get('_auth_user_id'))

    def test_logout_requires_post_and_supports_local_and_cas_logout(self):
        self.assertEqual(self.client.get(reverse('accounts:logout')).status_code, 405)

        User = get_user_model()
        user = User.objects.create_user(username='budi.santoso', password='!')
        self.client.force_login(user)

        local_res = self.client.post(reverse('accounts:logout'))
        self.assertEqual(local_res.status_code, 302)
        self.assertEqual(local_res['Location'], '/')
        self.assertIsNone(self.client.session.get('_auth_user_id'))

        self.client.force_login(user)
        cas_res = self.client.post(reverse('accounts:logout'), {'cas_logout': '1'})
        self.assertEqual(cas_res.status_code, 302)
        self.assertTrue(cas_res['Location'].startswith('https://sso.ui.ac.id/cas2/logout?url='))

    def test_profile_routes_users_and_admins_by_role(self):
        anon_res = self.client.get(reverse('accounts:profile'))
        self.assertEqual(anon_res.status_code, 302)
        self.assertEqual(anon_res['Location'], '/accounts/login/?next=/accounts/profile/')

        sso_user = sync_sso_user(
            CasUser(username='siti.aminah', nama='Siti Aminah', email='siti.aminah@ui.ac.id')
        )
        self.client.force_login(sso_user)
        user_profile_res = self.client.get(reverse('accounts:profile'))
        self.assertEqual(user_profile_res.status_code, 302)
        self.assertEqual(user_profile_res['Location'], '/talents/edit/')

    @override_settings(DEBUG=False, SSO_UI_DEV_LOGIN=True)
    def test_dev_login_returns_404_when_debug_is_false(self):
        self.assertEqual(self.client.get(reverse('accounts:dev_login')).status_code, 404)

    @override_settings(DEBUG=True, SSO_UI_DEV_LOGIN=False)
    def test_dev_login_returns_404_when_flag_is_false(self):
        self.assertEqual(self.client.get(reverse('accounts:dev_login')).status_code, 404)

    @override_settings(DEBUG=True, SSO_UI_DEV_LOGIN=True)
    def test_dev_login_routes_through_cas_parser_and_provisions_user(self):
        get_res = self.client.get(reverse('accounts:dev_login'))
        self.assertEqual(get_res.status_code, 200)

        post_res = self.client.post(
            reverse('accounts:dev_login'),
            {
                'username': 'budi.dev',
                'nama': 'Budi Dev',
                'email': 'budi.dev@ui.ac.id',
            },
        )
        self.assertEqual(post_res.status_code, 302)
        self.assertEqual(post_res['Location'], '/talents/edit/')
        self.assertTrue(post_res.wsgi_request.user.is_authenticated)
        self.assertEqual(post_res.wsgi_request.user.profile.slug, 'budi.dev')
        self.assertEqual(post_res.wsgi_request.user.profile.faculty, '')

    @override_settings(DEBUG=True, SSO_UI_DEV_LOGIN=True)
    def test_dev_login_handles_admin_conflict_gracefully_with_401(self):
        User = get_user_model()
        admin = User.objects.create_user(
            username='admin.dev',
            email='admin.dev@ui.ac.id',
            password='StrongPassword123!',
            is_staff=True,
        )
        UserProfile.objects.create(user=admin, account_role=AccountRole.ADMIN, display_name='Admin Dev')

        res = self.client.post(
            reverse('accounts:dev_login'),
            {'username': 'admin.dev', 'nama': 'Attacker', 'email': 'admin.dev@ui.ac.id'},
        )
        self.assertEqual(res.status_code, 401)
        self.assertIn('role="alert"', res.content.decode('utf-8'))

    @override_settings(DEBUG=True, SSO_UI_DEV_LOGIN=True)
    def test_accounts_templates_respect_anti_slop_guards(self):
        err_html = self.client.get(reverse('accounts:callback')).content.decode('utf-8')
        dev_html = self.client.get(reverse('accounts:dev_login')).content.decode('utf-8')
        login_html = self.client.get(reverse('accounts:login')).content.decode('utf-8')

        for html in (err_html, dev_html, login_html):
            for forbidden in ('from-purple-', 'to-pink-', 'z-[9999]', '✨', 'text-[', '—'):
                self.assertNotIn(forbidden, html)


class UserProfileTalentFieldsTests(TestCase):
    def test_ui_faculty_and_prodi_choices_cover_18_faculties(self):
        faculties = get_ui_faculty_choices()
        self.assertGreaterEqual(len(faculties), 18)
        self.assertIn('Fakultas Ilmu Komputer', faculties)
        prodi_map = get_study_programs_by_faculty()
        self.assertIn('Ilmu Komputer', prodi_map['Fakultas Ilmu Komputer'])

    def test_role_flags_exclude_admins_from_portfolios_and_collaboration(self):
        User = get_user_model()
        regular = sync_sso_user(CasUser(username='mhs.ui', nama='Mahasiswa UI', email='mhs.ui@ui.ac.id'))
        admin_user = User.objects.create_user(username='adm.ui', email='adm@ui.ac.id', password='x', is_staff=True)
        admin_profile = UserProfile.objects.create(
            user=admin_user,
            account_role=AccountRole.ADMIN,
            slug='should_clear',
        )

        self.assertTrue(regular.profile.is_regular_user)
        self.assertTrue(regular.profile.is_student)
        self.assertFalse(regular.profile.is_profile_complete)
        self.assertFalse(admin_profile.is_regular_user)
        self.assertFalse(admin_profile.is_student)
        self.assertTrue(admin_profile.is_admin_role)
        self.assertIsNone(admin_profile.slug)

    def test_static_available_hours_and_removed_numeric_reputation(self):
        user = sync_sso_user(CasUser(username='tirta.ui', nama='Tirta', email='tirta.ui@ui.ac.id'))
        profile = user.profile

        self.assertFalse(hasattr(profile, 's_rep'))
        self.assertFalse(hasattr(profile, 'review_count'))
        self.assertEqual(profile.weekly_available_hours, 10)
        self.assertFalse(hasattr(profile, 'effective_available_hours'))

    def test_login_page_displays_sso_disclaimer_and_organization_email_tab(self):
        response = self.client.get(reverse('accounts:login'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            'CampuMatch hanya dapat digunakan oleh Mahasiswa Universitas Indonesia yang memiliki akun SSO UI.',
        )
        self.assertContains(response, 'Email (Organisasi)')

    def test_slug_validation_and_blank_slug_uniqueness(self):
        u1 = sync_sso_user(CasUser(username='user.one', nama='User One', email='user.one@ui.ac.id'))
        u2 = sync_sso_user(CasUser(username='user.two', nama='User Two', email='user.two@ui.ac.id'))
        u1.profile.slug = ''
        u1.profile.save()
        u2.profile.slug = '   '
        u2.profile.save()
        u1.profile.refresh_from_db()
        u2.profile.refresh_from_db()
        self.assertIsNone(u1.profile.slug)
        self.assertIsNone(u2.profile.slug)

        u1.profile.slug = 'Tirta.01'
        u1.profile.full_clean()
        u1.profile.save()
        self.assertEqual(u1.profile.slug, 'tirta.01')

        for bad_slug in (
            'admin',
            'manage',
            'people',
            'community',
            'recruitments',
            'ab',
            'bad slug',
            '.bad',
            'bad.',
            'bad..slug',
        ):
            u2.profile.slug = bad_slug
            with self.assertRaises(ValidationError):
                u2.profile.full_clean()

        cleaned_links = validate_social_links(
            {'linkedin': 'https://linkedin.com/in/tirta', 'website': 'https://tirta.dev'}
        )
        self.assertEqual(
            cleaned_links,
            {'linkedin': 'https://linkedin.com/in/tirta', 'website': 'https://tirta.dev'},
        )
        for deprecated_key in ('github', 'behance', 'dribbble'):
            with self.assertRaises(ValidationError):
                validate_social_links({deprecated_key: 'https://example.com/u'})

    def test_is_profile_complete_requires_slug_and_allows_zero_hours(self):
        User = get_user_model()
        user = User.objects.create_user(username='andi.ui', email='andi@ui.ac.id')
        profile = UserProfile.objects.create(
            user=user,
            account_role=AccountRole.USER,
            display_name='Andi UI',
            slug='andi.ui',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            contact_email='andi@ui.ac.id',
            weekly_available_hours=0,
        )
        self.assertTrue(profile.is_profile_complete)

        for blank_slug in (None, '', '   '):
            profile.slug = blank_slug
            self.assertFalse(profile.is_profile_complete)

        profile.slug = 'andi.ui'
        for field_name in ('display_name', 'faculty', 'study_program', 'contact_email'):
            original = getattr(profile, field_name)
            setattr(profile, field_name, '   ')
            self.assertFalse(profile.is_profile_complete)
            setattr(profile, field_name, original)
        self.assertTrue(profile.is_profile_complete)


class ProfileCompleteRequiredDecoratorTests(TestCase):
    def setUp(self):
        from apps.accounts.decorators import profile_complete_required

        self.factory = RequestFactory()

        @profile_complete_required
        def dummy_view(request):
            return HttpResponse('ok')

        self.view = dummy_view
        User = get_user_model()
        self.no_profile_user = User.objects.create_user(username='nop.dec', email='nop@ui.ac.id')
        self.incomplete_user = User.objects.create_user(username='inc.dec', email='inc@ui.ac.id')
        UserProfile.objects.create(user=self.incomplete_user, account_role=AccountRole.USER, display_name='Inc')
        self.complete_user = User.objects.create_user(username='comp.dec', email='comp@ui.ac.id')
        UserProfile.objects.create(
            user=self.complete_user,
            account_role=AccountRole.USER,
            display_name='Comp',
            slug='comp.dec',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            contact_email='comp@ui.ac.id',
            weekly_available_hours=10,
        )
        self.admin_user = User.objects.create_user(username='adm.dec', email='adm@ui.ac.id', is_staff=True)
        UserProfile.objects.create(user=self.admin_user, account_role=AccountRole.ADMIN, display_name='Adm')
        self.superadmin_user = User.objects.create_user(
            username='sup.dec',
            email='sup@ui.ac.id',
            is_staff=True,
            is_superuser=True,
        )
        UserProfile.objects.create(user=self.superadmin_user, account_role=AccountRole.SUPER_ADMIN, display_name='Sup')

    def _prepare_request(self, user, *, hx: bool = False):
        headers = {'HTTP_HX_REQUEST': 'true'} if hx else {}
        request = self.factory.get('/portfolio/edit/', **headers)
        SessionMiddleware(lambda req: None).process_request(request)
        request.session.save()
        MessageMiddleware(lambda req: None).process_request(request)
        request.user = user
        return request

    def test_anonymous_redirects_to_login_and_admins_receive_403(self):
        from django.contrib.auth.models import AnonymousUser

        anon_req = self._prepare_request(AnonymousUser())
        anon_res = self.view(anon_req)
        self.assertEqual(anon_res.status_code, 302)
        self.assertIn('/accounts/login/?next=/portfolio/edit/', anon_res['Location'])

        for actor in (self.admin_user, self.superadmin_user):
            res = self.view(self._prepare_request(actor))
            self.assertEqual(res.status_code, 403)

    def test_incomplete_and_missing_profile_redirect_or_return_hx_redirect(self):
        for actor in (self.no_profile_user, self.incomplete_user):
            req = self._prepare_request(actor)
            res = self.view(req)
            self.assertEqual(res.status_code, 302)
            self.assertEqual(res['Location'], reverse('talents:profile_edit'))
            queued = [m.message for m in get_messages(req)]
            self.assertTrue(any('Lengkapi profilmu terlebih dahulu' in msg for msg in queued))

        hx_req = self._prepare_request(self.incomplete_user, hx=True)
        hx_res = self.view(hx_req)
        self.assertEqual(hx_res.status_code, 200)
        self.assertEqual(hx_res['HX-Redirect'], reverse('talents:profile_edit'))

    def test_complete_user_allowed(self):
        res = self.view(self._prepare_request(self.complete_user))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.content, b'ok')
