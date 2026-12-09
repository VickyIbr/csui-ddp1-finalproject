import uuid

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import AccountRole, UserProfile
from apps.execution.models import PeerReview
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

        admin_user = get_user_model().objects.create_user(username='studio.admin')
        UserProfile.objects.create(
            user=admin_user,
            account_role=AccountRole.ADMIN,
            display_name='Admin',
            contact_email='adm.studio@ui.ac.id',
        )
        self.client.force_login(admin_user)
        admin_res = self.client.post(url)
        self.assertEqual(admin_res.status_code, 403)

        bad_uuid_res = self.client.post('/portfolio/projects/not-a-uuid/showcase-visibility/')
        self.assertEqual(bad_uuid_res.status_code, 404)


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

        # If a tampered POST omits hide_from_showcase while is_visible=False, error alert renders
        err_res = self.client.post(
            reverse('portfolio:project_edit', args=[self.manual_hidden.id]),
            {
                'title': 'Proyek Tersembunyi',
                'description': 'Mencoba aktifkan pameran.',
            },
        )
        self.assertEqual(err_res.status_code, 400)
        self.assertContains(
            err_res,
            'Aktifkan visibilitas portofolio terlebih dahulu sebelum menampilkan proyek di Pameran.',
            status_code=400,
        )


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


class ShowcasePublicViewTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user_a = User.objects.create_user(username='pub.a')
        UserProfile.objects.create(
            user=self.user_a,
            display_name='Citra Lestari',
            contact_email='citra.rahasia@ui.ac.id',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            slug='citra.ui',
        )
        self.user_no_slug = User.objects.create_user(username='pub.noslug')
        UserProfile.objects.create(
            user=self.user_no_slug,
            display_name='Deni Tanpa Slug',
            contact_email='deni.rahasia@ui.ac.id',
            faculty='Fakultas Ekonomi dan Bisnis',
            study_program='Manajemen',
            slug=None,
        )
        self.user_takedown = User.objects.create_user(username='pub.td')
        UserProfile.objects.create(
            user=self.user_takedown,
            display_name='Takedown Creator',
            contact_email='td.rahasia@ui.ac.id',
            slug='td.creator',
            is_portfolio_taken_down=True,
        )
        self.user_inactive = User.objects.create_user(username='pub.inact', is_active=False)
        UserProfile.objects.create(
            user=self.user_inactive,
            display_name='Inactive Creator',
            contact_email='inact@ui.ac.id',
            slug='inact.creator',
        )
        self.user_admin = User.objects.create_user(username='pub.adm')
        UserProfile.objects.create(
            user=self.user_admin,
            account_role=AccountRole.ADMIN,
            display_name='Admin Creator',
            contact_email='adm@ui.ac.id',
        )

        self.visible_repo = PortfolioProject.objects.create(
            user=self.user_a,
            title='Aplikasi Jadwal Kuliah',
            description='Sinkronisasi jadwal SIAK.',
            role_title='Lead Engineer',
            project_url='https://github.com/citra/jadwal',
        )
        self.visible_no_slug = PortfolioProject.objects.create(
            user=self.user_no_slug,
            title='Analisis UMKM Kampus',
            description='Riset UMKM sekitar Depok.',
            project_url='https://umkm.example.id',
        )
        self.hidden_opt_out = PortfolioProject.objects.create(
            user=self.user_a,
            title='Proyek Rahasia Opt-Out',
            description='Disembunyikan dari pameran.',
            hide_from_showcase=True,
        )
        self.hidden_portfolio = PortfolioProject.objects.create(
            user=self.user_a,
            title='Proyek Portofolio Nonaktif',
            description='Tidak tampil di portofolio.',
            is_visible=False,
            hide_from_showcase=True,
        )
        self.takedown_portfolio_item = PortfolioProject.objects.create(
            user=self.user_takedown,
            title='Karya Portofolio Takedown',
            description='Harus tersembunyi.',
        )
        taken_down_proj = Project.objects.create(
            initiator=self.user_a,
            title='Proyek Rekrutmen Takedown',
            problem_statement='Masalah',
            target_output='Output',
            state=ProjectState.COMPLETED,
            is_work_finished=True,
            is_taken_down=True,
        )
        self.takedown_source_item = PortfolioProject.objects.create(
            user=self.user_a,
            source_project=taken_down_proj,
            title='Karya Sumber Takedown',
            description='Harus tersembunyi.',
        )
        self.inactive_item = PortfolioProject.objects.create(
            user=self.user_inactive,
            title='Karya Akun Nonaktif',
            description='Harus tersembunyi.',
        )
        self.admin_item = PortfolioProject.objects.create(
            user=self.user_admin,
            title='Karya Akun Admin',
            description='Harus tersembunyi.',
        )

    def test_anonymous_can_access_showcase_list_without_redirect(self):
        res = self.client.get(reverse('showcase_list'))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Aplikasi Jadwal Kuliah')
        self.assertContains(res, 'Analisis UMKM Kampus')
        self.assertNotContains(res, 'Proyek Rahasia Opt-Out')
        self.assertNotContains(res, 'Proyek Portofolio Nonaktif')
        self.assertNotContains(res, 'Karya Portofolio Takedown')
        self.assertNotContains(res, 'Karya Sumber Takedown')
        self.assertNotContains(res, 'Karya Akun Nonaktif')
        self.assertNotContains(res, 'Karya Akun Admin')
        self.assertNotContains(res, 'citra.rahasia@ui.ac.id')
        self.assertNotContains(res, 'deni.rahasia@ui.ac.id')

    def test_showcase_list_renders_column_and_grid_view_controls(self):
        res = self.client.get(reverse('showcase_list'))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'cm_showcase_view')
        self.assertContains(res, "setView('list')")
        self.assertContains(res, "setView('grid')")
        self.assertContains(res, 'Tampilan kolom')
        self.assertContains(res, 'Tampilan grid')

    def test_showcase_list_handles_creator_without_slug(self):
        res = self.client.get(reverse('showcase_list'))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Deni Tanpa Slug')
        self.assertContains(res, 'Fakultas Ekonomi dan Bisnis')

    def test_showcase_list_htmx_search_and_empty_state(self):
        res = self.client.get(
            f"{reverse('showcase_list')}?q=Jadwal",
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(res.status_code, 200)
        self.assertNotContains(res, '<!DOCTYPE html>')
        self.assertContains(res, 'Aplikasi Jadwal Kuliah')
        self.assertNotContains(res, 'Analisis UMKM Kampus')
        self.assertEqual(res['HX-Push-Url'], '/showcase/?q=Jadwal')

        empty_res = self.client.get(
            f"{reverse('showcase_list')}?q=KataKunciTidakAda",
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(empty_res.status_code, 200)
        self.assertContains(empty_res, 'Tidak ada karya yang cocok dengan')
        self.assertContains(empty_res, 'Reset Pencarian')

    def test_showcase_list_history_restore_and_boosted_return_full_document(self):
        restore_res = self.client.get(
            reverse('showcase_list'),
            HTTP_HX_REQUEST='true',
            HTTP_HX_HISTORY_RESTORE_REQUEST='true',
        )
        self.assertEqual(restore_res.status_code, 200)
        self.assertContains(restore_res, '<!DOCTYPE html>')

        boosted_res = self.client.get(
            reverse('showcase_list'),
            HTTP_HX_REQUEST='true',
            HTTP_HX_BOOSTED='true',
        )
        self.assertEqual(boosted_res.status_code, 200)
        self.assertContains(boosted_res, '<!DOCTYPE html>')

    def test_showcase_list_pagination_and_first_run_empty_state(self):
        for idx in range(13):
            PortfolioProject.objects.create(
                user=self.user_a,
                title=f'Extra Showcase #{idx}',
                description='Deskripsi tambahan.',
            )
        page2_res = self.client.get(
            f"{reverse('showcase_list')}?page=2",
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(page2_res.status_code, 200)
        self.assertEqual(page2_res['HX-Push-Url'], '/showcase/?page=2')
        self.assertContains(page2_res, 'Halaman 2 dari 2')

        PortfolioProject.objects.all().delete()
        first_run_res = self.client.get(reverse('showcase_list'))
        self.assertEqual(first_run_res.status_code, 200)
        self.assertContains(first_run_res, 'Belum ada karya yang tampil di Pameran')


class ShowcaseDetailViewTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user_a = User.objects.create_user(username='det.a')
        UserProfile.objects.create(
            user=self.user_a,
            display_name='Dewi Anggraini',
            contact_email='dewi.rahasia@ui.ac.id',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            slug='dewi.ui',
        )
        self.user_no_slug = User.objects.create_user(username='det.noslug')
        UserProfile.objects.create(
            user=self.user_no_slug,
            display_name='Eka Tanpa Slug',
            contact_email='eka.rahasia@ui.ac.id',
            faculty='Fakultas Teknik',
            study_program='Teknik Sipil',
            slug=None,
        )
        self.repo_project = PortfolioProject.objects.create(
            user=self.user_a,
            title='UI Route Optimizer',
            description='Optimasi rute pejalan kaki di kampus.',
            role_title='Algorithm Lead',
            project_url='https://github.com/dewi/route-opt',
        )
        self.demo_no_slug_project = PortfolioProject.objects.create(
            user=self.user_no_slug,
            title='Jembatan Pintar Depok',
            description='Monitoring getaran jembatan.',
            project_url='https://jembatan.ui.ac.id',
        )
        self.hidden_opt_out = PortfolioProject.objects.create(
            user=self.user_a,
            title='Hidden Opt Out',
            description='Tidak boleh dibuka.',
            hide_from_showcase=True,
        )
        self.hidden_portfolio = PortfolioProject.objects.create(
            user=self.user_a,
            title='Hidden Portfolio',
            description='Tidak boleh dibuka.',
            is_visible=False,
            hide_from_showcase=True,
        )

    def test_showcase_detail_renders_full_page_and_htmx_modal(self):
        url = reverse('showcase_detail', args=[self.repo_project.id])
        page_res = self.client.get(url)
        self.assertEqual(page_res.status_code, 200)
        self.assertContains(page_res, '<!DOCTYPE html>')
        self.assertContains(page_res, 'UI Route Optimizer')
        self.assertContains(page_res, 'Optimasi rute pejalan kaki di kampus.')
        self.assertContains(page_res, 'Dewi Anggraini')
        self.assertContains(page_res, 'Lihat Repository')
        self.assertNotContains(page_res, 'dewi.rahasia@ui.ac.id')

        modal_res = self.client.get(url, HTTP_HX_REQUEST='true')
        self.assertEqual(modal_res.status_code, 200)
        self.assertNotContains(modal_res, '<!DOCTYPE html>')
        self.assertContains(modal_res, 'role="dialog"')
        self.assertContains(modal_res, 'UI Route Optimizer')
        self.assertContains(modal_res, 'Lihat Repository')
        self.assertContains(modal_res, 'Buka Halaman Penuh')
        self.assertNotContains(modal_res, 'dewi.rahasia@ui.ac.id')

    def test_showcase_detail_renders_demo_label_and_creator_without_slug(self):
        url = reverse('showcase_detail', args=[self.demo_no_slug_project.id])
        res = self.client.get(url)
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Eka Tanpa Slug')
        self.assertContains(res, 'Lihat Demo / Tautan')
        self.assertNotContains(res, 'eka.rahasia@ui.ac.id')

    def test_showcase_detail_returns_404_for_hidden_moderated_or_missing(self):
        user_td = get_user_model().objects.create_user(username='det.td')
        UserProfile.objects.create(
            user=user_td,
            display_name='TD',
            contact_email='td@ui.ac.id',
            is_portfolio_taken_down=True,
        )
        td_item = PortfolioProject.objects.create(
            user=user_td,
            title='TD Item',
            description='Desc',
        )
        td_source = Project.objects.create(
            initiator=self.user_a,
            title='TD Source',
            problem_statement='P',
            target_output='O',
            state=ProjectState.COMPLETED,
            is_work_finished=True,
            is_taken_down=True,
        )
        td_source_item = PortfolioProject.objects.create(
            user=self.user_a,
            source_project=td_source,
            title='TD Source Item',
            description='Desc',
        )
        user_inact = get_user_model().objects.create_user(username='det.inact', is_active=False)
        UserProfile.objects.create(user=user_inact, display_name='Inact', contact_email='i@ui.ac.id')
        inact_item = PortfolioProject.objects.create(user=user_inact, title='Inact', description='Desc')

        user_adm = get_user_model().objects.create_user(username='det.adm')
        UserProfile.objects.create(
            user=user_adm,
            account_role=AccountRole.ADMIN,
            display_name='Adm',
            contact_email='adm.det@ui.ac.id',
        )
        adm_item = PortfolioProject.objects.create(user=user_adm, title='Adm Item', description='Desc')

        for blocked_id in (
            self.hidden_opt_out.id,
            self.hidden_portfolio.id,
            td_item.id,
            td_source_item.id,
            inact_item.id,
            adm_item.id,
            uuid.uuid4(),
        ):
            res = self.client.get(reverse('showcase_detail', args=[blocked_id]))
            self.assertEqual(res.status_code, 404, f'Expected 404 for {blocked_id}')

        self.assertEqual(self.client.get('/showcase/not-a-uuid/').status_code, 404)

    def test_showcase_detail_history_restore_boosted_and_synced_reviews(self):
        project = Project.objects.create(
            initiator=self.user_a,
            title='Kolaborasi Lintas Fakultas',
            problem_statement='Masalah',
            target_output='Output',
            state=ProjectState.COMPLETED,
            is_work_finished=True,
        )
        synced_item = PortfolioProject.objects.create(
            user=self.user_a,
            source_project=project,
            title='Kolaborasi Lintas Fakultas',
            description='Proyek kolaborasi selesai.',
            role_title='Leader',
        )
        PeerReview.objects.create(
            project=project,
            reviewer=self.user_no_slug,
            reviewee=self.user_a,
            comment='Sangat kolaboratif dan tepat waktu.',
            is_revealed=True,
        )
        url = reverse('showcase_detail', args=[synced_item.id])

        restore_res = self.client.get(
            url,
            HTTP_HX_REQUEST='true',
            HTTP_HX_HISTORY_RESTORE_REQUEST='true',
        )
        self.assertEqual(restore_res.status_code, 200)
        self.assertContains(restore_res, '<!DOCTYPE html>')
        self.assertContains(restore_res, 'Sangat kolaboratif dan tepat waktu.')

        boosted_res = self.client.get(
            url,
            HTTP_HX_REQUEST='true',
            HTTP_HX_BOOSTED='true',
        )
        self.assertEqual(boosted_res.status_code, 200)
        self.assertContains(boosted_res, '<!DOCTYPE html>')

        modal_res = self.client.get(url, HTTP_HX_REQUEST='true')
        self.assertEqual(modal_res.status_code, 200)
        self.assertNotContains(modal_res, '<!DOCTYPE html>')
        self.assertContains(modal_res, 'Sangat kolaboratif dan tepat waktu.')


class ShowcaseNavigationTests(TestCase):
    def test_landing_and_showcase_include_pameran_navigation_links(self):
        landing_res = self.client.get(reverse('core:landing'))
        self.assertEqual(landing_res.status_code, 200)
        self.assertContains(landing_res, 'href="/showcase/"')
        self.assertContains(landing_res, 'Pameran')

        showcase_res = self.client.get(reverse('showcase_list'))
        self.assertEqual(showcase_res.status_code, 200)
        self.assertContains(showcase_res, 'href="/showcase/"')
        self.assertContains(showcase_res, 'aria-current="page"')
