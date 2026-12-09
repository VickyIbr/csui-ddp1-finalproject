import uuid

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.support.models import (
    Feedback,
    FeedbackCategory,
    HelpCategory,
    HelpRequest,
    HelpRequestStatus,
)

User = get_user_model()


class SupportModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='budi',
            email='budi@ui.ac.id',
            password='password123',
        )

    def test_feedback_defaults_and_rating_bounds(self):
        feedback = Feedback.objects.create(
            user=self.user,
            category=FeedbackCategory.UX,
            message='Alur filter proyek sudah jelas.',
        )
        self.assertIsInstance(feedback.id, uuid.UUID)
        self.assertIsNone(feedback.rating)
        self.assertEqual(feedback.page_url, '')

        for invalid_rating in (0, 6):
            bad = Feedback(
                user=self.user,
                category=FeedbackCategory.BUG,
                rating=invalid_rating,
                message='Rating invalid.',
            )
            with self.assertRaises(ValidationError):
                bad.full_clean()

    def test_help_request_defaults_and_ordering(self):
        first = HelpRequest.objects.create(
            user=self.user,
            contact_email='budi@ui.ac.id',
            category=HelpCategory.ACCOUNT,
            subject='Kendala pertama',
            message='Detail kendala pertama.',
        )
        second = HelpRequest.objects.create(
            user=self.user,
            contact_email='budi@ui.ac.id',
            category=HelpCategory.PROFILE,
            subject='Kendala kedua',
            message='Detail kendala kedua.',
        )
        self.assertEqual(first.status, HelpRequestStatus.OPEN)
        self.assertEqual(first.admin_notes, '')
        self.assertIsNone(first.resolved_at)
        self.assertEqual(list(HelpRequest.objects.all()), [second, first])

    def test_help_request_mailto_href_encodes_special_characters(self):
        ticket = HelpRequest(
            contact_email='budi@ui.ac.id',
            category=HelpCategory.ACCOUNT,
            subject='Bantuan & Reset <Akun>?',
            message='Mohon bantu reset.',
        )
        href = ticket.mailto_href
        self.assertTrue(href.startswith('mailto:budi@ui.ac.id?subject='))
        query_value = href.split('?subject=', 1)[1]
        self.assertNotIn('&', query_value)
        self.assertNotIn('?', query_value)
        self.assertNotIn('<', query_value)
        self.assertIn('%26', query_value)
        self.assertIn('%3F', query_value)
