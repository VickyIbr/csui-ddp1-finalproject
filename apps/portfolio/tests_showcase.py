from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.accounts.models import UserProfile
from apps.portfolio.models import PortfolioProject


class PortfolioProjectShowcaseModelTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='showcase.model')
        self.profile = UserProfile.objects.create(
            user=self.user,
            display_name='Mahasiswa Showcase',
            contact_email='mhs@ui.ac.id',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            slug='mhs.showcase',
        )

    def test_new_project_defaults_to_shown_in_showcase(self):
        project = PortfolioProject.objects.create(
            user=self.user,
            title='Sistem Deteksi Sampah',
            description='Proyek visi komputer kampus.',
        )
        self.assertFalse(project.hide_from_showcase)
        self.assertTrue(project.is_shown_in_showcase)

    def test_clean_rejects_showcase_visible_when_portfolio_hidden(self):
        project = PortfolioProject(
            user=self.user,
            title='Proyek Tersembunyi',
            description='Tidak boleh tampil di pameran saat portofolio tersembunyi.',
            is_visible=False,
            hide_from_showcase=False,
        )
        with self.assertRaises(ValidationError) as ctx:
            project.full_clean()
        self.assertIn('hide_from_showcase', ctx.exception.message_dict)

    def test_project_url_label_classifies_repo_vs_demo(self):
        repo_item = PortfolioProject(
            user=self.user,
            title='Repo GitHub',
            description='Desc',
            project_url='https://github.com/ui/repo',
        )
        gist_item = PortfolioProject(
            user=self.user,
            title='Subdomain GitHub',
            description='Desc',
            project_url='https://gist.github.com/ui/1',
        )
        demo_item = PortfolioProject(
            user=self.user,
            title='Demo App',
            description='Desc',
            project_url='https://demo.campumatch.id',
        )
        empty_item = PortfolioProject(
            user=self.user,
            title='Tanpa Tautan',
            description='Desc',
            project_url='',
        )
        self.assertEqual(repo_item.project_url_label, 'Lihat Repository')
        self.assertEqual(gist_item.project_url_label, 'Lihat Repository')
        self.assertEqual(demo_item.project_url_label, 'Lihat Demo / Tautan')
        self.assertEqual(empty_item.project_url_label, '')
