from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import UserProfile
from apps.core.models import Notification, NotificationType
from apps.execution.models import Milestone, PeerReview
from apps.execution.services import (
    ExecutionError,
    ExecutionPermissionError,
    create_milestone,
    mark_work_finished,
    open_peer_review_window,
    submit_peer_review,
    toggle_milestone,
    try_reveal_peer_reviews,
)
from apps.portfolio.models import PortfolioProject
from apps.projects.models import (
    Project,
    ProjectCategory,
    ProjectMembership,
    ProjectRole,
)
from apps.projects.services import (
    close_recruitment,
    publish_project,
)


class ExecutionServicesTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.initiator = User.objects.create_user(username='exec_init.ui')
        self.member = User.objects.create_user(username='exec_mem.ui')
        self.outsider = User.objects.create_user(username='exec_out.ui')

        UserProfile.objects.create(
            user=self.initiator,
            display_name='Exec Init',
            contact_email='exec_init@ui.ac.id',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            weekly_available_hours=15,
        )
        UserProfile.objects.create(
            user=self.member,
            display_name='Exec Mem',
            contact_email='exec_mem@ui.ac.id',
            faculty='Fakultas Ekonomi & Bisnis',
            study_program='Manajemen',
            weekly_available_hours=15,
        )
        UserProfile.objects.create(
            user=self.outsider,
            display_name='Exec Out',
            contact_email='exec_out@ui.ac.id',
            faculty='Fakultas Teknik',
            study_program='Teknik Industri',
            weekly_available_hours=15,
        )

        self.project = Project.objects.create(
            initiator=self.initiator,
            title='Proyek Eksekusi UI',
            category=ProjectCategory.STARTUP_PRODUCT,
            problem_statement='Kolaborasi eksekusi lintas fakultas.',
            target_output='Produk MVP',
        )
        self.role = ProjectRole.objects.create(
            project=self.project,
            title='Engineer',
            slots=2,
            min_hours_per_week=6,
        )
        publish_project(self.project, self.initiator)
        ProjectMembership.objects.create(project=self.project, role=self.role, user=self.member)

    def test_milestones_require_closed_recruitment_and_membership(self):
        # Cannot create while OPEN_RECRUITMENT
        with self.assertRaises(ExecutionError):
            create_milestone(self.project, self.initiator, 'Setup Repo')

        close_recruitment(self.project, self.initiator)
        self.project.refresh_from_db()

        with self.assertRaises(ExecutionPermissionError):
            create_milestone(self.project, self.outsider, 'Unauthorized')

        ms = create_milestone(self.project, self.member, 'Setup Repo', assignee=self.member)
        self.assertFalse(ms.is_done)

        toggled = toggle_milestone(ms, self.initiator)
        self.assertTrue(toggled.is_done)
        self.assertIsNotNone(toggled.completed_at)

    def test_double_blind_subjective_review_eager_reveal_and_notifications(self):
        close_recruitment(self.project, self.initiator)
        self.project.refresh_from_db()
        open_peer_review_window(self.project, self.initiator)

        self.assertTrue(
            Notification.objects.filter(
                recipient=self.member,
                notification_type=NotificationType.PEER_REVIEW_OPEN,
            ).exists()
        )

        with self.assertRaises(ExecutionError):
            submit_peer_review(self.project, self.initiator, self.member, 'Singkat')

        # First review stays hidden until all pairs submit
        r1 = submit_peer_review(
            self.project,
            self.initiator,
            self.member,
            'Sangat proaktif menyelesaikan integrasi API sesuai tenggat dan komunikatif.',
        )
        self.assertFalse(r1.is_revealed)
        self.assertFalse(
            Notification.objects.filter(
                recipient=self.member,
                notification_type=NotificationType.PEER_REVIEW_REVEALED,
            ).exists()
        )

        # Second review completes all required directed pairs -> eager reveal + notifications
        r2 = submit_peer_review(
            self.project,
            self.member,
            self.initiator,
            'Koordinasi tim sangat jelas dan membantu saat debugging deployment.',
        )
        r1.refresh_from_db()
        r2.refresh_from_db()
        self.assertTrue(r1.is_revealed)
        self.assertTrue(r2.is_revealed)
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.member,
                notification_type=NotificationType.PEER_REVIEW_REVEALED,
            ).exists()
        )
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.initiator,
                notification_type=NotificationType.PEER_REVIEW_REVEALED,
            ).exists()
        )

    def test_lazy_reveal_on_expired_window(self):
        close_recruitment(self.project, self.initiator)
        self.project.refresh_from_db()
        open_peer_review_window(self.project, self.initiator)

        r1 = submit_peer_review(
            self.project,
            self.initiator,
            self.member,
            'Selalu menepati tenggat dan hasil kode rapi terdokumentasi.',
        )
        self.assertFalse(r1.is_revealed)

        # Simulate window expiration without full submissions
        self.project.peer_review_closes_at = timezone.now() - timedelta(minutes=1)
        self.project.save(update_fields=['peer_review_closes_at'])

        revealed_now = try_reveal_peer_reviews(self.project)
        self.assertTrue(revealed_now)
        r1.refresh_from_db()
        self.assertTrue(r1.is_revealed)
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.member,
                notification_type=NotificationType.PEER_REVIEW_REVEALED,
            ).exists()
        )

    def test_self_review_and_duplicate_blocked(self):
        close_recruitment(self.project, self.initiator)
        self.project.refresh_from_db()
        open_peer_review_window(self.project, self.initiator)

        with self.assertRaises(ExecutionError):
            submit_peer_review(
                self.project,
                self.initiator,
                self.initiator,
                'Menilai diri sendiri seharusnya ditolak sistem.',
            )

        submit_peer_review(
            self.project,
            self.initiator,
            self.member,
            'Kontribusi desain antarmuka sangat baik dan responsif.',
        )
        with self.assertRaises(ExecutionError):
            submit_peer_review(
                self.project,
                self.initiator,
                self.member,
                'Ulasan kedua untuk rekan yang sama ditolak.',
            )

        with self.assertRaises(ExecutionPermissionError):
            submit_peer_review(
                self.project,
                self.outsider,
                self.member,
                'Bukan anggota tim mencoba menilai rekan.',
            )

    def test_mark_work_finished_syncs_unified_portfolio_idempotently(self):
        close_recruitment(self.project, self.initiator)
        self.project.refresh_from_db()

        with self.assertRaises(ExecutionPermissionError):
            mark_work_finished(self.project, self.member)

        mark_work_finished(self.project, self.initiator)
        self.project.refresh_from_db()
        self.assertTrue(self.project.is_work_finished)

        init_synced = PortfolioProject.objects.get(user=self.initiator, source_project=self.project)
        mem_synced = PortfolioProject.objects.get(user=self.member, source_project=self.project)
        self.assertEqual(init_synced.role_title, 'Leader')
        self.assertEqual(mem_synced.role_title, 'Engineer')
        self.assertTrue(init_synced.is_synced)
        self.assertTrue(mem_synced.is_visible)


class ExecutionViewsTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.initiator = User.objects.create_user(username='exec_v_init.ui')
        self.member = User.objects.create_user(username='exec_v_mem.ui')
        self.outsider = User.objects.create_user(username='exec_v_out.ui')

        UserProfile.objects.create(
            user=self.initiator,
            display_name='Exec V Init',
            contact_email='exec_v_init@ui.ac.id',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            weekly_available_hours=15,
        )
        UserProfile.objects.create(
            user=self.member,
            display_name='Exec V Mem',
            contact_email='exec_v_mem@ui.ac.id',
            faculty='Fakultas Ekonomi & Bisnis',
            study_program='Manajemen',
            weekly_available_hours=15,
        )
        UserProfile.objects.create(
            user=self.outsider,
            display_name='Exec V Out',
            contact_email='exec_v_out@ui.ac.id',
            faculty='Fakultas Teknik',
            study_program='Teknik Industri',
            weekly_available_hours=15,
        )

        self.project = Project.objects.create(
            initiator=self.initiator,
            title='Workspace Eksekusi UI',
            category=ProjectCategory.COMPETITION,
            problem_statement='Manajemen milestone lintas fakultas.',
            target_output='Aplikasi Web',
        )
        self.role = ProjectRole.objects.create(project=self.project, title='Developer', slots=2, min_hours_per_week=6)
        publish_project(self.project, self.initiator)
        ProjectMembership.objects.create(project=self.project, role=self.role, user=self.member)
        close_recruitment(self.project, self.initiator)

    def test_non_member_receives_403_and_htmx_milestone_create_toggle(self):
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(reverse('execution:workspace', args=[self.project.id])).status_code, 403)
        self.assertEqual(
            self.client.post(reverse('execution:milestone_create', args=[self.project.id]), {'title': 'Illegal'}).status_code,
            403,
        )

        self.client.force_login(self.member)
        create_res = self.client.post(
            reverse('execution:milestone_create', args=[self.project.id]),
            {'title': 'Rilis Alpha'},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(create_res.status_code, 200)
        self.assertContains(create_res, 'Rilis Alpha')

        ms = Milestone.objects.get(project=self.project, title='Rilis Alpha')
        toggle_res = self.client.post(
            reverse('execution:milestone_toggle', args=[ms.id]),
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(toggle_res.status_code, 200)
        ms.refresh_from_db()
        self.assertTrue(ms.is_done)

    def test_lazy_reveal_on_workspace_get_and_mark_finished_syncs_portfolio(self):
        self.client.force_login(self.initiator)
        self.client.post(reverse('execution:open_review', args=[self.project.id]))
        self.client.post(
            reverse('execution:peer_review_submit', args=[self.project.id]),
            {
                'reviewee_id': self.member.id,
                'comment': 'Kolaborasi stabil dan tanggap dalam menyelesaikan target sprint.',
            },
        )
        self.assertFalse(PeerReview.objects.get(project=self.project, reviewee=self.member).is_revealed)

        # Expire window and hit GET /execution/<id>/ -> lazy reveal triggers
        self.project.peer_review_closes_at = timezone.now() - timedelta(minutes=5)
        self.project.save(update_fields=['peer_review_closes_at'])

        self.client.force_login(self.member)
        ws_res = self.client.get(reverse('execution:workspace', args=[self.project.id]))
        self.assertEqual(ws_res.status_code, 200)
        self.assertTrue(PeerReview.objects.get(project=self.project, reviewee=self.member).is_revealed)
        self.assertContains(ws_res, 'Kolaborasi stabil dan tanggap dalam menyelesaikan target sprint.')

        # Non-initiator cannot mark finished (403); invalid non-int reviewee_id returns 404 (not 500)
        self.client.force_login(self.initiator)
        bad_reviewee_res = self.client.post(
            reverse('execution:peer_review_submit', args=[self.project.id]),
            {'reviewee_id': 'not-an-int', 'comment': 'Ulasan valid minimal sepuluh karakter.'},
        )
        self.assertEqual(bad_reviewee_res.status_code, 404)

        self.client.force_login(self.member)
        self.assertEqual(
            self.client.post(reverse('execution:mark_finished', args=[self.project.id])).status_code,
            403,
        )
        self.client.force_login(self.initiator)
        fin_res = self.client.post(reverse('execution:mark_finished', args=[self.project.id]))
        self.assertRedirects(fin_res, reverse('execution:workspace', args=[self.project.id]))
        self.assertTrue(PortfolioProject.objects.filter(user=self.member, source_project=self.project).exists())
