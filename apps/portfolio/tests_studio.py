import json

from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase
from django.urls import reverse

from apps.accounts.models import AccountRole, UserProfile
from apps.execution.models import PeerReview
from apps.portfolio.models import PortfolioMode, PortfolioPage, PortfolioProject
from apps.portfolio.sanitizer import PortfolioValidationError
from apps.portfolio.services import (
    PROJECT_DATA_SCHEMA,
    get_visible_portfolio_projects,
    render_custom_portfolio_document,
    reset_portfolio_studio,
    save_portfolio_studio,
    serialize_projects_for_custom_template,
)
from apps.projects.models import Project, ProjectState


class PortfolioStudioServiceTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='nadia.ui')
        self.profile = UserProfile.objects.create(
            user=self.user,
            display_name='Nadia',
            contact_email='secret.nadia@ui.ac.id',
            slug='nadia',
            bio='Private bio',
        )
        self.reviewer_no_slug = User.objects.create_user(username='tanpa.slug')
        UserProfile.objects.create(user=self.reviewer_no_slug, display_name='Rekan Tanpa Slug', slug=None)

        self.source_project = Project.objects.create(
            initiator=self.user,
            title='Kampus Hijau',
            problem_statement='Masalah sampah',
            target_output='Aplikasi peta',
            state=ProjectState.COMPLETED,
        )
        self.visible_item = PortfolioProject.objects.create(
            user=self.user,
            source_project=self.source_project,
            title='Kampus Hijau',
            description='Aplikasi peta.',
            role_title='Backend',
            project_url='https://github.com/nadia/hijau',
            display_order=0,
            is_visible=True,
        )
        self.hidden_item = PortfolioProject.objects.create(
            user=self.user,
            title='Proyek Rahasia',
            description='Jangan tampil',
            display_order=1,
            is_visible=False,
            hide_from_showcase=True,
        )
        PeerReview.objects.create(
            project=self.source_project,
            reviewer=self.reviewer_no_slug,
            reviewee=self.user,
            comment='Kolaborasi rapi',
            is_revealed=True,
        )

    def test_serializer_reuses_visible_order_excludes_hidden_and_exposes_no_profile_data(self):
        rf = RequestFactory()
        req = rf.get('/portfolio/edit/studio/')
        visible = get_visible_portfolio_projects(self.user)
        self.assertEqual([p.id for p in visible], [self.visible_item.id])

        serialized = serialize_projects_for_custom_template(self.user, request=req)
        self.assertEqual(len(serialized), 1)
        item = serialized[0]
        self.assertEqual(item['title'], 'Kampus Hijau')
        self.assertTrue(item['is_verified'])
        self.assertEqual(item['url_label'], 'Lihat Repository')
        self.assertEqual(item['reviews'][0]['reviewer_name'], 'Rekan Tanpa Slug')
        self.assertEqual(item['reviews'][0]['reviewer_url'], '')
        self.assertNotIn('secret.nadia@ui.ac.id', str(serialized))
        self.assertNotIn('Private bio', str(serialized))
        self.assertTrue(any(f['name'] == 'projects[].title' for f in PROJECT_DATA_SCHEMA))

    def test_save_studio_validates_syntax_and_reset_restores_starter(self):
        with self.assertRaises(PortfolioValidationError):
            save_portfolio_studio(
                self.user,
                raw_html='{% if projects %}broken',
                raw_css='',
                mode=PortfolioMode.CUSTOM_HTML,
            )

        page = save_portfolio_studio(
            self.user,
            raw_html='{% for project in projects %}<h2>{{ project.title }}</h2>{% endfor %}',
            raw_css='h2 { color: #111827; }',
            mode=PortfolioMode.CUSTOM_HTML,
        )
        self.assertEqual(page.mode, PortfolioMode.CUSTOM_HTML)
        self.assertIn('color: #111827;', page.raw_css)

        reset_page = reset_portfolio_studio(self.user, switch_to_builtin=True)
        self.assertEqual(reset_page.mode, PortfolioMode.PROFILE_CARD)
        self.assertIn('{% for project in projects %}', reset_page.raw_html)

    def test_render_custom_portfolio_document_returns_errors_without_raising(self):
        srcdoc, errors = render_custom_portfolio_document('{% unknown %}', '', [])
        self.assertEqual(srcdoc, '')
        self.assertEqual(len(errors), 1)


class PortfolioStudioEndpointTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='studio.user')
        self.profile = UserProfile.objects.create(
            user=self.user,
            display_name='Studio User',
            contact_email='studio.user@ui.ac.id',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            slug='studiouser',
            weekly_available_hours=10,
            account_role=AccountRole.USER,
        )
        self.incomplete_user = User.objects.create_user(username='incomplete.studio')
        UserProfile.objects.create(
            user=self.incomplete_user,
            display_name='Incomplete User',
            account_role=AccountRole.USER,
        )
        self.admin_user = User.objects.create_user(username='studio.admin')
        UserProfile.objects.create(
            user=self.admin_user,
            display_name='Admin User',
            account_role=AccountRole.ADMIN,
        )
        PortfolioProject.objects.create(
            user=self.user,
            title='Kampus Hijau',
            description='Peta kampus.',
            display_order=0,
            is_visible=True,
        )
        PortfolioProject.objects.create(
            user=self.user,
            title='Proyek Rahasia',
            description='Tersembunyi.',
            display_order=1,
            is_visible=False,
        )

    def test_anonymous_and_admin_are_blocked_from_studio_endpoints(self):
        studio_url = reverse('portfolio:studio')
        save_url = reverse('portfolio:studio_save')
        preview_url = reverse('portfolio:studio_preview')

        anon_get = self.client.get(studio_url)
        self.assertEqual(anon_get.status_code, 302)
        self.assertIn('/accounts/login/', anon_get['Location'])

        anon_save = self.client.post(save_url, data='{}', content_type='application/json')
        self.assertEqual(anon_save.status_code, 302)

        self.client.force_login(self.admin_user)
        self.assertEqual(self.client.get(studio_url).status_code, 403)
        self.assertEqual(
            self.client.post(preview_url, data='{}', content_type='application/json').status_code,
            403,
        )

    def test_preview_sanitizes_xss_reflects_live_projects_and_reports_line_errors(self):
        self.client.force_login(self.user)
        preview_url = reverse('portfolio:studio_preview')

        ok_res = self.client.post(
            preview_url,
            data=json.dumps({
                'html': '<script>alert(1)</script>{% for project in projects %}<h2>{{ project.title }}</h2>{% endfor %}',
                'css': 'h2 { color: #1D4ED8; }',
            }),
            content_type='application/json',
        )
        self.assertEqual(ok_res.status_code, 200)
        payload = ok_res.json()
        self.assertTrue(payload['ok'])
        self.assertEqual(payload['project_count'], 1)
        self.assertIn('Kampus Hijau', payload['srcdoc'])
        self.assertNotIn('Proyek Rahasia', payload['srcdoc'])
        self.assertNotIn('<script', payload['srcdoc'].lower())

        err_res = self.client.post(
            preview_url,
            data=json.dumps({'html': '{% for x in projects %}unclosed', 'css': ''}),
            content_type='application/json',
        )
        self.assertEqual(err_res.status_code, 422)
        err_payload = err_res.json()
        self.assertFalse(err_payload['ok'])
        self.assertEqual(err_payload['errors'][0]['line'], 1)

    def test_save_and_reset_preserve_valid_state_on_invalid_input(self):
        self.client.force_login(self.user)
        save_url = reverse('portfolio:studio_save')
        reset_url = reverse('portfolio:studio_reset')

        save_res = self.client.post(
            save_url,
            data=json.dumps({
                'html': '{% for project in projects %}<p>{{ project.title }}</p>{% endfor %}',
                'css': 'p { color: #111827; }',
                'mode': PortfolioMode.CUSTOM_HTML,
            }),
            content_type='application/json',
        )
        self.assertEqual(save_res.status_code, 200)
        page = PortfolioPage.objects.get(user=self.user)
        self.assertEqual(page.mode, PortfolioMode.CUSTOM_HTML)
        self.assertIn('p { color: #111827; }', page.raw_css)

        bad_save = self.client.post(
            save_url,
            data=json.dumps({
                'html': '{% if projects %}broken',
                'css': 'p { color: #EF4444; }',
                'mode': PortfolioMode.PROFILE_CARD,
            }),
            content_type='application/json',
        )
        self.assertEqual(bad_save.status_code, 422)
        self.assertEqual(bad_save.json()['errors'][0]['line'], 1)
        page.refresh_from_db()
        self.assertEqual(page.mode, PortfolioMode.CUSTOM_HTML)
        self.assertIn('p { color: #111827; }', page.raw_css)

        reset_res = self.client.post(
            reset_url,
            data=json.dumps({'starter_key': 'editorial_list', 'switch_to_builtin': True}),
            content_type='application/json',
        )
        self.assertEqual(reset_res.status_code, 200)
        reset_data = reset_res.json()
        self.assertTrue(reset_data['ok'])
        self.assertEqual(reset_data['mode'], PortfolioMode.PROFILE_CARD)
        self.assertIn('ed-list', reset_data['html'])

        # Runtime render error (>500 iterations) must return 422 and not overwrite saved page
        for idx in range(25):
            PortfolioProject.objects.create(
                user=self.user,
                title=f'Extra {idx}',
                description='Uji iterasi',
                is_visible=True,
            )
        overflow_tpl = '{% for a in projects %}{% for b in projects %}{{ a.title }}{% endfor %}{% endfor %}'
        overflow_save = self.client.post(
            save_url,
            data=json.dumps({'html': overflow_tpl, 'css': '', 'mode': PortfolioMode.CUSTOM_HTML}),
            content_type='application/json',
        )
        self.assertEqual(overflow_save.status_code, 422)
        self.assertFalse(overflow_save.json()['ok'])
        page.refresh_from_db()
        self.assertEqual(page.mode, PortfolioMode.PROFILE_CARD)
        self.assertIn('ed-list', page.raw_html)

    def test_editor_displays_mode_switcher_and_public_profile_omits_navbar_when_custom_active(self):
        self.client.force_login(self.user)
        editor_res = self.client.get(reverse('portfolio:editor'))
        self.assertEqual(editor_res.status_code, 200)
        self.assertContains(editor_res, reverse('portfolio:studio'))
        self.assertContains(editor_res, '4. Mode Tampilan Proyek Portofolio')
        editor_html = editor_res.content.decode('utf-8')
        self.assertLess(
            editor_html.index('3. Portofolio Proyek'),
            editor_html.index('4. Mode Tampilan Proyek Portofolio'),
        )

        PortfolioPage.objects.update_or_create(
            user=self.user,
            defaults={
                'mode': PortfolioMode.CUSTOM_HTML,
                'raw_html': '{% for project in projects %}<h2>{{ project.title }}</h2>{% endfor %}',
                'raw_css': 'h2 { color: #111827; }',
            },
        )
        self.client.logout()
        pub_res = self.client.get(reverse('public_profile', args=['studiouser']))
        self.assertEqual(pub_res.status_code, 200)
        self.assertNotContains(pub_res, 'Navigasi utama')
        self.assertNotContains(pub_res, 'Tentang &amp; Tautan')
        self.assertNotContains(pub_res, 'Top Skills')
        self.assertNotContains(pub_res, 'cm-dot-grid')
        self.assertNotContains(pub_res, 'Portofolio Proyek &amp; Karya')
        self.assertContains(pub_res, 'sandbox="allow-popups allow-popups-to-escape-sandbox"')
        self.assertContains(pub_res, 'Kampus Hijau')

    def test_studio_page_renders_three_panes_with_navbar_and_projects_only_explorer(self):
        self.client.force_login(self.user)
        res = self.client.get(reverse('portfolio:studio'))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Navigasi utama')
        self.assertContains(res, 'studio-bootstrap-data')
        self.assertContains(res, 'studio-csrf-host')
        self.assertContains(res, 'Project Data Explorer')
        self.assertContains(res, 'projects[].title')
        self.assertContains(res, 'sandbox="allow-popups allow-popups-to-escape-sandbox"')
        self.assertContains(res, 'Kampus Hijau')
        self.assertNotContains(res, 'Proyek Rahasia')
        self.assertNotContains(res, 'contact_email')
        self.assertNotContains(res, '\u2014')

    def test_incomplete_profile_user_is_redirected_from_studio_routes(self):
        self.client.force_login(self.incomplete_user)
        res = self.client.get(reverse('portfolio:studio'))
        self.assertRedirects(res, reverse('talents:profile_edit'))
        save_res = self.client.post(
            reverse('portfolio:studio_save'),
            data='{}',
            content_type='application/json',
        )
        self.assertRedirects(save_res, reverse('talents:profile_edit'))
