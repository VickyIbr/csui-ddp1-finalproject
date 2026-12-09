from django.test import SimpleTestCase

from apps.support.forms import FeedbackForm, HelpRequestAdminUpdateForm, HelpRequestForm
from apps.support.models import FeedbackCategory, HelpCategory, HelpRequestStatus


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

    def test_feedback_form_rejects_malformed_bracketed_page_url_without_crashing(self):
        for bad_url in ('https://[invalid', 'http://foo]bar'):
            form = FeedbackForm(
                data={
                    'category': FeedbackCategory.BUG,
                    'page_url': bad_url,
                    'message': 'Coba URL kurung siku tidak valid.',
                }
            )
            self.assertFalse(form.is_valid(), f'{bad_url} should fail cleanly')
            self.assertIn('page_url', form.errors)


class HelpRequestFormTests(SimpleTestCase):
    def test_help_request_form_valid_and_normalizes_email_whitespace(self):
        form = HelpRequestForm(
            data={
                'contact_email': '  mahasiswa@ui.ac.id  ',
                'category': HelpCategory.ACCOUNT,
                'subject': '  Kendala login SSO  ',
                'message': '  Tidak bisa masuk ke dashboard.  ',
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['contact_email'], 'mahasiswa@ui.ac.id')
        self.assertEqual(form.cleaned_data['subject'], 'Kendala login SSO')
        self.assertEqual(form.cleaned_data['message'], 'Tidak bisa masuk ke dashboard.')

    def test_help_request_form_rejects_invalid_email_and_blank_subject(self):
        form = HelpRequestForm(
            data={
                'contact_email': 'bukan-email',
                'category': HelpCategory.OTHER,
                'subject': '   ',
                'message': 'Detail kendala.',
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn('contact_email', form.errors)
        self.assertIn('subject', form.errors)


class HelpRequestAdminUpdateFormTests(SimpleTestCase):
    def test_admin_update_form_accepts_valid_status_and_rejects_unknown_status(self):
        ok_form = HelpRequestAdminUpdateForm(
            data={
                'status': HelpRequestStatus.RESOLVED,
                'admin_notes': '  Sudah dibalas melalui email resmi.  ',
            }
        )
        self.assertTrue(ok_form.is_valid(), ok_form.errors)
        self.assertEqual(ok_form.cleaned_data['admin_notes'], 'Sudah dibalas melalui email resmi.')

        bad_form = HelpRequestAdminUpdateForm(
            data={
                'status': 'INVALID',
                'admin_notes': '',
            }
        )
        self.assertFalse(bad_form.is_valid())
        self.assertIn('status', bad_form.errors)
