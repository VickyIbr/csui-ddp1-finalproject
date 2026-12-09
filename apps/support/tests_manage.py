import uuid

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


class SupportManageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='mhs1',
            email='mhs1@ui.ac.id',
            password='password123',
        )
        UserProfile.objects.create(user=self.user, account_role=AccountRole.USER)

        self.admin = User.objects.create_user(
            username='admin_triage',
            email='admin_triage@ui.ac.id',
            password='password123',
            is_staff=True,
        )
        UserProfile.objects.create(user=self.admin, account_role=AccountRole.ADMIN)

        self.feedback_bug = Feedback.objects.create(
            user=self.user,
            category=FeedbackCategory.BUG,
            rating=3,
            page_url='/projects/',
            message='Tombol filter agak sempit di mobile.',
        )
        self.feedback_feature = Feedback.objects.create(
            user=self.user,
            category=FeedbackCategory.FEATURE,
            message='Tambahkan ekspor jadwal proyek.',
        )

        self.help_ticket = HelpRequest.objects.create(
            user=self.user,
            contact_email='kontak.mhs1@ui.ac.id',
            category=HelpCategory.ACCOUNT,
            subject='Kendala Login & Profil',
            message='Tidak bisa menyimpan profil wajib.',
        )

    def test_regular_user_forbidden_from_manage_support_routes(self):
        feedback_url = reverse('manage:feedback_list')
        help_url = reverse('manage:help_list')
        update_url = reverse('manage:help_update', kwargs={'pk': self.help_ticket.pk})

        self.assertEqual(self.client.get(feedback_url).status_code, 302)
        self.assertEqual(self.client.get(help_url).status_code, 302)

        self.client.force_login(self.user)
        self.assertEqual(self.client.get(feedback_url).status_code, 403)
        self.assertEqual(self.client.get(help_url).status_code, 403)
        self.assertEqual(
            self.client.post(
                update_url,
                {'status': HelpRequestStatus.RESOLVED, 'admin_notes': 'hack'},
            ).status_code,
            403,
        )

    def test_admin_can_view_and_filter_feedback_inbox(self):
        self.client.force_login(self.admin)

        dash_res = self.client.get(reverse('manage:dashboard'))
        self.assertEqual(dash_res.status_code, 200)
        self.assertEqual(dash_res.context['counts']['open_help_requests'], 1)
        self.assertEqual(dash_res.context['counts']['total_feedbacks'], 2)

        inbox_res = self.client.get(
            reverse('manage:feedback_list'),
            {'category': FeedbackCategory.BUG, 'q': 'mobile'},
        )
        self.assertEqual(inbox_res.status_code, 200)
        self.assertContains(inbox_res, 'Tombol filter agak sempit di mobile.')
        self.assertNotContains(inbox_res, 'Tambahkan ekspor jadwal proyek.')

    def test_admin_can_filter_help_queue_and_see_mailto_href(self):
        self.client.force_login(self.admin)
        res = self.client.get(
            reverse('manage:help_list'),
            {'status': HelpRequestStatus.OPEN, 'q': 'kontak.mhs1'},
        )
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'kontak.mhs1@ui.ac.id')
        self.assertContains(res, self.help_ticket.mailto_href)
        self.assertContains(res, 'Balas via Email')

    def test_admin_can_update_help_status_and_notes_with_resolution_audit(self):
        self.client.force_login(self.admin)
        update_url = reverse('manage:help_update', kwargs={'pk': self.help_ticket.pk})

        res = self.client.post(
            update_url,
            {
                'status': HelpRequestStatus.RESOLVED,
                'admin_notes': 'Sudah dihubungi via email resmi.',
                'filter_status': HelpRequestStatus.OPEN,
            },
        )
        self.assertEqual(res.status_code, 302)
        self.assertEqual(
            res['Location'],
            f"{reverse('manage:help_list')}?status={HelpRequestStatus.OPEN}",
        )
        self.help_ticket.refresh_from_db()
        self.assertEqual(self.help_ticket.status, HelpRequestStatus.RESOLVED)
        self.assertEqual(self.help_ticket.admin_notes, 'Sudah dihubungi via email resmi.')
        self.assertEqual(self.help_ticket.resolved_by, self.admin)
        self.assertIsNotNone(self.help_ticket.resolved_at)

        bad_res = self.client.post(
            update_url,
            {'status': 'UNKNOWN', 'admin_notes': 'ignored'},
        )
        self.assertEqual(bad_res.status_code, 302)
        self.help_ticket.refresh_from_db()
        self.assertEqual(self.help_ticket.status, HelpRequestStatus.RESOLVED)

        missing_res = self.client.post(
            reverse('manage:help_update', kwargs={'pk': uuid.uuid4()}),
            {'status': HelpRequestStatus.RESOLVED, 'admin_notes': ''},
        )
        self.assertEqual(missing_res.status_code, 404)
