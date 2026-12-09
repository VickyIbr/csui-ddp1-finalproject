from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import UserProfile
from apps.portfolio.forms import PortfolioProjectForm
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


class PortfolioProjectFormShowcaseTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='showcase.form')
        UserProfile.objects.create(
            user=self.user,
            display_name='Form Tester',
            contact_email='form@ui.ac.id',
            faculty='Fakultas Teknik',
            study_program='Teknik Komputer',
            slug='form.tester',
        )

    def test_create_form_defaults_hide_from_showcase_false(self):
        form = PortfolioProjectForm(
            data={
                'title': 'Proyek Default Pameran',
                'description': 'Tampil otomatis di pameran.',
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        item = form.save(commit=False)
        item.user = self.user
        item.save()
        self.assertFalse(item.hide_from_showcase)

    def test_create_form_with_hide_from_showcase_checked(self):
        form = PortfolioProjectForm(
            data={
                'title': 'Proyek Privat Pameran',
                'description': 'Disembunyikan dari pameran sejak awal.',
                'hide_from_showcase': 'on',
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        item = form.save(commit=False)
        item.user = self.user
        item.save()
        self.assertTrue(item.hide_from_showcase)

    def test_edit_form_rejects_showing_in_showcase_when_is_visible_false(self):
        hidden_item = PortfolioProject.objects.create(
            user=self.user,
            title='Proyek Tersembunyi Portofolio',
            description='Deskripsi awal.',
            is_visible=False,
            hide_from_showcase=True,
        )
        form = PortfolioProjectForm(
            data={
                'title': 'Proyek Tersembunyi Portofolio',
                'description': 'Deskripsi diperbarui.',
            },
            instance=hidden_item,
        )
        self.assertFalse(form.is_valid())
        self.assertIn('hide_from_showcase', form.errors)
        self.assertIn('visibilitas portofolio', form.errors['hide_from_showcase'][0])


class PortfolioVisibilityCascadeTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='showcase.cascade')
        UserProfile.objects.create(
            user=self.user,
            display_name='Cascade User',
            contact_email='cascade@ui.ac.id',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            slug='cascade.user',
        )
        self.project = PortfolioProject.objects.create(
            user=self.user,
            title='Proyek Cascade',
            description='Visibilitas berantai.',
            is_visible=True,
            hide_from_showcase=False,
        )

    def test_hiding_from_portfolio_also_hides_from_showcase(self):
        self.client.force_login(self.user)
        res = self.client.post(reverse('portfolio:project_visibility', args=[self.project.id]))
        self.assertRedirects(res, reverse('portfolio:editor'))
        self.project.refresh_from_db()
        self.assertFalse(self.project.is_visible)
        self.assertTrue(self.project.hide_from_showcase)

    def test_restoring_portfolio_visibility_keeps_showcase_opt_out_safe(self):
        self.project.is_visible = False
        self.project.hide_from_showcase = True
        self.project.save(update_fields=['is_visible', 'hide_from_showcase'])

        self.client.force_login(self.user)
        res = self.client.post(reverse('portfolio:project_visibility', args=[self.project.id]))
        self.assertRedirects(res, reverse('portfolio:editor'))
        self.project.refresh_from_db()
        self.assertTrue(self.project.is_visible)
        self.assertTrue(self.project.hide_from_showcase)
