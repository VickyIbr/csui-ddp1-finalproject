from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.accounts.models import AccountRole, UserProfile
from apps.support.models import (
    FeedbackCategory,
    HelpCategory,
    HelpRequestStatus,
)
from apps.support.services import (
    SupportDomainError,
    create_feedback,
    create_help_request,
    resolve_default_contact_email,
    update_help_request_status,
)

User = get_user_model()


class SupportServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='sari',
            email='sso.sari@ui.ac.id',
            password='password123',
        )
        self.profile = UserProfile.objects.create(
            user=self.user,
            account_role=AccountRole.USER,
            contact_email='kontak.sari@ui.ac.id',
        )
        self.admin = User.objects.create_user(
            username='admin1',
            email='admin@ui.ac.id',
            password='password123',
            is_staff=True,
        )
        UserProfile.objects.create(user=self.admin, account_role=AccountRole.ADMIN)

    def test_resolve_default_contact_email_priority(self):
        self.assertEqual(resolve_default_contact_email(self.user), 'kontak.sari@ui.ac.id')

        self.profile.contact_email = '   '
        self.profile.save(update_fields=['contact_email'])
        self.user.refresh_from_db()
        self.assertEqual(resolve_default_contact_email(self.user), 'sso.sari@ui.ac.id')

        self.user.email = ''
        self.user.save(update_fields=['email'])
        self.assertEqual(resolve_default_contact_email(self.user), '')

        orphan_user = User.objects.create_user(
            username='noprofile',
            email='orphan@ui.ac.id',
            password='password123',
        )
        self.assertEqual(resolve_default_contact_email(orphan_user), 'orphan@ui.ac.id')

    def test_create_feedback_persists_entry(self):
        fb = create_feedback(
            user=self.user,
            category=FeedbackCategory.FEATURE,
            rating=5,
            message='Tambahkan filter jam luang.',
            page_url='/projects/',
        )
        self.assertEqual(fb.user, self.user)
        self.assertEqual(fb.category, FeedbackCategory.FEATURE)
        self.assertEqual(fb.rating, 5)
        self.assertEqual(fb.page_url, '/projects/')

    def test_create_help_request_does_not_mutate_profile_contact_email(self):
        req = create_help_request(
            user=self.user,
            contact_email='alt@example.com',
            category=HelpCategory.PORTFOLIO,
            subject='Preview portofolio error',
            message='Halaman pratinjau tidak muncul.',
        )
        self.assertEqual(req.contact_email, 'alt@example.com')
        self.assertEqual(req.status, HelpRequestStatus.OPEN)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.contact_email, 'kontak.sari@ui.ac.id')

    def test_update_help_request_status_tracks_and_clears_resolution_metadata(self):
        req = create_help_request(
            user=self.user,
            contact_email='kontak.sari@ui.ac.id',
            category=HelpCategory.ACCOUNT,
            subject='Kendala login',
            message='Tidak bisa masuk.',
        )
        resolved = update_help_request_status(
            help_request=req,
            actor=self.admin,
            status=HelpRequestStatus.RESOLVED,
            admin_notes='Sudah dibalas via email.',
        )
        self.assertEqual(resolved.status, HelpRequestStatus.RESOLVED)
        self.assertIsNotNone(resolved.resolved_at)
        self.assertEqual(resolved.resolved_by, self.admin)
        self.assertEqual(resolved.admin_notes, 'Sudah dibalas via email.')

        reopened = update_help_request_status(
            help_request=resolved,
            actor=self.admin,
            status=HelpRequestStatus.IN_PROGRESS,
            admin_notes='Tindak lanjut lanjutan.',
        )
        self.assertEqual(reopened.status, HelpRequestStatus.IN_PROGRESS)
        self.assertIsNone(reopened.resolved_at)
        self.assertIsNone(reopened.resolved_by)

        with self.assertRaises(SupportDomainError):
            update_help_request_status(
                help_request=reopened,
                actor=self.admin,
                status='UNKNOWN_STATUS',
                admin_notes='',
            )
