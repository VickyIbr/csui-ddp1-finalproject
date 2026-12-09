from django.test import SimpleTestCase

from apps.support.forms import FeedbackForm
from apps.support.models import FeedbackCategory


class FeedbackFormTests(SimpleTestCase):
    def test_feedback_form_valid_without_rating_or_page_url(self):
        form = FeedbackForm(
            data={
                'category': FeedbackCategory.FEATURE,
                'rating': '',
                'page_url': '',
                'message': 'Mohon tambah shortcut ke halaman rekrutmen.',
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertIsNone(form.cleaned_data['rating'])
        self.assertEqual(form.cleaned_data['page_url'], '')

    def test_feedback_form_rejects_whitespace_only_message(self):
        form = FeedbackForm(
            data={
                'category': FeedbackCategory.BUG,
                'rating': '4',
                'page_url': '/projects/',
                'message': '   \n\t  ',
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn('message', form.errors)

    def test_feedback_form_accepts_relative_and_http_page_url_and_rejects_javascript_scheme(self):
        for valid_url in ('/projects/1/', 'https://campumatch.ui.ac.id/projects/'):
            form = FeedbackForm(
                data={
                    'category': FeedbackCategory.UX,
                    'page_url': valid_url,
                    'message': 'Tampilan mobile nyaman.',
                }
            )
            self.assertTrue(form.is_valid(), f'{valid_url}: {form.errors}')

        for bad_url in ('javascript:alert(1)', 'data:text/html,hi', '//evil.com/phish'):
            form = FeedbackForm(
                data={
                    'category': FeedbackCategory.UX,
                    'page_url': bad_url,
                    'message': 'Coba payload URL.',
                }
            )
            self.assertFalse(form.is_valid(), f'{bad_url} should fail')
            self.assertIn('page_url', form.errors)
