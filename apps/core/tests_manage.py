from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import AccountRole, UserProfile
from apps.core.models import (
    Announcement,
    ModerationAudit,
    ModerationTargetType,
    Notification,
    NotificationType,
    SiteConfig,
)
from apps.projects.models import CategoryRecommendation, Project, ProjectState
from apps.talents.models import Skill, SkillCategory


class ManageDashboardRBACAndModerationTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='campus.user', email='campus.user@ui.ac.id')
        self.user_profile = UserProfile.objects.create(
            user=self.user,
            account_role=AccountRole.USER,
            display_name='Campus User',
            slug='campus.user',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
        )

        self.admin = User.objects.create_user(
            username='admin.ops',
            email='admin.ops@ui.ac.id',
            password='StrongPassword123!',
            is_staff=False,
        )
        UserProfile.objects.create(
            user=self.admin,
            account_role=AccountRole.ADMIN,
            display_name='Admin Ops',
        )

        self.superadmin = User.objects.create_superuser(
            username='super.ops',
            email='super.ops@ui.ac.id',
            password='StrongPassword123!',
        )
        UserProfile.objects.create(
            user=self.superadmin,
            account_role=AccountRole.SUPER_ADMIN,
            display_name='Super Ops',
        )

        self.project = Project.objects.create(
            initiator=self.user,
            title='Proyek Moderasi',
            category='Kompetisi / Lomba',
            problem_statement='Kolaborasi riset.',
            target_output='Prototipe',
            state=ProjectState.OPEN_RECRUITMENT,
        )

    def test_role_access_boundaries_for_manage_routes(self):
        # Anonymous redirects to login
        anon = self.client.get(reverse('manage:dashboard'))
        self.assertEqual(anon.status_code, 302)
        self.assertIn('/accounts/login/', anon['Location'])

        # Regular USER gets 403 on /manage/
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('manage:dashboard')).status_code, 403)

        # ADMIN accesses dashboard, announcements, moderation, catalog, but gets 403 on /manage/admins/
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('manage:dashboard')).status_code, 200)
        self.assertEqual(self.client.get(reverse('manage:announcements')).status_code, 200)
        self.assertEqual(self.client.get(reverse('manage:moderation')).status_code, 200)
        self.assertEqual(self.client.get(reverse('manage:catalog')).status_code, 200)
        self.assertEqual(self.client.get(reverse('manage:admins')).status_code, 403)

        # SUPER_ADMIN accesses /manage/admins/
        self.client.force_login(self.superadmin)
        self.assertEqual(self.client.get(reverse('manage:admins')).status_code, 200)

    def test_announcements_crud_and_global_visibility_toggle(self):
        self.client.force_login(self.admin)
        create_res = self.client.post(
            reverse('manage:announcements'),
            {
                'title': 'Pendaftaran Gemastik Dibuka',
                'summary': 'Segera bentuk tim lintas fakultas.',
                'content': 'Detail lengkap pendaftaran Gemastik tahun ini.',
                'is_published': 'on',
            },
        )
        self.assertRedirects(create_res, reverse('manage:announcements'))
        ann = Announcement.objects.get(title='Pendaftaran Gemastik Dibuka')
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.user,
                notification_type=NotificationType.BROADCAST,
                title='Pendaftaran Gemastik Dibuka',
            ).exists()
        )

        # Public sees announcement when enabled
        self.client.logout()
        list_res = self.client.get(reverse('core:announcement_list'))
        self.assertEqual(list_res.status_code, 200)
        self.assertContains(list_res, 'Pendaftaran Gemastik Dibuka')
        self.assertEqual(
            self.client.get(reverse('core:announcement_detail', args=[ann.slug])).status_code,
            200,
        )

        # Admin toggles announcements off -> public gets 404
        self.client.force_login(self.admin)
        self.client.post(reverse('manage:announcements_toggle'))
        self.assertFalse(SiteConfig.get_solo().announcements_enabled)

        self.client.logout()
        self.assertEqual(self.client.get(reverse('core:announcement_list')).status_code, 404)
        self.assertEqual(
            self.client.get(reverse('core:announcement_detail', args=[ann.slug])).status_code,
            404,
        )

    def test_project_and_portfolio_soft_takedown_and_restore_with_audit(self):
        self.client.force_login(self.admin)

        # Takedown project
        td_proj = self.client.post(
            reverse('manage:project_takedown', args=[self.project.id]),
            {'reason': 'Judul mengandung spam'},
        )
        self.assertRedirects(td_proj, reverse('manage:moderation'))
        self.project.refresh_from_db()
        self.assertTrue(self.project.is_taken_down)
        self.assertEqual(self.project.takedown_reason, 'Judul mengandung spam')

        # Takedown portfolio
        td_port = self.client.post(
            reverse('manage:portfolio_takedown', args=[self.user_profile.id]),
            {'reason': 'Tautan tidak pantas'},
        )
        self.assertRedirects(td_port, reverse('manage:moderation'))
        self.user_profile.refresh_from_db()
        self.assertTrue(self.user_profile.is_portfolio_taken_down)

        self.assertEqual(ModerationAudit.objects.filter(target_type=ModerationTargetType.PROJECT).count(), 1)
        self.assertEqual(ModerationAudit.objects.filter(target_type=ModerationTargetType.PORTFOLIO).count(), 1)
        self.assertGreaterEqual(
            Notification.objects.filter(
                recipient=self.user,
                notification_type=NotificationType.MODERATION,
            ).count(),
            2,
        )

        # Restore both
        self.client.post(reverse('manage:project_restore', args=[self.project.id]), {'reason': 'Sudah diperbaiki'})
        self.client.post(reverse('manage:portfolio_restore', args=[self.user_profile.id]), {'reason': 'Bersih'})
        self.project.refresh_from_db()
        self.user_profile.refresh_from_db()
        self.assertFalse(self.project.is_taken_down)
        self.assertFalse(self.user_profile.is_portfolio_taken_down)

    def test_admin_catalog_crud_and_superadmin_admin_account_crud(self):
        self.client.force_login(self.admin)
        self.client.post(
            reverse('manage:catalog'),
            {'action': 'add_skill', 'name': 'Rust', 'category': SkillCategory.TECH, 'is_verified': 'on'},
        )
        self.assertTrue(Skill.objects.filter(name='Rust').exists())

        # Unverified student-created skill can be verified via toggle AND promoted via add_skill
        unverified_one = Skill.objects.create(name='Custom Unverified A', category=SkillCategory.TECH, is_verified=False)
        toggle_res = self.client.post(reverse('manage:skill_toggle_verified', args=[unverified_one.id]))
        self.assertRedirects(toggle_res, reverse('manage:catalog'))
        unverified_one.refresh_from_db()
        self.assertTrue(unverified_one.is_verified)

        unverified_two = Skill.objects.create(name='Custom Unverified B', category=SkillCategory.DESIGN, is_verified=False)
        promote_res = self.client.post(
            reverse('manage:catalog'),
            {'action': 'add_skill', 'name': 'Custom Unverified B', 'category': SkillCategory.TECH, 'is_verified': 'on'},
        )
        self.assertRedirects(promote_res, reverse('manage:catalog'))
        unverified_two.refresh_from_db()
        self.assertTrue(unverified_two.is_verified)
        self.assertEqual(unverified_two.category, SkillCategory.TECH)

        self.client.post(
            reverse('manage:catalog'),
            {'action': 'add_category', 'name': 'Lomba Karya Tulis', 'display_order': 2, 'is_active': 'on'},
        )
        self.assertTrue(CategoryRecommendation.objects.filter(name='Lomba Karya Tulis').exists())

        # Superadmin creates an ADMIN, updates it, resets password, and cannot deactivate last superadmin
        self.client.force_login(self.superadmin)
        create_adm = self.client.post(
            reverse('manage:admins'),
            {
                'email': 'new.admin@ui.ac.id',
                'display_name': 'New Admin',
                'account_role': AccountRole.ADMIN,
                'password': 'UniqueStrongPassword99!',
            },
        )
        self.assertRedirects(create_adm, reverse('manage:admins'))
        User = get_user_model()
        new_adm = User.objects.get(email='new.admin@ui.ac.id')
        self.assertEqual(new_adm.profile.account_role, AccountRole.ADMIN)
        self.assertFalse(new_adm.is_staff)
        self.assertFalse(new_adm.is_superuser)
        self.assertIsNone(new_adm.profile.slug)

        # ADMIN must not access Django /admin/, while SUPER_ADMIN has is_staff=True and can access /admin/
        self.client.force_login(new_adm)
        self.assertEqual(self.client.get(reverse('manage:dashboard')).status_code, 200)
        django_admin_res = self.client.get('/admin/')
        self.assertEqual(django_admin_res.status_code, 302)
        self.assertIn('/admin/login/', django_admin_res['Location'])

        self.client.force_login(self.superadmin)
        self.assertTrue(self.superadmin.is_staff)
        self.assertEqual(self.client.get('/admin/').status_code, 200)

        # Creating skills whose slugify collides ('C++' and 'C#') must succeed with unique slugs
        self.client.force_login(self.admin)
        self.client.post(
            reverse('manage:catalog'),
            {'action': 'add_skill', 'name': 'C++', 'category': SkillCategory.TECH},
        )
        self.client.post(
            reverse('manage:catalog'),
            {'action': 'add_skill', 'name': 'C#', 'category': SkillCategory.TECH},
        )
        self.assertEqual(Skill.objects.get(name='C++').slug, 'c')
        self.assertEqual(Skill.objects.get(name='C#').slug, 'c-2')
        self.client.force_login(self.superadmin)

        # Deactivating the sole active SUPER_ADMIN must be prevented
        self.client.post(
            reverse('manage:admin_update', args=[self.superadmin.id]),
            {'display_name': 'Super Ops', 'account_role': AccountRole.ADMIN, 'is_active': ''},
        )
        self.superadmin.refresh_from_db()
        self.superadmin.profile.refresh_from_db()
        self.assertTrue(self.superadmin.is_active)
        self.assertEqual(self.superadmin.profile.account_role, AccountRole.SUPER_ADMIN)

        # Password reset for new admin succeeds
        self.client.post(
            reverse('manage:admin_reset_password', args=[new_adm.id]),
            {'new_password': 'AnotherStrongPassword88!'},
        )
        new_adm.refresh_from_db()
        self.assertTrue(new_adm.check_password('AnotherStrongPassword88!'))
