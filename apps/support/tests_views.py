from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import AccountRole, UserProfile
from apps.support.models import Feedback, FeedbackCategory

User = get_user_model()


class FeedbackViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='andi',
            email='andi@ui.ac.id',
            password='password123',
        )
        UserProfile.objects.create(user=self.user, account_role=AccountRole.USER)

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

    def test_incomplete_profile_regular_user_can_submit_feedback(self):
        Feedback.objects.create(
            user=self.other_user,
            category=FeedbackCategory.OTHER,
            message='Masukan rahasia user lain.',
        )
        self.client.force_login(self.user)
        url = reverse('support:feedback')
        get_res = self.client.get(f'{url}?from=/projects/')
        self.assertEqual(get_res.status_code, 200)
        self.assertContains(get_res, 'value="/projects/"')

        post_res = self.client.post(
            url,
            {
                'category': FeedbackCategory.UX,
                'rating': '5',
                'page_url': '/projects/',
                'message': 'Navigasi sangat mudah dipahami.',
            },
        )
        self.assertEqual(post_res.status_code, 302)
        self.assertEqual(post_res['Location'], url)
        self.assertEqual(Feedback.objects.filter(user=self.user).count(), 1)

        after_res = self.client.get(url)
        self.assertContains(after_res, 'Navigasi sangat mudah dipahami.')
        self.assertNotContains(after_res, 'Masukan rahasia user lain.')

    def test_invalid_feedback_renders_error_summary_and_persists_nothing(self):
        self.client.force_login(self.user)
        url = reverse('support:feedback')
        response = self.client.post(
            url,
            {
                'category': FeedbackCategory.BUG,
                'page_url': 'javascript:alert(1)',
                'message': '   ',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'role="alert"')
        self.assertContains(response, 'Periksa kembali isian formulir berikut:')
        self.assertEqual(Feedback.objects.count(), 0)
