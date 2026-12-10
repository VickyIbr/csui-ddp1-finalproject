import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import UserProfile
from apps.core.models import Notification, NotificationType
from apps.execution.models import PeerReview
from apps.execution.services import (
    ExecutionError,
    ExecutionPermissionError,
    submit_peer_review,
)
from apps.portfolio.models import PortfolioProject
from apps.projects.models import (
    Project,
    ProjectCategory,
    ProjectMembership,
    ProjectRole,
    ProjectState,
)
from apps.projects.services import (
    close_recruitment,
    complete_project,
    publish_project,
)


class DirectPublishPeerReviewTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.initiator = User.objects.create_user(username='exec_init.ui')
        self.member = User.objects.create_user(username='exec_mem.ui')
        self.outsider = User.objects.create_user(username='exec_out.ui')

        UserProfile.objects.create(
            user=self.initiator,
            display_name='Exec Init',
            slug='exec.init',
            contact_email='exec_init@ui.ac.id',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            weekly_available_hours=15,
        )
        UserProfile.objects.create(
            user=self.member,
            display_name='Exec Mem',
            slug='exec.mem',
            contact_email='exec_mem@ui.ac.id',
            faculty='Fakultas Ekonomi & Bisnis',
            study_program='Manajemen',
            weekly_available_hours=15,
        )
        UserProfile.objects.create(
            user=self.outsider,
            display_name='Exec Out',
            slug='exec.out',
            contact_email='exec_out@ui.ac.id',
            faculty='Fakultas Teknik',
            study_program='Teknik Industri',
            weekly_available_hours=15,
        )

        self.project = Project.objects.create(
            initiator=self.initiator,
            title='Proyek Kolaborasi UI',
            category=ProjectCategory.STARTUP_PRODUCT,
            problem_statement='Kolaborasi riset dan produk lintas fakultas.',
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

    def test_peer_review_requires_completed_state(self):
        with self.assertRaises(ExecutionError):
            submit_peer_review(
                self.project,
                self.initiator,
                self.member,
                'Belum selesai sehingga seharusnya gagal.',
            )

        close_recruitment(self.project, self.initiator)
        self.project.refresh_from_db()
        with self.assertRaises(ExecutionError):
            submit_peer_review(
                self.project,
                self.initiator,
                self.member,
                'Rekrutmen ditutup tetapi belum selesai.',
            )

    def test_direct_publish_peer_review_reveals_immediately_without_deadline(self):
        complete_project(self.project, self.initiator)
        self.project.refresh_from_db()
        self.assertEqual(self.project.state, ProjectState.COMPLETED)
        self.assertTrue(self.project.is_work_finished)
        self.assertIsNotNone(self.project.peer_review_opened_at)

        self.assertTrue(
            Notification.objects.filter(
                recipient=self.member,
                notification_type=NotificationType.PEER_REVIEW_OPEN,
                target_url=f"{reverse('projects:detail', kwargs={'pk': self.project.id})}?section=reviews",
            ).exists()
        )
        self.assertTrue(
            PortfolioProject.objects.filter(user=self.initiator, source_project=self.project).exists()
        )
        self.assertTrue(
            PortfolioProject.objects.filter(user=self.member, source_project=self.project).exists()
        )

        with self.assertRaises(ExecutionError):
            submit_peer_review(self.project, self.initiator, self.member, 'Singkat')

        review = submit_peer_review(
            self.project,
            self.initiator,
            self.member,
            'Sangat proaktif menyelesaikan integrasi API sesuai tenggat dan komunikatif.',
        )
        self.assertTrue(review.is_revealed)
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.member,
                notification_type=NotificationType.PEER_REVIEW_REVEALED,
                target_url=f"{reverse('projects:detail', kwargs={'pk': self.project.id})}?section=reviews",
            ).exists()
        )

    def test_self_review_duplicate_and_outsider_blocked(self):
        close_recruitment(self.project, self.initiator)
        complete_project(self.project, self.initiator)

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

    def test_execution_workspace_route_returns_404(self):
        self.client.force_login(self.initiator)
        res = self.client.get(f'/execution/{self.project.id}/')
        self.assertEqual(res.status_code, 404)
        res_random = self.client.get(f'/execution/{uuid.uuid4()}/')
        self.assertEqual(res_random.status_code, 404)
