from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import AccountRole, UserProfile
from apps.portfolio.models import PortfolioMode, PortfolioPage, PortfolioProject
from apps.portfolio.sanitizer import MAX_HTML_BYTES, PORTFOLIO_CSP
from apps.talents.models import Skill, SkillCategory, UserSkill


class PortfolioViewsAndSecurityTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='tirta.ui')
        self.profile = UserProfile.objects.create(
            user=self.user,
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            slug='tirta',
            headline='Fullstack & UI/UX',
            bio='Suka proyek lintas fakultas.',
            availability_notes='Banyak waktu di hari Sabtu',
        )
        skill = Skill.objects.create(name='FastAPI', category=SkillCategory.TECH)
        UserSkill.objects.create(user=self.user, skill=skill, proficiency=4)

    def test_anonymous_public_profile_default_card_and_404(self):
        res = self.client.get(reverse('public_profile', args=['tirta']))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'FastAPI')
        self.assertNotContains(res, '<iframe')

        missing = self.client.get(reverse('public_profile', args=['tidak_ada']))
        self.assertEqual(missing.status_code, 404)

    def test_anonymous_portfolio_editor_redirects_to_login(self):
        res = self.client.get(reverse('portfolio:editor'))
        self.assertEqual(res.status_code, 302)
        self.assertIn('/accounts/login/', res['Location'])

    def test_custom_html_strips_scripts_renders_sandbox_and_sets_raw_csp(self):
        self.client.force_login(self.user)
        save_res = self.client.post(
            reverse('portfolio:editor'),
            {
                'mode': PortfolioMode.CUSTOM_HTML,
                'raw_html': '<h1>Halo UI</h1><script>alert(1)</script><p onclick="alert(2)">Aman</p>',
            },
        )
        self.assertRedirects(save_res, reverse('portfolio:editor'))

        portfolio = PortfolioPage.objects.get(user=self.user)
        self.assertEqual(portfolio.mode, PortfolioMode.CUSTOM_HTML)
        self.assertNotIn('<script', portfolio.sanitized_html)
        self.assertNotIn('onclick', portfolio.sanitized_html)
        self.assertIn('<h1>Halo UI</h1>', portfolio.sanitized_html)

        self.client.logout()
        public_res = self.client.get(reverse('public_profile', args=['tirta']))
        self.assertEqual(public_res.status_code, 200)
        self.assertContains(public_res, 'sandbox=""')
        self.assertNotContains(public_res, 'allow-scripts')
        self.assertNotContains(public_res, 'allow-same-origin')

        raw_res = self.client.get(reverse('portfolio:raw', args=['tirta']))
        self.assertEqual(raw_res.status_code, 200)
        self.assertEqual(raw_res['Content-Security-Policy'], PORTFOLIO_CSP)
        self.assertEqual(raw_res['X-Content-Type-Options'], 'nosniff')
        self.assertNotIn(b'<script', raw_res.content)

    def test_oversized_html_payload_rejected_by_editor(self):
        self.client.force_login(self.user)
        oversized = '<p>' + ('x' * MAX_HTML_BYTES) + '</p>'
        res = self.client.post(
            reverse('portfolio:editor'),
            {'mode': PortfolioMode.CUSTOM_HTML, 'raw_html': oversized},
        )
        self.assertEqual(res.status_code, 400)
        self.assertFalse(res.context['form'].is_valid())

    def test_dot_slug_portfolio_identity_projects_crud_and_takedown(self):
        self.client.force_login(self.user)
        # Update username/slug from Profil Saya
        slug_res = self.client.post(
            reverse('talents:profile_edit'),
            {
                'slug': 'john.doe',
                'faculty': 'Fakultas Ilmu Komputer',
                'study_program': 'Ilmu Komputer',
                'weekly_available_hours': 10,
                'availability_notes': 'Banyak waktu di hari Sabtu',
                'avatar_style': 'notionists',
            },
        )
        self.assertRedirects(slug_res, reverse('talents:profile_edit'))

        # Update headline, bio & lean social links (linkedin & website only)
        id_res = self.client.post(
            reverse('portfolio:identity_update'),
            {
                'headline': 'Product Builder',
                'bio': 'Deskripsi portofolio.',
                'linkedin': 'https://linkedin.com/in/johndoe',
                'website': 'https://johndoe.dev',
                'github': 'https://github.com/johndoe',
            },
        )
        self.assertRedirects(id_res, reverse('portfolio:editor'))
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.slug, 'john.doe')
        self.assertEqual(
            self.profile.social_links,
            {'linkedin': 'https://linkedin.com/in/johndoe', 'website': 'https://johndoe.dev'},
        )

        # Add, edit, and view manual PortfolioProject on /@john.doe/
        add_res = self.client.post(
            reverse('portfolio:project_add'),
            {
                'title': 'Aplikasi Jadwal Kuliah',
                'role_title': 'Backend Engineer',
                'timeframe': 'Sep - Des 2026',
                'description': 'Otomatisasi sinkronisasi jadwal.',
                'project_url': 'https://github.com/johndoe/jadwal',
                'display_order': 1,
            },
        )
        self.assertRedirects(add_res, reverse('portfolio:editor'))
        item = PortfolioProject.objects.get(user=self.user, title='Aplikasi Jadwal Kuliah')

        edit_res = self.client.post(
            reverse('portfolio:project_edit', args=[item.id]),
            {
                'title': 'Aplikasi Jadwal UI v2',
                'role_title': 'Lead Engineer',
                'timeframe': 'Okt - Des 2026',
                'description': 'Versi dua.',
                'project_url': 'https://github.com/johndoe/jadwal-v2',
                'display_order': 0,
            },
        )
        self.assertRedirects(edit_res, reverse('portfolio:editor'))

        self.client.logout()
        pub_res = self.client.get(reverse('public_profile', args=['john.doe']))
        self.assertEqual(pub_res.status_code, 200)
        self.assertContains(pub_res, 'Aplikasi Jadwal UI v2')
        self.assertContains(pub_res, '@john.doe')

        # Other user cannot edit or delete item
        User = get_user_model()
        other = User.objects.create_user(username='other.port')
        UserProfile.objects.create(user=other, account_role=AccountRole.USER)
        self.client.force_login(other)
        self.assertEqual(self.client.post(reverse('portfolio:project_delete', args=[item.id])).status_code, 404)

        # ADMIN is blocked from /portfolio/edit/
        admin_user = User.objects.create_user(username='admin.port', email='adminp@ui.ac.id', password='x', is_staff=True)
        UserProfile.objects.create(user=admin_user, account_role=AccountRole.ADMIN)
        self.client.force_login(admin_user)
        self.assertEqual(self.client.get(reverse('portfolio:editor')).status_code, 403)

        # Soft takedown returns 404 unavailable notice to public
        self.client.logout()
        self.profile.is_portfolio_taken_down = True
        self.profile.portfolio_takedown_reason = 'Melanggar ketentuan'
        self.profile.save()
        taken_down_res = self.client.get(reverse('public_profile', args=['john.doe']))
        self.assertEqual(taken_down_res.status_code, 404)
        self.assertContains(taken_down_res, 'Portofolio Tidak Tersedia', status_code=404)

        # Owner deletes project item cleanly
        self.client.force_login(self.user)
        del_res = self.client.post(reverse('portfolio:project_delete', args=[item.id]))
        self.assertRedirects(del_res, reverse('portfolio:editor'))
        self.assertFalse(PortfolioProject.objects.filter(pk=item.id).exists())

    def test_invalid_portfolio_editor_post_returns_400_and_escapes_selected_mode(self):
        self.client.force_login(self.user)
        payload = "' + alert(1) + '"
        res = self.client.post(
            reverse('portfolio:editor'),
            {'mode': payload, 'raw_html': '<p>Ok</p>'},
        )
        self.assertEqual(res.status_code, 400)
        html = res.content.decode('utf-8')
        self.assertNotIn("selectedMode: '' + alert(1)", html)

    def test_inactive_user_returns_404_on_public_profile_and_raw_view(self):
        self.user.is_active = False
        self.user.save(update_fields=['is_active'])
        self.assertEqual(self.client.get(reverse('public_profile', args=['tirta'])).status_code, 404)
        self.assertEqual(self.client.get(reverse('portfolio:raw', args=['tirta'])).status_code, 404)
