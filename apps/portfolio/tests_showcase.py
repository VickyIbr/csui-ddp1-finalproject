from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import AccountRole, UserProfile
from apps.portfolio.forms import PortfolioProjectForm
from apps.portfolio.models import PortfolioProject
from apps.portfolio.services import get_public_showcase_queryset
from apps.projects.models import Project, ProjectState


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


class PortfolioStudioShowcaseToggleTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='studio.owner')
        UserProfile.objects.create(
            user=self.user,
            display_name='Studio Owner',
            contact_email='owner@ui.ac.id',
            faculty='Fakultas Ilmu Komputer',
            study_program='Sistem Informasi',
            slug='studio.owner',
        )
        self.other = User.objects.create_user(username='studio.other')
        UserProfile.objects.create(
            user=self.other,
            display_name='Other User',
            contact_email='other@ui.ac.id',
            faculty='Fakultas Teknik',
            study_program='Teknik Elektro',
            slug='studio.other',
        )
        self.manual_project = PortfolioProject.objects.create(
            user=self.user,
            title='Manual Project',
            description='Proyek manual.',
        )
        self.source_project = Project.objects.create(
            initiator=self.user,
            title='Synced CampuMatch Project',
            problem_statement='Masalah kolaborasi lintas fakultas.',
            target_output='Aplikasi web.',
            state=ProjectState.COMPLETED,
            is_work_finished=True,
        )
        self.synced_project = PortfolioProject.objects.create(
            user=self.user,
            source_project=self.source_project,
            title='Synced CampuMatch Project',
            description='Proyek tersinkronisasi.',
            role_title='Leader',
        )

    def test_create_project_via_view_defaults_to_showcase_visible(self):
        self.client.force_login(self.user)
        res = self.client.post(
            reverse('portfolio:project_add'),
            {
                'title': 'Proyek Baru Opt-Out',
                'description': 'Harus otomatis muncul di pameran.',
            },
        )
        self.assertRedirects(res, reverse('portfolio:editor'))
        created = PortfolioProject.objects.get(title='Proyek Baru Opt-Out')
        self.assertFalse(created.hide_from_showcase)

    def test_create_project_via_view_with_hide_from_showcase(self):
        self.client.force_login(self.user)
        res = self.client.post(
            reverse('portfolio:project_add'),
            {
                'title': 'Proyek Baru Disembunyikan',
                'description': 'Opt-out dicentang saat buat.',
                'hide_from_showcase': 'on',
            },
        )
        self.assertRedirects(res, reverse('portfolio:editor'))
        created = PortfolioProject.objects.get(title='Proyek Baru Disembunyikan')
        self.assertTrue(created.hide_from_showcase)

    def test_edit_project_can_toggle_hide_from_showcase(self):
        self.client.force_login(self.user)
        res = self.client.post(
            reverse('portfolio:project_edit', args=[self.manual_project.id]),
            {
                'title': 'Manual Project Edited',
                'description': 'Sekarang disembunyikan dari pameran.',
                'hide_from_showcase': 'on',
            },
        )
        self.assertRedirects(res, reverse('portfolio:editor'))
        self.manual_project.refresh_from_db()
        self.assertTrue(self.manual_project.hide_from_showcase)

        res2 = self.client.post(
            reverse('portfolio:project_edit', args=[self.manual_project.id]),
            {
                'title': 'Manual Project Edited',
                'description': 'Ditampilkan kembali di pameran.',
            },
        )
        self.assertRedirects(res2, reverse('portfolio:editor'))
        self.manual_project.refresh_from_db()
        self.assertFalse(self.manual_project.hide_from_showcase)

    def test_edit_project_blocks_unhiding_showcase_when_portfolio_hidden(self):
        self.manual_project.is_visible = False
        self.manual_project.hide_from_showcase = True
        self.manual_project.save(update_fields=['is_visible', 'hide_from_showcase'])

        self.client.force_login(self.user)
        res = self.client.post(
            reverse('portfolio:project_edit', args=[self.manual_project.id]),
            {
                'title': 'Manual Project',
                'description': 'Mencoba buka showcase saat portofolio sembunyi.',
            },
        )
        self.assertEqual(res.status_code, 400)
        self.manual_project.refresh_from_db()
        self.assertTrue(self.manual_project.hide_from_showcase)

    def test_quick_showcase_toggle_works_for_manual_and_synced_projects(self):
        self.client.force_login(self.user)
        for item in (self.manual_project, self.synced_project):
            res = self.client.post(reverse('portfolio:project_showcase_visibility', args=[item.id]))
            self.assertRedirects(res, reverse('portfolio:editor'))
            item.refresh_from_db()
            self.assertTrue(item.hide_from_showcase)

            res2 = self.client.post(reverse('portfolio:project_showcase_visibility', args=[item.id]))
            self.assertRedirects(res2, reverse('portfolio:editor'))
            item.refresh_from_db()
            self.assertFalse(item.hide_from_showcase)

        # Synced projects remain non-editable via edit form
        edit_res = self.client.post(
            reverse('portfolio:project_edit', args=[self.synced_project.id]),
            {'title': 'Hack', 'description': 'Attempt'},
        )
        self.assertEqual(edit_res.status_code, 403)

    def test_quick_showcase_toggle_rejects_showing_when_is_visible_false(self):
        self.manual_project.is_visible = False
        self.manual_project.hide_from_showcase = True
        self.manual_project.save(update_fields=['is_visible', 'hide_from_showcase'])

        self.client.force_login(self.user)
        res = self.client.post(reverse('portfolio:project_showcase_visibility', args=[self.manual_project.id]))
        self.assertRedirects(res, reverse('portfolio:editor'))
        self.manual_project.refresh_from_db()
        self.assertTrue(self.manual_project.hide_from_showcase)

    def test_quick_showcase_toggle_blocks_non_owner_and_anonymous(self):
        url = reverse('portfolio:project_showcase_visibility', args=[self.manual_project.id])
        anon_res = self.client.post(url)
        self.assertEqual(anon_res.status_code, 302)
        self.assertIn('/accounts/login/', anon_res['Location'])

        self.client.force_login(self.other)
        other_res = self.client.post(url)
        self.assertEqual(other_res.status_code, 404)


class PortfolioStudioTemplateTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='studio.tpl')
        UserProfile.objects.create(
            user=self.user,
            display_name='Template User',
            contact_email='tpl@ui.ac.id',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            slug='studio.tpl',
        )
        self.manual_visible = PortfolioProject.objects.create(
            user=self.user,
            title='Proyek Tampil',
            description='Tampil di portofolio dan pameran.',
            is_visible=True,
            hide_from_showcase=False,
        )
        self.manual_hidden = PortfolioProject.objects.create(
            user=self.user,
            title='Proyek Tersembunyi',
            description='Tersembunyi dari portofolio.',
            is_visible=False,
            hide_from_showcase=True,
        )
        source_project = Project.objects.create(
            initiator=self.user,
            title='Proyek Synced UI',
            problem_statement='Masalah',
            target_output='Output',
            state=ProjectState.COMPLETED,
            is_work_finished=True,
        )
        self.synced_project = PortfolioProject.objects.create(
            user=self.user,
            source_project=source_project,
            title='Proyek Synced UI',
            description='Proyek tersinkronisasi.',
            role_title='Leader',
            is_visible=True,
            hide_from_showcase=False,
        )

    def test_editor_renders_showcase_checkbox_and_card_toggles(self):
        self.client.force_login(self.user)
        res = self.client.get(reverse('portfolio:editor'))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'name="hide_from_showcase"')
        self.assertContains(res, 'Sembunyikan dari Pameran')
        self.assertContains(
            res,
            reverse('portfolio:project_showcase_visibility', args=[self.manual_visible.id]),
        )
        self.assertContains(
            res,
            reverse('portfolio:project_showcase_visibility', args=[self.synced_project.id]),
        )

    def test_editor_disables_showcase_checkbox_when_editing_hidden_portfolio_project(self):
        self.client.force_login(self.user)
        res = self.client.get(f"{reverse('portfolio:editor')}?edit_project={self.manual_hidden.id}")
        self.assertEqual(res.status_code, 200)
        self.assertContains(
            res,
            'Aktifkan tampilan di profil publik terlebih dahulu untuk mengubah opsi Pameran.',
        )
        self.assertContains(res, '<input type="hidden" name="hide_from_showcase" value="on">')


class ShowcaseQueryServiceTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user_a = User.objects.create_user(username='svc.a')
        UserProfile.objects.create(
            user=self.user_a,
            display_name='Andi Pratama',
            contact_email='andi@ui.ac.id',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            slug='andi.pratama',
        )
        self.user_no_slug = User.objects.create_user(username='svc.noslug')
        UserProfile.objects.create(
            user=self.user_no_slug,
            display_name='Budi Tanpa Slug',
            contact_email='budi@ui.ac.id',
            faculty='Fakultas Teknik',
            study_program='Teknik Mesin',
            slug=None,
        )
        self.user_takedown = User.objects.create_user(username='svc.takedown')
        UserProfile.objects.create(
            user=self.user_takedown,
            display_name='Takedown User',
            contact_email='td@ui.ac.id',
            slug='td.user',
            is_portfolio_taken_down=True,
        )
        self.user_inactive = User.objects.create_user(username='svc.inactive', is_active=False)
        UserProfile.objects.create(
            user=self.user_inactive,
            display_name='Inactive User',
            contact_email='inactive@ui.ac.id',
            slug='inactive.user',
        )
        self.user_admin = User.objects.create_user(username='svc.admin')
        UserProfile.objects.create(
            user=self.user_admin,
            account_role=AccountRole.ADMIN,
            display_name='Admin Operator',
            contact_email='admin@ui.ac.id',
        )

        self.visible_item = PortfolioProject.objects.create(
            user=self.user_a,
            title='Campus Bus Tracker',
            description='Pelacak bus kuning UI secara real-time.',
            role_title='Backend Developer',
            is_visible=True,
            hide_from_showcase=False,
        )
        self.no_slug_item = PortfolioProject.objects.create(
            user=self.user_no_slug,
            title='Solar Microgrid UI',
            description='Simulasi panel surya kampus.',
            role_title='Researcher',
            is_visible=True,
            hide_from_showcase=False,
        )
        self.hidden_showcase = PortfolioProject.objects.create(
            user=self.user_a,
            title='Hidden Showcase Item',
            description='Disembunyikan dari pameran.',
            is_visible=True,
            hide_from_showcase=True,
        )
        self.hidden_portfolio = PortfolioProject.objects.create(
            user=self.user_a,
            title='Corrupted Hidden Portfolio',
            description='Portofolio sembunyi.',
            is_visible=False,
            hide_from_showcase=False,
        )
        self.takedown_portfolio_item = PortfolioProject.objects.create(
            user=self.user_takedown,
            title='Portfolio Takedown Item',
            description='Tidak boleh muncul.',
        )
        self.inactive_user_item = PortfolioProject.objects.create(
            user=self.user_inactive,
            title='Inactive User Item',
            description='Tidak boleh muncul.',
        )
        self.admin_item = PortfolioProject.objects.create(
            user=self.user_admin,
            title='Admin Item',
            description='Tidak boleh muncul.',
        )
        taken_down_proj = Project.objects.create(
            initiator=self.user_a,
            title='Taken Down Source Project',
            problem_statement='Masalah',
            target_output='Output',
            state=ProjectState.COMPLETED,
            is_work_finished=True,
            is_taken_down=True,
        )
        self.taken_down_source_item = PortfolioProject.objects.create(
            user=self.user_a,
            source_project=taken_down_proj,
            title='Synced Taken Down Item',
            description='Sumber di-takedown.',
        )

    def test_queryset_filters_visibility_moderation_and_roles(self):
        ids = list(get_public_showcase_queryset().values_list('id', flat=True))
        self.assertEqual(set(ids), {self.no_slug_item.id, self.visible_item.id})
        # Newest first
        self.assertEqual(ids[0], self.no_slug_item.id)
        self.assertEqual(ids[1], self.visible_item.id)

    def test_queryset_search_matches_project_and_creator_fields(self):
        self.assertEqual(
            list(get_public_showcase_queryset('Kuning').values_list('id', flat=True)),
            [self.visible_item.id],
        )
        self.assertEqual(
            list(get_public_showcase_queryset('andi.pratama').values_list('id', flat=True)),
            [self.visible_item.id],
        )
        self.assertEqual(
            list(get_public_showcase_queryset('Teknik Mesin').values_list('id', flat=True)),
            [self.no_slug_item.id],
        )
        self.assertEqual(
            list(get_public_showcase_queryset('TidakAdaHasil').values_list('id', flat=True)),
            [],
        )
