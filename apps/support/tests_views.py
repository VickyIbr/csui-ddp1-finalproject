from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import AccountRole, UserProfile
from apps.support.models import (
    Feedback,
    FeedbackCategory,
    HelpCategory,
    HelpRequest,
    HelpRequestStatus,
)

User = get_user_model()


class FeedbackViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='andi',
            email='andi@ui.ac.id',
            password='password123',
        )
        UserProfile.objects.create(
            user=self.user,
            account_role=AccountRole.USER,
            display_name='Andi UI',
            slug='andi.ui',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            contact_email='andi@ui.ac.id',
            weekly_available_hours=10,
        )

        self.other_user = User.objects.create_user(
            username='citra',
            email='citra@ui.ac.id',
            password='password123',
        )
        UserProfile.objects.create(user=self.other_user, account_role=AccountRole.USER)

        self.admin = User.objects.create_user(
            username='admin1',
            email='admin1@ui.ac.id',
            password='password123',
            is_staff=True,
        )
        UserProfile.objects.create(user=self.admin, account_role=AccountRole.ADMIN)

        self.superadmin = User.objects.create_user(
            username='superadmin1',
            email='super@ui.ac.id',
            password='password123',
            is_staff=True,
            is_superuser=True,
        )
        UserProfile.objects.create(user=self.superadmin, account_role=AccountRole.SUPER_ADMIN)

    def test_anonymous_user_redirected_to_login(self):
        url = reverse('support:feedback')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], f'/accounts/login/?next={url}')

    def test_admin_and_superadmin_blocked_from_user_feedback_form(self):
        url = reverse('support:feedback')
        for actor in (self.admin, self.superadmin):
            self.client.force_login(actor)
            self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(
                self.client.post(
                    url,
                    {'category': FeedbackCategory.BUG, 'message': 'Tes'},
                ).status_code,
                403,
            )

    def test_completed_profile_regular_user_can_submit_feedback(self):
        Feedback.objects.create(
            user=self.other_user,
            category=FeedbackCategory.OTHER,
            message='Masukan rahasia user lain.',
        )
        self.client.force_login(self.user)
        url = reverse('support:feedback')
        get_res = self.client.get(url)
        self.assertEqual(get_res.status_code, 200)
        self.assertContains(get_res, 'Masukan membantu meningkatkan fitur dan kenyamanan platform.')
        self.assertNotContains(get_res, 'Penilaian Pengalaman')
        self.assertNotContains(get_res, 'Halaman Terkait')

        post_res = self.client.post(
            url,
            {
                'category': FeedbackCategory.UX,
                'message': 'Navigasi di halaman /projects/ sangat mudah dipahami.',
            },
        )
        self.assertEqual(post_res.status_code, 302)
        self.assertEqual(post_res['Location'], url)
        self.assertEqual(Feedback.objects.filter(user=self.user).count(), 1)

        after_res = self.client.get(url)
        self.assertContains(after_res, 'Navigasi di halaman /projects/ sangat mudah dipahami.')
        self.assertNotContains(after_res, 'Masukan rahasia user lain.')

    def test_invalid_feedback_renders_error_summary_and_persists_nothing(self):
        self.client.force_login(self.user)
        url = reverse('support:feedback')
        response = self.client.post(
            url,
            {
                'category': FeedbackCategory.BUG,
                'message': '   ',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'role="alert"')
        self.assertContains(response, 'Periksa kembali isian formulir berikut:')
        self.assertEqual(Feedback.objects.count(), 0)

    def test_incomplete_and_missing_profile_users_redirected_from_feedback_and_help(self):
        no_profile_user = User.objects.create_user(
            username='noprof_sup',
            email='noprof_sup@ui.ac.id',
            password='password123',
        )
        feedback_url = reverse('support:feedback')
        help_url = reverse('support:help')
        profile_edit_url = reverse('talents:profile_edit')

        for actor in (self.other_user, no_profile_user):
            self.client.force_login(actor)
            self.assertRedirects(self.client.get(feedback_url), profile_edit_url, fetch_redirect_response=False)
            self.assertRedirects(
                self.client.post(feedback_url, {'category': FeedbackCategory.BUG, 'message': 'Blocked'}),
                profile_edit_url,
                fetch_redirect_response=False,
            )
            self.assertRedirects(self.client.get(help_url), profile_edit_url, fetch_redirect_response=False)
            self.assertRedirects(
                self.client.post(
                    help_url,
                    {
                        'contact_email': 'blocked@ui.ac.id',
                        'category': HelpCategory.OTHER,
                        'subject': 'Blocked',
                        'message': 'Blocked',
                    },
                ),
                profile_edit_url,
                fetch_redirect_response=False,
            )
        self.assertEqual(Feedback.objects.count(), 0)
        self.assertEqual(HelpRequest.objects.count(), 0)


class HelpRequestViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='dina',
            email='sso.dina@ui.ac.id',
            password='password123',
        )
        self.profile = UserProfile.objects.create(
            user=self.user,
            account_role=AccountRole.USER,
            display_name='Dina UI',
            slug='dina.ui',
            faculty='Fakultas Ilmu Komputer',
            study_program='Sistem Informasi',
            contact_email='kontak.dina@ui.ac.id',
            weekly_available_hours=10,
        )
        self.other_user = User.objects.create_user(
            username='eko',
            email='eko@ui.ac.id',
            password='password123',
        )
        UserProfile.objects.create(user=self.other_user, account_role=AccountRole.USER)
        self.admin = User.objects.create_user(
            username='admin2',
            email='admin2@ui.ac.id',
            password='password123',
            is_staff=True,
        )
        UserProfile.objects.create(user=self.admin, account_role=AccountRole.ADMIN)
        self.superadmin = User.objects.create_user(
            username='super2',
            email='super2@ui.ac.id',
            password='password123',
            is_staff=True,
            is_superuser=True,
        )
        UserProfile.objects.create(user=self.superadmin, account_role=AccountRole.SUPER_ADMIN)

    def test_anonymous_redirected_and_admin_forbidden(self):
        url = reverse('support:help')
        anon_res = self.client.get(url)
        self.assertEqual(anon_res.status_code, 302)
        self.assertEqual(anon_res['Location'], f'/accounts/login/?next={url}')

        for actor in (self.admin, self.superadmin):
            self.client.force_login(actor)
            self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(
                self.client.post(
                    url,
                    {
                        'contact_email': 'admin@ui.ac.id',
                        'category': HelpCategory.OTHER,
                        'subject': 'Tes',
                        'message': 'Tes',
                    },
                ).status_code,
                403,
            )

    def test_email_autofill_priority_and_override_does_not_mutate_profile(self):
        url = reverse('support:help')
        self.client.force_login(self.user)
        res1 = self.client.get(url)
        self.assertEqual(res1.status_code, 200)
        self.assertContains(res1, 'value="kontak.dina@ui.ac.id"')

        post_res = self.client.post(
            url,
            {
                'contact_email': 'pribadi@gmail.com',
                'category': HelpCategory.PROFILE,
                'subject': 'Ganti username',
                'message': 'Mohon bantu ubah username portofolio.',
            },
        )
        self.assertEqual(post_res.status_code, 302)
        ticket = HelpRequest.objects.get(user=self.user)
        self.assertEqual(ticket.contact_email, 'pribadi@gmail.com')
        self.assertEqual(ticket.status, HelpRequestStatus.OPEN)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.contact_email, 'kontak.dina@ui.ac.id')

    def test_help_request_escapes_script_payload_and_isolates_user_history(self):
        HelpRequest.objects.create(
            user=self.other_user,
            contact_email='eko@ui.ac.id',
            category=HelpCategory.ACCOUNT,
            subject='Tiket rahasia Eko',
            message='Detail rahasia Eko.',
        )
        self.client.force_login(self.user)
        url = reverse('support:help')
        self.client.post(
            url,
            {
                'contact_email': 'kontak.dina@ui.ac.id',
                'category': HelpCategory.OTHER,
                'subject': '<script>alert(1)</script>',
                'message': 'Isi dengan <b>tag</b> dan <script>alert(2)</script>',
            },
        )
        res = self.client.get(url)
        self.assertEqual(res.status_code, 200)
        self.assertNotContains(res, '<script>alert(1)</script>')
        self.assertContains(res, '&lt;script&gt;alert(1)&lt;/script&gt;')
        self.assertNotContains(res, 'Tiket rahasia Eko')


class NavigationSupportLinksVisibilityTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='rika',
            email='rika@ui.ac.id',
            password='password123',
        )
        UserProfile.objects.create(user=self.user, account_role=AccountRole.USER)
        self.admin = User.objects.create_user(
            username='admin_nav',
            email='admin_nav@ui.ac.id',
            password='password123',
            is_staff=True,
        )
        UserProfile.objects.create(user=self.admin, account_role=AccountRole.ADMIN)

    def test_support_links_visible_only_to_regular_users_including_footer(self):
        feedback_url = reverse('support:feedback')
        help_url = reverse('support:help')
        landing_url = reverse('core:landing')

        anon_html = self.client.get(landing_url).content.decode('utf-8')
        self.assertNotIn(feedback_url, anon_html)
        self.assertNotIn(help_url, anon_html)

        self.client.force_login(self.admin)
        admin_html = self.client.get(landing_url).content.decode('utf-8')
        self.assertNotIn(feedback_url, admin_html)
        self.assertNotIn(help_url, admin_html)

        self.client.force_login(self.user)
        incomplete_html = self.client.get(landing_url).content.decode('utf-8')
        self.assertNotIn(f'href="{feedback_url}"', incomplete_html)
        self.assertNotIn(f'href="{help_url}"', incomplete_html)
        self.assertIn('aria-disabled="true"', incomplete_html)
        self.assertIn('Lengkapi profil terlebih dahulu untuk membuka menu ini.', incomplete_html)

        profile = self.user.profile
        profile.display_name = 'Rika UI'
        profile.slug = 'rika.ui'
        profile.faculty = 'Fakultas Ilmu Komputer'
        profile.study_program = 'Ilmu Komputer'
        profile.contact_email = 'rika@ui.ac.id'
        profile.weekly_available_hours = 10
        profile.save()

        user_html = self.client.get(landing_url).content.decode('utf-8')
        self.assertIn(f'href="{feedback_url}"', user_html)
        self.assertIn(f'href="{help_url}"', user_html)
        self.assertNotIn('aria-disabled="true"', user_html)
        footer_html = user_html.split('<footer', 1)[1]
        self.assertIn(feedback_url, footer_html)
        self.assertIn(help_url, footer_html)
