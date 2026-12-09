from django.test import SimpleTestCase

from apps.support.forms import FeedbackForm, HelpRequestAdminUpdateForm, HelpRequestForm
from apps.support.models import FeedbackCategory, HelpCategory, HelpRequestStatus


class FeedbackFormTests(SimpleTestCase):
    def test_feedback_form_valid_with_category_and_message(self):
        form = FeedbackForm(
            data={
                'category': FeedbackCategory.FEATURE,
                'message': '  Mohon tambah shortcut ke halaman /projects/.  ',
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(
            form.cleaned_data['message'],
            'Mohon tambah shortcut ke halaman /projects/.',
        )
        self.assertNotIn('rating', form.fields)
        self.assertNotIn('page_url', form.fields)

    def test_feedback_form_rejects_whitespace_only_message(self):
        form = FeedbackForm(
            data={
                'category': FeedbackCategory.BUG,
                'message': '   \n\t  ',
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn('message', form.errors)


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
