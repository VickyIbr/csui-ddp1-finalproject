import io
import os
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from apps.accounts.models import AccountRole, UserProfile
from apps.execution.services import submit_peer_review
from apps.portfolio.models import (
    MAX_PORTFOLIO_PROJECT_IMAGES,
    PortfolioMode,
    PortfolioPage,
    PortfolioProject,
    PortfolioProjectImage,
)
from apps.projects.models import Project, ProjectMembership, ProjectRole
from apps.projects.services import close_recruitment, complete_project, publish_project
from apps.talents.models import Skill, SkillCategory, UserSkill


def _make_test_image(width: int = 800, height: int = 600, with_exif: bool = False) -> SimpleUploadedFile:
    img = Image.new('RGB', (width, height), (34, 139, 230))
    buf = io.BytesIO()
    if with_exif:
        exif = img.getexif()
        exif[0x010E] = 'SecretCameraModel'
        img.save(buf, format='JPEG', exif=exif.tobytes())
        return SimpleUploadedFile('doc.jpg', buf.getvalue(), content_type='image/jpeg')
    img.save(buf, format='PNG')
    return SimpleUploadedFile('doc.png', buf.getvalue(), content_type='image/png')


class PortfolioViewsAndSecurityTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='tirta.ui')
        self.profile = UserProfile.objects.create(
            user=self.user,
            display_name='Tirta UI',
            contact_email='tirta.priv@ui.ac.id',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            slug='tirta',
            headline='Fullstack & UI/UX',
            bio='Suka proyek lintas fakultas.',
            availability_notes='Banyak waktu di hari Sabtu',
        )
        skill = Skill.objects.create(name='FastAPI', category=SkillCategory.TECH)
        UserSkill.objects.create(user=self.user, skill=skill, display_order=0)

    def test_anonymous_public_profile_default_card_privacy_and_404(self):
        res = self.client.get(reverse('public_profile', args=['tirta']))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'FastAPI')
        self.assertNotContains(res, '<iframe')
        self.assertNotContains(res, 'Reputasi')
        self.assertNotContains(res, 'S_rep')
        self.assertNotContains(res, 'tirta.priv@ui.ac.id')
        self.assertNotContains(res, 'Proyek Terverifikasi CampuMatch')

        missing = self.client.get(reverse('public_profile', args=['tidak_ada']))
        self.assertEqual(missing.status_code, 404)

    def test_anonymous_portfolio_editor_redirects_to_login(self):
        res = self.client.get(reverse('portfolio:editor'))
        self.assertEqual(res.status_code, 302)
        self.assertIn('/accounts/login/', res['Location'])

    def test_custom_html_mode_rendering_fallback_takedown_and_raw_404(self):
        PortfolioProject.objects.create(
            user=self.user,
            title='Kampus Kustom',
            description='Proyek uji kustom.',
            is_visible=True,
        )
        page = PortfolioPage.objects.create(
            user=self.user,
            mode=PortfolioMode.CUSTOM_HTML,
            raw_html='{% for project in projects %}<h2>{{ project.title }}</h2>{% endfor %}',
            raw_css='h2 { color: #1D4ED8; }',
            sanitized_html='',
        )

        public_res = self.client.get(reverse('public_profile', args=['tirta']))
        self.assertEqual(public_res.status_code, 200)
        self.assertTrue(public_res.context['custom_portfolio_active'])
        self.assertIn('Kampus Kustom', public_res.context['custom_portfolio_srcdoc'])
        self.assertNotContains(public_res, 'Navigasi utama')
        self.assertNotContains(public_res, 'Tentang &amp; Tautan')
        self.assertNotContains(public_res, 'Top Skills')
        self.assertNotContains(public_res, 'cm-dot-grid')
        self.assertNotContains(public_res, 'FastAPI')

        # Invalid template syntax falls back safely to built-in project cards
        page.raw_html = '{% for x in projects %}broken'
        page.save(update_fields=['raw_html'])
        fallback_res = self.client.get(reverse('public_profile', args=['tirta']))
        self.assertEqual(fallback_res.status_code, 200)
        self.assertFalse(fallback_res.context['custom_portfolio_active'])
        self.assertContains(fallback_res, 'Kampus Kustom')
        self.assertContains(fallback_res, 'FastAPI')

        # Raw endpoint remains disabled (404) because srcdoc sandbox replaces it
        raw_res = self.client.get(reverse('portfolio:raw', args=['tirta']))
        self.assertEqual(raw_res.status_code, 404)

        # Takedown still returns 404 even when CUSTOM_HTML mode is active
        page.raw_html = '{% for project in projects %}<h2>{{ project.title }}</h2>{% endfor %}'
        page.save(update_fields=['raw_html'])
        self.profile.is_portfolio_taken_down = True
        self.profile.save(update_fields=['is_portfolio_taken_down'])
        takedown_res = self.client.get(reverse('public_profile', args=['tirta']))
        self.assertEqual(takedown_res.status_code, 404)
        self.profile.is_portfolio_taken_down = False
        self.profile.save(update_fields=['is_portfolio_taken_down'])

        # Editor POST switches display mode and preserves built-in fallback
        self.client.force_login(self.user)
        post_res = self.client.post(
            reverse('portfolio:editor'),
            {'mode': PortfolioMode.PROFILE_CARD},
        )
        self.assertRedirects(post_res, reverse('portfolio:editor'))
        page.refresh_from_db()
        self.assertEqual(page.mode, PortfolioMode.PROFILE_CARD)

        post_custom = self.client.post(
            reverse('portfolio:editor'),
            {'mode': PortfolioMode.CUSTOM_HTML},
        )
        self.assertRedirects(post_custom, reverse('portfolio:editor'))
        page.refresh_from_db()
        self.assertEqual(page.mode, PortfolioMode.CUSTOM_HTML)

    def test_dot_slug_identity_month_periods_reordering_and_takedown(self):
        self.client.force_login(self.user)
        slug_res = self.client.post(
            reverse('talents:profile_edit'),
            {
                'slug': 'john.doe',
                'contact_email': 'john.doe@ui.ac.id',
                'faculty': 'Fakultas Ilmu Komputer',
                'study_program': 'Ilmu Komputer',
                'weekly_available_hours': 10,
                'availability_notes': 'Banyak waktu di hari Sabtu',
                'avatar_mode': 'ILLUSTRATION',
                'avatar_style': 'notionists',
            },
        )
        self.assertRedirects(slug_res, reverse('talents:profile_edit'))

        # LinkedIn username automatically expanded to https://linkedin.com/in/<username>
        id_res = self.client.post(
            reverse('portfolio:identity_update'),
            {
                'headline': 'Product Builder',
                'bio': 'Deskripsi portofolio.',
                'linkedin': 'johndoe',
                'website': 'https://johndoe.dev',
            },
        )
        self.assertRedirects(id_res, reverse('portfolio:editor'))
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.slug, 'john.doe')
        self.assertEqual(
            self.profile.social_links,
            {'linkedin': 'https://linkedin.com/in/johndoe', 'website': 'https://johndoe.dev'},
        )

        # Inverted months rejected with 400
        bad_res = self.client.post(
            reverse('portfolio:project_add'),
            {
                'title': 'Proyek Terbalik',
                'start_month': '2026-12',
                'end_month': '2026-06',
                'description': 'Periode tidak valid.',
            },
        )
        self.assertEqual(bad_res.status_code, 400)

        # Valid month period + second ongoing project
        add_res = self.client.post(
            reverse('portfolio:project_add'),
            {
                'title': 'Aplikasi Jadwal Kuliah',
                'role_title': 'Backend Engineer',
                'start_month': '2026-09',
                'end_month': '2026-12',
                'description': 'Otomatisasi sinkronisasi jadwal.',
                'project_url': 'https://github.com/johndoe/jadwal',
            },
        )
        self.assertRedirects(add_res, reverse('portfolio:editor'))
        item1 = PortfolioProject.objects.get(user=self.user, title='Aplikasi Jadwal Kuliah')
        self.assertEqual(item1.timeframe_display, 'Sep 2026 - Des 2026')

        self.client.post(
            reverse('portfolio:project_add'),
            {
                'title': 'Riset AI Kampus',
                'role_title': 'Researcher',
                'start_month': '2026-01',
                'is_ongoing': 'on',
                'description': 'Eksplorasi NLP bahasa Indonesia.',
            },
        )
        item2 = PortfolioProject.objects.get(user=self.user, title='Riset AI Kampus')
        self.assertEqual(item2.timeframe_display, 'Jan 2026 - Sekarang')

        # Reorder item2 above item1
        reorder_res = self.client.post(
            reverse('portfolio:project_reorder'),
            {'move_id': str(item2.id), 'direction': 'up'},
        )
        self.assertRedirects(reorder_res, reverse('portfolio:editor'))
        item1.refresh_from_db()
        item2.refresh_from_db()
        self.assertEqual(item2.display_order, 0)
        self.assertEqual(item1.display_order, 1)

        # Edit project item1
        edit_res = self.client.post(
            reverse('portfolio:project_edit', args=[item1.id]),
            {
                'title': 'Aplikasi Jadwal UI v2',
                'role_title': 'Lead Engineer',
                'start_month': '2026-10',
                'end_month': '2026-12',
                'description': 'Versi dua.',
                'project_url': 'https://github.com/johndoe/jadwal-v2',
            },
        )
        self.assertRedirects(edit_res, reverse('portfolio:editor'))

        self.client.logout()
        pub_res = self.client.get(reverse('public_profile', args=['john.doe']))
        self.assertEqual(pub_res.status_code, 200)
        self.assertContains(pub_res, 'Aplikasi Jadwal UI v2')
        self.assertContains(pub_res, 'Okt 2026 - Des 2026')
        self.assertContains(pub_res, 'Jan 2026 - Sekarang')
        self.assertNotContains(pub_res, 'john.doe@ui.ac.id')

        # Other user cannot delete item (404); ADMIN blocked from /portfolio/edit/ (403)
        User = get_user_model()
        other = User.objects.create_user(username='other.port')
        UserProfile.objects.create(
            user=other,
            account_role=AccountRole.USER,
            display_name='Other Port',
            slug='other.port',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            contact_email='other.port@ui.ac.id',
        )
        self.client.force_login(other)
        self.assertEqual(self.client.post(reverse('portfolio:project_delete', args=[item1.id])).status_code, 404)

        admin_user = User.objects.create_user(username='admin.port', email='adminp@ui.ac.id', password='x', is_staff=True)
        UserProfile.objects.create(user=admin_user, account_role=AccountRole.ADMIN)
        self.client.force_login(admin_user)
        self.assertEqual(self.client.get(reverse('portfolio:editor')).status_code, 403)

        # Soft takedown returns 404 unavailable notice to public
        self.client.logout()
        self.profile.is_portfolio_taken_down = True
        self.profile.portfolio_takedown_reason = 'Melanggar ketentuan'
        self.profile.save()
        taken_down_res = self.client.get(reverse('public_profile', args=['john.doe']))
        self.assertEqual(taken_down_res.status_code, 404)
        self.assertContains(taken_down_res, 'Portofolio Tidak Tersedia', status_code=404)

        # Owner deletes manual project cleanly
        self.client.force_login(self.user)
        del_res = self.client.post(reverse('portfolio:project_delete', args=[item1.id]))
        self.assertRedirects(del_res, reverse('portfolio:editor'))
        self.assertFalse(PortfolioProject.objects.filter(pk=item1.id).exists())

    def test_4_3_gallery_max_5_webp_exif_strip_and_storage_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                self.client.force_login(self.user)
                self.client.post(
                    reverse('portfolio:project_add'),
                    {
                        'title': 'Galeri Karya',
                        'start_month': '2026-05',
                        'description': 'Uji dokumentasi 4:3.',
                    },
                )
                item = PortfolioProject.objects.get(user=self.user, title='Galeri Karya')

                for idx in range(MAX_PORTFOLIO_PROJECT_IMAGES):
                    res = self.client.post(
                        reverse('portfolio:project_image_add', args=[item.id]),
                        {'image': _make_test_image(900, 600, with_exif=(idx == 0))},
                    )
                    self.assertRedirects(res, reverse('portfolio:editor'))

                self.assertEqual(item.images.count(), MAX_PORTFOLIO_PROJECT_IMAGES)

                # 6th image rejected cleanly
                over_res = self.client.post(
                    reverse('portfolio:project_image_add', args=[item.id]),
                    {'image': _make_test_image(800, 600)},
                    follow=True,
                )
                self.assertEqual(item.images.count(), MAX_PORTFOLIO_PROJECT_IMAGES)
                self.assertContains(over_res, f'Maksimal {MAX_PORTFOLIO_PROJECT_IMAGES}')

                # First image converted to UUID WebP with EXIF stripped & 4:3 dimensions
                first_img = item.images.first()
                self.assertTrue(first_img.image.name.startswith('portfolio/'))
                self.assertTrue(first_img.image.name.endswith('.webp'))
                img_path = first_img.image.path
                self.assertTrue(os.path.exists(img_path))
                with Image.open(img_path) as saved:
                    self.assertEqual(saved.format, 'WEBP')
                    self.assertEqual(len(saved.getexif()), 0)
                    w, h = saved.size
                    self.assertAlmostEqual(w / h, 4 / 3, places=2)

                # Deleting image deletes backing storage file
                del_img_res = self.client.post(reverse('portfolio:project_image_delete', args=[first_img.id]))
                self.assertRedirects(del_img_res, reverse('portfolio:editor'))
                self.assertFalse(PortfolioProjectImage.objects.filter(pk=first_img.id).exists())
                self.assertFalse(os.path.exists(img_path))

    def test_synced_project_non_deletable_visibility_and_revealed_peer_reviews(self):
        User = get_user_model()
        leader = User.objects.create_user(username='leader.rev')
        UserProfile.objects.create(
            user=leader,
            display_name='Leader Reviewer',
            contact_email='leader.rev@ui.ac.id',
            slug='leader.rev',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
        )
        proj = Project.objects.create(
            initiator=leader,
            title='Proyek Sinkron Kampus',
            category='Kompetisi / Lomba',
            problem_statement='Kolaborasi riset bersama.',
            target_output='Publikasi & Demo',
        )
        role = ProjectRole.objects.create(project=proj, title='Frontend Dev', slots=1, min_hours_per_week=5)
        publish_project(proj, leader)
        ProjectMembership.objects.create(project=proj, role=role, user=self.user)
        close_recruitment(proj, leader)
        complete_project(proj, leader)
        proj.refresh_from_db()

        submit_peer_review(
            proj,
            leader,
            self.user,
            'Komponen UI dibuat sangat rapi, responsif, dan tepat waktu.',
        )

        synced_item = PortfolioProject.objects.get(user=self.user, source_project=proj)
        self.assertTrue(synced_item.is_synced)

        # Direct Publish peer review appears immediately on public profile
        pub_revealed = self.client.get(reverse('public_profile', args=['tirta']))
        self.assertContains(pub_revealed, 'Proyek Sinkron Kampus')
        self.assertContains(pub_revealed, 'Terverifikasi CampuMatch')
        self.assertContains(pub_revealed, 'Komponen UI dibuat sangat rapi, responsif, dan tepat waktu.')
        self.assertContains(pub_revealed, 'Leader Reviewer')

        # Owner cannot edit or delete synced project (403), and Edit button is hidden
        self.client.force_login(self.user)
        manual_item = PortfolioProject.objects.create(
            user=self.user,
            title='Proyek Manual Uji',
            description='Karya manual.',
        )
        editor_res = self.client.get(reverse('portfolio:editor'))
        self.assertNotContains(editor_res, f'?edit_project={synced_item.id}')
        self.assertContains(editor_res, f'?edit_project={manual_item.id}#portfolio-project-form')

        edit_banner_res = self.client.get(f"{reverse('portfolio:editor')}?edit_project={manual_item.id}")
        self.assertContains(edit_banner_res, 'Sedang mengedit:')

        ignored_synced_edit = self.client.get(f"{reverse('portfolio:editor')}?edit_project={synced_item.id}")
        self.assertNotContains(ignored_synced_edit, 'Sedang mengedit:')

        edit_synced_post = self.client.post(
            reverse('portfolio:project_edit', args=[synced_item.id]),
            {'title': 'Judul Diubah', 'description': 'Deskripsi diubah.'},
        )
        self.assertEqual(edit_synced_post.status_code, 403)

        del_synced_res = self.client.post(reverse('portfolio:project_delete', args=[synced_item.id]))
        self.assertEqual(del_synced_res.status_code, 403)
        self.assertTrue(PortfolioProject.objects.filter(pk=synced_item.id).exists())

        vis_res = self.client.post(reverse('portfolio:project_visibility', args=[synced_item.id]))
        self.assertRedirects(vis_res, reverse('portfolio:editor'))
        synced_item.refresh_from_db()
        self.assertFalse(synced_item.is_visible)

        self.client.logout()
        pub_after_hide = self.client.get(reverse('public_profile', args=['tirta']))
        self.assertNotContains(pub_after_hide, 'Proyek Sinkron Kampus')

    def test_inactive_user_returns_404_on_public_profile_and_raw_view(self):
        self.user.is_active = False
        self.user.save(update_fields=['is_active'])
        self.assertEqual(self.client.get(reverse('public_profile', args=['tirta'])).status_code, 404)
        self.assertEqual(self.client.get(reverse('portfolio:raw', args=['tirta'])).status_code, 404)

    def test_incomplete_profile_redirects_from_portfolio_studio_routes(self):
        User = get_user_model()
        incomplete = User.objects.create_user(username='incomp.port', email='incomp.port@ui.ac.id')
        UserProfile.objects.create(user=incomplete, account_role=AccountRole.USER, display_name='Incomp Port')
        admin_user = User.objects.create_user(username='adm.port', email='adm.port@ui.ac.id', is_staff=True)
        UserProfile.objects.create(user=admin_user, account_role=AccountRole.ADMIN, display_name='Adm Port')

        self.client.force_login(incomplete)
        get_res = self.client.get(reverse('portfolio:editor'))
        self.assertRedirects(get_res, reverse('talents:profile_edit'), fetch_redirect_response=False)

        id_res = self.client.post(
            reverse('portfolio:identity_update'),
            {'headline': 'Hacked Headline', 'bio': 'Hacked Bio'},
        )
        self.assertRedirects(id_res, reverse('talents:profile_edit'), fetch_redirect_response=False)

        add_res = self.client.post(
            reverse('portfolio:project_add'),
            {'title': 'Should Not Create', 'description': 'Blocked'},
        )
        self.assertRedirects(add_res, reverse('talents:profile_edit'), fetch_redirect_response=False)
        self.assertFalse(PortfolioProject.objects.filter(user=incomplete).exists())

        self.client.force_login(admin_user)
        self.assertEqual(self.client.get(reverse('portfolio:editor')).status_code, 403)
