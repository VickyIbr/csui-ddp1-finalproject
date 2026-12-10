from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import AccountRole, UserProfile
from apps.core.models import Notification, NotificationType
from apps.projects.models import (
    ApplicationStatus,
    InvitationStatus,
    Project,
    ProjectApplication,
    ProjectCategory,
    ProjectInvitation,
    ProjectMembership,
    ProjectRole,
)
from apps.projects.recruitment import (
    apply_to_role,
    decide_application,
    invite_to_role,
    respond_to_invitation,
    withdraw_application,
)
from apps.projects.services import (
    ProjectDomainError,
    ProjectPermissionError,
    close_recruitment,
    publish_project,
    remove_or_leave_member,
    reopen_recruitment,
)


class RecruitmentServicesTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.initiator = User.objects.create_user(username='init.ui')
        self.student1 = User.objects.create_user(username='stud1.ui')
        self.student2 = User.objects.create_user(username='stud2.ui')
        self.student3 = User.objects.create_user(username='stud3.ui')
        self.dosen = User.objects.create_user(username='dosen.ui')

        UserProfile.objects.create(
            user=self.initiator,
            display_name='Inisiator UI',
            slug='init.ui',
            contact_email='initiator@ui.ac.id',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            weekly_available_hours=15,
        )
        UserProfile.objects.create(
            user=self.student1,
            display_name='Student 1',
            slug='stud1.ui',
            contact_email='stud1@ui.ac.id',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            weekly_available_hours=20,
        )
        UserProfile.objects.create(
            user=self.student2,
            display_name='Student 2',
            slug='stud2.ui',
            contact_email='stud2@ui.ac.id',
            faculty='Fakultas Ekonomi & Bisnis',
            study_program='Manajemen',
            weekly_available_hours=20,
        )
        UserProfile.objects.create(
            user=self.student3,
            display_name='Student 3',
            slug='stud3.ui',
            contact_email='stud3@ui.ac.id',
            faculty='Fakultas Teknik',
            study_program='Teknik Industri',
            weekly_available_hours=20,
        )
        UserProfile.objects.create(
            user=self.dosen,
            account_role=AccountRole.ADMIN,
            display_name='Admin UI',
            weekly_available_hours=20,
        )

        self.project = Project.objects.create(
            initiator=self.initiator,
            title='Platform AI Kampus',
            category=ProjectCategory.STARTUP_PRODUCT,
            problem_statement='Kolaborasi riset dosen dan mahasiswa.',
            target_output='MVP Aplikasi',
        )
        self.role = ProjectRole.objects.create(
            project=self.project,
            title='Fullstack Student',
            slots=2,
            min_hours_per_week=6,
        )
        publish_project(self.project, self.initiator)

    def test_non_student_cannot_apply_or_accept_invitation(self):
        with self.assertRaises(ProjectPermissionError):
            apply_to_role(self.role, self.dosen, 'Ingin bergabung')

        with self.assertRaises(ProjectPermissionError):
            invite_to_role(self.role, self.dosen, self.initiator, 'Undang admin')

        User = get_user_model()
        incomplete_user = User.objects.create_user(username='incomplete_rec.ui')
        UserProfile.objects.create(user=incomplete_user, account_role=AccountRole.USER, display_name='Incomplete')
        with self.assertRaises(ProjectDomainError):
            apply_to_role(self.role, incomplete_user, 'Belum lengkap profil')

    def test_duplicate_active_application_or_invite_blocked(self):
        app = apply_to_role(self.role, self.student1, 'Siap')
        with self.assertRaises(ProjectDomainError):
            apply_to_role(self.role, self.student1, 'Daftar lagi')

        # Withdraw allows applying again cleanly
        withdraw_application(app, self.student1)
        app.refresh_from_db()
        self.assertEqual(app.status, ApplicationStatus.WITHDRAWN)

        app2 = apply_to_role(self.role, self.student1, 'Daftar ulang')
        self.assertEqual(app2.status, ApplicationStatus.PENDING)

        inv = invite_to_role(self.role, self.student2, self.initiator, 'Gabung yuk')
        with self.assertRaises(ProjectDomainError):
            invite_to_role(self.role, self.student2, self.initiator, 'Undang lagi')
        respond_to_invitation(inv, self.student2, accept=False)
        inv.refresh_from_db()
        self.assertEqual(inv.status, InvitationStatus.DECLINED)

    def test_multi_slot_capacity_enforced_atomically_on_accept(self):
        app1 = apply_to_role(self.role, self.student1, '1')
        app2 = apply_to_role(self.role, self.student2, '2')
        app3 = apply_to_role(self.role, self.student3, '3')

        decide_application(app1, self.initiator, accept=True)
        decide_application(app2, self.initiator, accept=True)
        self.assertEqual(ProjectMembership.objects.filter(role=self.role, is_active=True).count(), 2)

        with self.assertRaises(ProjectDomainError):
            decide_application(app3, self.initiator, accept=True)

        self.assertEqual(ProjectMembership.objects.filter(role=self.role, is_active=True).count(), 2)

    def test_reopened_join_preserves_static_weekly_hours(self):
        app1 = apply_to_role(self.role, self.student1, '1')
        decide_application(app1, self.initiator, accept=True)
        close_recruitment(self.project, self.initiator)
        self.student1.profile.refresh_from_db()
        self.assertEqual(self.student1.profile.weekly_available_hours, 20)

        # Open a second slot is available (role.slots == 2, filled == 1)
        self.project.refresh_from_db()
        reopen_recruitment(self.project, self.initiator)

        inv2 = invite_to_role(self.role, self.student2, self.initiator, 'Pengganti / Tambahan')
        membership2 = respond_to_invitation(inv2, self.student2, accept=True)
        self.assertTrue(membership2.is_active)
        self.student2.profile.refresh_from_db()
        self.assertEqual(self.student2.profile.weekly_available_hours, 20)

        remove_or_leave_member(self.project, self.student2, self.student2)
        membership2.refresh_from_db()
        self.assertFalse(membership2.is_active)

        close_recruitment(self.project, self.initiator)
        self.student1.profile.refresh_from_db()
        self.student2.profile.refresh_from_db()
        self.assertEqual(self.student1.profile.weekly_available_hours, 20)
        self.assertEqual(self.student2.profile.weekly_available_hours, 20)

        with self.assertRaises(ProjectDomainError):
            remove_or_leave_member(self.project, self.student1, self.student1)


class RecruitmentViewsTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.initiator = User.objects.create_user(username='init_r.ui')
        self.student1 = User.objects.create_user(username='stud_r1.ui')
        self.student2 = User.objects.create_user(username='stud_r2.ui')
        self.dosen = User.objects.create_user(username='dosen_r.ui')

        UserProfile.objects.create(
            user=self.initiator,
            display_name='Inisiator R',
            slug='init.r',
            contact_email='init.r@ui.ac.id',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
        )
        UserProfile.objects.create(
            user=self.student1,
            display_name='Stud R1',
            slug='stud.r1',
            contact_email='stud.r1@ui.ac.id',
            faculty='Fakultas Ekonomi & Bisnis',
            study_program='Akuntansi',
            weekly_available_hours=15,
        )
        UserProfile.objects.create(
            user=self.student2,
            display_name='Stud R2',
            slug='stud.r2',
            contact_email='stud.r2@ui.ac.id',
            faculty='Fakultas Teknik',
            study_program='Teknik Elektro',
            weekly_available_hours=15,
        )
        UserProfile.objects.create(
            user=self.dosen,
            account_role=AccountRole.ADMIN,
            display_name='Admin R',
            faculty='FISIP',
            weekly_available_hours=15,
        )

        self.project = Project.objects.create(
            initiator=self.initiator,
            title='Proyek Rekrutmen UI',
            category=ProjectCategory.SOCIAL_PROJECT,
            problem_statement='Kolaborasi sosial.',
            target_output='Program Komunitas',
        )
        self.role = ProjectRole.objects.create(project=self.project, title='Koordinator', slots=1, min_hours_per_week=5)
        publish_project(self.project, self.initiator)

    def test_pull_and_push_views_permissions_and_slot_overflow(self):
        # Dosen cannot apply (403)
        self.client.force_login(self.dosen)
        res_dosen = self.client.post(reverse('projects:apply', args=[self.role.id]), {'pitch': 'Dosen'})
        self.assertEqual(res_dosen.status_code, 403)

        # Student1 applies, student2 also applies for overflow check
        self.client.force_login(self.student1)
        res_apply = self.client.post(reverse('projects:apply', args=[self.role.id]), {'pitch': 'Siap'})
        self.assertRedirects(res_apply, f"{reverse('projects:detail', args=[self.project.id])}?section=overview")
        app1 = ProjectApplication.objects.get(role=self.role, applicant=self.student1)

        self.client.force_login(self.student2)
        self.client.post(reverse('projects:apply', args=[self.role.id]), {'pitch': 'Siap juga'})
        app2 = ProjectApplication.objects.get(role=self.role, applicant=self.student2)

        # Non-initiator cannot view matches or decide applications (403)
        self.assertEqual(self.client.get(reverse('projects:role_matches', args=[self.role.id])).status_code, 403)
        self.assertEqual(
            self.client.post(reverse('projects:decide_application', args=[app1.id]), {'decision': 'accept'}).status_code,
            403,
        )

        # Initiator views candidate matches (excludes dosen), sees applicant portfolio link in applicants section, accepts student1
        self.client.force_login(self.initiator)
        detail_res = self.client.get(f"{reverse('projects:detail', args=[self.project.id])}?section=applicants")
        self.assertContains(detail_res, '/@stud.r1/')
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.initiator,
                notification_type=NotificationType.APPLICATION_NEW,
            ).exists()
        )

        matches_res = self.client.get(reverse('projects:role_matches', args=[self.role.id]))
        self.assertEqual(matches_res.status_code, 200)
        self.assertNotContains(matches_res, 'dosen_r.ui')

        accept_res = self.client.post(
            reverse('projects:decide_application', args=[app1.id]),
            {'decision': 'accept'},
        )
        self.assertRedirects(accept_res, f"{reverse('projects:detail', args=[self.project.id])}?section=applicants")
        app1.refresh_from_db()
        self.assertEqual(app1.status, ApplicationStatus.ACCEPTED)
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.student1,
                notification_type=NotificationType.APPLICATION_DECIDED,
            ).exists()
        )

        overflow_res = self.client.post(
            reverse('projects:decide_application', args=[app2.id]),
            {'decision': 'accept'},
            follow=True,
        )
        self.assertEqual(overflow_res.status_code, 200)
        app2.refresh_from_db()
        self.assertEqual(app2.status, ApplicationStatus.PENDING)

    def test_invite_and_student_accept_flow_via_inbox(self):
        role2 = ProjectRole.objects.create(project=self.project, title='Riset', slots=1, min_hours_per_week=4)
        self.client.force_login(self.initiator)
        inv_res = self.client.post(
            reverse('projects:invite', args=[role2.id]),
            {'invitee_id': self.student2.id, 'message': 'Mari bergabung'},
        )
        self.assertRedirects(inv_res, f"{reverse('projects:detail', args=[self.project.id])}?section=overview")
        inv = ProjectInvitation.objects.get(role=role2, invitee=self.student2)

        self.client.force_login(self.student2)
        inbox = self.client.get(reverse('projects:my_recruitment'))
        self.assertContains(inbox, 'Proyek Rekrutmen UI')

        resp = self.client.post(
            reverse('projects:respond_invitation', args=[inv.id]),
            {'decision': 'accept'},
        )
        self.assertRedirects(resp, reverse('projects:my_recruitment'))
        inv.refresh_from_db()
        self.assertEqual(inv.status, InvitationStatus.ACCEPTED)
        self.assertTrue(
            ProjectMembership.objects.filter(project=self.project, role=role2, user=self.student2, is_active=True).exists()
        )
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.student2,
                notification_type=NotificationType.INVITATION_NEW,
            ).exists()
        )
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.initiator,
                notification_type=NotificationType.INVITATION_RESPONDED,
            ).exists()
        )

        # Malformed non-integer invitee_id / member_id return 404 (not 500)
        self.client.force_login(self.initiator)
        bad_inv = self.client.post(
            reverse('projects:invite', args=[role2.id]),
            {'invitee_id': 'invalid-uuid-string'},
        )
        self.assertEqual(bad_inv.status_code, 404)
        bad_leave = self.client.post(
            reverse('projects:leave', args=[self.project.id]),
            {'member_id': 'invalid-uuid-string'},
        )
        self.assertEqual(bad_leave.status_code, 404)

    def test_my_recruitment_redirects_incomplete_user_to_profile_edit(self):
        User = get_user_model()
        incomplete = User.objects.create_user(username='incomp.inbox', email='incomp.inbox@ui.ac.id')
        UserProfile.objects.create(user=incomplete, account_role=AccountRole.USER, display_name='Incomp Inbox')

        self.client.force_login(incomplete)
        res = self.client.get(reverse('projects:my_recruitment'))
        self.assertRedirects(res, reverse('talents:profile_edit'), fetch_redirect_response=False)

