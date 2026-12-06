from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.accounts.models import AccountRole, UserProfile
from apps.projects.models import (
    Project,
    ProjectCategory,
    ProjectMembership,
    ProjectRole,
    ProjectRoleSkill,
    ProjectState,
    RoleRequirementType,
)
from apps.projects.matching import (
    rank_candidates_for_role,
    rank_roles_for_candidate,
    score_candidate_for_role,
)
from apps.talents.models import Skill, SkillCategory, UserSkill


class MatchingEngineTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.initiator = User.objects.create_user(username='initiator.ui')
        self.initiator_profile = UserProfile.objects.create(
            user=self.initiator,
            npm='2306000001',
            role='mahasiswa',
            short_faculty='Fasilkom',
            faculty='Fakultas Ilmu Komputer',
            weekly_available_hours=15,
        )

        self.skill_py = Skill.objects.create(name='Python', category=SkillCategory.TECH)
        self.skill_uiux = Skill.objects.create(name='UI/UX Design', category=SkillCategory.DESIGN)

        self.project = Project.objects.create(
            initiator=self.initiator,
            title='Aplikasi Kesehatan UI',
            category=ProjectCategory.COMPETITION,
            problem_statement='Kolaborasi kesehatan kampus.',
            target_output='Prototipe Aplikasi',
            state=ProjectState.OPEN_RECRUITMENT,
        )

        # Skilled student (high skill, low availability)
        self.skilled_user = User.objects.create_user(username='skilled.ui')
        self.skilled_profile = UserProfile.objects.create(
            user=self.skilled_user,
            npm='2306000002',
            role='mahasiswa',
            short_faculty='Fasilkom',
            weekly_available_hours=2,
        )
        UserSkill.objects.create(user=self.skilled_user, skill=self.skill_py, proficiency=5)

        # Available student (moderate skill, high availability)
        self.avail_user = User.objects.create_user(username='avail.ui')
        self.avail_profile = UserProfile.objects.create(
            user=self.avail_user,
            npm='2306000003',
            role='mahasiswa',
            short_faculty='FEB',
            weekly_available_hours=20,
        )
        UserSkill.objects.create(user=self.avail_user, skill=self.skill_py, proficiency=3)

        # Admin operators must never appear in matches
        self.dosen_user = User.objects.create_user(username='dosen.ui')
        self.dosen_profile = UserProfile.objects.create(
            user=self.dosen_user,
            account_role=AccountRole.ADMIN,
            display_name='Admin UI',
            short_faculty='FEB',
            weekly_available_hours=20,
        )
        UserSkill.objects.create(user=self.dosen_user, skill=self.skill_py, proficiency=5)

    def test_custom_weights_shift_candidate_ranking(self):
        skill_heavy_role = ProjectRole.objects.create(
            project=self.project,
            title='Lead Backend',
            slots=1,
            min_hours_per_week=10,
            weight_skill=80,
            weight_availability=10,
            weight_reputation=10,
        )
        ProjectRoleSkill.objects.create(
            role=skill_heavy_role,
            skill=self.skill_py,
            requirement_type=RoleRequirementType.MUST_HAVE,
            min_proficiency=4,
        )

        avail_heavy_role = ProjectRole.objects.create(
            project=self.project,
            title='Support Dev',
            slots=1,
            min_hours_per_week=10,
            weight_skill=20,
            weight_availability=70,
            weight_reputation=10,
        )
        ProjectRoleSkill.objects.create(
            role=avail_heavy_role,
            skill=self.skill_py,
            requirement_type=RoleRequirementType.MUST_HAVE,
            min_proficiency=4,
        )

        ranked_skill_heavy = rank_candidates_for_role(skill_heavy_role)
        self.assertEqual([p.user_id for p, _ in ranked_skill_heavy], [self.skilled_user.id, self.avail_user.id])

        ranked_avail_heavy = rank_candidates_for_role(avail_heavy_role)
        self.assertEqual([p.user_id for p, _ in ranked_avail_heavy], [self.avail_user.id, self.skilled_user.id])

    def test_missing_must_have_skills_penalized_and_tracked(self):
        role = ProjectRole.objects.create(
            project=self.project,
            title='Product Designer',
            slots=1,
            min_hours_per_week=5,
        )
        ProjectRoleSkill.objects.create(
            role=role,
            skill=self.skill_uiux,
            requirement_type=RoleRequirementType.MUST_HAVE,
            min_proficiency=3,
        )
        breakdown = score_candidate_for_role(self.skilled_profile, role)
        self.assertFalse(breakdown.meets_all_must_haves)
        self.assertEqual(breakdown.missing_must_have_skills, ('UI/UX Design',))
        self.assertEqual(breakdown.skill_score, 0.0)

    def test_cold_start_reputation_and_cross_faculty_diversity_bonus(self):
        role = ProjectRole.objects.create(
            project=self.project,
            title='Business Lead',
            slots=1,
            min_hours_per_week=5,
            target_faculty_codes=['FEB'],
        )
        # Same faculty as initiator (Fasilkom) vs target/diverse faculty (FEB)
        fasilkom_bd = score_candidate_for_role(self.skilled_profile, role)
        feb_bd = score_candidate_for_role(self.avail_profile, role)

        self.assertEqual(feb_bd.reputation_score, 70.0)  # 3.50 / 5.0 * 100
        self.assertGreater(feb_bd.diversity_bonus, fasilkom_bd.diversity_bonus)
        self.assertEqual(self.avail_profile.s_rep, Decimal('3.50'))

    def test_non_students_and_existing_members_are_excluded(self):
        role = ProjectRole.objects.create(project=self.project, title='Contributor', slots=2, min_hours_per_week=5)
        ProjectMembership.objects.create(project=self.project, role=role, user=self.avail_user)

        ranked = rank_candidates_for_role(role)
        candidate_ids = {p.user_id for p, _ in ranked}
        self.assertNotIn(self.dosen_user.id, candidate_ids)
        self.assertNotIn(self.initiator.id, candidate_ids)
        self.assertNotIn(self.avail_user.id, candidate_ids)
        self.assertIn(self.skilled_user.id, candidate_ids)

        self.assertEqual(rank_roles_for_candidate(self.dosen_profile), [])
        self.assertEqual(len(rank_roles_for_candidate(self.skilled_profile)), 1)

    def test_taken_down_projects_do_not_deduct_committed_hours_and_inactive_users_excluded(self):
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
            user=self.avail_user,
            committed_hours_per_week=15,
            hours_committed=True,
            is_active=True,
        )

        # Deactivate skilled_user so they must not appear in candidate ranking
        self.skilled_user.is_active = False
        self.skilled_user.save(update_fields=['is_active'])

        open_role = ProjectRole.objects.create(project=self.project, title='Contributor', slots=1, min_hours_per_week=5)
        ranked = rank_candidates_for_role(open_role)
        ranked_map = {p.user_id: bd for p, bd in ranked}
        self.assertNotIn(self.skilled_user.id, ranked_map)
        self.assertIn(self.avail_user.id, ranked_map)
        self.assertEqual(ranked_map[self.avail_user.id].remaining_hours, 20)
