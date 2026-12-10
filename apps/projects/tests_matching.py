from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.accounts.models import AccountRole, UserProfile
from apps.projects.matching import (
    rank_candidates_for_role,
    rank_roles_for_candidate,
    score_candidate_for_role,
)
from apps.projects.models import (
    Project,
    ProjectCategory,
    ProjectMembership,
    ProjectRole,
    ProjectRoleSkill,
    ProjectState,
)
from apps.talents.models import Skill, SkillCategory, UserSkill


class MatchingEngineTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.initiator = User.objects.create_user(username='initiator.ui')
        self.initiator_profile = UserProfile.objects.create(
            user=self.initiator,
            slug='initiator.ui',
            faculty='Fakultas Ilmu Komputer',
            contact_email='initiator@ui.ac.id',
            weekly_available_hours=15,
        )

        self.skill_py = Skill.objects.create(name='Python', category=SkillCategory.TECH)
        self.skill_uiux = Skill.objects.create(name='UI/UX Design', category=SkillCategory.DESIGN)
        self.skill_sql = Skill.objects.create(name='PostgreSQL', category=SkillCategory.TECH)

        self.project = Project.objects.create(
            initiator=self.initiator,
            title='Aplikasi Kesehatan UI',
            category=ProjectCategory.COMPETITION,
            problem_statement='Kolaborasi kesehatan kampus.',
            target_output='Prototipe Aplikasi',
            state=ProjectState.OPEN_RECRUITMENT,
        )

        self.match_all_user = User.objects.create_user(username='match2.ui')
        self.match_all_profile = UserProfile.objects.create(
            user=self.match_all_user,
            slug='match2.ui',
            faculty='Fakultas Ilmu Komputer',
            contact_email='match2@ui.ac.id',
            weekly_available_hours=5,
        )
        UserSkill.objects.create(user=self.match_all_user, skill=self.skill_py, display_order=0)
        UserSkill.objects.create(user=self.match_all_user, skill=self.skill_sql, display_order=1)

        self.match_one_user = User.objects.create_user(username='match1.ui')
        self.match_one_profile = UserProfile.objects.create(
            user=self.match_one_user,
            slug='match1.ui',
            faculty='Fakultas Ekonomi & Bisnis',
            contact_email='match1@ui.ac.id',
            weekly_available_hours=20,
        )
        UserSkill.objects.create(user=self.match_one_user, skill=self.skill_py, display_order=3)

        self.dosen_user = User.objects.create_user(username='dosen.ui')
        self.dosen_profile = UserProfile.objects.create(
            user=self.dosen_user,
            account_role=AccountRole.ADMIN,
            display_name='Admin UI',
            faculty='Fakultas Ekonomi & Bisnis',
            weekly_available_hours=20,
        )
        UserSkill.objects.create(user=self.dosen_user, skill=self.skill_py, display_order=0)

    def test_candidates_ranked_strictly_by_key_skill_overlap(self):
        role = ProjectRole.objects.create(
            project=self.project,
            title='Backend Engineer',
            slots=1,
            min_hours_per_week=10,
        )
        ProjectRoleSkill.objects.create(role=role, skill=self.skill_py)
        ProjectRoleSkill.objects.create(role=role, skill=self.skill_sql)

        ranked = rank_candidates_for_role(role)
        self.assertEqual(
            [p.user_id for p, _ in ranked],
            [self.match_all_user.id, self.match_one_user.id],
        )
        self.assertEqual(ranked[0][1].matched_count, 2)
        self.assertEqual(ranked[1][1].matched_count, 1)
        self.assertEqual(ranked[1][1].missing_skills, ('PostgreSQL',))

    def test_missing_skills_tracked_cleanly(self):
        role = ProjectRole.objects.create(
            project=self.project,
            title='Product Designer',
            slots=1,
            min_hours_per_week=5,
        )
        ProjectRoleSkill.objects.create(role=role, skill=self.skill_uiux)
        breakdown = score_candidate_for_role(self.match_all_profile, role)
        self.assertEqual(breakdown.matched_count, 0)
        self.assertEqual(breakdown.missing_skills, ('UI/UX Design',))
        self.assertEqual(breakdown.match_ratio, 0.0)

    def test_non_students_and_existing_members_are_excluded(self):
        role = ProjectRole.objects.create(project=self.project, title='Contributor', slots=2, min_hours_per_week=5)
        ProjectMembership.objects.create(project=self.project, role=role, user=self.match_one_user)

        ranked = rank_candidates_for_role(role)
        candidate_ids = {p.user_id for p, _ in ranked}
        self.assertNotIn(self.dosen_user.id, candidate_ids)
        self.assertNotIn(self.initiator.id, candidate_ids)
        self.assertNotIn(self.match_one_user.id, candidate_ids)
        self.assertIn(self.match_all_user.id, candidate_ids)

        self.assertEqual(rank_roles_for_candidate(self.dosen_profile), [])
        self.assertEqual(len(rank_roles_for_candidate(self.match_all_profile)), 1)

    def test_inactive_users_excluded_and_hours_info_preserved(self):
        taken_down_proj = Project.objects.create(
            initiator=self.initiator,
            title='Proyek Takedown',
            category=ProjectCategory.COMPETITION,
            problem_statement='Masalah',
            target_output='Output',
            state=ProjectState.CLOSED_RECRUITMENT,
            is_taken_down=True,
        )
        td_role = ProjectRole.objects.create(project=taken_down_proj, title='Dev', slots=1, min_hours_per_week=15)
        ProjectMembership.objects.create(
            project=taken_down_proj,
            role=td_role,
            user=self.match_one_user,
            is_active=True,
        )

        self.match_all_user.is_active = False
        self.match_all_user.save(update_fields=['is_active'])

        open_role = ProjectRole.objects.create(project=self.project, title='Contributor', slots=1, min_hours_per_week=5)
        ranked = rank_candidates_for_role(open_role)
        ranked_map = {p.user_id: bd for p, bd in ranked}
        self.assertNotIn(self.match_all_user.id, ranked_map)
        self.assertIn(self.match_one_user.id, ranked_map)
        self.assertEqual(ranked_map[self.match_one_user.id].available_hours, 20)
