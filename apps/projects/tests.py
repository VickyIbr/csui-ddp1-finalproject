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
    ProjectRoleSkill,
    ProjectState,
    ProjectStateAudit,
)
from apps.core.models import Notification, NotificationType
from apps.execution.models import PeerReview
from apps.portfolio.models import PortfolioProject
from apps.projects.services import (
    ProjectDomainError,
    ProjectPermissionError,
    close_recruitment,
    complete_project,
    delete_project,
    get_user_verified_projects,
    publish_project,
    remove_or_leave_member,
    reopen_recruitment,
)
from apps.talents.models import Skill, SkillCategory


class ProjectFSMServicesTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.initiator = User.objects.create_user(username='initiator.ui')
        self.member = User.objects.create_user(username='member.ui')
        self.outsider = User.objects.create_user(username='outsider.ui')
        UserProfile.objects.create(
            user=self.initiator,
            display_name='Initiator UI',
            slug='initiator.ui',
            contact_email='initiator@ui.ac.id',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
            weekly_available_hours=20,
        )
        UserProfile.objects.create(
            user=self.member,
            display_name='Member UI',
            slug='member.ui',
            contact_email='member@ui.ac.id',
            faculty='Fakultas Ilmu Komputer',
            study_program='Sistem Informasi',
            weekly_available_hours=15,
        )
        UserProfile.objects.create(
            user=self.outsider,
            display_name='Outsider UI',
            slug='outsider.ui',
            contact_email='outsider@ui.ac.id',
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

    def test_close_recruitment_auto_declines_pending_requests(self):
        role = ProjectRole.objects.create(project=self.project, title='Analyst', slots=2, min_hours_per_week=6)
        publish_project(self.project, self.initiator)

        ProjectMembership.objects.create(
            project=self.project,
            role=role,
            user=self.member,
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
        pending_app.refresh_from_db()
        pending_inv.refresh_from_db()
        self.member.profile.refresh_from_db()

        self.assertEqual(self.project.state, ProjectState.CLOSED_RECRUITMENT)
        self.assertEqual(self.member.profile.weekly_available_hours, 15)
        self.assertEqual(pending_app.status, ApplicationStatus.DECLINED)
        self.assertEqual(pending_inv.status, InvitationStatus.DECLINED)

        reopen_recruitment(self.project, self.initiator)
        close_recruitment(self.project, self.initiator)
        self.member.profile.refresh_from_db()
        self.assertEqual(self.member.profile.weekly_available_hours, 15)

    def test_reopen_recruitment_succeeds_even_with_full_slots_and_blocks_completed(self):
        role = ProjectRole.objects.create(project=self.project, title='Designer', slots=1, min_hours_per_week=5)
        publish_project(self.project, self.initiator)
        ProjectMembership.objects.create(
            project=self.project,
            role=role,
            user=self.member,
        )
        close_recruitment(self.project, self.initiator)

        # Even when all slots are filled (1/1), initiator can reopen to add new roles
        reopen_recruitment(self.project, self.initiator)
        self.project.refresh_from_db()
        self.assertEqual(self.project.state, ProjectState.OPEN_RECRUITMENT)

        # Complete directly from OPEN_RECRUITMENT -> terminal state, cannot reopen
        complete_project(self.project, self.initiator)
        self.project.refresh_from_db()
        self.assertEqual(self.project.state, ProjectState.COMPLETED)
        self.assertTrue(self.project.is_work_finished)

        with self.assertRaises(ProjectDomainError):
            reopen_recruitment(self.project, self.initiator)

    def test_complete_project_from_open_and_closed_declines_pending_and_syncs_portfolio(self):
        role = ProjectRole.objects.create(project=self.project, title='Researcher', slots=2, min_hours_per_week=6)
        publish_project(self.project, self.initiator)
        ProjectMembership.objects.create(project=self.project, role=role, user=self.member)
        pending_app = ProjectApplication.objects.create(role=role, applicant=self.outsider, pitch='Siap riset')
        pending_inv = ProjectInvitation.objects.create(
            role=role,
            invitee=self.outsider,
            invited_by=self.initiator,
            message='Gabung',
        )

        complete_project(self.project, self.initiator)
        self.project.refresh_from_db()
        pending_app.refresh_from_db()
        pending_inv.refresh_from_db()

        self.assertEqual(self.project.state, ProjectState.COMPLETED)
        self.assertIsNotNone(self.project.peer_review_opened_at)
        self.assertEqual(pending_app.status, ApplicationStatus.DECLINED)
        self.assertEqual(pending_inv.status, InvitationStatus.DECLINED)
        self.assertTrue(PortfolioProject.objects.filter(user=self.initiator, source_project=self.project).exists())
        self.assertTrue(PortfolioProject.objects.filter(user=self.member, source_project=self.project).exists())
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.member,
                notification_type=NotificationType.PEER_REVIEW_OPEN,
                target_url=f"{reverse('projects:detail', kwargs={'pk': self.project.id})}?section=reviews",
            ).exists()
        )
        with self.assertRaises(ProjectDomainError):
            complete_project(self.project, self.initiator)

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

        # Reopening (even with full slots), removing member leaves 0 active members -> deletable
        reopen_recruitment(self.project, self.initiator)
        remove_or_leave_member(self.project, self.member, self.initiator)
        project_id = self.project.id
        delete_project(self.project, self.initiator)
        self.assertFalse(Project.objects.filter(id=project_id).exists())

    def test_member_departure_locked_when_closed_and_verified_projects(self):
        role = ProjectRole.objects.create(project=self.project, title='Researcher', slots=2, min_hours_per_week=7)
        publish_project(self.project, self.initiator)
        ProjectMembership.objects.create(project=self.project, role=role, user=self.member)

        # Outsider cannot remove member
        with self.assertRaises(ProjectPermissionError):
            remove_or_leave_member(self.project, self.member, self.outsider)

        membership = remove_or_leave_member(self.project, self.member, self.member)
        self.assertFalse(membership.is_active)

        # Leaving/removing blocked once recruitment is closed
        ProjectMembership.objects.create(project=self.project, role=role, user=self.outsider, is_active=True)
        close_recruitment(self.project, self.initiator)
        with self.assertRaises(ProjectDomainError):
            remove_or_leave_member(self.project, self.outsider, self.outsider)

        # Completed projects show up for active members and initiator
        complete_project(self.project, self.initiator)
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
            slug='inisiator.v',
            contact_email='init.v@ui.ac.id',
            faculty='Fakultas Ilmu Komputer',
            study_program='Ilmu Komputer',
        )
        UserProfile.objects.create(
            user=self.other,
            display_name='Other V',
            slug='other.v',
            contact_email='other.v@ui.ac.id',
            faculty='Fakultas Ekonomi & Bisnis',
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
        self.assertRedirects(create_res, f"{reverse('projects:detail', args=[project.id])}?section=settings")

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

        # Initiator adds role (HTMX) with up to 3 Key Skills, rejects 4th skill, and publishes project
        self.client.force_login(self.initiator)
        bad_role_res = self.client.post(
            reverse('projects:role_add', args=[project.id]),
            {
                'title': 'Overpacked Role',
                'slots': 1,
                'min_hours_per_week': 5,
                'skills_input': 'Python, Django, PostgreSQL, Docker',
            },
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(bad_role_res.status_code, 200)
        self.assertContains(bad_role_res, 'Maksimal 3 Key Skills')

        role_res = self.client.post(
            reverse('projects:role_add', args=[project.id]),
            {
                'title': 'UI Designer',
                'slots': 2,
                'min_hours_per_week': 5,
                'skills_input': 'Figma, Wireframing, Design System Custom',
            },
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(role_res.status_code, 200)
        self.assertContains(role_res, 'UI Designer')
        self.assertContains(role_res, 'Figma')
        role = ProjectRole.objects.get(project=project)
        self.assertEqual(ProjectRoleSkill.objects.filter(role=role).count(), 3)

        # Integer URL returns 404 (not 500)
        self.assertEqual(self.client.get('/recruitments/1/').status_code, 404)

        pub_res = self.client.post(
            reverse('projects:transition', args=[project.id]),
            {'action': 'publish'},
        )
        self.assertRedirects(pub_res, f"{reverse('projects:detail', args=[project.id])}?section=settings")
        project.refresh_from_db()
        self.assertEqual(project.state, ProjectState.OPEN_RECRUITMENT)

        # Directory listing visible to other user once published via search q
        self.client.force_login(self.other)
        list_res = self.client.get(reverse('projects:list'), {'q': 'Ilmu Komputer'})
        self.assertContains(list_res, 'Platform Smart Kampus')

        detail_res = self.client.get(reverse('projects:detail', args=[project.id]))
        self.assertEqual(detail_res.status_code, 200)
        for hidden_text in (
            'Riwayat Status',
            'DRAFT',
            'OPEN_RECRUITMENT',
            'Publikasi proyek ke direktori rekrutmen.',
            'Kecocokanmu',
        ):
            self.assertNotContains(detail_res, hidden_text)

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
            self.client.get(f"{reverse('projects:detail', args=[project.id])}?section=overview").content.decode('utf-8'),
            self.client.get(f"{reverse('projects:detail', args=[project.id])}?section=members").content.decode('utf-8'),
            self.client.get(f"{reverse('projects:detail', args=[project.id])}?section=applicants").content.decode('utf-8'),
            self.client.get(f"{reverse('projects:detail', args=[project.id])}?section=reviews").content.decode('utf-8'),
            self.client.get(f"{reverse('projects:detail', args=[project.id])}?section=settings").content.decode('utf-8'),
            self.client.get(reverse('projects:my_recruitment')).content.decode('utf-8'),
        ]
        bad_hover_pair = re.compile(r'class="[^"]*\bbg-primary\b[^"]*\bhover:bg-secondary\b[^"]*"')
        for html in html_pages:
            for forbidden in ('from-purple-', 'to-pink-', 'z-[9999]', '✨', 'text-[', '—'):
                self.assertNotIn(forbidden, html)
            self.assertIsNone(bad_hover_pair.search(html))
            self.assertIn('min-h-11', html)
            self.assertIn('cursor-pointer', html)

    def test_recruitments_htmx_search_status_pagination_and_old_route_404(self):
        self.assertEqual(reverse('projects:list'), '/recruitments/')
        self.assertEqual(self.client.get('/projects/').status_code, 404)

        rust_skill = Skill.objects.create(name='Rust', category=SkillCategory.TECH, is_verified=True)
        for idx in range(1, 12):
            state = ProjectState.CLOSED_RECRUITMENT if idx == 1 else ProjectState.OPEN_RECRUITMENT
            proj = Project.objects.create(
                initiator=self.initiator,
                title=f'Rekrutmen Tim #{idx:02d}',
                category='Riset' if idx == 11 else 'Kompetisi / Lomba',
                problem_statement='Kolaborasi riset.',
                target_output='Prototipe',
                state=state,
            )
            role = ProjectRole.objects.create(project=proj, title='Engineer', slots=1, min_hours_per_week=5)
            if idx == 11:
                ProjectRoleSkill.objects.create(role=role, skill=rust_skill)

        page1 = self.client.get(reverse('projects:list'))
        self.assertEqual(page1.status_code, 200)
        self.assertEqual(len(page1.context['projects']), 9)
        self.assertNotContains(page1, 'Terapkan Filter')

        page2 = self.client.get(reverse('projects:list'), {'page': 2})
        self.assertEqual(page2.status_code, 200)
        self.assertEqual(len(page2.context['projects']), 2)

        htmx_skill = self.client.get(
            reverse('projects:list'),
            {'q': 'Rust', 'state': ProjectState.OPEN_RECRUITMENT},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(htmx_skill.status_code, 200)
        self.assertTemplateUsed(htmx_skill, 'projects/partials/recruitment_results.html')
        self.assertContains(htmx_skill, 'Rekrutmen Tim #11')
        self.assertNotContains(htmx_skill, 'Rekrutmen Tim #01')

        htmx_closed = self.client.get(
            reverse('projects:list'),
            {'state': ProjectState.CLOSED_RECRUITMENT},
            HTTP_HX_REQUEST='true',
        )
        self.assertContains(htmx_closed, 'Rekrutmen Tim #01')
        self.assertNotContains(htmx_closed, 'Rekrutmen Tim #11')

    def test_leader_in_public_team_contact_email_leader_only_and_my_created_section(self):
        proj = Project.objects.create(
            initiator=self.initiator,
            title='Proyek Tim V3',
            category='Kompetisi / Lomba',
            problem_statement='Cari tim.',
            target_output='Juara',
            state=ProjectState.OPEN_RECRUITMENT,
        )
        role = ProjectRole.objects.create(project=proj, title='Engineer', slots=2, min_hours_per_week=4)
        ProjectMembership.objects.create(project=proj, role=role, user=self.other, is_active=True)

        # Public ?section=members shows Initiator with Leader badge, but NEVER exposes member contact_email
        anon_detail = self.client.get(f"{reverse('projects:detail', args=[proj.id])}?section=members")
        self.assertEqual(anon_detail.status_code, 200)
        self.assertContains(anon_detail, 'Inisiator V')
        self.assertContains(anon_detail, 'Leader')
        self.assertNotContains(anon_detail, 'other.v@ui.ac.id')

        # Non-leader authenticated user also must NOT see other member's contact_email
        self.client.force_login(self.other)
        member_detail = self.client.get(f"{reverse('projects:detail', args=[proj.id])}?section=members")
        self.assertNotContains(member_detail, 'other.v@ui.ac.id')

        # Leader sees accepted member's contact_email on ?section=members AND sees "Rekrutmen yang Dibuat Sendiri" on /recruitments/
        self.client.force_login(self.initiator)
        leader_detail = self.client.get(f"{reverse('projects:detail', args=[proj.id])}?section=members")
        self.assertContains(leader_detail, 'other.v@ui.ac.id')

        list_res = self.client.get(reverse('projects:list'))
        self.assertContains(list_res, 'Rekrutmen yang Dibuat Sendiri')
        self.assertContains(list_res, 'Proyek Tim V3')

    def test_closed_and_completed_lock_mutations_and_section_auth(self):
        proj = Project.objects.create(
            initiator=self.initiator,
            title='Proyek Lock V31',
            category=ProjectCategory.STARTUP_PRODUCT,
            problem_statement='Uji penguncian state.',
            target_output='Produk',
        )
        role = ProjectRole.objects.create(project=proj, title='Backend', slots=1, min_hours_per_week=5)
        publish_project(proj, self.initiator)
        ProjectMembership.objects.create(project=proj, role=role, user=self.other, is_active=True)

        # Section authorization checks
        outsider = get_user_model().objects.create_user(username='outsider_lock.ui')
        UserProfile.objects.create(
            user=outsider,
            display_name='Outsider Lock',
            slug='outsider.lock',
            contact_email='outsider.lock@ui.ac.id',
            faculty='Fakultas Teknik',
            study_program='Teknik Sipil',
        )
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(f"{reverse('projects:detail', args=[proj.id])}?section=applicants").status_code, 403)
        self.assertEqual(self.client.get(f"{reverse('projects:detail', args=[proj.id])}?section=settings").status_code, 403)
        self.assertEqual(self.client.get(f"{reverse('projects:detail', args=[proj.id])}?section=reviews").status_code, 200)

        self.client.force_login(outsider)
        self.assertEqual(self.client.get(f"{reverse('projects:detail', args=[proj.id])}?section=reviews").status_code, 403)

        # Close recruitment -> mutations locked at backend
        self.client.force_login(self.initiator)
        self.client.post(reverse('projects:transition', args=[proj.id]), {'action': 'close'})
        proj.refresh_from_db()
        self.assertEqual(proj.state, ProjectState.CLOSED_RECRUITMENT)

        self.assertEqual(self.client.get(reverse('projects:edit', args=[proj.id])).status_code, 403)
        self.assertEqual(
            self.client.post(
                reverse('projects:role_add', args=[proj.id]),
                {'title': 'Extra', 'slots': 1, 'min_hours_per_week': 5},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(reverse('projects:role_delete', args=[proj.id, role.id])).status_code,
            403,
        )
        self.assertEqual(self.client.get(reverse('projects:role_matches', args=[role.id])).status_code, 403)

        # Reopen with full slots (1/1 filled), then complete project -> peer review direct publish
        reopen_res = self.client.post(reverse('projects:transition', args=[proj.id]), {'action': 'reopen'})
        self.assertRedirects(reopen_res, f"{reverse('projects:detail', args=[proj.id])}?section=settings")
        proj.refresh_from_db()
        self.assertEqual(proj.state, ProjectState.OPEN_RECRUITMENT)

        complete_res = self.client.post(reverse('projects:transition', args=[proj.id]), {'action': 'complete'})
        self.assertRedirects(complete_res, f"{reverse('projects:detail', args=[proj.id])}?section=reviews")
        proj.refresh_from_db()
        self.assertEqual(proj.state, ProjectState.COMPLETED)

        # Completed remains locked for role_add / edit / reopen
        self.assertEqual(
            self.client.post(
                reverse('projects:role_add', args=[proj.id]),
                {'title': 'Locked', 'slots': 1, 'min_hours_per_week': 5},
            ).status_code,
            403,
        )
        # Submit direct-publish peer review via project route
        rev_res = self.client.post(
            reverse('projects:peer_review_submit', args=[proj.id]),
            {
                'reviewee_id': self.other.id,
                'comment': 'Rekan tim yang sangat andal dalam pengembangan backend.',
            },
        )
        self.assertRedirects(rev_res, f"{reverse('projects:detail', args=[proj.id])}?section=reviews")
        self.assertTrue(
            PeerReview.objects.filter(project=proj, reviewer=self.initiator, reviewee=self.other, is_revealed=True).exists()
        )

    def test_project_list_prioritizes_open_recruitment_and_filters_completed(self):
        closed_new = Project.objects.create(
            initiator=self.initiator,
            title='Proyek Ditutup Baru',
            category='Riset',
            problem_statement='Ditutup.',
            target_output='Paper',
            state=ProjectState.CLOSED_RECRUITMENT,
        )
        completed_new = Project.objects.create(
            initiator=self.initiator,
            title='Proyek Selesai Baru',
            category='Kompetisi',
            problem_statement='Selesai.',
            target_output='Juara',
            state=ProjectState.COMPLETED,
            is_work_finished=True,
        )
        open_old = Project.objects.create(
            initiator=self.initiator,
            title='Proyek Terbuka Prioritas',
            category='Startup',
            problem_statement='Terbuka.',
            target_output='MVP',
            state=ProjectState.OPEN_RECRUITMENT,
        )

        res = self.client.get(reverse('projects:list'))
        listed_ids = [p.id for p in res.context['projects']]
        self.assertEqual(listed_ids[0], open_old.id)
        self.assertIn(closed_new.id, listed_ids)
        self.assertIn(completed_new.id, listed_ids)

        completed_res = self.client.get(reverse('projects:list'), {'state': ProjectState.COMPLETED})
        self.assertContains(completed_res, 'Proyek Selesai Baru')
        self.assertNotContains(completed_res, 'Proyek Terbuka Prioritas')


