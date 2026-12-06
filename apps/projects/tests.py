import re

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import AccountRole, UserProfile
from apps.projects.models import (
    ApplicationStatus,
    CategoryRecommendation,
    InvitationStatus,
    Project,
    ProjectApplication,
    ProjectCategory,
    ProjectInvitation,
    ProjectMembership,
    ProjectRole,
    ProjectState,
    ProjectStateAudit,
)
from apps.projects.services import (
    ProjectDomainError,
    ProjectPermissionError,
    close_recruitment,
    delete_project,
    get_user_committed_hours,
    get_user_verified_projects,
    publish_project,
    remove_or_leave_member,
    reopen_recruitment,
)


class ProjectFSMServicesTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.initiator = User.objects.create_user(username='initiator.ui')
        self.member = User.objects.create_user(username='member.ui')
        self.outsider = User.objects.create_user(username='outsider.ui')
        UserProfile.objects.create(
            user=self.initiator,
            display_name='Initiator UI',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            weekly_available_hours=20,
        )
        UserProfile.objects.create(
            user=self.member,
            display_name='Member UI',
            faculty='Fakultas Ilmu Komputer',
            study_program='Sistem Informasi',
            weekly_available_hours=15,
        )
        UserProfile.objects.create(
            user=self.outsider,
            display_name='Outsider UI',
            faculty='Fakultas Ekonomi & Bisnis',
            study_program='Manajemen',
            weekly_available_hours=15,
        )

        self.project = Project.objects.create(
            initiator=self.initiator,
            title='Sistem Riset Lintas Fakultas',
            category=ProjectCategory.PKM_RESEARCH,
            problem_statement='Menghubungkan peneliti lintas fakultas.',
            target_output='Proposal PKM KC',
        )

    def test_publish_requires_initiator_and_role(self):
        with self.assertRaises(ProjectPermissionError):
            publish_project(self.project, self.outsider)

        # Requires >= 1 role with slots >= 1
        with self.assertRaises(ProjectDomainError):
            publish_project(self.project, self.initiator)

        ProjectRole.objects.create(project=self.project, title='Backend Dev', slots=1, min_hours_per_week=6)
        updated = publish_project(self.project, self.initiator)
        self.assertEqual(updated.state, ProjectState.OPEN_RECRUITMENT)
        self.assertEqual(ProjectStateAudit.objects.filter(project=self.project).count(), 1)

        # Cannot publish again from OPEN_RECRUITMENT
        with self.assertRaises(ProjectDomainError):
            publish_project(self.project, self.initiator)

    def test_close_recruitment_auto_declines_pending_and_commits_hours_idempotently(self):
        role = ProjectRole.objects.create(project=self.project, title='Analyst', slots=2, min_hours_per_week=6)
        publish_project(self.project, self.initiator)

        membership = ProjectMembership.objects.create(
            project=self.project,
            role=role,
            user=self.member,
            committed_hours_per_week=role.min_hours_per_week,
            hours_committed=False,
        )
        pending_app = ProjectApplication.objects.create(role=role, applicant=self.outsider, pitch='Siap bantu')
        pending_inv = ProjectInvitation.objects.create(
            role=role,
            invitee=self.outsider,
            invited_by=self.initiator,
            message='Ayo gabung',
        )

        close_recruitment(self.project, self.initiator)
        self.project.refresh_from_db()
        membership.refresh_from_db()
        pending_app.refresh_from_db()
        pending_inv.refresh_from_db()

        self.assertEqual(self.project.state, ProjectState.CLOSED_RECRUITMENT)
        self.assertTrue(membership.hours_committed)
        self.assertEqual(membership.committed_hours_per_week, 6)
        self.assertEqual(get_user_committed_hours(self.member), 6)
        self.assertEqual(pending_app.status, ApplicationStatus.DECLINED)
        self.assertEqual(pending_inv.status, InvitationStatus.DECLINED)

        # Reopen and re-close must not double-deduct hours
        reopen_recruitment(self.project, self.initiator)
        close_recruitment(self.project, self.initiator)
        self.assertEqual(get_user_committed_hours(self.member), 6)

    def test_reopen_recruitment_requires_unfinished_and_open_slot(self):
        role = ProjectRole.objects.create(project=self.project, title='Designer', slots=1, min_hours_per_week=5)
        publish_project(self.project, self.initiator)
        membership = ProjectMembership.objects.create(
            project=self.project,
            role=role,
            user=self.member,
            committed_hours_per_week=5,
        )
        close_recruitment(self.project, self.initiator)

        # No open slots (1/1 filled)
        with self.assertRaises(ProjectDomainError):
            reopen_recruitment(self.project, self.initiator)

        # Member leaves -> opens 1 slot
        remove_or_leave_member(self.project, self.member, self.member)
        reopen_recruitment(self.project, self.initiator)
        self.project.refresh_from_db()
        self.assertEqual(self.project.state, ProjectState.OPEN_RECRUITMENT)

        # If work finished, cannot reopen
        membership2 = ProjectMembership.objects.create(project=self.project, role=role, user=self.outsider)
        close_recruitment(self.project, self.initiator)
        membership2.is_active = False
        membership2.save()
        self.project.is_work_finished = True
        self.project.work_finished_at = timezone.now()
        self.project.save()

        with self.assertRaises(ProjectDomainError):
            reopen_recruitment(self.project, self.initiator)

    def test_reopen_recruitment_blocked_when_taken_down(self):
        role = ProjectRole.objects.create(project=self.project, title='QA', slots=1, min_hours_per_week=4)
        publish_project(self.project, self.initiator)
        close_recruitment(self.project, self.initiator)

        self.project.is_taken_down = True
        self.project.takedown_reason = 'Pelanggaran'
        self.project.save(update_fields=['is_taken_down', 'takedown_reason'])

        with self.assertRaises(ProjectDomainError):
            reopen_recruitment(self.project, self.initiator)

    def test_delete_project_guards(self):
        # DRAFT project can be deleted by initiator only
        with self.assertRaises(ProjectPermissionError):
            delete_project(self.project, self.outsider)

        role = ProjectRole.objects.create(project=self.project, title='Dev', slots=1, min_hours_per_week=4)
        publish_project(self.project, self.initiator)

        # OPEN_RECRUITMENT with 0 members can be deleted, with >=1 member cannot
        membership = ProjectMembership.objects.create(project=self.project, role=role, user=self.member)
        with self.assertRaises(ProjectDomainError):
            delete_project(self.project, self.initiator)

        close_recruitment(self.project, self.initiator)
        with self.assertRaises(ProjectDomainError):
            delete_project(self.project, self.initiator)

        # Removing member and reopening leaves 0 active members -> deletable
        remove_or_leave_member(self.project, self.member, self.initiator)
        reopen_recruitment(self.project, self.initiator)
        project_id = self.project.id
        delete_project(self.project, self.initiator)
        self.assertFalse(Project.objects.filter(id=project_id).exists())

    def test_member_departure_releases_hours_and_verified_projects(self):
        role = ProjectRole.objects.create(project=self.project, title='Researcher', slots=2, min_hours_per_week=7)
        publish_project(self.project, self.initiator)
        ProjectMembership.objects.create(project=self.project, role=role, user=self.member)
        close_recruitment(self.project, self.initiator)
        self.assertEqual(get_user_committed_hours(self.member), 7)

        # Outsider cannot remove member
        with self.assertRaises(ProjectPermissionError):
            remove_or_leave_member(self.project, self.member, self.outsider)

        remove_or_leave_member(self.project, self.member, self.member)
        self.assertEqual(get_user_committed_hours(self.member), 0)

        # Takedown on active project must release committed hours immediately
        ProjectMembership.objects.create(
            project=self.project,
            role=role,
            user=self.member,
            committed_hours_per_week=7,
            hours_committed=True,
            is_active=True,
        )
        self.assertEqual(get_user_committed_hours(self.member), 7)
        self.project.is_taken_down = True
        self.project.save(update_fields=['is_taken_down'])
        self.assertEqual(get_user_committed_hours(self.member), 0)
        self.project.is_taken_down = False
        self.project.save(update_fields=['is_taken_down'])
        remove_or_leave_member(self.project, self.member, self.member)

        # Completed projects show up for active members and initiator
        ProjectMembership.objects.create(project=self.project, role=role, user=self.outsider, is_active=True)
        self.project.is_work_finished = True
        self.project.work_finished_at = timezone.now()
        self.project.save()
        self.assertEqual(list(get_user_verified_projects(self.initiator)), [self.project])
        self.assertEqual(list(get_user_verified_projects(self.outsider)), [self.project])
        self.assertEqual(list(get_user_verified_projects(self.member)), [])


class ProjectViewsTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.initiator = User.objects.create_user(username='init_v.ui')
        self.other = User.objects.create_user(username='other_v.ui')
        UserProfile.objects.create(
            user=self.initiator,
            display_name='Inisiator V',
            faculty='Fakultas Ilmu Komputer',
            short_faculty='Fasilkom',
            study_program='Ilmu Komputer',
        )
        UserProfile.objects.create(
            user=self.other,
            display_name='Other V',
            faculty='Fakultas Ekonomi & Bisnis',
            short_faculty='FEB',
            study_program='Akuntansi',
        )

    def test_public_recruitment_browsing_role_gates_and_takedown(self):
        open_proj = Project.objects.create(
            initiator=self.initiator,
            title='Kompetisi Data Nasional',
            category='Data Science Challenge',
            problem_statement='Cari rekan analisis data.',
            target_output='Juara 1',
            state=ProjectState.OPEN_RECRUITMENT,
        )
        draft_proj = Project.objects.create(
            initiator=self.initiator,
            title='Proyek Draf Rahasia',
            category='Startup',
            problem_statement='Masih draf.',
            target_output='MVP',
            state=ProjectState.DRAFT,
        )

        # Public visitor can browse list & open detail, but not draft or taken-down
        list_res = self.client.get(reverse('projects:list'))
        self.assertEqual(list_res.status_code, 200)
        self.assertContains(list_res, 'Kompetisi Data Nasional')
        self.assertContains(list_res, 'Data Science Challenge')
        self.assertNotContains(list_res, 'Proyek Draf Rahasia')

        detail_res = self.client.get(reverse('projects:detail', args=[open_proj.id]))
        self.assertEqual(detail_res.status_code, 200)
        self.assertContains(detail_res, 'Masuk untuk Melamar')
        self.assertEqual(self.client.get(reverse('projects:detail', args=[draft_proj.id])).status_code, 404)

        # Takedown hides project from public list and detail
        open_proj.is_taken_down = True
        open_proj.takedown_reason = 'Konten tidak relevan'
        open_proj.save()
        self.assertNotContains(self.client.get(reverse('projects:list')), 'Kompetisi Data Nasional')
        self.assertEqual(self.client.get(reverse('projects:detail', args=[open_proj.id])).status_code, 404)

        # ADMIN cannot create recruitment (403)
        User = get_user_model()
        admin_user = User.objects.create_user(username='admin_p.ui', email='admin_p@ui.ac.id', password='x', is_staff=True)
        UserProfile.objects.create(user=admin_user, account_role=AccountRole.ADMIN, display_name='Admin P')
        self.client.force_login(admin_user)
        self.assertEqual(self.client.get(reverse('projects:create')).status_code, 403)

        # Incomplete USER is nudged to /talents/edit/ when trying to create
        incomplete = User.objects.create_user(username='incomplete.ui')
        UserProfile.objects.create(user=incomplete, account_role=AccountRole.USER, display_name='Incomplete')
        self.client.force_login(incomplete)
        create_redirect = self.client.get(reverse('projects:create'))
        self.assertRedirects(create_redirect, reverse('talents:profile_edit'), fetch_redirect_response=False)

    def test_initiator_crud_role_and_fsm_lifecycle_and_non_owner_forbidden(self):
        self.client.force_login(self.initiator)
        create_res = self.client.post(
            reverse('projects:create'),
            {
                'title': 'Platform Smart Kampus',
                'category': 'Inovasi IoT Kampus',
                'problem_statement': 'Integrasi data kampus.',
                'target_output': 'Web App',
            },
        )
        project = Project.objects.get(title='Platform Smart Kampus')
        self.assertEqual(project.category, 'Inovasi IoT Kampus')
        self.assertTrue(CategoryRecommendation.objects.filter(is_active=True).exists())
        self.assertRedirects(create_res, reverse('projects:detail', args=[project.id]))

        # Non-initiator cannot inspect DRAFT or mutate it
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse('projects:detail', args=[project.id])).status_code, 403)
        self.assertEqual(self.client.get(reverse('projects:edit', args=[project.id])).status_code, 403)
        self.assertEqual(
            self.client.post(
                reverse('projects:transition', args=[project.id]),
                {'action': 'publish'},
            ).status_code,
            403,
        )

        # Initiator adds role (HTMX) and publishes project
        self.client.force_login(self.initiator)
        role_res = self.client.post(
            reverse('projects:role_add', args=[project.id]),
            {
                'title': 'UI Designer',
                'slots': 2,
                'min_hours_per_week': 5,
                'weight_skill': 50,
                'weight_availability': 30,
                'weight_reputation': 20,
                'target_faculty_codes_input': 'FSRD, Fasilkom',
            },
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(role_res.status_code, 200)
        self.assertContains(role_res, 'UI Designer')
        role = ProjectRole.objects.get(project=project)
        self.assertEqual(role.target_faculty_codes, ['FSRD', 'Fasilkom'])

        pub_res = self.client.post(
            reverse('projects:transition', args=[project.id]),
            {'action': 'publish'},
        )
        self.assertRedirects(pub_res, reverse('projects:detail', args=[project.id]))
        project.refresh_from_db()
        self.assertEqual(project.state, ProjectState.OPEN_RECRUITMENT)

        # Directory listing visible to other user once published
        self.client.force_login(self.other)
        list_res = self.client.get(reverse('projects:list'), {'faculty': 'Fasilkom'})
        self.assertContains(list_res, 'Platform Smart Kampus')

        # Non-owner cannot delete
        self.assertEqual(
            self.client.post(reverse('projects:delete', args=[project.id])).status_code,
            403,
        )

        # Initiator deletes empty OPEN_RECRUITMENT project
        self.client.force_login(self.initiator)
        del_res = self.client.post(reverse('projects:delete', args=[project.id]))
        self.assertRedirects(del_res, reverse('projects:list'))
        self.assertFalse(Project.objects.filter(id=project.id).exists())

    def test_projects_templates_respect_ui_and_contrast_guards(self):
        project = Project.objects.create(
            initiator=self.initiator,
            title='Proyek Guard UI',
            category=ProjectCategory.PKM_RESEARCH,
            problem_statement='Guard template.',
            target_output='Publikasi',
        )
        ProjectRole.objects.create(project=project, title='Peneliti', slots=1, min_hours_per_week=5)
        publish_project(project, self.initiator)

        self.client.force_login(self.initiator)
        html_pages = [
            self.client.get(reverse('projects:list')).content.decode('utf-8'),
            self.client.get(reverse('projects:create')).content.decode('utf-8'),
            self.client.get(reverse('projects:detail', args=[project.id])).content.decode('utf-8'),
            self.client.get(reverse('projects:my_recruitment')).content.decode('utf-8'),
        ]
        bad_hover_pair = re.compile(r'class="[^"]*\bbg-primary\b[^"]*\bhover:bg-secondary\b[^"]*"')
        for html in html_pages:
            for forbidden in ('from-purple-', 'to-pink-', 'z-[9999]', '✨', 'text-[', '—'):
                self.assertNotIn(forbidden, html)
            self.assertIsNone(bad_hover_pair.search(html))
            self.assertIn('min-h-11', html)
            self.assertIn('cursor-pointer', html)


