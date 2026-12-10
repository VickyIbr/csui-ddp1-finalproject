import json
import os
import re
import tempfile
from decimal import Decimal
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.staticfiles.storage import staticfiles_storage
from django.core.files.storage import storages
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.functional import empty

from apps.accounts.cas import CasUser
from apps.accounts.models import AccountRole, UserProfile
from apps.accounts.services import authenticate_internal_admin, sync_sso_user
from apps.core.context_processors import campumatch_globals
from apps.core.models import Announcement, Notification, NotificationType, SiteConfig
from apps.core.notifications import notify_user
from apps.portfolio.models import PortfolioMode, PortfolioPage
from apps.projects.models import (
    Project,
    ProjectApplication,
    ProjectRole,
    ProjectState,
)
from apps.talents.models import Skill
from config.settings import _env_bool, _env_list, _load_dotenv


class SettingsEnvHelpersTests(SimpleTestCase):
    def test_load_dotenv_reads_values_and_preserves_existing_env(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            missing_file = Path(tmp_dir) / 'missing.env'
            _load_dotenv(missing_file)

            env_file = Path(tmp_dir) / '.env'
            env_file.write_text(
                '# comment line\n'
                '\n'
                'INVALID_LINE_WITHOUT_EQUALS\n'
                'NEW_VAR=hello=world\n'
                'QUOTED_VAR="quoted value"\n'
                'EXISTING_VAR=from_file\n',
                encoding='utf-8',
            )

            with patch.dict(os.environ, {'EXISTING_VAR': 'already_set'}, clear=False):
                os.environ.pop('NEW_VAR', None)
                os.environ.pop('QUOTED_VAR', None)

                _load_dotenv(env_file)

                self.assertEqual(os.environ['NEW_VAR'], 'hello=world')
                self.assertEqual(os.environ['QUOTED_VAR'], 'quoted value')
                self.assertEqual(os.environ['EXISTING_VAR'], 'already_set')

    def test_env_bool_parses_false_and_true_values(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('TEST_BOOL', None)
            self.assertTrue(_env_bool('TEST_BOOL', default=True))
            self.assertFalse(_env_bool('TEST_BOOL', default=False))

        for truthy in ('True', 'true', '1', 'yes', 'on'):
            with patch.dict(os.environ, {'TEST_BOOL': truthy}, clear=False):
                self.assertTrue(_env_bool('TEST_BOOL', default=False))

        for falsy in ('False', 'false', '0', 'no', 'off'):
            with patch.dict(os.environ, {'TEST_BOOL': falsy}, clear=False):
                self.assertFalse(_env_bool('TEST_BOOL', default=True))

    def test_env_list_trims_whitespace_and_ignores_empty(self):
        with patch.dict(os.environ, {'TEST_LIST': '127.0.0.1, localhost , , example.com '}, clear=False):
            self.assertEqual(_env_list('TEST_LIST'), ['127.0.0.1', 'localhost', 'example.com'])


class LandingPageTests(TestCase):
    def test_landing_page_status_and_templates(self):
        url = reverse('core:landing')
        self.assertEqual(url, '/')

        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'core/landing.html')
        self.assertTemplateUsed(response, 'base.html')
        self.assertTemplateUsed(response, 'partials/navbar.html')
        self.assertTemplateUsed(response, 'partials/footer.html')

    def test_landing_page_includes_modern_monolith_assets_and_csrf(self):
        response = self.client.get(reverse('core:landing'))
        html = response.content.decode('utf-8')

        self.assertIn('/static/css/tailwind.css', html)
        self.assertIn('htmx.org@2.0.4', html)
        self.assertIn('alpinejs@3.14.9', html)
        self.assertIn('X-CSRFToken', html)
        self.assertIn('Plus+Jakarta+Sans', html)
        self.assertIn('DM+Sans', html)
        self.assertIn('Roboto+Mono', html)
        self.assertIn('cm-dot-grid', html)

    def test_landing_page_brand_sections_and_v2_navigation(self):
        response = self.client.get(reverse('core:landing'))
        html = response.content.decode('utf-8')

        for expected in (
            'CampuMatch',
            'Beranda',
            'Rekrutmen',
            'Komunitas',
            '/recruitments/',
            '/community/',
            '/accounts/login/',
            ':aria-expanded',
        ):
            self.assertIn(expected, html)
        self.assertNotIn('data-scroll-target', html)
        self.assertNotIn('href="#"', html)
        self.assertNotIn('Masuk dengan SSO UI', html)
        self.assertNotIn('Masuk SSO UI', html)
        self.assertNotIn('cm-text-shine', html)
        self.assertNotIn('href="#fitur"', html)
        self.assertNotIn('href="#cara-kerja"', html)
        self.assertNotIn('/notifications/', html)
        self.assertEqual(self.client.get('/people/').status_code, 404)
        self.assertEqual(self.client.get('/projects/').status_code, 404)

    def test_landing_page_shows_role_dropdown_and_logout_when_authenticated(self):
        campus_user = sync_sso_user(
            CasUser(
                username='budi.santoso',
                nama='Budi Santoso',
                email='budi.santoso@ui.ac.id',
            )
        )
        User = get_user_model()
        admin_user = User.objects.create_user(username='citra.admin', email='citra@ui.ac.id', password='x', is_staff=True)
        UserProfile.objects.create(user=admin_user, account_role=AccountRole.ADMIN, display_name='Citra Admin')

        self.client.force_login(campus_user)
        incomplete_html = self.client.get(reverse('core:landing')).content.decode('utf-8')
        self.assertIn('Budi Santoso', incomplete_html)
        self.assertIn('/notifications/', incomplete_html)
        self.assertIn('aria-label="Menu akun Budi Santoso"', incomplete_html)
        self.assertIn('/talents/edit/', incomplete_html)
        self.assertNotIn('href="/portfolio/edit/"', incomplete_html)
        self.assertNotIn('href="/recruitments/my-recruitment/"', incomplete_html)
        self.assertIn('aria-disabled="true"', incomplete_html)
        self.assertIn('/accounts/logout/', incomplete_html)
        self.assertNotIn('/@budi.santoso/', incomplete_html)
        # Global incomplete profile reminder banner was removed across pages
        recruit_html = self.client.get(reverse('projects:list')).content.decode('utf-8')
        self.assertNotIn('Lengkapi profilmu (Fakultas, Program Studi, Email Kontak, dan Jam Luang)', recruit_html)

        campus_user.profile.faculty = 'Fakultas Ilmu Komputer'
        campus_user.profile.study_program = 'Ilmu Komputer'
        campus_user.profile.save(update_fields=['faculty', 'study_program'])
        user_html = self.client.get(reverse('core:landing')).content.decode('utf-8')
        self.assertIn('/portfolio/edit/', user_html)
        self.assertIn('/recruitments/my-recruitment/', user_html)
        self.assertNotIn('aria-disabled="true"', user_html)

        self.client.force_login(admin_user)
        admin_html = self.client.get(reverse('core:landing')).content.decode('utf-8')
        self.assertIn('Citra Admin', admin_html)
        self.assertIn('/notifications/', admin_html)
        self.assertIn('/manage/', admin_html)
        self.assertIn('/accounts/logout/', admin_html)
        self.assertNotIn('/portfolio/edit/', admin_html)

    @override_settings(DEBUG=True, SSO_UI_DEV_LOGIN=True)
    def test_landing_page_respects_design_token_and_contrast_guards(self):
        landing_html = self.client.get(reverse('core:landing')).content.decode('utf-8')
        callback_html = self.client.get(reverse('accounts:callback')).content.decode('utf-8')
        dev_html = self.client.get(reverse('accounts:dev_login')).content.decode('utf-8')
        login_html = self.client.get(reverse('accounts:login')).content.decode('utf-8')

        for forbidden in ('from-purple-', 'to-pink-', 'z-[9999]', 'text-[', 'blur-2xl'):
            self.assertNotIn(forbidden, landing_html)

        bad_hover_pair = re.compile(r'class="[^"]*\bbg-primary\b[^"]*\bhover:bg-secondary\b[^"]*"')
        for html in (landing_html, login_html, callback_html, dev_html):
            self.assertIsNone(bad_hover_pair.search(html))

    def test_all_templates_respect_v2_antislop_guards(self):
        templates_dir = settings.BASE_DIR / 'templates'
        anda_re = re.compile(r'\bAnda\b')
        for path in templates_dir.rglob('*.html'):
            content = path.read_text(encoding='utf-8')
            for forbidden in ('from-purple-', 'to-pink-', 'z-[9999]', '✨', '🚀', 'text-[', 'href="#"', '—', '(CRUD)', 'S_rep', '(nh3)'):
                self.assertNotIn(forbidden, content, msg=f'Forbidden token {forbidden!r} in {path}')
            self.assertIsNone(anda_re.search(content), msg=f'Found formal "Anda" in {path}')

            if path.name not in {'login.html', 'dev_login.html'}:
                self.assertNotIn('SSO UI', content, msg=f'Found SSO UI copy outside login in {path}')

            lines = content.splitlines()
            for idx, line in enumerate(lines):
                if 'font-heading' in line:
                    window = lines[max(0, idx - 4) : idx]
                    for prev in window:
                        self.assertNotIn(
                            'font-mono',
                            prev,
                            msg=f'Found font-mono eyebrow directly above font-heading in {path}:{idx + 1}',
                        )

        for hidden_rep in (
            templates_dir / 'portfolio' / 'public_profile.html',
            templates_dir / 'talents' / 'partials' / 'community_results.html',
            templates_dir / 'accounts' / 'profile.html',
        ):
            self.assertNotIn('Reputasi', hidden_rep.read_text(encoding='utf-8'))

        login_tpl = (templates_dir / 'accounts' / 'login.html').read_text(encoding='utf-8')
        for forbidden_login in (
            'Admin Internal',
            'Pilih jalur masuk sesuai peranmu di kampus.',
            'Gunakan akun SSO UI milikmu',
        ):
            self.assertNotIn(forbidden_login, login_tpl)


class LandingPageContextTests(TestCase):
    def test_landing_context_exposes_only_safe_aggregates_and_no_pii(self):
        initiator = sync_sso_user(
            CasUser(
                username='secret.initiator',
                nama='Secret Initiator',
                email='secret@ui.ac.id',
            )
        )
        Project.objects.create(
            initiator=initiator,
            title='Confidential Draft Idea',
            problem_statement='Draft only',
            target_output='Prototype',
            state=ProjectState.DRAFT,
        )
        Project.objects.create(
            initiator=initiator,
            title='Open Cross Faculty Team',
            problem_statement='Open recruitment',
            target_output='MVP',
            state=ProjectState.OPEN_RECRUITMENT,
        )
        Skill.objects.create(name='Django', is_verified=True)
        Skill.objects.create(name='Figma', is_verified=True)

        response = self.client.get(reverse('core:landing'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['open_projects_count'], 1)
        self.assertEqual(response.context['canonical_skills_count'], 2)
        self.assertEqual(response.context['faculty_count'], 18)
        self.assertIsNone(response.context['user_profile'])
        self.assertFalse(response.context['is_student_user'])

        html = response.content.decode('utf-8')
        for private_value in (
            'secret.initiator',
            'Secret Initiator',
            'secret@ui.ac.id',
            'Confidential Draft Idea',
        ):
            self.assertNotIn(private_value, html)

    def test_landing_context_handles_regular_user_admin_and_superuser_without_profile(self):
        regular = sync_sso_user(
            CasUser(
                username='student.ui',
                nama='Student UI',
                email='student.ui@ui.ac.id',
            )
        )
        self.client.force_login(regular)
        student_res = self.client.get(reverse('core:landing'))
        self.assertEqual(student_res.status_code, 200)
        self.assertEqual(student_res.context['user_profile'], regular.profile)
        self.assertTrue(student_res.context['is_student_user'])

        User = get_user_model()
        admin_u = User.objects.create_user(username='admin.landing2', email='adm2@ui.ac.id', password='x', is_staff=True)
        UserProfile.objects.create(user=admin_u, account_role=AccountRole.ADMIN, display_name='Admin 2')
        self.client.force_login(admin_u)
        admin_prof_res = self.client.get(reverse('core:landing'))
        self.assertEqual(admin_prof_res.status_code, 200)
        self.assertFalse(admin_prof_res.context['is_student_user'])

        superuser = User.objects.create_superuser(username='admin.ui', email='admin@ui.ac.id', password='x')
        self.client.force_login(superuser)
        admin_res = self.client.get(reverse('core:landing'))
        self.assertEqual(admin_res.status_code, 200)
        self.assertIsNone(admin_res.context['user_profile'])
        self.assertFalse(admin_res.context['is_student_user'])


class CampuMatchEndToEndFlowTests(TestCase):
    def test_cross_faculty_project_lifecycle_execution_review_and_public_portfolio(self):
        call_command('seed_skills')

        initiator = sync_sso_user(
            CasUser(
                username='e2e.init',
                nama='Inisiator Fasilkom',
                email='e2e.init@ui.ac.id',
            )
        )
        contributor = sync_sso_user(
            CasUser(
                username='e2e.feb',
                nama='Kontributor FEB',
                email='e2e.feb@ui.ac.id',
            )
        )

        # 1. Both complete mandatory profile (slug, contact_email, faculty, study_program, hours)
        self.client.force_login(initiator)
        self.client.post(
            reverse('talents:profile_edit'),
            {
                'slug': 'e2e.init',
                'contact_email': 'e2e.init@ui.ac.id',
                'faculty': 'Fakultas Ilmu Komputer',
                'study_program': 'Ilmu Komputer',
                'weekly_available_hours': 15,
                'avatar_mode': 'ILLUSTRATION',
                'avatar_style': 'notionists',
            },
        )

        # 2. Contributor completes mandatory profile with custom username, adds Key Skill & PortfolioProject
        self.client.force_login(contributor)
        self.client.post(
            reverse('talents:profile_edit'),
            {
                'slug': 'kontributor.feb',
                'contact_email': 'e2e.feb@ui.ac.id',
                'faculty': 'Fakultas Ekonomi & Bisnis',
                'study_program': 'Manajemen',
                'weekly_available_hours': 15,
                'availability_notes': 'Banyak waktu di Selasa & Jumat',
                'avatar_mode': 'ILLUSTRATION',
                'avatar_style': 'lorelei',
            },
        )
        self.client.post(
            reverse('portfolio:identity_update'),
            {
                'headline': 'Analisis Bisnis & Strategi',
                'bio': 'Fokus riset dan produk lintas fakultas.',
                'linkedin': 'kontributor-feb',
            },
        )
        self.client.post(
            reverse('portfolio:project_add'),
            {
                'title': 'Kajian Pasar UMKM Depok',
                'role_title': 'Lead Analyst',
                'start_month': '2026-01',
                'end_month': '2026-03',
                'description': 'Riset lapangan 40 pelaku UMKM.',
            },
        )
        skill_res = self.client.post(
            reverse('talents:skill_add'),
            {
                'skill_name': 'Python',
            },
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(skill_res.status_code, 200)

        # 3. Initiator creates charter with free-text category, adds role (max 3 skills), and publishes
        self.client.force_login(initiator)
        self.client.post(
            reverse('projects:create'),
            {
                'title': 'Platform Riset E2E UI',
                'category': 'Riset Lintas Disiplin',
                'problem_statement': 'Integrasi data riset lintas fakultas.',
                'target_output': 'Laporan & Prototipe Web',
            },
        )
        project = Project.objects.get(title='Platform Riset E2E UI')
        self.client.post(
            reverse('projects:role_add', args=[project.id]),
            {
                'title': 'Business & Data Analyst',
                'slots': 2,
                'min_hours_per_week': 6,
                'skills_input': 'Python',
            },
        )
        role = ProjectRole.objects.get(project=project)
        self.client.post(reverse('projects:transition', args=[project.id]), {'action': 'publish'})

        # 4. Matching scores contributor; contributor applies -> initiator accepts -> closes recruitment
        matches_res = self.client.get(reverse('projects:role_matches', args=[role.id]))
        self.assertEqual(matches_res.status_code, 200)
        self.assertContains(matches_res, 'Kontributor FEB')

        self.client.force_login(contributor)
        self.client.post(reverse('projects:apply', args=[role.id]), {'pitch': 'Siap bantu analisis.'})
        application = ProjectApplication.objects.get(role=role, applicant=contributor)

        self.client.force_login(initiator)
        self.client.post(
            reverse('projects:decide_application', args=[application.id]),
            {'decision': 'accept'},
        )
        self.client.post(reverse('projects:transition', args=[project.id]), {'action': 'close'})
        project.refresh_from_db()
        self.assertEqual(project.state, ProjectState.CLOSED_RECRUITMENT)

        self.client.force_login(contributor)
        contributor.profile.refresh_from_db()
        self.assertEqual(contributor.profile.weekly_available_hours, 15)

        # 5. Closed recruitment locks edits & role additions; reopen unlocks; complete enables unbounded Direct Publish peer review
        self.assertEqual(self.client.get(f'/execution/{project.id}/').status_code, 404)
        self.client.force_login(initiator)
        self.assertEqual(self.client.get(reverse('projects:edit', args=[project.id])).status_code, 403)
        self.assertEqual(
            self.client.post(
                reverse('projects:role_add', args=[project.id]),
                {'title': 'Locked Role', 'slots': 1, 'min_hours_per_week': 5},
            ).status_code,
            403,
        )

        self.client.post(reverse('projects:transition', args=[project.id]), {'action': 'reopen'})
        self.client.post(reverse('projects:transition', args=[project.id]), {'action': 'complete'})
        project.refresh_from_db()
        self.assertEqual(project.state, ProjectState.COMPLETED)

        reviews_res = self.client.get(f"{reverse('projects:detail', args=[project.id])}?section=reviews")
        self.assertEqual(reviews_res.status_code, 200)
        reviews_html = reviews_res.content.decode('utf-8')

        self.client.post(
            reverse('projects:peer_review_submit', args=[project.id]),
            {
                'reviewee_id': contributor.id,
                'comment': 'Analisis data mendalam dan komunikasi lintas fakultas sangat baik.',
            },
        )
        self.client.force_login(contributor)
        self.client.post(
            reverse('projects:peer_review_submit', args=[project.id]),
            {
                'reviewee_id': initiator.id,
                'comment': 'Kepemimpinan proyek sangat terstruktur dan selalu responsif.',
            },
        )

        contributor.profile.refresh_from_db()
        self.assertEqual(contributor.profile.weekly_available_hours, 15)

        editor_html = self.client.get(reverse('portfolio:editor')).content.decode('utf-8')
        self.client.logout()

        # 6. Anonymous public /community/ and /@kontributor.feb/ render unified projects & revealed peer review (zero jam/mgg, zero S_rep/contact_email)
        community_res = self.client.get(reverse('community'))
        self.assertEqual(community_res.status_code, 200)
        self.assertContains(community_res, '@kontributor.feb')
        self.assertContains(community_res, 'Kunjungi')
        self.assertNotContains(community_res, 'jam/mgg')

        pub_res = self.client.get(reverse('public_profile', args=['kontributor.feb']))
        self.assertEqual(pub_res.status_code, 200)
        pub_html = pub_res.content.decode('utf-8')
        self.assertIn('Kajian Pasar UMKM Depok', pub_html)
        self.assertIn('Platform Riset E2E UI', pub_html)
        self.assertIn('Analisis data mendalam dan komunikasi lintas fakultas sangat baik.', pub_html)
        self.assertNotIn('Reputasi', pub_html)
        self.assertNotIn('e2e.feb@ui.ac.id', pub_html)

        bad_hover_pair = re.compile(r'class="[^"]*\bbg-primary\b[^"]*\bhover:bg-secondary\b[^"]*"')
        for html in (reviews_html, editor_html, pub_html):
            for forbidden in ('from-purple-', 'to-pink-', 'z-[9999]', '✨', 'text-[', '—'):
                self.assertNotIn(forbidden, html)
            self.assertIsNone(bad_hover_pair.search(html))
            self.assertIn('min-h-11', html)
            self.assertIn('cursor-pointer', html)


class LogoIntegrationTests(TestCase):
    @override_settings(DEBUG=True, SSO_UI_DEV_LOGIN=True)
    def test_favicon_static_asset_exists_and_is_linked_on_public_and_auth_routes(self):
        svg_path = settings.BASE_DIR / 'static' / 'images' / 'campumatch-logo.svg'
        self.assertTrue(svg_path.is_file())
        svg_text = svg_path.read_text(encoding='utf-8')
        self.assertIn('aria-label="CampuMatch"', svg_text)
        self.assertNotIn('Campus Match', svg_text)
        self.assertNotIn('<style', svg_text)

        user = sync_sso_user(
            CasUser(
                username='logo.user',
                nama='Logo User',
                email='logo.user@ui.ac.id',
            )
        )
        user.profile.slug = 'logo_user'
        user.profile.save(update_fields=['slug'])

        expected_icon_link = '<link rel="icon" type="image/svg+xml" href="/static/images/campumatch-logo.svg">'

        for route in (
            reverse('core:landing'),
            reverse('accounts:dev_login'),
            reverse('public_profile', args=['logo_user']),
        ):
            res = self.client.get(route)
            self.assertEqual(res.status_code, 200)
            self.assertIn(expected_icon_link, res.content.decode('utf-8'))

        self.client.force_login(user)
        profile_res = self.client.get(reverse('talents:profile_edit'))
        self.assertEqual(profile_res.status_code, 200)
        self.assertIn(expected_icon_link, profile_res.content.decode('utf-8'))

    def test_navbar_and_footer_render_scoped_inline_svg_without_duplicate_ids(self):
        response = self.client.get(reverse('core:landing'))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode('utf-8')

        ids = re.findall(r'\bid="([^"]+)"', html)
        self.assertEqual(len(ids), len(set(ids)))

        for scoped_id in (
            'cm-nav-path',
            'cm-nav-grad',
            'cm-nav-halftone-mask',
            'cm-nav-dots',
            'cm-footer-path',
            'cm-footer-grad',
            'cm-footer-halftone-mask',
            'cm-footer-dots',
        ):
            self.assertIn(scoped_id, ids)

        self.assertIn('width="28"', html)
        self.assertIn('height="28"', html)
        self.assertIn('width="32"', html)
        self.assertIn('height="32"', html)
        self.assertIn('aria-hidden="true"', html)
        self.assertIn('hover:text-accent', html)
        self.assertNotIn('hover:text-primary-press', html)
        self.assertIsNone(re.search(r'<svg\b[^>]*>.*?<style\b', html, re.DOTALL))

    def test_compiled_tailwind_includes_logo_trace_and_reduced_motion(self):
        css_path = settings.BASE_DIR / 'static' / 'css' / 'tailwind.css'
        self.assertTrue(css_path.is_file())
        css_text = css_path.read_text(encoding='utf-8')
        for token in (
            '.cm-brand-trigger',
            '.cm-logo-stroke',
            'cm-trace',
            '.cm-soft-gradient-panel',
            '.cm-landing-dots',
            'prefers-reduced-motion',
        ):
            self.assertIn(token, css_text)

    def test_raw_portfolio_route_soft_disabled_and_logo_absent(self):
        user = sync_sso_user(
            CasUser(
                username='raw.logo',
                nama='Raw Logo',
                email='raw.logo@ui.ac.id',
            )
        )
        user.profile.slug = 'raw_logo'
        user.profile.save(update_fields=['slug'])
        PortfolioPage.objects.create(
            user=user,
            mode=PortfolioMode.CUSTOM_HTML,
            raw_html='<h1>Portofolio</h1>',
            sanitized_html='<h1>Portofolio</h1>',
        )

        res = self.client.get(reverse('portfolio:raw', args=['raw_logo']))
        self.assertEqual(res.status_code, 404)


class AnnouncementDirectoryTests(TestCase):
    def test_announcements_sorted_newest_first_and_consistent_header(self):
        now = timezone.now()
        Announcement.objects.create(
            title='Pengumuman Lama',
            content='Isi pengumuman lama.',
            is_published=True,
            published_at=now - timedelta(days=3),
        )
        Announcement.objects.create(
            title='Pengumuman Terbaru',
            content='Isi pengumuman terbaru.',
            is_published=True,
            published_at=now,
        )
        res = self.client.get(reverse('core:announcement_list'))
        self.assertEqual(res.status_code, 200)
        ordered_titles = [a.title for a in res.context['announcements']]
        self.assertEqual(ordered_titles, ['Pengumuman Terbaru', 'Pengumuman Lama'])
        self.assertIn('max-w-6xl', res.content.decode('utf-8'))


class SeedProductionCommandTests(TestCase):
    def test_seed_production_is_idempotent_and_provisions_superadmin(self):
        out_first = StringIO()
        call_command(
            'seed_production',
            superadmin_email='super@example.com',
            superadmin_password='ChangeMe123!',
            stdout=out_first,
        )
        out_second = StringIO()
        call_command(
            'seed_production',
            superadmin_email='super@example.com',
            superadmin_password='ChangeMe123!',
            stdout=out_second,
        )

        self.assertEqual(Skill.objects.count(), 32)
        self.assertEqual(SiteConfig.objects.count(), 1)
        self.assertTrue(SiteConfig.get_solo().announcements_enabled)
        self.assertEqual(Announcement.objects.filter(slug='selamat-datang-di-campumatch').count(), 1)
        self.assertNotIn('ChangeMe123!', out_first.getvalue())
        self.assertNotIn('ChangeMe123!', out_second.getvalue())

        User = get_user_model()
        admin_user = User.objects.get(email='super@example.com')
        self.assertTrue(admin_user.is_staff)
        self.assertTrue(admin_user.is_superuser)
        self.assertEqual(admin_user.profile.account_role, AccountRole.SUPER_ADMIN)
        self.assertIsNone(admin_user.profile.slug)

        authed_user, err = authenticate_internal_admin(None, 'super@example.com', 'ChangeMe123!')
        self.assertEqual(err, '')
        self.assertEqual(authed_user.pk, admin_user.pk)

        self.client.force_login(admin_user)
        manage_res = self.client.get(reverse('manage:dashboard'))
        self.assertEqual(manage_res.status_code, 200)

    def test_seed_production_rejects_partial_superadmin_credentials(self):
        with self.assertRaises(CommandError):
            call_command(
                'seed_production',
                superadmin_email='super@example.com',
                stdout=StringIO(),
            )


class NotificationFlowTests(TestCase):
    def setUp(self):
        self.user_a = sync_sso_user(
            CasUser(username='notif.a', nama='Notif A', email='notif.a@ui.ac.id')
        )
        self.user_b = sync_sso_user(
            CasUser(username='notif.b', nama='Notif B', email='notif.b@ui.ac.id')
        )

    def test_notifications_require_login_and_enforce_owner_isolation(self):
        anon_res = self.client.get(reverse('core:notification_list'))
        self.assertEqual(anon_res.status_code, 302)
        self.assertIn('/accounts/login/', anon_res['Location'])

        notif_a = notify_user(
            self.user_a,
            NotificationType.APPLICATION_NEW,
            'Lamaran Baru Masuk',
            body='Ada kandidat baru.',
            target_url='/recruitments/',
        )
        notif_b = notify_user(
            self.user_b,
            NotificationType.INVITATION_NEW,
            'Undangan Baru',
            body='Kamu diundang.',
            target_url='/recruitments/my-recruitment/',
        )

        # User B cannot mark User A's notification read (IDOR -> 404)
        self.client.force_login(self.user_b)
        idor_res = self.client.post(reverse('core:notification_read', args=[notif_a.id]))
        self.assertEqual(idor_res.status_code, 404)
        notif_a.refresh_from_db()
        self.assertFalse(notif_a.is_read)

        # User A reads list, marks single read -> redirects to target_url, then marks all read
        self.client.force_login(self.user_a)
        list_res = self.client.get(reverse('core:notification_list'))
        self.assertEqual(list_res.status_code, 200)
        self.assertContains(list_res, 'Lamaran Baru Masuk')
        self.assertNotContains(list_res, 'Undangan Baru')

        read_res = self.client.post(reverse('core:notification_read', args=[notif_a.id]))
        self.assertRedirects(read_res, '/recruitments/', fetch_redirect_response=False)
        notif_a.refresh_from_db()
        self.assertTrue(notif_a.is_read)

        notif_a2 = notify_user(self.user_a, NotificationType.BROADCAST, 'Info Kampus')
        read_all_res = self.client.post(reverse('core:notification_read_all'))
        self.assertRedirects(read_all_res, reverse('core:notification_list'))
        notif_a2.refresh_from_db()
        self.assertTrue(notif_a2.is_read)
        notif_b.refresh_from_db()
        self.assertFalse(notif_b.is_read)


class ProfileGateContextProcessorTests(TestCase):
    def test_context_processor_marks_missing_profile_regular_user_as_incomplete(self):
        User = get_user_model()
        factory = RequestFactory()

        no_profile_user = User.objects.create_user(username='noprofile.ui', email='np@ui.ac.id')
        incomplete_user = User.objects.create_user(username='incomp.ui', email='inc@ui.ac.id')
        UserProfile.objects.create(user=incomplete_user, account_role=AccountRole.USER, display_name='Incomp')
        complete_user = User.objects.create_user(username='comp.ui', email='comp@ui.ac.id')
        UserProfile.objects.create(
            user=complete_user,
            account_role=AccountRole.USER,
            display_name='Comp User',
            slug='comp.ui',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            contact_email='comp@ui.ac.id',
            weekly_available_hours=10,
        )
        admin_user = User.objects.create_user(username='adm.ctx', email='adm@ui.ac.id', is_staff=True)
        UserProfile.objects.create(user=admin_user, account_role=AccountRole.ADMIN, display_name='Admin Ctx')

        req_np = factory.get('/')
        req_np.user = no_profile_user
        ctx_np = campumatch_globals(req_np)
        self.assertTrue(ctx_np['viewer_is_regular_user'])
        self.assertTrue(ctx_np['viewer_needs_profile_completion'])
        self.assertFalse(ctx_np['viewer_is_admin'])

        req_inc = factory.get('/')
        req_inc.user = incomplete_user
        ctx_inc = campumatch_globals(req_inc)
        self.assertTrue(ctx_inc['viewer_is_regular_user'])
        self.assertTrue(ctx_inc['viewer_needs_profile_completion'])

        req_comp = factory.get('/')
        req_comp.user = complete_user
        ctx_comp = campumatch_globals(req_comp)
        self.assertTrue(ctx_comp['viewer_is_regular_user'])
        self.assertFalse(ctx_comp['viewer_needs_profile_completion'])

        req_adm = factory.get('/')
        req_adm.user = admin_user
        ctx_adm = campumatch_globals(req_adm)
        self.assertTrue(ctx_adm['viewer_is_admin'])
        self.assertFalse(ctx_adm['viewer_is_regular_user'])
        self.assertFalse(ctx_adm['viewer_needs_profile_completion'])

    def test_dashboard_shell_locks_non_profile_nav_and_shows_closable_warning_modal(self):
        User = get_user_model()
        incomplete_user = User.objects.create_user(username='inc.dash', email='inc.dash@ui.ac.id')
        UserProfile.objects.create(
            user=incomplete_user,
            account_role=AccountRole.USER,
            display_name='Inc Dash',
            slug='inc.dash',
        )
        complete_user = User.objects.create_user(username='comp.dash', email='comp.dash@ui.ac.id')
        UserProfile.objects.create(
            user=complete_user,
            account_role=AccountRole.USER,
            display_name='Comp Dash',
            slug='comp.dash',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            contact_email='comp.dash@ui.ac.id',
            weekly_available_hours=10,
        )

        self.client.force_login(incomplete_user)
        comm_html = self.client.get(reverse('community')).content.decode('utf-8')
        self.assertNotIn(
            'Lengkapi profilmu (Fakultas, Program Studi, Email Kontak, dan Jam Luang)',
            comm_html,
        )

        dash_res = self.client.get(reverse('talents:profile_edit'))
        self.assertEqual(dash_res.status_code, 200)
        dash_html = dash_res.content.decode('utf-8')
        sidebar_html = dash_html.split('aria-label="Navigasi Dashboard Pengguna"', 1)[1].split('</aside>', 1)[0]
        for label in ('Profil', 'Portofolio', 'Rekrutmen Saya', 'Beri Feedback', 'Minta Bantuan'):
            self.assertIn(label, sidebar_html)
        for locked_href in (
            'href="/portfolio/edit/"',
            'href="/recruitments/my-recruitment/"',
            'href="/support/feedback/"',
            'href="/support/help/"',
            '/@inc.dash/',
        ):
            self.assertNotIn(locked_href, sidebar_html)
        self.assertIn('aria-disabled="true"', sidebar_html)
        self.assertIn('cursor-not-allowed', sidebar_html)
        self.assertIn('Lengkapi profil terlebih dahulu untuk membuka menu ini.', sidebar_html)
        self.assertIn('Lengkapi Profilmu Terlebih Dahulu', dash_html)
        self.assertIn('role="dialog"', dash_html)

        self.client.force_login(complete_user)
        unlocked_html = self.client.get(reverse('talents:profile_edit')).content.decode('utf-8')
        unlocked_sidebar = unlocked_html.split('aria-label="Navigasi Dashboard Pengguna"', 1)[1].split('</aside>', 1)[0]
        for active_href in (
            'href="/portfolio/edit/"',
            'href="/recruitments/my-recruitment/"',
            'href="/support/feedback/"',
            'href="/support/help/"',
            '/@comp.dash/',
        ):
            self.assertIn(active_href, unlocked_sidebar)
        self.assertNotIn('Lengkapi Profilmu Terlebih Dahulu', unlocked_html)
        self.assertNotIn('aria-disabled="true"', unlocked_sidebar)


class StaticCacheBustingTests(TestCase):
    def test_hero_grid_source_and_compiled_css_include_rgba_fallback(self):
        input_css = (settings.BASE_DIR / 'tailwind' / 'input.css').read_text(encoding='utf-8')
        self.assertIn('rgba(148, 163, 184, 0.22)', input_css)
        self.assertIn(
            'color-mix(in srgb, var(--border, #e5e7eb) 65%, transparent)',
            input_css,
        )
        self.assertLess(
            input_css.index('rgba(148, 163, 184, 0.22)'),
            input_css.index('color-mix(in srgb, var(--border, #e5e7eb) 65%, transparent)'),
        )

        compiled_css = (settings.BASE_DIR / 'static' / 'css' / 'tailwind.css').read_text(encoding='utf-8')
        self.assertIn('.cm-hero-grid', compiled_css)
        self.assertIn('#94a3b838', compiled_css)
        self.assertIn('color-mix(in srgb, var(--border,#e5e7eb) 65%, transparent)', compiled_css)

    def test_studio_template_uses_static_tag_without_manual_query_string(self):
        studio_tpl = (settings.BASE_DIR / 'templates' / 'portfolio' / 'studio.html').read_text(encoding='utf-8')
        self.assertIn("{% static 'js/portfolio_studio.js' %}", studio_tpl)
        self.assertNotIn("portfolio_studio.js' %}?v=", studio_tpl)

    def test_collectstatic_and_production_render_use_hashed_static_urls(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            prod_storages = {
                **settings.STORAGES,
                'staticfiles': {
                    'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
                },
            }
            with override_settings(DEBUG=False, STATIC_ROOT=tmp_dir, STORAGES=prod_storages):
                try:
                    call_command('collectstatic', '--noinput', verbosity=0)

                    manifest_path = Path(tmp_dir) / 'staticfiles.json'
                    self.assertTrue(manifest_path.is_file())
                    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
                    paths = manifest.get('paths', {})
                    for asset in (
                        'css/tailwind.css',
                        'images/campumatch-logo.svg',
                        'images/landing-image.png',
                        'js/portfolio_studio.js',
                    ):
                        self.assertIn(asset, paths)
                        self.assertRegex(paths[asset], r'\.[0-9a-f]{12}\.')

                    storages._backends.pop('staticfiles', None)
                    staticfiles_storage._wrapped = empty

                    res = self.client.get(reverse('core:landing'))
                    self.assertEqual(res.status_code, 200)
                    html = res.content.decode('utf-8')

                    hashed_css = paths['css/tailwind.css']
                    hashed_logo = paths['images/campumatch-logo.svg']
                    hashed_hero_img = paths['images/landing-image.png']

                    self.assertRegex(hashed_css, r'^css/tailwind\.[0-9a-f]{12}\.css$')
                    self.assertIn(f'<link rel="preload" href="/static/{hashed_css}" as="style">', html)
                    self.assertIn(f'<link rel="stylesheet" href="/static/{hashed_css}">', html)
                    self.assertIn(f'<link rel="icon" type="image/svg+xml" href="/static/{hashed_logo}">', html)
                    self.assertIn(f'/static/{hashed_hero_img}', html)
                finally:
                    storages._backends.pop('staticfiles', None)
                    staticfiles_storage._wrapped = empty


